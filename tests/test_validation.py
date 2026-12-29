"""求解前校验须在 CLI、桌面输入和摆棋编辑器之间保持一致。"""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from chessmate import START_FEN, parse_fen, to_fen
from chessmate.puzzles import catalog
from chessmate.validation import load_pieces, load_position
from tests import fixtures
from tests.test_cli import run, run_capture_stderr, run_expect_exit


class TestPieceInput(unittest.TestCase):
    def test_roundtrip_catalog(self):
        from chessmate.constants import PIECE_TO_CHAR, square_name

        for puzzle in catalog():
            with self.subTest(title=puzzle.title):
                groups = [[], []]
                for r, row in enumerate(load_position(puzzle.fen).board):
                    for c, piece in enumerate(row):
                        if piece:
                            symbol = PIECE_TO_CHAR[piece]
                            groups[symbol.islower()].append(symbol.upper() + square_name(r, c))
                text = " | ".join([" ".join(g) for g in groups] + [puzzle.fen.split(" ", 1)[1]])
                self.assertEqual(to_fen(load_pieces(text)), puzzle.fen)

    def test_short_input_matches_fen_and_special_moves(self):
        for pieces, fen in [
            ("Ke5 Qd1 | Kh7 | w", "8/7k/8/4K3/8/8/8/3Q4 w - - 0 1"),
            ("Kh7 Bg7 Ra5 Pg5 Pf3 Pg3 | kh5 pf5 | w - f6 0 2",
             "8/6BK/8/R4pPk/8/5PP1/8/8 w - f6 0 2"),
            ("Ke1 Ra1 Qb4 Bg5 Ng3 | Kd3 | w Q -", "8/8/8/6B1/1Q6/3k2N1/8/R3K3 w Q - 0 1"),
            ("Kg1 Pf2 Pg2 Ph2|Kg8 Ra8 Pf7 Pg7 Ph7|b", fixtures.BLACK_BACK_RANK_MATE1),
        ]:
            with self.subTest(pieces=pieces):
                code, output = run(["solve", "--pieces", pieces])
                self.assertEqual(code, 0, output)
                self.assertEqual((code, output), run(["solve", "--fen", fen]))

    def test_bad_coordinates_and_conflicts(self):
        bad = [("Ke5 Kh7", "白棋"), ("Ke5|Kh7|", "走子方"), ("Ke5 | Kh7 | w K", "易位权"),
               ("Ke5|Ke5|w", "重复"), ("Ke5 Qe5|Kh7|w", "重复"), ("Ke9|Kh7|w", "格名"),
               ("Ze5|Kh7|w", "无法识别"), ("Ke5|Kf6|w", "相邻"), ("Ke5|Kh7|w K -", "易位权"),
               ("Ke5 Pa8|Kh7|w", "底线"), ("Ke5|Kh7|w - d6", "过路兵")]
        with patch("main.solve_mate") as search:
            for text, message in bad:
                with self.subTest(text=text):
                    code, output = run(["solve", "--pieces", text])
                    self.assertEqual(code, 1)
                    self.assertIn(message, output)
            search.assert_not_called()
        for flag in ("--file", "--fen"):
            self.assertEqual(run_expect_exit(["solve", "--pieces", "Ke5|Kh7|w", flag, "x"]), 2)


class TestSolveInput(unittest.TestCase):
    def test_invalid_inputs_fail_before_search(self):
        cases = [
            ("8/8/8/8/8/8/8/4K3 w - - 0 1", "黑方缺少王"),
            ("4k3/8/8/8/8/8/8/K3K3 w - - 0 1", "白方存在两个王"),
            ("8/8/8/8/8/8/5k2/4K3 w - - 0 1", "相邻"),
            (fixtures.STALEMATE_TRAP_MATE2, "底线 e1"),
            (fixtures.ONLY_STALEMATE, "底线 h8"),
            ("4k3/8/8/8/8/8/4R3/K7 w - - 0 1", "非走子方"),
            ("7k/8/8/8/8/P7/PPPPPPPP/4K3 w - - 0 1", "超过 8 个兵"),
            ("rnbqkbnr/pppppppp/n7/8/8/8/8/K7 w - - 0 1", "超过 16 枚棋子"),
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

    def test_batch_survives_extreme_counters_and_malformed_ranks(self):
        base = fixtures.BLACK_BACK_RANK_MATE1.rsplit(" ", 2)[0]
        huge = "9" * 4300
        cases = [f"{base} {huge} 1", f"{base} 0 {huge}", "7k/44/8/8/8/8/8/K7 w - - 0 1",
                 fixtures.BLACK_BACK_RANK_MATE1]
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "mixed.fen"
            path.write_text("\n".join(cases), encoding="utf-8")
            code, output = run(["solve", "--file", str(path)])
        self.assertEqual(code, 1)
        self.assertEqual(output.count("数字过长"), 2)
        self.assertIn("连续数字", output)
        self.assertIn("1... Ra1#", output)
        self.assertIn("失败 3 个", output)

    def test_file_encoding_error_is_reported(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "bad.fen"
            path.write_bytes(b"\xff\xff")
            code, error = run_capture_stderr(["solve", "--file", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("UTF-8", error)
