"""Generate and check exact mate-in-three positions. Run as python -m benchmarks.mate_three."""
import argparse
import csv
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path

import chess

from benchmarks.robustness import mirror_uci, snapshot
from benchmarks.verify import check_firsts, check_line, forced, shortest
from chessmate import (FULL_RULES, SIMPLE_RULES, STANDARD_RULES, generate_legal_moves,
                       shortest_lines, solve_mate, to_fen)
from chessmate.legal import generate_legal_checks
from chessmate.validation import load_position

HERE = Path(__file__).resolve().parent
FIELDS = ("group", "fen", "key", "source")
SAMPLE = HERE / "mate_three.csv"
GROUPS = ("complex", "castle", "complex", "ep", "queen", "complex", "rook", "castle",
          "complex", "ep", "complex", "knight", "queen", "complex", "castle", "complex",
          "bishop", "ep", "complex", "queen")


@lru_cache(maxsize=1)
def sources():
    with (HERE / "lichess_mates.csv").open(encoding="utf-8", newline="") as stream:
        return [(row["fen"], row["source_line"].split()[0], row["puzzle_id"])
                for row in csv.DictReader(stream) if row["mate"] == "3"]


def complex_candidate(rng):
    fen, uci, source = rng.choice(sources())
    board = chess.Board(fen)
    key = chess.Move.from_uci(uci)
    if board.occupied.bit_count() < 12 or board.ep_square is not None:
        return None
    # Relocate one or two non-king pieces, keeping the original key as a hypothesis.
    movable = board.occupied & ~board.kings & ~board.castling_rights & ~chess.BB_SQUARES[key.from_square]
    empty = chess.BB_ALL & ~board.occupied
    count = rng.randint(1, 2)
    for old, new in zip(rng.sample(list(chess.scan_forward(movable)), count),
                        rng.sample(list(chess.scan_forward(empty)), count)):
        board.set_piece_at(new, board.remove_piece_at(old))
    board.halfmove_clock = 0
    if not board.is_valid() or not board.is_legal(key) or board.legal_moves.count() < 20:
        return None
    return board, key, source


def special_candidate(rng, group):
    board = chess.Board(None)

    def place(square, symbol):
        board.set_piece_at(square, chess.Piece.from_symbol(symbol))

    def scatter(pieces):
        empty = list(chess.scan_forward(chess.BB_ALL & ~board.occupied))
        for square, piece in zip(rng.sample(empty, len(pieces)), pieces):
            place(square, piece)

    if group == "castle":
        short = rng.choice((True, False))
        rook = chess.H1 if short else chess.A1
        place(chess.E1, "K")
        place(rook, "R")
        board.castling_rights = chess.BB_SQUARES[rook]
        place(rng.choice((*chess.SQUARES[16:24], 24, 31, 32, 39)), "k")
        scatter(rng.choice(("QN", "QB", "RN", "Qp", "RB", "Q", "BN")))
        key = chess.Move.from_uci("e1g1" if short else "e1c1")
    elif group == "ep":
        # Play the double push from a valid predecessor. This excludes impossible EP checks.
        file = rng.randrange(1, 7)
        pawn = 32 + file + rng.choice((-1, 1))
        place(pawn, "P")
        place(48 + file, "p")
        place(rng.choice((*chess.SQUARES[56:], 48, 55, 40, 47, 32, 39)), "k")
        scatter(rng.choice(("KQ", "KQN", "KQB", "KRQ", "KRR")))
        board.turn = chess.BLACK
        push = chess.Move(48 + file, 32 + file)
        if not board.is_valid() or not board.is_legal(push):
            return None
        board.push(push)
        key = chess.Move(pawn, board.ep_square)
    else:
        file = rng.randrange(8)
        place(48 + file, "P")
        targets = (0, 7, 8, 15, 16, 23, 24, 31, 32, 39, 40, 47)
        if group == "knight":
            targets = list(chess.scan_forward(chess.BB_KNIGHT_ATTACKS[56 + file]))
        place(rng.choice(targets), "k")
        scatter(rng.choice(("KQ", "KQN", "KRB", "KRN", "KQB") if group in ("knight", "bishop")
                           else ("KR", "KQ", "KB", "KN", "KRN")))
        key = chess.Move(48 + file, 56 + file, chess.PIECE_NAMES.index(group))
    if not board.is_valid() or not board.is_legal(key):
        return None
    return board, key, ""


