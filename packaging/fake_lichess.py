"""A small fake Lichess server for the checks.

The tests start it on a free port and point the program at it.  It speaks the
parts of the Board API that Simple Chess uses: the account, an AI game, the
game stream, a move, an abort and a resignation.
"""

from __future__ import annotations

import json
import queue
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

import chess

GAME_ID = "abcd1234"
USER_ID = "tester"
USER_NAME = "Tester"

#: Simple replies of the fake opponent, in this order.
REPLIES = ("e7e5", "b8c6", "f8c5", "d7d6", "g8f6", "c8e6")


class State:
    def __init__(self) -> None:
        self.token = "test-token"
        self.moves: list[str] = []
        self.queues: dict[str, queue.Queue] = {}
        self.lock = threading.Lock()
        self.ai_form: dict = {}
        self.open_form: dict = {}
        self.resigned = False
        self.aborted = False
        self.stopped = False

    # -- streams -------------------------------------------------------
    def add_stream(self, game_id: str) -> queue.Queue:
        with self.lock:
            stream: queue.Queue = queue.Queue()
            self.queues[game_id] = stream
        self.push(game_id, self.game_full())
        return stream

    def push(self, game_id: str, event: dict) -> None:
        with self.lock:
            stream = self.queues.get(game_id)
        if stream is not None:
            stream.put(event)

    def game_full(self) -> dict:
        return {
            "type": "gameFull",
            "id": GAME_ID,
            "variant": {"key": "standard", "name": "Standard", "short": "Std"},
            "clock": {"initial": 600000, "increment": 0},
            "speed": "rapid",
            "perf": {"name": "Rapid"},
            "rated": False,
            "createdAt": 1796185171311,
            "white": {"id": USER_ID, "name": USER_NAME, "rating": 1500},
            "black": {"aiLevel": 3},
            "initialFen": "startpos",
            "state": self.game_state(),
        }

    def game_state(self, status: str = "started", winner: str | None = None) -> dict:
        event = {
            "type": "gameState",
            "moves": " ".join(self.moves),
            "wtime": 600000,
            "btime": 600000,
            "winc": 0,
            "binc": 0,
            "status": status,
        }
        if winner:
            event["winner"] = winner
        return event

    def reset(self) -> None:
        """Clear the game before a new one starts."""
        with self.lock:
            self.moves.clear()
            self.resigned = False
            self.aborted = False

    # -- the opponent --------------------------------------------------
    def reply(self, game_id: str) -> None:
        """Play one simple black move, if the game is still running."""
        with self.lock:
            if self.resigned or self.aborted or self.stopped:
                return
            moves = list(self.moves)
        board = board_from(moves)
        if board is None or board.turn != chess.BLACK:
            return
        legal = {move.uci(): move for move in board.legal_moves}
        move = next((legal[uci] for uci in REPLIES if uci in legal), None)
        if move is None:
            move = next(iter(board.legal_moves))
        with self.lock:
            self.moves.append(move.uci())
            event = self.game_state()
        self.push(game_id, event)

    def board_now(self):
        return board_from(self.moves)


