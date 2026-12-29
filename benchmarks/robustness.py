"""Seeded chess regression campaigns. Run with python -m benchmarks.robustness."""
import argparse
import random
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from unittest.mock import patch

import chess

from benchmarks.verify import check_line, shortest
from chessmate import (BLACK, WHITE, FULL_RULES, SIMPLE_RULES, STANDARD_RULES,
                       FenError, MateSearch, PositionError, SearchStopped, SearchTrace,
                       generate_legal_moves, shortest_lines, solve_mate, status, to_fen)
from chessmate.puzzles import catalog
from chessmate.search import INF, MATE_SCORE
from chessmate.validation import load_position


def snapshot(pos):
    return to_fen(pos), pos.key, pos.king_square(WHITE), pos.king_square(BLACK)


def endgames(rng, count):
    """Bias the defending king toward the edge to exercise both wins and misses."""
    seen = set()
    edges = list(chess.scan_forward(chess.BB_BACKRANKS | chess.BB_FILE_A | chess.BB_FILE_H))
    while len(seen) < count:
        i = len(seen)
        depth = 3 if i % 25 == 0 else 1 if i % 5 == 0 else 2
        pieces = rng.choice(("Q", "R") if depth == 3 else
                            ("Q", "Qp", "R", "RR", "RN", "BP", "QP", "Rpp", "Qn", "BNp"))
        board = chess.Board(None)
        king = rng.choice(edges if i % 3 else chess.SQUARES)
        nearby = [s for s in chess.SQUARES if 2 <= chess.square_distance(king, s) <= 4]
        board.set_piece_at(king, chess.Piece(chess.KING, chess.BLACK))
        board.set_piece_at(rng.choice(nearby), chess.Piece(chess.KING, chess.WHITE))
        empty = list(chess.scan_forward(~board.occupied & chess.BB_ALL))
        for square, symbol in zip(rng.sample(empty, len(pieces)), pieces):
            board.set_piece_at(square, chess.Piece.from_symbol(symbol))
        if not board.is_valid() or board.board_fen() in seen:
            continue
        seen.add(board.board_fen())
        if rng.randrange(2):
            board = board.mirror()
        yield board.fen(), depth


def mirror_uci(uci):
    # Vertical reflection swaps ranks but preserves the promotion suffix and king/queen side.
    return uci[0] + str(9 - int(uci[1])) + uci[2] + str(9 - int(uci[3])) + uci[4:]


def compare_mirror(pos, reflected, depth, rules, result):
    other = solve_mate(reflected, depth, rules)
    assert result.mate_in == other.mate_in, (rules, result, other)
    assert status(pos, rules) == status(reflected, rules)
    moves = sorted(mirror_uci(m.to_uci()) for m in generate_legal_moves(pos, rules))
    assert moves == sorted(m.to_uci() for m in generate_legal_moves(reflected, rules))
    # Equal-length solutions may have different traversal orders.
    keys = sorted(mirror_uci(line[0].to_uci()) for line in shortest_lines(pos, result, rules))
    assert keys == sorted(line[0].to_uci() for line in shortest_lines(reflected, other, rules))


def check_case(case):
    fen, depth, special = case
    board = chess.Board(fen)
    pos = load_position(fen)
    reflected = load_position(board.mirror().fen(en_passant="fen"))
    before = snapshot(pos), snapshot(reflected)
    try:
        if special:
            for rules in (FULL_RULES, STANDARD_RULES, SIMPLE_RULES):
                compare_mirror(pos, reflected, depth, rules, solve_mate(pos, depth, rules))
        else:
            expected = shortest(board, depth)
            for prune, order, table, last in (
                    (False, False, False, False), (True, False, False, False),
                    (True, True, False, False), (True, True, True, False), (True, True, True, True)):
                result = solve_mate(pos, depth, FULL_RULES, prune, order,
                                    use_table=table, filter_last_ply=last)
                assert result.mate_in == expected, (prune, order, table, last, expected, result)
                check_line(board.copy(), pos.copy(), result, fen)
                assert snapshot(pos) == before[0]
            compare_mirror(pos, reflected, depth, FULL_RULES, result)
        assert (snapshot(pos), snapshot(reflected)) == before
        return "catalog" if special else str(expected or "none")
    except Exception as exc:
        raise AssertionError(f"FEN={fen!r}, depth={depth}, catalog={special}") from exc


