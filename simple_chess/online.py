"""The Online tab: play real games on Lichess.

The game runs on lichess.org, so the program only draws the board and moves the
pieces.  Chess.com has no public API for play, so that part only opens the site.
"""

from __future__ import annotations

import queue
import threading
import time
import tkinter as tk
import webbrowser
from tkinter import messagebox, ttk

import chess

from . import lichess
from .lichess import LichessClient, LichessError
from .theme import ACCENT, CHEAT_DEPTH, CHEAT_SECONDS, EDGE, FIELD_BG, TEXT


def clock_text(milliseconds: int) -> str:
    """Write a clock value as minutes and seconds."""
    seconds = max(0, int(milliseconds)) // 1000
    return f"{seconds // 60}:{seconds % 60:02d}"


class OnlineMixin:
    """The online part of :class:`simple_chess.gui.ChessApp`."""

    def _init_online(self) -> None:
        """Start with no account, and read the token that was saved."""
        self.lichess_base = lichess.BASE
        self.lichess: LichessClient | None = None
        self.saved_token = lichess.load_token()
        self.online_user = ""
        self.online_uid = ""
        self.online_game: dict | None = None
        self.online_queue: "queue.Queue[tuple]" = queue.Queue()
        self.online_stop = threading.Event()
        self.online_stream = None
        self.online_event_stream = None
        self.clock_white_var = tk.StringVar(value="White --:--")
        self.clock_black_var = tk.StringVar(value="Black --:--")
        self.research_var = tk.BooleanVar(value=False)
        self.research_best: chess.Move | None = None
        self.research_check = None

    # -- online play on Lichess -----------------------------------------
    def _online_running(self) -> bool:
        return bool(self.online_game and self.online_game.get("running"))

    def open_token_page(self) -> None:
        webbrowser.open(lichess.TOKEN_PAGE)

    def open_chesscom(self) -> None:
        webbrowser.open("https://www.chess.com/play/online")

    def connect_online(self) -> None:
        """Check the token with Lichess and keep it."""
        token = self.online_token_var.get().strip()
        if not token:
            self.online_status_var.set("Paste a Lichess token first.")
            return
        client = LichessClient(token, base=self.lichess_base)
        self.lichess = client
        self.online_user = ""
        self.online_uid = ""
        self.online_status_var.set("Checking the token...")

        def work() -> None:
            try:
                account = client.account()
            except LichessError as exc:
                self.online_queue.put(("error", str(exc)))
                return
            self.online_queue.put(
                ("account", account.get("username", ""), account.get("id", ""))
            )

        threading.Thread(target=work, daemon=True, name="lichess-account").start()

    def start_online_game(self) -> None:
        """Ask Lichess for a game against the computer, or for a challenge."""
        if self._online_running():
            return
        if self.lichess is None or not self.online_user:
            self.online_status_var.set("Connect your Lichess account first.")
            return
        minutes, increment = lichess.CLOCKS[0][1], lichess.CLOCKS[0][2]
        for label, limit, inc in lichess.CLOCKS:
            if label == self.online_clock_var.get():
                minutes, increment = limit, inc
                break
        try:
            level = int(self.online_level_var.get())
        except ValueError:
            level = 3
        open_challenge = self.online_opponent_var.get().startswith("Any player")
        client = self.lichess
        self.online_stop = threading.Event()
        self.online_start_button.state(["disabled"])
        self.online_status_var.set("Asking Lichess for a game...")

        def work() -> None:
            try:
                if open_challenge:
                    info = client.start_open_challenge(minutes, increment)
                    self.online_queue.put(("waiting", info.get("url", "")))
                    stream = client.stream_events()
                    self.online_event_stream = stream
                    for event in stream:
                        if self.online_stop.is_set():
                            break
                        if event.get("type") == "gameStart":
                            game = event.get("game") or {}
                            stream.close()
                            self.online_queue.put(
                                ("game", game.get("id", info["id"]), game.get("color", ""))
                            )
                            return
                    self.online_queue.put(("error", "The Lichess event stream stopped."))
                else:
                    info = client.start_ai_game(level, minutes, increment)
                    # Do not trust info["player"]: Lichess always answers "white".
                    # The gameFull event gives the real colour.
                    self.online_queue.put(("started", info.get("id", "")))
            except LichessError as exc:
                self.online_queue.put(("error", str(exc)))
            except OSError as exc:
                self.online_queue.put(("error", f"Connection problem: {exc}"))

        threading.Thread(target=work, daemon=True, name="lichess-start").start()

    def _begin_online_game(self, game_id: str, color: str = "") -> None:
        if not game_id:
            self.online_status_var.set("Lichess did not send a game.")
            self.online_start_button.state(["!disabled"])
            return
        self.online_stop = threading.Event()
        self.online_game = None
        self.engine_enabled = False
        if self.cheat_var.get():
            self.cheat_var.set(False)
        self.new_game(force=True)
        colour = chess.WHITE if color == "white" else chess.BLACK if color == "black" else None
        self.online_game = {
            "id": game_id,
            "color": colour,
            "hint_color": colour,
            "running": True,
            "opponent": "Lichess opponent",
            "status": "started",
            "moves": [],
            "white_name": "",
            "black_name": "",
            "wtime": 0,
            "btime": 0,
            "white_turn": True,
            "clock_at": time.monotonic(),
        }
        if colour is not None:
            self.human_color = colour
            self.board_view.flipped = colour == chess.BLACK
        self.explain_check.state(["disabled"])
        if self.research_var.get():
            self.research_var.set(False)
        self.research_best = None
        self.clock_white_var.set("White --:--")
        self.clock_black_var.set("Black --:--")
        self._set_online_controls(True)
        self._refresh()
        self.online_status_var.set("Game started.")
        client = self.lichess
        stop = self.online_stop
        queue_ = self.online_queue

        def work() -> None:
            # The Board API game stream has no keep-alive data. A proxy or a
            # network break can end it, so open it again and read the whole
            # game from the next gameFull event.
            tries = 0
            while not stop.is_set():
                try:
                    stream = client.stream_game(game_id)
                except Exception as exc:  # the game must show any problem
                    queue_.put(("error", str(exc) or "Cannot open the game stream."))
                    return
                self.online_stream = stream
                finished = False
                try:
                    for event in stream:
                        if stop.is_set():
                            return
                        queue_.put(("state", event))
                        state = event.get("state") if event.get("type") == "gameFull" else event
                        if (
                            event.get("type") in ("gameFull", "gameState")
                            and (state or {}).get("status") in lichess.FINAL_STATUS
                        ):
                            finished = True
                            break
                except Exception as exc:  # one stream error must not stop the game
                    if stop.is_set():
                        return
                    queue_.put(("net", str(exc) or "The game stream stopped."))
                finally:
                    stream.close()
                if finished or stop.is_set():
                    return
                tries += 1
                if tries > 4:
                    queue_.put(
                        ("net", "The game stream stopped. Press Resign, then start a new game.")
                    )
                    return
                time.sleep(min(2.0 * tries, 6.0))

        threading.Thread(target=work, daemon=True, name="lichess-game").start()

    def _set_online_controls(self, active: bool) -> None:
        self.online_start_button.state(["disabled"] if active else ["!disabled"])
        self.online_resign_button.state(["!disabled"] if active else ["disabled"])
        if self.research_check is not None:
            self.research_check.state(["!disabled"])
        if active:
            self.explain_check.state(["disabled"])
        elif self.cheat_var.get():
            self.explain_check.state(["!disabled"])
        else:
            self.explain_check.state(["disabled"])

    def resign_online_game(self) -> None:
        """Leave the game: abort before the first move, resign after it."""
        game = self.online_game
        if game is None or not game.get("running") or self.lichess is None:
            return
        first_move = not self.board.move_stack
        if first_move:
            title = "Abort game"
            question = "Abort this game? Nobody has moved yet."
        else:
            title = "Resign game"
            question = "Resign this game?"
        if not messagebox.askyesno(title, question, parent=self.root):
            return
        client = self.lichess
        game_id = game["id"]
        self.online_resign_button.state(["disabled"])

        def work() -> None:
            try:
                if first_move:
                    client.abort(game_id)
                else:
                    client.resign(game_id)
            except LichessError as exc:
                self.online_queue.put(("error", str(exc)))

        threading.Thread(target=work, daemon=True, name="lichess-leave").start()

    def _refresh_online_button(self) -> None:
        """Say Abort until the first move, and Resign after it."""
        if not self._online_running():
            return
        label = "Abort" if not self.board.move_stack else "Resign"
        if str(self.online_resign_button.cget("text")) != label:
            self.online_resign_button.configure(text=label)

    def _on_research_change(self) -> None:
        """Study the position. The player may ignore the fair play warning."""
        if self.research_var.get() and self._online_running():
            if not messagebox.askokcancel(
                "Engine help warning",
                "Lichess forbids engine help in a running game.\n"
                "If you use the best move, Lichess can close your account.\n\n"
                "Press OK to use the best move anyway.",
                icon="warning",
                parent=self.root,
            ):
                self.research_var.set(False)
                self.research_best = None
                self._update_cheat()
                return
            self.detail_var.set("Warning: engine help is against the Lichess rules.")
        self.research_best = None
        if self._online_running():
            self._request_research_eval()
        else:
            self._request_live_eval()
        self._update_cheat()

    def _send_online_move(self, move: chess.Move) -> None:
        client = self.lichess
        game = self.online_game
        if client is None or game is None:
            return
        game_id, uci = game["id"], move.uci()

        def work() -> None:
            try:
                client.send_move(game_id, uci)
            except LichessError as exc:
                self.online_queue.put(("reject", f"Lichess refused the move: {exc}"))

        threading.Thread(target=work, daemon=True, name="lichess-move").start()

    def _poll_online(self) -> None:
        try:
            while True:
                self._handle_online(self.online_queue.get_nowait())
        except queue.Empty:
            pass
        except Exception as exc:  # one bad event must not stop the game
            self.detail_var.set(f"The online game had a problem: {exc}")
        try:
            self._tick_clock()
        except Exception:
            pass
        self.root.after(120, self._poll_online)

    def _store_clock(self, state: dict, moves: list[str]) -> None:
        """Keep the times that Lichess sends with each event."""
        game = self.online_game
        if game is None:
            return
        game["wtime"] = int(state.get("wtime") or 0)
        game["btime"] = int(state.get("btime") or 0)
        game["white_turn"] = len(moves) % 2 == 0
        game["clock_at"] = time.monotonic()
        self._tick_clock()

    def _tick_clock(self) -> None:
        """Show the clocks and let the side to move run down."""
        game = self.online_game
        if game is None:
            self.clock_white_var.set("White --:--")
            self.clock_black_var.set("Black --:--")
            return
        wtime = int(game.get("wtime") or 0)
        btime = int(game.get("btime") or 0)
        if game.get("running") and game.get("status") == "started":
            spent = int((time.monotonic() - float(game.get("clock_at") or 0.0)) * 1000)
            if game.get("white_turn"):
                wtime -= spent
            else:
                btime -= spent
        self.clock_white_var.set("White " + clock_text(wtime))
        self.clock_black_var.set("Black " + clock_text(btime))

    def _request_research_eval(self) -> None:
        """Ask the engine for the best move, also in a Lichess game."""
        if self.spec is None or self.review_running or self.engine_thinking:
            return
        if self.board.is_game_over():
            return
        self._eval_counter += 1
        self.live_token = self._eval_counter
        self.service.evaluate(
            self.board, self.live_token, CHEAT_SECONDS, CHEAT_DEPTH, 20
        )

    def _handle_online(self, event: tuple) -> None:
        kind = event[0]
        if kind == "account":
            _, name, uid = event
            self.online_user, self.online_uid = name, uid
            self.online_status_var.set(f"Connected as {name}.")
            self.detail_var.set(f"Lichess account: {name}")
            try:
                lichess.save_token(self.online_token_var.get().strip())
            except OSError:
                self.detail_var.set(f"Lichess account: {name}. The token is not saved.")
            return
        if kind == "error":
            self.online_status_var.set(event[1])
            self.detail_var.set(event[1])
            if not self._online_running():
                self.online_start_button.state(["!disabled"])
            return
        if kind == "waiting":
            self.online_status_var.set("Challenge open. Waiting for a player...")
            if event[1]:
                webbrowser.open(event[1])
            return
        if kind == "started":
            self._begin_online_game(event[1])
            return
        if kind == "game":
            self._begin_online_game(event[1], event[2] if len(event) > 2 else "")
            return
        if kind == "net":
            self.online_status_var.set(event[1])
            self.detail_var.set(event[1])
            return
        if kind == "state":
            self._apply_online_state(event[1])
            return
        if kind == "reject":
            self._resync_online()
            self.detail_var.set(event[1])

    def _online_name(self, player: dict) -> str:
        if player.get("name"):
            return str(player["name"])
        if player.get("aiLevel"):
            return f"Lichess computer level {player['aiLevel']}"
        return "Lichess player"

    def _apply_online_state(self, event: dict) -> None:
        game = self.online_game
        if game is None:
            return
        if event.get("type") == "error":
            self.online_status_var.set(event.get("message", "The stream stopped."))
            return
        if event.get("type") == "gameFull":
            self._online_players(event)
            state = event.get("state") or {}
        elif event.get("type") == "gameState":
            state = event
        else:
            return
        moves = str(state.get("moves") or "").split()
        game["moves"] = moves
        self._online_sync(moves)
        status = str(state.get("status") or "started")
        game["status"] = status
        self._store_clock(state, moves)
        if status in lichess.FINAL_STATUS:
            game["running"] = False
            game["result"] = self._online_result(status, state.get("winner"))
            game["result_code"] = self._online_result_code(status, state.get("winner"))
            self.online_stop.set()
            self._set_online_controls(False)
            self._refresh()
            self.detail_var.set(f"{game['result']} Press New game to play here.")
            return
        if self.research_var.get():
            self.research_best = None
            self._request_research_eval()
        self._refresh()

    def _online_players(self, event: dict) -> None:
        game = self.online_game
        if game is None:
            return
        white = event.get("white") or {}
        black = event.get("black") or {}
        game["white_name"] = self._online_name(white)
        game["black_name"] = self._online_name(black)
        if self.online_uid:
            if white.get("id") == self.online_uid:
                game["color"] = chess.WHITE
            elif black.get("id") == self.online_uid:
                game["color"] = chess.BLACK
        if game.get("color") is None and game.get("hint_color") is not None:
            game["color"] = game["hint_color"]
        colour = game.get("color")
        if colour is not None:
            self.human_color = colour
            self.board_view.flipped = colour == chess.BLACK
            game["opponent"] = game["black_name"] if colour == chess.WHITE else game["white_name"]
        clock = event.get("clock") or {}
        minutes = int(clock.get("initial", 0) or 0) // 60000
        increment = int(clock.get("increment", 0) or 0) // 1000
        speed = str(event.get("speed") or "Game").capitalize()
        side = "White" if colour == chess.WHITE else "Black" if colour == chess.BLACK else "?"
        self.detail_var.set(
            f"{speed} {minutes}+{increment}. You are {side}. "
            f"Opponent: {game.get('opponent') or 'Lichess'}."
        )

    def _online_sync(self, moves: list[str]) -> None:
        """Put the moves of the server on the board.

        The move list from Lichess is the truth. Build the whole game from
        it, so a missed or refused move cannot leave the board behind.
        """
        board = chess.Board()
        last: chess.Move | None = None
        for uci in moves:
            try:
                move = board.parse_uci(uci)
            except (ValueError, AssertionError):
                return
            board.push(move)
            last = move
        here = [move.uci() for move in self.board.move_stack]
        there = [move.uci() for move in board.move_stack]
        if here == there:
            return
        extends = len(there) == len(here) + 1 and there[:-1] == here
        self.board = board
        self.last_move = last or (board.peek() if board.move_stack else None)
        self.selected = None
        self.targets = set()
        self.view_ply = None
        self._refresh(animate=last if extends else None)

    def _resync_online(self) -> None:
        game = self.online_game
        if game is None:
            return
        self._online_sync(list(game.get("moves") or []))

    @staticmethod
    def _online_result_code(status: str, winner: str | None) -> str:
        if winner == "white":
            return "1-0"
        if winner == "black":
            return "0-1"
        if status in ("stalemate", "draw"):
            return "1/2-1/2"
        return "*"

    def _online_result(self, status: str, winner: str | None) -> str:
        heads = {
            "aborted": "The game was aborted.",
            "mate": "Checkmate.",
            "resign": "The game ended by resignation.",
            "outoftime": "A player ran out of time.",
            "timeout": "A player ran out of time.",
            "stalemate": "Stalemate. The game is a draw.",
            "draw": "The game is a draw.",
            "cheat": "Lichess closed the game.",
            "noStart": "Nobody started the game.",
        }
        head = heads.get(status, "The game is over.")
        colour = self.online_game.get("color") if self.online_game else None
        if winner in ("white", "black") and colour is not None:
            won = (winner == "white") == (colour == chess.WHITE)
            return head + (" You win." if won else " You lose.")
        return head

    def _build_online_tab(self, notebook: ttk.Notebook) -> None:
        online = ttk.Frame(notebook, padding=10)
        notebook.add(online, text="Online")
        self.online_tab = online
        online.columnconfigure(0, weight=1)

        ttk.Label(online, text="Play on Lichess", font=(self.base_family, 11, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        self.online_token_var = tk.StringVar(value=self.saved_token)
        token_box = ttk.Frame(online)
        token_box.grid(row=2, column=0, sticky="ew")
        token_box.columnconfigure(0, weight=1)
        self.token_entry = tk.Entry(
            token_box,
            textvariable=self.online_token_var,
            show="\u2022",
            width=10,
            bg=FIELD_BG,
            fg=TEXT,
            insertbackground=TEXT,
            relief="flat",
            highlightthickness=1,
            highlightbackground=EDGE,
            highlightcolor=ACCENT,
        )
        self.token_entry.grid(row=0, column=0, sticky="ew", ipady=4)
        self._token_visible = False
        self.token_toggle_button = ttk.Button(
            token_box, text="Show", width=5, command=self._toggle_token_visibility
        )
        self.token_toggle_button.grid(row=0, column=1, padx=(4, 0))
        ttk.Button(online, text="Get a token", command=self.open_token_page).grid(
            row=2, column=1, padx=(6, 0)
        )

        status_row = ttk.Frame(online)
        status_row.grid(row=3, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        status_row.columnconfigure(0, weight=1)
        self.online_status_var = tk.StringVar(
            value="Token saved. Press Connect." if self.saved_token else "Not connected."
        )
        ttk.Label(
            status_row,
            textvariable=self.online_status_var,
            style="Muted.TLabel",
            wraplength=240,
            justify="left",
        ).grid(row=0, column=0, sticky="w")
        ttk.Button(status_row, text="Connect", command=self.connect_online).grid(
            row=0, column=1, sticky="e", padx=(6, 0)
        )

        ttk.Label(online, text="Opponent").grid(
            row=5, column=0, columnspan=2, sticky="w", pady=(6, 0)
        )
        self.online_opponent_var = tk.StringVar(value="Lichess computer")
        self.online_opponent_combo = ttk.Combobox(
            online,
            textvariable=self.online_opponent_var,
            values=["Lichess computer", "Any player (open challenge)"],
            state="readonly",
        )
        self.online_opponent_combo.grid(row=6, column=0, columnspan=2, sticky="ew", pady=(2, 0))

        clock_row = ttk.Frame(online)
        clock_row.grid(row=7, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        clock_row.columnconfigure(0, weight=1)
        clock_row.columnconfigure(1, weight=1)
        self.online_level_var = tk.StringVar(value="3")
        self.online_level_combo = ttk.Combobox(
            clock_row,
            textvariable=self.online_level_var,
            values=lichess.AI_LEVELS,
            state="readonly",
            width=5,
        )
        self.online_level_combo.grid(row=0, column=0, sticky="ew", padx=(0, 6))
        self.online_clock_var = tk.StringVar(value=lichess.CLOCKS[0][0])
        ttk.Combobox(
            clock_row,
            textvariable=self.online_clock_var,
            values=[clock[0] for clock in lichess.CLOCKS],
            state="readonly",
        ).grid(row=0, column=1, sticky="ew")

        button_row = ttk.Frame(online)
        button_row.grid(row=8, column=0, columnspan=2, sticky="ew", pady=(8, 0))
        button_row.columnconfigure(0, weight=1)
        self.online_start_button = ttk.Button(
            button_row, text="Start game", style="Accent.TButton", command=self.start_online_game
        )
        self.online_start_button.grid(row=0, column=0, sticky="ew")
        self.online_resign_button = ttk.Button(
            button_row, text="Resign", command=self.resign_online_game
        )
        self.online_resign_button.grid(row=0, column=1, sticky="ew", padx=(6, 0))
        self.online_resign_button.state(["disabled"])

        clock_display = ttk.Frame(online)
        clock_display.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(4, 0))
        clock_display.columnconfigure(0, weight=1)
        clock_display.columnconfigure(1, weight=1)
        self.clock_white_label = ttk.Label(
            clock_display,
            textvariable=self.clock_white_var,
            font=(self.base_family, 11, "bold"),
        )
        self.clock_white_label.grid(row=0, column=0, sticky="w")
        self.clock_black_label = ttk.Label(
            clock_display,
            textvariable=self.clock_black_var,
            font=(self.base_family, 11, "bold"),
        )
        self.clock_black_label.grid(row=0, column=1, sticky="e")

        self.research_check = ttk.Checkbutton(
            online,
            text="Best move (research only)",
            variable=self.research_var,
            command=self._on_research_change,
        )
        self.research_check.grid(row=10, column=0, columnspan=2, sticky="w", pady=(4, 0))

        self.research_warning = ttk.Label(
            online,
            text="Warning: Lichess forbids engine help.",
            style="Muted.TLabel",
            wraplength=330,
            justify="left",
        )
        self.research_warning.grid(row=11, column=0, columnspan=2, sticky="w")

        ttk.Separator(online, orient="horizontal").grid(
            row=12, column=0, columnspan=2, sticky="ew", pady=(4, 3)
        )

        ttk.Label(online, text="Chess.com", font=(self.base_family, 11, "bold")).grid(
            row=13, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(
            online,
            text="Chess.com has no public API for play.",
            style="Muted.TLabel",
            wraplength=330,
            justify="left",
        ).grid(row=14, column=0, columnspan=2, sticky="w", pady=(2, 4))
        ttk.Button(
            online, text="Open Chess.com in the browser", command=self.open_chesscom
        ).grid(row=15, column=0, columnspan=2, sticky="ew")

    def _toggle_token_visibility(self) -> None:
        self._token_visible = not self._token_visible
        self.token_entry.configure(show="" if self._token_visible else "\u2022")
        self.token_toggle_button.configure(text="Hide" if self._token_visible else "Show")
