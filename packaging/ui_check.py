#!/usr/bin/env python3
"""Open the window, play a short game and review it.

The build workflow runs this file on a virtual screen, because a window needs a
display.  It checks the board drawing, the piece animation, the cheat, the game
review, one engine move and one game on Lichess.  Run it from the source folder:

    xvfb-run -a python3 packaging/ui_check.py
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "packaging"))

import chess  # noqa: E402

from fake_lichess import FakeLichess  # noqa: E402
from simple_chess import gui  # noqa: E402


def pump(root, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.01)


def wait_for(root, condition, seconds: float) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        if condition():
            return True
        time.sleep(0.02)
    return False


def stage(text: str) -> None:
    print(f"step: {text}", flush=True)


def main() -> int:
    stage("open the window")
    root = gui.tk.Tk()
    gui._theme(root)
    app = gui.ChessApp(root)
    root.geometry("1160x820+10+10")
    pump(root, 1.6)
    print("engines:", [spec.label for spec in app.specs], flush=True)

    stage("play six moves")
    for san in ("e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6"):
        app.board.push_san(san)
    app.last_move = app.board.peek()
    app._refresh(animate=app.last_move)
    pump(root, 0.6)
    print(
        "board width:", app.board_view.winfo_width(),
        "bar width:", app.eval_bar.winfo_width(),
        flush=True,
    )
    assert app.board_view.winfo_width() > 200, "the board is too small"
    assert app.eval_bar.winfo_width() > 4, "the evaluation bar is missing"

    stage("cheat and explainer")
    app.cheat_var.set(True)
    app._on_cheat_change()
    if not wait_for(root, lambda: app.cheat_best is not None, 60):
        print("FAIL: the cheat did not find a move")
        return 1
    print("best move:", app.best_move_var.get(), flush=True)
    assert app.best_move_var.get().startswith("Best move:"), app.best_move_var.get()
    app.explain_var.set(True)
    app._on_explain_change()
    pump(root, 0.2)
    print("explain:", app.explain_text_var.get(), flush=True)
    assert app.explain_text_var.get(), "the explainer said nothing"
    shot = ROOT / "dist" / "gui-cheat.png"
    try:
        shot.parent.mkdir(parents=True, exist_ok=True)
        pump(root, 0.5)
        subprocess.run(["import", "-window", "root", str(shot)], check=False, timeout=30)
        print("picture:", shot, shot.exists(), flush=True)
    except (OSError, subprocess.SubprocessError) as exc:
        print("no picture:", exc, flush=True)
    app.cheat_var.set(False)
    app._on_cheat_change()
    pump(root, 0.2)
    assert not app.explain_text_var.get(), "the reason did not go away"

    stage("review the game")
    app.start_review()
    if not wait_for(root, lambda: not app.review_running, 180):
        print("FAIL: the review did not finish")
        return 1
    print("accuracy:", app.accuracy_var.get(), flush=True)
    print("labels:", [app.review_moves[i]["label"] for i in sorted(app.review_moves)], flush=True)
    assert app.review_moves, "no move was reviewed"
    for index, info in app.review_moves.items():
        assert info["label"] in gui.MOVE_MARKS, (index, info["label"])
    assert app.accuracy_var.get().startswith("White"), app.accuracy_var.get()

    stage("step through the game")
    app.go_to_ply(3)
    pump(root, 0.2)
    assert app.view_ply == 3, app.view_ply
    app.go_live()
    pump(root, 0.2)
    assert app.view_ply is None, app.view_ply

    stage("let the engine move")
    app.human_color = chess.BLACK
    app.new_game()
    if not wait_for(root, lambda: bool(app.board.move_stack), 120):
        print("FAIL: the engine did not move")
        return 1
    pump(root, 0.4)

    stage("play online against a fake Lichess server")
    with FakeLichess() as server:
        app.lichess_base = server.base
        app.online_token_var.set(server.state.token)
        app.connect_online()
        if not wait_for(root, lambda: bool(app.online_user), 15):
            print("FAIL: the Lichess account did not connect")
            return 1
        assert app.online_user == "Tester", app.online_user

        old_ask = gui.messagebox.askyesno
        gui.messagebox.askyesno = lambda *args, **kwargs: True
        try:
            app.start_online_game()
            if not wait_for(root, lambda: bool(app.online_game), 15):
                print("FAIL: the online game did not start")
                return 1
            if not wait_for(root, lambda: app.online_game.get("color") == chess.WHITE, 15):
                print("FAIL: the colour of the online game did not arrive")
                return 1
            pump(root, 0.3)
            print("online:", app.online_status_var.get(), flush=True)
            assert app.engine_enabled is False, "the engine is on in an online game"
            assert app.explain_check.instate(["disabled"]), "the cheat is open in an online game"
            assert not app.research_check.instate(["disabled"]), "the study toggle is closed online"
            assert "forbids" in app.research_warning.cget("text"), app.research_warning.cget("text")
            assert app.clock_white_var.get().startswith("White "), app.clock_white_var.get()
            assert app.clock_black_var.get().startswith("Black "), app.clock_black_var.get()
            assert "--:--" not in app.clock_white_var.get(), "the clock did not start"
            assert app.online_resign_button.cget("text") == "Abort", "the button is not Abort"

            app.notebook.select(app.online_tab)
            pump(root, 0.4)
            online_shot = ROOT / "dist" / "gui-online.png"
            try:
                online_shot.parent.mkdir(parents=True, exist_ok=True)
                subprocess.run(["import", "-window", "root", str(online_shot)], check=False, timeout=30)
                print("online picture:", online_shot, online_shot.exists(), flush=True)
            except (OSError, subprocess.SubprocessError) as exc:
                print("no online picture:", exc, flush=True)

            stage("ask for the best move during the game")
            old_ok = gui.messagebox.askokcancel
            gui.messagebox.askokcancel = lambda *args, **kwargs: True
            try:
                app.research_var.set(True)
                app._on_research_change()
            finally:
                gui.messagebox.askokcancel = old_ok
            if not wait_for(root, lambda: app.research_best is not None, 60):
                print("FAIL: the study toggle did not find a move in the game")
                return 1
            print("research in game:", app.best_move_var.get(), flush=True)
            print("clock:", app.clock_white_var.get(), app.clock_black_var.get(), flush=True)
            assert app.best_move_var.get().startswith("Best move:"), app.best_move_var.get()
            app.research_var.set(False)
            app._on_research_change()
            pump(root, 0.2)

            stage("abort before the first move")
            app.resign_online_game()
            if not wait_for(root, lambda: not app.online_game.get("running"), 15):
                print("FAIL: the game did not end before the first move")
                return 1
            print("online result:", app.status_var.get(), flush=True)
            assert server.state.aborted is True, "the game was not aborted"
            assert server.state.resigned is False, "the game was resigned before a move"
            assert "abort" in app.status_var.get().lower(), app.status_var.get()

            stage("play four moves and resign")
            app.start_online_game()
            if not wait_for(
                root, lambda: bool(app.online_game and app.online_game.get("running")), 15
            ):
                print("FAIL: the second online game did not start")
                return 1
            if not wait_for(root, lambda: app.online_game.get("color") == chess.WHITE, 15):
                print("FAIL: the colour of the second game did not arrive")
                return 1
            rounds = (
                (chess.E2, chess.E4),
                (chess.G1, chess.F3),
                (chess.F1, chess.C4),
                (chess.D2, chess.D3),
            )
            expected = 0
            for start_square, end_square in rounds:
                app.handle_click(start_square)
                app.handle_click(end_square)
                expected += 2
                if not wait_for(root, lambda: len(app.board.move_stack) == expected, 15):
                    print(
                        "FAIL: the online game stopped after",
                        len(app.board.move_stack),
                        "plies",
                        flush=True,
                    )
                    return 1
            moves = [move.uci() for move in app.board.move_stack]
            print("online moves:", moves, flush=True)
            assert moves == ["e2e4", "e7e5", "g1f3", "b8c6", "f1c4", "f8c5", "d2d3", "d7d6"], moves
            assert server.state.moves[::2] == ["e2e4", "g1f3", "f1c4", "d2d3"], server.state.moves
            assert app.online_resign_button.cget("text") == "Resign", "the button is not Resign"

            app.resign_online_game()
            if not wait_for(root, lambda: not app.online_game.get("running"), 15):
                print("FAIL: the online game did not end")
                return 1
            print("online result:", app.status_var.get(), flush=True)
            assert server.state.resigned is True, "the game was not resigned"
            assert "win" in app.status_var.get().lower(), app.status_var.get()
        finally:
            gui.messagebox.askyesno = old_ask

    stage("study the position with the best move toggle")
    app.research_var.set(True)
    app._on_research_change()
    if not wait_for(root, lambda: app.research_best is not None, 60):
        print("FAIL: the study toggle did not find a move")
        return 1
    print("research:", app.best_move_var.get(), flush=True)
    assert app.best_move_var.get().startswith("Best move:"), app.best_move_var.get()
    app.research_var.set(False)
    app._on_research_change()
    pump(root, 0.2)
    assert not app.best_move_var.get(), app.best_move_var.get()

    stage("back to a local game")
    app.online_game = None
    app.human_color = chess.WHITE
    app.new_game(force=True)
    pump(root, 0.3)

    print("UI OK")
    app.on_close()
    return 0


if __name__ == "__main__":
    try:
        status = main()
    except BaseException:  # noqa: BLE001 - the build log must show what broke
        import traceback

        for line in traceback.format_exc().splitlines()[-14:]:
            print(f"::error title=ui_check::{line}", flush=True)
        raise
    raise SystemExit(status)
