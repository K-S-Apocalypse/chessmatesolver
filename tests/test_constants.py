"""棋子编码与棋盘几何常量的测试。

编码方案的关键性质是「黑方 = 白方 + 8」，于是取类型用 & 7、取颜色用 & 8、
换手用 ^ 8。这些位运算一旦被改错，着法生成会全线出错且极难定位，所以单独测。
"""

import unittest

from chessmate import constants as C


class TestPieceEncoding(unittest.TestCase):
    def test_compose_and_decompose(self):
        for side in (C.WHITE, C.BLACK):
            for ptype in (C.PAWN, C.KNIGHT, C.BISHOP, C.ROOK, C.QUEEN, C.KING):
                piece = C.make_piece(side, ptype)
                self.assertEqual(C.piece_type(piece), ptype)
                self.assertEqual(C.side_of(piece), side)

    def test_known_values(self):
        self.assertEqual(C.WHITE_PAWN, 1)
        self.assertEqual(C.WHITE_KING, 6)
        self.assertEqual(C.BLACK_PAWN, 9)
        self.assertEqual(C.BLACK_KING, 14)
        self.assertEqual(C.BLACK_QUEEN, C.WHITE_QUEEN + C.BLACK)

    def test_side_predicates(self):
        self.assertFalse(C.is_white_piece(C.EMPTY))
        self.assertFalse(C.is_black_piece(C.EMPTY))
        for ptype in (C.PAWN, C.KNIGHT, C.BISHOP, C.ROOK, C.QUEEN, C.KING):
            white = C.make_piece(C.WHITE, ptype)
            black = C.make_piece(C.BLACK, ptype)
            self.assertTrue(C.is_white_piece(white))
            self.assertFalse(C.is_black_piece(white))
            self.assertTrue(C.is_black_piece(black))
            self.assertFalse(C.is_white_piece(black))

    def test_opposite_is_involution(self):
        self.assertEqual(C.opposite(C.WHITE), C.BLACK)
        self.assertEqual(C.opposite(C.BLACK), C.WHITE)
        for side in (C.WHITE, C.BLACK):
            self.assertEqual(C.opposite(C.opposite(side)), side)

    def test_is_sliding(self):
        self.assertFalse(C.is_sliding(C.PAWN))
        self.assertFalse(C.is_sliding(C.KNIGHT))
        self.assertFalse(C.is_sliding(C.KING))
        for ptype in (C.BISHOP, C.ROOK, C.QUEEN):
            self.assertTrue(C.is_sliding(ptype))

    def test_promotion_types_exclude_king_and_pawn(self):
        self.assertEqual(C.PROMOTION_TYPES, (C.QUEEN, C.ROOK, C.BISHOP, C.KNIGHT))
        self.assertNotIn(C.KING, C.PROMOTION_TYPES)
        self.assertNotIn(C.PAWN, C.PROMOTION_TYPES)

    def test_promotion_name_mapping_is_inverse(self):
        self.assertEqual(
            C.PROMOTION_NAME_TO_TYPE,
            {v: k for k, v in C.PROMOTION_TYPE_NAMES.items()},
        )
        self.assertEqual(set(C.PROMOTION_TYPE_NAMES.values()), {"q", "r", "b", "n"})
        self.assertEqual(set(C.PROMOTION_NAME_TO_TYPE), {"q", "r", "b", "n"})


