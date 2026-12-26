"""Position loading, playback and background work without a Tk dependency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from time import perf_counter

from chessmate.legal import generate_legal_moves, status, Status
from chessmate.move import Move
from chessmate.notation import to_san
from chessmate.position import Position
from chessmate.search import solve_mate
from chessmate.validation import load_position


def puzzles():
    directory = Path(__file__).resolve().parents[2] / "examples"
    yield 2, "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1"  # Rook underpromotion
    for depth, word in enumerate(("one", "two", "three"), 1):
        path = directory / f"mate_in_{word}.fen"
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            fen, _, note = line.partition("#")
            if fen.strip() and note.strip() != "cli-only":
                yield depth, fen.strip()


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


def analyze(position, depth, rules, limit, stop):
    started = perf_counter()
    result = solve_mate(position, depth, rules, time_limit=limit, cancel=stop)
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

    def start(self, position, depth, rules, limit):
        self.discard()
        self.stop = Event()
        self.future = self.pool.submit(analyze, position, depth, rules, limit, self.stop)

    def close(self):
        self.discard()
        self.pool.shutdown(wait=True)
