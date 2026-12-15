"""Background owner of the engine process.

The GUI never talks to an engine directly.  It sends requests to this service,
which runs the engine in a worker thread, and reads events from a queue.
"""

from __future__ import annotations

import queue
import threading
import time
from dataclasses import dataclass

import chess
import chess.engine

from .engines import EngineSpec


@dataclass(frozen=True)
class Level:
    """One strength setting: UCI skill value and thinking time."""

    label: str
    skill: int
    seconds: float


#: Strength presets shown in the GUI.
LEVELS: tuple[Level, ...] = (
    Level("Beginner", 0, 0.10),
    Level("Easy", 4, 0.20),
    Level("Casual", 8, 0.35),
    Level("Club", 12, 0.50),
    Level("Strong", 16, 0.90),
    Level("Maximum", 20, 1.50),
)

#: How many moves of the best line are sent to the GUI.
PV_LENGTH = 8


class EngineService:
    """Start, stop and query one UCI engine in a worker thread.

    Events pushed to ``events``:

    ``("ready", engine_key, engine_name)``
        The engine answered the UCI handshake.
    ``("error", title, message)``
        The engine failed to start or failed during a search.
    ``("info", token, depth, nodes, centipawns, mate, line)``
        Search progress, already converted to the white point of view.
    ``("move", token, move)``
        The engine picked a move.
    ``("eval", token, centipawns, mate, line)``
        Answer of a short analysis request.  ``line`` is the best line in SAN.
    """

    def __init__(self, events: "queue.Queue[tuple]") -> None:
        self.events = events
        self._commands: "queue.Queue[tuple]" = queue.Queue()
        self._latest_eval_token = 0
        self._thread = threading.Thread(target=self._run, name="chess-engine", daemon=True)
        self._thread.start()

    # -- API used by the GUI -----------------------------------------
    def select(self, spec: EngineSpec) -> None:
        self._commands.put(("select", spec))

    def think(self, board: chess.Board, token: int, level: Level) -> None:
        self._commands.put(("think", board.copy(stack=False), token, level))

    def evaluate(
        self,
        board: chess.Board,
        token: int,
        seconds: float = 0.3,
        depth: int = 13,
        skill: int = 20,
    ) -> None:
        """Look at one position and report the score.  Never asks for a move."""
        self._latest_eval_token = token
        self._commands.put(
            ("evaluate", board.copy(stack=False), token, float(seconds), int(depth), int(skill))
        )

    def quit(self) -> None:
        self._commands.put(("quit",))

    # -- worker -------------------------------------------------------
    def _run(self) -> None:
        engine: "chess.engine.SimpleEngine | None" = None
        spec: "EngineSpec | None" = None
        while True:
            command = self._commands.get()
            kind = command[0]

            if kind == "quit":
                break

            if kind == "select":
                new_spec: EngineSpec = command[1]
                if engine is not None and spec is not None and spec.key == new_spec.key:
                    continue
                self._close(engine)
                engine, spec = None, new_spec
                try:
                    engine = chess.engine.SimpleEngine.popen_uci(list(new_spec.command))
                    name = (engine.id or {}).get("name") or new_spec.label
                    self.events.put(("ready", new_spec.key, name))
                except Exception as exc:  # noqa: BLE001 - show every start failure
                    engine = None
                    self.events.put(("error", new_spec.label, str(exc)))
                continue

            if kind == "think":
                _, board, token, level = command
                if engine is None:
                    self.events.put(("error", "Engine", "The engine is not running."))
                    continue
                self._configure(engine, level.skill)
                try:
                    move = self._analyse(engine, board, token, level)
                    self.events.put(("move", token, move))
                except Exception as exc:  # noqa: BLE001 - report and drop the engine
                    self.events.put(("error", spec.label if spec else "Engine", str(exc)))
                    self._close(engine)
                    engine = None
                continue

            if kind == "evaluate":
                _, board, token, seconds, depth, skill = command
                if token < self._latest_eval_token:
                    continue
                if engine is None:
                    self.events.put(("eval", token, None, None, ""))
                    continue
                try:
                    self._configure(engine, skill)
                    info = engine.analyse(
                        board, chess.engine.Limit(depth=depth, time=seconds)
                    )
                    centipawns, mate = self._score_pair(info)
                    self.events.put(
                        (
                            "eval",
                            token,
                            centipawns,
                            mate,
                            _line_san(board, info.get("pv") or ()),
                        )
                    )
                except Exception:  # noqa: BLE001 - an analysis must never stop the GUI
                    self.events.put(("eval", token, None, None, ""))
                continue

        self._close(engine)

    @staticmethod
    def _configure(engine: "chess.engine.SimpleEngine", skill: int) -> None:
        try:
            engine.configure({"Skill Level": skill})
        except chess.engine.EngineError:
            # Engines without a "Skill Level" option still play at full strength.
            pass

    def _analyse(
        self,
        engine: "chess.engine.SimpleEngine",
        board: chess.Board,
        token: int,
        level: Level,
    ) -> "chess.Move | None":
        """Search for a move and report progress while it runs."""
        last_report = 0.0
        move: "chess.Move | None" = None
        with engine.analysis(board, chess.engine.Limit(time=level.seconds)) as analysis:
            for info in analysis:
                pv = info.get("pv")
                if pv:
                    move = pv[0]
                now = time.monotonic()
                if now - last_report >= 0.15:
                    last_report = now
                    self._report(token, info, board)
            final = analysis.info
            pv = final.get("pv") or []
            if pv:
                move = pv[0]
            self._report(token, final, board)
        return move

    @staticmethod
    def _score_pair(info: chess.engine.InfoDict) -> tuple[int | None, int | None]:
        """Return the score from white's point of view."""
        score = info.get("score")
        if score is None:
            return None, None
        try:
            white = score.pov(chess.WHITE)
            return white.score(), white.mate()
        except Exception:  # noqa: BLE001 - a broken score must not stop a search
            return None, None

    def _report(self, token: int, info: chess.engine.InfoDict, board: chess.Board) -> None:
        try:
            centipawns, mate = self._score_pair(info)
            self.events.put(
                (
                    "info",
                    token,
                    info.get("depth"),
                    info.get("nodes"),
                    centipawns,
                    mate,
                    _line_san(board, info.get("pv") or ()),
                )
            )
        except Exception:  # noqa: BLE001 - progress display must never break a search
            pass

    @staticmethod
    def _close(engine: "chess.engine.SimpleEngine | None") -> None:
        if engine is None:
            return
        try:
            engine.quit()
        except Exception:  # noqa: BLE001 - the process may already be gone
            pass


def _line_san(board: chess.Board, moves) -> str:
    """Turn a principal variation into short notation for the window."""
    moves = list(moves)[:PV_LENGTH]
    if not moves:
        return ""
    replay = board.copy(stack=False)
    parts: list[str] = []
    for move in moves:
        try:
            parts.append(replay.san(move))
            replay.push(move)
        except (ValueError, AssertionError):
            parts.append(move.uci())
            break
    return " ".join(parts)
