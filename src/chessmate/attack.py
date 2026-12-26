"""攻击检测：判断某个格子是否被某一方的棋子攻击。

实现方式是**从目标格反向扫描**，而不是遍历该方的所有棋子：
  - 兵、马、王：只需检查固定的几个格子，一步到位；
  - 象、车、后：沿射线由内向外推进，遇到的第一个棋子若属于 by_side 且类型匹配，
    则该格被攻击；否则射线被挡住，继续往外没有意义。

这样单次查询的代价与「射线长度」成正比，而与棋盘上的子力总数无关，因此适合
`is_in_check` 这种在合法性过滤中被高频调用的场景。

`attack_map` 是反向的：遍历某一方所有棋子，正向标出它们攻击到的全部格子，得到
一个 8×8 布尔矩阵。它比逐格调用 is_attacked 更适合「一次要问很多格」的场合
（例如可视化与调试）。两者对同一局面必须完全一致，测试里用这一点交叉验证。

一个容易混淆的点：**兵的攻击范围与兵的可走范围不同**。兵只能斜向吃子，所以即使
斜前方是空格，那一格仍然处于被攻击状态。attack_map 与 is_attacked 都按「攻击」
而非「可走」计算，这正是易位「不得穿过被攻击格」判定所需要的语义。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterator, Optional

from .constants import (
    BISHOP,
    BISHOP_DELTAS,
    BLACK,
    BOARD_SIZE,
    EMPTY,
    KING,
    KING_DELTAS,
    KNIGHT,
    KNIGHT_DELTAS,
    PAWN,
    PAWN_PUSH_DELTA,
    QUEEN,
    ROOK,
    ROOK_DELTAS,
    SLIDING_DELTAS,
    STEPPER_DELTAS,
    WHITE,
    in_board,
    opposite,
    piece_type,
    side_of,
)

if TYPE_CHECKING:
    from .position import Position


def _ray(row, col, dr, dc):
    row, col = row + dr, col + dc
    while in_board(row, col):
        yield row, col
        row, col = row + dr, col + dc


def _geometry(row, col):
    # 边界与方向由格子决定，查询时只需读取棋子和判断阻挡。
    def sources(deltas):
        return tuple((row + dr, col + dc) for dr, dc in deltas
                     if in_board(row + dr, col + dc))

    rays = tuple((kind, tuple(_ray(row, col, dr, dc)))
                 for kind, deltas in ((ROOK, ROOK_DELTAS), (BISHOP, BISHOP_DELTAS))
                 for dr, dc in deltas if in_board(row + dr, col + dc))
    return (sources(KNIGHT_DELTAS), sources(KING_DELTAS), rays)


_GEOMETRY = {(r, c): _geometry(r, c) for r in range(8) for c in range(8)}


def _check_targets(king, side):
    """各类棋子在空棋盘上能直接将军的落点。实际走子后还要复核遮挡。"""
    knights, kings, rays = _GEOMETRY[king]
    r, c = king
    pawn_row = r - PAWN_PUSH_DELTA[side]
    targets = {
        PAWN: {(pawn_row, c - 1), (pawn_row, c + 1)},
        KNIGHT: set(knights), KING: set(kings), BISHOP: set(), ROOK: set(),
    }
    for kind, ray in rays:
        targets[kind].update(ray)
    targets[QUEEN] = targets[BISHOP] | targets[ROOK]
    return targets


CHECK_TARGETS = {(king, side): _check_targets(king, side)
                 for king in _GEOMETRY for side in (WHITE, BLACK)}


def discovery_blockers(position: "Position", king: tuple[int, int]):
    """找出移开后能露出己方车、象、后攻击线的己方棋子。"""
    side = position.side
    blockers = set()
    for kind, ray in _GEOMETRY[king][2]:
        first = None
        for r, c in ray:
            piece = position.board[r][c]
            if not piece:
                continue
            if side_of(piece) != side:
                break
            if first is not None:
                if piece_type(piece) in (kind, QUEEN):
                    blockers.add(first)
                break
            first = (r, c)
    return blockers


def is_attacked(position: "Position", row: int, col: int, by_side: int) -> bool:
    """从目标格反向检查，滑动子只需考察每条射线上的第一个棋子。"""
    board = position.board
    pawn_row = row - PAWN_PUSH_DELTA[by_side]
    if 0 <= pawn_row < 8:
        pawn = by_side | PAWN
        cells = board[pawn_row]
        if (col and cells[col - 1] == pawn) or (col < 7 and cells[col + 1] == pawn):
            return True

    knights, kings, rays = _GEOMETRY[row, col]
    knight = by_side | KNIGHT
    for r, c in knights:
        if board[r][c] == knight:
            return True
    king = by_side | KING
    for r, c in kings:
        if board[r][c] == king:
            return True
    queen = by_side | QUEEN
    for kind, ray in rays:
        for r, c in ray:
            piece = board[r][c]
            if piece:
                if piece == queen or piece == by_side | kind:
                    return True
                break
    return False


def piece_attacks(board: list[list[int]], row: int, col: int, piece: int) -> Iterator[tuple[int, int]]:
    """生成 (row, col) 上这个棋子攻击到的所有格子。

    与「该棋子能走到哪」不同：这里不考虑目标格上有没有子、也不考虑己方子力阻挡
    之外的规则限制。滑动棋子会标出射线上的第一个阻挡格（它确实被攻击）后停止。
    """
    ptype = piece_type(piece)
    side = side_of(piece)

    if ptype == PAWN:
        push = PAWN_PUSH_DELTA[side]
        for d_col in (-1, 1):
            r, c = row + push, col + d_col
            if in_board(r, c):
                yield (r, c)
        return

    if ptype in STEPPER_DELTAS:
        # 马与王同为单步棋子：八个方向各一格，与目标格上有无棋子无关
        for d_row, d_col in STEPPER_DELTAS[ptype]:
            r, c = row + d_row, col + d_col
            if in_board(r, c):
                yield (r, c)
        return

    # 象 / 车 / 后：沿各方向推进到首个阻挡格为止
    for d_row, d_col in SLIDING_DELTAS[ptype]:
        r, c = row + d_row, col + d_col
        while in_board(r, c):
            yield (r, c)
            if board[r][c] != EMPTY:
                break
            r += d_row
            c += d_col


def attack_map(position: "Position", by_side: int) -> list[list[bool]]:
    """返回 8×8 布尔矩阵，标记 by_side 攻击到的所有格子。"""
    board = position.board
    attacked = [[False] * BOARD_SIZE for _ in range(BOARD_SIZE)]
    for row in range(BOARD_SIZE):
        for col in range(BOARD_SIZE):
            piece = board[row][col]
            if piece == EMPTY or side_of(piece) != by_side:
                continue
            for r, c in piece_attacks(board, row, col, piece):
                attacked[r][c] = True
    return attacked


def is_in_check(position: "Position", side: Optional[int] = None) -> bool:
    """判断某一方的王是否正被攻击；默认检查当前走子方。"""
    side = position.side if side is None else side
    king_square = position.king_square(side)
    if king_square is None:
        # 只在伪合法搜索中短暂出现（王被吃掉后尚未撤销），此时不构成将军
        return False
    return is_attacked(position, king_square[0], king_square[1], opposite(side))
