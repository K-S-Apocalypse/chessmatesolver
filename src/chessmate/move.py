"""着法（Move）数据类与 UCI 记谱。

用 NamedTuple 而非普通 class：不可变、可哈希（能直接放进置换表的「最佳着法」
字段），且元组解包在着法生成的内层循环里比属性访问更快。

坐标语义约定：易位着法表示为**王的移动**（白方短易位 = e1->g1，长易位 = e1->c1），
因此 to_uci() 无需为易位写特例，且与主流引擎的 UCI 输出一致，便于交叉验证。

SAN 记谱（如 "Nf3+"、"exd5"）需要局面信息来消歧与判断将军，依赖着法生成，
因此不在本模块，而在 notation.py 中实现——这样 Move 才能保持纯数据。
"""

from __future__ import annotations

from typing import NamedTuple

from .constants import (
    CASTLE_NONE,
    NO_PROMOTION,
    PROMOTION_NAME_TO_TYPE,
    PROMOTION_TYPE_NAMES,
    parse_square_name,
    piece_type,
    square_name,
)


class Move(NamedTuple):
    from_row: int
    from_col: int
    to_row: int
    to_col: int
    # 升变后的棋子类型（QUEEN/ROOK/BISHOP/KNIGHT），NO_PROMOTION 表示不升变
    promotion: int = NO_PROMOTION
    # 吃过路兵：被吃的兵不在 to_square 上，unmake 时必须据此还原
    is_en_passant: bool = False
    # 非 0 时本着为易位，值为对应的易位权位掩码（如 CASTLE_WHITE_KINGSIDE）
    castling: int = CASTLE_NONE

    @property
    def from_square(self) -> tuple[int, int]:
        return (self.from_row, self.from_col)

    @property
    def to_square(self) -> tuple[int, int]:
        return (self.to_row, self.to_col)

    @property
    def is_castling(self) -> bool:
        return self.castling != CASTLE_NONE

    @property
    def is_promotion(self) -> bool:
        return self.promotion != NO_PROMOTION

    def to_uci(self) -> str:
        """转 UCI 长记谱，如 "e2e4"、"e7e8q"、"e1g1"。"""
        text = square_name(self.from_row, self.from_col) + square_name(self.to_row, self.to_col)
        if self.is_promotion:
            text += PROMOTION_TYPE_NAMES[self.promotion]
        return text

    @classmethod
    def from_uci(cls, text: str) -> "Move":
        """从 UCI 长记谱构造。

        注意：这里无法判定 is_en_passant / castling，因为两者取决于局面状态。
        这两个字段由 movegen 在实际生成着法时填充。本方法只用于测试与人工输入。
        """
        text = text.strip().lower()
        if len(text) not in (4, 5):
            raise ValueError(f"非法 UCI 着法: {text!r}（应形如 'e2e4' 或 'e7e8q'）")
        from_row, from_col = parse_square_name(text[0:2])
        to_row, to_col = parse_square_name(text[2:4])
        promotion = NO_PROMOTION
        if len(text) == 5:
            letter = text[4]
            if letter not in PROMOTION_NAME_TO_TYPE:
                raise ValueError(f"非法升变棋子: {letter!r}（应为 q/r/b/n）")
            promotion = PROMOTION_NAME_TO_TYPE[letter]
        return cls(from_row, from_col, to_row, to_col, promotion)

    def __str__(self) -> str:
        return self.to_uci()


def move_sort_key(move: Move, captured_piece: int) -> tuple[int, int]:
    """着法排序键（Stage 5 的走法排序使用）：被吃子价值高者优先。

    排序只影响搜索速度（剪枝率），不影响结果正确性——这个区分在 docs/design.md
    中与「贪心」知识点对应说明。
    """
    # 棋子类型编号 1=P 2=N 3=B 4=R 5=Q 6=K，价值大致随之递增，取负实现降序；
    # 第二键用 UCI 串保证排序稳定，使搜索结果可复现。
    return (-piece_type(captured_piece), move.to_uci())
