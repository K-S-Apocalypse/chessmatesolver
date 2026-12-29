"""Search evidence, exhaustive first moves, optional experiments and CLI boundaries."""
import itertools
from threading import Event
import unittest
from unittest.mock import patch

from chessmate import (FULL_RULES, STANDARD_RULES, START_FEN, MateSearch, SearchStopped,
                       SearchTrace, estimate_difficulty, generate_legal_moves, is_checkmate,
                       parse_fen, shortest_lines, solve_mate, to_fen)
from chessmate.difficulty import _can_cover, _defenses, _uniqueness
from chessmate.puzzles import catalog
from chessmate_gui.model import compare
from tests import fixtures
from tests.test_cli import run
from tests.test_desktop import BRANCH_FEN


class TestAnalysis(unittest.TestCase):
    def setUp(self):
        self.pos = parse_fen(BRANCH_FEN)

    def test_trace_has_real_paths_and_visit_totals(self):
        trace = SearchTrace()
        result = solve_mate(self.pos, 3, FULL_RULES, trace=trace)
        self.assertEqual([r.depth for r in trace.rounds], [1, 3, 5])
        self.assertEqual([r.solved for r in trace.rounds], [False, False, True])
        self.assertEqual(result.nodes, 3938)
        self.assertEqual(result.tt_hits, 769)
        self.assertGreater(trace.rounds[-1].replay_nodes, 0)
        self.assertGreater(trace.rounds[-1].cutoffs, 0)
        self.assertTrue(any(s.skipped for s in trace.rounds[-1].samples))
        self.assertEqual(to_fen(self.pos), BRANCH_FEN)

    def test_no_pruning_and_reuse(self):
        trace = SearchTrace()
        solve_mate(self.pos, 2, FULL_RULES, use_pruning=False, trace=trace)
        self.assertEqual(sum(row.cutoffs for row in trace.rounds), 0)
        solve_mate(self.pos, 1, FULL_RULES, trace=trace)
        self.assertEqual(len(trace.rounds), 1)
        with self.assertRaises(SearchStopped):
            solve_mate(self.pos, 3, FULL_RULES, trace=trace, time_limit=0)
        self.assertFalse(trace.rounds)

    def test_first_moves_and_defenses(self):
        result = solve_mate(self.pos, 3, FULL_RULES)
        lines = shortest_lines(self.pos, result, FULL_RULES)
        self.assertEqual(lines[0], result.moves)
        self.assertCountEqual([line[0].to_uci() for line in lines], ["d1g4", "e5f6", "d1g1"])
        for line in lines:
            board = self.pos.copy()
            self.assertEqual(len(line), 5)
            for move in line:
                self.assertIn(move, generate_legal_moves(board, FULL_RULES))
                board.make_move(move)
            self.assertTrue(is_checkmate(board, FULL_RULES))
        self.assertEqual(to_fen(self.pos), BRANCH_FEN)

    def test_obey_promotion_rules_and_shorter_horizon(self):
        pos = parse_fen(list(catalog())[3].fen)
        for rules, keys in [(FULL_RULES, ["a7a8q", "a7a8r"]), (STANDARD_RULES, ["a7a8q"])]:
            result = solve_mate(pos, 3, rules)
            lines = shortest_lines(pos, result, rules)
            self.assertEqual([line[0].to_uci() for line in lines], keys)
            self.assertTrue(all(len(line) == 1 for line in lines))
        self.assertFalse(shortest_lines(self.pos, solve_mate(self.pos, 2, FULL_RULES), FULL_RULES))

    def test_analysis_rejects_changed_rules_or_board_even_if_first_move_is_legal(self):
        pos = parse_fen(fixtures.UNDERPROMOTION_DEFENSE)
        result = solve_mate(pos, 3, STANDARD_RULES)
        self.assertIn("复核", result.describe())
        changed = parse_fen(fixtures.UNDERPROMOTION_DEFENSE.replace("2pp4", "3p4"))
        for board, rules in ((pos, FULL_RULES), (changed, STANDARD_RULES)):
            self.assertIn(result.moves[0], generate_legal_moves(board, rules))
            with self.assertRaisesRegex(ValueError, "重新求解"):
                shortest_lines(board, result, rules)
            with self.assertRaisesRegex(ValueError, "重新求解"):
                estimate_difficulty(board, result, rules, detailed=False)
            with self.assertRaisesRegex(ValueError, "重新求解"):
                compare(board, result, rules, Event())

    def test_stopped_enumeration_never_returns_partial_list(self):
        result = solve_mate(self.pos, 3, FULL_RULES)
        stop = Event()
        stop.set()
        for args in (dict(cancel=stop), dict(time_limit=0)):
            with self.assertRaises(SearchStopped):
                shortest_lines(self.pos, result, FULL_RULES, **args)
        self.assertEqual(to_fen(self.pos), BRANCH_FEN)
        with self.assertRaises(ValueError):
            shortest_lines(parse_fen(START_FEN), result, FULL_RULES)

    def test_compare_budget_and_cancel(self):
        result = solve_mate(self.pos, 1, FULL_RULES)
        rows = compare(self.pos, result, FULL_RULES, Event())
        self.assertEqual(len(rows), 5)
        self.assertTrue(all(row.hits is not None and row.nodes > 0 for row in rows))
        rows = compare(self.pos, result, FULL_RULES, Event(), seconds=0)
        self.assertTrue(all(row.hits is None for row in rows))
        stop = Event()
        stop.set()
        with self.assertRaises(SearchStopped):
            compare(self.pos, result, FULL_RULES, stop)

    def test_cli_output(self):
        code, out = run(["solve", "--fen", BRANCH_FEN, "--all-first", "--analysis"])
        self.assertEqual(code, 0)
        self.assertIn("共 3 种", out)
        self.assertIn("5 半着", out)
        for key in ("e5f6", "d1g4", "d1g1"):
            self.assertIn(key, out)
        with patch("main.shortest_lines", side_effect=SearchStopped("timeout", 0, 1)):
            code, out = run(["solve", "--fen", BRANCH_FEN, "--all-first"])
            self.assertEqual(code, 4)
            self.assertIn("首着分析超时", out)
            self.assertIn("Qc8#", out)

    def test_legal_commands_reject_king_capture(self):
        fen = "4k3/8/8/8/8/8/4R3/K7 w - - 0 1"
        for args in (["moves", "--legal"], ["perft", "--depth", "1", "--legal"], ["solve"]):
            code, text = run([*args, "--fen", fen])
            self.assertEqual(code, 1)
            self.assertIn("非走子方", text)
            self.assertNotIn("Rxe8", text)
        self.assertIn("e2e8", run(["moves", "--fen", fen])[1])