def generate_case(job):
    seed, index = job
    rng = random.Random(seed + index)
    group = GROUPS[index % len(GROUPS)]
    for _ in range(10000):
        candidate = complex_candidate(rng) if group == "complex" else special_candidate(rng, group)
        if candidate is None:
            continue
        board, key, source = candidate
        if rng.randrange(2):
            board = board.mirror()
            key = chess.Move.from_uci(mirror_uci(key.uci()))
        # Only the independent reference determines admission, never the solver under test.
        board.push(key)
        wins = forced(board, not board.turn, 4)
        board.pop()
        if wins and shortest(board, 2) is None:
            return group, board.fen(en_passant="fen"), key.uci(), source
    raise RuntimeError(f"No suitable {group} position for seed={seed}, index={index}")


def generate(pool, seed, count):
    jobs = [(seed, i) for i in range(count)]
    cases = list(pool.map(generate_case, jobs))
    seen = set()
    for i, case in enumerate(cases):
        attempt = 0
        while True:
            board = chess.Board(case[1])
            layout = (board if board.turn else board.mirror()).board_fen()
            if layout not in seen:
                break
            attempt += 1
            case = generate_case((seed + attempt * 1000000, i))
        seen.add(layout)
        cases[i] = case
    return cases


def read_cases(path):
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream)
        if tuple(next(reader)) != FIELDS:
            raise ValueError("Unexpected sample header")
        cases = list(reader)
    seen = set()
    for group, fen, uci, source in cases:
        board = chess.Board(fen)
        layout = (board if board.turn else board.mirror()).board_fen()
        if layout in seen:
            raise ValueError(f"Duplicate or reflected layout: {fen}")
        seen.add(layout)
    if not seen:
        raise ValueError("No positions to verify")
    return cases


def check_witness(board, group, key):
    """Certify exact distance without trusting a generator label or the engine."""
    assert board.is_valid() and board.is_legal(key)
    if group == "complex":
        assert board.occupied.bit_count() >= 12 and board.legal_moves.count() >= 20
    elif group == "castle":
        assert board.is_castling(key)
    elif group == "ep":
        assert board.is_en_passant(key)
    else:
        assert group in ("queen", "rook", "bishop", "knight")
        assert key.promotion == chess.PIECE_NAMES.index(group)
    assert shortest(board, 2) is None, "A shorter forced mate exists"
    child = board.copy(stack=False)
    child.push(key)
    assert forced(child, board.turn, 4), "The tagged move fails against a defense"


def check_case(case):
    group, fen, uci, source = case
    try:
        board = chess.Board(fen)
        key = chess.Move.from_uci(uci)
        check_witness(board, group, key)
        pos = load_position(fen)
        before = snapshot(pos)
        legal = list(board.legal_moves)
        assert sorted(m.uci() for m in legal) == sorted(m.to_uci() for m in generate_legal_moves(pos, FULL_RULES))
        assert sorted(m.uci() for m in legal if board.gives_check(m)) == sorted(
            m.to_uci() for m in generate_legal_checks(pos, FULL_RULES))
        result = solve_mate(pos, 3, FULL_RULES, time_limit=60)
        assert result.mate_in == 3, result
        # All reference keys, not just the tagged move, must be found and replay correctly.
        keys = check_firsts(fen, board, pos, result)["firsts"].split()
        assert uci in keys, keys
        reflected = board.mirror()
        mirror_pos = load_position(reflected.fen(en_passant="fen"))
        other = solve_mate(mirror_pos, 3, FULL_RULES, time_limit=60)
        assert other.mate_in == 3
        check_line(reflected.copy(), mirror_pos.copy(), other, to_fen(mirror_pos))
        mirror_lines = shortest_lines(mirror_pos, other, FULL_RULES, time_limit=60)
        assert sorted(mirror_uci(move) for move in keys) == sorted(line[0].to_uci() for line in mirror_lines)
        assert snapshot(pos) == before
        return len(keys), result.moves[0].to_uci() == uci
    except Exception as exc:
        raise AssertionError(f"{group}, FEN={fen!r}, key={uci}, source={source}") from exc


def verify(pool, cases):
    stats = Counter()
    for i, (count, primary) in enumerate(pool.map(check_case, cases), 1):
        stats["lines"] += count
        stats["multiple"] += count > 1
        stats["tagged_main"] += primary
        if i % 50 == 0 or i == len(cases):
            print("Verified", i, "of", len(cases), dict(stats), flush=True)
    print("Groups:", dict(Counter(c[0] for c in cases)), flush=True)


