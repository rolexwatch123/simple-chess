#!/usr/bin/env python3
"""Open the window, play a short game and review it.

The build workflow runs this file on a virtual screen, because a window needs a
display.  It checks the board drawing, the piece animation, the cheat, the game
review and one engine move.  Run it from the source folder:

    xvfb-run -a python3 packaging/ui_check.py
"""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import chess  # noqa: E402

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
