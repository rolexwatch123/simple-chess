"""Tkinter user interface for Simple Chess."""

from __future__ import annotations

import datetime
import queue
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

import chess
import chess.pgn

from . import __version__, engines, paths
from .engine_service import LEVELS, EngineService, Level

# Board colours (classic wood).
LIGHT_SQUARE = "#f0d9b5"
DARK_SQUARE = "#b58863"
BOARD_EDGE = "#8a6642"
LAST_MOVE = "#f6f669"
SELECTED = "#f7d94c"
LEGAL_DOT = "#2f4f2f"
CHECK_MARK = "#d64545"
COORD_ON_LIGHT = "#a3825f"
COORD_ON_DARK = "#f0d9b5"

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


def _piece_font_family(widget: tk.Misc) -> str:
    available = set(tkfont.families(widget))
    for family in FONT_CANDIDATES:
        if family in available:
            return family
    return tkfont.nametofont("TkDefaultFont").actual("family")


def _score_text(centipawns: int | None, mate: int | None) -> str:
    if mate is not None:
        return f"Mate in {abs(mate)}" if mate > 0 else f"Mate against in {abs(mate)}"
    if centipawns is None:
        return ""
    return f"{centipawns / 100:+.2f}"


class BoardView(tk.Canvas):
    """Draws the position and turns mouse input into clicks and drops."""

    def __init__(self, master: tk.Misc, on_click, on_drop) -> None:
        super().__init__(
            master,
            width=560,
            height=560,
            highlightthickness=0,
            borderwidth=0,
            background=BOARD_EDGE,
            takefocus=True,
        )
        self.on_click = on_click
        self.on_drop = on_drop
        self.board = chess.Board()
        self.flipped = False
        self.selected: chess.Square | None = None
        self.targets: set[chess.Square] = set()
        self.last_move: chess.Move | None = None
        self.checked_king: chess.Square | None = None
        self.family = _piece_font_family(self)
        self._size = 560.0
        self._square = 70.0
        self._origin = (0.0, 0.0)
        self._font: tkfont.Font | None = None
        self._font_size = 0
        self._press_square: chess.Square | None = None
        self._press_xy = (0, 0)
        self._dragging = False
        self.bind("<Configure>", self._on_configure)
        self.bind("<Button-1>", self._on_press)
        self.bind("<B1-Motion>", self._on_motion)
        self.bind("<ButtonRelease-1>", self._on_release)

    # -- state --------------------------------------------------------
    def set_position(
        self,
        board: chess.Board,
        selected: chess.Square | None,
        targets: set[chess.Square],
        last_move: chess.Move | None,
        checked_king: chess.Square | None,
    ) -> None:
        self.board = board
        self.selected = selected
        self.targets = set(targets)
        self.last_move = last_move
        self.checked_king = checked_king
        self.redraw()

    # -- geometry -----------------------------------------------------
    def _on_configure(self, event: tk.Event) -> None:
        size = max(160.0, float(min(event.width, event.height)))
        self._size = size
        self._square = size / 8.0
        self._origin = ((event.width - size) / 2.0, (event.height - size) / 2.0)
        self._font = None
        self.redraw()

    def _square_origin(self, square: chess.Square) -> tuple[float, float]:
        file = chess.square_file(square)
        rank = chess.square_rank(square)
        column = 7 - file if self.flipped else file
        row = rank if self.flipped else 7 - rank
        x = self._origin[0] + column * self._square
        y = self._origin[1] + row * self._square
        return x, y

    def _hit(self, x: int, y: int) -> chess.Square | None:
        left, top = self._origin
        if not (left <= x < left + self._size and top <= y < top + self._size):
            return None
        column = int((x - left) // self._square)
        row = int((y - top) // self._square)
        column = min(7, max(0, column))
        row = min(7, max(0, row))
        file = 7 - column if self.flipped else column
        rank = row if self.flipped else 7 - row
        return chess.square(file, rank)

    def _piece_font(self) -> tkfont.Font:
        size = int(self._square * 0.8)
        if self._font is None or size != self._font_size:
            self._font = tkfont.Font(self, family=self.family, size=-size)
            self._font_size = size
        return self._font

    # -- input --------------------------------------------------------
    def _on_press(self, event: tk.Event) -> None:
        self._press_square = self._hit(event.x, event.y)
        self._press_xy = (event.x, event.y)
        self._dragging = False

    def _on_motion(self, event: tk.Event) -> None:
        if self._press_square is None:
            return
        if not self._dragging:
            dx = abs(event.x - self._press_xy[0])
            dy = abs(event.y - self._press_xy[1])
            if dx + dy < 6:
                return
            piece = self.board.piece_at(self._press_square)
            if piece is None or piece.color != self.board.turn:
                return
            self._dragging = True
        self.delete("drag")
        piece = self.board.piece_at(self._press_square)
        if piece is not None:
            self.create_text(
                event.x,
                event.y,
                text=PIECE_GLYPHS[piece.piece_type],
                font=self._piece_font(),
                fill="#ffffff" if piece.color == chess.WHITE else "#111111",
                tags="drag",
            )

    def _on_release(self, event: tk.Event) -> None:
        start = self._press_square
        target = self._hit(event.x, event.y)
        dragging = self._dragging
        self._press_square = None
        self._dragging = False
        self.delete("drag")
        if start is not None and dragging and target is not None and target != start:
            self.on_drop(start, target)
        elif target is not None:
            self.on_click(target)
        self.redraw()

    # -- drawing ------------------------------------------------------
    def redraw(self) -> None:
        self.delete("all")
        size, square = self._size, self._square
        if square <= 1:
            return
        left, top = self._origin
        self.create_rectangle(
            left - 2, top - 2, left + size + 2, top + size + 2, outline=BOARD_EDGE, width=4
        )

        for rank in range(8):
            for file in range(8):
                square_index = chess.square(file, rank)
                x, y = self._square_origin(square_index)
                light = (file + rank) % 2 == 1
                self.create_rectangle(
                    x,
                    y,
                    x + square,
                    y + square,
                    fill=LIGHT_SQUARE if light else DARK_SQUARE,
                    outline="",
                )

        for move_square in (
            (self.last_move.from_square, self.last_move.to_square) if self.last_move else ()
        ):
            x, y = self._square_origin(move_square)
            self.create_rectangle(
                x, y, x + square, y + square, fill=LAST_MOVE, outline="", stipple="gray50"
            )

        if self.selected is not None:
            x, y = self._square_origin(self.selected)
            self.create_rectangle(
                x, y, x + square, y + square, fill=SELECTED, outline="", stipple="gray50"
            )

        if self.checked_king is not None:
            x, y = self._square_origin(self.checked_king)
            self.create_oval(
                x + square * 0.1,
                y + square * 0.1,
                x + square * 0.9,
                y + square * 0.9,
                fill=CHECK_MARK,
                outline="",
                stipple="gray25",
            )

        for piece_square, piece in self.board.piece_map().items():
            self._draw_piece(piece_square, piece)

        for target in self.targets:
            x, y = self._square_origin(target)
            centre_x, centre_y = x + square / 2, y + square / 2
            if self.board.piece_at(target) is not None:
                radius = square * 0.42
                self.create_oval(
                    centre_x - radius,
                    centre_y - radius,
                    centre_x + radius,
                    centre_y + radius,
                    outline=LEGAL_DOT,
                    width=max(2.0, square * 0.06),
                )
            else:
                radius = square * 0.13
                self.create_oval(
                    centre_x - radius,
                    centre_y - radius,
                    centre_x + radius,
                    centre_y + radius,
                    fill=LEGAL_DOT,
                    outline="",
                    stipple="gray50",
                )

        self._draw_coordinates()

    def _draw_piece(self, square_index: chess.Square, piece) -> None:
        x, y = self._square_origin(square_index)
        centre_x = x + self._square / 2
        centre_y = y + self._square / 2
        glyph = PIECE_GLYPHS[piece.piece_type]
        font = self._piece_font()
        if piece.color == chess.WHITE:
            offset = max(1.0, self._square * 0.02)
            self.create_text(
                centre_x + offset,
                centre_y + offset,
                text=glyph,
                font=font,
                fill="#5b4632",
                anchor="center",
            )
        self.create_text(
            centre_x,
            centre_y,
            text=glyph,
            font=font,
            fill="#ffffff" if piece.color == chess.WHITE else "#141414",
            anchor="center",
        )

    def _draw_coordinates(self) -> None:
        size = max(8, int(self._square * 0.19))
        font = (self.family, -size)
        for column in range(8):
            file = 7 - column if self.flipped else column
            x = self._origin[0] + column * self._square + self._square - size * 0.7
            y = self._origin[1] + 8 * self._square - size * 0.7
            light = (file + 7) % 2 == 1
            self.create_text(
                x,
                y,
                text=chess.FILE_NAMES[file],
                font=font,
                fill=COORD_ON_LIGHT if light else COORD_ON_DARK,
                anchor="se",
            )
        for row in range(8):
            rank = row if self.flipped else 7 - row
            x = self._origin[0] + size * 0.35
            y = self._origin[1] + row * self._square + size * 0.6
            light = rank % 2 == 1
            self.create_text(
                x,
                y,
                text=str(rank + 1),
                font=font,
                fill=COORD_ON_LIGHT if light else COORD_ON_DARK,
                anchor="nw",
            )


class ChessApp:
    """Owns the game state and connects the board to the engine."""

    def __init__(self, root: tk.Tk, smoke_test: bool = False) -> None:
        self.root = root
        self.smoke_test = smoke_test
        self.base_family = tkfont.nametofont("TkDefaultFont").actual("family")

        self.board = chess.Board()
        self.human_color = chess.WHITE
        self.engine_enabled = True
        self.level: Level = LEVELS[2]
        self.token = 0
        self.pending_token: int | None = None
        self.engine_thinking = False
        self.connected_name = ""
        self.error_shown = False
        self.start_date = datetime.date.today().strftime("%Y.%m.%d")
        self.selected: chess.Square | None = None
        self.targets: set[chess.Square] = set()
        self.last_move: chess.Move | None = None

        self.engine_events: "queue.Queue[tuple]" = queue.Queue()
        self.service = EngineService(self.engine_events)
        self.specs = engines.discover()
        self.spec = self.specs[0] if self.specs else None

        self._build_ui()
        self._choose_default_engine()
        if self.spec is not None:
            self.service.select(self.spec)
        self.new_game()
        self.root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.root.after(80, self._poll_engine)
        self.root.bind("<Control-n>", lambda _event: self.new_game())
        self.root.bind("<Control-z>", lambda _event: self.undo())
        self.root.bind("<Control-f>", lambda _event: self.flip_board())

    # -- construction -------------------------------------------------
    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, padding=12)
        outer.pack(fill="both", expand=True)
        outer.rowconfigure(0, weight=1)
        outer.columnconfigure(0, weight=1)

        holder = ttk.Frame(outer)
        holder.grid(row=0, column=0, sticky="nsew")
        holder.rowconfigure(0, weight=1)
        holder.columnconfigure(0, weight=1)
        holder.bind("<Configure>", self._fit_board)
        self.board_holder = holder
        self.board_view = BoardView(holder, on_click=self.handle_click, on_drop=self.handle_drop)
        self.board_view.place(x=0, y=0, width=560, height=560)

        panel = ttk.Frame(outer, padding=(18, 0, 0, 0))
        panel.grid(row=0, column=1, sticky="ns")
        panel.columnconfigure(0, weight=1)

        self.status_var = tk.StringVar(value="")
        ttk.Label(
            panel,
            textvariable=self.status_var,
            font=(self.base_family, 13, "bold"),
            wraplength=300,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        self.detail_var = tk.StringVar(value="")
        ttk.Label(
            panel,
            textvariable=self.detail_var,
            foreground="#5f5f5f",
            wraplength=300,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        row = 2
        engine_box = ttk.Frame(panel)
        engine_box.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        engine_box.columnconfigure(0, weight=1)
        ttk.Label(engine_box, text="Engine").grid(row=0, column=0, columnspan=2, sticky="w")
        self.engine_var = tk.StringVar(value=self.spec.label if self.spec else "No engine")
        self.engine_combo = ttk.Combobox(
            engine_box,
            textvariable=self.engine_var,
            values=[spec.label for spec in self.specs],
            state="readonly",
            width=22,
        )
        self.engine_combo.grid(row=1, column=0, sticky="ew")
        self.engine_combo.bind("<<ComboboxSelected>>", self._on_engine_change)
        ttk.Button(engine_box, text="Scan", width=6, command=self.rescan_engines).grid(
            row=1, column=1, padx=(6, 0)
        )

        row += 1
        ttk.Label(panel, text="Strength").grid(row=row, column=0, sticky="w", pady=(10, 0))
        self.level_var = tk.StringVar(value=self.level.label)
        level_combo = ttk.Combobox(
            panel,
            textvariable=self.level_var,
            values=[level.label for level in LEVELS],
            state="readonly",
            width=24,
        )
        level_combo.grid(row=row + 1, column=0, sticky="ew")
        level_combo.bind("<<ComboboxSelected>>", self._on_level_change)

        row += 2
        ttk.Label(panel, text="Play as").grid(row=row, column=0, sticky="w", pady=(10, 0))
        self.side_var = tk.StringVar(value="White")
        side_combo = ttk.Combobox(
            panel,
            textvariable=self.side_var,
            values=["White", "Black"],
            state="readonly",
            width=24,
        )
        side_combo.grid(row=row + 1, column=0, sticky="ew")
        side_combo.bind("<<ComboboxSelected>>", self._on_side_change)

        row += 2
        ttk.Label(panel, text="Opponent").grid(row=row, column=0, sticky="w", pady=(10, 0))
        self.opponent_var = tk.StringVar(value="Engine")
        opponent_combo = ttk.Combobox(
            panel,
            textvariable=self.opponent_var,
            values=["Engine", "Human (two players)"],
            state="readonly",
            width=24,
        )
        opponent_combo.grid(row=row + 1, column=0, sticky="ew")
        opponent_combo.bind("<<ComboboxSelected>>", self._on_opponent_change)

        row += 2
        buttons = ttk.Frame(panel)
        buttons.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        buttons.columnconfigure(0, weight=1)
        buttons.columnconfigure(1, weight=1)
        ttk.Button(buttons, text="New game", command=self.new_game).grid(
            row=0, column=0, columnspan=2, sticky="ew"
        )
        ttk.Button(buttons, text="Undo", command=self.undo).grid(row=1, column=0, sticky="ew", pady=4)
        ttk.Button(buttons, text="Flip board", command=self.flip_board).grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=4
        )

        row += 1
        ttk.Label(panel, text="Moves").grid(row=row, column=0, sticky="w", pady=(10, 2))
        moves_frame = ttk.Frame(panel)
        moves_frame.grid(row=row + 1, column=0, sticky="nsew")
        panel.rowconfigure(row + 1, weight=1)
        self.moves_text = tk.Text(
            moves_frame,
            width=30,
            height=12,
            wrap="none",
            state="disabled",
            relief="solid",
            borderwidth=1,
            font=tkfont.nametofont("TkFixedFont"),
        )
        scroll = ttk.Scrollbar(moves_frame, orient="vertical", command=self.moves_text.yview)
        self.moves_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.moves_text.pack(side="left", fill="both", expand=True)

        row += 2
        self.eval_var = tk.StringVar(value="")
        ttk.Label(panel, textvariable=self.eval_var, foreground="#5f5f5f").grid(
            row=row, column=0, sticky="w", pady=(8, 0)
        )

        row += 1
        save_row = ttk.Frame(panel)
        save_row.grid(row=row, column=0, sticky="ew", pady=(6, 0))
        save_row.columnconfigure(0, weight=1)
        save_row.columnconfigure(1, weight=1)
        ttk.Button(save_row, text="Save PGN", command=self.save_pgn).grid(
            row=0, column=0, sticky="ew"
        )
        ttk.Button(save_row, text="Copy FEN", command=self.copy_fen).grid(
            row=0, column=1, sticky="ew", padx=(6, 0)
        )

    def _fit_board(self, event: tk.Event) -> None:
        """Keep the board square, centred in the space that is left."""
        size = max(200, min(event.width, event.height))
        self.board_view.place_configure(x=0, y=max(0, (event.height - size) // 2), width=size, height=size)

    def _choose_default_engine(self) -> None:
        if not self.specs:
            self.spec = None
            return
        preferred = None
        for spec in self.specs:
            if "stockfish" in spec.label.lower() and not spec.builtin:
                preferred = spec
                break
        self.spec = preferred or self.specs[0]
        self.engine_var.set(self.spec.label)

    # -- event handlers -----------------------------------------------
    def _on_engine_change(self, _event=None) -> None:
        label = self.engine_var.get()
        for spec in self.specs:
            if spec.label == label:
                self.spec = spec
                self.service.select(spec)
                self.connected_name = ""
                self.detail_var.set(f"Starting {spec.label.strip()}...")
                break

    def _on_level_change(self, _event=None) -> None:
        label = self.level_var.get()
        for level in LEVELS:
            if level.label == label:
                self.level = level
                break

    def _on_side_change(self, _event=None) -> None:
        self.human_color = chess.WHITE if self.side_var.get() == "White" else chess.BLACK
        self.new_game()

    def _on_opponent_change(self, _event=None) -> None:
        self.engine_enabled = self.opponent_var.get() != "Human (two players)"
        self.new_game()

    def rescan_engines(self) -> None:
        current = self.spec.label if self.spec else ""
        self.specs = engines.discover()
        self.engine_combo.configure(values=[spec.label for spec in self.specs])
        match = next((spec for spec in self.specs if spec.label == current), self.specs[0])
        self.spec = match
        self.engine_var.set(match.label)
        self.service.select(match)
        self.connected_name = ""
        self.detail_var.set(f"Starting {match.label.strip()}...")

    # -- game flow ----------------------------------------------------
    def new_game(self) -> None:
        self.token += 1
        self.pending_token = None
        self.engine_thinking = False
        self.board = chess.Board()
        self.selected = None
        self.targets = set()
        self.last_move = None
        self.start_date = datetime.date.today().strftime("%Y.%m.%d")
        self.error_shown = False
        self.board_view.flipped = self.human_color == chess.BLACK
        self._refresh()
        self._maybe_engine_move()

    def flip_board(self) -> None:
        self.board_view.flipped = not self.board_view.flipped
        self._refresh()

    def undo(self) -> None:
        if not self.board.move_stack:
            return
        self.token += 1
        self.pending_token = None
        self.engine_thinking = False
        if self.engine_enabled:
            # Go back to the last position where the human had to move.
            while self.board.move_stack:
                self.board.pop()
                if self.board.turn == self.human_color:
                    break
        else:
            self.board.pop()
        self.selected = None
        self.targets = set()
        self.last_move = self.board.peek() if self.board.move_stack else None
        self._refresh()

    def _human_to_move(self) -> bool:
        return not self.engine_enabled or self.board.turn == self.human_color

    def _locked(self) -> bool:
        return self.board.is_game_over() or self.engine_thinking

    def handle_click(self, square: chess.Square) -> None:
        if self._locked():
            return
        piece = self.board.piece_at(square)
        if self.selected is not None and square in self.targets:
            self._play(self.selected, square)
            return
        if piece is not None and piece.color == self.board.turn and self._human_to_move():
            self.selected = square
            self.targets = {
                move.to_square for move in self.board.legal_moves if move.from_square == square
            }
        else:
            self.selected = None
            self.targets = set()
        self._refresh()

    def handle_drop(self, start: chess.Square, end: chess.Square) -> None:
        if self._locked():
            return
        legal = [
            move
            for move in self.board.legal_moves
            if move.from_square == start and move.to_square == end
        ]
        if legal and self._human_to_move():
            self._play(start, end)
        else:
            self.handle_click(end)

    def _play(self, start: chess.Square, end: chess.Square) -> None:
        candidates = [
            move
            for move in self.board.legal_moves
            if move.from_square == start and move.to_square == end
        ]
        if not candidates:
            self.selected = None
            self.targets = set()
            self._refresh()
            return
        move = candidates[0]
        if len(candidates) > 1:
            piece = self._ask_promotion()
            if piece is None:
                self._refresh()
                return
            move = next((item for item in candidates if item.promotion == piece), move)
        self._apply(move)

    def _apply(self, move: chess.Move) -> None:
        self.board.push(move)
        self.last_move = move
        self.selected = None
        self.targets = set()
        self._refresh()
        self._maybe_engine_move()

    def _maybe_engine_move(self) -> None:
        if not self.engine_enabled or self.spec is None:
            return
        if self.board.turn == self.human_color or self.board.is_game_over():
            return
        self.token += 1
        self.pending_token = self.token
        self.engine_thinking = True
        self.service.think(self.board, self.pending_token, self.level)
        self._refresh()

    def _ask_promotion(self):
        dialog = tk.Toplevel(self.root)
        dialog.title("Promote")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        chosen: list[int | None] = [None]
        ttk.Label(dialog, text="Choose a piece").pack(padx=18, pady=(14, 4))
        row = ttk.Frame(dialog)
        row.pack(padx=18, pady=(0, 16))
        font = tkfont.Font(dialog, family=self.board_view.family, size=26)
        for piece, name in (
            (chess.QUEEN, "Queen"),
            (chess.ROOK, "Rook"),
            (chess.BISHOP, "Bishop"),
            (chess.KNIGHT, "Knight"),
        ):
            button = tk.Button(
                row,
                text=PIECE_GLYPHS[piece],
                font=font,
                width=3,
                relief="groove",
                bd=1,
                command=lambda value=piece: (chosen.__setitem__(0, value), dialog.destroy()),
            )
            button.pack(side="left", padx=3)
            button.bind("<Enter>", lambda _event, b=button, n=name: b.configure(relief="ridge"))
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.grab_set()
        dialog.focus_set()
        self.root.wait_window(dialog)
        return chosen[0]

    # -- engine events ------------------------------------------------
    def _poll_engine(self) -> None:
        try:
            while True:
                event = self.engine_events.get_nowait()
                self._handle_event(event)
        except queue.Empty:
            pass
        self.root.after(70, self._poll_engine)

    def _handle_event(self, event: tuple) -> None:
        kind = event[0]
        if kind == "ready":
            _, key, name = event
            if self.spec is not None and key == self.spec.key:
                self.connected_name = name
                self.detail_var.set(name)
            return
        if kind == "error":
            _, title, message = event
            self.engine_thinking = False
            self.pending_token = None
            self.detail_var.set(f"{title}: {message}")
            self._update_status()
            if not self.error_shown:
                self.error_shown = True
                try:
                    messagebox.showerror(
                        "Engine error", f"{title}\n\n{message}", parent=self.root
                    )
                except tk.TclError:
                    pass
            return
        if kind == "info":
            _, token, depth, nodes, centipawns, mate = event
            if token != self.pending_token:
                return
            parts = []
            if depth:
                parts.append(f"depth {depth}")
            if nodes:
                parts.append(f"{nodes / 1000:.0f}k nodes")
            text = _score_text(centipawns, mate)
            if text:
                parts.append(text)
            self.eval_var.set("  ".join(parts))
            return
        if kind == "move":
            _, token, move = event
            if token != self.pending_token:
                return
            self.pending_token = None
            self.engine_thinking = False
            if move is None or move not in self.board.legal_moves:
                self.detail_var.set("The engine did not return a legal move.")
                self._refresh()
                return
            self._apply(move)

    # -- display ------------------------------------------------------
    def _refresh(self) -> None:
        checked_king = self.board.king(self.board.turn) if self.board.is_check() else None
        self.board_view.set_position(
            self.board, self.selected, self.targets, self.last_move, checked_king
        )
        self._update_moves()
        self._update_status()

    def _update_status(self) -> None:
        board = self.board
        if board.is_checkmate():
            winner = "Black" if board.turn == chess.WHITE else "White"
            self.status_var.set(f"Checkmate. {winner} wins.")
        elif board.is_stalemate():
            self.status_var.set("Stalemate. The game is a draw.")
        elif board.is_insufficient_material():
            self.status_var.set("Draw. Not enough material to mate.")
        elif board.is_seventyfive_moves() or board.is_fivefold_repetition():
            self.status_var.set("Draw by the automatic draw rule.")
        elif board.can_claim_fifty_moves() or board.can_claim_threefold_repetition():
            self.status_var.set("Draw can be claimed.")
        else:
            who = "White" if board.turn == chess.WHITE else "Black"
            if self.engine_enabled and board.turn != self.human_color:
                self.status_var.set(f"{who} to move. The engine is thinking.")
            else:
                self.status_var.set(f"{who} to move.")
            if board.is_check():
                self.status_var.set(self.status_var.get() + " Check!")

    def _update_moves(self) -> None:
        pairs: list[str] = []
        replay = chess.Board()
        for index, move in enumerate(self.board.move_stack):
            try:
                san = replay.san(move)
            except ValueError:
                san = move.uci()
            replay.push(move)
            if index % 2 == 0:
                pairs.append(f"{index // 2 + 1}. {san}")
            else:
                pairs[-1] += f" {san}"
        self.moves_text.configure(state="normal")
        self.moves_text.delete("1.0", "end")
        self.moves_text.insert("1.0", "\n".join(pairs))
        self.moves_text.configure(state="disabled")
        self.moves_text.see("end")

    # -- files and clipboard ------------------------------------------
    def save_pgn(self) -> None:
        game = chess.pgn.Game()
        engine_name = self.connected_name or (self.spec.label.strip() if self.spec else "Engine")
        game.headers["Event"] = "Simple Chess game"
        game.headers["Site"] = "Simple Chess"
        game.headers["Date"] = self.start_date
        game.headers["Round"] = "-"
        if self.engine_enabled:
            human = "Player"
            game.headers["White"] = human if self.human_color == chess.WHITE else engine_name
            game.headers["Black"] = human if self.human_color == chess.BLACK else engine_name
        else:
            game.headers["White"] = "Player 1"
            game.headers["Black"] = "Player 2"
        game.headers["Result"] = self.board.result()
        node = game
        for move in self.board.move_stack:
            node = node.add_variation(move)
        node.comment = ""
        path = filedialog.asksaveasfilename(
            parent=self.root,
            title="Save game",
            defaultextension=".pgn",
            initialfile="game.pgn",
            filetypes=[("PGN files", "*.pgn"), ("All files", "*")],
        )
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(str(game).rstrip() + "\n")
        except OSError as exc:
            messagebox.showerror("Could not save the game", str(exc), parent=self.root)
            return
        self.detail_var.set(f"Saved {path}")

    def copy_fen(self) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(self.board.fen())
        self.detail_var.set("FEN copied to the clipboard.")

    def on_close(self) -> None:
        self.service.quit()
        self.root.destroy()


def run(smoke_test: bool = False) -> None:
    """Open the window and run the program."""
    root = tk.Tk(className="SimpleChess")
    root.title(f"{paths.APP_NAME} {__version__}")
    root.minsize(860, 620)
    root.geometry("960x680")
    style = ttk.Style(root)
    if "clam" in style.theme_names():
        style.theme_use("clam")
    icon_path = paths.package_path("assets", "simple-chess.png")
    if icon_path.is_file():
        try:
            root.iconphoto(True, tk.PhotoImage(file=str(icon_path)))
        except tk.TclError:
            pass
    ChessApp(root, smoke_test=smoke_test)
    if smoke_test:
        root.after(1600, lambda: (print("GUI OK", flush=True), root.destroy()))
    root.mainloop()
