"""伪合法着法生成的测试。

着法生成是整个引擎最容易出错、也最难靠肉眼发现的模块：一处分支写漏（例如忘记
双步推要求途经格为空），在多数局面上都看不出异常，只有 perft 这类全量计数才会
暴露。因此这里的策略是两层：

  1. **逐条规则的最小反例**：每个测试只隔离一种兵/马/车/后的行为，用一个专门为
     它构造的局面断言确切的着法集合。
  2. **全夹具的性质断言**：不猜具体数字，而是断言「任何着法都不能吃己方子」
     「起点终点不同格」「生成过程不改动局面」这类必须恒成立的性质。

具体数字层面的全量校验放在 test_perft.py 里做。

注意本模块测的是**伪合法**着法：允许送将、允许吃王。凡是断言了具体数量的用例，
用的都是「不检查是否送将」的口径。
"""

import unittest

from chessmate import constants as C
from chessmate.fen import parse_fen
from chessmate.move import Move
from chessmate.movegen import generate_pseudo_legal_moves, move_by_uci
from chessmate.rules import FULL_RULES, SIMPLE_RULES, STANDARD_RULES
from tests import fixtures

# 起始局面白方的 20 个着法（16 个兵着法 + 4 个马着法），UCI 记谱
START_EXPECTED = {
    "a2a3", "a2a4", "b2b3", "b2b4", "c2c3", "c2c4", "d2d3", "d2d4",
    "e2e3", "e2e4", "f2f3", "f2f4", "g2g3", "g2g4", "h2h3", "h2h4",
    "b1a3", "b1c3", "g1f3", "g1h3",
}


def uci_set(position, rules=STANDARD_RULES):
    """把着法列表压成 UCI 字符串集合，便于用集合相等做整体断言。"""
    return {m.to_uci() for m in generate_pseudo_legal_moves(position, rules)}


def moves_from(position, square, rules=STANDARD_RULES):
    """筛出从某格出发的着法。square 用 (row, col)。"""
    return sorted(
        m.to_uci() for m in generate_pseudo_legal_moves(position, rules)
        if m.from_square == square
    )


class TestStartPosition(unittest.TestCase):
    def setUp(self):
        self.pos = parse_fen(fixtures.START)

    def test_count_is_twenty(self):
        self.assertEqual(len(generate_pseudo_legal_moves(self.pos)), 20)

    def test_exact_uci_set(self):
        self.assertEqual(uci_set(self.pos), START_EXPECTED)

    def test_generation_order_is_deterministic(self):
        """两次生成必须得到完全相同的列表（含顺序）。

        顺序不确定的话，「取第一个满足条件的着法」这类操作就不可复现，回归测试
        的失败也无法稳定重现。
        """
        first = generate_pseudo_legal_moves(self.pos)
        second = generate_pseudo_legal_moves(self.pos)
        self.assertEqual(first, second)

    def test_back_rank_sliding_pieces_cannot_move(self):
        for col in (0, 2, 3, 4, 5, 7):        # a1 c1 d1 e1 f1 h1
            self.assertEqual(moves_from(self.pos, (7, col)), [], C.square_name(7, col))

    def test_knights_can_jump_over_the_pawn_wall(self):
        # b1 马可到 a3 / c3；d2 上是己方兵，不能吃，所以只有两个着法
        self.assertEqual(moves_from(self.pos, (7, 1)), ["b1a3", "b1c3"])
        self.assertEqual(moves_from(self.pos, (7, 6)), ["g1f3", "g1h3"])

    def test_start_position_has_no_castling_until_the_path_is_clear(self):
        self.assertFalse(any(m.is_castling for m in generate_pseudo_legal_moves(self.pos)))

    def test_kiwipete_generates_both_castles(self):
        pos = parse_fen(fixtures.KIWIPETE)
        self.assertEqual(len(generate_pseudo_legal_moves(pos)), 48)
        self.assertIn("e1g1", uci_set(pos))
        self.assertIn("e1c1", uci_set(pos))

    def test_castling_requires_the_matching_right_and_rook(self):
        self.assertEqual(
            {m.to_uci() for m in generate_pseudo_legal_moves(
                parse_fen("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1")) if m.is_castling},
            {"e1g1", "e1c1"},
        )
        self.assertFalse(any(m.is_castling for m in generate_pseudo_legal_moves(
            parse_fen("4k3/8/8/8/8/8/8/R3K2R w - - 0 1"))))
        self.assertFalse(any(m.is_castling for m in generate_pseudo_legal_moves(
            parse_fen("4k3/8/8/8/8/8/8/4K3 w K - 0 1"))))
        self.assertFalse(any(m.is_castling for m in generate_pseudo_legal_moves(
            parse_fen("4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1"), SIMPLE_RULES)))

    def test_black_castling_uses_the_black_rights_and_home_rank(self):
        pos = parse_fen("r3k2r/8/8/8/8/8/8/4K3 b kq - 0 1")
        self.assertEqual(
            {m.to_uci() for m in generate_pseudo_legal_moves(pos) if m.is_castling},
            {"e8g8", "e8c8"},
        )

    def test_castling_is_blocked_by_attacked_origin_transit_or_destination(self):
        attacked = (
            "k3r3/8/8/8/8/8/8/4K2R w K - 0 1",  # e1
            "k4r2/8/8/8/8/8/8/4K2R w K - 0 1",  # f1
            "k5r1/8/8/8/8/8/8/4K2R w K - 0 1",  # g1
        )
        for fen in attacked:
            with self.subTest(fen=fen):
                self.assertFalse(any(m.to_uci() == "e1g1" for m in
                                     generate_pseudo_legal_moves(parse_fen(fen))))
        queenside_transit_attacked = parse_fen(
            "k2r4/8/8/8/8/8/8/R3K3 w Q - 0 1")
        self.assertFalse(any(m.to_uci() == "e1c1" for m in
                             generate_pseudo_legal_moves(queenside_transit_attacked)))


