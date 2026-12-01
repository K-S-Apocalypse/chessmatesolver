"""ChessMateSolver 核心包：国际象棋「N 步以内将杀」求解器。

本包为纯逻辑实现，**不依赖任何第三方库**，也**不含图形界面**——可视化通过
CLI 的 Unicode / ASCII 文本棋盘完成，因此可以在无显示环境下完整测试。

当前进度（Stage 4 + v0.5 记谱层）：局面状态表示、FEN 解析/序列化、Zobrist 哈希、
攻击检测、伪合法着法生成、make/unmake、合法性过滤与将死/逼和识别、mate-in-1 求解、
negamax + Alpha-Beta + 迭代加深 → mate-in-2、SAN 标准代数记谱。后续阶段加入
置换表（mate-in-3）、王车易位着法生成与完整规则解锁。

**与界面层的约定（为将来的 GUI 预留）**：本包内的函数一律**只返回数据或字符串，
不做任何 I/O**。棋盘的呈现由 `Position.to_unicode()` / `to_ascii()` 给出文本，
着法的人类可读形式由 `notation.to_san()` / `to_score()` 给出，求解结果由
`MateResult` 这个数据对象承载。任何界面（CLI 或图形界面）都只需调用这三类
函数再自行决定怎么画，不需要改动本包。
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
    moves_needed_to_plies,
    order_moves,
    solve_mate,
)
from .solver import MateResult, solve_mate_in_one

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
