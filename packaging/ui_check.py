#!/usr/bin/env python3
"""Open the window, play a short game and review it.

The build workflow runs this file on a virtual screen, because a window needs a
display.  It checks the board drawing, the piece animation, the game review and
one engine move.  Run it from the source folder:

    xvfb-run -a python3 packaging/ui_check.py
"""

from __future__ import annotations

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


def main() -> int:
    root = gui.tk.Tk()
    gui._theme(root)
    app = gui.ChessApp(root)
    pump(root, 1.2)

    # Play a short game and check the animation.
    for san in ("e4", "e5", "Nf3", "Nc6", "Bb5", "Nf6"):
        app.board.push_san(san)
    app.last_move = app.board.peek()
    app._refresh(animate=app.last_move)
    pump(root, 0.6)
    assert app.board_view.winfo_width() > 200, "the board is too small"
    assert app.eval_bar.winfo_width() > 4, "the evaluation bar is missing"

    # Review every move.
    app.start_review()
    if not wait_for(root, lambda: not app.review_running, 180):
        print("FAIL: the review did not finish")
        return 1
    assert app.review_moves, "no move was reviewed"
    for index, info in app.review_moves.items():
        assert info["label"] in gui.MOVE_MARKS, (index, info["label"])
    assert app.accuracy_var.get().startswith("White"), app.accuracy_var.get()
    print("review:", app.accuracy_var.get().replace("\n", " "), "-", len(app.review_moves), "moves")

    # Step through the game and come back.
    app.go_to_ply(3)
    pump(root, 0.2)
    assert app.view_ply == 3, app.view_ply
    app.go_live()
    pump(root, 0.2)
    assert app.view_ply is None, app.view_ply

    # Let the engine play one move as white.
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
    raise SystemExit(main())
