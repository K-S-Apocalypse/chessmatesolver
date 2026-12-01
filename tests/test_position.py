"""Position 状态表示的测试。

核心是验证「什么构成同一个局面」这个设计判断：影响合法着法集合的四项状态
（board / side / castling / ep_square）决定相等性，而 halfmove / fullmove 不决定。
同时验证 __eq__ / __hash__ / Zobrist 键三者相互一致——不一致会让置换表静默出错。
"""

import unittest

from chessmate import zobrist
from chessmate.constants import (
    BLACK,
    BLACK_KING,
    EMPTY,
    WHITE,
    WHITE_KING,
    WHITE_ROOK,
)
from chessmate.fen import START_FEN, parse_fen
from chessmate.position import Position, PositionError
from tests import fixtures


class TestKingLookup(unittest.TestCase):
    def test_start_position_kings(self):
        position = parse_fen(START_FEN)
        self.assertEqual(position.king_square(WHITE), (7, 4))   # e1
        self.assertEqual(position.king_square(BLACK), (0, 4))   # e8

    def test_king_square_defaults_to_side_to_move(self):
        white_to_move = parse_fen(fixtures.BASE)
        self.assertEqual(white_to_move.king_square(), white_to_move.king_square(WHITE))
        black_to_move = parse_fen(fixtures.BASE_SIDE_BLACK)
        self.assertEqual(black_to_move.king_square(), black_to_move.king_square(BLACK))

    def test_king_square_from_fen_layout(self):
        # BACK_RANK_MATE1 = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
        position = parse_fen(fixtures.BACK_RANK_MATE1)
        self.assertEqual(position.king_square(BLACK), (0, 6))   # g8
        self.assertEqual(position.king_square(WHITE), (7, 6))   # g1

    def test_bare_kings_position(self):
        position = parse_fen(fixtures.BARE_KINGS)
        self.assertEqual(position.king_square(WHITE), (7, 0))   # a1
        self.assertEqual(position.king_square(BLACK), (7, 7))   # h1


class TestEqualityAndHashing(unittest.TestCase):
    def test_same_fen_gives_equal_positions(self):
        self.assertEqual(parse_fen(fixtures.START), parse_fen(fixtures.START))

    def test_different_text_same_position_is_equal(self):
        """四段简写与六段完整写法表示同一局面，必须判等。"""
        self.assertEqual(parse_fen(fixtures.FOUR_FIELDS), parse_fen(fixtures.BACK_RANK_MATE1))

    def test_counters_do_not_affect_equality(self):
        """halfmove / fullmove 不影响合法着法集合，故不参与判等。"""
        self.assertEqual(parse_fen(fixtures.BASE), parse_fen(fixtures.BASE_COUNTERS))

    def test_castling_rights_affect_equality(self):
        """棋盘完全相同、仅易位权不同 -> 不同局面（着法集合不同）。"""
        self.assertNotEqual(parse_fen(fixtures.BASE), parse_fen(fixtures.BASE_CASTLING_K))

    def test_side_to_move_affects_equality(self):
        self.assertNotEqual(parse_fen(fixtures.BASE), parse_fen(fixtures.BASE_SIDE_BLACK))

    def test_ep_square_affects_equality(self):
        """棋盘完全相同、仅过路兵格不同 -> 不同局面（着法集合不同）。"""
        self.assertNotEqual(parse_fen(fixtures.EP_NONE), parse_fen(fixtures.EP_E3))

    def test_hash_is_consistent_with_equality(self):
        equal_pairs = (
            (fixtures.BASE, fixtures.BASE_COUNTERS),
            (fixtures.FOUR_FIELDS, fixtures.BACK_RANK_MATE1),
            (fixtures.START, fixtures.START),
        )
        for left, right in equal_pairs:
            with self.subTest(left=left, right=right):
                a, b = parse_fen(left), parse_fen(right)
                self.assertEqual(a, b)
                self.assertEqual(hash(a), hash(b))

    def test_hash_is_deterministic(self):
        """同一局面重复解析必须得到同一哈希。

        跨进程的可复现性由 zobrist 模块的固定种子保证，这是「测试结果可重跑验证」
        的前提。这里刻意不断言 hash(position) 与 position.key 的具体数值关系——
        那取决于 CPython 如何归约 __hash__ 的返回值（能放进 Py_ssize_t 就原样用，
        放不下才退回 int 的模归约），属于实现细节，见 Position.__hash__ 的说明。
        """
        for fen in fixtures.VALID_FENS:
            with self.subTest(fen=fen):
                self.assertEqual(hash(parse_fen(fen)), hash(parse_fen(fen)))
                self.assertEqual(hash(parse_fen(fen)), hash(parse_fen(fen).copy()))

    def test_hash_fits_in_signed_64_bit_range(self):
        for fen in fixtures.VALID_FENS:
            with self.subTest(fen=fen):
                self.assertTrue(-(2**63) <= hash(parse_fen(fen)) < 2**63)

    def test_zobrist_key_is_the_raw_64_bit_value(self):
        position = parse_fen(fixtures.START)
        self.assertEqual(position.key, zobrist.compute_key(position))
        self.assertTrue(0 <= position.key < 2**64)

    def test_usable_as_dict_key(self):
        """置换表以 Position / key 为键，必须可哈希且行为正确。"""
        table = {parse_fen(fixtures.BASE): "value"}
        self.assertEqual(table[parse_fen(fixtures.BASE_COUNTERS)], "value")
        self.assertNotIn(parse_fen(fixtures.BASE_CASTLING_K), table)

    def test_equality_against_other_types(self):
        self.assertNotEqual(parse_fen(fixtures.BASE), fixtures.BASE)
        self.assertNotEqual(parse_fen(fixtures.BASE), None)


