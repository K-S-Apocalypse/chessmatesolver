"""Zobrist 哈希：把局面压成一个 64 位整数，作为置换表的键。

原理：为每个「(棋子, 格子) 组合」、走子方、易位权、过路兵线各分配一个随机
64 位数；局面的哈希 = 所有在场要素对应随机数的 XOR。XOR 自逆且可交换，因此
走一步棋只需对**发生变化的要素**做常数次 XOR，即 O(1) 增量更新，无需重扫棋盘。

**易位权与过路兵线必须进键。** 这是本项目最容易出 bug 的地方：两个 8×8 矩阵
完全相同但易位权不同的局面，合法着法集合是不同的；若把它们当成同一个节点复用
缓存结果，搜索会给出错误答案。因此「棋盘矩阵」并不构成完整的局面状态。

过路兵只哈希**列（file）**而非整格：在走子方已定的前提下，过路兵格的横线是唯一
确定的（白方走子时必在第 6 横线，黑方走子时必在第 3 横线），所以 (side, file)
与整格一一对应。只存列既省一张表，也与 Position.__eq__ 的字段保持一致。

两类原语的语义必须分清（混用会导致哈希错乱）：
  - toggle_*  只 XOR 一次。用于「加入或移除某个存在的要素」，调用两次即还原。
  - set_*     XOR 两次（旧值 ^ 新值）。用于「把一个要素替换成另一个值」。

随机表用固定种子生成，保证跨进程、跨机器可复现——否则测试结果无法重跑验证。
"""

from __future__ import annotations

import random
from typing import TYPE_CHECKING, Optional

from .constants import BLACK, BOARD_SIZE, CASTLE_ALL, square_index

if TYPE_CHECKING:
    from .position import Position

_SEED = 0x5EED_C0DE   # 固定种子，保证随机表跨进程可复现
_NUM_PIECE_CODES = 16   # 棋子编码取值 0..14；索引 0（EMPTY）预留但不会被使用

_rng = random.Random(_SEED)

# PIECE_SQUARE[piece][square] -> 随机 64 位整数
PIECE_SQUARE: list[list[int]] = [
    [_rng.getrandbits(64) for _ in range(BOARD_SIZE * BOARD_SIZE)]
    for _ in range(_NUM_PIECE_CODES)
]

# 走子方：黑方走子时 XOR 进去，白方走子时不 XOR（即对应 0）
SIDE_KEY: int = _rng.getrandbits(64)

# 易位权：直接用 4 位掩码（0..15）索引，每个掩码一个独立随机数。
# 掩码 0（无易位权）取 0，这样它不会给所有 key 加一个常量偏移。
CASTLING_KEYS: list[int] = [0] + [_rng.getrandbits(64) for _ in range(CASTLE_ALL)]

# 过路兵线：a..h 共 8 列各一个随机数
EP_FILE_KEYS: list[int] = [_rng.getrandbits(64) for _ in range(BOARD_SIZE)]


def compute_key(position: "Position") -> int:
    """全量计算局面哈希。用于构造新局面，以及校验增量更新是否正确。"""
    key = 0
    for row in range(BOARD_SIZE):
        row_cells = position.board[row]
        for col in range(BOARD_SIZE):
            piece = row_cells[col]
            if piece:
                key ^= PIECE_SQUARE[piece][square_index(row, col)]
    if position.side == BLACK:
        key ^= SIDE_KEY
    key ^= CASTLING_KEYS[position.castling & CASTLE_ALL]
    if position.ep_square is not None:
        key ^= EP_FILE_KEYS[position.ep_square[1]]
    return key


# --- toggle_*：加入或移除一个要素，同一函数调用两次即还原 ---

def toggle_piece(key: int, piece: int, row: int, col: int) -> int:
    return key ^ PIECE_SQUARE[piece][square_index(row, col)]


def toggle_side(key: int) -> int:
    """换手。每走一个半着调用一次。"""
    return key ^ SIDE_KEY


# --- set_*：把一个要素替换成另一个值，需 XOR 旧值再 XOR 新值 ---

def set_castling(key: int, old_castling: int, new_castling: int) -> int:
    return key ^ CASTLING_KEYS[old_castling & CASTLE_ALL] ^ CASTLING_KEYS[new_castling & CASTLE_ALL]


def set_ep_file(key: int, old_ep_col: Optional[int], new_ep_col: Optional[int]) -> int:
    """None 表示「无过路兵」，对应 0（不改变 key）。"""
    if old_ep_col is not None:
        key ^= EP_FILE_KEYS[old_ep_col]
    if new_ep_col is not None:
        key ^= EP_FILE_KEYS[new_ep_col]
    return key
