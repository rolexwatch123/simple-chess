"""The board, the piece animation and the evaluation bar."""

from __future__ import annotations

import time
import tkinter as tk
from tkinter import font as tkfont

import chess

from .theme import (
    ACCENT,
    BOARD_EDGE,
    CARD_BG,
    CHEAT_ARROW,
    CHECK_MARK,
    COORD_ON_DARK,
    COORD_ON_LIGHT,
    DARK_SQUARE,
    LAST_MOVE,
    LEGAL_DOT,
    LIGHT_SQUARE,
    PIECE_GLYPHS,
    PIECE_SECONDS,
    SELECTED,
    _piece_font_family,
    _win_percent,
)


class EvalBar(tk.Canvas):
    """Vertical bar that shows the advantage of white."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(
            master, width=26, height=480, highlightthickness=0, borderwidth=0, background=CARD_BG
        )
        self.share = 0.5
        self._shown = 0.5
        self._job: str | None = None
        self.bind("<Configure>", lambda _event: self._draw())

    # -- input ---------------------------------------------------------
    def set_position(self, centipawns: int | None, mate: int | None) -> None:
        if centipawns is None and mate is None:
            share = 0.5
        elif mate is not None:
            share = 0.97 if mate > 0 else 0.03
        else:
            chance = _win_percent(float(max(-1000, min(1000, centipawns)))) / 100.0
            share = max(0.04, min(0.96, chance))
        self.share = share
        self._start()

    def set_neutral(self) -> None:
        self.share = 0.5
        self._start()

    # -- animation -----------------------------------------------------
    def _start(self) -> None:
        if self._job is None:
            self._job = self.after(16, self._step)

    def _step(self) -> None:
        self._job = None
        try:
            if not self.winfo_exists():
                return
        except tk.TclError:
            return
        delta = self.share - self._shown
        if abs(delta) < 0.002:
            self._shown = self.share
            self._draw()
            return
        self._shown += delta * 0.22
        self._draw()
        self._job = self.after(16, self._step)

    def _draw(self) -> None:
        self.delete("all")
        width = self.winfo_width()
        height = self.winfo_height()
        if width < 4 or height < 4:
            return
        white_height = max(1.0, min(height - 1.0, self._shown * height))
        split = height - white_height
        self.create_rectangle(0, 0, width, height, fill="#39434f", outline="")
        self.create_rectangle(0, split, width, height, fill="#f4f5f1", outline="")
        self.create_rectangle(0, 0, width, height, outline="#5b6a7a", width=1)
        self.create_line(0, split, width, split, fill=ACCENT, width=2)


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
        self.best_move: chess.Move | None = None
        self.family = _piece_font_family(self)
        self._size = 560.0
        self._square = 70.0
        self._origin = (0.0, 0.0)
        self._font: tkfont.Font | None = None
        self._font_size = 0
        self._press_square: chess.Square | None = None
        self._press_xy = (0, 0)
        self._dragging = False
        self._anim_id: str | None = None
        self._anim_token = 0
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
        animate: chess.Move | None = None,
    ) -> None:
        self.board = board
        self.selected = selected
        self.targets = set(targets)
        self.last_move = last_move
        self.checked_king = checked_king
        if animate is not None:
            self.animate(animate)
            return
        self._stop_animation()
        self.redraw()

    # -- cheat ---------------------------------------------------------
    def set_best_move(self, move: "chess.Move | None") -> None:
        """Show, or hide, the arrow of the best move."""
        if move == self.best_move:
            return
        self.best_move = move
        if self._anim_id is None:
            self.redraw()

    # -- geometry -----------------------------------------------------
    def _on_configure(self, event: tk.Event) -> None:
        size = max(160.0, float(min(event.width, event.height)))
        self._size = size
        self._square = size / 8.0
        self._origin = ((event.width - size) / 2.0, (event.height - size) / 2.0)
        self._font = None
        self._stop_animation()
        self.redraw()

    def _square_origin(self, square: chess.Square) -> tuple[float, float]:
        file = chess.square_file(square)
        rank = chess.square_rank(square)
        column = 7 - file if self.flipped else file
        row = rank if self.flipped else 7 - rank
        x = self._origin[0] + column * self._square
        y = self._origin[1] + row * self._square
        return x, y

    def _centre(self, square: chess.Square) -> tuple[float, float]:
        x, y = self._square_origin(square)
        return x + self._square / 2, y + self._square / 2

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
        if self._anim_id is not None:
            self._stop_animation()
            self.redraw()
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
            self.configure(cursor="hand2")
        self.delete("drag")
        piece = self.board.piece_at(self._press_square)
        if piece is not None:
            self.create_text(
                event.x,
                event.y,
                text=PIECE_GLYPHS[piece.piece_type],
                font=self._piece_font(),
                fill="#ffffff" if piece.color == chess.WHITE else "#141414",
                tags="drag",
            )

    def _on_release(self, event: tk.Event) -> None:
        start = self._press_square
        target = self._hit(event.x, event.y)
        dragging = self._dragging
        self._press_square = None
        self._dragging = False
        self.configure(cursor="")
        self.delete("drag")
        if start is not None and dragging and target is not None and target != start:
            self.on_drop(start, target)
        elif target is not None:
            self.on_click(target)
        if self._anim_id is None:
            self.redraw()

    # -- animation -----------------------------------------------------
    def animate(self, move: chess.Move) -> None:
        """Slide the piece from its old square to its new square."""
        self._stop_animation()
        piece = self.board.piece_at(move.to_square)
        if piece is None or self._square <= 1:
            self.redraw()
            return
        piece_type = chess.PAWN if move.promotion else piece.piece_type
        color = piece.color
        self.redraw(skip={move.to_square})
        start_x, start_y = self._centre(move.from_square)
        end_x, end_y = self._centre(move.to_square)
        began = time.monotonic()
        self._anim_token += 1
        token = self._anim_token

        def step() -> None:
            self._anim_id = None
            if token != self._anim_token:
                return
            try:
                if not self.winfo_exists():
                    return
            except tk.TclError:
                return
            part = min(1.0, (time.monotonic() - began) / PIECE_SECONDS)
            eased = 1.0 - (1.0 - part) ** 3
            x = start_x + (end_x - start_x) * eased
            y = start_y + (end_y - start_y) * eased
            self.delete("anim")
            self._draw_piece_at(x, y, piece_type, color, ("anim",))
            if part < 1.0:
                self._anim_id = self.after(15, step)
            else:
                self.delete("anim")
                self.redraw()

        self._anim_id = self.after(1, step)

    def _stop_animation(self) -> None:
        self._anim_token += 1
        if self._anim_id is not None:
            try:
                self.after_cancel(self._anim_id)
            except (tk.TclError, ValueError):
                pass
            self._anim_id = None
        self.delete("anim")

    # -- drawing -------------------------------------------------------
    def redraw(self, skip: set[chess.Square] | None = None) -> None:
        skip = skip or set()
        self.delete("all")
        size, square = self._size, self._square
        if square <= 1:
            return
        left, top = self._origin
        self.create_rectangle(
            left - 3, top - 3, left + size + 3, top + size + 3, fill=BOARD_EDGE, outline=""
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

        if self.last_move is not None:
            for move_square in (self.last_move.from_square, self.last_move.to_square):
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
                x + square * 0.08,
                y + square * 0.08,
                x + square * 0.92,
                y + square * 0.92,
                fill=CHECK_MARK,
                outline="",
                stipple="gray25",
            )

        for piece_square, piece in self.board.piece_map().items():
            if piece_square in skip:
                continue
            centre_x, centre_y = self._centre(piece_square)
            self._draw_piece_at(centre_x, centre_y, piece.piece_type, piece.color)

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
                    width=max(2.0, square * 0.07),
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
                )

        self._draw_coordinates()

        if self.best_move is not None:
            self._draw_best_move()

    def _draw_best_move(self) -> None:
        """Draw a circle on the old square and an arrow to the new square."""
        move = self.best_move
        if move is None:
            return
        start = self._centre(move.from_square)
        end = self._centre(move.to_square)
        radius = self._square * 0.30
        self.create_oval(
            start[0] - radius,
            start[1] - radius,
            start[0] + radius,
            start[1] + radius,
            outline=CHEAT_ARROW,
            width=max(2.0, self._square * 0.08),
            tags="best",
        )
        self.create_line(
            start[0],
            start[1],
            end[0],
            end[1],
            fill=CHEAT_ARROW,
            width=max(3.0, self._square * 0.10),
            arrow="last",
            arrowshape=(
                self._square * 0.42,
                self._square * 0.50,
                self._square * 0.20,
            ),
            tags="best",
        )

    def _draw_piece_at(
        self,
        centre_x: float,
        centre_y: float,
        piece_type: int,
        color: bool,
        tags: tuple[str, ...] = (),
    ) -> None:
        glyph = PIECE_GLYPHS[piece_type]
        font = self._piece_font()
        if color == chess.WHITE:
            offset = max(1.0, self._square * 0.025)
            self.create_text(
                centre_x + offset,
                centre_y + offset,
                text=glyph,
                font=font,
                fill="#4c5236",
                anchor="center",
                tags=tags,
            )
        self.create_text(
            centre_x,
            centre_y,
            text=glyph,
            font=font,
            fill="#ffffff" if color == chess.WHITE else "#161616",
            anchor="center",
            tags=tags,
        )

    def _draw_coordinates(self) -> None:
        size = max(8, int(self._square * 0.18))
        font = (self.family, -size)
        for column in range(8):
            file = 7 - column if self.flipped else column
            x = self._origin[0] + column * self._square + self._square - size * 0.6
            y = self._origin[1] + 8 * self._square - size * 0.55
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
            y = self._origin[1] + row * self._square + size * 0.55
            light = rank % 2 == 1
            self.create_text(
                x,
                y,
                text=str(rank + 1),
                font=font,
                fill=COORD_ON_LIGHT if light else COORD_ON_DARK,
                anchor="nw",
            )