class TestBoardGeometry(unittest.TestCase):
    def test_square_name_examples(self):
        self.assertEqual(C.square_name(0, 0), "a8")
        self.assertEqual(C.square_name(0, 7), "h8")
        self.assertEqual(C.square_name(7, 0), "a1")
        self.assertEqual(C.square_name(7, 7), "h1")
        self.assertEqual(C.square_name(4, 4), "e4")

    def test_square_name_round_trip_all_64(self):
        for row in range(C.BOARD_SIZE):
            for col in range(C.BOARD_SIZE):
                name = C.square_name(row, col)
                self.assertEqual(C.parse_square_name(name), (row, col))
                self.assertTrue(C.in_board(row, col))

    def test_parse_square_name_accepts_uppercase_and_spaces(self):
        self.assertEqual(C.parse_square_name("E4"), (4, 4))
        self.assertEqual(C.parse_square_name(" e4 "), (4, 4))

    def test_parse_square_name_rejects_bad_input(self):
        for bad in ("e9", "i4", "e", "e44", "", "4e", "zz"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    C.parse_square_name(bad)

    def test_square_index_round_trip(self):
        for row in range(C.BOARD_SIZE):
            for col in range(C.BOARD_SIZE):
                index = C.square_index(row, col)
                self.assertTrue(0 <= index < 64)
                self.assertEqual(C.square_of_index(index), (row, col))

    def test_in_board_boundaries(self):
        for bad in ((-1, 0), (0, -1), (8, 0), (0, 8), (-1, -1), (8, 8)):
            with self.subTest(bad=bad):
                self.assertFalse(C.in_board(*bad))

    def test_rank_and_file_tables(self):
        self.assertEqual(C.FILES, "abcdefgh")
        self.assertEqual(C.RANKS, "87654321")
        # row 0 必须是第 8 横线，row 7 必须是第 1 横线
        self.assertEqual(C.square_name(0, 4), "e8")
        self.assertEqual(C.square_name(7, 4), "e1")

    def test_pawn_rows_consistent_with_coordinate_convention(self):
        # 白方底线 row 7，兵初始在 row 6，升变在 row 0（向 row 递减方向推进）
        self.assertEqual(C.WHITE_HOME_ROW, 7)
        self.assertEqual(C.WHITE_PAWN_START_ROW, 6)
        self.assertEqual(C.WHITE_PROMOTION_ROW, 0)
        self.assertEqual(C.PAWN_PUSH_DELTA[C.WHITE], -1)
        # 黑方相反
        self.assertEqual(C.BLACK_HOME_ROW, 0)
        self.assertEqual(C.BLACK_PAWN_START_ROW, 1)
        self.assertEqual(C.BLACK_PROMOTION_ROW, 7)
        self.assertEqual(C.PAWN_PUSH_DELTA[C.BLACK], 1)


class TestDirectionTables(unittest.TestCase):
    def _assert_valid_deltas(self, deltas, expected_count):
        self.assertEqual(len(deltas), expected_count)
        self.assertEqual(len(set(deltas)), expected_count, "方向表含重复项")
        for d_row, d_col in deltas:
            self.assertNotEqual((d_row, d_col), (0, 0))
            # 从棋盘中心出发，任何一步都不应越界
            self.assertTrue(C.in_board(3 + d_row, 3 + d_col))
            self.assertTrue(C.in_board(4 + d_row, 4 + d_col))

    def test_delta_tables(self):
        self._assert_valid_deltas(C.KNIGHT_DELTAS, 8)
        self._assert_valid_deltas(C.KING_DELTAS, 8)
        self._assert_valid_deltas(C.BISHOP_DELTAS, 4)
        self._assert_valid_deltas(C.ROOK_DELTAS, 4)
        self._assert_valid_deltas(C.QUEEN_DELTAS, 8)

    def test_queen_is_bishop_plus_rook(self):
        self.assertEqual(set(C.QUEEN_DELTAS), set(C.BISHOP_DELTAS) | set(C.ROOK_DELTAS))

    def test_sliding_deltas_table_matches_individual_tables(self):
        self.assertEqual(C.SLIDING_DELTAS[C.BISHOP], C.BISHOP_DELTAS)
        self.assertEqual(C.SLIDING_DELTAS[C.ROOK], C.ROOK_DELTAS)
        self.assertEqual(C.SLIDING_DELTAS[C.QUEEN], C.QUEEN_DELTAS)
        self.assertNotIn(C.KNIGHT, C.SLIDING_DELTAS)

    def test_knight_deltas_are_two_and_one(self):
        for d_row, d_col in C.KNIGHT_DELTAS:
            self.assertEqual({abs(d_row), abs(d_col)}, {1, 2})


class TestCharacterTables(unittest.TestCase):
    def test_piece_to_char_is_bijection_on_non_empty(self):
        pieces = [p for p in C.PIECE_TO_CHAR if p != C.EMPTY]
        chars = [C.PIECE_TO_CHAR[p] for p in pieces]
        self.assertEqual(len(pieces), 12)
        self.assertEqual(len(set(chars)), 12)
        self.assertEqual(set(chars), set("pnbrqkPNBRQK"))

    def test_char_to_piece_inverts_piece_to_char(self):
        for piece, char in C.PIECE_TO_CHAR.items():
            if piece == C.EMPTY:
                continue
            with self.subTest(char=char):
                self.assertEqual(C.CHAR_TO_PIECE[char], piece)

    def test_char_case_encodes_side(self):
        for ptype in (C.PAWN, C.KNIGHT, C.BISHOP, C.ROOK, C.QUEEN, C.KING):
            white_char = C.PIECE_TO_CHAR[C.make_piece(C.WHITE, ptype)]
            black_char = C.PIECE_TO_CHAR[C.make_piece(C.BLACK, ptype)]
            self.assertEqual(white_char.upper(), white_char)
            self.assertEqual(black_char.lower(), black_char)
            self.assertEqual(white_char.lower(), black_char)

    def test_unicode_table_covers_all_pieces(self):
        for piece in C.PIECE_TO_CHAR:
            if piece == C.EMPTY:
                continue
            with self.subTest(piece=piece):
                self.assertIn(piece, C.PIECE_TO_UNICODE)

    def test_castle_bit_flags_are_distinct(self):
        flags = (
            C.CASTLE_WHITE_KINGSIDE,
            C.CASTLE_WHITE_QUEENSIDE,
            C.CASTLE_BLACK_KINGSIDE,
            C.CASTLE_BLACK_QUEENSIDE,
        )
        self.assertEqual(len(set(flags)), 4)
        combined = C.CASTLE_NONE
        for flag in flags:
            self.assertFalse(combined & flag)
            combined |= flag
        self.assertEqual(combined, C.CASTLE_ALL)


if __name__ == "__main__":
    unittest.main()
