"""Solve the archived Lichess positions again or select a new sample from a CSV."""
import argparse
import csv
import hashlib
import sys
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import monotonic

import chess

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from chessmate import FULL_RULES, SearchStopped, estimate_difficulty, solve_mate
from chessmate.validation import load_position

SAMPLE = HERE / "lichess_mates.csv"
PER_DEPTH = 180
TRAIN = 120
SECONDS = 30


def select(path):
    # A downloaded prefix can end in a partial record. Only accept terminated rows.
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(line for line in source if line.endswith("\n"))
        rows = []
        for row in reader:
            if int(row["RatingDeviation"]) > 90 or int(row["NbPlays"]) < 100:
                continue
            for depth in (1, 2, 3):
                if f"mateIn{depth}" in row["Themes"].split():
                    rows.append((depth, row))
                    break
    print("Eligible by depth:", Counter(d for d, _ in rows), flush=True)
    # Order by ID hash, never by rating. Keep a game and a board in one split only.
    rows.sort(key=lambda pair: hashlib.sha256(pair[1]["PuzzleId"].encode()).digest())
    games, boards, counts = set(), set(), Counter()
    selected = []
    for depth, row in rows:
        game = row["GameUrl"].split("#")[0].removesuffix("/black").split("/")[-1]
        if counts[depth] >= PER_DEPTH or game in games:
            continue
        board = chess.Board(row["FEN"])
        setup, *line = row["Moves"].split()
        board.push_uci(setup)
        fen = board.fen(en_passant="fen")
        key = tuple(board.fen().split()[:4])
        if key in boards:
            continue
        for move in line:
            board.push_uci(move)
        if not board.is_checkmate():
            raise ValueError(f"Source line does not mate: {row['PuzzleId']}")
        split = "train" if counts[depth] < TRAIN else "holdout"
        selected.append(dict(puzzle_id=row["PuzzleId"], game=game, split=split, mate=depth,
                             rating=row["Rating"], deviation=row["RatingDeviation"],
                             plays=row["NbPlays"], fen=fen, source_line=" ".join(line)))
        games.add(game)
        boards.add(key)
        counts[depth] += 1
    if any(counts[d] != PER_DEPTH for d in (1, 2, 3)):
        raise ValueError(f"Insufficient sample: {counts}")
    return selected


def measure(row):
    data = dict(row, status="", line="", score="", estimate="")
    position = load_position(row["fen"])
    start = monotonic()
    try:
        result = solve_mate(position, 3, FULL_RULES, time_limit=SECONDS)
    except SearchStopped:
        data["status"] = "solve_timeout"
        return data
    data["line"] = " ".join(move.to_uci() for move in result.moves)
    if result.mate_in != int(row["mate"]):
        data["status"] = f"distance_{result.mate_in}"
        return data
    board = chess.Board(row["fen"])
    for move in result.moves:
        board.push_uci(move.to_uci())
    if not board.is_checkmate():
        raise ValueError(f"Invalid solver line: {row['puzzle_id']}")
    rating = estimate_difficulty(position, result, FULL_RULES,
                                 time_limit=max(0, SECONDS - (monotonic() - start)))
    if not rating.complete:
        data["status"] = "rating_timeout"
        return data
    data.update(status="ok", score=rating.score, estimate=rating.lichess_rating)
    return data


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, nargs="?", help="optional decompressed Lichess CSV")
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve() == SAMPLE.resolve():
        parser.error("Choose a separate output file to preserve the calibration sample")
    if args.source:
        rows = select(args.source)
    else:
        with SAMPLE.open(encoding="utf-8", newline="") as file:
            rows = list(csv.DictReader(file))
    stats = Counter()
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        with args.output.open("w", newline="", encoding="utf-8") as output:
            fields = list(dict.fromkeys([*rows[0], "status", "line", "score", "estimate"]))
            writer = csv.DictWriter(output, fieldnames=fields, lineterminator="\n")
            writer.writeheader()
            for index, row in enumerate(pool.map(measure, rows), 1):
                writer.writerow(row)
                stats[row["status"]] += 1
                if index % 30 == 0:
                    output.flush()
                    print(index, stats, flush=True)


if __name__ == "__main__":
    main()