def check_options(case):
    group, fen, uci, _ = case
    pos = load_position(fen)
    board = chess.Board(fen)
    before = snapshot(pos)
    try:
        for rules in (STANDARD_RULES, SIMPLE_RULES):
            expected = {m.uci() for m in board.legal_moves
                        if m.promotion in (None, chess.QUEEN)
                        and (rules.castling or not board.is_castling(m))
                        and (rules.en_passant or not board.is_en_passant(m))}
            actual = {m.to_uci() for m in generate_legal_moves(pos, rules)}
            assert actual == expected, (rules, expected ^ actual)
        # Isolate cache and final-ply filtering errors without a full-width five-ply tree.
        for table, last in ((False, True), (True, False)):
            result = solve_mate(pos, 3, FULL_RULES, use_table=table, filter_last_ply=last, time_limit=60)
            assert result.mate_in == 3, (table, last, result)
            check_line(board.copy(), pos.copy(), result, fen)
            assert snapshot(pos) == before
    except Exception as exc:
        raise AssertionError(f"Search options: {group}, FEN={fen!r}, key={uci}") from exc


def verify_options(pool, cases):
    for i, _ in enumerate(pool.map(check_options, cases), 1):
        if i % 100 == 0 or i == len(cases):
            print("Checked search and rule options", i, "of", len(cases), flush=True)


class ReferenceBoard(chess.Board):
    """Apply the selected restrictions to both sides, including terminal detection."""
    rules = FULL_RULES

    def generate_legal_moves(self, from_mask=chess.BB_ALL, to_mask=chess.BB_ALL):
        for move in super().generate_legal_moves(from_mask, to_mask):
            if not self.rules.promotion_full and move.promotion not in (None, chess.QUEEN):
                continue
            if not self.rules.castling and self.is_castling(move):
                continue
            if not self.rules.en_passant and self.is_en_passant(move):
                continue
            yield move


def check_presets(fen):
    distances = []
    for rules in (FULL_RULES, STANDARD_RULES, SIMPLE_RULES):
        board = ReferenceBoard(fen)
        board.rules = rules
        expected = shortest(board, 3)
        result = solve_mate(load_position(fen), 3, rules, time_limit=60)
        assert result.mate_in == expected, (fen, rules, result, expected)
        for i, move in enumerate(result.moves):
            ref = chess.Move.from_uci(move.to_uci())
            assert ref in list(board.legal_moves), (fen, rules, i)
            board.push(ref)
            if i % 2 == 0:
                assert forced(board, not board.turn, len(result.moves) - i - 1), (fen, rules, i)
        if result.solved:
            assert board.is_checkmate(), (fen, rules)
        distances.append(expected)
    return tuple(distances)


def controls():
    # Include a delaying knight promotion and a check escapable only by en passant.
    return [
        "6k1/6B1/8/6N1/8/1K6/2pp4/7R w - - 0 1",
        "8/8/8/k1bpP2b/4K3/5r2/8/3r4 w - d6 0 1",
        "6R1/8/R7/7k/5pP1/7K/8/8 b - g3 0 1",
        "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1",
        "8/8/8/6B1/1Q6/3k2N1/8/R3K3 w Q - 0 1",
        "8/6BK/8/R4pPk/8/5PP1/8/8 w - f6 0 2",
        "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1",
        "7k/8/8/8/3K4/8/8/Q7 w - - 0 1",
        chess.STARTING_FEN,
        "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1",
    ]


def verify_presets(pool, cases):
    # Three balanced groups of 20, plus short wins, misses and defensive exceptions.
    fens = [row[1] for row in cases[:60]] + controls()
    distances = list(pool.map(check_presets, fens))
    print("Rule comparisons (full, standard, simple):", dict(Counter(distances)), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--sample", type=Path, default=SAMPLE)
    parser.add_argument("--generate", action="store_true", help="Generate a fresh sample before verification")
    parser.add_argument("--count", type=int, default=1000, help="New sample size with --generate")
    parser.add_argument("--seed", type=int, default=20261230)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions required. Run without -O.")
    if args.workers < 1 or args.count < 1:
        parser.error("Workers and sample size must be positive.")
    if args.generate and args.sample.exists():
        parser.error("Use --sample with a new file name to preserve the existing sample.")
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        if args.generate:
            rows = generate(pool, args.seed, args.count)
            with args.sample.open("x", encoding="utf-8", newline="") as stream:
                writer = csv.writer(stream, lineterminator="\n")
                writer.writerow(FIELDS)
                writer.writerows(rows)
            print("Generated", len(rows), "cases, seed", args.seed, flush=True)
        cases = read_cases(args.sample)
        verify(pool, cases)
        verify_options(pool, cases)
        verify_presets(pool, cases)


if __name__ == "__main__":
    main()
