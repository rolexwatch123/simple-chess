#!/usr/bin/env python3
"""Check the Lichess client against a fake server.  No network and no token.

    python3 packaging/online_check.py
"""

from __future__ import annotations

import os
import sys
import tempfile
import time
from pathlib import Path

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


def main() -> int:
    with FakeLichess() as server:
        base = server.base
        client = lichess.LichessClient("test-token", base=base)

        step("read the account")
        account = client.account()
        print("account:", account, flush=True)
        assert account["username"] == "Tester", account

        step("reject a bad token")
        try:
            lichess.LichessClient("wrong-token", base=base).account()
        except lichess.LichessError as exc:
            print("error:", exc, exc.code, flush=True)
            assert exc.code == 401, exc.code
            assert "token" in str(exc).lower(), str(exc)
        else:
            raise AssertionError("a bad token was accepted")

        step("start a game against the Lichess computer")
        game = client.start_ai_game(3, 10, 0)
        print("game:", game, flush=True)
        assert game["id"] == GAME_ID, game
        form = server.state.ai_form
        print("form:", form, flush=True)
        assert form["level"] == "3", form
        assert form["clock.limit"] == "600", form
        assert form["clock.increment"] == "0", form

        step("read the game stream")
        stream = client.stream_game(GAME_ID)
        first = next(stream)
        print("first:", first.get("type"), first.get("white"), first.get("black"), flush=True)
        assert first["type"] == "gameFull", first
        assert first["white"]["id"] == "tester", first["white"]
        assert first["black"]["aiLevel"] == 3, first["black"]

        step("play a move")
        assert client.send_move(GAME_ID, "e2e4")["ok"] is True
        state = wait_for(stream, lambda e: e.get("moves", "").strip() == "e2e4")
        print("state:", state["moves"], flush=True)

        step("get the answer of the opponent")
        state = wait_for(stream, lambda e: e.get("moves", "").strip() == "e2e4 e7e5")
        print("state:", state["moves"], flush=True)

        step("refuse an illegal move")
        try:
            client.send_move(GAME_ID, "e7e5")
        except lichess.LichessError as exc:
            print("error:", exc, exc.code, flush=True)
            assert exc.code == 400, exc.code
        else:
            raise AssertionError("an illegal move was accepted")

        step("resign")
        assert client.resign(GAME_ID)["ok"] is True
        assert server.state.resigned is True
        last = wait_for(stream, lambda e: e.get("status") == "resign")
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
