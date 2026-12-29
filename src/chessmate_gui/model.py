"""Position loading, playback and background work without a Tk dependency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from threading import Event
from time import perf_counter

from chessmate.difficulty import estimate_difficulty
from chessmate.legal import generate_legal_moves, status, Status
from chessmate.move import Move
from chessmate.notation import to_san
from chessmate.position import Position
from chessmate.puzzles import catalog
from chessmate.search import SearchStopped, solve_mate
from chessmate.validation import load_position


def puzzles():
    for item in catalog():
        yield item.limit, item.fen


@dataclass(frozen=True)
class Frame:
    position: Position
    state: Status
    move: Move | None = None
    label: str = "起始局面"


def playback(position, moves, rules):
    pos = position.copy()
    frames = [Frame(pos.copy(), status(pos, rules))]
    for move in moves:
        prefix = f"{pos.fullmove}..." if pos.side else f"{pos.fullmove}."
        label = f"{prefix}  {to_san(pos, move, rules)}"
        pos.make_move(move)
        frames.append(Frame(pos.copy(), status(pos, rules), move, label))
    return frames


def defenses(frames, index, rules):
    """At a defender turn, enumerate all replies, including the current line."""
    if index % 2 == 0 or index + 1 >= len(frames):
        return {}
    pos = frames[index].position
    return {to_san(pos, move, rules): move for move in generate_legal_moves(pos, rules)}


def branch(frames, index, reply, rules, root_mate_in):
    """Keep the prefix and apply a new defense. Solve the remaining moves separately."""
    frame = frames[index]
    child = playback(frame.position, [reply], rules)[1]
    # A weak defense can shorten the displayed line. Switching back to a
    # stronger defense still needs the original budget minus attacks played.
    remaining = root_mate_in - (index + 1) // 2
    return frames[:index+1] + [child], remaining


def analyze(position, depth, rules, limit, stop, trace=None):
    started = perf_counter()
    result = solve_mate(position, depth, rules, time_limit=limit, cancel=stop, trace=trace)
    elapsed = perf_counter() - started
    frames = playback(position, result.moves, rules)
    if result.solved and frames[-1].state != Status.CHECKMATE:
        raise RuntimeError("主线未以将杀结束")
    return result, frames, elapsed


class Jobs:
    """Only the current future can publish a result, even after rapid reloads."""

    def __init__(self):
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.future = None
        self.stop = Event()

    def discard(self):
        self.stop.set()
        if self.future is not None:
            self.future.cancel()
            self.future = None

    def start(self, position, depth, rules, limit, trace=None):
        self.discard()
        self.stop = Event()
        self.future = self.pool.submit(analyze, position, depth, rules, limit, self.stop, trace)

    def start_rating(self, position, result, rules, limit):
        self.discard()
        self.stop = Event()
        self.future = self.pool.submit(estimate_difficulty, position.copy(), result, rules,
                                       time_limit=limit, cancel=self.stop)

    def close(self):
        self.discard()
        self.pool.shutdown(wait=True)


@dataclass(frozen=True)
class Measurement:
    label: str
    seconds: float
    nodes: int
    hits: int | None  # None means timed out.


def compare(position, result, rules, cancel, seconds=3):
    """Same board, horizon, budget and clock for each independent run."""
    result.check_context(position, rules)
    rows = []
    for name, prune, order, table, last in [
        ("全宽搜索", False, False, False, False),
        ("Alpha-Beta", True, False, False, False),
        ("再加置换表", True, False, True, False),
        ("再加将军排序", True, True, True, False),
        ("再加末手筛选", True, True, True, True),
    ]:
        start = perf_counter()
        try:
            run = solve_mate(position, result.depth, rules, prune, order, use_table=table,
                             filter_last_ply=last, time_limit=seconds, cancel=cancel)
        except SearchStopped as exc:
            if exc.reason != "timeout":
                raise
            rows.append(Measurement(name, perf_counter() - start, exc.nodes, None))
        else:
            if run.mate_in != result.mate_in:
                raise ValueError(f"{name} 与原搜索结论不一致")
            rows.append(Measurement(name, perf_counter() - start, run.nodes, run.tt_hits))
    return rows
