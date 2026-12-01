"""Move 数据类与 UCI 记谱的测试。"""

import unittest

from chessmate.constants import (
    BISHOP,
    CASTLE_BLACK_KINGSIDE,
    CASTLE_NONE,
    CASTLE_WHITE_KINGSIDE,
    CASTLE_WHITE_QUEENSIDE,
    EMPTY,
    KNIGHT,
    NO_PROMOTION,
    PAWN,
    QUEEN,
    ROOK,
    WHITE_PAWN,
    WHITE_QUEEN,
    parse_square_name,
)
from chessmate.move import Move, move_sort_key


def uci(text):
    return Move.from_uci(text)


class TestDefaults(unittest.TestCase):
    def test_plain_move_defaults(self):
        move = Move(6, 4, 4, 4)
        self.assertEqual(move.promotion, NO_PROMOTION)
        self.assertFalse(move.is_en_passant)
        self.assertEqual(move.castling, CASTLE_NONE)
        self.assertFalse(move.is_castling)
        self.assertFalse(move.is_promotion)

    def test_from_square_and_to_square(self):
        move = uci("e2e4")
        self.assertEqual(move.from_square, parse_square_name("e2"))
        self.assertEqual(move.to_square, parse_square_name("e4"))

    def test_flags_are_set_when_given(self):
        promotion = Move(1, 0, 0, 0, QUEEN)
        self.assertTrue(promotion.is_promotion)
        self.assertFalse(promotion.is_castling)

        castling = Move(7, 4, 7, 6, castling=CASTLE_WHITE_KINGSIDE)
        self.assertTrue(castling.is_castling)
        self.assertFalse(castling.is_promotion)

        en_passant = Move(3, 4, 2, 5, is_en_passant=True)
        self.assertTrue(en_passant.is_en_passant)


class TestToUci(unittest.TestCase):
    CASES = (
        (Move(6, 4, 4, 4), "e2e4"),
        (Move(7, 1, 5, 2), "b1c3"),
        (Move(1, 0, 0, 0, QUEEN), "a7a8q"),
        (Move(1, 0, 0, 0, ROOK), "a7a8r"),
        (Move(1, 0, 0, 0, BISHOP), "a7a8b"),
        (Move(1, 0, 0, 0, KNIGHT), "a7a8n"),
        # 易位表示为王的移动，因此无需特例即可得到标准 UCI
        (Move(7, 4, 7, 6, castling=CASTLE_WHITE_KINGSIDE), "e1g1"),
        (Move(7, 4, 7, 2, castling=CASTLE_WHITE_QUEENSIDE), "e1c1"),
        (Move(0, 4, 0, 6, castling=CASTLE_BLACK_KINGSIDE), "e8g8"),
        # 吃过路兵不影响 UCI 表示：e5 兵吃 d6（被吃的兵其实在 d5）
        (Move(3, 4, 2, 3, is_en_passant=True), "e5d6"),
    )

    def test_to_uci(self):
        for move, expected in self.CASES:
            with self.subTest(expected=expected):
                self.assertEqual(move.to_uci(), expected)

    def test_str_matches_to_uci(self):
        for move, expected in self.CASES:
            with self.subTest(expected=expected):
                self.assertEqual(str(move), expected)


