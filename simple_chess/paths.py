"""Locations of the program, its engines and its configuration."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_NAME = "Simple Chess"
APP_ID = "simple-chess"

try:
    from . import __version__ as VERSION
except ImportError:  # pragma: no cover - fallback when run as a script
    VERSION = "1.0.0"


def is_frozen() -> bool:
    """True when the program runs from a PyInstaller bundle or an AppImage."""
    return bool(getattr(sys, "frozen", False))


def install_dir() -> Path:
    """Folder that holds the program.

    Inside an AppImage this is ``AppDir/usr/bin``.
    """
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def self_command() -> list[str]:
    """Command that starts this program again.

    The built-in engine uses it: the program speaks UCI when it gets ``--uci``.
    """
    if is_frozen():
        return [sys.executable]
    return [sys.executable, str(Path(__file__).resolve().parent.parent / "run.py")]


def _engine_candidates() -> list[Path]:
    dirs: list[Path] = []
    env = os.environ.get("SIMPLE_CHESS_ENGINES")
    if env:
        dirs.extend(Path(part) for part in env.split(os.pathsep) if part)
    here = install_dir()
    dirs.append(here / "engines")
    if is_frozen():
        # AppImage layout: <AppDir>/usr/share/simple-chess/engines.
        appdir = os.environ.get("APPDIR")
        if appdir:
            dirs.append(Path(appdir) / "usr" / "share" / APP_ID / "engines")
        dirs.append(here.parent.parent / "share" / APP_ID / "engines")
    dirs.append(user_engine_dir())
    return dirs


def engine_dirs() -> list[Path]:
    """Folders that may hold UCI engine programs."""
    seen: set[Path] = set()
    result: list[Path] = []
    for folder in _engine_candidates():
        try:
            key = folder.resolve()
        except OSError:
            key = folder
        if key in seen:
            continue
        seen.add(key)
        result.append(folder)
    return result


def user_engine_dir() -> Path:
    """Folder where the user can drop more engines."""
    return Path.home() / ".local" / "share" / APP_ID / "engines"


def config_dir() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_ID


def config_file() -> Path:
    return config_dir() / "settings.json"


def package_path(*parts: str) -> Path:
    """A file that ships with the program (icons and other resources).

    In a PyInstaller bundle the data lives next to the bootloader and is
    addressed through ``sys._MEIPASS``.
    """
    if is_frozen():
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
    else:
        base = Path(__file__).resolve().parent
    return base.joinpath(*parts)
