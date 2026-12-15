"""Tkinter user interface for Simple Chess."""

from __future__ import annotations

import datetime
import io
import queue
import tkinter as tk
from tkinter import filedialog, font as tkfont, messagebox, ttk

import chess
import chess.pgn

from . import __version__, engines, paths
from .board import BoardView, EvalBar, draw_piece
from .engine_service import LEVELS, EngineService, Level
from .explain import explain_move
from .online import OnlineMixin
from .theme import (
    ACCENT,
    ACCENT_DARK,
    CARD_BG,
    CHEAT_ARROW,
    CHEAT_DEPTH,
    CHEAT_SECONDS,
    EDGE,
    FIELD_BG,
    GOOD,
    GOOD_ARROW,
    LIVE_DEPTH,
    LIVE_SECONDS,
    MOVE_MARKS,
    MUTED,
    PIECE_GLYPHS,
    REVIEW_DEPTH,
    REVIEW_SECONDS,
    TEXT,
    WINDOW_BG,
    _classify,
    _move_accuracy,
    _pov_value,
    _score_text,
    _theme,
)


_START_COUNTS = {
    chess.PAWN: 8,
    chess.KNIGHT: 2,
    chess.BISHOP: 2,
    chess.ROOK: 2,
    chess.QUEEN: 1,
}
_PIECE_VALUES = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
}
_CAPTURE_ORDER = (chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT, chess.PAWN)


