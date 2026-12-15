"""The board, vector pieces, piece animation and evaluation bar."""

from __future__ import annotations

import math
import time
import tkinter as tk
from tkinter import font as tkfont

import chess

from .theme import (
    ACCENT,
    BOARD_EDGE,
    CARD_BG,
    CHEAT_ARROW,
    CHECK_DARK,
    CHECK_LIGHT,
    COORD_ON_DARK,
    COORD_ON_LIGHT,
    DARK_SQUARE,
    GOOD_ARROW,
    LAST_MOVE_DARK,
    LAST_MOVE_LIGHT,
    LEGAL_DOT_DARK,
    LEGAL_DOT_LIGHT,
    LIGHT_SQUARE,
    PIECE_SECONDS,
    SELECTED_DARK,
    SELECTED_LIGHT,
    _piece_font_family,
    _score_text,
    _win_percent,
)


def draw_piece(
    canvas: tk.Canvas,
    centre_x: float,
    centre_y: float,
    square_size: float,
    piece_type: int,
    color: bool,
    tags: tuple[str, ...] = (),
) -> None:
    """Draw a crisp vector Staunton chess piece centred at (centre_x, centre_y)."""
    s = square_size
    lw = max(1.1, s * 0.028)
    dw = max(1.0, s * 0.022)
    if color == chess.WHITE:
        fill = "#f8f8f4"
        outline = "#23272e"
        detail = "#343a44"
    else:
        fill = "#242830"
        outline = "#111419"
        detail = "#cfd5de"

    def pt(dx: float, dy: float) -> tuple[float, float]:
        return centre_x + dx * s, centre_y + dy * s

    def poly(points: list[tuple[float, float]], smooth: bool = False, **kw) -> None:
        flat: list[float] = []
        for dx, dy in points:
            x, y = pt(dx, dy)
            flat.extend((x, y))
        canvas.create_polygon(
            flat,
            fill=kw.pop("fill", fill),
            outline=kw.pop("outline", outline),
            width=kw.pop("width", lw),
            joinstyle="round",
            smooth=smooth,
            tags=tags,
            **kw,
        )

    def oval(dx: float, dy: float, rx: float, ry: float | None = None, **kw) -> None:
        ry = rx if ry is None else ry
        x0, y0 = pt(dx - rx, dy - ry)
        x1, y1 = pt(dx + rx, dy + ry)
        canvas.create_oval(
            x0,
            y0,
            x1,
            y1,
            fill=kw.pop("fill", fill),
            outline=kw.pop("outline", outline),
            width=kw.pop("width", lw),
            tags=tags,
            **kw,
        )

    def line(points: list[tuple[float, float]], **kw) -> None:
        flat: list[float] = []
        for dx, dy in points:
            x, y = pt(dx, dy)
            flat.extend((x, y))
        canvas.create_line(
            flat,
            fill=kw.pop("fill", detail),
            width=kw.pop("width", dw),
            capstyle="round",
            joinstyle="round",
            tags=tags,
            **kw,
        )

    if piece_type == chess.PAWN:
        poly([(-0.14, 0.28), (-0.07, -0.02), (0.07, -0.02), (0.14, 0.28)])
        poly([(-0.22, 0.38), (0.22, 0.38), (0.19, 0.28), (-0.19, 0.28)])
        line([(-0.12, -0.02), (0.12, -0.02)], fill=outline, width=lw * 1.15)
        oval(0.0, -0.17, 0.135)
        return

    if piece_type == chess.ROOK:
        poly([(-0.18, 0.28), (-0.15, -0.14), (0.15, -0.14), (0.18, 0.28)])
        poly([
            (-0.23, -0.14),
            (-0.23, -0.33),
            (-0.13, -0.33),
            (-0.13, -0.24),
            (-0.05, -0.24),
            (-0.05, -0.33),
            (0.05, -0.33),
            (0.05, -0.24),
            (0.13, -0.24),
            (0.13, -0.33),
            (0.23, -0.33),
            (0.23, -0.14),
        ])
        poly([(-0.26, 0.38), (0.26, 0.38), (0.23, 0.28), (-0.23, 0.28)])
        line([(-0.15, -0.14), (0.15, -0.14)])
        line([(-0.17, 0.22), (0.17, 0.22)])
        return

    if piece_type == chess.KNIGHT:
        poly([
            (-0.19, 0.28),
            (-0.14, 0.08),
            (-0.07, -0.02),
            (-0.21, -0.04),
            (-0.28, -0.09),
            (-0.29, -0.17),
            (-0.16, -0.27),
            (-0.11, -0.37),
            (-0.04, -0.30),
            (0.01, -0.37),
            (0.06, -0.29),
            (0.17, -0.22),
            (0.24, -0.07),
            (0.25, 0.12),
            (0.21, 0.28),
        ])
        poly([(-0.26, 0.38), (0.26, 0.38), (0.23, 0.28), (-0.23, 0.28)])
        oval(-0.12, -0.20, 0.026, fill=detail, outline="")
        oval(-0.23, -0.13, 0.018, fill=detail, outline="")
        line([(0.08, -0.22), (0.16, -0.07), (0.17, 0.10), (0.14, 0.23)], smooth=True)
        return

    if piece_type == chess.BISHOP:
        poly(
            [
                (-0.13, 0.21),
                (-0.19, 0.03),
                (-0.14, -0.15),
                (0.0, -0.29),
                (0.14, -0.15),
                (0.19, 0.03),
                (0.13, 0.21),
            ],
            smooth=True,
        )
        oval(0.0, -0.34, 0.048)
        poly([(-0.17, 0.28), (0.17, 0.28), (0.14, 0.21), (-0.14, 0.21)])
        poly([(-0.26, 0.38), (0.26, 0.38), (0.23, 0.28), (-0.23, 0.28)])
        line([(0.0, -0.13), (0.0, 0.08)])
        line([(-0.07, -0.03), (0.07, -0.03)])
        return

    if piece_type == chess.QUEEN:
        poly([
            (-0.22, 0.27),
            (-0.32, -0.18),
            (-0.17, 0.03),
            (-0.16, -0.26),
            (-0.06, 0.00),
            (0.0, -0.29),
            (0.06, 0.00),
            (0.16, -0.26),
            (0.17, 0.03),
            (0.32, -0.18),
            (0.22, 0.27),
        ])
        for px, py in ((-0.32, -0.21), (-0.16, -0.29), (0.0, -0.32), (0.16, -0.29), (0.32, -0.21)):
            oval(px, py, 0.040)
        poly([(-0.28, 0.38), (0.28, 0.38), (0.25, 0.27), (-0.25, 0.27)])
        line([(-0.19, 0.19), (0.19, 0.19)])
        return

    if piece_type == chess.KING:
        poly([
            (-0.038, -0.22),
            (-0.038, -0.31),
            (-0.11, -0.31),
            (-0.11, -0.365),
            (-0.038, -0.365),
            (-0.038, -0.43),
            (0.038, -0.43),
            (0.038, -0.365),
            (0.11, -0.365),
            (0.11, -0.31),
            (0.038, -0.31),
            (0.038, -0.22),
        ])
        poly([
            (-0.22, 0.27),
            (-0.29, 0.04),
            (-0.26, -0.14),
            (-0.12, -0.21),
            (-0.04, -0.14),
            (0.0, -0.23),
            (0.04, -0.14),
            (0.12, -0.21),
            (0.26, -0.14),
            (0.29, 0.04),
            (0.22, 0.27),
        ])
        poly([(-0.28, 0.38), (0.28, 0.38), (0.25, 0.27), (-0.25, 0.27)])
        line([(0.0, -0.13), (0.0, 0.19)])
        line([(-0.19, 0.19), (0.19, 0.19)])