def board_from(moves: list[str]):
    board = chess.Board()
    for uci in moves:
        try:
            board.push_uci(uci)
        except ValueError:
            return None
    return board


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *_args) -> None:  # keep the test output clean
        pass

    @property
    def state(self) -> State:
        return self.server.state  # type: ignore[attr-defined]

    def _json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _allowed(self) -> bool:
        return self.headers.get("Authorization") == f"Bearer {self.state.token}"

    def _form(self) -> dict:
        size = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(size).decode()
        return {key: values[-1] for key, values in parse_qs(raw).items()}

    def do_GET(self) -> None:  # noqa: N802 - name from http.server
        if self.path == "/api/account":
            if not self._allowed():
                return self._json(401, {"error": "Unauthorized"})
            return self._json(200, {"id": USER_ID, "username": USER_NAME, "perfs": {}})

        if self.path.startswith("/api/board/game/stream/"):
            if not self._allowed():
                return self._json(401, {"error": "Unauthorized"})
            game_id = self.path.rsplit("/", 1)[-1]
            stream = self.state.add_stream(game_id)
            self.send_response(200)
            self.send_header("Content-Type", "application/x-ndjson")
            self.send_header("Transfer-Encoding", "chunked")
            self.end_headers()
            try:
                self._write_chunk(b"\n")  # keep-alive line
                while not self.state.stopped:
                    try:
                        event = stream.get(timeout=0.5)
                    except queue.Empty:
                        self._write_chunk(b"\n")
                        continue
                    self._write_chunk(json.dumps(event).encode() + b"\n")
                    if event.get("status") in {"resign", "mate", "aborted"}:
                        break
            except (BrokenPipeError, ConnectionResetError):
                pass
            finally:
                self._end_chunks()
            return

        self._json(404, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802 - name from http.server
        if not self._allowed():
            return self._json(401, {"error": "Unauthorized"})

        if self.path == "/api/challenge/ai":
            self.state.ai_form = self._form()
            self.state.reset()
            return self._json(
                201,
                {
                    "id": GAME_ID,
                    "player": "white",
                    "status": {"id": 20, "name": "started"},
                    "url": f"https://lichess.org/{GAME_ID}",
                },
            )

        if self.path == "/api/challenge/open":
            self.state.open_form = self._form()
            return self._json(
                200,
                {
                    "id": "open1234",
                    "url": "https://lichess.org/open1234",
                    "whiteUrl": "https://lichess.org/open1234/white",
                    "blackUrl": "https://lichess.org/open1234/black",
                },
            )

        if self.path.startswith("/api/board/game/"):
            parts = self.path.split("/")
            game_id = parts[4]
            action = parts[5]
            if action == "move" and len(parts) == 7:
                return self._move(game_id, parts[6])
            if action == "resign":
                if not self.state.moves:
                    return self._json(400, {"error": "Cannot resign before the game starts"})
                self.state.resigned = True
                self.state.push(game_id, self.state.game_state("resign", "white"))
                return self._json(200, {"ok": True})
            if action == "abort":
                if self.state.moves:
                    return self._json(400, {"error": "Cannot abort a game that has started"})
                self.state.aborted = True
                self.state.push(game_id, self.state.game_state("aborted"))
                return self._json(200, {"ok": True})

        self._json(404, {"error": "Not found"})

    def _move(self, game_id: str, uci: str) -> None:
        board = self.state.board_now()
        if board is None:
            return self._json(400, {"error": "Bad position"})
        try:
            move = board.parse_uci(uci)
        except ValueError:
            return self._json(400, {"error": "Invalid move"})
        if move not in board.legal_moves:
            return self._json(400, {"error": "Illegal move"})
        with self.state.lock:
            self.state.moves.append(uci)
            event = self.state.game_state()
        self.state.push(game_id, event)
        threading.Timer(0.2, self.state.reply, args=(game_id,)).start()
        return self._json(200, {"ok": True})

    # -- chunked answers -----------------------------------------------
    def _write_chunk(self, data: bytes) -> None:
        self.wfile.write(f"{len(data):x}\r\n".encode() + data + b"\r\n")
        self.wfile.flush()

    def _end_chunks(self) -> None:
        try:
            self.wfile.write(b"0\r\n\r\n")
            self.wfile.flush()
        except OSError:
            pass


class FakeLichess:
    """Run the fake server on a free port, for the tests."""

    def __init__(self) -> None:
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.state = State()  # type: ignore[attr-defined]
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def state(self) -> State:
        return self.httpd.state  # type: ignore[attr-defined]

    @property
    def base(self) -> str:
        host, port = self.httpd.server_address[:2]
        return f"http://{host}:{port}"

    def __enter__(self) -> "FakeLichess":
        self.thread.start()
        return self

    def __exit__(self, *_exc) -> None:
        self.state.stopped = True
        self.httpd.shutdown()
        self.httpd.server_close()