def search_and_mirror(seed, count, workers):
    cases = [(fen, depth, False) for fen, depth in endgames(random.Random(seed), count)]
    print("Random depths:", dict(Counter(case[1] for case in cases)), flush=True)
    cases.extend((p.fen, p.limit, True) for p in catalog())
    totals = Counter()
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for i, key in enumerate(pool.map(check_case, cases), 1):
            totals[key] += 1
            if i % 100 == 0:
                print("Verified", i, "of", len(cases), flush=True)
    print("Random mate distances and extra catalog cases:", dict(totals), flush=True)
    print("Mirror comparisons:", count + 3 * totals["catalog"], flush=True)


def mutate(rng, fen, index):
    """Return text and an expected verdict, or None for free-form edits."""
    fields = fen.split()
    if index % 1000 == 0:
        fields[rng.choice((0, 4, 5))] = "9" * rng.randint(4301, 20000)
        return " ".join(fields), False
    if index % 10 == 1:
        fields[5] = str(rng.randint(1, 1000000))
        return rng.choice((" ", "\t", "  ")).join(fields[:rng.randint(4, 6)]), True
    if index % 10 == 2:
        rows = fields[0].split("/")
        rows[rng.randrange(8)] = rng.choice(("44", "17", "11111111", "", "9", "8p", "0"))
        fields[0] = "/".join(rows)
        return " ".join(fields), False
    if index % 10 == 3:
        col = rng.randrange(1, 6)
        fields[col] = rng.choice(((), ("x", "W"), ("KK", "?"), ("a1", "i6"),
                                  ("-1", "²", "１"), ("0", "+1"))[col])
        return " ".join(fields), False
    for _ in range(rng.randint(1, 4)):
        offset = rng.randrange(len(fen) + 1)
        token = rng.choice(" /-KQBNRPkqbnrp1234567890wb\t\n?!\x00♞白０")
        op = rng.choice(("insert", "delete", "replace"))
        fen = fen[:offset] + ("" if op == "delete" else token) + fen[offset + (op != "insert"):]
    return fen, None


def fuzz_fen(seed, count):
    rng = random.Random(seed)
    corpus = [p.fen for p in catalog()]
    accepted = 0
    for i in range(count):
        text, valid = mutate(rng, rng.choice(corpus), i)
        try:
            try:
                pos = load_position(text)
            except (FenError, PositionError):
                assert valid is not True
                continue
            assert valid is not False
            accepted += 1
            before = snapshot(pos)
            assert snapshot(load_position(to_fen(pos))) == before
            # Use the original placement, not its reserialized version, as an independent check.
            assert chess.Board(text.split()[0]).board_fen() == to_fen(pos).split()[0]
            board = chess.Board(to_fen(pos))
            if board.is_valid():
                moves = generate_legal_moves(pos, FULL_RULES)
                assert sorted(m.to_uci() for m in moves) == sorted(m.uci() for m in board.legal_moves)
                assert snapshot(pos) == before
        except Exception as exc:
            raise AssertionError(f"FEN mutation {i}, seed={seed}, input={text[:160]!r}") from exc
    print("FEN mutations:", count, "accepted:", accepted, "rejected:", count - accepted, flush=True)


class StopAfter:
    """Deterministic Event substitute and clock, independent of machine speed."""
    def __init__(self, nodes):
        self.remaining = nodes

    def is_set(self):
        self.remaining -= 1
        return self.remaining < 0

    def clock(self):
        return 2.0 if self.is_set() else 0.0


