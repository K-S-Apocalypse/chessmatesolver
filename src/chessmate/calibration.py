"""Features for estimating a Lichess puzzle rating from a full-rules solution."""

from math import log2

from .constants import QUEEN, ROOK, piece_type
from .legal import generate_legal_moves, generate_legal_moves_with_check
from .move import Move
from .position import Position
from .rules import FULL_RULES

# Fitted on the 360 training rows only. Rebuild via benchmarks/calibrate.py.
INTERCEPT = 1051.761578
WEIGHTS = {
    "score": 1.910062,
    "mate_in": 3.677886,
    "other_checks": 98.689428,
    "replies": 110.582651,
    "nonchecks": 51.661681,
    "captures": -48.990497,
    "taken_next": 162.195640,
    "pieces": 0.432800,
    "queen_finish": -147.738838,
    "rook_finish": -151.460205,
    "king_on_edge": -61.010637,
    "finish_distance": -22.592660,
}


def predict_rating(values: dict[str, float]) -> int:
    """Experimental puzzle rating, not a player rating."""
    return round(INTERCEPT + sum(weight * values[key] for key, weight in WEIGHTS.items()))


def features(position: Position, line: tuple[Move, ...], score: int) -> dict[str, float]:
    """Use only the input board and our own main line, never the source solution."""
    pos = position.copy()
    checks = replies = nonchecks = captures = sacrifices = 0
    for i, move in enumerate(line):
        if i % 2:
            replies += log2(len(generate_legal_moves(pos, FULL_RULES)))
            pos.make_move(move)
            continue
        choices = dict(generate_legal_moves_with_check(pos, FULL_RULES))
        checks += log2(1 + sum(choices.values()) - choices[move])
        nonchecks += not choices[move]
        undo = pos.make_move(move)
        captures += bool(undo.captured_piece)
        if i + 1 < len(line) and line[i + 1].to_square == move.to_square:
            sacrifices += 1

    last = line[-1]
    piece = piece_type(pos.piece_at(*last.to_square))
    row, col = pos.king_square()
    return {
        "score": score,
        "mate_in": (len(line) + 1) // 2,
        "other_checks": checks,
        "replies": replies,
        "nonchecks": nonchecks,
        "captures": captures,
        "taken_next": sacrifices,
        "pieces": sum(bool(p) for rank in position.board for p in rank),
        "queen_finish": int(piece == QUEEN),
        "rook_finish": int(piece == ROOK),
        "king_on_edge": int(row in (0, 7) or col in (0, 7)),
        "finish_distance": max(abs(row - last.to_row), abs(col - last.to_col)),
    }
