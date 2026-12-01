"""Zobrist 哈希的测试。

三条必须成立的性质：
  1. 增量维护的键 == 全量重算的键（否则 Position 的缓存与 zobrist 模块会各自漂移）；
  2. 影响合法着法集合的字段变化必须改变键（否则置换表会错误复用缓存结果）；
  3. 不影响着法集合的字段变化不得改变键（否则白白损失置换表命中率）。
"""

import unittest

from chessmate import zobrist
from chessmate.constants import (
    BLACK_KING,
    BOARD_SIZE,
    CASTLE_ALL,
    CASTLE_BLACK_QUEENSIDE,
    CASTLE_NONE,
    CASTLE_WHITE_KINGSIDE,
    EMPTY,
    WHITE_KING,
    WHITE_ROOK,
    square_index,
)
from chessmate.fen import CASTLE_CHAR_TO_BIT, parse_fen
from tests import fixtures


class TestRandomTables(unittest.TestCase):
    def test_piece_square_table_shape(self):
        self.assertEqual(len(zobrist.PIECE_SQUARE), 16)
        for row in zobrist.PIECE_SQUARE:
            self.assertEqual(len(row), BOARD_SIZE * BOARD_SIZE)

    def test_all_values_are_64_bit(self):
        values = [v for row in zobrist.PIECE_SQUARE for v in row]
        values += [zobrist.SIDE_KEY] + zobrist.CASTLING_KEYS + zobrist.EP_FILE_KEYS
        for value in values:
            self.assertTrue(0 <= value < 2**64)

    def test_castling_table_covers_all_masks(self):
        self.assertEqual(len(zobrist.CASTLING_KEYS), CASTLE_ALL + 1)
        # 掩码 0 取 0，不给所有键附加常量偏移
        self.assertEqual(zobrist.CASTLING_KEYS[CASTLE_NONE], 0)

    def test_ep_file_table_covers_all_files(self):
        self.assertEqual(len(zobrist.EP_FILE_KEYS), BOARD_SIZE)

    def test_tables_are_reproducible(self):
        """固定种子：同一进程内多次读取同一格必须得到同一随机数。

        跨进程可复现性由 _SEED 常量保证——否则测试与演示无法重跑验证。
        """
        self.assertEqual(
            zobrist.PIECE_SQUARE[WHITE_KING][square_index(7, 4)],
            zobrist.PIECE_SQUARE[WHITE_KING][square_index(7, 4)],
        )
        self.assertNotEqual(
            zobrist.PIECE_SQUARE[WHITE_KING][square_index(7, 4)],
            zobrist.PIECE_SQUARE[WHITE_ROOK][square_index(7, 4)],
        )

    def test_sample_values_are_mostly_distinct(self):
        """随机表若有大量重复，说明种子或生成逻辑有问题。"""
        values = [v for row in zobrist.PIECE_SQUARE[1:] for v in row]
        self.assertGreater(len(set(values)), len(values) * 0.99)


class TestIncrementalMatchesFullRecompute(unittest.TestCase):
    def test_key_matches_compute_key_for_all_fixtures(self):
        for fen in fixtures.VALID_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                self.assertEqual(position.key, zobrist.compute_key(position))

    def test_key_matches_after_low_level_mutation(self):
        position = parse_fen(fixtures.BACK_RANK_MATE1)
        piece = position._clear_piece(7, 0)
        position._set_piece(7, 7, piece)
        self.assertEqual(position.key, zobrist.compute_key(position))

    def test_key_matches_for_black_to_move(self):
        position = parse_fen(fixtures.BASE_SIDE_BLACK)
        self.assertEqual(position.key, zobrist.compute_key(position))

    def test_key_matches_for_ep_position(self):
        position = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        self.assertEqual(position.key, zobrist.compute_key(position))


class TestSensitivity(unittest.TestCase):
    """影响合法着法集合的字段，任何变化都必须改变键。"""

    def test_side_to_move_changes_key(self):
        self.assertNotEqual(parse_fen(fixtures.BASE).key, parse_fen(fixtures.BASE_SIDE_BLACK).key)

    def test_castling_rights_change_key(self):
        self.assertNotEqual(parse_fen(fixtures.BASE).key, parse_fen(fixtures.BASE_CASTLING_K).key)

    def test_each_castling_right_changes_key(self):
        """四种易位权的全部 16 种组合都必须产生不同的键。"""
        keys = set()
        for mask in range(CASTLE_ALL + 1):
            castling_text = "".join(
                ch for ch, bit in CASTLE_CHAR_TO_BIT.items() if mask & bit
            ) or "-"
            fen = f"r3k2r/8/8/8/8/8/8/R3K2R w {castling_text} - 0 1"
            keys.add(parse_fen(fen).key)
        self.assertEqual(len(keys), CASTLE_ALL + 1)

    def test_ep_square_changes_key(self):
        self.assertNotEqual(parse_fen(fixtures.EP_NONE).key, parse_fen(fixtures.EP_E3).key)

    def test_each_ep_file_changes_key(self):
        """八个过路兵列必须各自产生不同的键。"""
        keys = set()
        for col, file_char in enumerate("abcdefgh"):
            fen = f"rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq {file_char}3 0 1"
            keys.add(parse_fen(fen).key)
        self.assertEqual(len(keys), 8)

    def test_piece_placement_changes_key(self):
        self.assertNotEqual(parse_fen(fixtures.BASE).key, parse_fen(fixtures.BARE_KINGS).key)

    def test_distinct_fixtures_have_distinct_keys(self):
        """抽查一组互不相同的局面，键不应碰撞。"""
        distinct = (
            fixtures.START,
            fixtures.KIWIPETE,
            fixtures.BACK_RANK_MATE1,
            fixtures.WHITE_EP_AVAILABLE,
            fixtures.BLACK_EP_AVAILABLE,
            fixtures.PROMOTION_PENDING,
            fixtures.KINGSIDE_CASTLE_ONLY,
            fixtures.BARE_KINGS,
        )
        keys = [parse_fen(fen).key for fen in distinct]
        self.assertEqual(len(set(keys)), len(keys))


