#!/usr/bin/env python3
"""Check the Lichess client against a fake server.  No network and no token.

    python3 packaging/online_check.py
"""

from __future__ import annotations

import os
import ssl
import sys
import tempfile
import time
from pathlib import Path
from urllib.error import URLError

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packaging"))

from fake_lichess import GAME_ID, FakeLichess  # noqa: E402
from simple_chess import lichess  # noqa: E402


def step(text: str) -> None:
    print(f"step: {text}", flush=True)


def wait_for(stream, condition, seconds: float = 10.0) -> dict:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        event = next(stream)
        if condition(event):
            return event
    raise AssertionError("the event did not arrive")


def open_game(server, client) -> object:
    """Start a game and read the first event of its stream."""
    game = client.start_ai_game(3, 10, 0)
    print("game:", game, flush=True)
    assert game["id"] == GAME_ID, game
    form = server.state.ai_form
    print("form:", form, flush=True)
    assert form["level"] == "3", form
    assert form["clock.limit"] == "600", form
    assert form["clock.increment"] == "0", form
    stream = client.stream_game(GAME_ID)
    first = next(stream)
    print("first:", first.get("type"), first.get("white"), first.get("black"), flush=True)
    assert first["type"] == "gameFull", first
    assert first["white"]["id"] == "tester", first["white"]
    assert first["black"]["aiLevel"] == 3, first["black"]
    return stream


def check_tls() -> None:
    """Check the CA file and the sentence for a certificate problem."""
    step("use a strict TLS context with the CA file of the program")
    context = lichess.ssl_context()
    print("ca file:", lichess.ca_description(), flush=True)
    assert context.verify_mode == ssl.CERT_REQUIRED, context.verify_mode
    assert context.check_hostname is True
    bundle = lichess.ca_bundle()
    if bundle is not None:
        assert Path(bundle).is_file(), bundle

    failure = ssl.SSLCertVerificationError(1, "certificate verify failed")
    message = str(lichess._network_error(URLError(failure)))
    print("tls message:", message, flush=True)
    assert "ca-certificates" in message, message
    assert "SSL_CERT_FILE" in message, message

    outage = str(lichess._network_error(URLError("timed out")))
    print("timeout message:", outage, flush=True)
    assert "time" in outage, outage

    if os.environ.get("SIMPLE_CHESS_LIVE_CHECK"):
        step("reach lichess.org with the real certificate")
        lichess.check_connection()
        print("lichess.org OK", flush=True)


def main() -> int:
    check_tls()

    step("read the account and reject a bad token")
    with FakeLichess() as server:
        client = lichess.LichessClient("test-token", base=server.base)
        account = client.account()
        print("account:", account, flush=True)
        assert account["username"] == "Tester", account

        try:
            lichess.LichessClient("wrong-token", base=server.base).account()
        except lichess.LichessError as exc:
            print("error:", exc, exc.code, flush=True)
            assert exc.code == 401, exc.code
            assert "token" in str(exc).lower(), str(exc)
        else:
            raise AssertionError("a bad token was accepted")

        step("abort the game before the first move")
        stream = open_game(server, client)
        try:
            client.resign(GAME_ID)
        except lichess.LichessError as exc:
            print("resign before a move:", exc, exc.code, flush=True)
            assert exc.code == 400, exc.code
        else:
            raise AssertionError("Lichess would refuse a resignation before a move")
        assert client.abort(GAME_ID)["ok"] is True
        assert server.state.aborted is True
        assert server.state.resigned is False
        last = wait_for(stream, lambda event: event.get("status") == "aborted")
        print("status:", last["status"], flush=True)
        stream.close()

    step("play a move, then resign")
    with FakeLichess() as server:
        client = lichess.LichessClient("test-token", base=server.base)
        stream = open_game(server, client)

        assert client.send_move(GAME_ID, "e2e4")["ok"] is True
        state = wait_for(stream, lambda event: event.get("moves", "").strip() == "e2e4")
        print("state:", state["moves"], flush=True)
        state = wait_for(stream, lambda event: event.get("moves", "").strip() == "e2e4 e7e5")
        print("state:", state["moves"], flush=True)

        try:
            client.send_move(GAME_ID, "e7e5")
        except lichess.LichessError as exc:
            print("illegal move:", exc, exc.code, flush=True)
            assert exc.code == 400, exc.code
        else:
            raise AssertionError("an illegal move was accepted")

        try:
            client.abort(GAME_ID)
        except lichess.LichessError as exc:
            print("abort after a move:", exc, exc.code, flush=True)
            assert exc.code == 400, exc.code
        else:
            raise AssertionError("Lichess would refuse an abort after a move")

        assert client.resign(GAME_ID)["ok"] is True
        assert server.state.resigned is True
        last = wait_for(stream, lambda event: event.get("status") == "resign")
        print("status:", last["status"], last.get("winner"), flush=True)
        assert last["winner"] == "white", last
        stream.close()

    step("keep the token in a private file")
    with tempfile.TemporaryDirectory() as folder:
        old = os.environ.get("XDG_CONFIG_HOME")
        os.environ["XDG_CONFIG_HOME"] = folder
        try:
            lichess.save_token("secret-token")
            path = lichess.token_path()
            print("file:", path, oct(path.stat().st_mode & 0o777), flush=True)
            assert lichess.load_token() == "secret-token"
            assert path.stat().st_mode & 0o777 == 0o600
            lichess.clear_token()
            assert lichess.load_token() == ""
        finally:
            if old is None:
                os.environ.pop("XDG_CONFIG_HOME", None)
            else:
                os.environ["XDG_CONFIG_HOME"] = old

    print("ONLINE OK")
    return 0


if __name__ == "__main__":
    try:
        status = main()
    except BaseException:  # noqa: BLE001 - the log must show what broke
        import traceback

        for line in traceback.format_exc().splitlines()[-14:]:
            print(f"::error title=online_check::{line}", flush=True)
        raise
    raise SystemExit(status)
