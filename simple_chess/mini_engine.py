"""Buffy Mini: a small UCI engine that ships with the program.

It is not strong.  It exists so the GUI always has an opponent, even when no
other engine is installed.  Run it with ``simple-chess --uci``.
"""

from __future__ import annotations

import random
import sys
import time

import chess

INFINITY = 1_000_000
MATE = 50_000
NAME = "Buffy Mini 1.0"
AUTHOR = "Simple Chess"

PIECE_VALUES = {
    chess.PAWN: 100,
    chess.KNIGHT: 320,
    chess.BISHOP: 335,
    chess.ROOK: 500,
    chess.QUEEN: 950,
    chess.KING: 0,
}


class SearchTimeout(Exception):
    """Raised when the time for a move is used up."""


def _square_bonus(piece_type: int, color: bool, square: chess.Square, endgame: bool) -> int:
    """Positional bonus in centipawns from the piece's own perspective."""
    file = chess.square_file(square)
    rank = chess.square_rank(square)
    rel_rank = rank if color == chess.WHITE else 7 - rank
    file_dist = abs(file - 3.5)
    rank_dist = abs(rank - 3.5)
    center = int(12 - 3 * (file_dist + rank_dist))

    if piece_type == chess.PAWN:
        advance = (0, 0, 4, 10, 18, 28, 45, 0)[rel_rank]
        center_file = int(6 - 2 * file_dist)
        return advance + center_file
    if piece_type in (chess.KNIGHT, chess.BISHOP):
        dev = -10 if rel_rank == 0 else 6
        return center + dev
    if piece_type == chess.ROOK:
        return 16 if rel_rank == 6 else (4 if rel_rank == 0 and file in (2, 3, 4, 5) else 0)
    if piece_type == chess.QUEEN:
        return center // 2 if not endgame else center
    if piece_type == chess.KING:
        if endgame:
            return center
        # Prefer castled corners and back rank in the middlegame.
        corner = 14 if file in (0, 1, 6, 7) else -8
        back = 12 if rel_rank == 0 else -12 * min(rel_rank, 3)
        return corner + back
    return 0


def evaluate(board: chess.Board) -> int:
    """Material plus piece-square positional balance, from White's point of view."""
    pieces = board.piece_map()
    endgame = not any(p.piece_type == chess.QUEEN for p in pieces.values())
    score = 0
    for square, piece in pieces.items():
        value = PIECE_VALUES[piece.piece_type] + _square_bonus(
            piece.piece_type, piece.color, square, endgame
        )
        score += value if piece.color == chess.WHITE else -value
    return score


def _side_score(board: chess.Board) -> int:
    score = evaluate(board)
    return score if board.turn == chess.WHITE else -score


def _move_priority(board: chess.Board, move: chess.Move) -> int:
    priority = 0
    if board.is_capture(move):
        victim = board.piece_at(move.to_square)
        attacker = board.piece_at(move.from_square)
        victim_value = PIECE_VALUES[victim.piece_type] if victim else 100
        attacker_value = PIECE_VALUES[attacker.piece_type] if attacker else 100
        priority += 10_000 + victim_value * 10 - attacker_value
    if move.promotion:
        priority += 20_000
    if board.gives_check(move):
        priority += 500
    return priority


def _ordered_moves(board: chess.Board) -> list[chess.Move]:
    return sorted(board.legal_moves, key=lambda move: _move_priority(board, move), reverse=True)


def _quiescence(board: chess.Board, alpha: int, beta: int, deadline: float, depth: int = 0) -> int:
    if time.monotonic() > deadline:
        raise SearchTimeout
    stand_pat = _side_score(board)
    if depth >= 3:
        return stand_pat
    if stand_pat >= beta:
        return beta
    alpha = max(alpha, stand_pat)
    for move in _ordered_moves(board):
        if not (board.is_capture(move) or move.promotion):
            continue
        board.push(move)
        try:
            score = -_quiescence(board, -beta, -alpha, deadline, depth + 1)
        finally:
            board.pop()
        if score >= beta:
            return beta
        alpha = max(alpha, score)
    return alpha


def _search(board: chess.Board, depth: int, alpha: int, beta: int, deadline: float, ply: int) -> int:
    if time.monotonic() > deadline:
        raise SearchTimeout
    if board.is_checkmate():
        return -MATE + ply
    if (
        board.is_stalemate()
        or board.is_insufficient_material()
        or board.is_repetition(2)
        or board.is_fifty_moves()
    ):
        return 0
    if depth <= 0:
        return _quiescence(board, alpha, beta, deadline)

    best = -INFINITY
    for move in _ordered_moves(board):
        board.push(move)
        try:
            score = -_search(board, depth - 1, -beta, -alpha, deadline, ply + 1)
        finally:
            board.pop()
        best = max(best, score)
        alpha = max(alpha, score)
        if alpha >= beta:
            break
    return best