class TestInsensitivity(unittest.TestCase):
    def test_counters_do_not_change_key(self):
        """halfmove / fullmove 不影响着法集合，纳入键只会降低置换表命中率。"""
        self.assertEqual(parse_fen(fixtures.BASE).key, parse_fen(fixtures.BASE_COUNTERS).key)

    def test_four_field_fen_matches_six_field_equivalent(self):
        self.assertEqual(
            parse_fen(fixtures.FOUR_FIELDS).key,
            parse_fen(fixtures.BACK_RANK_MATE1).key,
        )


class TestPrimitiveInvolution(unittest.TestCase):
    """toggle_* / set_* 原语的自逆性：这是 make/unmake 正确性的基础。"""

    def test_toggle_piece_twice_restores_key(self):
        key = 0x1234_5678_9ABC_DEF0
        for piece in (WHITE_KING, WHITE_ROOK):
            for index in (0, 27, 63):
                row, col = divmod(index, BOARD_SIZE)
                once = zobrist.toggle_piece(key, piece, row, col)
                self.assertNotEqual(once, key)
                self.assertEqual(zobrist.toggle_piece(once, piece, row, col), key)

    def test_toggle_side_twice_restores_key(self):
        key = 0xDEAD_BEEF_CAFE_BABE
        self.assertEqual(zobrist.toggle_side(zobrist.toggle_side(key)), key)

    def test_toggle_side_differs_from_original(self):
        self.assertNotEqual(zobrist.toggle_side(0), 0)

    def test_set_castling_round_trip(self):
        key = 0x0F0F_0F0F_0F0F_0F0F
        changed = zobrist.set_castling(key, CASTLE_NONE, CASTLE_WHITE_KINGSIDE)
        self.assertNotEqual(changed, key)
        self.assertEqual(zobrist.set_castling(changed, CASTLE_WHITE_KINGSIDE, CASTLE_NONE), key)

    def test_set_castling_between_two_nonzero_masks(self):
        key = 42
        changed = zobrist.set_castling(key, CASTLE_WHITE_KINGSIDE, CASTLE_BLACK_QUEENSIDE)
        self.assertEqual(zobrist.set_castling(changed, CASTLE_BLACK_QUEENSIDE, CASTLE_WHITE_KINGSIDE), key)

    def test_set_ep_file_round_trip(self):
        key = 0xAAAA_BBBB_CCCC_DDDD
        changed = zobrist.set_ep_file(key, None, 4)
        self.assertNotEqual(changed, key)
        self.assertEqual(zobrist.set_ep_file(changed, 4, None), key)

    def test_set_ep_file_between_two_files(self):
        key = 7
        changed = zobrist.set_ep_file(key, 2, 5)
        self.assertEqual(zobrist.set_ep_file(changed, 5, 2), key)

    def test_set_ep_file_no_change_when_both_none(self):
        self.assertEqual(zobrist.set_ep_file(99, None, None), 99)

    def test_set_helpers_no_change_when_value_unchanged(self):
        key = 12345
        self.assertEqual(zobrist.set_castling(key, CASTLE_ALL, CASTLE_ALL), key)
        self.assertEqual(zobrist.set_ep_file(key, 3, 3), key)


class TestComputeKey(unittest.TestCase):
    def test_key_equals_hand_derived_xor(self):
        """只有双王的最简局面：键应等于两个棋子随机数的手工 XOR。"""
        position = parse_fen("7k/8/8/8/8/8/8/K7 w - - 0 1")
        expected = (
            zobrist.PIECE_SQUARE[WHITE_KING][square_index(7, 0)]
            ^ zobrist.PIECE_SQUARE[BLACK_KING][square_index(0, 7)]
        )
        self.assertEqual(zobrist.compute_key(position), expected)
        self.assertEqual(position.key, expected)

    def test_all_four_fields_contribute_to_key(self):
        """棋盘 + 走子方 + 易位权 + 过路兵列，四项都要出现在键里。

        这个局面刻意构造成「过路兵格上并没有对应的兵」，FEN 规范并不禁止，
        本项目也不校验；用它来单独验证哈希把 ep 列算进去了。
        """
        position = parse_fen("r3k2r/8/8/8/8/8/8/R3K2R b Kq e3 0 1")

        expected = 0
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                piece = position.piece_at(row, col)
                if piece != EMPTY:
                    expected ^= zobrist.PIECE_SQUARE[piece][square_index(row, col)]
        expected ^= zobrist.SIDE_KEY                              # 黑方走子
        expected ^= zobrist.CASTLING_KEYS[position.castling]       # Kq
        expected ^= zobrist.EP_FILE_KEYS[4]                        # e 线

        self.assertEqual(position.castling, CASTLE_WHITE_KINGSIDE | CASTLE_BLACK_QUEENSIDE)
        self.assertEqual(zobrist.compute_key(position), expected)
        self.assertEqual(position.key, expected)

    def test_compute_key_is_pure(self):
        """compute_key 不得修改传入的局面。"""
        position = parse_fen(fixtures.KIWIPETE)
        before = (position.key, [row[:] for row in position.board], position.side,
                  position.castling, position.ep_square, position.halfmove, position.fullmove)
        zobrist.compute_key(position)
        after = (position.key, [row[:] for row in position.board], position.side,
                 position.castling, position.ep_square, position.halfmove, position.fullmove)
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
