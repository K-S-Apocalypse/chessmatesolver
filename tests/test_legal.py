"""合法性过滤与终局判定测试（Stage 3）。

本文件的核心不是「数出几个合法着法」，而是**用两条独立路径验证过滤的正确性**：

  1. **外部对照**：合法 perft 的数字来自社区公布表，起始局面 depth 1-4 必须逐位
     相同（20 / 400 / 8902 / 197281）。这是 Stage 3 唯一的权威数值来源——
     depth 4 能与公布值完全一致，意味着送将过滤、吃过路兵合法性、王不能走到
     被攻击格这三件事全部正确（易位着法尚未生成，但起始局面 depth 4 内不涉及
     易位，所以不影响对照）。
  2. **判据交叉验证**：合法性过滤的定义就是「走完后己方王不被攻击」。测试直接
     按这个定义独立重算一遍——对每个伪合法着法，走完之后查一次 is_attacked，
     然后断言「合法列表 == 独立重算的列表」。这条不依赖任何外部数字，能抓住
     「过滤条件写错方向」（例如误判成对手的王被攻击）这类错误。

自测基线（第三层）与 Stage 2 一样明确标注：那些数字由本实现自己生成，只用于
回归，不作为正确性证据。
"""

import unittest

from chessmate.attack import is_attacked, is_in_check
from chessmate.constants import KING, opposite, piece_type
from chessmate.fen import parse_fen, to_fen
from chessmate.legal import (
    Status,
    generate_legal_moves,
    has_legal_move,
    is_checkmate,
    is_legal,
    is_stalemate,
    legal_move_by_uci,
    legal_perft,
    status,
)
from chessmate.movegen import generate_pseudo_legal_moves
from chessmate.rules import FULL_RULES, SIMPLE_RULES, STANDARD_RULES
from tests import fixtures


def legal_by_definition(position, rules=STANDARD_RULES):
    """独立重算合法着法：只按「走完后己方王不被攻击」这一条定义。

    故意不调用 legal.py 里的任何函数（is_legal / generate_legal_moves），
    这样两者一致才构成证据，而不是同一份代码自己印证自己。
    """
    side = position.side
    out = []
    for move in generate_pseudo_legal_moves(position, rules):
        undo = position.make_move(move)
        king = position.king_square(side)
        if king is None or not is_attacked(position, king[0], king[1], opposite(side)):
            out.append(move)
        position.unmake_move(undo)
    return out


def legal_perft_without_unmake(position, depth, rules=STANDARD_RULES):
    """合法 perft 的副本实现：每层复制局面，只用 make_move，从不用 unmake_move。"""
    if depth <= 0:
        return 1
    total = 0
    for move in generate_legal_moves(position, rules):
        child = position.copy()
        child.make_move(move)
        total += legal_perft_without_unmake(child, depth - 1, rules)
    return total


def uci(moves):
    return sorted(m.to_uci() for m in moves)


class TestExternalOracle(unittest.TestCase):
    """与社区公布的合法 perft 表对照。"""

    def setUp(self):
        self.pos = parse_fen(fixtures.START)

    def test_start_legal_perft_matches_published_values_to_depth_4(self):
        """depth 4 = 197281 是**公布的合法值**，不是伪合法值（197742）。

        能对上这个数字，说明送将过滤没有多滤也没有少滤：多滤一个着法数字就偏小，
        少滤一个送将分支数字就偏大。这是 Stage 3 最有分量的一条断言。
        """
        for depth, expected in ((1, 20), (2, 400), (3, 8902), (4, 197281)):
            with self.subTest(depth=depth):
                self.assertEqual(legal_perft(self.pos, depth), expected)

    def test_pseudo_legal_exceeds_legal_by_exactly_461_at_depth_4(self):
        """伪合法 197742 - 合法 197281 = 461，即「送将后被吃掉王」的分支数。

        Stage 2 把这个差值记为「伪合法近似的成本」，Stage 3 有了合法过滤之后
        就能真正算出它。两个数字同时被钉住，任何一侧改动都会立刻被发现。
        """
        from chessmate.movegen import perft

        pseudo = perft(self.pos, 4)
        legal = legal_perft(self.pos, 4)
        self.assertEqual(pseudo, 197742)
        self.assertEqual(legal, 197281)
        self.assertEqual(pseudo - legal, 461)

    def test_depth_1_to_3_are_identical_for_pseudo_and_legal(self):
        """depth <= 3 时两种 perft 相同，佐证 Stage 2 文档里的那个前提。"""
        from chessmate.movegen import perft

        for depth in (1, 2, 3):
            with self.subTest(depth=depth):
                self.assertEqual(perft(self.pos, depth), legal_perft(self.pos, depth))

    def test_kiwipete_legal_perft_1_is_48_minus_two_missing_castling_moves(self):
        pos = parse_fen(fixtures.KIWIPETE)
        self.assertEqual(legal_perft(pos, 1), 46)
        self.assertEqual(legal_perft(pos, 2), 1866)

    def test_legal_perft_depth_zero_is_one(self):
        self.assertEqual(legal_perft(self.pos, 0), 1)
        self.assertEqual(legal_perft(self.pos, -1), 1)


