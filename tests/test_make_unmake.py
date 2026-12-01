"""make_move / unmake_move 的测试。

这对函数是整个搜索的性能与正确性支点：mate-in-3 的搜索树会调用它们数百万次，
一次还原不彻底就会让置换表把不同局面当成同一个，输出错误答案且极难定位。

因此本文件的验收标准比一般单元测试严格一档——不检查「大致还原」，而是逐字段
断言 board / side / castling / ep_square / halfmove / fullmove / Zobrist 键
**七项全部逐位相同**。FEN 字符串比较覆盖前六项，键单独断言。

测试分两类：
  1. 全夹具遍历：对每个局面的每个伪合法着法都做 make→unmake 往返。
  2. 语义定点：易位权丧失、过路兵格的产生与消失、半步/全步计数、升变还原、
     易位时车的搬移、吃掉王后仍能还原。
"""

import unittest

from chessmate import constants as C
from chessmate.fen import parse_fen, to_fen
from chessmate.move import Move
from chessmate.movegen import generate_pseudo_legal_moves
from chessmate.position import UndoInfo
from chessmate.rules import FULL_RULES
from tests import fixtures


class TestRoundTrip(unittest.TestCase):
    def test_every_move_round_trips_exactly(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            moves = generate_pseudo_legal_moves(pos, FULL_RULES)
            self.assertTrue(moves, fen)
            for move in moves:
                before_fen = to_fen(pos)
                before_key = pos.key
                undo = pos.make_move(move)
                pos.unmake_move(undo)
                with self.subTest(fen=fen, move=move.to_uci()):
                    self.assertEqual(to_fen(pos), before_fen)
                    self.assertEqual(pos.key, before_key)

    def test_king_cache_is_restored(self):
        """_king 缓存由 _set_piece/_clear_piece 维护，往返后必须指向同一坐标。"""
        pos = parse_fen(fixtures.KIWIPETE)
        before = (pos.king_square(C.WHITE), pos.king_square(C.BLACK))
        for move in generate_pseudo_legal_moves(pos):
            undo = pos.make_move(move)
            pos.unmake_move(undo)
            self.assertEqual((pos.king_square(C.WHITE), pos.king_square(C.BLACK)), before)

    def test_undo_snapshots_are_independent(self):
        """make 返回的 UndoInfo 是独立快照，不会被后续操作改写。"""
        pos = parse_fen(fixtures.START)
        first = pos.make_move(Move.from_uci("e2e4"))
        second = pos.make_move(Move.from_uci("e7e5"))
        pos.unmake_move(second)
        pos.unmake_move(first)
        self.assertEqual(to_fen(pos), fixtures.START)
        self.assertEqual(first.prev_key, parse_fen(fixtures.START).key)

    def test_deep_sequence_round_trip(self):
        """连续走 6 手再逆序撤销，必须回到起始局面（含 Zobrist 键）。"""
        pos = parse_fen(fixtures.START)
        script = ["e2e4", "e7e5", "g1f3", "b8c6", "f1b5", "g8f6"]
        undos = []
        for uci in script:
            move = Move.from_uci(uci)
            self.assertIn(move, generate_pseudo_legal_moves(pos), uci)
            undos.append(pos.make_move(move))
        self.assertEqual(to_fen(pos),
                         "r1bqkb1r/pppp1ppp/2n2n2/1B2p3/4P3/5N2/PPPP1PPP/RNBQK2R w KQkq - 4 4")
        for undo in reversed(undos):
            pos.unmake_move(undo)
        self.assertEqual(to_fen(pos), fixtures.START)
        self.assertEqual(pos.key, parse_fen(fixtures.START).key)


class TestUndoInfo(unittest.TestCase):
    def test_prev_key_is_the_key_before_the_move(self):
        pos = parse_fen(fixtures.START)
        before = pos.key
        undo = pos.make_move(Move.from_uci("e2e4"))
        self.assertEqual(undo.prev_key, before)
        self.assertNotEqual(pos.key, before)
        pos.unmake_move(undo)

    def test_captured_piece_and_square_recorded(self):
        pos = parse_fen(fixtures.CASTLING_BOTH_SIDES)
        undo = pos.make_move(Move.from_uci("a1a8"))
        self.assertEqual(undo.captured_piece, C.BLACK_ROOK)
        self.assertEqual(undo.captured_square, (0, 0))       # 就是落点
        pos.unmake_move(undo)

    def test_quiet_move_records_no_capture(self):
        pos = parse_fen(fixtures.START)
        undo = pos.make_move(Move.from_uci("e2e4"))
        self.assertEqual(undo.captured_piece, C.EMPTY)
        self.assertIsNone(undo.captured_square)
        pos.unmake_move(undo)

    def test_en_passant_captured_square_is_not_the_destination(self):
        """吃过路兵的被吃子不在落点上，这一项只能由 make 时记录。"""
        pos = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        undo = pos.make_move(Move(3, 4, 2, 5, is_en_passant=True))     # e5xf6
        self.assertEqual(undo.move.to_square, (2, 5))
        self.assertEqual(undo.captured_square, (3, 5))                 # f5
        self.assertEqual(undo.captured_piece, C.BLACK_PAWN)
        pos.unmake_move(undo)

    def test_undo_is_a_named_tuple_with_stable_field_order(self):
        pos = parse_fen(fixtures.START)
        undo = pos.make_move(Move.from_uci("e2e4"))
        self.assertIsInstance(undo, UndoInfo)
        self.assertEqual(undo._fields, (
            "move", "captured_piece", "captured_square", "prev_castling",
            "prev_ep_square", "prev_halfmove", "prev_fullmove", "prev_key",
        ))
        pos.unmake_move(undo)


class TestSideAndCounters(unittest.TestCase):
    def test_side_flips_on_make_and_back_on_unmake(self):
        pos = parse_fen(fixtures.START)
        self.assertEqual(pos.side, C.WHITE)
        undo = pos.make_move(Move.from_uci("e2e4"))
        self.assertEqual(pos.side, C.BLACK)
        pos.unmake_move(undo)
        self.assertEqual(pos.side, C.WHITE)

    def test_fullmove_increments_only_after_black(self):
        pos = parse_fen(fixtures.START)
        first = pos.make_move(Move.from_uci("e2e4"))
        self.assertEqual(pos.fullmove, 1)
        second = pos.make_move(Move.from_uci("e7e5"))
        self.assertEqual(pos.fullmove, 2)
        pos.unmake_move(second)
        self.assertEqual(pos.fullmove, 1)
        pos.unmake_move(first)
        self.assertEqual(pos.fullmove, 1)

    def test_halfmove_resets_on_pawn_move_and_capture(self):
        pos = parse_fen("4k3/8/8/8/8/8/8/R3K3 w - - 5 20")
        undo = pos.make_move(Move.from_uci("a1a2"))       # 非兵、非吃子
        self.assertEqual(pos.halfmove, 6)
        pos.unmake_move(undo)

        pos = parse_fen("4k3/8/8/8/8/8/4P3/4K3 w - - 5 20")
        undo = pos.make_move(Move.from_uci("e2e4"))       # 兵着法
        self.assertEqual(pos.halfmove, 0)
        pos.unmake_move(undo)

        pos = parse_fen(fixtures.CASTLING_BOTH_SIDES.replace("0 1", "7 3"))
        undo = pos.make_move(Move.from_uci("a1a8"))       # 吃子
        self.assertEqual(pos.halfmove, 0)
        self.assertEqual(pos.fullmove, 3)
        pos.unmake_move(undo)


class TestEnPassantState(unittest.TestCase):
    def test_double_push_sets_the_ep_square(self):
        pos = parse_fen(fixtures.START)
        undo = pos.make_move(Move.from_uci("e2e4"))
        self.assertEqual(pos.ep_square, (5, 4))           # e3
        self.assertEqual(to_fen(pos).split()[3], "e3")
        pos.unmake_move(undo)
        self.assertIsNone(pos.ep_square)

    def test_single_push_does_not_set_the_ep_square(self):
        pos = parse_fen(fixtures.START)
        undo = pos.make_move(Move.from_uci("e2e3"))
        self.assertIsNone(pos.ep_square)
        pos.unmake_move(undo)

    def test_quiet_non_pawn_move_clears_the_ep_square(self):
        pos = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        self.assertEqual(pos.ep_square, (2, 5))
        undo = pos.make_move(Move.from_uci("g1f3"))
        self.assertIsNone(pos.ep_square)
        pos.unmake_move(undo)
        self.assertEqual(pos.ep_square, (2, 5))

    def test_ep_square_is_part_of_the_key(self):
        """同样棋盘、只有 ep 字段不同 -> 键必须不同，否则置换表会混用两者。"""
        with_ep = parse_fen(fixtures.EP_E3)
        without = parse_fen(fixtures.EP_NONE)
        self.assertEqual(with_ep.board, without.board)
        self.assertNotEqual(with_ep.key, without.key)

    def test_executing_en_passant_removes_the_right_pawn(self):
        pos = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        undo = pos.make_move(Move(3, 4, 2, 5, is_en_passant=True))     # e5xf6
        try:
            self.assertEqual(pos.board[2][5], C.WHITE_PAWN)   # f6 上是白兵
            self.assertEqual(pos.board[3][4], C.EMPTY)        # e5 已空
            self.assertEqual(pos.board[3][5], C.EMPTY)        # f5 的黑兵被吃掉
            self.assertEqual(pos.board[3][3], C.BLACK_PAWN)   # d5 的黑兵不受影响
        finally:
            pos.unmake_move(undo)
        self.assertEqual(to_fen(pos), fixtures.WHITE_EP_AVAILABLE)


class TestCastlingRights(unittest.TestCase):
    def test_king_move_loses_both_rights_of_that_side(self):
        pos = parse_fen(fixtures.KINGSIDE_CASTLE_ONLY)     # 易位权 Kk
        undo = pos.make_move(Move.from_uci("e1e2"))
        self.assertEqual(pos.castling, C.CASTLE_BLACK_KINGSIDE)
        self.assertEqual(to_fen(pos).split()[2], "k")
        pos.unmake_move(undo)
        self.assertEqual(pos.castling, C.CASTLE_WHITE_KINGSIDE | C.CASTLE_BLACK_KINGSIDE)

    def test_rook_move_loses_only_its_own_right(self):
        pos = parse_fen(fixtures.CASTLING_BOTH_SIDES)
        undo = pos.make_move(Move.from_uci("h1h2"))        # 王翼车离开 h1
        self.assertEqual(pos.castling,
                         C.CASTLE_WHITE_QUEENSIDE | C.CASTLE_BLACK_KINGSIDE | C.CASTLE_BLACK_QUEENSIDE)
        self.assertEqual(to_fen(pos).split()[2], "Qkq")
        pos.unmake_move(undo)
        self.assertEqual(to_fen(pos).split()[2], "KQkq")

        undo = pos.make_move(Move.from_uci("a1a2"))        # 后翼车离开 a1
        self.assertEqual(pos.castling,
                         C.CASTLE_WHITE_KINGSIDE | C.CASTLE_BLACK_KINGSIDE | C.CASTLE_BLACK_QUEENSIDE)
        self.assertEqual(to_fen(pos).split()[2], "Kkq")
        pos.unmake_move(undo)
        self.assertEqual(to_fen(pos).split()[2], "KQkq")

    def test_capturing_a_rook_loses_the_owners_right(self):
        pos = parse_fen(fixtures.CASTLING_BOTH_SIDES)
        undo = pos.make_move(Move.from_uci("a1a8"))        # 白车吃掉 a8 黑车
        self.assertEqual(pos.castling, C.CASTLE_WHITE_KINGSIDE | C.CASTLE_BLACK_KINGSIDE)
        self.assertEqual(to_fen(pos).split()[2], "Kk")
        pos.unmake_move(undo)

    def test_unrelated_move_preserves_all_rights(self):
        pos = parse_fen(fixtures.KIWIPETE)
        undo = pos.make_move(Move.from_uci("c3b1"))       # 马的安静着法
        self.assertEqual(pos.castling, C.CASTLE_ALL)
        pos.unmake_move(undo)
        self.assertEqual(to_fen(pos), fixtures.KIWIPETE)

    def test_rights_are_part_of_the_key(self):
        self.assertNotEqual(parse_fen(fixtures.BASE).key,
                            parse_fen(fixtures.BASE_CASTLING_K).key)


class TestCastlingExecution(unittest.TestCase):
    """易位着法的*生成*推迟到 Stage 6，但 make/unmake 必须现在就能正确执行它。

    这样 Stage 6 只需补一个着法生成分支，无需再改动状态机。
    """

    def setUp(self):
        self.white = parse_fen(fixtures.CASTLING_BOTH_SIDES)
        self.black = parse_fen(fixtures.CASTLING_BOTH_SIDES.replace(" w ", " b "))

    def test_white_kingside(self):
        undo = self.white.make_move(
            Move(7, 4, 7, 6, castling=C.CASTLE_WHITE_KINGSIDE))
        self.assertEqual(to_fen(self.white), "r3k2r/8/8/8/8/8/8/R4RK1 b kq - 1 1")
        self.white.unmake_move(undo)
        self.assertEqual(to_fen(self.white), fixtures.CASTLING_BOTH_SIDES)

    def test_white_queenside(self):
        undo = self.white.make_move(
            Move(7, 4, 7, 2, castling=C.CASTLE_WHITE_QUEENSIDE))
        self.assertEqual(to_fen(self.white), "r3k2r/8/8/8/8/8/8/2KR3R b kq - 1 1")
        self.white.unmake_move(undo)
        self.assertEqual(to_fen(self.white), fixtures.CASTLING_BOTH_SIDES)

    def test_black_kingside(self):
        undo = self.black.make_move(
            Move(0, 4, 0, 6, castling=C.CASTLE_BLACK_KINGSIDE))
        self.assertEqual(to_fen(self.black), "r4rk1/8/8/8/8/8/8/R3K2R w KQ - 1 2")
        self.black.unmake_move(undo)

    def test_black_queenside(self):
        undo = self.black.make_move(
            Move(0, 4, 0, 2, castling=C.CASTLE_BLACK_QUEENSIDE))
        self.assertEqual(to_fen(self.black), "2kr3r/8/8/8/8/8/8/R3K2R w KQ - 1 2")
        self.black.unmake_move(undo)

    def test_castling_clears_both_rights_of_the_mover(self):
        undo = self.white.make_move(
            Move(7, 4, 7, 6, castling=C.CASTLE_WHITE_KINGSIDE))
        self.assertEqual(self.white.castling,
                         C.CASTLE_BLACK_KINGSIDE | C.CASTLE_BLACK_QUEENSIDE)
        self.white.unmake_move(undo)


class TestPromotionExecution(unittest.TestCase):
    def test_promotion_replaces_the_pawn(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        undo = pos.make_move(Move.from_uci("a7a8q"))
        try:
            self.assertEqual(pos.board[0][0], C.WHITE_QUEEN)
            self.assertEqual(pos.board[1][0], C.EMPTY)
        finally:
            pos.unmake_move(undo)
        self.assertEqual(pos.board[0][0], C.EMPTY)
        self.assertEqual(pos.board[1][0], C.WHITE_PAWN)

    def test_underpromotion_restores_a_pawn_not_the_promoted_piece(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        undo = pos.make_move(Move.from_uci("a7a8n"))
        self.assertEqual(pos.board[0][0], C.WHITE_KNIGHT)
        pos.unmake_move(undo)
        self.assertEqual(pos.board[1][0], C.WHITE_PAWN)
        self.assertEqual(pos.board[0][0], C.EMPTY)
        self.assertEqual(to_fen(pos), fixtures.PROMOTION_PENDING)

    def test_black_promotion_restores_a_black_pawn(self):
        pos = parse_fen("4k3/8/8/8/8/8/4p3/7K b - - 0 1")
        undo = pos.make_move(Move.from_uci("e2e1q"))
        self.assertEqual(pos.board[7][4], C.BLACK_QUEEN)
        pos.unmake_move(undo)
        self.assertEqual(pos.board[7][4], C.EMPTY)
        self.assertEqual(pos.board[6][4], C.BLACK_PAWN)


class TestKingCapture(unittest.TestCase):
    """伪合法搜索允许吃掉王，中途局面会短暂违反「每方一个王」的不变式。"""

    def test_capturing_the_king_does_not_raise_and_is_reversible(self):
        pos = parse_fen(fixtures.KING_CAPTURABLE)
        undo = pos.make_move(Move.from_uci("e1e8"))
        try:
            self.assertIsNone(pos.king_square(C.BLACK))
            self.assertEqual(pos.board[0][4], C.WHITE_ROOK)
        finally:
            pos.unmake_move(undo)
        self.assertEqual(pos.king_square(C.BLACK), (0, 4))
        self.assertEqual(to_fen(pos), fixtures.KING_CAPTURABLE)
        self.assertEqual(pos.key, parse_fen(fixtures.KING_CAPTURABLE).key)


if __name__ == "__main__":
    unittest.main()
