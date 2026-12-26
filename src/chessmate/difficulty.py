"""一至三步强制将杀的练习难度估计。只使用棋局特征，不依赖题库或计时数据。"""

from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite
from threading import Event
from time import monotonic

from .calibration import features, predict_rating
from .constants import EMPTY, QUEEN
from .legal import generate_legal_moves, generate_legal_moves_with_check
from .move import Move
from .notation import to_san
from .position import Position
from .rules import DEFAULT_RULES, FULL_RULES, Rules
from .search import MateSearch, SearchStopped
from .solver import MateResult


@dataclass(frozen=True)
class Factor:
    name: str
    points: int | None
    maximum: int
    reason: str


@dataclass(frozen=True)
class Difficulty:
    """未分析的项目记为 None。初估只按已知项目的总权重折算百分制。"""

    factors: tuple[Factor, ...]
    stopped: str | None = None
    lichess_rating: int | None = None

    @property
    def complete(self) -> bool:
        return all(f.points is not None for f in self.factors)

    @property
    def score(self) -> int:
        points = sum(f.points for f in self.factors if f.points is not None)
        maximum = sum(f.maximum for f in self.factors if f.points is not None)
        return round(100 * points / maximum)

    @property
    def stars(self) -> int:
        return max(1, (self.score + 19) // 20)

    @property
    def level(self) -> str:
        return ("入门", "简单", "中等", "困难", "挑战")[self.stars - 1]

    @property
    def star_text(self) -> str:
        return "★" * self.stars + "☆" * (5 - self.stars)

    def summary(self) -> str:
        return f"{self.score}/100  {self.star_text}  {self.level}"

    def describe(self) -> str:
        lines = []
        for factor in self.factors:
            value = "待分析" if factor.points is None else f"{factor.points}/{factor.maximum}"
            lines.append(f"{factor.name}  {value}  ·  {factor.reason}")
        if not self.complete:
            lines.append("初估按已知项目折算为百分制，未核对的项目不计入。")
        if self.lichess_rating is not None:
            lines.append(f"\nLichess 题目参考分（实验）约 {self.lichess_rating}")
            lines.append("180 道留出题的平均绝对误差约 249 分，三步杀误差较大。")
        return "\n".join(lines)


def _first_move(position: Position, move: Move, check: bool, rules: Rules) -> Factor:
    if check:
        kind, points = "将军", 0
    elif move.is_en_passant or position.piece_at(*move.to_square) != EMPTY:
        kind, points = "吃子", 10
    elif move.is_promotion:
        kind, points = "升变", 10
    else:
        kind, points = "静着", 20
    return Factor("首着隐蔽性", points, 20, f"{to_san(position, move, rules)} 为{kind}")


def _special_moves(line: tuple[Move, ...]) -> Factor:
    special = []
    for number, move in enumerate(line[::2], 1):
        if move.is_castling:
            special.append(f"第 {number} 步易位")
        elif move.is_en_passant:
            special.append(f"第 {number} 步吃过路兵")
        elif move.is_promotion and move.promotion != QUEEN:
            special.append(f"第 {number} 步低升变")
    detail = "、".join(special) if special else "进攻主线无易位、吃过路兵或低升变"
    return Factor("特殊战术", 10 if special else 0, 10, detail)


def _winning_moves(position: Position, candidates: list[Move], moves_left: int,
                   search: MateSearch) -> set[Move]:
    """逐一判断候选着法能否在剩余预算内强制将杀，包括提前将杀。"""
    winners = set()
    for move in candidates:
        child = position.copy()
        child.make_move(move)
        # 已走了一手，接下来轮到防守方。只问其得分是否为负，
        # 因此用 [-1, 0] 窗口即可。逼和与限深未杀均得 0。
        if search.negamax(child, 2 * (moves_left - 1), -1, 0, ply=1) < 0:
            winners.add(move)
    return winners


def _can_cover(responses: list[set[Move]], slots: int, search: MateSearch) -> bool:
    """每个集合代表一种防守后仍能取胜的进攻着法。最多只需判定 1、2、3 手覆盖。"""
    search.check_stop()
    if not responses:
        return True
    if slots == 1:
        return bool(set.intersection(*responses))
    # 至少要选最小集合中的一手。选中后，所有能用这手处理的防守都可删去。
    return any(
        _can_cover([options for options in responses if move not in options], slots - 1, search)
        for move in min(responses, key=len)
    )


def _defenses(position: Position, first: Move, mate_in: int, search: MateSearch) -> Factor:
    """在主线首着之后，计算覆盖所有合法防守所需的最少不同进攻着法数，四种封顶。"""
    after = position.copy()
    after.make_move(first)
    replies = generate_legal_moves(after, search.rules)
    if not replies:
        return Factor("防守变化", 0, 15, "首着将杀")
    if len(replies) == 1:
        return Factor("防守变化", 0, 15, "只有一种合法防守")

    responses = []
    for reply in replies:
        child = after.copy()
        child.make_move(reply)
        candidates = generate_legal_moves(child, search.rules)
        options = _winning_moves(child, candidates, mate_in - 1, search)
        if not options:
            raise ValueError("主线首着无法应对所有防守，请核对局面和规则")
        responses.append(options)

    needed = next((n for n in range(1, 4) if _can_cover(responses, n, search)), 4)
    count = "至少需要 4" if needed == 4 else f"需要 {needed}"
    return Factor("防守变化", (needed - 1) * 5, 15,
                  f"{len(replies)} 种防守，{count} 种后续着法")


def _uniqueness(candidates: int, winning: int) -> Factor:
    if winning == candidates:
        return Factor("首着唯一性", 0, 15, "所有合法首着均可达成最短杀")
    points = {1: 15, 2: 8, 3: 4}.get(winning, 0)
    return Factor("首着唯一性", points, 15, f"{winning} 种首着可达成最短杀")


def estimate_difficulty(
    position: Position,
    result: MateResult,
    rules: Rules = DEFAULT_RULES,
    *,
    detailed: bool = True,
    time_limit: float | None = None,
    cancel: Event | None = None,
) -> Difficulty | None:
    """给同一局面、同一规则下的 solve_mate 结果评分。无解或已终局时返回 None。

    detailed=False 只提取主线和起始局面的特征。完整分析使用独立的搜索状态，
    额外搜索超时或取消时返回带 stopped 原因的初估，保留原求解结论和统计。
    """
    mate_in = result.mate_in
    if mate_in is None:
        return None
    if mate_in not in (1, 2, 3) or len(result.moves) != 2 * mate_in - 1:
        raise ValueError("难度评分需要一至三步将杀的完整主线")
    if time_limit is not None and (not isfinite(time_limit) or time_limit < 0):
        raise ValueError("评分限时必须是非负有限秒数")
    deadline = None if time_limit is None else monotonic() + time_limit
    pos = position.copy()
    first = result.moves[0]
    candidates = dict(generate_legal_moves_with_check(pos, rules))
    if result.side != pos.side or first not in candidates:
        raise ValueError("求解结果与当前局面或规则不匹配")
    known = (
        Factor("将杀深度", (mate_in - 1) * 15, 30, f"最短 {mate_in} 步将杀"),
        _first_move(pos, first, candidates[first], rules),
        Factor("候选着法", min(10, (len(candidates) - 1) // 4), 10,
               f"{len(candidates)} 种合法首着"),
        _special_moves(result.moves),
    )
    pending = (
        Factor("首着唯一性", None, 15, "需核对其他首着"),
        Factor("防守变化", None, 15, "需核对不同防守的后续着法"),
    )
    if not detailed:
        return Difficulty(known + pending)

    search = MateSearch(rules)
    search.use_table = True
    search.filter_last_ply = True
    search.deadline = deadline
    search.cancel = cancel
    try:
        search.check_stop()
        # 主线已证明首着有效。其余着法只搜到实际最短杀步，避免把慢解算作等长解。
        others = [move for move in candidates if move != first]
        winning = 1 + len(_winning_moves(pos, others, mate_in, search))
        defenses = _defenses(pos, first, mate_in, search)
        rating = Difficulty(known + (_uniqueness(len(candidates), winning), defenses))
        # The training corpus uses standard chess with all four promotions.
        if rules == FULL_RULES:
            values = features(pos, result.moves, rating.score)
            rating = replace(rating, lichess_rating=predict_rating(values))
        search.check_stop()
    except SearchStopped as exc:
        return Difficulty(known + pending, stopped=exc.reason)
    return rating