def _root_search(board: chess.Board, depth: int, deadline: float) -> tuple[int, chess.Move | None]:
    best_score = -INFINITY
    best_move: chess.Move | None = None
    alpha, beta = -INFINITY, INFINITY
    for move in _ordered_moves(board):
        board.push(move)
        try:
            score = -_search(board, depth - 1, -beta, -alpha, deadline, 1)
        finally:
            board.pop()
        if score > best_score:
            best_score, best_move = score, move
        alpha = max(alpha, score)
    return best_score, best_move


def depth_for_skill(skill: int) -> int:
    if skill <= 4:
        return 1
    if skill <= 9:
        return 2
    if skill <= 14:
        return 3
    return 4


def choose_move(
    board: chess.Board,
    skill: int = 10,
    movetime: float = 0.3,
    max_depth: int | None = None,
    reporter=None,
) -> chess.Move | None:
    """Pick a move for the side to move."""
    legal = list(board.legal_moves)
    if not legal:
        return None

    depth_limit = max_depth or depth_for_skill(skill)
    deadline = time.monotonic() + max(0.05, movetime * 0.9)
    best: chess.Move | None = None
    for depth in range(1, depth_limit + 1):
        try:
            score, candidate = _root_search(board, depth, deadline)
        except SearchTimeout:
            break
        if candidate is not None:
            best = candidate
            if reporter is not None:
                reporter(depth, score, candidate)

    if best is None:
        best = random.choice(legal)
    elif skill <= 6 and random.random() < 0.20:
        # Weaker levels make a random move now and then.
        best = random.choice(legal)
    return best


def _parse_position(line: str) -> chess.Board:
    board = chess.Board()
    tokens = line.split()
    if "startpos" in tokens:
        index = tokens.index("startpos")
        if "moves" in tokens:
            index = tokens.index("moves")
    elif "fen" in tokens:
        start = tokens.index("fen") + 1
        end = tokens.index("moves") if "moves" in tokens else len(tokens)
        board = chess.Board(" ".join(tokens[start:end]))
        index = end
    else:
        index = len(tokens)

    if "moves" in tokens[index:]:
        start = tokens.index("moves", index) + 1
        for uci in tokens[start:]:
            try:
                board.push(chess.Move.from_uci(uci))
            except ValueError:
                break
    return board


def _go_parameters(tokens: list[str]) -> tuple[float, int | None]:
    """Read the time and the depth limit from a "go" command."""
    values: dict[str, int] = {}
    index = 0
    while index < len(tokens):
        token = tokens[index]
        if token in {"wtime", "btime", "winc", "binc", "movetime", "depth", "nodes", "movestogo"}:
            if index + 1 < len(tokens) and tokens[index + 1].lstrip("-").isdigit():
                values[token] = int(tokens[index + 1])
                index += 2
                continue
        index += 1

    if "movetime" in values:
        seconds = values["movetime"] / 1000.0
    elif "wtime" in values or "btime" in values:
        # The engine does not know which side it plays in the GUI, so use the
        # smaller clock to stay safe.
        clocks = [value for key, value in values.items() if key in {"wtime", "btime"}]
        seconds = max(0.1, min(2.0, (min(clocks) / 1000.0) / 30.0))
    else:
        seconds = 0.5
    depth = values.get("depth")
    if depth is not None:
        depth = max(1, min(depth, 5))
    return seconds, depth


def _send(text: str) -> None:
    try:
        sys.stdout.write(text + "\n")
        sys.stdout.flush()
    except (BrokenPipeError, ValueError):
        raise SystemExit(0)


def main() -> int:
    """Run the UCI loop."""
    board = chess.Board()
    skill = 10
    while True:
        line = sys.stdin.readline()
        if not line:
            break
        line = line.strip()
        if not line:
            continue

        if line == "uci":
            _send(f"id name {NAME}")
            _send(f"id author {AUTHOR}")
            _send("option name Skill Level type spin default 10 min 0 max 20")
            _send("uciok")
        elif line == "isready":
            _send("readyok")
        elif line == "ucinewgame":
            board = chess.Board()
        elif line.startswith("setoption"):
            parts = line.split(" name ", 1)
            if len(parts) == 2:
                name, _, value = parts[1].partition(" value ")
                if name.strip().lower() == "skill level":
                    try:
                        skill = max(0, min(20, int(value.strip())))
                    except ValueError:
                        pass
        elif line.startswith("position"):
            try:
                board = _parse_position(line)
            except ValueError:
                board = chess.Board()
        elif line.startswith("go"):
            seconds, depth = _go_parameters(line.split())

            def report(reached: int, score: int, move: chess.Move) -> None:
                _send(f"info depth {reached} score cp {score} pv {move.uci()}")

            move = choose_move(
                board, skill=skill, movetime=seconds, max_depth=depth, reporter=report
            )
            _send(f"bestmove {move.uci()}" if move else "bestmove 0000")
        elif line == "stop":
            continue
        elif line == "quit":
            break
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