class TestFromUci(unittest.TestCase):
    def test_round_trip(self):
        for text in ("e2e4", "a7a8q", "e1g1", "h7h8n", "d4c5"):
            with self.subTest(text=text):
                self.assertEqual(uci(text).to_uci(), text)

    def test_accepts_uppercase_and_whitespace(self):
        self.assertEqual(uci("  E2E4  "), uci("e2e4"))
        self.assertEqual(uci("A7A8Q"), uci("a7a8q"))

    def test_cannot_infer_en_passant_or_castling(self):
        """这两个标记取决于局面状态，from_uci 无从判断，故一律为默认值。

        实际的着法生成（Stage 2）会自行填充它们；from_uci 只服务于测试与人工输入。
        """
        self.assertFalse(uci("e1g1").is_castling)
        self.assertEqual(uci("e1g1").castling, CASTLE_NONE)
        self.assertFalse(uci("e5d6").is_en_passant)

    def test_invalid_inputs(self):
        # 注意 "e7e8" 本身是合法的四字符 UCI（只是不带升变标记），不在此列
        for bad in ("", "e2", "e2e", "e2e44", "e2e4q x", "e9e4", "i2e4", "e2e9",
                    "e7e8x", "e7e8k", "e7e8p"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    Move.from_uci(bad)


class TestValueSemantics(unittest.TestCase):
    def test_equality_is_structural(self):
        self.assertEqual(Move(6, 4, 4, 4), Move(6, 4, 4, 4))
        self.assertNotEqual(Move(6, 4, 4, 4), Move(6, 4, 4, 5))
        # promotion 参与相等性：升后与升马是两个不同的着法
        self.assertNotEqual(Move(1, 0, 0, 0, QUEEN), Move(1, 0, 0, 0, KNIGHT))

    def test_is_hashable(self):
        self.assertEqual(len({Move(6, 4, 4, 4), Move(6, 4, 4, 4)}), 1)
        self.assertIn(Move(7, 4, 7, 6, castling=CASTLE_WHITE_KINGSIDE),
                      {Move(7, 4, 7, 6, castling=CASTLE_WHITE_KINGSIDE)})

    def test_is_immutable(self):
        move = Move(6, 4, 4, 4)
        with self.assertRaises(AttributeError):
            move.from_row = 0  # type: ignore[misc]

    def test_tuple_unpacking(self):
        from_row, from_col, to_row, to_col, promotion, ep, castling = Move(6, 4, 4, 4)
        self.assertEqual((from_row, from_col, to_row, to_col), (6, 4, 4, 4))
        self.assertEqual(promotion, NO_PROMOTION)
        self.assertFalse(ep)
        self.assertEqual(castling, CASTLE_NONE)


class TestMoveSortKey(unittest.TestCase):
    """排序键只服务于搜索效率（Stage 5 的走法排序），不影响结果正确性。"""

    def test_bigger_capture_sorts_first(self):
        takes_queen = move_sort_key(Move(0, 0, 0, 1), WHITE_QUEEN)
        takes_pawn = move_sort_key(Move(0, 0, 0, 2), WHITE_PAWN)
        quiet = move_sort_key(Move(0, 0, 0, 3), EMPTY)
        self.assertLess(takes_queen, takes_pawn)
        self.assertLess(takes_pawn, quiet)

    def test_quiet_moves_tiebreak_by_uci(self):
        """没有吃子时按 UCI 串稳定排序，保证搜索结果可复现。"""
        first = move_sort_key(Move(6, 0, 5, 0), EMPTY)     # a2a3
        second = move_sort_key(Move(6, 1, 5, 1), EMPTY)    # b2b3
        self.assertLess(first, second)

    def test_sorting_is_independent_of_input_order(self):
        """排序键完全由 (被吃子价值, UCI 串) 决定，与输入顺序无关。

        这一点保证搜索遍历着法的次序可复现——同样的局面每次跑出的主变都相同。
        """
        base = [
            (Move(0, 0, 0, 3), EMPTY),          # a8d8，静着
            (Move(0, 0, 0, 1), WHITE_QUEEN),    # a8b8，吃后
            (Move(0, 0, 0, 2), WHITE_PAWN),     # a8c8，吃兵
            (Move(0, 0, 0, 4), WHITE_PAWN),     # a8e8，吃兵
        ]
        expected = ["a8b8", "a8c8", "a8e8", "a8d8"]
        for rotation in range(len(base)):
            rotated = base[rotation:] + base[:rotation]
            with self.subTest(rotation=rotation):
                ordered = sorted(rotated, key=lambda pair: move_sort_key(*pair))
                self.assertEqual([move.to_uci() for move, _ in ordered], expected)

    def test_sort_key_ignores_piece_colour(self):
        """piece_type 抹掉颜色位，所以吃白后与吃黑后排序相同。"""
        from chessmate.constants import BLACK_QUEEN

        self.assertEqual(move_sort_key(Move(0, 0, 0, 1), WHITE_QUEEN),
                         move_sort_key(Move(0, 0, 0, 1), BLACK_QUEEN))

    def test_pawn_type_constant_is_stable(self):
        self.assertEqual(PAWN, 1)
        self.assertEqual(QUEEN, 5)
        self.assertNotEqual(ROOK, KNIGHT)


if __name__ == "__main__":
    unittest.main()
