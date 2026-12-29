"""negamax + Alpha-Beta 搜索与迭代加深（含限时与置换表）。

Stage 3 的 mate-in-1 是「遍历所有着法看哪个直接将杀」。mate-in-2 不行：白方走完
第一手之后，**黑方会选对自己最有利的那一手应着**，白方必须在黑方*所有*应着之后
都能将杀。这是极小化极大问题，本模块用 negamax 表达它。

## 为什么是 negamax 而不是 minimax

minimax 要区分「极大层」与「极小层」，代码里有两套分支。negamax 利用
「一方的得分恰好是另一方的相反数」，把两层合并成同一段代码：子节点返回的分数
取负就是本节点的分数。合并之后不仅少一半代码，更重要的是**递归只有一种形态**，
alpha-beta 的窗口传递（`-beta, -alpha`）也就只有一处，不容易写错。

## 为什么这里的 Alpha-Beta 依然有效（一个常见的误解）

本项目**没有局面评估函数**：所有非终局叶子一律返回 0（DRAW_SCORE），只有将杀
返回 ±(MATE_SCORE - ply)。看起来分数都一样，剪枝岂不失效？

不会。剪枝的来源不是分数的高低差，而是**布尔短路的连续化**：

- 在求解方的节点（OR），只要找到一个必胜着法就可以立刻返回——对手怎么应都输，
  再试别的着法没有意义；
- 在对手的节点（AND），只要找到一个能**破坏**将杀的应着就可以立刻返回——求解方
  的这一手已经被推翻，不必再看它的其他后续。

两个方向都能提前退出，这正是 alpha-beta 在窗口收窄到 [0, 1] 时的行为。所以
「没有评估函数」不等于「没有剪枝」；真正的将杀求解器（ mate solver）就是靠这个。

## 为什么优先尝试将军着法

将杀的定义是「被将军且无合法应着」，所以求解方的最后一手**一定是将军**。把将军
着法排到列表最前面，OR 节点往往在第一个分支就拿到必胜分并触发截断。

但**不能只搜将军着法**：mate-in-2 的第一步完全可能是「等着」（quiet key）——
白方走一步不将军的棋，而黑方无论怎么应都会在下一步被将杀。这类题在国际象棋
排局里非常常见。因此排序只是优先级，不是过滤。

标注「是否将军」的数据由 legal.generate_legal_moves_with_check 提供，它与合法性
过滤共用同一对 make/unmake，见该函数的文档。

## 主线为什么不直接在搜索里记录

标准做法是三角 PV 表：每个节点记下自己的最佳着法，父节点拼接子节点的 PV。但在
alpha-beta 下这**不总是可靠**：被截断的分支返回的是界（bound）而不是精确值，沿路
拼出来的序列可能并不真能走成将杀。

本模块改为在搜索成功后**重建**主线（extract_line）：每一步都把候选着法在**全窗口**
下重新评估，得到精确分数后再挑。全窗口是必须的——被截断分支返回的只是界，拿界拼
主线可能拼出一条走不通的序列。

重建并非「再搜一遍」那么贵：父节点已经知道本节点的精确值，所以候选里第一个达到该
值的着法就是答案，可以立刻停下（详见 extract_line 的文档）。实测重建开销与主线长度
同阶，相对整棵搜索树可以忽略，换来的是主线一定成立、可以直接走一遍验证。

## 节点计数口径

沿用 Stage 3：每进入一次 negamax 记 1 个节点。`MateResult.nodes` 是**整次求解**
的累计值，包含迭代加深的各轮与主线重建。命中置换表直接返回也算一次访问。
"""

from __future__ import annotations

from math import isfinite
from typing import TYPE_CHECKING
from time import monotonic, perf_counter
from threading import Event

from .attack import is_in_check
from .legal import (generate_legal_checks, generate_legal_moves, generate_legal_moves_with_check,
                    has_legal_move)
from .move import Move
from .rules import DEFAULT_RULES, Rules
from .solver import MateResult
from .trace import SearchTrace

if TYPE_CHECKING:
    from .position import Position

# 将杀分数：足够大，任何有限深度的搜索都不可能把普通分数与之混淆。
# 用 MATE_SCORE - ply 而不是常数，是为了让**更短的将杀得分更高**——否则搜索
# 找到一条「绕远路的杀法」也会满足，报出来的步数就不是最短的。
MATE_SCORE = 1_000_000
DRAW_SCORE = 0

