"""将杀求解器（Stage 3：mate-in-1）。

本模块回答的问题是：**给定局面与走子方，能否在 N 步以内将杀，若能则给出着法。**

Stage 3 只实现 N=1。mate-in-1 的算法就是「遍历全部合法着法，逐个走一遍看是否
将杀」——它不含任何搜索技巧，但把三件后续阶段都要复用的基础设施定下来了：

  1. `MateResult` 这个返回结构。它必须能表达「无解」而不抛异常，因为在迭代加深
     里「depth=1 无解」是正常结论而不是错误；
  2. **节点计数**。求解器的价值不只是答案，还有「为得到答案访问了多少局面」。
     这个数字是 Stage 5 衡量置换表与走法排序收益的唯一客观指标；
  3. **求解方向**。solve_mate_in_one 为*当前走子方*求解，不假设白方。题库里
     黑先杀的题目同样常见。

为什么 mate-in-1 不用「先过滤将军着法」的优化：只有将军着法才可能将杀，这是
对的，但判定一个着法是否将军的代价（make + is_in_check）与判定它是否将杀的代价
几乎相同（将杀 = 将军 + 无合法应着，前者是后者的必要前置），先筛一遍反而多做
一次 make/unmake。因此这里直接对每个合法着法调用 is_checkmate。

mate-in-2 / mate-in-3 需要真正的搜索（对手会选最有利的应着，这是极小化极大
问题），在 Stage 4 引入 negamax + alpha-beta 后实现。
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Optional

from .constants import BLACK, WHITE
from .legal import generate_legal_moves, is_checkmate
from .move import Move
from .rules import DEFAULT_RULES, FULL_RULES, Rules

if TYPE_CHECKING:
    from .position import Position


@dataclass(frozen=True)
class MateResult:
    """一次求解的完整结果。

    frozen=True 是刻意的：结果应当是不可变的事实，调用方不应就地改写它（例如
    把 moves 换成自己想要的顺序）。需要变体时用 dataclasses.replace。

    mate_in 为 None 表示「在 depth 步以内没找到将杀」，**不表示**「该局面不可能
    将杀」——后者需要搜完全部深度才能断言。这个区别在 CLI 输出里会明确写出。
    """

    side: int                       # 求解方（WHITE / BLACK）
    depth: int                      # 本次尝试的上限，即「mate-in-depth」
    mate_in: Optional[int]          # 实际找到的最短将杀步数；None = depth 内无解
    moves: tuple[Move, ...]         # 主线着法，求解方先走，双方交替
    nodes: int                      # 访问过的局面数（含根局面）
    tt_hits: int = 0
    # 旧调用方手工构造结果时可以省略。求解器始终记录原始局面和规则。
    position_key: int | None = None
    rules: Rules | None = None

    def check_context(self, position: "Position", rules: Rules) -> None:
        """首着仍合法，也不能证明换规则或换局面后仍能应对所有防守。"""
        if (self.side != position.side
                or (self.position_key is not None and self.position_key != position.key)
                or (self.rules is not None and self.rules != rules)):
            raise ValueError("求解结果与当前局面或规则不匹配，请重新求解")

    @property
    def solved(self) -> bool:
        return self.mate_in is not None

    def describe(self) -> str:
        """人类可读的结论，供 CLI 与文档使用。"""
        who = "白方" if self.side == WHITE else "黑方"
        note = "" if self.rules in (None, FULL_RULES) else "（简化规则，请用 full 复核）"
        if self.mate_in is None:
            return f"{who}在 {self.depth} 步以内无法将杀（访问 {self.nodes} 个局面）{note}"
        line = " ".join(move.to_uci() for move in self.moves)
        return (
            f"{who}可在 {self.mate_in} 步内将杀：{line}"
            f"（访问 {self.nodes} 个局面）{note}"
        )


def solve_mate_in_one(
    position: "Position",
    rules: Rules = DEFAULT_RULES,
) -> MateResult:
    """为**当前走子方**求解 mate-in-1；找不到时 mate_in 为 None。

    节点计数口径：根局面记 1 个，之后每生成并检验一个子局面再记 1 个。因此在
    第 k 个候选着法上找到将杀时 nodes == 1 + k，全部落空时 nodes == 1 + 合法着法数。
    这个口径会在 Stage 4 的 negamax 里沿用（每进入一个节点 +1），保证跨阶段的
    节点数可比。

    不修改传入的 position：每个候选着法都用 make_move / unmake_move 配对回滚，
    返回时局面与调用前逐位相同（测试对此有断言）。
    """
    side = position.side
    moves = generate_legal_moves(position, rules)
    nodes = 1

    for move in moves:
        undo = position.make_move(move)
        nodes += 1
        # 走完这一手后轮到对手，若对手被将杀则本方一步杀成立
        mated = is_checkmate(position, rules)
        position.unmake_move(undo)
        if mated:
            return MateResult(side=side, depth=1, mate_in=1, moves=(move,), nodes=nodes,
                              position_key=position.key, rules=rules)

    return MateResult(side=side, depth=1, mate_in=None, moves=(), nodes=nodes,
                      position_key=position.key, rules=rules)
