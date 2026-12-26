"""Position loading, playback and background work without a Tk dependency."""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from threading import Event
from time import perf_counter

from chessmate.attack import is_in_check
from chessmate.constants import PAWN, piece_type
from chessmate.fen import parse_fen
from chessmate.legal import generate_legal_moves, status, Status
from chessmate.move import Move
from chessmate.notation import to_san
from chessmate.position import Position
from chessmate.search import solve_mate


def puzzles():
    directory = Path(__file__).resolve().parents[2] / "examples"
    yield 2, "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1"  # Rook underpromotion
    for depth, word in enumerate(("one", "two", "three"), 1):
        path = directory / f"mate_in_{word}.fen"
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            fen = line.partition("#")[0].strip()
            if fen:
                # Legacy test files include deliberately synthetic back-rank pawns.
                ranks = fen.split()[0].split("/")
                if not any(ch in "Pp" for ch in ranks[0] + ranks[-1]):
                    yield depth, fen


def load_position(fen):
    pos = parse_fen(fen)
    if is_in_check(pos, pos.them()):
        raise ValueError("非走子方的王正在被将军，请检查走子方或棋子位置。")
    if any(piece_type(p) == PAWN for row in (pos.board[0], pos.board[7]) for p in row):
        raise ValueError("第一或第八排不能有未升变的兵。")
    return pos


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