# 搜索深度上限（半着）。mate-in-3 是 5 半着，留足余量。
MAX_PLY = 32

INF = MATE_SCORE + MAX_PLY + 1


def moves_needed_to_plies(moves: int) -> int:
    """「N 步以内将杀」对应的搜索深度（半着数）：N 步 = 2N - 1 半着。

    白方走第 1、3、5……手，黑方走第 2、4……手。白方走满 N 手时黑方只走了 N-1 手，
    所以总半着数是 2N-1。这个换算是迭代加深的步长依据。
    """
    return 2 * moves - 1


def order_moves(annotated: list[tuple[Move, bool]]) -> list[Move]:
    """把将军着法排到前面，两组内部都保持生成顺序（稳定、可复现）。

    用两次列表推导而不是 sorted(key=...)：分组天然保持原有顺序，也不必为「是否
    将军」构造排序键，意图更直白。

    **实测并不总是更快**，这一点如实记录（mate-in-2，开启排序 → 关闭排序）：
    LADDER_MATE2 584→458、STALEMATE_TRAP_MATE2 472→194 是**排序更差**的例子，
    QUIET_KEY_MATE2 1752→1964、CHECKING_KEY_MATE2 88→312、BLACK_MATE2 764→868
    才是排序更好。启发式的收益依赖具体局面，排序还可能改变「在多条等价解里报
    哪一条」（CHECKING_KEY_MATE2 就有两条两步杀，两种设置各选一条）。因此
    tests/test_search.py 断言的是**结论不变、主线仍成立**，而不是「节点数一定
    下降」。真正稳定带来数量级收益的是 alpha-beta 剪枝本身：同样这五个局面，
    关掉剪枝与排序后的节点数是 3.2 到 20.6 倍。终局夹具则没有可剪的分支。
    """
    checks = [move for move, gives_check in annotated if gives_check]
    quiets = [move for move, gives_check in annotated if not gives_check]
    return checks + quiets


class SearchStopped(Exception):
    """Only fully completed iterations establish a bound on mate distance."""

    def __init__(self, reason, completed, nodes):
        super().__init__(reason)
        self.reason = reason
        self.completed = completed
        self.nodes = nodes


