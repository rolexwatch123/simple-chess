#!/usr/bin/env python3
"""Copy shared libraries that a PyInstaller bundle still needs.

PyInstaller follows the libraries of the modules that it collects, but a
library that is only reached through a plugin can be left out.  This script
runs ``ldd`` over the bundle, copies every library that is still missing and
repeats until the bundle is complete.

Usage: python3 packaging/complete_bundle.py build/pyinstaller/dist/simple-chess
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

# These libraries must always come from the host system.
SYSTEM_LIBRARIES = {
    "ld-linux-x86-64.so.2",
    "ld-linux-aarch64.so.1",
    "libc.so.6",
    "libm.so.6",
    "libdl.so.2",
    "libpthread.so.0",
    "librt.so.1",
    "libresolv.so.2",
    "libutil.so.1",
    "libanl.so.1",
    "libnsl.so.1",
    "libmvec.so.1",
    "libgcc_s.so.1",
    "libstdc++.so.6",
}

SEARCH_DIRS = (
    Path("/usr/lib/x86_64-linux-gnu"),
    Path("/lib/x86_64-linux-gnu"),
    Path("/usr/lib/aarch64-linux-gnu"),
    Path("/lib/aarch64-linux-gnu"),
    Path("/usr/lib64"),
    Path("/usr/lib"),
    Path("/lib"),
    Path("/usr/local/lib"),
)


def search_paths() -> list[Path]:
    paths: list[Path] = []
    for part in os.environ.get("LD_LIBRARY_PATH", "").split(os.pathsep):
        if part:
            paths.append(Path(part))
    paths.extend(SEARCH_DIRS)
    return paths


def locate(soname: str, paths: list[Path], cache: dict[str, Path | None]) -> Path | None:
    if soname in cache:
        return cache[soname]
    found = None
    for folder in paths:
        candidate = folder / soname
        if candidate.is_file():
            found = candidate
            break
    if found is None:
        try:
            output = subprocess.run(
                ["ldconfig", "-p"], capture_output=True, text=True, check=False
            ).stdout
        except OSError:
            output = ""
        for line in output.splitlines():
            if "=>" in line and line.split()[0] == soname:
                candidate = Path(line.split("=>")[-1].strip())
                if candidate.is_file():
                    found = candidate
                    break
    cache[soname] = found
    return found


def elf_files(root: Path) -> list[Path]:
    result = []
    for path in root.rglob("*"):
        if path.is_file() and not path.is_symlink():
            with path.open("rb") as handle:
                if handle.read(4) == b"\x7fELF":
                    result.append(path)
    return result


def missing_libraries(root: Path) -> set[str]:
    """Libraries that the bundle needs but does not contain.

    ``ldd`` runs with a clean environment, so libraries that only exist on the
    build machine do not hide a gap in the bundle.  The bundle folder itself is
    on the search path, so libraries that are already packed are found.
    """
    env = dict(os.environ)
    env["LD_LIBRARY_PATH"] = str(root / "_internal")
    missing: set[str] = set()
    for path in elf_files(root):
        try:
            output = subprocess.run(
                ["ldd", str(path)], capture_output=True, text=True, check=False, env=env
            ).stdout
        except OSError:
            continue
        for line in output.splitlines():
            match = re.search(r"(\S+) => not found", line)
            if match:
                missing.add(match.group(1))
    return missing


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    root = Path(sys.argv[1]).resolve()
    target = root / "_internal"
    target.mkdir(parents=True, exist_ok=True)
    paths = search_paths()
    cache: dict[str, Path | None] = {}
    copied: set[str] = set()

    for _ in range(8):
        missing = missing_libraries(root) - SYSTEM_LIBRARIES
        if not missing:
            break
        progress = False
        for soname in sorted(missing):
            source = locate(soname, paths, cache)
            if source is None:
                print(f"warning: {soname} is not on this machine", file=sys.stderr)
                SYSTEM_LIBRARIES.add(soname)
                continue
            shutil.copy2(source, target / soname)
            copied.add(soname)
            progress = True
        if not progress:
            break

    if copied:
        print("Added libraries:", ", ".join(sorted(copied)))
    for name in sorted(copied):
        source = cache.get(name)
        if source is not None:
            print(f"  {name} <- {source}")

    left = missing_libraries(root) - SYSTEM_LIBRARIES
    if left:
        print("warning: still missing: " + ", ".join(sorted(left)), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
