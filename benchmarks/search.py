"""Write reproducible CSV search measurements to stdout."""
import csv
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chessmate import FULL_RULES, SearchStopped, parse_fen, solve_mate

CASES = [
    ("ladder", 2, "7k/8/8/8/8/8/1R6/R5K1 w - - 0 1"),
    ("underpromotion", 2, "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1"),
    ("king_queen", 3, "7k/8/8/4K3/8/8/8/Q7 w - - 0 1"),
    ("no_mate", 3, "7k/8/8/8/3K4/8/8/Q7 w - - 0 1"),
]
CONFIGS = [(0,0,0), (1,0,0), (1,1,0), (1,0,1), (1,1,1)]


def measure():
    out = csv.writer(sys.stdout, lineterminator="\n")
    out.writerow(["case", "depth", "pruning", "ordering", "table", "run",
                  "mate_in", "nodes", "tt_hits", "seconds"])
    for name, depth, fen in CASES:
        pos = parse_fen(fen)
        for pruning, ordering, table in CONFIGS:
            for trial in range(1, 4):
                start = perf_counter()
                try:
                    res = solve_mate(pos, depth, FULL_RULES, pruning, ordering,
                                     use_table=table, time_limit=8, filter_last_ply=False)
                    metrics = [res.mate_in or "none", res.nodes, res.tt_hits]
                except SearchStopped as exc:
                    metrics = [exc.reason, exc.nodes, ""]
                out.writerow([name, depth, pruning, ordering, table, trial, *metrics,
                              f"{perf_counter()-start:.6f}"])
                sys.stdout.flush()


if __name__ == "__main__":
    measure()