class TestScoring(unittest.TestCase):
    def test_cover_matches_brute_force(self):
        candidates = range(4)
        sets = [set(i for i in candidates if mask & (1 << i)) for mask in range(1, 16)]
        search = MateSearch()
        for rows in itertools.combinations(sets, 4):
            for slots in (1, 2, 3):
                brute = any(all(row.intersection(group) for row in rows)
                            for group in itertools.combinations(candidates, slots))
                self.assertEqual(_can_cover(list(rows), slots, search), brute)

    def test_response_points(self):
        pos = parse_fen(list(catalog())[48].fen)
        move = solve_mate(pos, 3, FULL_RULES).moves[0]
        # Puzzle 49 has four replies. Vary only the simulated winning sets.
        for count, points in enumerate([0, 5, 10, 15], 1):
            with patch("chessmate.difficulty.winning_moves",
                       side_effect=[{i % count} for i in range(4)]):
                self.assertEqual(_defenses(pos, move, 3, MateSearch(FULL_RULES)).points, points)

    def test_unique_and_all_winning(self):
        self.assertEqual([_uniqueness(10, n).points for n in (1, 2, 3, 4)], [15, 8, 4, 0])
        self.assertEqual(_uniqueness(1, 1).points, 0)
        self.assertEqual(_uniqueness(2, 2).points, 0)

    def test_reference_rating_and_real_cover(self):
        pos = parse_fen(BRANCH_FEN)
        for rules in (FULL_RULES, STANDARD_RULES):
            rating = estimate_difficulty(pos, solve_mate(pos, 3, rules), rules)
            self.assertEqual(rating.lichess_rating is not None, rules == FULL_RULES)
            self.assertEqual([f.points for f in rating.factors], [30, 20, 7, 0, 4, 0])
