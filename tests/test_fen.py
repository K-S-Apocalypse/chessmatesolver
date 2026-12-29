"""FEN 解析与序列化的测试。

重点覆盖三类情况：
  1. 往返一致性——解析后再序列化必须得到同一局面，这是「状态表示正确」的基本证据；
  2. 具体局面的逐格核对——防止解析器写出「不报错但结果错」的静默 bug；
  3. 非法输入的报错质量——作业评分明确要求覆盖异常输入，且报错信息要能定位问题。
"""

import sys
import unittest

from chessmate.constants import (
    BLACK,
    BLACK_KING,
    BLACK_PAWN,
    BLACK_ROOK,
    CASTLE_ALL,
    CASTLE_BLACK_KINGSIDE,
    CASTLE_NONE,
    CASTLE_WHITE_KINGSIDE,
    EMPTY,
    WHITE,
    WHITE_KING,
    WHITE_PAWN,
    WHITE_ROOK,
)
from chessmate.fen import START_FEN, FenError, parse_fen, to_fen
from chessmate.legal import generate_legal_moves
from chessmate.position import Position, PositionError
from tests import fixtures


class TestRoundTrip(unittest.TestCase):
    def test_all_fixtures_round_trip(self):
        """每个夹具解析 -> 序列化 -> 再解析，局面必须完全相同。"""
        for fen in fixtures.VALID_FENS:
            with self.subTest(fen=fen):
                once = parse_fen(fen)
                serialized = to_fen(once)
                twice = parse_fen(serialized)
                self.assertEqual(once, twice)
                self.assertEqual(once.key, twice.key)
                self.assertEqual(serialized, to_fen(twice))

    def test_start_fen_serializes_canonically(self):
        self.assertEqual(to_fen(parse_fen(START_FEN)), START_FEN)

    def test_kiwipete_serializes_canonically(self):
        self.assertEqual(to_fen(parse_fen(fixtures.KIWIPETE)), fixtures.KIWIPETE)

    def test_four_field_fen_is_normalized_to_six(self):
        """省略后两段时补默认值 0 与 1，序列化输出规范六段。"""
        position = parse_fen(fixtures.FOUR_FIELDS)
        self.assertEqual(position.halfmove, 0)
        self.assertEqual(position.fullmove, 1)
        self.assertEqual(to_fen(position), fixtures.BASE)

    def test_whitespace_is_tolerated(self):
        self.assertEqual(parse_fen(f"\n  {fixtures.START}   \n"), parse_fen(fixtures.START))

    def test_extra_spaces_between_fields_are_tolerated(self):
        self.assertEqual(parse_fen(fixtures.START.replace(" ", "   ")), parse_fen(fixtures.START))


class TestBoardParsing(unittest.TestCase):
    def test_start_position_corners_and_kings(self):
        board = parse_fen(START_FEN).board
        self.assertEqual(board[0][0], BLACK_ROOK)   # a8
        self.assertEqual(board[0][4], BLACK_KING)   # e8
        self.assertEqual(board[1][0], BLACK_PAWN)   # a7
        self.assertEqual(board[7][0], WHITE_ROOK)   # a1
        self.assertEqual(board[7][4], WHITE_KING)   # e1
        self.assertEqual(board[6][4], WHITE_PAWN)   # e2
        for row in range(2, 6):                     # 中间四行全空
            self.assertTrue(all(cell == EMPTY for cell in board[row]))

    def test_digit_expansion(self):
        """'6k1' 应展开为 6 个空格 + 黑王 + 1 个空格。"""
        board = parse_fen(fixtures.BACK_RANK_MATE1).board
        self.assertEqual([cell == EMPTY for cell in board[0]], [True] * 6 + [False, True])
        self.assertEqual(board[0][6], BLACK_KING)

    def test_board_is_copied_on_construction(self):
        """Position 必须自持棋盘副本：调用方事后修改传入的列表不能污染内部状态。

        否则 Position 构造时算好的 Zobrist 键与王位置缓存会和棋盘不一致。
        """
        board = [[EMPTY] * 8 for _ in range(8)]
        board[7][0] = WHITE_KING
        board[0][7] = BLACK_KING
        position = Position(board)

        board[7][0] = EMPTY  # 调用方随后改动自己的列表

        self.assertEqual(position.piece_at(7, 0), WHITE_KING)
        self.assertEqual(position.king_square(WHITE), (7, 0))


class TestSideAndCastling(unittest.TestCase):
    def test_side_parsing(self):
        self.assertEqual(parse_fen(fixtures.BASE).side, WHITE)
        self.assertEqual(parse_fen(fixtures.BASE_SIDE_BLACK).side, BLACK)

    def test_castling_all_four_rights(self):
        self.assertEqual(parse_fen(fixtures.START).castling, CASTLE_ALL)

    def test_castling_none(self):
        self.assertEqual(parse_fen(fixtures.BASE).castling, CASTLE_NONE)

    def test_castling_subset(self):
        expected = CASTLE_WHITE_KINGSIDE | CASTLE_BLACK_KINGSIDE
        self.assertEqual(parse_fen(fixtures.KINGSIDE_CASTLE_ONLY).castling, expected)

    def test_castling_serializes_in_canonical_order(self):
        """即使输入的易位权字符顺序不规范，输出也统一为 KQkq 顺序。"""
        shuffled = "r3k2r/8/8/8/8/8/8/R3K2R w qkKQ - 0 1"
        self.assertEqual(
            to_fen(parse_fen(shuffled)),
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
        )

    def test_us_and_them_follow_side(self):
        white_to_move = parse_fen(fixtures.BASE)
        self.assertEqual((white_to_move.us(), white_to_move.them()), (WHITE, BLACK))
        black_to_move = parse_fen(fixtures.BASE_SIDE_BLACK)
        self.assertEqual((black_to_move.us(), black_to_move.them()), (BLACK, WHITE))