class TestCopy(unittest.TestCase):
    def test_copy_is_equal_to_original(self):
        original = parse_fen(fixtures.KIWIPETE)
        self.assertEqual(original.copy(), original)
        self.assertEqual(original.copy().key, original.key)

    def test_copy_board_is_independent(self):
        original = parse_fen(fixtures.BACK_RANK_MATE1)
        duplicate = original.copy()
        duplicate.board[7][0] = EMPTY
        self.assertEqual(original.piece_at(7, 0), WHITE_ROOK)
        self.assertNotEqual(original, duplicate)

    def test_copy_preserves_all_fields(self):
        original = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        duplicate = original.copy()
        for field in ("side", "castling", "ep_square", "halfmove", "fullmove"):
            with self.subTest(field=field):
                self.assertEqual(getattr(duplicate, field), getattr(original, field))
        self.assertEqual(duplicate.king_square(WHITE), original.king_square(WHITE))
        self.assertEqual(duplicate.king_square(BLACK), original.king_square(BLACK))


class TestLowLevelMutators(unittest.TestCase):
    """_set_piece / _clear_piece 是 Stage 3 的 make/unmake 的基础。

    它们必须在改动棋盘的同时增量维护 Zobrist 键与王位置缓存；一旦漏掉任何一项，
    置换表就会静默给出错误结果，且极难定位。所以在此直接验证增量与全量一致。
    """

    def test_move_piece_keeps_key_in_sync_with_full_recompute(self):
        position = parse_fen(fixtures.BACK_RANK_MATE1)
        piece = position._clear_piece(7, 0)     # 取走 a1 的白车
        position._set_piece(7, 7, piece)        # 放到 h1（原本为空）

        self.assertEqual(position.piece_at(7, 0), EMPTY)
        self.assertEqual(position.piece_at(7, 7), WHITE_ROOK)
        self.assertEqual(position.key, zobrist.compute_key(position))

    def test_toggle_piece_back_restores_original_key(self):
        position = parse_fen(fixtures.KIWIPETE)
        original_key = position.key
        piece = position._clear_piece(7, 0)
        self.assertNotEqual(position.key, original_key)
        position._set_piece(7, 0, piece)
        self.assertEqual(position.key, original_key)

    def test_king_cache_follows_king_moves(self):
        position = parse_fen(fixtures.BARE_KINGS)
        king = position._clear_piece(7, 0)      # a1 白王
        position._set_piece(6, 0, king)         # 走到 a2

        self.assertEqual(position.king_square(WHITE), (6, 0))
        self.assertEqual(position.king_square(BLACK), (7, 7))
        self.assertEqual(position.key, zobrist.compute_key(position))

    def test_set_piece_asserts_on_occupied_square(self):
        position = parse_fen(fixtures.BARE_KINGS)
        with self.assertRaises(AssertionError):
            position._set_piece(7, 0, WHITE_ROOK)

    def test_clear_piece_asserts_on_empty_square(self):
        position = parse_fen(fixtures.BARE_KINGS)
        with self.assertRaises(AssertionError):
            position._clear_piece(4, 4)


