"""ChessMateSolver 核心包：国际象棋「N 步以内将杀」求解器。

本包为纯逻辑实现，**不依赖任何第三方库**，也**不依赖 GUI**（tkinter 只在
chessmate.gui 子包中出现），因此可以在无显示环境下完整测试。

当前进度（Stage 1）：局面状态表示、FEN 解析/序列化、Zobrist 哈希。
后续阶段依次加入着法生成、合法性判定、迭代加深搜索与置换表。
"""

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
from .move import Move
from .position import Position, PositionError
from .rules import (
    DEFAULT_RULES,
    FULL_RULES,
    SIMPLE_RULES,
    STANDARD_RULES,
    Rules,
)

__version__ = "0.1.0"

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
    "Position",
    "PositionError",
    "DEFAULT_RULES",
    "FULL_RULES",
    "SIMPLE_RULES",
    "STANDARD_RULES",
    "Rules",
    "__version__",
]