class MateSearch:
    """一次求解过程的搜索状态。

    做成类而不是模块级函数，是为了把 `nodes` 计数器、规则集与两个实验开关放在
    一起，避免在递归参数里一路传递四五个东西。

    两个开关是**对照实验的控制变量**，用来量化「剪枝与排序到底带来多少收益」：

    - `use_pruning=False`：不做 alpha-beta 截断、不做将杀距离剪枝，退化为全宽
      minimax。结论必须与开启时完全一致（tests 对此有断言），差别只在节点数。
      实测 mate-in-2 的收益是数量级的：起始局面 545 → 9344（17 倍），
      Kiwipete 2472 → 99999（40 倍）。
    - `use_ordering=False`：不做将军优先排序，按生成顺序搜索。结论同样不变，
      但**节点数不保证下降**——见 order_moves 的实测记录。

      关闭排序时连带跳过「标注是否将军」，因为那次 is_attacked 正是排序的成本；
      这样两组对比才是「有排序 vs 无排序」，而不是「有排序 vs 有排序但打乱」。
    """

    def __init__(
        self,
        rules: Rules = DEFAULT_RULES,
        use_pruning: bool = True,
        use_ordering: bool = True,
    ) -> None:
        self.rules = rules
        self.use_pruning = use_pruning
        self.use_ordering = use_ordering
        self.nodes = 0
        self.table = {}
        self.use_table = False
        self.filter_last_ply = False
        self.hits = 0
        self.completed = 0
        self.deadline = None
        self.cancel = None
        self.trace: SearchTrace | None = None

    def legal_moves(self, position: "Position") -> list[Move]:
        """当前走子方的合法着法，按开关决定是否重排。"""
        if not self.use_ordering:
            return generate_legal_moves(position, self.rules)
        return order_moves(generate_legal_moves_with_check(position, self.rules))

    def check_stop(self) -> None:
        """搜索节点和额外的防守分析共用同一限时与取消判定。"""
        if self.cancel is not None and self.cancel.is_set():
            raise SearchStopped("cancelled", self.completed, self.nodes)
        if self.deadline is not None and monotonic() >= self.deadline:
            raise SearchStopped("timeout", self.completed, self.nodes)

    def negamax(
        self,
        position: "Position",
        depth: int,
        alpha: int,
        beta: int,
        ply: int,
    ) -> int:
        """返回**当前走子方**的分数：正数有利，负数不利，0 表示未知/逼和。

        fail-soft：返回值可能落在 [alpha, beta] 之外。这里不追求 fail-hard 的
        「把分数夹回窗口内」，因为本项目只在根节点读一次分数，中间节点的分数
        只用于取负上抛，fail-soft 反而保留了更多信息。
        """
        self.check_stop()
        self.nodes += 1
        if not self.use_table or depth <= 0:
            return self._evaluate(position, depth, alpha, beta, ply)

        # Scores encode root-relative mate distance. Match both ply and horizon.
        key = (position.key, depth, ply)
        cached = self.table.get(key)
        if cached:
            value, bound = cached
            if (bound == "exact" or (bound == "lower" and value >= beta)
                    or (bound == "upper" and value <= alpha)):
                self.hits += 1
                return value
        value = self._evaluate(position, depth, alpha, beta, ply)
        bound = "upper" if value <= alpha else "lower" if value >= beta else "exact"
        if len(self.table) < 100_000:
            self.table[key] = value, bound
        return value

    def _evaluate(self, position, depth, alpha, beta, ply):

        checked = is_in_check(position)

        if depth <= 0:
            # 叶子：只有正被将军的局面才可能是将杀，先问这个便宜的判定，
            # 避免在绝大多数非将军叶子上白做一次完整合法着法生成。
            if checked and not has_legal_move(position, self.rules):
                return -(MATE_SCORE - ply)
            return DRAW_SCORE

        if depth == 1 and self.filter_last_ply:
            # 最后一手不将军必得 0 分。存在合法静着时，即便没有将军着法，
            # 也不能把当前局面误判为无路可走。较早的进攻仍保留全部静着。
            moves = generate_legal_checks(position, self.rules)
            if not moves and (not checked or has_legal_move(position, self.rules)):
                return DRAW_SCORE
        else:
            moves = self.legal_moves(position)
        if not moves:
            # 无合法着法：被将军就是将杀（求解方得分），否则是逼和（无解）
            return -(MATE_SCORE - ply) if checked else DRAW_SCORE

        if self.use_pruning:
            # 将杀距离剪枝：本节点可能的分数区间是 [ply - MATE_SCORE, MATE_SCORE - ply - 1]，
            # 窗口与此区间无交集时不必展开任何着法。
            alpha = max(alpha, ply - MATE_SCORE)
            beta = min(beta, MATE_SCORE - ply - 1)
            if alpha >= beta:
                return alpha

        best = -INF
        trace = self.trace
        for tried, move in enumerate(moves, 1):
            if trace and trace.recording:
                trace.path[ply] = move
            undo = position.make_move(move)
            try:
                score = -self.negamax(position, depth - 1, -beta, -alpha, ply + 1)
            finally:
                position.unmake_move(undo)
            if score > best:
                best = score
            if self.use_pruning:
                if score > alpha:
                    alpha = score
                if alpha >= beta:
                    if trace and tried < len(moves):
                        # Count cuts that actually skip siblings, not cache hits.
                        trace.current.cutoffs += 1
                        trace.current.skipped += len(moves) - tried
                    break       # beta 截断：本节点已经不可能比对手的既有选择更好
        if trace and trace.recording:
            trace.visit(ply, moves, tried, alpha, beta)
        return best

    def extract_line(
        self,
        position: "Position",
        depth: int,
        expected: int,
        line: list[Move],
        ply: int = 0,
    ) -> None:
        """重建主线并追加到 line。前提：走子方在 depth 半着内的精确分数是 expected。

        每一层都由**当前走子方**挑自己分数最高的一手——这个规则对求解方与对手是
        同一条（negamax 的分数本来就是走子方视角），所以递归不需要区分谁在走。
        求解方挑到的是制胜着法，对手挑到的是抵抗最久的那一手应着。

        `expected` 是关键的省工依据：本节点的精确值已经由上层算出，因此只要某个
        候选着法的子节点值取负后**等于** expected，它就是最优着法，可以立刻停下，
        不必把剩下的候选也评估一遍。这与 negamax 的取法一致——那里用严格大于号
        更新最优值，所以它选中的也是第一个达到最大值的着法，两者必然同解。

        没有 expected 就得把每层的全部候选都搜一遍，主线重建的成本会超过搜索本身
        （mate-in-1 上实测：搜索 2 个节点，重建却要 20 个）。

        每个候选都用**全窗口**搜索。这是必须的：被 alpha-beta 截断的分支返回的只是
        界而非精确值，拿界来拼主线会得到一条走不通的序列。全窗口下子节点的返回值
        就是精确的 minimax 值，因此 `-child == expected` 是一个可靠的判据。

        ply 必须与主搜索时一致：将杀分数是 MATE_SCORE - ply，ply 错位会让判据失配。
        """
        if depth <= 0:
            return
        for move in self.legal_moves(position):
            undo = position.make_move(move)
            try:
                child_score = self.negamax(position, depth - 1, -INF, INF, ply + 1)
                if -child_score != expected:
                    continue
                # 完整重建后才追加，取消或超时不应向调用方泄露半条主线。
                suffix = [move]
                if child_score > ply + 1 - MATE_SCORE:
                    self.extract_line(position, depth - 1, child_score, suffix, ply + 1)
                line.extend(suffix)
            finally:
                position.unmake_move(undo)
            return