class TestPawnMoves(unittest.TestCase):
    def test_single_and_double_push_from_start_row(self):
        pos = parse_fen(fixtures.START)
        self.assertEqual(moves_from(pos, (6, 4)), ["e2e3", "e2e4"])

    def test_no_double_push_after_leaving_start_row(self):
        pos = parse_fen(fixtures.PAWN_SINGLE_ONLY)          # 白兵 e3
        self.assertEqual(moves_from(pos, (5, 4)), ["e3e4"])

    def test_double_push_requires_both_squares_empty(self):
        pos = parse_fen(fixtures.PAWN_FAR_BLOCKED)           # 白兵 a2，黑兵 a4
        self.assertEqual(moves_from(pos, (6, 0)), ["a2a3"])

    def test_pawn_blocked_immediately_ahead_has_no_moves(self):
        pos = parse_fen(fixtures.PAWN_BLOCKED_AHEAD)         # 白兵 e2 被黑兵 e3 顶住
        self.assertEqual(moves_from(pos, (6, 4)), [])

    def test_pawn_cannot_capture_straight_ahead(self):
        pos = parse_fen(fixtures.PAWN_FULLY_BLOCKED)         # 白兵 e4 正前方是黑兵 e5
        self.assertEqual(moves_from(pos, (4, 4)), [])

    def test_pawn_pushes_and_captures_both_diagonals(self):
        pos = parse_fen(fixtures.PAWN_TWO_CAPTURES)          # 白兵 e4，黑兵 d5 / f5
        self.assertEqual(moves_from(pos, (4, 4)), ["e4d5", "e4e5", "e4f5"])

    def test_black_pawn_moves_downward(self):
        """黑兵向 row 递增方向推进，验证方向表没有写反。"""
        pos = parse_fen("4k3/8/8/8/8/8/4p3/7K b - - 0 1")
        self.assertEqual(moves_from(pos, (6, 4)), ["e2e1q"])   # 到底线升后

    def test_black_double_push_from_start_row(self):
        pos = parse_fen("4k3/4p3/8/8/8/8/8/4K3 b - - 0 1")
        self.assertEqual(moves_from(pos, (1, 4)), ["e7e5", "e7e6"])


