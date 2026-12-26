"""Reference report classifications. No Stockfish executable needed."""
import unittest
from importlib.util import find_spec
from unittest.mock import Mock

if find_spec("chess"):
    import chess.engine
    from benchmarks.verify import check_defenses, engine_check
    from chessmate import FULL_RULES, parse_fen, solve_mate
    from chessmate_gui.model import defenses, playback
    from tests.test_desktop import BRANCH_FEN


@unittest.skipUnless(find_spec("chess"), "optional python-chess dependency")
class TestDefenseCheck(unittest.TestCase):
    def setUp(self):
        pos = parse_fen(BRANCH_FEN)
        self.line = solve_mate(pos, 3, FULL_RULES).moves
        self.replies = defenses(playback(pos, self.line, FULL_RULES), 1, FULL_RULES)

    def test_equally_strong_responses_and_second_defenses(self):
        rows = []
        check_defenses(20, chess.Board(BRANCH_FEN), self.line, rows)
        first = {r["defense"]: r for r in rows if r["path"] == "Kf6"}
        self.assertEqual({san for san, row in first.items() if row["strongest"]}, {"Kg8", "Kh8"})
        self.assertEqual(first["Kh6"]["full"], 1)
        self.assertEqual(sum(r["selected"] for r in first.values()), 1)
        for defense in ("Kg8", "Kh8"):
            self.assertTrue(any(r["path"].startswith(f"Kf6 {defense} ") for r in rows))

    def test_reject_weaker_main_defense(self):
        line = list(self.line)
        line[1] = self.replies["Kh6"]
        with self.assertRaisesRegex(AssertionError, "Kh6"):
            check_defenses(20, chess.Board(BRANCH_FEN), line, [])


@unittest.skipUnless(find_spec("chess"), "optional python-chess dependency")
class TestEngineCheck(unittest.TestCase):
    def test_score_is_for_side_to_move(self):
        board = chess.Board("r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1")
        engine = Mock()
        score = chess.engine.PovScore(chess.engine.Mate(-1), chess.WHITE)
        engine.analyse.return_value = {"score": score}
        self.assertEqual(engine_check(engine, board, 2, 1)[1], "match")
        self.assertEqual(engine_check(engine, board, 2, 2)[1], "mismatch")
        self.assertEqual(engine_check(engine, board, 2, None)[1], "mismatch")

    def test_inconclusive_results_are_not_agreements(self):
        board = chess.Board()
        engine = Mock()
        win = chess.engine.PovScore(chess.engine.Mate(1), board.turn)
        for info in [{}, {"score": win, "lowerbound": True},
                     {"score": win, "upperbound": True},
                     {"score": chess.engine.PovScore(chess.engine.Cp(500), board.turn)},
                     {"score": chess.engine.PovScore(chess.engine.Mate(-1), board.turn)},
                     {"score": chess.engine.PovScore(chess.engine.Mate(3), board.turn)}]:
            with self.subTest(info=info):
                engine.analyse.return_value = info
                self.assertEqual(engine_check(engine, board, 2, None)[1], "unknown")

    def test_stalemate_and_disabled_engine(self):
        board = chess.Board("7k/5Q2/6K1/8/8/8/8/8 b - - 0 1")
        engine = Mock()
        self.assertEqual(engine_check(None, board, 1, None)[1], "disabled")
        self.assertEqual(engine_check(engine, board, 1, None)[1], "unknown")
        engine.analyse.assert_not_called()
