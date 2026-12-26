"""Reference report classifications. No Stockfish executable needed."""
import unittest
from importlib.util import find_spec
from unittest.mock import Mock

if find_spec("chess"):
    import chess.engine
    from benchmarks.verify import engine_check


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
