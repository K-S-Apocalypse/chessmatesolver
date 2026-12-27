"""Small per-iteration summaries. Never retain the whole search tree."""

from dataclasses import dataclass, field

from .move import Move


@dataclass(frozen=True)
class Branch:
    path: tuple[Move, ...]
    moves: tuple[Move, ...]
    tried: int
    alpha: int
    beta: int

    @property
    def skipped(self):
        return len(self.moves) - self.tried


@dataclass
class Iteration:
    depth: int
    nodes: int = 0
    hits: int = 0
    cutoffs: int = 0
    skipped: int = 0
    replay_nodes: int = 0
    seconds: float = 0.0
    solved: bool = False
    samples: list[Branch] = field(default_factory=list)


class SearchTrace:
    """One trace per solve. Only publish complete iterations, including line extraction."""

    def __init__(self):
        self.rounds: list[Iteration] = []
        self.path = []
        self.recording = False

    def start(self, depth):
        self.current = Iteration(depth)
        self.path = [None] * depth
        self.recording = True

    def visit(self, ply, moves, tried, alpha, beta):
        # Also keep the root when there was no cutoff (e.g. a one-ply miss).
        if self.recording and (tried < len(moves) or ply == 0):
            self.current.samples.append(Branch(tuple(self.path[:ply]), tuple(moves),
                                               tried, alpha, beta))
            self.recording = len(self.current.samples) < 8

    def finish(self, nodes, hits, replay_nodes, seconds, solved):
        row = self.current
        row.nodes = nodes - sum(r.nodes for r in self.rounds)
        row.hits = hits - sum(r.hits for r in self.rounds)
        row.replay_nodes = replay_nodes
        row.seconds = seconds
        row.solved = solved
        self.rounds.append(row)
