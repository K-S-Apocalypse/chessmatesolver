"""求解前校验须在 CLI、桌面输入和摆棋编辑器之间保持一致。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chessmate import START_FEN, parse_fen, to_fen
from chessmate.validation import load_position
from tests import fixtures
from tests.test_cli import run, run_capture_stderr


class TestSolveInput(unittest.TestCase):
    def test_invalid_inputs_fail_before_search(self):
        cases = [
            ("8/8/8/8/8/8/8/4K3 w - - 0 1", "黑方缺少王"),
            ("4k3/8/8/8/8/8/8/K3K3 w - - 0 1", "白方存在两个王"),
            ("8/8/8/8/8/8/5k2/4K3 w - - 0 1", "相邻"),
            (fixtures.STALEMATE_TRAP_MATE2, "底线 e1"),
            (fixtures.ONLY_STALEMATE, "底线 h8"),
            ("4k3/8/8/8/8/8/4R3/K7 w - - 0 1", "非走子方"),
            ("4k3/8/8/8/8/8/8/4K3 w K - 0 1", "h1"),
            ("r3k3/8/8/8/8/8/8/R2K4 w Q - 0 1", "e1"),
            ("4k2R/8/8/8/8/8/8/4K3 b k - 0 1", "h8"),
            ("r2k4/8/8/8/8/8/8/4K3 w q - 0 1", "e8"),
            ("4k3/8/8/8/8/8/8/4K3 w - d6 0 1", "d5"),
            ("4k3/8/8/3P4/8/8/8/4K3 w - d6 0 1", "对方"),
            ("4k3/8/3R4/3p4/8/8/8/4K3 w - d6 0 1", "目标格 d6"),
            ("4k3/8/8/8/3P4/8/3B4/4K3 b - d3 0 1", "出发格 d2"),
            ("4k3/8/8/8/3P4/8/8/4K3 b - d3 1 1", "半步计数"),
        ]
        with patch("main.solve_mate") as search:
            for fen, reason in cases:
                with self.subTest(fen=fen):
                    with self.assertRaisesRegex(ValueError, reason):
                        load_position(fen)
                    code, output = run(["solve", "--fen", fen])
                    self.assertEqual(code, 1)
                    self.assertIn(reason, output)
                    self.assertNotIn("结论", output)
            search.assert_not_called()

    def test_valid_positions_including_blocked_castling_and_uncapturable_ep(self):
        for fen in (START_FEN, fixtures.BLACK_EP_AVAILABLE, fixtures.EP_REVEALS_CHECK,
                    fixtures.DOUBLE_CHECK, fixtures.STALEMATE_POSITION, fixtures.MATED_POSITION,
                    "4k3/8/8/3p4/8/8/8/4K3 w - d6 0 2"):
            with self.subTest(fen=fen):
                self.assertEqual(to_fen(load_position(fen)), fen)
        self.assertEqual(to_fen(load_position("4k3/8/8/8/3P4/8/8/4K3 b - d3")),
                         "4k3/8/8/8/3P4/8/8/4K3 b - d3 0 1")

    def test_synthetic_fixture_remains_available_to_low_level_tools(self):
        fen = fixtures.UNDERPROMOTION_MATE2
        self.assertEqual(to_fen(parse_fen(fen)), fen)
        self.assertEqual(run(["show", "--fen", fen])[0], 0)
        self.assertEqual(run(["solve", "--fen", fen])[0], 1)

    def test_batch_continues_after_invalid_position(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "混合题目.fen"
            path.write_text(f"{fixtures.ONLY_STALEMATE}\n{fixtures.LADDER_MATE2}\n",
                            encoding="utf-8-sig")
            code, output = run(["solve", "--file", str(path)])
        self.assertEqual(code, 1)
        self.assertIn("底线 h8", output)
        self.assertIn("1. Rb7 Kg8 2. Ra8#", output)
        self.assertIn("失败 1 个", output)

    def test_file_encoding_error_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.fen"
            path.write_bytes(b"\xff\xff")
            code, error = run_capture_stderr(["solve", "--file", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("UTF-8", error)