def interrupt_search(seed, count):
    rng = random.Random(seed)
    # Precompute exact cut ranges, including the work done during line extraction.
    cases = []
    for p in catalog():
        if p.expected not in ("1", "2", "3"):
            continue
        pos = load_position(p.fen)
        result = solve_mate(pos, p.limit, FULL_RULES)
        if result.nodes > 5000:
            continue
        depth = 2 * result.mate_in - 1
        search = MateSearch(FULL_RULES)
        search.use_table = search.filter_last_ply = True
        score = search.negamax(pos, depth, -INF, INF, 0)
        assert score == MATE_SCORE - depth
        nodes = search.nodes
        line = []
        search.extract_line(pos, depth, score, line)
        assert len(line) == depth
        cases.append((p, result, depth, score, nodes, search.nodes - nodes, line))

    totals = Counter()
    for i in range(count):
        p, result, depth, score, nodes, replay, line = rng.choice(cases)
        pos = load_position(p.fen)
        before = snapshot(pos)
        trace = SearchTrace()
        reason = "cancelled" if i % 2 else "timeout"
        cut = rng.randrange(1, result.nodes)
        try:
            try:
                if reason == "cancelled":
                    solve_mate(pos, p.limit, FULL_RULES, cancel=StopAfter(cut), trace=trace)
                else:
                    # The deadline itself takes one clock reading before the first node.
                    with patch("chessmate.search.monotonic", StopAfter(cut + 1).clock):
                        solve_mate(pos, p.limit, FULL_RULES, time_limit=1, trace=trace)
            except SearchStopped as exc:
                assert (exc.reason, exc.nodes) == (reason, cut)
                assert not trace.recording and len(trace.rounds) == exc.completed
                assert all(not row.solved for row in trace.rounds)
            else:
                raise AssertionError("Missed stop")
            assert snapshot(pos) == before
            assert solve_mate(pos, p.limit, FULL_RULES, trace=trace) == result
            assert trace.rounds[-1].solved
            totals[reason] += 1

            # Also exercise the public in-place routines, which have no protective copy.
            search = MateSearch(FULL_RULES)
            search.use_table = search.filter_last_ply = True
            extracting = i % 4 < 2
            if extracting:
                assert search.negamax(pos, depth, -INF, INF, 0) == score
            cut = rng.randrange(replay if extracting else nodes)
            partial = []
            search.cancel = StopAfter(cut)
            try:
                if extracting:
                    search.extract_line(pos, depth, score, partial)
                else:
                    search.negamax(pos, depth, -INF, INF, 0)
            except SearchStopped as exc:
                assert exc.reason == "cancelled" and exc.nodes == cut + (nodes if extracting else 0)
            else:
                raise AssertionError("Missed in-place stop")
            assert not partial and snapshot(pos) == before
            search.cancel = None
            if extracting:
                search.extract_line(pos, depth, score, partial)
                assert partial == line
            else:
                assert search.negamax(pos, depth, -INF, INF, 0) == score
            assert snapshot(pos) == before
            totals["extract_line" if extracting else "negamax"] += 1
        except Exception as exc:
            raise AssertionError(f"Interruption {i}, seed={seed}, FEN={p.fen!r}, cut={cut}") from exc
    print("Stops and retries:", dict(totals), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, default=20261229)
    parser.add_argument("--positions", type=int, default=1000)
    parser.add_argument("--mutations", type=int, default=100000)
    parser.add_argument("--stops", type=int, default=1000)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args()
    if not __debug__:
        parser.error("Assertions required. Run without -O.")
    if min(args.positions, args.mutations, args.stops, args.workers) <= 0:
        parser.error("Counts and workers must be positive.")
    print("Seed:", args.seed, "python-chess module:", chess.__version__, flush=True)
    fuzz_fen(args.seed, args.mutations)
    interrupt_search(args.seed, args.stops)
    search_and_mirror(args.seed, args.positions, args.workers)


if __name__ == "__main__":
    main()