class TestPromotion(unittest.TestCase):
    def test_standard_rules_offer_queen_only(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        self.assertEqual(moves_from(pos, (1, 0)), ["a7a8q"])
        self.assertEqual(uci_set(pos), {"a7a8q", "h2g1", "h2g2", "h2g3", "h2h1", "h2h3"})

    def test_full_rules_offer_four_types(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        self.assertEqual(
            moves_from(pos, (1, 0), FULL_RULES),
            ["a7a8b", "a7a8n", "a7a8q", "a7a8r"],
        )

    def test_promotion_field_is_a_piece_type(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        moves = {m.to_uci(): m for m in generate_pseudo_legal_moves(pos, FULL_RULES)}
        self.assertEqual(moves["a7a8q"].promotion, C.QUEEN)
        self.assertEqual(moves["a7a8r"].promotion, C.ROOK)
        self.assertEqual(moves["a7a8b"].promotion, C.BISHOP)
        self.assertEqual(moves["a7a8n"].promotion, C.KNIGHT)
        self.assertFalse(moves["h2g1"].is_promotion)
        self.assertEqual(moves["h2g1"].promotion, C.NO_PROMOTION)

    def test_promotion_on_push_and_on_capture(self):
        pos = parse_fen(fixtures.PROMOTION_WITH_CAPTURE)     # 白兵 b7，黑马 a8
        self.assertEqual(moves_from(pos, (1, 1)), ["b7a8q", "b7b8q"])
        self.assertEqual(
            len(moves_from(pos, (1, 1), FULL_RULES)), 8
        )

    def test_king_never_promotes(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        king_moves = moves_from(pos, (6, 7))                 # 白王 h2
        self.assertEqual(king_moves, ["h2g1", "h2g2", "h2g3", "h2h1", "h2h3"])
        for move in generate_pseudo_legal_moves(pos, FULL_RULES):
            if move.from_square == (6, 7):
                self.assertFalse(move.is_promotion, move.to_uci())


class TestEnPassant(unittest.TestCase):
    def test_recorded_square_produces_the_capture(self):
        pos = parse_fen(fixtures.WHITE_EP_AVAILABLE)         # 白兵 e5，过路兵格 f6
        ep_moves = [m for m in generate_pseudo_legal_moves(pos) if m.is_en_passant]
        self.assertEqual(len(ep_moves), 1)
        self.assertEqual(ep_moves[0], Move(3, 4, 2, 5, C.NO_PROMOTION, is_en_passant=True))
        self.assertEqual(ep_moves[0].to_uci(), "e5f6")

    def test_black_side_en_passant(self):
        pos = parse_fen(fixtures.BLACK_EP_CAPTURE)           # 黑兵 d4，过路兵格 e3
        ep_moves = [m for m in generate_pseudo_legal_moves(pos) if m.is_en_passant]
        self.assertEqual([m.to_uci() for m in ep_moves], ["d4e3"])

    def test_ep_square_without_a_pawn_that_can_use_it_yields_nothing(self):
        """记录了 e3，但黑兵全在第 7 横线——不能凭 ep_square 就凭空造着法。"""
        pos = parse_fen(fixtures.BLACK_EP_AVAILABLE)
        self.assertEqual(pos.ep_square, (5, 4))
        self.assertFalse(any(m.is_en_passant for m in generate_pseudo_legal_moves(pos)))

    def test_simple_rules_disable_en_passant(self):
        pos = parse_fen(fixtures.BLACK_EP_CAPTURE)
        self.assertEqual(uci_set(pos, STANDARD_RULES) - uci_set(pos, SIMPLE_RULES), {"d4e3"})

    def test_en_passant_flag_is_false_for_ordinary_moves(self):
        pos = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        for move in generate_pseudo_legal_moves(pos):
            if move.to_uci() != "e5f6":
                self.assertFalse(move.is_en_passant, move.to_uci())


class TestSlidingAndStepper(unittest.TestCase):
    def test_rook_covers_full_rank_and_file(self):
        pos = parse_fen(fixtures.BACK_RANK_MATE1)            # 白车 a1，第 1 横线只有 g1 白王
        self.assertEqual(
            moves_from(pos, (7, 0)),
            ["a1a2", "a1a3", "a1a4", "a1a5", "a1a6", "a1a7", "a1a8",
             "a1b1", "a1c1", "a1d1", "a1e1", "a1f1"],
        )

    def test_rook_can_capture_the_last_piece_on_its_ray(self):
        pos = parse_fen(fixtures.BACK_RANK_MATE1)
        self.assertIn("a1a8", uci_set(pos))                  # a8 是空格
        pos2 = parse_fen(fixtures.CASTLING_BOTH_SIDES)
        self.assertIn("a1a8", uci_set(pos2))                 # a8 有黑车，可吃

    def test_bishop_is_confined_to_its_colour(self):
        pos = parse_fen("4k3/8/8/8/8/8/8/3BK3 w - - 0 1")    # 白象 d1（黑格）
        bishop_moves = moves_from(pos, (7, 3))
        self.assertEqual(
            bishop_moves,
            ["d1a4", "d1b3", "d1c2", "d1e2", "d1f3", "d1g4", "d1h5"],
        )
        for move in generate_pseudo_legal_moves(pos):
            if move.from_square == (7, 3):
                # 同色格的 (row + col) 奇偶性恒定
                self.assertEqual((move.to_row + move.to_col) % 2, (7 + 3) % 2, move.to_uci())

    def test_queen_combines_rook_and_bishop_moves(self):
        pos = parse_fen("4k3/8/8/8/8/8/8/3QK3 w - - 0 1")    # 白后 d1、白王 e1
        queen_moves = moves_from(pos, (7, 3))
        self.assertEqual(
            queen_moves,
            ["d1a1", "d1a4", "d1b1", "d1b3", "d1c1", "d1c2",
             "d1d2", "d1d3", "d1d4", "d1d5", "d1d6", "d1d7", "d1d8",
             "d1e2", "d1f3", "d1g4", "d1h5"],
        )
        # d1e1 不在其中：右侧射线被己方王挡住，且不能吃己方子
        self.assertNotIn("d1e1", queen_moves)

    def test_king_steps_one_square_in_every_direction(self):
        pos = parse_fen("4k3/8/8/8/8/8/8/4K3 w - - 0 1")      # 白王 e1
        self.assertEqual(moves_from(pos, (7, 4)),
                         ["e1d1", "e1d2", "e1e2", "e1f1", "e1f2"])

    def test_corner_king_has_three_moves(self):
        pos = parse_fen(fixtures.BARE_KINGS)                 # 白王 a1
        self.assertEqual(moves_from(pos, (7, 0)), ["a1a2", "a1b1", "a1b2"])

    def test_knight_targets_alternate_colour(self):
        pos = parse_fen("4k3/8/8/8/8/8/8/4N2K w - - 0 1")      # 白马 e1、白王 h1
        knight_moves = moves_from(pos, (7, 4))
        self.assertEqual(knight_moves, ["e1c2", "e1d3", "e1f3", "e1g2"])
        for move in generate_pseudo_legal_moves(pos):
            if move.from_square == (7, 4):
                self.assertNotEqual((move.to_row + move.to_col) % 2, (7 + 4) % 2,
                                    move.to_uci())


class TestInvariantsAcrossAllFixtures(unittest.TestCase):
    """不依赖具体数字、必须对任何局面都成立的性质。"""

    def test_no_move_captures_own_piece_or_stays_put(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            side = pos.side
            for move in generate_pseudo_legal_moves(pos):
                with self.subTest(fen=fen, move=move.to_uci()):
                    self.assertNotEqual(move.from_square, move.to_square)
                    target = pos.board[move.to_row][move.to_col]
                    self.assertFalse(target != C.EMPTY and C.side_of(target) == side)

    def test_every_move_starts_on_a_friendly_piece(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            for move in generate_pseudo_legal_moves(pos):
                piece = pos.board[move.from_row][move.from_col]
                self.assertEqual(C.side_of(piece), pos.side, f"{fen} {move.to_uci()}")

    def test_all_squares_are_inside_the_board(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            for move in generate_pseudo_legal_moves(pos):
                self.assertTrue(C.in_board(move.to_row, move.to_col), move.to_uci())

    def test_only_pawns_promote_and_only_on_the_last_rank(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            promo_row = C.WHITE_PROMOTION_ROW if pos.side == C.WHITE else C.BLACK_PROMOTION_ROW
            for move in generate_pseudo_legal_moves(pos):
                piece = pos.board[move.from_row][move.from_col]
                if move.is_promotion:
                    self.assertEqual(C.piece_type(piece), C.PAWN, f"{fen} {move.to_uci()}")
                    self.assertEqual(move.to_row, promo_row, f"{fen} {move.to_uci()}")
                if C.piece_type(piece) == C.PAWN and move.to_row == promo_row:
                    self.assertTrue(move.is_promotion, f"{fen} {move.to_uci()}")

    def test_pawn_moves_are_forward_one_or_two(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            push = C.PAWN_PUSH_DELTA[pos.side]
            for move in generate_pseudo_legal_moves(pos):
                piece = pos.board[move.from_row][move.from_col]
                if C.piece_type(piece) != C.PAWN:
                    continue
                step = move.to_row - move.from_row
                self.assertIn(step, (push, 2 * push), f"{fen} {move.to_uci()}")
                if step == push:
                    self.assertIn(move.to_col - move.from_col, (-1, 0, 1))
                else:
                    self.assertEqual(move.to_col, move.from_col)

    def test_double_push_only_from_the_start_row(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            start_row = (C.WHITE_PAWN_START_ROW if pos.side == C.WHITE
                         else C.BLACK_PAWN_START_ROW)
            for move in generate_pseudo_legal_moves(pos):
                piece = pos.board[move.from_row][move.from_col]
                if C.piece_type(piece) == C.PAWN and abs(move.to_row - move.from_row) == 2:
                    self.assertEqual(move.from_row, start_row, f"{fen} {move.to_uci()}")

    def test_generation_does_not_mutate_the_position(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            # board 必须逐格快照：直接存 pos.board 引用会让「改动前后相等」恒真
            board_before = [row[:] for row in pos.board]
            before = (board_before, pos.side, pos.castling, pos.ep_square,
                      pos.halfmove, pos.fullmove, pos.key)
            generate_pseudo_legal_moves(pos, FULL_RULES)
            after = (pos.board, pos.side, pos.castling, pos.ep_square,
                     pos.halfmove, pos.fullmove, pos.key)
            self.assertEqual(before, after, fen)

    def test_no_en_passant_flag_when_the_rule_is_off(self):
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            for move in generate_pseudo_legal_moves(pos, SIMPLE_RULES):
                self.assertFalse(move.is_en_passant, f"{fen} {move.to_uci()}")


class TestMoveByUci(unittest.TestCase):
    """move_by_uci 的必要性：Move.from_uci 无法还原依赖局面的字段，必须由生成器补齐。"""

    def test_returns_the_generated_move_object(self):
        pos = parse_fen(fixtures.START)
        self.assertEqual(move_by_uci(pos, "e2e4"), Move(6, 4, 4, 4))

    def test_case_and_whitespace_insensitive(self):
        pos = parse_fen(fixtures.START)
        self.assertEqual(move_by_uci(pos, "  E2E4 "), move_by_uci(pos, "e2e4"))

    def test_returns_none_for_a_move_that_is_not_pseudo_legal(self):
        pos = parse_fen(fixtures.START)
        self.assertIsNone(move_by_uci(pos, "e2e5"))       # 兵不能一次走三格
        self.assertIsNone(move_by_uci(pos, "a1a3"))       # 车被 a2 兵挡住

    def test_fills_the_en_passant_flag(self):
        pos = parse_fen(fixtures.WHITE_EP_AVAILABLE)
        found = move_by_uci(pos, "e5f6")
        self.assertIsNotNone(found)
        self.assertTrue(found.is_en_passant)

    def test_fills_the_promotion_type(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        self.assertIsNone(move_by_uci(pos, "a7a8"))        # 到底线必须写明升变棋子
        self.assertIsNotNone(move_by_uci(pos, "a7a8q"))
        self.assertIsNone(move_by_uci(pos, "a7a8n", STANDARD_RULES))   # 默认档只允许升后
        self.assertIsNotNone(move_by_uci(pos, "a7a8n", FULL_RULES))


if __name__ == "__main__":
    unittest.main()
