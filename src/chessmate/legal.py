"""合法性过滤、将杀与逼和识别（Stage 3）。

Stage 2 生成的是**伪合法**着法：符合棋子走法，但不检查「走完后己方王是否被
将军」。本模块在其之上补一层过滤，并给出三条终局判定。

**为什么过滤用 make/unmake 而不是直接推导被钉死（pin）。**
另一条路线是「静态分析」：找出所有钉住己方棋子的射线，把被钉棋子的着法限制在
射线方向上。这条路更快，但要单独处理四种情形——普通钉、双将（必须动王）、
吃过路兵造成的横向暴露、易位途经被攻击格——每一种都是经典的出错点。

make/unmake 路线只有一个判据：走完之后己方王被攻击吗？它天然覆盖上述全部情形，
包括最阴险的一个：**吃过路兵可能同时移走两个兵，从而暴露己方王**。例如
`8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1`，黑方 ...exd3 e.p. 之后 d4 与 e4
两格同时清空，第 4 横线被打开，a4 的黑王暴露在 h4 白后的射程下。这个着法在
伪合法列表里存在，必须被过滤掉。用静态钉分析要专门为它写代码；用 make/unmake
则一行都不用写。

代价是每个着法多一次 make + is_attacked + unmake。实测起始局面 perft(4)：伪合法
0.152s（130 万节点/秒），合法 1.059s（18.6 万节点/秒），**慢约 7 倍**。其中一部分
差距来自 legal_perft 无法使用「叶子层直接计数」的捷径——叶子层的着法也必须逐个
过滤，而伪合法版本可以直接取 len(moves)。换来的是正确性可被外部验证：合法
perft(4) = 197281，与社区公布值逐位相同。Stage 5 引入置换表与走法排序后会重新
评估这里的性能取舍。

**将杀判定为什么用 has_legal_move 而不是 len(generate_legal_moves()) == 0。**
将杀/逼和判定只需要「存在性」，不需要完整列表。has_legal_move 找到第一个合法
着法就返回，在多数局面里只检查少数几个着法；而构造完整列表要付出全部代价后
再扔掉。搜索树的每个节点都要问一次这个问题，差别会累积成倍。
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING, Optional

from .attack import CHECK_TARGETS, discovery_blockers, is_attacked, is_in_check
from .constants import opposite, piece_type
from .move import Move
from .movegen import generate_pseudo_legal_moves
from .rules import DEFAULT_RULES, Rules

if TYPE_CHECKING:
    from .position import Position


class Status(Enum):
    """当前局面对走子方而言的状态。

    刻意**不含**「子力不足和棋」（K vs K、K+B vs K 等）：本项目只回答「能否在
    N 步内将杀」，而子力不足意味着永远无法将杀——这一点由求解器返回「无解」
    来表达，不需要单独的终局状态。见 docs/rules_scope.md。
    """

    ONGOING = "ongoing"          # 有合法着法，且未被将军
    CHECK = "check"              # 有合法着法，且正被将军
    CHECKMATE = "checkmate"      # 被将军且无合法着法
    STALEMATE = "stalemate"      # 未被将军且无合法着法


def _leaves_king_safe(position: "Position", move: Move, side: int) -> bool:
    """走完 move 后 side 方的王是否仍然安全。side 必须是 move 的走子方。"""
    undo = position.make_move(move)
    king = position.king_square(side)
    # king 为 None 只在伪合法搜索中王已被吃掉时出现；此时不构成送将
    safe = king is None or not is_attacked(
        position, king[0], king[1], opposite(side)
    )
    position.unmake_move(undo)
    return safe


def is_legal(position: "Position", move: Move) -> bool:
    """判断一个（伪合法）着法是否合法。move 必须来自当前走子方。"""
    return _leaves_king_safe(position, move, position.side)


def generate_legal_moves(
    position: "Position",
    rules: Rules = DEFAULT_RULES,
) -> list[Move]:
    """生成当前走子方的全部合法着法（按伪合法生成顺序，确定性）。"""
    side = position.side
    return [
        move
        for move in generate_pseudo_legal_moves(position, rules)
        if _leaves_king_safe(position, move, side)
    ]


def generate_legal_moves_with_check(
    position: "Position",
    rules: Rules = DEFAULT_RULES,
) -> list[tuple[Move, bool]]:
    """生成合法着法，并顺带标记每着走完后是否**将军对手**。

    Stage 4 的走法排序（将军着法优先）需要这个标记。之所以不分成两步做：合法性
    过滤本身就要 make/unmake 一趟，而将军判定同样必须在走完之后的局面上问一次
    is_in_check——合并到同一对 make/unmake 里，两次 is_attacked 共用一次局面改写。
    分成两步则要 make/unmake 两趟，白白翻倍。

    注意 `is_in_check(position, side)` 里的 side 是**刚走完的那一方**（其王是否
    暴露），而 `is_in_check(position)` 问的是新的走子方（是否被将军）。同一次
    make 之后两次调用，参数不同、含义相反，这是本函数最容易看错的地方。

    与 generate_legal_moves 并列保留、而不是让后者复用前者：标注将军要多做一次
    is_attacked，只有搜索内部需要它，普通调用方（CLI 的 moves 命令、测试）不该
    为此付钱。
    """
    side = position.side
    annotated: list[tuple[Move, bool]] = []
    for move in generate_pseudo_legal_moves(position, rules):
        undo = position.make_move(move)
        if not is_in_check(position, side):
            annotated.append((move, is_in_check(position)))
        position.unmake_move(undo)
    return annotated


def generate_legal_checks(position: "Position", rules: Rules = DEFAULT_RULES) -> list[Move]:
    """仅用于最后一个半着。普通将军只可能来自直接攻击或移开遮挡。"""
    side = position.side
    king = position.king_square(opposite(side))
    if king is None or is_in_check(position, opposite(side)):
        # 底层接口也接受非走子方已受将的合成测试局面。
        return [m for m, check in generate_legal_moves_with_check(position, rules) if check]
    targets = CHECK_TARGETS[king, side]
    blockers = discovery_blockers(position, king)
    checks = []
    for move in generate_pseudo_legal_moves(position, rules):
        # 易位和过路兵会同时改变第三格，升变会改变攻击类型。
        if not (move.castling or move.is_en_passant or move.promotion):
            kind = piece_type(position.board[move.from_row][move.from_col])
            if move.to_square not in targets[kind] and move.from_square not in blockers:
                continue
        undo = position.make_move(move)
        if is_in_check(position) and not is_in_check(position, side):
            checks.append(move)
        position.unmake_move(undo)
    return checks


def has_legal_move(position: "Position", rules: Rules = DEFAULT_RULES) -> bool:
    """当前走子方是否存在至少一个合法着法（找到即返回，不构造列表）。"""
    side = position.side
    for move in generate_pseudo_legal_moves(position, rules):
        if _leaves_king_safe(position, move, side):
            return True
    return False


def is_checkmate(position: "Position", rules: Rules = DEFAULT_RULES) -> bool:
    """当前走子方是否被将杀。"""
    return is_in_check(position) and not has_legal_move(position, rules)


def is_stalemate(position: "Position", rules: Rules = DEFAULT_RULES) -> bool:
    """当前走子方是否被逼和。"""
    return not is_in_check(position) and not has_legal_move(position, rules)


def status(position: "Position", rules: Rules = DEFAULT_RULES) -> Status:
    """综合判定当前走子方的局面状态。

    先算 is_in_check（一次 is_attacked，很便宜），再用 has_legal_move 区分终局。
    注意 has_legal_move 只在两种终局判定里各调用一次，不会重复遍历着法。
    """
    checked = is_in_check(position)
    if has_legal_move(position, rules):
        return Status.CHECK if checked else Status.ONGOING
    return Status.CHECKMATE if checked else Status.STALEMATE


def legal_perft(
    position: "Position",
    depth: int,
    rules: Rules = DEFAULT_RULES,
) -> int:
    """合法着法版的 perft：统计 depth 层叶节点数。

    与 movegen.perft 的伪合法版本对照，可以直接量出「送将着法」在给定深度上
    造成多大偏差。这个数字就是本项目伪合法近似的成本，写进 docs 与 README，
    而不是藏在实现里。

    这里**不能**用伪合法 perft 的「叶子层直接计数」优化：叶子层的着法也必须
    逐个过滤，否则会把送将着法算进去。
    """
    if depth <= 0:
        return 1
    moves = generate_legal_moves(position, rules)
    if depth == 1:
        return len(moves)
    total = 0
    for move in moves:
        undo = position.make_move(move)
        total += legal_perft(position, depth - 1, rules)
        position.unmake_move(undo)
    return total


def legal_move_by_uci(
    position: "Position",
    text: str,
    rules: Rules = DEFAULT_RULES,
) -> Optional[Move]:
    """在合法着法列表里按 UCI 串查找；找不到返回 None。"""
    wanted = text.strip().lower()
    for move in generate_legal_moves(position, rules):
        if move.to_uci() == wanted:
            return move
    return None