class TestFilterMatchesTheDefinition(unittest.TestCase):
    """合法列表必须恰好等于「走完后己方王安全」的伪合法着法子集。"""

    def test_legal_moves_equal_moves_that_leave_the_king_safe(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            with self.subTest(fen=fen):
                self.assertEqual(uci(generate_legal_moves(pos)), uci(legal_by_definition(pos)))

    def test_legal_is_a_subset_of_pseudo_legal(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            with self.subTest(fen=fen):
                self.assertLessEqual(set(uci(generate_legal_moves(pos))),
                                     set(uci(generate_pseudo_legal_moves(pos))))

    def test_is_legal_agrees_with_the_generated_list(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            listed = {m.to_uci() for m in generate_legal_moves(pos)}
            for move in generate_pseudo_legal_moves(pos):
                with self.subTest(fen=fen, move=move.to_uci()):
                    self.assertEqual(is_legal(pos, move), move.to_uci() in listed)

    def test_has_legal_move_agrees_with_the_generated_list(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            with self.subTest(fen=fen):
                self.assertEqual(has_legal_move(pos), bool(generate_legal_moves(pos)))

    def test_no_legal_move_leaves_the_own_king_attacked(self):
        """走完每个合法着法后，己方王都不被攻击——直接验证过滤的语义。"""
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            side = pos.side
            for move in generate_legal_moves(pos):
                undo = pos.make_move(move)
                king = pos.king_square(side)
                with self.subTest(fen=fen, move=move.to_uci()):
                    self.assertFalse(
                        king is not None and is_attacked(pos, king[0], king[1], opposite(side))
                    )
                pos.unmake_move(undo)

    def test_every_rejected_move_really_was_illegal(self):
        """被过滤掉的着法必须确实送将。

        这条与上一条互为补集：只测「留下的都对」会漏掉「滤多了」，而滤多了
        在搜索里表现为凭空少掉一整支，极难定位。
        """
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            side = pos.side
            kept = {m.to_uci() for m in generate_legal_moves(pos)}
            for move in generate_pseudo_legal_moves(pos):
                if move.to_uci() in kept:
                    continue
                undo = pos.make_move(move)
                king = pos.king_square(side)
                with self.subTest(fen=fen, move=move.to_uci()):
                    self.assertIsNotNone(king)
                    self.assertTrue(is_attacked(pos, king[0], king[1], opposite(side)))
                pos.unmake_move(undo)

    def test_generation_does_not_mutate_the_position(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            before = pos.copy()
            text = to_fen(pos)
            key = pos.key
            generate_legal_moves(pos)
            legal_perft(pos, 2)
            has_legal_move(pos)
            status(pos)
            with self.subTest(fen=fen):
                self.assertEqual(to_fen(pos), text)
                self.assertEqual(pos.key, key)
                self.assertEqual(pos, before)


class TestTheTrickyEdgeCases(unittest.TestCase):
    """三类最容易写错的非法着法，各自用一个专门的局面隔离出来。"""

    def test_en_passant_that_reveals_check_on_the_mover_is_illegal(self):
        """...exd3 e.p. 同时移走 d4 与 e4 两个兵，打开第 4 横线暴露 a4 的黑王。

        这是「静态钉分析」路线的经典漏洞：横向暴露由*两个*棋子的移除造成，
        而射线分析通常只考虑一个。make/unmake 过滤不需要为此写任何特殊代码。
        """
        pos = parse_fen(fixtures.EP_REVEALS_CHECK)
        pseudo = uci(generate_pseudo_legal_moves(pos))
        legal = uci(generate_legal_moves(pos))
        self.assertIn("e4d3", pseudo)
        self.assertNotIn("e4d3", legal)
        self.assertEqual(len(pseudo) - len(legal), 1)
        # 走完之后黑王确实被白后攻击——把这个判断写实，而不是只信过滤结果
        ep_move = next(m for m in generate_pseudo_legal_moves(pos) if m.to_uci() == "e4d3")
        self.assertTrue(ep_move.is_en_passant)
        mover = pos.side
        undo = pos.make_move(ep_move)
        king = pos.king_square(mover)
        self.assertIsNotNone(king)
        self.assertTrue(is_attacked(pos, king[0], king[1], opposite(mover)))
        pos.unmake_move(undo)

    def test_absolute_pin_paralyses_the_pinned_piece(self):
        """e2 白马被 e8 黑车钉住，6 个马步全部非法，只剩白王 4 个着法。"""
        pos = parse_fen(fixtures.PINNED_KNIGHT)
        pseudo = uci(generate_pseudo_legal_moves(pos))
        legal = uci(generate_legal_moves(pos))
        self.assertEqual(len(pseudo), 10)
        self.assertEqual(legal, ["e1d1", "e1d2", "e1f1", "e1f2"])
        self.assertFalse(any(m.startswith("e2") for m in legal))

    def test_double_check_only_allows_king_moves(self):
        """双将之下，吃掉其中一个将军子的着法仍然非法。

        黑方 d7 马可以吃掉 f6 白马（伪合法），但 Bh5 仍在将军；e8f7 也不合法，
        因为 f7 同样被 Bh5 攻击。四个伪合法的王步里有三个合法。
        """
        pos = parse_fen(fixtures.DOUBLE_CHECK)
        pseudo = uci(generate_pseudo_legal_moves(pos))
        legal = uci(generate_legal_moves(pos))
        self.assertIn("d7f6", pseudo)
        self.assertNotIn("d7f6", legal)
        self.assertNotIn("e8f7", legal)
        self.assertEqual(legal, ["e8d8", "e8e7", "e8f8"])
        # 双将的本质：没有任何非王着法能同时解除两路将军
        for move in generate_legal_moves(pos):
            piece = pos.piece_at(move.from_row, move.from_col)
            self.assertEqual(piece_type(piece), KING)
        self.assertEqual(status(pos), Status.CHECK)

    def test_king_cannot_move_next_to_the_enemy_king(self):
        """ROOK_KING_MATE1 里 Kg7 / Kh7 伪合法但非法（与 h8 黑王相邻）。"""
        pos = parse_fen(fixtures.ROOK_KING_MATE1)
        pseudo = uci(generate_pseudo_legal_moves(pos))
        legal = uci(generate_legal_moves(pos))
        self.assertIn("g6g7", pseudo)
        self.assertIn("g6h7", pseudo)
        self.assertNotIn("g6g7", legal)
        self.assertNotIn("g6h7", legal)
        self.assertEqual(len(pseudo) - len(legal), 2)

    def test_start_position_needs_no_filtering(self):
        """开局没有任何送将着法：合法与伪合法完全相同（都是 20 手）。"""
        pos = parse_fen(fixtures.START)
        self.assertEqual(uci(generate_legal_moves(pos)),
                         uci(generate_pseudo_legal_moves(pos)))
        self.assertEqual(len(generate_legal_moves(pos)), 20)


class TestStatusAndTermination(unittest.TestCase):
    def test_checkmate_position(self):
        pos = parse_fen(fixtures.MATED_POSITION)
        self.assertEqual(status(pos), Status.CHECKMATE)
        self.assertTrue(is_checkmate(pos))
        self.assertFalse(is_stalemate(pos))
        self.assertFalse(has_legal_move(pos))
        self.assertEqual(generate_legal_moves(pos), [])
        self.assertTrue(is_in_check(pos))

    def test_stalemate_position(self):
        pos = parse_fen(fixtures.STALEMATE_POSITION)
        self.assertEqual(status(pos), Status.STALEMATE)
        self.assertTrue(is_stalemate(pos))
        self.assertFalse(is_checkmate(pos))
        self.assertFalse(has_legal_move(pos))
        self.assertFalse(is_in_check(pos))
        # 逼和的关键：伪合法着法是存在的（3 个王步），只是全都非法
        self.assertEqual(len(generate_pseudo_legal_moves(pos)), 3)

    def test_check_without_mate(self):
        self.assertEqual(status(parse_fen(fixtures.DOUBLE_CHECK)), Status.CHECK)

    def test_ongoing(self):
        self.assertEqual(status(parse_fen(fixtures.START)), Status.ONGOING)

    def test_mate_is_reached_by_a_real_move(self):
        """BACK_RANK_MATE1 走 Ra8 之后必须变成 CHECKMATE，并记下结果 FEN。"""
        pos = parse_fen(fixtures.BACK_RANK_MATE1)
        self.assertEqual(status(pos), Status.ONGOING)
        pos.make_move(legal_move_by_uci(pos, "a1a8"))
        self.assertEqual(to_fen(pos), fixtures.MATED_POSITION)
        self.assertEqual(status(pos), Status.CHECKMATE)

    def test_checkmate_and_stalemate_are_mutually_exclusive(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            with self.subTest(fen=fen):
                self.assertFalse(is_checkmate(pos) and is_stalemate(pos))

    def test_status_is_consistent_with_its_two_predicates(self):
        """status() 必须是 is_in_check 与 has_legal_move 的组合，不能各算各的。"""
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            checked = is_in_check(pos)
            movable = has_legal_move(pos)
            if movable:
                expected = Status.CHECK if checked else Status.ONGOING
            else:
                expected = Status.CHECKMATE if checked else Status.STALEMATE
            with self.subTest(fen=fen):
                self.assertEqual(status(pos), expected)

    def test_no_legal_move_implies_a_terminal_status(self):
        for fen in fixtures.LEGAL_FENS:
            pos = parse_fen(fen)
            if not has_legal_move(pos):
                with self.subTest(fen=fen):
                    self.assertIn(status(pos), (Status.CHECKMATE, Status.STALEMATE))

    def test_status_enum_has_no_insufficient_material_draw(self):
        """刻意不实现「子力不足和棋」：本项目只回答能否将杀，见 docs/rules_scope.md。"""
        self.assertEqual(
            {s.value for s in Status},
            {"ongoing", "check", "checkmate", "stalemate"},
        )

    def test_bare_kings_are_ongoing_not_a_draw(self):
        """只剩双王时仍有合法着法，status 是 ONGOING；「无法将杀」由求解器表达。"""
        pos = parse_fen(fixtures.BARE_KINGS)
        self.assertEqual(status(pos), Status.ONGOING)
        self.assertTrue(has_legal_move(pos))


class TestLegalPerftSelfBaselines(unittest.TestCase):
    """合法 perft 的自测基线（depth 1-3）。

    与 Stage 2 的伪合法基线一样：这些数字由本实现自己生成，**不是**正确性证据
    （正确性由 TestExternalOracle 与 TestFilterMatchesTheDefinition 承担），
    作用是在 Stage 4-6 改动搜索与规则时提供回归信号。
    唯一例外是 START 那一行，它与公布的合法值相同。
    """

    BASELINES = {
        "START": (20, 400, 8902),
        "KIWIPETE": (46, 1866, 86677),
        "BACK_RANK_MATE1": (20, 152, 3029),
        "WHITE_EP_AVAILABLE": (31, 707, 21637),
        "BLACK_EP_CAPTURE": (7, 38, 276),
        "KING_CAPTURABLE": (16, 61, 1020),
        "PROMOTION_PENDING": (6, 28, 248),
        "PROMOTION_WITH_CAPTURE": (7, 41, 454),
        "KINGSIDE_CASTLE_ONLY": (24, 482, 11522),
        "CASTLING_BOTH_SIDES": (24, 482, 11522),
        "BARE_KINGS": (3, 9, 54),
        "PAWN_SINGLE_ONLY": (6, 30, 210),
        "PAWN_BLOCKED_AHEAD": (2, 10, 30),
        "PAWN_FAR_BLOCKED": (6, 35, 254),
        "PAWN_TWO_CAPTURES": (8, 64, 499),
        "PAWN_FULLY_BLOCKED": (5, 25, 170),
        "EP_REVEALS_CHECK": (6, 136, 863),
        "PINNED_KNIGHT": (4, 60, 604),
        "DOUBLE_CHECK": (3, 57, 478),
        "STALEMATE_POSITION": (0, 0, 0),
        "MATED_POSITION": (0, 0, 0),
        "BLACK_BACK_RANK_MATE1": (20, 152, 3029),
        "PROMOTION_MATE1": (6, 21, 158),
        "QUEEN_BOX_MATE1": (27, 202, 5475),
        "ROOK_KING_MATE1": (20, 26, 495),
    }

    def test_baselines_cover_every_legal_fixture(self):
        """新增夹具时必须同步加一条基线，否则本测试失败。"""
        for fen in fixtures.LEGAL_FENS:
            names = [name for name in dir(fixtures)
                     if isinstance(getattr(fixtures, name), str) and getattr(fixtures, name) == fen]
            self.assertTrue(any(name in self.BASELINES for name in names),
                            f"缺少合法 perft 基线: {names}")

    def test_baselines_are_reproducible(self):
        for name, expected in self.BASELINES.items():
            for depth, want in enumerate(expected, start=1):
                with self.subTest(fixture=name, depth=depth):
                    self.assertEqual(legal_perft(parse_fen(getattr(fixtures, name)), depth), want)

    def test_matches_the_copy_based_implementation(self):
        for name in ("START", "BACK_RANK_MATE1", "BARE_KINGS", "EP_REVEALS_CHECK",
                     "PINNED_KNIGHT", "DOUBLE_CHECK", "KING_CAPTURABLE",
                     "PROMOTION_WITH_CAPTURE", "STALEMATE_POSITION"):
            pos = parse_fen(getattr(fixtures, name))
            for depth in (1, 2):
                with self.subTest(fixture=name, depth=depth):
                    self.assertEqual(legal_perft(pos, depth),
                                     legal_perft_without_unmake(pos, depth))

    def test_legal_never_exceeds_pseudo_legal(self):
        """合法着法数是伪合法的下界收紧，任何深度都不可能变多。"""
        from chessmate.movegen import perft

        for name in self.BASELINES:
            pos = parse_fen(getattr(fixtures, name))
            for depth in (1, 2):
                with self.subTest(fixture=name, depth=depth):
                    self.assertLessEqual(legal_perft(pos, depth), perft(pos, depth))


class TestRulesSwitchUnderLegality(unittest.TestCase):
    def test_full_promotion_adds_three_moves_per_promoting_pawn(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        self.assertEqual(len(generate_legal_moves(pos, STANDARD_RULES)), 6)
        self.assertEqual(len(generate_legal_moves(pos, FULL_RULES)), 9)

    def test_disabling_en_passant_removes_exactly_the_capture(self):
        pos = parse_fen(fixtures.BLACK_EP_CAPTURE)
        with_ep = uci(generate_legal_moves(pos, STANDARD_RULES))
        without_ep = uci(generate_legal_moves(pos, SIMPLE_RULES))
        self.assertIn("d4e3", with_ep)
        self.assertNotIn("d4e3", without_ep)
        self.assertEqual(len(with_ep) - len(without_ep), 1)

    def test_ep_reveals_check_fixture_depends_on_the_ep_switch(self):
        """关掉吃过路兵后 e4d3 根本不生成，所以那个局面对 SIMPLE 无差别。

        记下来是为了说明：EP_REVEALS_CHECK 这条测试**必须**在 STANDARD 或 FULL
        下跑，否则会变成一条空洞的通过。
        """
        pos = parse_fen(fixtures.EP_REVEALS_CHECK)
        self.assertNotIn("e4d3", uci(generate_pseudo_legal_moves(pos, SIMPLE_RULES)))
        self.assertIn("e4d3", uci(generate_pseudo_legal_moves(pos, STANDARD_RULES)))

    def test_relaxing_rules_never_reduces_the_legal_count(self):
        for name in TestLegalPerftSelfBaselines.BASELINES:
            pos = parse_fen(getattr(fixtures, name))
            with self.subTest(fixture=name):
                self.assertGreaterEqual(len(generate_legal_moves(pos, FULL_RULES)),
                                        len(generate_legal_moves(pos, STANDARD_RULES)))


if __name__ == "__main__":
    unittest.main()
