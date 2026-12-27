"""Enumerate shortest winning first moves, with one longest defense per move."""

from math import isfinite
from threading import Event
from time import monotonic

from .legal import generate_legal_moves
from .move import Move
from .position import Position
from .rules import Rules
from .search import MATE_SCORE, MateSearch, moves_needed_to_plies
from .solver import MateResult


def winning_moves(position: Position, candidates: list[Move], moves_left: int,
                  search: MateSearch) -> set[Move]:
    """A negative defender score suffices. A draw or horizon miss scores zero."""
    winners = set()
    for move in candidates:
        child = position.copy()
        child.make_move(move)
        if search.negamax(child, 2 * (moves_left - 1), -1, 0, ply=1) < 0:
            winners.add(move)
    return winners


def shortest_lines(position: Position, result: MateResult, rules: Rules, *,
                   time_limit: float | None = None, cancel: Event | None = None
                   ) -> tuple[tuple[Move, ...], ...]:
    """Require the original solve result for this position and ruleset.

    Only return exhaustive results. A stopped enumeration raises SearchStopped,
    leaving the original proof and the caller's board intact.
    """
    if not result.solved:
        return ()
    if time_limit is not None and (not isfinite(time_limit) or time_limit < 0):
        raise ValueError("首着分析限时必须是非负有限秒数")
    search = MateSearch(rules)
    search.use_table = search.filter_last_ply = True
    search.cancel = cancel
    search.deadline = None if time_limit is None else monotonic() + time_limit
    search.check_stop()
    depth = moves_needed_to_plies(result.mate_in)
    candidates = generate_legal_moves(position.copy(), rules)
    if (position.side != result.side or len(result.moves) != depth
            or result.moves[0] not in candidates):
        raise ValueError("首着分析需要同一局面和规则下的求解结果")
    candidates.remove(result.moves[0])
    winning = winning_moves(position, candidates, result.mate_in, search)
    lines = [result.moves]
    for move in candidates:
        if move not in winning:
            continue
        child = position.copy()
        child.make_move(move)
        line = [move]
        # A faster forced win would contradict the completed shallower rounds.
        # Reconstruct with full windows, never treat a null-window bound as exact.
        if depth > 1:
            search.extract_line(child, depth - 1, depth - MATE_SCORE, line, ply=1)
        if len(line) != depth:
            raise ValueError("无法重建等长主线，请检查规则与求解结果")
        lines.append(tuple(line))
    search.check_stop()
    return tuple(lines)
