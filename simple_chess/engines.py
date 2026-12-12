"""Find the UCI engines that the GUI can use."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from . import paths

# File name -> nice label for engines we know.
KNOWN_NAMES = {
    "stockfish": "Stockfish",
    "sf": "Stockfish",
    "lc0": "Leela Chess Zero",
    "leela": "Leela Chess Zero",
    "fairy-stockfish": "Fairy-Stockfish",
    "gnuchess": "GNU Chess",
    "komodo": "Komodo",
    "berserk": "Berserk",
    "ethereal": "Ethereal",
    "rubichess": "RubiChess",
    "koivisto": "Koivisto",
    "viridithas": "Viridithas",
    "stormphrax": "Stormphrax",
    "texel": "Texel",
    "toga": "Toga",
}


@dataclass(frozen=True)
class EngineSpec:
    """One engine that is ready to start."""

    key: str
    label: str
    command: tuple[str, ...]
    builtin: bool = False
    note: str = ""

    @property
    def short_label(self) -> str:
        return self.label


def builtin_spec() -> EngineSpec:
    """The engine that ships inside the program."""
    return EngineSpec(
        key="builtin",
        label="Buffy Mini (built in)",
        command=tuple(paths.self_command()) + ("--uci",),
        builtin=True,
        note="Weak, always available",
    )


def _pretty_name(path: Path) -> str:
    stem = path.stem if path.suffix in {".bin", ".exe"} else path.name
    known = KNOWN_NAMES.get(stem.lower())
    if known:
        return known
    return stem.replace("_", " ").replace("-", " ").title()


def _scan_folder(folder: Path, bundled: bool) -> list[EngineSpec]:
    found: list[EngineSpec] = []
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        return found
    for entry in entries:
        try:
            if not entry.is_file() or not os.access(entry, os.X_OK):
                continue
        except OSError:
            continue
        name = _pretty_name(entry)
        label = f"{name} (bundled)" if bundled else name
        found.append(
            EngineSpec(
                key=str(entry),
                label=label,
                command=(str(entry),),
                note=str(entry.parent),
            )
        )
    return found


def discover() -> list[EngineSpec]:
    """Return the built-in engine plus every executable found in the engine folders."""
    specs: list[EngineSpec] = [builtin_spec()]
    seen: set[str] = set()
    install = paths.install_dir().resolve()
    for folder in paths.engine_dirs():
        try:
            bundled = install in folder.resolve().parents or folder.resolve().parent == install
        except OSError:
            bundled = False
        for spec in _scan_folder(folder, bundled):
            try:
                real = str(Path(spec.command[0]).resolve())
            except OSError:
                real = spec.command[0]
            if real in seen:
                continue
            seen.add(real)
            specs.append(spec)
    # Stockfish first among the real engines.
    head, tail = specs[:1], specs[1:]
    tail.sort(key=lambda spec: (0 if "stockfish" in spec.label.lower() else 1, spec.label.lower()))
    return head + tail


def describe_engine_dirs() -> str:
    """Human readable list of the folders that are searched."""
    lines = []
    for folder in paths.engine_dirs():
        mark = " (found)" if folder.is_dir() else ""
        lines.append(f"{folder}{mark}")
    return "\n".join(lines)
