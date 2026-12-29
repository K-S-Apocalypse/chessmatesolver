"""Three-move horizon, interruption and table correctness."""
import unittest
from threading import Event
from unittest.mock import patch

from chessmate import (BLACK, WHITE, FULL_RULES, START_FEN, MateSearch, SearchStopped, SearchTrace,
                       generate_legal_moves, is_checkmate, parse_fen, solve_mate, to_fen)
from chessmate.puzzles import catalog
from chessmate.legal import generate_legal_checks, generate_legal_moves_with_check
from chessmate.rules import SIMPLE_RULES, STANDARD_RULES
from chessmate.search import INF, MATE_SCORE
from chessmate.validation import load_position
from tests.test_cli import run, run_capture_stderr

THREE = "7k/8/8/4K3/8/8/8/Q7 w - - 0 1"
NONE = "7k/8/8/8/3K4/8/8/Q7 w - - 0 1"


class TestMateThree(unittest.TestCase):
    def test_catalog_trace_preserves_solutions_and_samples_legal_branches(self):
        for puzzle in catalog():
            with self.subTest(title=puzzle.title):
                pos = load_position(puzzle.fen)
                trace = SearchTrace()
                result = solve_mate(pos, puzzle.limit, FULL_RULES, trace=trace)
                self.assertEqual(result, solve_mate(pos, puzzle.limit, FULL_RULES))
                self.assertEqual(result.nodes, sum(row.nodes for row in trace.rounds))
                self.assertEqual(result.tt_hits, sum(row.hits for row in trace.rounds))
                for row in trace.rounds:
                    self.assertLessEqual(len(row.samples), 8)
                    self.assertGreaterEqual(row.skipped, row.cutoffs)
                    for sample in row.samples:
                        board = pos.copy()
                        for move in sample.path:
                            self.assertIn(move, generate_legal_moves(board, FULL_RULES))
                            board.make_move(move)
                        legal = generate_legal_moves(board, FULL_RULES)
                        self.assertTrue(set(sample.moves) <= set(legal))
                        if sample.skipped:
                            self.assertGreaterEqual(sample.alpha, sample.beta)

    def test_check_candidates_match_complete_generation(self):
        # 包括闪将、双将、易位、吃过路兵、升变以及被将时只能静着解将。
        positions = [p.fen for p in catalog()] + [
            "4k3/8/8/8/8/8/4B3/4R1K1 w - - 0 1",
            "4r2k/8/8/8/8/8/8/4K3 w - - 0 1",
        ]
        for fen in positions:
            pos = parse_fen(fen)
            key = pos.key
            for rules in (SIMPLE_RULES, STANDARD_RULES, FULL_RULES):
                with self.subTest(fen=fen, rules=rules):
                    expected = [m for m, check in generate_legal_moves_with_check(pos, rules) if check]
                    self.assertEqual(generate_legal_checks(pos, rules), expected)
                    self.assertEqual((to_fen(pos), pos.key), (fen, key))

    def test_catalog_shortest_and_replay_both_colours(self):
        from chessmate.legal import status, Status

        self.assertEqual({p.expected for p in catalog() if p.limit == 3}, {"1", "2", "3", "none"})
        for puzzle in catalog():
            fen = puzzle.fen
            with self.subTest(fen=fen):
                pos = parse_fen(fen)
                self.assertEqual(status(pos, FULL_RULES) == Status.STALEMATE,
                                 puzzle.expected == "stalemate")
                result = solve_mate(pos, puzzle.limit, FULL_RULES)
                if puzzle.expected in ("none", "stalemate"):
                    self.assertIsNone(result.mate_in)
                    self.assertFalse(result.moves)
                    self.assertEqual(result.depth, puzzle.limit)
                    continue
                expected = int(puzzle.expected)
                self.assertEqual(result.mate_in, expected)
                if expected > 1:
                    self.assertFalse(solve_mate(pos, expected - 1, FULL_RULES).solved)
                self.assertEqual(len(result.moves), 2 * expected - 1)
                for move in result.moves:
                    self.assertIn(move, generate_legal_moves(pos, FULL_RULES))
                    pos.make_move(move)
                self.assertTrue(is_checkmate(pos, FULL_RULES))

    def test_table_agrees_with_uncached_search(self):
        for fen, expected in [(THREE, 3), (NONE, None)]:
            pos = parse_fen(fen)
            for enabled in (True, False):
                result = solve_mate(pos, 3, use_table=enabled, use_ordering=False)
                self.assertEqual(result.mate_in, expected)
                self.assertEqual(bool(result.tt_hits), enabled)
                self.assertEqual(to_fen(pos), fen)

    def test_filter_preserves_quiet_keys_and_no_mate(self):
        for fen in (THREE, NONE):
            with self.subTest(fen=fen):
                pos = parse_fen(fen)
                full = solve_mate(pos, 3, FULL_RULES, filter_last_ply=False)
                filtered = solve_mate(pos, 3, FULL_RULES)
                self.assertEqual((full.mate_in, full.moves), (filtered.mate_in, filtered.moves))
                self.assertLess(filtered.nodes, full.nodes)

    def test_interrupted_search_and_replay_restore_caller_state(self):
        for replay in (False, True):
            pos = parse_fen(THREE)
            before = to_fen(pos), pos.key, pos.king_square(WHITE), pos.king_square(BLACK)
            search = MateSearch(FULL_RULES)
            search.cancel = Event()
            line = []
            # Interrupt a nested call while the caller's position has pending moves.
            with patch.object(search.cancel, "is_set", side_effect=[False, False, True]):
                with self.assertRaises(SearchStopped):
                    if replay:
                        search.extract_line(pos, 5, MATE_SCORE - 5, line)
                    else:
                        search.negamax(pos, 5, -INF, INF, 0)
            self.assertEqual((to_fen(pos), pos.key, pos.king_square(WHITE), pos.king_square(BLACK)), before)
            self.assertFalse(line)

    def test_replay_timeout_does_not_publish_partial_line(self):
        pos = parse_fen(THREE)
        search = MateSearch(FULL_RULES)
        line = []
        # The first candidate matches the expected score. Its continuation times out.
        with patch.object(search, "negamax", side_effect=[5 - MATE_SCORE, SearchStopped("timeout", 2, 1)]):
            with self.assertRaises(SearchStopped):
                search.extract_line(pos, 5, MATE_SCORE - 5, line)
        self.assertFalse(line)
        self.assertEqual(to_fen(pos), THREE)

    def test_timeout_during_second_iteration(self):
        pos = parse_fen(START_FEN)
        key = pos.key
        first = solve_mate(pos, 1)
        # Deadline initialization, entire first iteration and two nodes of the second.
        trace = SearchTrace()
        with patch("chessmate.search.monotonic", side_effect=[0]*(first.nodes+3)+[2]):
            with self.assertRaises(SearchStopped) as ctx:
                solve_mate(pos, 3, time_limit=1, trace=trace)
        self.assertFalse(trace.recording)
        self.assertEqual([r.depth for r in trace.rounds], [1])
        self.assertEqual(ctx.exception.completed, 1)
        self.assertEqual(ctx.exception.reason, "timeout")
        self.assertEqual((to_fen(pos), pos.key), (START_FEN, key))
        self.assertEqual(first, solve_mate(pos, 1))

    def test_cancel(self):
        stop = Event()
        stop.set()
        with self.assertRaises(SearchStopped) as ctx:
            solve_mate(parse_fen(THREE), 3, cancel=stop)
        self.assertEqual(ctx.exception.reason, "cancelled")
        self.assertEqual(ctx.exception.completed, 0)

    def test_cli(self):
        args = ["solve", "--moves", "3", "--fen", THREE]
        code, output = run(args)
        self.assertEqual(code, 0)
        self.assertIn("3 步内将杀", output)
        code, output = run(args + ["--limit", "0.0000000001"])
        self.assertEqual(code, 4)
        self.assertIn("超时", output)
        self.assertNotIn("无法将杀", output)
        for limit in ("0", "-3", "inf", "nan"):
            self.assertEqual(run_capture_stderr(args + ["--limit", limit])[0], 3)
