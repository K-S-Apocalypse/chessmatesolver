"""ChessMateSolver 核心包：国际象棋「N 步以内将杀」求解器。

本包为纯逻辑实现，**不依赖任何第三方库**，也**不含图形界面**——可视化通过
CLI 的 Unicode / ASCII 文本棋盘完成，因此可以在无显示环境下完整测试。

当前进度（Stage 4）：局面状态表示、FEN 解析/序列化、Zobrist 哈希、攻击检测、
伪合法着法生成、make/unmake、合法性过滤与将死/逼和识别、mate-in-1 求解、
negamax + Alpha-Beta + 迭代加深 → mate-in-2。后续阶段加入置换表与走法排序
（mate-in-3）、王车易位着法生成与完整规则解锁。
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
    moves_needed_to_plies,
    order_moves,
    solve_mate,
)
from .solver import MateResult, solve_mate_in_one

__version__ = "0.4.0"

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
    "MateResult",
    "solve_mate_in_one",
    "DRAW_SCORE",
    "MATE_SCORE",
    "MAX_PLY",
    "MateSearch",
    "moves_needed_to_plies",
    "order_moves",
    "solve_mate",
    "DEFAULT_RULES",
    "FULL_RULES",
    "SIMPLE_RULES",
    "STANDARD_RULES",
    "Rules",
    "__version__",
]