class EvalBar(tk.Canvas):
    """Vertical bar that shows the advantage of White or Black."""

    def __init__(self, master: tk.Misc) -> None:
        super().__init__(
            master, width=30, height=480, highlightthickness=0, borderwidth=0, background=CARD_BG
        )
        self.share = 0.5
        self._shown = 0.5
        self._job: str | None = None
        self.flipped = False
        self._label = "0.0"
        self.bind("<Configure>", lambda _event: self._draw())

    # -- input ---------------------------------------------------------
    def set_flipped(self, flipped: bool) -> None:
        if self.flipped != flipped:
            self.flipped = flipped
            self._draw()

    def set_position(self, centipawns: int | None, mate: int | None) -> None:
        if centipawns is None and mate is None:
            share = 0.5
            self._label = "0.0"
        elif mate is not None:
            share = 0.97 if mate > 0 else 0.03
            self._label = _score_text(None, mate, compact=True)
        else:
            chance = _win_percent(float(max(-1000, min(1000, centipawns)))) / 100.0
            share = max(0.04, min(0.96, chance))
            self._label = _score_text(centipawns, None, compact=True)
        self.share = share
        self._start()

    def set_neutral(self) -> None:
        self.share = 0.5
        self._label = "0.0"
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
        if self.flipped:
            # White at the top, Black at the bottom.
            split = white_height
            self.create_rectangle(0, 0, width, height, fill="#2b313a", outline="")
            self.create_rectangle(0, 0, width, split, fill="#f2f3ee", outline="")
        else:
            # White at the bottom, Black at the top.
            split = height - white_height
            self.create_rectangle(0, 0, width, height, fill="#2b313a", outline="")
            self.create_rectangle(0, split, width, height, fill="#f2f3ee", outline="")
        self.create_line(0, split, width, split, fill=ACCENT, width=2)
        self.create_rectangle(0, 0, width - 1, height - 1, outline="#45505e", width=1)

        if self._label:
            white_ahead = self.share >= 0.5
            on_top = white_ahead if self.flipped else not white_ahead
            y = 10 if on_top else height - 10
            text_color = "#1c2026" if white_ahead else "#eef2f7"
            self.create_text(
                width / 2.0,
                y,
                text=self._label,
                fill=text_color,
                font=("TkDefaultFont", 7, "bold"),
                anchor="center",
            )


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
        self.best_color: str = CHEAT_ARROW
        self.family = _piece_font_family(self)
        self._size = 560.0
        self._square = 70.0
        self._origin = (0.0, 0.0)
        self._press_square: chess.Square | None = None
        self._press_xy = (0, 0)
        self._dragging = False
        self._hover_square: chess.Square | None = None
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
    def set_best_move(self, move: "chess.Move | None", color: str = CHEAT_ARROW) -> None:
        """Show, or hide, the arrow of the best move."""
        if move == self.best_move and color == self.best_color:
            return
        self.best_move = move
        self.best_color = color
        if self._anim_id is None:
            self.redraw()

    # -- geometry -----------------------------------------------------
    def _on_configure(self, event: tk.Event) -> None:
        size = max(160.0, float(min(event.width, event.height)))
        self._size = size
        self._square = size / 8.0
        self._origin = ((event.width - size) / 2.0, (event.height - size) / 2.0)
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

    @staticmethod
    def _is_light(square: chess.Square) -> bool:
        return (chess.square_file(square) + chess.square_rank(square)) % 2 == 1

    # -- input --------------------------------------------------------
    def _on_press(self, event: tk.Event) -> None:
        if self._anim_id is not None:
            self._stop_animation()
            self.redraw()
        self._press_square = self._hit(event.x, event.y)
        self._press_xy = (event.x, event.y)
        self._dragging = False
        self._hover_square = None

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
            self.selected = self._press_square
            self.targets = {
                move.to_square
                for move in self.board.legal_moves
                if move.from_square == self._press_square
            }
            self.configure(cursor="hand2")
            self.redraw(skip={self._press_square})
        self.delete("drag")
        self.delete("hover")
        hover = self._hit(event.x, event.y)
        self._hover_square = hover
        if hover is not None and hover in self.targets:
            hx, hy = self._square_origin(hover)
            pad = max(2.0, self._square * 0.04)
            self.create_rectangle(
                hx + pad,
                hy + pad,
                hx + self._square - pad,
                hy + self._square - pad,
                outline="#ffffff",
                width=max(2.0, self._square * 0.045),
                tags="hover",
            )
        piece = self.board.piece_at(self._press_square)
        if piece is not None:
            self._draw_piece_at(event.x, event.y, piece.piece_type, piece.color, ("drag",))

    def _on_release(self, event: tk.Event) -> None:
        start = self._press_square
        target = self._hit(event.x, event.y)
        dragging = self._dragging
        self._press_square = None
        self._dragging = False
        self._hover_square = None
        self.configure(cursor="")
        self.delete("drag")
        self.delete("hover")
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
        self._draw_piece_at(start_x, start_y, piece_type, color, ("anim",))
        prev = [start_x, start_y]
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
            self.move("anim", x - prev[0], y - prev[1])
            prev[0], prev[1] = x, y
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

        last_squares = (
            {self.last_move.from_square, self.last_move.to_square}
            if self.last_move is not None
            else set()
        )
        for rank in range(8):
            for file in range(8):
                square_index = chess.square(file, rank)
                x, y = self._square_origin(square_index)
                light = (file + rank) % 2 == 1
                if square_index == self.checked_king:
                    fill = CHECK_LIGHT if light else CHECK_DARK
                elif square_index == self.selected:
                    fill = SELECTED_LIGHT if light else SELECTED_DARK
                elif square_index in last_squares:
                    fill = LAST_MOVE_LIGHT if light else LAST_MOVE_DARK
                else:
                    fill = LIGHT_SQUARE if light else DARK_SQUARE
                self.create_rectangle(x, y, x + square, y + square, fill=fill, outline="")

        self._draw_coordinates()

        for piece_square, piece in self.board.piece_map().items():
            if piece_square in skip:
                continue
            centre_x, centre_y = self._centre(piece_square)
            self._draw_piece_at(centre_x, centre_y, piece.piece_type, piece.color)

        for target in self.targets:
            x, y = self._square_origin(target)
            centre_x, centre_y = x + square / 2, y + square / 2
            dot_color = LEGAL_DOT_LIGHT if self._is_light(target) else LEGAL_DOT_DARK
            if self.board.piece_at(target) is not None:
                radius = square * 0.43
                self.create_oval(
                    centre_x - radius,
                    centre_y - radius,
                    centre_x + radius,
                    centre_y + radius,
                    outline=dot_color,
                    width=max(2.5, square * 0.075),
                )
            else:
                radius = square * 0.145
                self.create_oval(
                    centre_x - radius,
                    centre_y - radius,
                    centre_x + radius,
                    centre_y + radius,
                    fill=dot_color,
                    outline="",
                )

        if self.best_move is not None:
            self._draw_best_move()

    def _draw_best_move(self) -> None:
        """Draw a subtle circle and arrow showing the suggested move."""
        move = self.best_move
        if move is None:
            return
        start = self._centre(move.from_square)
        end = self._centre(move.to_square)
        dx = end[0] - start[0]
        dy = end[1] - start[1]
        dist = math.hypot(dx, dy)
        if dist < 1.0:
            return
        ux, uy = dx / dist, dy / dist
        trim_start = self._square * 0.14
        trim_end = self._square * 0.16
        if dist <= trim_start + trim_end:
            sx, sy = start
            ex, ey = end
        else:
            sx, sy = start[0] + ux * trim_start, start[1] + uy * trim_start
            ex, ey = end[0] - ux * trim_end, end[1] - uy * trim_end
        radius = self._square * 0.16
        self.create_oval(
            start[0] - radius,
            start[1] - radius,
            start[0] + radius,
            start[1] + radius,
            fill=self.best_color,
            outline="",
            tags="best",
        )
        self.create_line(
            sx,
            sy,
            ex,
            ey,
            fill=self.best_color,
            width=max(3.0, self._square * 0.105),
            capstyle="round",
            arrow="last",
            arrowshape=(
                self._square * 0.36,
                self._square * 0.44,
                self._square * 0.19,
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
        draw_piece(self, centre_x, centre_y, self._square, piece_type, color, tags=tags)

    def _draw_coordinates(self) -> None:
        size = max(8, int(self._square * 0.175))
        pad = max(2.5, self._square * 0.045)
        font = (self.family, -size, "bold")
        bottom_rank = 7 if self.flipped else 0
        left_file = 7 if self.flipped else 0
        for column in range(8):
            file = 7 - column if self.flipped else column
            x = self._origin[0] + (column + 1) * self._square - pad
            y = self._origin[1] + 8 * self._square - pad
            light = (file + bottom_rank) % 2 == 1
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
            x = self._origin[0] + pad
            y = self._origin[1] + row * self._square + pad
            light = (left_file + rank) % 2 == 1
            self.create_text(
                x,
                y,
                text=str(rank + 1),
                font=font,
                fill=COORD_ON_LIGHT if light else COORD_ON_DARK,
                anchor="nw",
            )
