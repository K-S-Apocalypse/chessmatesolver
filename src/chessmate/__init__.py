"""ChessMateSolver 核心包：国际象棋「N 步以内将杀」求解器。

本包为纯逻辑实现，**不依赖任何第三方库**，也**不含图形界面**——可视化通过
CLI 的 Unicode / ASCII 文本棋盘完成，因此可以在无显示环境下完整测试。

当前进度（Stage 2）：局面状态表示、FEN 解析/序列化、Zobrist 哈希、攻击检测、
伪合法着法生成与 make/unmake。后续阶段依次加入合法性判定与将死检测、迭代加深
搜索、alpha-beta 剪枝与置换表。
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

__version__ = "0.2.0"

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
    "DEFAULT_RULES",
    "FULL_RULES",
    "SIMPLE_RULES",
    "STANDARD_RULES",
    "Rules",
    "__version__",
]
