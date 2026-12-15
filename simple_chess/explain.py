"""Say why the engine likes a move, in words a player can read.

The engine gives a score and a best line.  It does not give a reason.  This
module looks at the position and the move and describes what the move does:
it takes a piece, it gives check, it attacks two pieces, and so on.
"""

from __future__ import annotations

import chess

PIECE_NAME = {
    chess.PAWN: "pawn",
    chess.KNIGHT: "knight",
    chess.BISHOP: "bishop",
    chess.ROOK: "rook",
    chess.QUEEN: "queen",
    chess.KING: "king",
}

PIECE_VALUE = {
    chess.PAWN: 1,
    chess.KNIGHT: 3,
    chess.BISHOP: 3,
    chess.ROOK: 5,
    chess.QUEEN: 9,
    chess.KING: 0,
}

#: Squares of the four central squares.
CENTRE = frozenset({chess.D4, chess.E4, chess.D5, chess.E5})


def _name(piece_type: int) -> str:
    return PIECE_NAME.get(piece_type, "piece")


def _captured_square(board: chess.Board, move: chess.Move) -> chess.Square:
    """The square of the piece that the move takes, also for en passant."""
    if board.is_en_passant(move):
        file = chess.square_file(move.to_square)
        rank = chess.square_rank(move.from_square)
        return chess.square(file, rank)
    return move.to_square


def _fork_squares(after: chess.Board, move: chess.Move, color: bool) -> list[chess.Square]:
    """Enemy pieces of value that the moved piece attacks at the same time."""
    found: list[chess.Square] = []
    for square, target in after.piece_map().items():
        if target.color == color or target.piece_type == chess.KING:
            continue
        if PIECE_VALUE[target.piece_type] < 3:
            continue
        if move.to_square in after.attackers(color, square):
            found.append(square)
    return found


def explain_move(
    board: chess.Board,
    move: chess.Move,
    centipawns: int | None = None,
    mate: int | None = None,
) -> str:
    """One or two short sentences about a move in this position."""
    piece = board.piece_at(move.from_square)
    if piece is None or move not in board.legal_moves:
        return ""

    after = board.copy(stack=False)
    after.push(move)
    facts: list[str] = []
    but = ""

    if board.is_castling(move):
        facts.append("puts the king behind the pawns and brings the rook out")
    if move.promotion:
        facts.append(f"makes a new {_name(move.promotion)}")

    if board.is_capture(move):
        square = _captured_square(board, move)
        victim = board.piece_at(square)
        if victim is not None:
            facts.append(f"takes the {_name(victim.piece_type)} on {chess.square_name(square)}")
            gain = PIECE_VALUE[victim.piece_type] - PIECE_VALUE[piece.piece_type]
            attacked = after.is_attacked_by(after.turn, move.to_square)
            defended = after.is_attacked_by(piece.color, move.to_square)
            if gain >= 2 and not attacked:
                facts.append("wins material")
            elif attacked and not defended and gain < 2:
                but = "the piece can be taken back"

    if after.is_checkmate():
        facts.append("gives checkmate")
    elif after.is_check():
        facts.append("gives check to the king")

    if not after.is_checkmate() and len(facts) < 2:
        forks = _fork_squares(after, move, piece.color)
        if len(forks) >= 2:
            first = forks[0]
            second = forks[1]
            facts.append(
                f"attacks the {_name(after.piece_at(first).piece_type)} on "
                f"{chess.square_name(first)} and the "
                f"{_name(after.piece_at(second).piece_type)} on "
                f"{chess.square_name(second)} at the same time"
            )

    if len(facts) < 2:
        home = 0 if piece.color == chess.WHITE else 7
        if piece.piece_type in (chess.KNIGHT, chess.BISHOP):
            if chess.square_rank(move.from_square) == home:
                facts.append("brings a new piece into the game")
        if move.to_square in CENTRE:
            if piece.piece_type == chess.PAWN:
                facts.append("takes space in the centre")
            else:
                facts.append("puts the piece in the centre")

    if not facts:
        facts.append("keeps the position safe and active")

    body = "It " + " and ".join(facts[:2])
    if but:
        body = f"{body}, but {but}"

    score = ""
    if mate is not None:
        side = "White" if mate > 0 else "Black"
        score = f"The engine sees mate in {abs(mate)} for {side}."
    elif centipawns is not None:
        if abs(centipawns) < 25:
            score = f"The position is about equal ({centipawns / 100:+.2f})."
        elif centipawns > 0:
            score = f"The engine scores {centipawns / 100:+.2f} for White."
        else:
            score = f"The engine scores {abs(centipawns) / 100:+.2f} for Black."

    return f"{body}. {score}".strip()
