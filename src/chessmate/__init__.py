"""ChessMateSolver 核心包：国际象棋「N 步以内将杀」求解器。

本包实现着法生成、合法性判定、SAN 记谱、迭代加深、Alpha-Beta 与置换表。
CLI 和 Tkinter 桌面端共享这些接口。核心包不依赖界面或外部引擎。
"""

from .attack import attack_map, is_attacked, is_in_check, piece_attacks
from .constants import (
    BLACK,
    EMPTY,
    KING,
    WHITE,
    opposite,
    piece_type,
    side_of,
    square_name,
)
from .fen import START_FEN, FenError, parse_fen, to_fen
from .legal import (
    Status,
    generate_legal_moves,
    generate_legal_moves_with_check,
    has_legal_move,
    is_checkmate,
    is_legal,
    is_stalemate,
    legal_move_by_uci,
    legal_perft,
    status,
)
from .move import Move, move_sort_key
from .movegen import (
    generate_pseudo_legal_moves,
    move_by_uci,
    perft,
)
from .notation import SAN_PIECE_LETTERS, to_san, to_san_line, to_score
from .position import Position, PositionError, UndoInfo
from .rules import (
    DEFAULT_RULES,
    FULL_RULES,
    SIMPLE_RULES,
    STANDARD_RULES,
    Rules,
)
from .search import (
    DRAW_SCORE,
    MATE_SCORE,
    MAX_PLY,
    MateSearch,
    SearchStopped,
    moves_needed_to_plies,
    order_moves,
    solve_mate,
)
from .solver import MateResult, solve_mate_in_one
from .difficulty import Difficulty, estimate_difficulty
from .trace import SearchTrace
from .variations import shortest_lines

__version__ = "0.5.0"

__all__ = [
    "BLACK",
    "EMPTY",
    "KING",
    "WHITE",
    "opposite",
    "piece_type",
    "side_of",
    "square_name",
    "START_FEN",
    "FenError",
    "parse_fen",
    "to_fen",
    "Move",
    "move_sort_key",
    "Position",
    "PositionError",
    "UndoInfo",
    "attack_map",
    "is_attacked",
    "is_in_check",
    "piece_attacks",
    "generate_pseudo_legal_moves",
    "move_by_uci",
    "perft",
    "Status",
    "generate_legal_moves",
    "generate_legal_moves_with_check",
    "has_legal_move",
    "is_checkmate",
    "is_legal",
    "is_stalemate",
    "legal_move_by_uci",
    "legal_perft",
    "status",
    "SAN_PIECE_LETTERS",
    "to_san",
    "to_san_line",
    "to_score",
    "MateResult",
    "solve_mate_in_one",
    "DRAW_SCORE",
    "MATE_SCORE",
    "MAX_PLY",
    "MateSearch",
    "SearchStopped",
    "moves_needed_to_plies",
    "order_moves",
    "solve_mate",
    "SearchTrace",
    "shortest_lines",
    "Difficulty",
    "estimate_difficulty",
    "DEFAULT_RULES",
    "FULL_RULES",
    "SIMPLE_RULES",
    "STANDARD_RULES",
    "Rules",
    "__version__",
]