class ChessApp(OnlineMixin):
    """Owns the game state and connects the board to the engine."""

    def __init__(self, root: tk.Tk, smoke_test: bool = False) -> None:
        self.root = root
        self.smoke_test = smoke_test
        self.base_family = tkfont.nametofont("TkDefaultFont").actual("family")

        self.board = chess.Board()
        self.start_fen: str | None = None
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

        # Cheat: show the best move, and say why it is the best move.
        self.cheat_var = tk.BooleanVar(value=False)
        self.explain_var = tk.BooleanVar(value=False)
        self.cheat_best: chess.Move | None = None

        self._init_online()

        # Score of the position on the screen, in white pawns.
        self.score_cp: int | None = None
        self.score_mate: int | None = None
        self.score_line = ""
        self.score_depth: int | None = None
        self.score_nodes: int | None = None
        self._eval_counter = 0
        self.live_token = 0

        # Review state.
        self.view_ply: int | None = None
        self.review: dict | None = None
        self.review_running = False
        self.review_moves: dict[int, dict] = {}
        self.review_positions: list[chess.Board] = []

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
        self.root.after(60, self._poll_engine)
        self.root.after(120, self._poll_online)
        self.root.bind("<Control-n>", lambda _event: self.new_game())
        self.root.bind("<Control-o>", lambda _event: self.load_pgn())
        self.root.bind("<Control-z>", lambda _event: self.undo())
        self.root.bind("<Control-f>", lambda _event: self.flip_board())
        self.root.bind("<Control-r>", lambda _event: self.start_review())
        self.root.bind("<Left>", self._on_nav_key(lambda: self.step(-1)))
        self.root.bind("<Right>", self._on_nav_key(lambda: self.step(1)))
        self.root.bind("<Home>", self._on_nav_key(lambda: self.go_to_ply(0)))
        self.root.bind("<End>", self._on_nav_key(lambda: self.go_to_ply(len(self.board.move_stack))))
        self.root.bind("<Escape>", self._on_nav_key(lambda: self.go_to_ply(len(self.board.move_stack))))

    # -- construction -------------------------------------------------
    def _build_ui(self) -> None:
        outer = ttk.Frame(self.root, style="Dark.TFrame", padding=14)
        outer.pack(fill="both", expand=True)
        outer.rowconfigure(1, weight=1)
        outer.columnconfigure(0, weight=1)

        header = ttk.Frame(outer, style="Dark.TFrame")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        header.columnconfigure(1, weight=1)
        ttk.Label(
            header,
            text="Simple Chess",
            style="Dark.TLabel",
            font=(self.base_family, 16, "bold"),
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text=f"  version {__version__}",
            style="Dark.TLabel",
            foreground=MUTED,
        ).grid(row=0, column=1, sticky="w")

        body = ttk.Frame(outer, style="Dark.TFrame")
        body.grid(row=1, column=0, sticky="nsew")
        body.rowconfigure(0, weight=1)
        body.columnconfigure(0, weight=1)

        holder = tk.Frame(body, bg=WINDOW_BG)
        holder.grid(row=0, column=0, sticky="nsew")
        holder.bind("<Configure>", self._fit_board)
        self.board_holder = holder
        self.board_view = BoardView(holder, on_click=self.handle_click, on_drop=self.handle_drop)
        self.board_view.place(x=0, y=0, width=560, height=560)
        self.eval_bar = EvalBar(holder)
        self.eval_bar.place(x=0, y=0, width=30, height=560)
        self.top_bar, self.top_dot, self.top_name_var, self.top_cap_var, self.top_adv_var = (
            self._build_player_bar(holder)
        )
        self.bottom_bar, self.bottom_dot, self.bottom_name_var, self.bottom_cap_var, self.bottom_adv_var = (
            self._build_player_bar(holder)
        )

        panel = tk.Frame(
            body,
            bg=CARD_BG,
            padx=16,
            pady=14,
            highlightthickness=1,
            highlightbackground=EDGE,
            highlightcolor=EDGE,
        )
        panel.grid(row=0, column=1, sticky="ns", padx=(16, 0))
        panel.columnconfigure(0, weight=1)
        panel.rowconfigure(3, weight=1)

        self.status_var = tk.StringVar(value="")
        ttk.Label(
            panel,
            textvariable=self.status_var,
            font=(self.base_family, 13, "bold"),
            wraplength=352,
            justify="left",
        ).grid(row=0, column=0, sticky="w")

        self.detail_var = tk.StringVar(value="")
        ttk.Label(
            panel,
            textvariable=self.detail_var,
            style="Muted.TLabel",
            wraplength=352,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(3, 0))

        self._build_engine_bar(panel, row=2)
        self._build_tabs(panel, row=3)
        self._build_footer(panel, row=4)

    def _build_engine_bar(self, panel: tk.Frame, row: int) -> None:
        bar = tk.Frame(panel, bg=FIELD_BG, padx=12, pady=10, highlightthickness=1)
        bar.configure(highlightbackground=EDGE, highlightcolor=EDGE)
        bar.grid(row=row, column=0, sticky="ew", pady=(12, 0))
        bar.columnconfigure(0, weight=1)

        top = tk.Frame(bar, bg=FIELD_BG)
        top.grid(row=0, column=0, sticky="ew")
        top.columnconfigure(0, weight=1)

        self.engine_name_var = tk.StringVar(value="Engine")
        tk.Label(
            top,
            textvariable=self.engine_name_var,
            bg=FIELD_BG,
            fg=TEXT,
            font=(self.base_family, 11, "bold"),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")

        self.engine_score_var = tk.StringVar(value="")
        tk.Label(
            top,
            textvariable=self.engine_score_var,
            bg=FIELD_BG,
            fg=ACCENT,
            font=(self.base_family, 12, "bold"),
            anchor="e",
        ).grid(row=0, column=1, sticky="e")

        self.engine_info_var = tk.StringVar(value="")
        tk.Label(
            bar,
            textvariable=self.engine_info_var,
            bg=FIELD_BG,
            fg=MUTED,
            font=(self.base_family, 9),
            anchor="w",
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))

        self.engine_line_var = tk.StringVar(value="")
        tk.Label(
            bar,
            textvariable=self.engine_line_var,
            bg=FIELD_BG,
            fg="#b9c6d4",
            font=(self.base_family, 9),
            anchor="w",
            justify="left",
            wraplength=320,
        ).grid(row=2, column=0, sticky="w", pady=(3, 0))

    def _build_tabs(self, panel: tk.Frame, row: int) -> None:
        notebook = ttk.Notebook(panel)
        notebook.grid(row=row, column=0, sticky="nsew", pady=(12, 0))
        self.notebook = notebook

        play = ttk.Frame(notebook, padding=10)
        notebook.add(play, text="Play")
        play.columnconfigure(0, weight=1)
        play.columnconfigure(1, weight=1)

        ttk.Label(play, text="Engine").grid(row=0, column=0, columnspan=2, sticky="w")
        engine_row = ttk.Frame(play)
        engine_row.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        engine_row.columnconfigure(0, weight=1)
        self.engine_var = tk.StringVar(value=self.spec.label if self.spec else "No engine")
        self.engine_combo = ttk.Combobox(
            engine_row,
            textvariable=self.engine_var,
            values=[spec.label for spec in self.specs],
            state="readonly",
        )
        self.engine_combo.grid(row=0, column=0, sticky="ew")
        self.engine_combo.bind("<<ComboboxSelected>>", self._on_engine_change)
        ttk.Button(engine_row, text="Scan", width=6, command=self.rescan_engines).grid(
            row=0, column=1, padx=(6, 0)
        )

        ttk.Label(play, text="Strength").grid(row=2, column=0, sticky="w", pady=(10, 0))
        ttk.Label(play, text="Play as").grid(row=2, column=1, sticky="w", padx=(8, 0), pady=(10, 0))
        self.level_var = tk.StringVar(value=self.level.label)
        level_combo = ttk.Combobox(
            play, textvariable=self.level_var, values=[level.label for level in LEVELS], state="readonly"
        )
        level_combo.grid(row=3, column=0, sticky="ew", pady=(2, 0))
        level_combo.bind("<<ComboboxSelected>>", self._on_level_change)
        self.side_var = tk.StringVar(value="White")
        side_combo = ttk.Combobox(
            play, textvariable=self.side_var, values=["White", "Black"], state="readonly"
        )
        side_combo.grid(row=3, column=1, sticky="ew", padx=(8, 0), pady=(2, 0))
        side_combo.bind("<<ComboboxSelected>>", self._on_side_change)

        ttk.Label(play, text="Opponent").grid(row=4, column=0, sticky="w", pady=(10, 0))
        self.opponent_var = tk.StringVar(value="Engine")
        opponent_combo = ttk.Combobox(
            play,
            textvariable=self.opponent_var,
            values=["Engine", "Human (two players)"],
            state="readonly",
        )
        opponent_combo.grid(row=5, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        opponent_combo.bind("<<ComboboxSelected>>", self._on_opponent_change)

        cheat = ttk.Frame(play)
        cheat.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(12, 0))
        cheat.columnconfigure(0, weight=1)
        ttk.Checkbutton(
            cheat,
            text="Cheat: show the best move",
            variable=self.cheat_var,
            command=self._on_cheat_change,
        ).grid(row=0, column=0, sticky="w")
        self.explain_check = ttk.Checkbutton(
            cheat,
            text="Best move explainer",
            variable=self.explain_var,
            command=self._on_explain_change,
        )
        self.explain_check.grid(row=1, column=0, sticky="w", padx=(22, 0))
        self.explain_check.state(["disabled"])
        self.best_move_var = tk.StringVar(value="")
        ttk.Label(
            cheat,
            textvariable=self.best_move_var,
            foreground=ACCENT,
            font=(self.base_family, 10, "bold"),
        ).grid(row=2, column=0, sticky="w", pady=(4, 0))
        self.explain_text_var = tk.StringVar(value="")
        ttk.Label(
            cheat,
            textvariable=self.explain_text_var,
            style="Muted.TLabel",
            wraplength=320,
            justify="left",
        ).grid(row=3, column=0, sticky="w", pady=(2, 0))

        buttons = ttk.Frame(play)
        buttons.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(10, 8))
        for column in range(3):
            buttons.columnconfigure(column, weight=1)
        ttk.Button(buttons, text="New game", style="Accent.TButton", command=self.new_game).grid(
            row=0, column=0, columnspan=2, sticky="ew"
        )
        self.live_button = ttk.Button(buttons, text="Live", command=self.go_live)
        self.live_button.grid(row=0, column=2, sticky="ew", padx=(6, 0))
        self.live_button.state(["disabled"])
        ttk.Button(buttons, text="Undo", command=self.undo).grid(row=1, column=0, sticky="ew", pady=(6, 0))
        ttk.Button(buttons, text="Flip board", command=self.flip_board).grid(
            row=1, column=1, columnspan=2, sticky="ew", padx=(6, 0), pady=(6, 0)
        )

        moves_head = ttk.Frame(play)
        moves_head.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(4, 2))
        moves_head.columnconfigure(0, weight=1)
        ttk.Label(moves_head, text="Moves").grid(row=0, column=0, sticky="w")
        nav = ttk.Frame(moves_head)
        nav.grid(row=0, column=1, sticky="e")
        for col, (text, cmd) in enumerate((
            ("|<", lambda: self.go_to_ply(0)),
            ("<", lambda: self.step(-1)),
            (">", lambda: self.step(1)),
            (">|", self.go_live),
        )):
            ttk.Button(nav, text=text, width=3, command=cmd).grid(
                row=0, column=col, padx=(2 if col else 0, 0)
            )
        moves_frame = ttk.Frame(play)
        moves_frame.grid(row=9, column=0, columnspan=2, sticky="nsew")
        play.rowconfigure(9, weight=1)
        self.moves_text = tk.Text(
            moves_frame,
            width=34,
            height=8,
            wrap="none",
            state="disabled",
            relief="flat",
            borderwidth=0,
            padx=8,
            pady=6,
            bg=FIELD_BG,
            fg=TEXT,
            insertbackground=TEXT,
            selectbackground=ACCENT_DARK,
            selectforeground="#ffffff",
            font=(tkfont.nametofont("TkFixedFont").actual("family"), 11),
            cursor="arrow",
        )
        scroll = ttk.Scrollbar(moves_frame, orient="vertical", command=self.moves_text.yview)
        self.moves_text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.moves_text.pack(side="left", fill="both", expand=True)
        self.moves_text.tag_configure("num", foreground=MUTED)
        self.moves_text.tag_configure("move", foreground=TEXT)
        self.moves_text.tag_configure("start", foreground=MUTED)
        self.moves_text.tag_configure("current", background=ACCENT_DARK, foreground="#ffffff")
        for label, (_mark, colour) in MOVE_MARKS.items():
            self.moves_text.tag_configure(f"mark_{label}", foreground=colour)
        self.moves_text.bind("<Button-1>", self._on_moves_click)
        self.moves_text.bind("<Motion>", self._on_moves_motion)

        self._build_online_tab(notebook)

        review = ttk.Frame(notebook, padding=10)
        notebook.add(review, text="Review")
        self.review_tab = review
        review.columnconfigure(0, weight=1)
        review.rowconfigure(6, weight=1)

        ttk.Label(
            review, text="Check every move with the engine", font=(self.base_family, 11, "bold")
        ).grid(row=0, column=0, sticky="w")
        ttk.Label(
            review,
            text="The engine looks at each position and shows the mistakes.",
            style="Muted.TLabel",
            wraplength=320,
            justify="left",
        ).grid(row=1, column=0, sticky="w", pady=(2, 8))

        self.review_button = ttk.Button(
            review, text="Review game", style="Accent.TButton", command=self.start_review
        )
        self.review_button.grid(row=2, column=0, sticky="ew")
        self.review_progress = ttk.Progressbar(review, mode="determinate", maximum=1, value=0)
        self.review_progress.grid(row=3, column=0, sticky="ew", pady=(8, 0))

        self.accuracy_var = tk.StringVar(value="No review yet.")
        ttk.Label(
            review,
            textvariable=self.accuracy_var,
            font=(self.base_family, 11, "bold"),
            wraplength=320,
            justify="left",
        ).grid(row=4, column=0, sticky="w", pady=(10, 2))

        self.counts_var = tk.StringVar(value="Press Review game to check the moves.")
        ttk.Label(
            review,
            textvariable=self.counts_var,
            style="Muted.TLabel",
            wraplength=320,
            justify="left",
        ).grid(row=5, column=0, sticky="w")

        self.review_text = tk.Text(
            review,
            width=34,
            height=7,
            wrap="word",
            state="disabled",
            relief="flat",
            borderwidth=0,
            padx=8,
            pady=6,
            bg=FIELD_BG,
            fg=TEXT,
            selectbackground=ACCENT_DARK,
            selectforeground="#ffffff",
            font=(self.base_family, 10),
            cursor="arrow",
        )
        self.review_text.grid(row=6, column=0, sticky="nsew", pady=(8, 0))
        self.review_text.tag_configure("head", foreground=MUTED, font=(self.base_family, 9, "bold"))
        for label, (_mark, colour) in MOVE_MARKS.items():
            self.review_text.tag_configure(f"mark_{label}", foreground=colour)
        self.review_text.bind("<Button-1>", self._on_review_click)
        self.review_text.bind("<Motion>", self._on_review_motion)

    def _build_footer(self, panel: tk.Frame, row: int) -> None:
        footer = ttk.Frame(panel)
        footer.grid(row=row, column=0, sticky="ew", pady=(10, 0))
        footer.columnconfigure(0, weight=1)
        footer.columnconfigure(1, weight=1)
        ttk.Button(footer, text="Load PGN", command=self.load_pgn).grid(row=0, column=0, sticky="ew")
        ttk.Button(footer, text="Save PGN", command=self.save_pgn).grid(
            row=0, column=1, sticky="ew", padx=(6, 0)
        )
        ttk.Button(footer, text="Paste FEN", command=self.paste_fen).grid(
            row=1, column=0, sticky="ew", pady=(6, 0)
        )
        ttk.Button(footer, text="Copy FEN", command=self.copy_fen).grid(
            row=1, column=1, sticky="ew", padx=(6, 0), pady=(6, 0)
        )

    def _build_player_bar(self, holder: tk.Frame):
        bar = tk.Frame(
            holder,
            bg=CARD_BG,
            padx=10,
            pady=4,
            highlightthickness=1,
            highlightbackground=EDGE,
        )
        dot = tk.Label(bar, text="\u25cf", bg=CARD_BG, fg=MUTED, font=(self.base_family, 10))
        dot.pack(side="left")
        name_var = tk.StringVar(value="")
        tk.Label(
            bar,
            textvariable=name_var,
            bg=CARD_BG,
            fg=TEXT,
            font=(self.base_family, 10, "bold"),
        ).pack(side="left", padx=(6, 8))
        cap_var = tk.StringVar(value="")
        tk.Label(
            bar,
            textvariable=cap_var,
            bg=CARD_BG,
            fg=MUTED,
            font=(self.board_view.family if hasattr(self, "board_view") else self.base_family, 12),
        ).pack(side="left")
        adv_var = tk.StringVar(value="")
        tk.Label(
            bar,
            textvariable=adv_var,
            bg=CARD_BG,
            fg=GOOD,
            font=(self.base_family, 9, "bold"),
        ).pack(side="right")
        bar.place(x=0, y=0, width=560, height=30)
        return bar, dot, name_var, cap_var, adv_var

    def _fit_board(self, event: tk.Event) -> None:
        """Keep the board square, centred, with eval bar and player bars."""
        bar_width, gap = 30, 10
        player_h, player_gap = 30, 8
        avail_h = event.height - 2 * (player_h + player_gap)
        size = int(max(220, min(event.width - bar_width - gap, avail_h)))
        total_w = size + bar_width + gap
        total_h = size + 2 * (player_h + player_gap)
        x = max(0, (event.width - total_w) // 2)
        y = max(0, (event.height - total_h) // 2)
        self.top_bar.place_configure(x=x, y=y, width=total_w, height=player_h)
        board_y = y + player_h + player_gap
        self.eval_bar.place_configure(x=x, y=board_y, width=bar_width, height=size)
        self.board_view.place_configure(x=x + bar_width + gap, y=board_y, width=size, height=size)
        self.bottom_bar.place_configure(
            x=x, y=board_y + size + player_gap, width=total_w, height=player_h
        )

    @staticmethod
    def _on_nav_key(callback):
        def handler(event: tk.Event) -> None:
            if isinstance(event.widget, (tk.Entry, ttk.Entry, tk.Text)):
                return
            callback()
        return handler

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
                self._refresh_engine_bar()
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
        self._refresh_engine_bar()

    # -- game flow ----------------------------------------------------
    def new_game(self, force: bool = False) -> None:
        if self._online_running() and not force:
            messagebox.showinfo(
                "Online game",
                "Resign the Lichess game before you start a local game.",
                parent=self.root,
            )
            return
        if not force:
            self.online_game = None
        self.token += 1
        self.pending_token = None
        self.engine_thinking = False
        self.board = chess.Board()
        self.start_fen = None
        self.selected = None
        self.targets = set()
        self.last_move = None
        self.start_date = datetime.date.today().strftime("%Y.%m.%d")
        self.error_shown = False
        self.view_ply = None
        self.live_token = 0
        self.score_cp = None
        self.score_mate = None
        self.score_line = ""
        self.score_depth = None
        self.score_nodes = None
        self.cheat_best = None
        self.research_best = None
        self._reset_review()
        self.board_view.flipped = self.human_color == chess.BLACK
        self._refresh()
        self._maybe_engine_move()

    def flip_board(self) -> None:
        self.board_view.flipped = not self.board_view.flipped
        self._refresh()

    def undo(self) -> None:
        if self._online_running():
            self.detail_var.set("You cannot take back a move in an online game.")
            return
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
        self.view_ply = None
        self.score_cp = None
        self.score_mate = None
        self.score_line = ""
        self.score_depth = None
        self.score_nodes = None
        self.cheat_best = None
        self.research_best = None
        for ply in list(self.review_moves):
            if ply >= len(self.board.move_stack):
                del self.review_moves[ply]
        self._refresh()
        if self.engine_enabled and self.board.turn != self.human_color and not self.board.is_game_over():
            self._maybe_engine_move()
        else:
            self._request_live_eval()

    def _human_to_move(self) -> bool:
        if self._online_running():
            return self.board.turn == self.online_game.get("color")
        return not self.engine_enabled or self.board.turn == self.human_color

    def _locked(self) -> bool:
        if self._online_running():
            return self.board.turn != self.online_game.get("color") or self.board.is_game_over()
        return (
            self.board.is_game_over()
            or self.engine_thinking
            or self.view_ply is not None
            or self.review_running
        )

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
        if self._online_running() and self.board.turn != self.online_game.get("color"):
            return
        self.board.push(move)
        self.last_move = move
        self.selected = None
        self.targets = set()
        self.view_ply = None
        self.cheat_best = None
        self.research_best = None
        self._refresh(animate=move)
        if self._online_running():
            self._send_online_move(move)
            return
        self._maybe_engine_move()
        if not self.engine_enabled:
            self._request_live_eval()

    def _maybe_engine_move(self) -> None:
        if self._online_running():
            return
        if not self.engine_enabled or self.spec is None or self.review_running:
            return
        if self.board.turn == self.human_color or self.board.is_game_over():
            self._request_live_eval()
            return
        self.token += 1
        self.pending_token = self.token
        self.engine_thinking = True
        self.service.think(self.board, self.pending_token, self.level)
        self._refresh()

    def _ask_promotion(self):
        dialog = tk.Toplevel(self.root, bg=CARD_BG)
        dialog.title("Promote")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        chosen: list[int | None] = [None]
        turn = self.board.turn
        tk.Label(
            dialog, text="Choose promotion piece", bg=CARD_BG, fg=TEXT, font=(self.base_family, 11, "bold")
        ).pack(padx=20, pady=(16, 8))
        row = tk.Frame(dialog, bg=CARD_BG)
        row.pack(padx=18, pady=(0, 14))

        def pick(value: int) -> None:
            chosen[0] = value
            dialog.destroy()

        for piece, name, key in (
            (chess.QUEEN, "Queen", "q"),
            (chess.ROOK, "Rook", "r"),
            (chess.BISHOP, "Bishop", "b"),
            (chess.KNIGHT, "Knight", "n"),
        ):
            cell = tk.Frame(row, bg=CARD_BG)
            cell.pack(side="left", padx=4)
            canvas = tk.Canvas(
                cell,
                width=62,
                height=62,
                bg=FIELD_BG,
                highlightthickness=1,
                highlightbackground=EDGE,
                cursor="hand2",
            )
            canvas.pack()
            draw_piece(canvas, 31, 31, 56, piece, turn)
            lbl = tk.Label(cell, text=name, bg=CARD_BG, fg=MUTED, font=(self.base_family, 9))
            lbl.pack(pady=(4, 0))
            for widget in (canvas, lbl):
                widget.bind("<Button-1>", lambda _e, v=piece: pick(v))
                widget.bind(
                    "<Enter>",
                    lambda _e, c=canvas, l=lbl: (
                        c.configure(bg="#2d3745", highlightbackground=ACCENT),
                        l.configure(fg=TEXT),
                    ),
                )
                widget.bind(
                    "<Leave>",
                    lambda _e, c=canvas, l=lbl: (
                        c.configure(bg=FIELD_BG, highlightbackground=EDGE),
                        l.configure(fg=MUTED),
                    ),
                )
            dialog.bind(key, lambda _e, v=piece: pick(v))
            dialog.bind(key.upper(), lambda _e, v=piece: pick(v))

        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        dialog.protocol("WM_DELETE_WINDOW", dialog.destroy)
        dialog.update_idletasks()
        rx = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - dialog.winfo_width()) // 2)
        ry = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dialog.winfo_height()) // 2)
        dialog.geometry(f"+{rx}+{ry}")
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
        self.root.after(40, self._poll_engine)

    def _handle_event(self, event: tuple) -> None:
        kind = event[0]
        if kind == "ready":
            _, key, name = event
            if self.spec is not None and key == self.spec.key:
                self.connected_name = name
                self.detail_var.set(name)
                self._refresh_engine_bar()
                self._request_live_eval()
            return
        if kind == "error":
            _, title, message = event
            self.engine_thinking = False
            self.pending_token = None
            self.detail_var.set(f"{title}: {message}")
            self._update_status()
            self._refresh_engine_bar()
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
            _, token, depth, nodes, centipawns, mate, line = event
            if token != self.pending_token:
                return
            self.score_depth = depth
            self.score_nodes = nodes
            if centipawns is not None or mate is not None:
                self.score_cp, self.score_mate = centipawns, mate
                self.score_line = line
            self._refresh_engine_bar()
            if self.view_ply is None:
                self.eval_bar.set_position(self.score_cp, self.score_mate)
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
            return
        if kind == "eval":
            _, token, centipawns, mate, line = event
            if self.review_running and self.review is not None and token == self.review["token"]:
                self._on_review_eval(centipawns, mate, line)
                return
            if token == self.live_token:
                if centipawns is None and mate is None:
                    self._refresh_engine_bar()
                    return
                self.score_cp, self.score_mate = centipawns, mate
                self.score_line = line
                self.score_depth = None
                self.score_nodes = None
                self._set_cheat_move(line)
                self._refresh_engine_bar()
                if self.view_ply is None:
                    self.eval_bar.set_position(self.score_cp, self.score_mate)
            return

    def _request_live_eval(self) -> None:
        if self._online_running():
            return
        if self.spec is None or self.review_running or self.engine_thinking:
            return
        if self.board.is_game_over():
            return
        self._eval_counter += 1
        self.live_token = self._eval_counter
        deep = self.cheat_var.get() or self.research_var.get()
        seconds = CHEAT_SECONDS if deep else LIVE_SECONDS
        depth = CHEAT_DEPTH if deep else LIVE_DEPTH
        self.service.evaluate(self.board, self.live_token, seconds, depth, 20)

    # -- cheat and best move explainer ---------------------------------
    def _on_cheat_change(self) -> None:
        """The cheat switch also opens and closes the explainer."""
        if self.cheat_var.get() and self._online_running():
            self.cheat_var.set(False)
            self.explain_check.state(["disabled"])
            self.cheat_best = None
            self._update_cheat()
            self.detail_var.set("Lichess forbids engine help in online games.")
            messagebox.showinfo(
                "Fair play", "The cheat is off while you play on Lichess.", parent=self.root
            )
            return
        if self.cheat_var.get():
            self.explain_check.state(["!disabled"])
            self.cheat_best = None
            self._request_live_eval()
        else:
            self.explain_check.state(["disabled"])
            self.cheat_best = None
        self._update_cheat()

    def _on_explain_change(self) -> None:
        self._update_cheat()

    def _set_cheat_move(self, line: str) -> None:
        """Read the first move of the engine line and show it."""
        if not line or not (self.cheat_var.get() or self.research_var.get()):
            return
        try:
            move = self.board.parse_san(line.split()[0])
        except (ValueError, AssertionError):
            return
        if move in self.board.legal_moves:
            if self.cheat_var.get():
                self.cheat_best = move
            if self.research_var.get():
                self.research_best = move
            self._update_cheat()

    def _update_cheat(self) -> None:
        """Draw the arrow and fill the reason text, or clear both."""
        arrow_color = CHEAT_ARROW
        move = self.cheat_best if self.cheat_var.get() else None
        if move is None and self.research_var.get():
            move = self.research_best
        review_arrow = False
        if self.view_ply is not None:
            move = self._best_move(self.view_ply) if self.review is not None else None
            if move is not None:
                arrow_color = GOOD_ARROW
                review_arrow = True
        elif self.board.is_game_over():
            move = None
        board = self._shown_board()
        san = ""
        if move is not None:
            try:
                san = board.san(move)
            except ValueError:
                move = None
        self.board_view.set_best_move(move, color=arrow_color)
        if move is None or review_arrow:
            self.best_move_var.set("")
            self.explain_text_var.set("")
            return
        self.best_move_var.set(f"Best move: {san}")
        if self.cheat_var.get() and self.explain_var.get():
            self.explain_text_var.set(
                explain_move(board, move, self.score_cp, self.score_mate)
            )
        else:
            self.explain_text_var.set("")

    # -- game review ---------------------------------------------------
    def start_review(self) -> None:
        if self.spec is None:
            messagebox.showinfo("No engine", "Add an engine before you review a game.", parent=self.root)
            return
        if self.review_running:
            return
        if self._online_running():
            self.detail_var.set("Finish the online game before you review a game.")
            return
        if self.engine_thinking:
            self.detail_var.set("Wait until the engine has moved, then review.")
            return
        if len(self.board.move_stack) < 2:
            self.detail_var.set("Play at least two moves before you review the game.")
            return

        board = chess.Board(self.start_fen) if self.start_fen else chess.Board()
        positions = [board.copy(stack=False)]
        for move in self.board.move_stack:
            board.push(move)
            positions.append(board.copy(stack=False))

        self._eval_counter += 1
        self.review = {
            "positions": positions,
            "scores": {},
            "lines": {},
            "next": 0,
            "total": len(positions),
            "token": self._eval_counter,
        }
        self.review_positions = positions
        self.review_running = True
        self.view_ply = None
        self.review_moves = {}
        self.review_button.state(["disabled"])
        self.review_progress.configure(maximum=len(positions), value=0)
        self.accuracy_var.set("Working...")
        self.counts_var.set(f"0 of {len(positions)} positions done.")
        self._clear_text(self.review_text)
        self.notebook.select(self.review_tab)
        self._update_moves()
        self._refresh()
        self._request_review_position()

    def _request_review_position(self) -> None:
        review = self.review
        if review is None or not self.review_running:
            return
        index = review["next"]
        if index >= review["total"]:
            self._finish_review()
            return
        self._eval_counter += 1
        review["token"] = self._eval_counter
        self.service.evaluate(
            review["positions"][index], review["token"], REVIEW_SECONDS, REVIEW_DEPTH, 20
        )

    def _on_review_eval(self, centipawns, mate, line: str) -> None:
        review = self.review
        if review is None:
            return
        index = review["next"]
        if centipawns is not None or mate is not None:
            review["scores"][index] = (centipawns, mate)
            review["lines"][index] = line
        review["next"] += 1
        self.review_progress.configure(value=review["next"])
        self.counts_var.set(f"{review['next']} of {review['total']} positions done.")
        if review["next"] >= review["total"]:
            self._finish_review()
            return
        self.root.after(1, self._request_review_position)

    def _finish_review(self) -> None:
        review = self.review
        self.review_running = False
        self.review_button.state(["!disabled"])
        if review is None:
            return
        scores = review["scores"]
        lines = review["lines"]
        positions = review["positions"]
        moves: dict[int, dict] = {}
        counts = {
            chess.WHITE: {"Inaccuracy": 0, "Mistake": 0, "Blunder": 0},
            chess.BLACK: {"Inaccuracy": 0, "Mistake": 0, "Blunder": 0},
        }
        accuracy = {chess.WHITE: [], chess.BLACK: []}

        for index, move in enumerate(self.board.move_stack):
            before = scores.get(index)
            after = scores.get(index + 1)
            if before is None or after is None:
                continue
            mover = positions[index].turn
            before_value = _pov_value(before[0], before[1], mover)
            after_value = _pov_value(after[0], after[1], mover)
            loss = max(0.0, before_value - after_value)
            best = self._best_move(index)
            label = _classify(loss, best, move)
            accuracy[mover].append(_move_accuracy(before_value, after_value))
            if label in counts[mover]:
                counts[mover][label] += 1
            moves[index] = {
                "label": label,
                "loss": loss,
                "line": lines.get(index, ""),
                "best": best,
                "mover": mover,
            }

        self.review_moves = moves
        if not moves:
            self.accuracy_var.set("No review.")
            self.counts_var.set("The engine did not answer. Try again.")
            self._update_moves()
            self._refresh()
            return

        white = accuracy[chess.WHITE]
        black = accuracy[chess.BLACK]
        white_accuracy = sum(white) / len(white) if white else 0.0
        black_accuracy = sum(black) / len(black) if black else 0.0
        self.accuracy_var.set(
            f"White {white_accuracy:.0f}%    Black {black_accuracy:.0f}% accuracy"
        )
        self.counts_var.set(self._counts_text(counts, len(moves)))

        self._fill_review_text()
        self._update_moves()
        self._refresh()
        self.detail_var.set("Review ready. Click a move to see it.")

    def _best_move(self, index: int) -> "chess.Move | None":
        review = self.review
        if review is None:
            return None
        line = review["lines"].get(index, "")
        if not line:
            return None
        positions = review["positions"]
        if index >= len(positions):
            return None
        board = positions[index]
        try:
            return board.parse_san(line.split()[0])
        except (ValueError, AssertionError):
            return None

    @staticmethod
    def _counts_text(counts: dict, total: int) -> str:
        parts = []
        for colour, name in ((chess.WHITE, "White"), (chess.BLACK, "Black")):
            found = counts[colour]
            parts.append(
                f"{name}: {found['Blunder']} blunders, {found['Mistake']} mistakes, "
                f"{found['Inaccuracy']} inaccuracies"
            )
        return "\n".join(parts) + f"\n{total} moves checked."

    def _fill_review_text(self) -> None:
        text = self.review_text
        self._clear_text(text)
        text.configure(state="normal")
        text.insert("end", "KEY MOMENTS\n", ("head",))
        weak = [
            index
            for index, info in sorted(self.review_moves.items())
            if info["label"] in ("Inaccuracy", "Mistake", "Blunder")
        ]
        if not weak:
            text.insert("end", "The engine found no weak move.\n")
        for index in weak:
            info = self.review_moves[index]
            san = self._san_of(index)
            _mark, colour = MOVE_MARKS[info["label"]]
            if info["mover"] == chess.WHITE:
                prefix = f"{index // 2 + 1}. "
            else:
                prefix = f"{index // 2 + 1}... "
            tags = [f"ply_{index + 1}", f"mark_{info['label']}"]
            text.insert("end", f"{prefix}{san}", tags)
            extra = f" ({info['loss'] / 100:.2f} pawns"
            best = info.get("best")
            if best is not None and index < len(self.review_positions):
                try:
                    best_san = self.review_positions[index].san(best)
                    if best_san != san:
                        extra += f" \u00b7 best {best_san}"
                except ValueError:
                    pass
            extra += ")\n"
            text.insert(
                "end",
                f"  {info['label'].lower()}{extra}",
                ("muted",),
            )
        text.tag_configure("muted", foreground=MUTED)
        text.configure(state="disabled")

    def _san_of(self, index: int) -> str:
        replay = chess.Board(self.start_fen) if self.start_fen else chess.Board()
        for position, move in enumerate(self.board.move_stack[: index + 1]):
            try:
                san = replay.san(move)
            except ValueError:
                san = move.uci()
            replay.push(move)
            if position == index:
                return san
        return ""

    def _reset_review(self) -> None:
        self.review = None
        self.review_running = False
        self.review_moves = {}
        self.review_positions = []
        self.view_ply = None
        if not hasattr(self, "review_progress"):
            return
        self.review_progress.configure(maximum=1, value=0)
        self.review_button.state(["!disabled"])
        self.accuracy_var.set("No review yet.")
        self.counts_var.set("Press Review game to check the moves.")
        self._clear_text(self.review_text)

    @staticmethod
    def _clear_text(widget: tk.Text) -> None:
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.configure(state="disabled")

    # -- browsing the game ---------------------------------------------
    def step(self, delta: int) -> None:
        total = len(self.board.move_stack)
        current = total if self.view_ply is None else self.view_ply
        self.go_to_ply(current + delta)

    def go_live(self) -> None:
        self.go_to_ply(len(self.board.move_stack))

    def go_to_ply(self, ply: int) -> None:
        total = len(self.board.move_stack)
        ply = max(0, min(int(ply), total))
        self.view_ply = None if ply >= total else ply
        self.live_button.state(["!disabled"] if self.view_ply is not None else ["disabled"])
        self._refresh()

    def _shown_board(self) -> chess.Board:
        if self.view_ply is None:
            return self.board
        board = chess.Board(self.start_fen) if self.start_fen else chess.Board()
        for move in self.board.move_stack[: self.view_ply]:
            board.push(move)
        return board

    def _shown_last_move(self) -> "chess.Move | None":
        if self.view_ply is None:
            return self.last_move
        if self.view_ply == 0:
            return None
        return self.board.move_stack[self.view_ply - 1]

    def _shown_score(self) -> tuple[int | None, int | None] | None:
        if self.view_ply is None:
            if self.score_cp is None and self.score_mate is None:
                return None
            return self.score_cp, self.score_mate
        if self.review is None:
            return None
        return self.review["scores"].get(self.view_ply)

    def _on_moves_click(self, event: tk.Event) -> None:
        index = self.moves_text.index(f"@{event.x},{event.y}")
        for tag in self.moves_text.tag_names(index):
            if tag.startswith("ply_"):
                self.go_to_ply(int(tag[4:]))
                return

    def _on_moves_motion(self, event: tk.Event) -> None:
        index = self.moves_text.index(f"@{event.x},{event.y}")
        over = any(tag.startswith("ply_") for tag in self.moves_text.tag_names(index))
        self.moves_text.configure(cursor="hand2" if over else "arrow")

    def _on_review_click(self, event: tk.Event) -> None:
        index = self.review_text.index(f"@{event.x},{event.y}")
        for tag in self.review_text.tag_names(index):
            if tag.startswith("ply_"):
                self.go_to_ply(int(tag[4:]))
                return

    def _on_review_motion(self, event: tk.Event) -> None:
        index = self.review_text.index(f"@{event.x},{event.y}")
        over = any(tag.startswith("ply_") for tag in self.review_text.tag_names(index))
        self.review_text.configure(cursor="hand2" if over else "arrow")

    # -- display --------------------------------------------------------
    def _refresh(self, animate: "chess.Move | None" = None) -> None:
        board = self._shown_board()
        checked_king = board.king(board.turn) if board.is_check() else None
        self.board_view.set_position(
            board,
            self.selected if self.view_ply is None else None,
            self.targets if self.view_ply is None else set(),
            self._shown_last_move(),
            checked_king,
            animate if self.view_ply is None else None,
        )
        self.eval_bar.set_flipped(self.board_view.flipped)
        self._update_player_bars(board)
        self._update_moves()
        self._update_status()
        score = self._shown_score()
        if score is None:
            self.eval_bar.set_neutral()
        else:
            self.eval_bar.set_position(score[0], score[1])
        self._refresh_engine_bar()
        self._refresh_online_button()
        self._update_cheat()

    def _refresh_engine_bar(self) -> None:
        name = self.connected_name or (self.spec.label.strip() if self.spec else "No engine")
        self.engine_name_var.set(name)
        score = self._shown_score()
        self.engine_score_var.set("" if score is None else _score_text(score[0], score[1]))

        parts = []
        if self.review_running:
            parts.append("checking the game")
        elif self.engine_thinking:
            parts.append("thinking")
        elif self.view_ply is not None:
            parts.append(f"move {self.view_ply}")
        else:
            parts.append("ready")
        if self.view_ply is None:
            if self.score_depth:
                parts.append(f"depth {self.score_depth}")
            if self.score_nodes:
                parts.append(f"{self.score_nodes / 1000:.0f}k nodes")
        self.engine_info_var.set("  \u00b7  ".join(parts))

        line = ""
        if self.review is not None and self.view_ply is not None:
            line = self.review["lines"].get(self.view_ply, "")
        elif self.view_ply is None:
            line = self.score_line
        self.engine_line_var.set(line)

    def _update_status(self) -> None:
        if self.view_ply is not None:
            total = len(self.board.move_stack)
            hint = "Use arrow keys to step. Press Esc for the live game."
            if self.view_ply == 0:
                self.status_var.set("Start position")
            else:
                san = self._san_of(self.view_ply - 1)
                info = self.review_moves.get(self.view_ply - 1)
                text = f"Move {self.view_ply} of {total}: {san}"
                if info is not None:
                    text += f"  ({info['label']})"
                    best = info.get("best")
                    if best is not None and self.view_ply - 1 < len(self.review_positions):
                        try:
                            best_san = self.review_positions[self.view_ply - 1].san(best)
                            if best_san != san:
                                hint = f"Best was {best_san} ({info['loss'] / 100:.2f} pawns lost)."
                        except ValueError:
                            pass
                self.status_var.set(text)
            self.detail_var.set(hint)
            return

        if self.online_game is not None and not self.online_game.get("running"):
            self.status_var.set(self.online_game.get("result") or "The online game is over.")
            return

        if self._online_running():
            board = self.board
            if board.turn == self.online_game.get("color"):
                self.status_var.set("Your move.")
            else:
                opponent = self.online_game.get("opponent") or "the opponent"
                who = "White" if board.turn == chess.WHITE else "Black"
                self.status_var.set(f"{who} to move. Waiting for {opponent}.")
            if board.is_check():
                self.status_var.set(self.status_var.get() + " Check!")
            return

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

    def _update_player_bars(self, board: chess.Board) -> None:
        if not hasattr(self, "top_bar"):
            return
        engine_name = self.connected_name or (self.spec.label.strip() if self.spec else "Engine")
        if self.online_game is not None:
            white_name = self.online_game.get("white_name") or "White"
            black_name = self.online_game.get("black_name") or "Black"
        elif self.engine_enabled:
            white_name = "You (White)" if self.human_color == chess.WHITE else f"{engine_name} (White)"
            black_name = "You (Black)" if self.human_color == chess.BLACK else f"{engine_name} (Black)"
        else:
            white_name = "White"
            black_name = "Black"

        # Compute material and captured pieces for each side.
        counts = {chess.WHITE: {}, chess.BLACK: {}}
        mat = {chess.WHITE: 0, chess.BLACK: 0}
        for piece in board.piece_map().values():
            if piece.piece_type == chess.KING:
                continue
            counts[piece.color][piece.piece_type] = counts[piece.color].get(piece.piece_type, 0) + 1
            mat[piece.color] += _PIECE_VALUES.get(piece.piece_type, 0)

        cap_by_white = "".join(
            PIECE_GLYPHS[p] * max(0, _START_COUNTS[p] - counts[chess.BLACK].get(p, 0))
            for p in _CAPTURE_ORDER
        )
        cap_by_black = "".join(
            PIECE_GLYPHS[p] * max(0, _START_COUNTS[p] - counts[chess.WHITE].get(p, 0))
            for p in _CAPTURE_ORDER
        )
        diff = mat[chess.WHITE] - mat[chess.BLACK]
        white_adv = f"+{diff}" if diff > 0 else ""
        black_adv = f"+{-diff}" if diff < 0 else ""

        game_over = board.is_game_over() or (
            self.online_game is not None and not self.online_game.get("running")
        )
        white_turn = (not game_over) and board.turn == chess.WHITE
        black_turn = (not game_over) and board.turn == chess.BLACK

        if self.board_view.flipped:
            top = (white_name, cap_by_white, white_adv, white_turn)
            bot = (black_name, cap_by_black, black_adv, black_turn)
        else:
            top = (black_name, cap_by_black, black_adv, black_turn)
            bot = (white_name, cap_by_white, white_adv, white_turn)

        self.top_name_var.set(top[0])
        self.top_cap_var.set(top[1])
        self.top_adv_var.set(top[2])
        self.top_dot.configure(fg=GOOD if top[3] else MUTED)

        self.bottom_name_var.set(bot[0])
        self.bottom_cap_var.set(bot[1])
        self.bottom_adv_var.set(bot[2])
        self.bottom_dot.configure(fg=GOOD if bot[3] else MUTED)

    def _update_moves(self) -> None:
        text = self.moves_text
        replay = chess.Board(self.start_fen) if self.start_fen else chess.Board()
        moves: list[tuple[int, int, str]] = []
        for index, move in enumerate(self.board.move_stack):
            mover = replay.turn
            try:
                san = replay.san(move)
            except ValueError:
                san = move.uci()
            replay.push(move)
            moves.append((index, mover, san))

        text.configure(state="normal")
        text.delete("1.0", "end")
        text.insert("end", "Start position\n", ("start", "ply_0"))
        if replay.turn == chess.BLACK and not moves and self.start_fen:
            text.insert("end", "Black to move from FEN\n", ("start",))
        offset = 1 if (self.start_fen and chess.Board(self.start_fen).turn == chess.BLACK) else 0
        idx = 0
        if offset and moves:
            number = 1
            text.insert("end", f"{number:>3}. {'...':<10}", ("num",))
            self._insert_move(text, moves[0])
            text.insert("end", "\n")
            idx = 1
        while idx < len(moves):
            number = (idx + offset) // 2 + 1
            text.insert("end", f"{number:>3}. ", ("num",))
            self._insert_move(text, moves[idx])
            text.insert("end", "   ")
            if idx + 1 < len(moves):
                self._insert_move(text, moves[idx + 1])
            text.insert("end", "\n")
            idx += 2
        text.configure(state="disabled")
        if self.view_ply is not None:
            ranges = text.tag_ranges("current")
            if ranges:
                text.see(ranges[0])
            elif self.view_ply == 0:
                text.see("1.0")
        else:
            text.see("end")

    def _insert_move(self, text: tk.Text, item: tuple[int, int, str]) -> None:
        index, _mover, san = item
        tags = ["move", f"ply_{index + 1}"]
        if self.view_ply is not None and self.view_ply == index + 1:
            tags.append("current")
        text.insert("end", f"{san:<7}", tuple(tags))
        info = self.review_moves.get(index)
        if info is None:
            text.insert("end", "   ")
        else:
            mark, _colour = MOVE_MARKS[info["label"]]
            text.insert("end", f"{mark:<3}", (f"mark_{info['label']}",))

    # -- files and clipboard -------------------------------------------
    def load_pgn(self) -> None:
        if self._online_running():
            messagebox.showinfo(
                "Online game",
                "Finish the Lichess game before loading a PGN.",
                parent=self.root,
            )
            return
        path = filedialog.askopenfilename(
            parent=self.root,
            title="Open PGN game",
            filetypes=[("PGN files", "*.pgn"), ("All files", "*")],
        )
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                content = handle.read()
        except OSError as exc:
            messagebox.showerror("Could not open PGN", str(exc), parent=self.root)
            return
        game = chess.pgn.read_game(io.StringIO(content))
        if game is None:
            messagebox.showerror("Invalid PGN", "No chess game was found in that file.", parent=self.root)
            return
        start_board = game.board()
        fen = start_board.fen()
        self.online_game = None
        self.token += 1
        self.pending_token = None
        self.engine_thinking = False
        self.start_fen = None if fen == chess.STARTING_FEN else fen
        self.board = start_board
        for move in game.mainline_moves():
            self.board.push(move)
        self.selected = None
        self.targets = set()
        self.last_move = self.board.peek() if self.board.move_stack else None
        self.view_ply = None
        self.score_cp = None
        self.score_mate = None
        self.score_line = ""
        self.score_depth = None
        self.score_nodes = None
        self.cheat_best = None
        self.research_best = None
        self._reset_review()
        self._refresh()
        self.detail_var.set(f"Loaded {path}")
        self._request_live_eval()

    def paste_fen(self) -> None:
        if self._online_running():
            messagebox.showinfo(
                "Online game",
                "Finish the Lichess game before loading a FEN.",
                parent=self.root,
            )
            return
        initial = ""
        try:
            clip = self.root.clipboard_get()
            if isinstance(clip, str) and len(clip.strip()) <= 120:
                initial = clip.strip()
        except tk.TclError:
            pass

        dialog = tk.Toplevel(self.root, bg=CARD_BG)
        dialog.title("Load FEN position")
        dialog.transient(self.root)
        dialog.resizable(False, False)
        tk.Label(
            dialog, text="Enter or paste a FEN string", bg=CARD_BG, fg=TEXT, font=(self.base_family, 10, "bold")
        ).pack(anchor="w", padx=16, pady=(14, 6))
        fen_var = tk.StringVar(value=initial)
        entry = tk.Entry(
            dialog,
            textvariable=fen_var,
            width=54,
            bg=FIELD_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=EDGE,
            highlightcolor=ACCENT,
        )
        entry.pack(padx=16, pady=(0, 10), ipady=5)
        entry.select_range(0, "end")
        err_var = tk.StringVar(value="")
        tk.Label(dialog, textvariable=err_var, bg=CARD_BG, fg="#ef7b7b", font=(self.base_family, 9)).pack(
            anchor="w", padx=16
        )
        result_board: list[chess.Board | None] = [None]

        def apply_fen(_event=None) -> None:
            raw = fen_var.get().strip()
            if not raw:
                err_var.set("Paste a FEN string first.")
                return
            try:
                candidate = chess.Board(raw)
            except ValueError as exc:
                err_var.set(f"Invalid FEN: {exc}")
                return
            result_board[0] = candidate
            dialog.destroy()

        btns = ttk.Frame(dialog)
        btns.pack(fill="x", padx=16, pady=(6, 14))
        ttk.Button(btns, text="Cancel", command=dialog.destroy).pack(side="right")
        ttk.Button(btns, text="Load", style="Accent.TButton", command=apply_fen).pack(
            side="right", padx=(0, 6)
        )
        dialog.bind("<Return>", apply_fen)
        dialog.bind("<Escape>", lambda _e: dialog.destroy())
        dialog.update_idletasks()
        rx = self.root.winfo_rootx() + max(0, (self.root.winfo_width() - dialog.winfo_width()) // 2)
        ry = self.root.winfo_rooty() + max(0, (self.root.winfo_height() - dialog.winfo_height()) // 2)
        dialog.geometry(f"+{rx}+{ry}")
        dialog.grab_set()
        entry.focus_set()
        self.root.wait_window(dialog)

        loaded = result_board[0]
        if loaded is None:
            return
        self.online_game = None
        self.token += 1
        self.pending_token = None
        self.engine_thinking = False
        fen = loaded.fen()
        self.start_fen = None if fen == chess.STARTING_FEN else fen
        self.board = loaded
        self.selected = None
        self.targets = set()
        self.last_move = None
        self.view_ply = None
        self.score_cp = None
        self.score_mate = None
        self.score_line = ""
        self.score_depth = None
        self.score_nodes = None
        self.cheat_best = None
        self.research_best = None
        self._reset_review()
        self._refresh()
        self.detail_var.set("FEN position loaded.")
        self._maybe_engine_move()

    def save_pgn(self) -> None:
        game = chess.pgn.Game()
        if self.start_fen:
            game.setup(chess.Board(self.start_fen))
        engine_name = self.connected_name or (self.spec.label.strip() if self.spec else "Engine")
        if self.online_game is not None:
            game.headers["Event"] = "Lichess game"
            game.headers["Site"] = "lichess.org"
        else:
            game.headers["Event"] = "Simple Chess game"
            game.headers["Site"] = "Simple Chess"
        game.headers["Date"] = self.start_date
        game.headers["Round"] = "-"
        if self.online_game is not None:
            game.headers["White"] = self.online_game.get("white_name") or "White"
            game.headers["Black"] = self.online_game.get("black_name") or "Black"
        elif self.engine_enabled:
            human = "Player"
            game.headers["White"] = human if self.human_color == chess.WHITE else engine_name
            game.headers["Black"] = human if self.human_color == chess.BLACK else engine_name
        else:
            game.headers["White"] = "Player 1"
            game.headers["Black"] = "Player 2"
        online_result = self.online_game.get("result_code") if self.online_game is not None else None
        game.headers["Result"] = online_result or self.board.result()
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
        self.online_stop.set()
        for stream in (self.online_stream, self.online_event_stream):
            if stream is not None:
                stream.close()
        self.service.quit()
        self.root.destroy()


def run(smoke_test: bool = False) -> None:
    """Open the window and run the program."""
    root = tk.Tk(className="SimpleChess")
    root.title(f"{paths.APP_NAME} {__version__}")
    root.minsize(1000, 700)
    root.geometry("1120x780")
    _theme(root)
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