class TestConstructionValidation(unittest.TestCase):
    def _kings_only_board(self):
        board = [[EMPTY] * 8 for _ in range(8)]
        board[7][0] = WHITE_KING
        board[0][7] = BLACK_KING
        return board

    def test_rejects_non_square_board(self):
        with self.assertRaises(PositionError):
            Position([[EMPTY] * 8 for _ in range(7)])
        with self.assertRaises(PositionError):
            Position([[EMPTY] * 7 for _ in range(8)])

    def test_rejects_invalid_side(self):
        with self.assertRaises(PositionError):
            Position(self._kings_only_board(), side=3)

    def test_accepts_valid_side_values(self):
        for side in (WHITE, BLACK):
            with self.subTest(side=side):
                self.assertEqual(Position(self._kings_only_board(), side=side).side, side)

    def test_castling_is_masked_to_four_bits(self):
        position = Position(self._kings_only_board(), castling=0b1111_1111)
        self.assertEqual(position.castling, 0b1111)


class TestRendering(unittest.TestCase):
    def test_ascii_contains_expected_rows(self):
        text = parse_fen(START_FEN).to_ascii()
        self.assertIn("8 | r n b q k b n r |", text)
        self.assertIn("1 | R N B Q K B N R |", text)
        self.assertIn("4 | . . . . . . . . |", text)
        self.assertIn("走子方: 白方", text)

    def test_ascii_border_width_matches_rows(self):
        lines = parse_fen(fixtures.KIWIPETE).to_ascii().splitlines()
        widths = {len(line) for line in lines[:10]}
        # 上下边框与 8 行棋盘必须等宽（最后两行是文件名与走子方，不参与对齐）
        self.assertEqual(len(widths), 1, f"棋盘各行宽度不一致: {lines[:10]}")

    def test_ascii_file_labels_align_with_pieces(self):
        text = parse_fen(START_FEN).to_ascii()
        lines = text.splitlines()
        first_row = lines[1]
        label_line = lines[10]
        for index, file_char in enumerate("abcdefgh"):
            piece_col = first_row.index("|") + 2 + index * 2
            self.assertEqual(label_line[piece_col], file_char)

    def test_ascii_reports_side_to_move(self):
        self.assertIn("走子方: 黑方", parse_fen(fixtures.BASE_SIDE_BLACK).to_ascii())

    def test_unicode_renders_all_64_cells(self):
        lines = parse_fen(START_FEN).to_unicode().splitlines()
        # 顶边 + 8 行棋盘 + 7 条内部分隔 + 底边 + 文件名 + 走子方 = 19 行
        self.assertEqual(len(lines), 19)
        self.assertIn("♜", lines[1])     # a8 黑车
        self.assertIn("♔", lines[15])    # e1 白王
        self.assertIn("走子方: 白方", lines[18])

    def test_unicode_reports_side_to_move(self):
        self.assertIn("走子方: 黑方", parse_fen(fixtures.BASE_SIDE_BLACK).to_unicode())

    def test_repr_contains_fen(self):
        self.assertIn(fixtures.START, repr(parse_fen(fixtures.START)))


if __name__ == "__main__":
    unittest.main()
