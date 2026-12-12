"""Colours, fonts and the ttk style of Simple Chess."""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import font as tkfont, ttk

import chess

# ---------------------------------------------------------------- colours ---
WINDOW_BG = "#1b2027"
CARD_BG = "#232a33"
FIELD_BG = "#171c22"
EDGE = "#333d48"
TEXT = "#e9eef4"
MUTED = "#93a1b0"
ACCENT = "#6cb2f2"
ACCENT_DARK = "#35618c"
CHEAT_ARROW = "#4aa3ff"
GOOD = "#7bcf8b"
WARN = "#f0c64e"
ORANGE = "#f09a4e"
BAD = "#ef7b7b"

LIGHT_SQUARE = "#eef0d5"
DARK_SQUARE = "#7fa650"
BOARD_EDGE = "#2b3238"
LAST_MOVE = "#f7f26a"
SELECTED = "#f7e04c"
LEGAL_DOT = "#36461f"
CHECK_MARK = "#e05a5a"
COORD_ON_LIGHT = "#7d8f5c"
COORD_ON_DARK = "#eef0d5"

# ------------------------------------------------------------- behaviour ---
PIECE_SECONDS = 0.14        # time for a piece to slide to its new square
LIVE_SECONDS = 0.30         # short look at the position while the human thinks
LIVE_DEPTH = 13
REVIEW_SECONDS = 0.22       # time for each position of the game review
REVIEW_DEPTH = 11
CHEAT_SECONDS = 0.60        # deeper look when the cheat shows the best move
CHEAT_DEPTH = 16
MATE_CP = 1200.0

PIECE_GLYPHS = {
    chess.PAWN: "\u265f",
    chess.KNIGHT: "\u265e",
    chess.BISHOP: "\u265d",
    chess.ROOK: "\u265c",
    chess.QUEEN: "\u265b",
    chess.KING: "\u265a",
}

FONT_CANDIDATES = (
    "DejaVu Sans",
    "Noto Sans Symbols 2",
    "Symbola",
    "FreeSerif",
    "Liberation Serif",
    "Segoe UI Symbol",
    "Arial Unicode MS",
)

#: Mark and colour of each review label.
MOVE_MARKS = {
    "Best": ("\u2605", GOOD),
    "Excellent": ("\u2713", GOOD),
    "Good": ("", MUTED),
    "Inaccuracy": ("?!", WARN),
    "Mistake": ("?", ORANGE),
    "Blunder": ("??", BAD),
}


def _piece_font_family(widget: tk.Misc) -> str:
    available = set(tkfont.families(widget))
    for family in FONT_CANDIDATES:
        if family in available:
            return family
    return tkfont.nametofont("TkDefaultFont").actual("family")


def _score_text(centipawns: int | None, mate: int | None) -> str:
    if mate is not None:
        return f"mate in {abs(mate)}" if mate > 0 else f"mate in -{abs(mate)}"
    if centipawns is None:
        return ""
    return f"{centipawns / 100:+.2f}"


def _score_value(centipawns: int | None, mate: int | None) -> float:
    """Turn a score into pawns, with checkmate on a short scale."""
    if mate is not None:
        return MATE_CP if mate > 0 else -MATE_CP
    if centipawns is None:
        return 0.0
    return float(max(-MATE_CP, min(MATE_CP, centipawns)))


def _pov_value(centipawns: int | None, mate: int | None, color: bool) -> float:
    value = _score_value(centipawns, mate)
    return value if color == chess.WHITE else -value


def _win_percent(centipawns: float) -> float:
    """Chance to win, from 0 to 100, as Lichess calculates it."""
    return 50.0 + 50.0 * (2.0 / (1.0 + math.exp(-0.00368208 * centipawns)) - 1.0)


def _move_accuracy(before: float, after: float) -> float:
    drop = max(0.0, _win_percent(before) - _win_percent(after))
    return max(0.0, min(100.0, 103.1668 * math.exp(-0.04354 * drop) - 3.1669))


def _classify(loss: float, best: "chess.Move | None", played: chess.Move) -> str:
    if best is not None and best == played:
        return "Best"
    if loss <= 15.0:
        return "Excellent"
    if loss <= 45.0:
        return "Good"
    if loss <= 100.0:
        return "Inaccuracy"
    if loss <= 220.0:
        return "Mistake"
    return "Blunder"


def _theme(root: tk.Tk) -> None:
    """Give every ttk widget the dark look of the window."""
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    root.configure(bg=WINDOW_BG)
    root.option_add("*TCombobox*Listbox.background", FIELD_BG)
    root.option_add("*TCombobox*Listbox.foreground", TEXT)
    root.option_add("*TCombobox*Listbox.selectBackground", ACCENT_DARK)
    root.option_add("*TCombobox*Listbox.selectForeground", "#ffffff")

    style.configure(
        ".",
        background=CARD_BG,
        foreground=TEXT,
        fieldbackground=FIELD_BG,
        bordercolor=EDGE,
        lightcolor=CARD_BG,
        darkcolor=CARD_BG,
        troughcolor=FIELD_BG,
        focuscolor=ACCENT,
        selectbackground=ACCENT_DARK,
        selectforeground="#ffffff",
    )
    style.configure("TFrame", background=CARD_BG)
    style.configure("Dark.TFrame", background=WINDOW_BG)
    style.configure("Dark.TLabel", background=WINDOW_BG, foreground=TEXT)
    style.configure("TLabel", background=CARD_BG, foreground=TEXT)
    style.configure("Muted.TLabel", foreground=MUTED)
    style.configure("Small.TLabel", foreground=MUTED, font=("TkDefaultFont", 9))
    style.configure("TButton", background="#333d48", foreground=TEXT, borderwidth=0, padding=(8, 6))
    style.map(
        "TButton",
        background=[("disabled", "#2a323b"), ("pressed", ACCENT_DARK), ("active", "#3f4b58")],
        foreground=[("disabled", "#6c7987")],
    )
    style.configure(
        "Accent.TButton",
        background=ACCENT_DARK,
        foreground="#ffffff",
        borderwidth=0,
        padding=(10, 7),
    )
    style.map(
        "Accent.TButton",
        background=[("disabled", "#2a3b4c"), ("pressed", "#2a4f72"), ("active", "#4277a8")],
        foreground=[("disabled", "#6c7987")],
    )
    style.configure("TCombobox", padding=(6, 4), arrowcolor=MUTED)
    style.map(
        "TCombobox",
        fieldbackground=[("readonly", FIELD_BG)],
        foreground=[("readonly", TEXT)],
        background=[("readonly", FIELD_BG), ("active", EDGE)],
    )
    style.configure("TNotebook", background=CARD_BG, borderwidth=0, tabmargins=(0, 4, 0, 0))
    style.configure("TNotebook.Tab", background="#2a323b", foreground=MUTED, padding=(14, 7))
    style.map(
        "TNotebook.Tab",
        background=[("selected", "#39434f")],
        foreground=[("selected", TEXT)],
    )
    style.configure("TProgressbar", background=ACCENT, troughcolor=FIELD_BG, borderwidth=0)
    style.configure("Vertical.TScrollbar", background="#3a4552", troughcolor=CARD_BG, arrowcolor=MUTED)
    style.configure("TCheckbutton", background=CARD_BG, foreground=TEXT)