def solve_mate(
    position: "Position",
    max_moves: int = 2,
    rules: Rules = DEFAULT_RULES,
    use_pruning: bool = True,
    use_ordering: bool = True,
    *,
    time_limit: float | None = None,
    cancel: Event | None = None,
    use_table: bool | None = None,
    filter_last_ply: bool = True,
    trace: SearchTrace | None = None,
) -> MateResult:
    """用迭代加深求解「当前走子方能否在 max_moves 步以内将杀」。

    按 depth=1、3、5 依次搜索，第一个成功的深度就保证是最短步数。
    这样也可以在找到浅层解时直接结束，避免展开更深的搜索树。
    超时或取消抛出 SearchStopped，completed 表示完整搜索过的步数上限。

    返回的 MateResult.mate_in 为 None 表示「在 max_moves 步以内没找到」，不等于
    「不可能将杀」。这个区别在 CLI 输出里会明确写出。
    """
    if max_moves < 1:
        raise ValueError(f"max_moves 必须是正整数，收到 {max_moves}")

    side = position.side
    searcher = MateSearch(rules, use_pruning=use_pruning, use_ordering=use_ordering)

    # Search a private board so interruption cannot leak partial moves.
    position = position.copy()
    searcher.use_table = (max_moves >= 3 and use_pruning) if use_table is None else use_table
    searcher.cancel = cancel
    searcher.trace = trace
    if trace is not None:
        trace.rounds.clear()
    if time_limit is not None:
        if not isfinite(time_limit) or time_limit < 0:
            raise ValueError("time_limit 必须是非负有限秒数")
        searcher.deadline = monotonic() + time_limit
    for moves_needed in range(1, max_moves + 1):
        # 仅在第三轮及更深搜索启用，保留一、两步实验的完整节点计数。
        searcher.filter_last_ply = filter_last_ply and use_pruning and moves_needed >= 3
        depth = moves_needed_to_plies(moves_needed)
        if trace is not None:
            started = perf_counter()
            trace.start(depth)
        try:
            score = searcher.negamax(position, depth, -INF, INF, 0)
        finally:
            if trace is not None:
                trace.recording = False
                trace.path.clear()
        solved = score >= MATE_SCORE - depth
        if trace is not None:
            before_replay = searcher.nodes
        if solved:
            line: list[Move] = []
            searcher.extract_line(position, depth, score, line, 0)
        if trace is not None:
            trace.finish(searcher.nodes, searcher.hits, searcher.nodes - before_replay,
                         perf_counter() - started, solved)
        if solved:
            return MateResult(
                side=side,
                depth=moves_needed,
                mate_in=moves_needed,
                moves=tuple(line),
                nodes=searcher.nodes, tt_hits=searcher.hits,
                position_key=position.key, rules=rules,
            )

        searcher.completed = moves_needed

    return MateResult(
        side=side, depth=max_moves, mate_in=None, moves=(), nodes=searcher.nodes, tt_hits=searcher.hits,
        position_key=position.key, rules=rules,
    )