class TestEnPassant(unittest.TestCase):
    def test_ep_square_for_white_to_move(self):
        # f6 -> row 2, col 5
        self.assertEqual(parse_fen(fixtures.WHITE_EP_AVAILABLE).ep_square, (2, 5))

    def test_ep_square_for_black_to_move(self):
        # e3 -> row 5, col 4
        self.assertEqual(parse_fen(fixtures.BLACK_EP_AVAILABLE).ep_square, (5, 4))

    def test_no_ep_square(self):
        self.assertIsNone(parse_fen(fixtures.START).ep_square)

    def test_ep_square_serialization(self):
        self.assertIn(" f6 ", to_fen(parse_fen(fixtures.WHITE_EP_AVAILABLE)))
        self.assertIn(" e3 ", to_fen(parse_fen(fixtures.BLACK_EP_AVAILABLE)))
        self.assertIn(" - ", to_fen(parse_fen(fixtures.START)))


class TestCounters(unittest.TestCase):
    def test_counter_has_room_to_increment_and_serialize(self):
        limit = min(4300, getattr(sys, "get_int_max_str_digits", lambda: 0)() or 4300)
        base = "7k/8/8/8/8/8/8/K7 b - - "
        large = "9" * limit
        for counters in (large + " 1", "0 " + large):
            with self.assertRaisesRegex(FenError, "过长"):
                parse_fen(base + counters)
        pos = parse_fen(base + large[1:] + " " + large[1:])
        pos.make_move(generate_legal_moves(pos)[0])
        self.assertEqual(to_fen(pos).split()[-2:], ["1" + "0" * (limit - 1)] * 2)

    def test_counters_are_parsed(self):
        position = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        self.assertEqual(position.halfmove, 0)
        self.assertEqual(position.fullmove, 3)

    def test_five_field_fen_defaults_fullmove(self):
        position = parse_fen("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 7")
        self.assertEqual(position.halfmove, 7)
        self.assertEqual(position.fullmove, 1)


class TestInvalidFen(unittest.TestCase):
    """每条形如 (非法 FEN, 报错信息中应出现的关键词)。"""

    CASES = (
        ("7k/44/8/8/8/8/8/K7 w - - 0 1", "连续数字"),
        ("", "为空"),
        ("   ", "为空"),
        ("8/8/8/8/8/8/8/8 w -", "4 到 6 段"),                          # 只有 3 段
        (fixtures.START + " extra", "4 到 6 段"),                        # 7 段
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP w KQkq - 0 1", "8 行"),     # 只有 7 行
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR/8 w KQkq - 0 1", "8 行"),
        ("rnbqkbn/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "7 格"),
        ("rnbqkbnrr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "8 格"),
        ("9/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "非法字符"),   # 数字 9
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPP0PPP/RNBQKBNR w KQkq - 0 1", "非法字符"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNX w KQkq - 0 1", "非法字符"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR x KQkq - 0 1", "'w' 或 'b'"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w XQkq - 0 1", "非法字符"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KK - 0 1", "重复"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e9 0 1", "格名"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq zz 0 1", "格名"),
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e 0 1", "格名"),
        # 白方走子时过路兵目标格必须在第 6 横线，e3 属第 3 横线
        ("rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq e3 0 1", "矛盾"),
        # 黑方走子时必须在第 3 横线，e6 属第 6 横线
        ("rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e6 0 1", "矛盾"),
        ("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - x 1", "非负整数"),
        ("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - -1 1", "非负整数"),
        ("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 x", "非负整数"),
        ("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 0", ">= 1"),
        # 阿拉伯-印度数字 ٠：isdigit() 为真但不是 ASCII，必须被拒
        ("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - ٠ 1", "非负整数"),
    )

    def test_invalid_fens_raise_fen_error(self):
        for fen, keyword in self.CASES:
            with self.subTest(fen=fen):
                with self.assertRaises(FenError) as ctx:
                    parse_fen(fen)
                self.assertIn(keyword, str(ctx.exception))

    def test_fen_error_is_a_value_error(self):
        with self.assertRaises(ValueError):
            parse_fen("")

    def test_non_string_input_raises(self):
        for bad in (None, 123, [START_FEN]):
            with self.subTest(bad=repr(bad)):
                with self.assertRaises(FenError):
                    parse_fen(bad)


class TestKingInvariant(unittest.TestCase):
    """「每方恰好一个王」由 Position 构造时校验，从 FEN 入口表现为 PositionError。"""

    def test_missing_black_king(self):
        with self.assertRaises(PositionError) as ctx:
            parse_fen("8/8/8/8/8/8/8/K7 w - - 0 1")
        message = str(ctx.exception)
        self.assertIn("黑", message)
        self.assertIn("缺少王", message)

    def test_missing_white_king(self):
        with self.assertRaises(PositionError) as ctx:
            parse_fen("7k/8/8/8/8/8/8/8 w - - 0 1")
        self.assertIn("白", str(ctx.exception))

    def test_two_white_kings(self):
        with self.assertRaises(PositionError) as ctx:
            parse_fen("7k/8/8/8/8/8/8/KK6 w - - 0 1")
        self.assertIn("两个王", str(ctx.exception))

    def test_two_black_kings(self):
        with self.assertRaises(PositionError):
            parse_fen("kk6/8/8/8/8/8/8/K7 w - - 0 1")

    def test_position_error_is_a_value_error(self):
        with self.assertRaises(ValueError):
            parse_fen("8/8/8/8/8/8/8/K7 w - - 0 1")


if __name__ == "__main__":
    unittest.main()
