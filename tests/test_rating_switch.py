"""Optional rating must not affect search results or mutate the input."""
import unittest
from threading import Event
from unittest.mock import patch

from chessmate import FULL_RULES, estimate_difficulty, parse_fen, solve_mate, to_fen
from tests.test_cli import run


class TestRatingSwitch(unittest.TestCase):
    def test_cli_opt_in(self):
        args = ["solve", "--pieces", "Ke5 Qd1 | Kh7 | w"]
        with patch("main.estimate_difficulty") as rating:
            code, plain = run(args)
            rating.assert_not_called()
        self.assertEqual(code, 0)
        code, details = run(args + ["--difficulty"])
        self.assertEqual(code, 0)
        self.assertTrue(details.startswith(plain))
        self.assertIn("首着唯一性", details)
        self.assertIn("防守变化", details)

    def test_cli_unsolved_has_no_score(self):
        code, output = run(["solve", "--moves", "1", "--difficulty"])
        self.assertEqual(code, 0)
        self.assertIn("暂无法评分", output)
        self.assertNotIn("/100", output)

    def test_stop_keeps_initial_estimate(self):
        fen = "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1"
        pos = parse_fen(fen)
        result = solve_mate(pos, 3, FULL_RULES)
        initial = estimate_difficulty(pos, result, FULL_RULES, detailed=False)
        event = Event()
        event.set()
        for reason, options in [("timeout", {"time_limit": 0}), ("cancelled", {"cancel": event})]:
            rating = estimate_difficulty(pos, result, FULL_RULES, **options)
            self.assertEqual(rating.stopped, reason)
            self.assertEqual(initial.factors, rating.factors)
            self.assertFalse(rating.complete)
        complete = estimate_difficulty(pos, result, FULL_RULES)
        self.assertTrue(complete.complete)
        self.assertIn("低升变", complete.describe())
        self.assertEqual(to_fen(pos), fen)
        self.assertEqual(result, solve_mate(pos, 3, FULL_RULES))
