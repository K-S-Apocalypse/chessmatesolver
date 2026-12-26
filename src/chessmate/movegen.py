"""伪合法着法生成（pseudo-legal move generation）。

**「伪合法」的含义与边界。** 本模块生成的着法满足全部*棋子走法*规则——方向、
距离、不能落到己方子力占据的格子、兵的双步必须两格皆空、吃过路兵的目标格必须
与局面状态一致——但**不检查走完之后己方王是否被将军**。

这不是偷懒，而是搜索引擎的标准做法：

  1. 合法性判定的代价（一次 is_in_check）远高于生成代价，而绝大多数生成出来的
     着法都是合法的，先全量生成再过滤会做很多无用功；
  2. 在 negamax 里，「是否送将」等价于「对手下一步能否吃掉我的王」，因此可以
     在搜索中用*吃掉王*来替代显式判定，省掉整层过滤；
  3. Stage 3 需要的 legality 过滤（用于判断将死/逼和）会单独实现，只在那条路径
     上付出代价。

生成顺序是「按棋盘行列从 (0,0) 到 (7,7) 扫描」，即从第 8 横线（黑方底线）开始。
这是一个*确定*的顺序，因此对着法列表排序或取第一个满足条件的着法都可复现——
对回归测试很重要。

王车易位的生成在伪合法层中检查易位权、车与王的位置、通路空格，以及王的起点、
途经点和终点是否受攻击。其余着法仍由 legal.py 检查走后王是否安全。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Optional

from .constants import (
    BLACK_HOME_ROW,
    BLACK,
    BLACK_PROMOTION_ROW,
    BLACK_PAWN_START_ROW,
    BOARD_SIZE,
    CASTLE_BLACK_KINGSIDE,
    CASTLE_BLACK_QUEENSIDE,
    CASTLE_WHITE_KINGSIDE,
    CASTLE_WHITE_QUEENSIDE,
    CASTLING_ROOK_SQUARES,
    EMPTY,
    KING,
    NO_PROMOTION,
    PAWN,
    PAWN_PUSH_DELTA,
    PROMOTION_TYPES,
    QUEEN,
    ROOK,
    SLIDING_DELTAS,
    STEPPER_DELTAS,
    WHITE_PROMOTION_ROW,
    WHITE,
    WHITE_HOME_ROW,
    WHITE_PAWN_START_ROW,
    in_board,
    side_of,
)
from .attack import is_attacked
from .move import Move
from .rules import DEFAULT_RULES, Rules

if TYPE_CHECKING:
    from .position import Position


def _add_promotions(
    moves: list[Move],
    from_row: int,
    from_col: int,
    to_row: int,
    to_col: int,
    rules: Rules,
) -> None:
    """为一个到达底线的兵着法追加升变选项。

    rules.promotion_full 为 False 时只追加升后。这是本项目性价比最高的规则简化：
    到底线的分支因子从 4 降到 1，而绝大多数将杀题的升变着本身就是升后。
    """
    types = PROMOTION_TYPES if rules.promotion_full else (QUEEN,)
    for ptype in types:
        moves.append(Move(from_row, from_col, to_row, to_col, promotion=ptype))


def _gen_pawn(
    position: "Position",
    rules: Rules,
    row: int,
    col: int,
    moves: list[Move],
) -> None:
    """兵的着法：单步推、双步推、斜向吃子、吃过路兵，后两者可能触发升变。

    注意「兵的攻击范围」与「兵的可走范围」是两回事：斜前方为空时不能走过去，
    但那格仍被这个兵攻击。本函数只处理*可走*，攻击范围在 attack.py 中处理。
    """
    board = position.board
    side = position.side
    push = PAWN_PUSH_DELTA[side]
    # push < 0 即白方（白兵向 row 递减方向推进）
    start_row = WHITE_PAWN_START_ROW if push < 0 else BLACK_PAWN_START_ROW
    promo_row = WHITE_PROMOTION_ROW if push < 0 else BLACK_PROMOTION_ROW

    # --- 直线推进 ---
    one = row + push
    if in_board(one, col) and board[one][col] == EMPTY:
        if one == promo_row:
            _add_promotions(moves, row, col, one, col, rules)
        else:
            moves.append(Move(row, col, one, col, NO_PROMOTION))
            # 双步推：只有仍在初始行、且途经格与落点都为空时才允许。
            # row == start_row 保证 two 一定在棋盘内（6->4 / 1->3）。
            two = one + push
            if row == start_row and board[two][col] == EMPTY:
                moves.append(Move(row, col, two, col, NO_PROMOTION))

    # --- 斜向吃子与吃过路兵 ---
    for d_col in (-1, 1):
        to_col = col + d_col
        if not in_board(one, to_col):
            continue
        target = board[one][to_col]
        if target != EMPTY:
            if side_of(target) != side:
                if one == promo_row:
                    _add_promotions(moves, row, col, one, to_col, rules)
                else:
                    moves.append(Move(row, col, one, to_col, NO_PROMOTION))
        elif rules.en_passant and position.ep_square == (one, to_col):
            # 目标格为空但局面记录了过路兵格：被吃的兵在 (row, to_col)
            moves.append(Move(row, col, one, to_col, NO_PROMOTION, is_en_passant=True))


def _gen_sliding(
    board: list[list[int]],
    side: int,
    row: int,
    col: int,
    ptype: int,
    moves: list[Move],
) -> None:
    """象/车/后：沿各方向逐格推进，空格可落子，遇到首个棋子后停止。"""
    for d_row, d_col in SLIDING_DELTAS[ptype]:
        r, c = row + d_row, col + d_col
        while in_board(r, c):
            target = board[r][c]
            if target == EMPTY:
                moves.append(Move(row, col, r, c))
            else:
                if side_of(target) != side:
                    moves.append(Move(row, col, r, c))
                break          # 己方子力阻挡或吃子后都不能继续穿透
            r += d_row
            c += d_col


def _gen_stepper(
    board: list[list[int]],
    side: int,
    row: int,
    col: int,
    ptype: int,
    moves: list[Move],
) -> None:
    """马与王：八个方向各一格，目标格为空或为敌子即可落子。"""
    for d_row, d_col in STEPPER_DELTAS[ptype]:
        r, c = row + d_row, col + d_col
        if not in_board(r, c):
            continue
        target = board[r][c]
        if target == EMPTY or side_of(target) != side:
            moves.append(Move(row, col, r, c))


def _gen_castling(position: "Position", row: int, col: int, moves: list[Move]) -> None:
    """追加当前王可走的易位着法（包括易位专属的攻击格约束）。"""
    side = position.side
    home_row = WHITE_HOME_ROW if side == WHITE else BLACK_HOME_ROW
    if row != home_row or col != 4 or position.board[row][col] != (side | KING):
        return

    enemy = side ^ 8
    board = position.board
    options = (
        (CASTLE_WHITE_KINGSIDE if side == WHITE else CASTLE_BLACK_KINGSIDE,
         7, (5, 6), 5, 6),
        (CASTLE_WHITE_QUEENSIDE if side == WHITE else CASTLE_BLACK_QUEENSIDE,
         0, (1, 2, 3), 3, 2),
    )
    for right, rook_col, empty_cols, transit_col, king_dest in options:
        if not (position.castling & right):
            continue
        if board[home_row][rook_col] != (side | ROOK):
            continue
        if any(board[home_row][c] != EMPTY for c in empty_cols):
            continue
        if is_attacked(position, home_row, 4, enemy):
            continue

        # 测试途经格时移开王，避免王原格遮挡敌方射线。
        board[home_row][4] = EMPTY
        board[home_row][transit_col] = side | KING
        transit_attacked = is_attacked(position, home_row, transit_col, enemy)
        board[home_row][transit_col] = EMPTY
        board[home_row][4] = side | KING
        if transit_attacked:
            continue

        # 终点也在王移开后检测，防止被原格上的王遮住攻击线。
        rook_from, rook_to = CASTLING_ROOK_SQUARES[right]
        board[home_row][4] = EMPTY
        board[rook_from[0]][rook_from[1]] = EMPTY
        board[home_row][king_dest] = side | KING
        board[rook_to[0]][rook_to[1]] = side | ROOK
        dest_attacked = is_attacked(position, home_row, king_dest, enemy)
        board[rook_to[0]][rook_to[1]] = EMPTY
        board[home_row][king_dest] = EMPTY
        board[rook_from[0]][rook_from[1]] = side | ROOK
        board[home_row][4] = side | KING
        if not dest_attacked:
            moves.append(Move(home_row, 4, home_row, king_dest, castling=right))


def generate_pseudo_legal_moves(
    position: "Position",
    rules: Rules = DEFAULT_RULES,
) -> list[Move]:
    """生成当前走子方的全部伪合法着法。

    复杂度 O(64 + 着法数)：外层是一次完整的棋盘扫描（固定 64 格），内层每个
    棋子的代价与其射程成正比。开局约 20 手、中局约 35-40 手，这个分支因子
    正是 mate-in-3 必须依赖 alpha-beta 剪枝与置换表的原因。
    """
    board = position.board
    side = position.side
    moves: list[Move] = []

    for row in range(BOARD_SIZE):
        cells = board[row]
        for col in range(BOARD_SIZE):
            piece = cells[col]
            if piece == EMPTY or side_of(piece) != side:
                continue
            ptype = piece & 7                       # 与 constants.piece_type 同义，内联省一次调用
            if ptype == PAWN:
                _gen_pawn(position, rules, row, col, moves)
            elif ptype in SLIDING_DELTAS:
                _gen_sliding(board, side, row, col, ptype, moves)
            else:
                _gen_stepper(board, side, row, col, ptype, moves)
                if ptype == KING and rules.castling:
                    _gen_castling(position, row, col, moves)

    return moves


def perft(
    position: "Position",
    depth: int,
    rules: Rules = DEFAULT_RULES,
) -> int:
    """性能测试（performance test）：统计从当前局面出发 depth 层伪合法着法的叶节点数。

    perft 是着法生成器的事实标准自检手段——它把「走法生成 + make/unmake」这条
    链路上的任何错误都放大成一个可对照的整数。数值与社区公布的 perft 结果逐位
    相同才算通过；错一个分支（例如漏掉双步推的阻挡判定）就会在 depth 3 处爆出
    巨大偏差。

    这里是伪合法 perft：叶节点数与合法 perft 一致的前提是「搜索深度内不可能吃掉
    王」。该前提在 depth <= 3 时成立（吃王要求上一手送将，而送将本身需要先有
    合法着法把王走到被攻击格，depth 3 内构不成这种链路），tests/test_perft.py
    对此有说明。

    递归实现，depth == 0 为基例；返回值为 int，不会溢出（Python 整数无上限）。
    """
    if depth <= 0:
        return 1
    moves = generate_pseudo_legal_moves(position, rules)
    if depth == 1:
        return len(moves)          # 叶子层无需 make/unmake，直接计数
    total = 0
    for move in moves:
        undo = position.make_move(move)
        total += perft(position, depth - 1, rules)
        position.unmake_move(undo)
    return total


def move_by_uci(
    position: "Position",
    text: str,
    rules: Rules = DEFAULT_RULES,
) -> Optional[Move]:
    """在生成的着法列表里按 UCI 串查找着法；找不到返回 None。

    存在意义：Move.from_uci 无法还原 is_en_passant / promotion 等依赖局面的字段，
    而 CLI 接受的是用户输入的 UCI 串。正确做法是先生成完整列表再匹配，让局面
    提供这些字段，而不是猜测。
    """
    wanted = text.strip().lower()
    for move in generate_pseudo_legal_moves(position, rules):
        if move.to_uci() == wanted:
            return move
    return None
