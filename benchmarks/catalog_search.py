"""Compare search configurations on the same full-rules catalog."""
import argparse
import csv
import sys
from pathlib import Path
from statistics import median
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chessmate import (FULL_RULES, SearchStopped, generate_legal_moves, is_checkmate,
                       parse_fen, solve_mate)
from chessmate.puzzles import catalog

CONFIGS = [(True, True, True), (True, False, True), (True, True, False),
           (True, False, False), (False, False, False)]


def measure(puzzle, config, seconds, trials, filter_last_ply=False):
    pruning, ordering, table = config
    pos = parse_fen(puzzle.fen)
    times = []
    stats = None
    for _ in range(trials):
        start = perf_counter()
        try:
            result = solve_mate(pos, puzzle.limit, FULL_RULES, pruning, ordering,
                                use_table=table, time_limit=seconds, filter_last_ply=filter_last_ply)
        except SearchStopped as exc:
            if exc.reason != "timeout":
                raise
            continue
        times.append(perf_counter() - start)
        expected = int(puzzle.expected) if puzzle.expected.isdigit() else None
        if result.mate_in != expected or len(result.moves) != (2 * expected - 1 if expected else 0):
            raise ValueError((puzzle, config, result))
        board = pos.copy()
        for move in result.moves:
            if move not in generate_legal_moves(board, FULL_RULES):
                raise ValueError((puzzle, config, move))
            board.make_move(move)
        if result.solved and not is_checkmate(board, FULL_RULES):
            raise ValueError((puzzle, config, result.moves))
        stats = [result.mate_in or "none", result.nodes, result.tt_hits]
    return [*(stats or ["timeout", "", ""]), f"{median(times):.6f}" if times else "",
            trials - len(times)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--filtered", action="store_true", help="measure last-ply filtering with pruning and table")
    args = parser.parse_args()
    with args.csv.open("w", encoding="utf-8", newline="") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["id", "limit", "pruning", "ordering", "table", "seconds_budget",
                         "trials", "mate_in", "nodes", "tt_hits", "median_seconds", "timeouts"])
        for config in (CONFIGS[:2] if args.filtered else CONFIGS):
            print("pruning, ordering, table", config, flush=True)
            for number, puzzle in enumerate(catalog(), 1):
                seconds, trials = 3, 3
                writer.writerow([number, puzzle.limit, *map(int, config), seconds, trials,
                                 *measure(puzzle, config, seconds, trials, args.filtered)])
                file.flush()


if __name__ == "__main__":
    main()
