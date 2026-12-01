"""perft 测试：着法生成 + make/unmake 的全量数值校验。

perft（performance test）是国际象棋引擎实现的事实标准自检手段：从某局面出发，
统计 depth 层着法树的叶节点数。它把「走法生成、状态更新、撤销还原」这条链路上
的任何错误都放大成一个可对照的整数——漏掉一条兵的双步推判定，depth 3 的数字
就会从 8902 变成别的值。

**本文件测的是伪合法 perft。** 与公开表列的合法 perft 数值相同的前提是：搜索
深度内不会出现「王被吃掉」的分支，也不会出现易位着法。对本项目而言：

  - 起始局面 depth 1/2/3 满足该前提，因此与公开的合法值 20 / 400 / 8902 逐位相同，
    这是本文件唯一的**外部对照**；
  - depth 4 开始两者分道：伪合法 197742，公开合法值 197281，差 461 个叶节点，
    正是「走了送将的着法后被吃掉王」的分支数。这个差距本身就是一条有用的证据，
    说明伪合法与合法的边界确实在 depth 4；
  - Kiwipete 的公开合法 perft(1) 是 48，本实现给出 46，差的两个是尚未生成的
    王车易位着法（Stage 6 补齐）。

除外部对照外，其余数值是**本实现的自测基线**：它们不来自任何权威表格，作用是在
后续改动（尤其是 Stage 6 补易位、Stage 3 加合法性过滤）时提供「数字变了就要能
解释为什么」的回归信号。

另外两项交叉验证不依赖任何外部数值：
  1. 用 copy() + make_move 写一份**不使用 unmake** 的独立实现，与 perft 对拍，
     以此验证 unmake_move 的还原是彻底的；
  2. 按 Zobrist 键给叶节点分组，验证「同键 ⟹ 局面相等」，这是置换表能成立的
     前提；同时统计出真实的转置（transposition）数量。
"""

import unittest
from collections import defaultdict

from chessmate.fen import parse_fen
from chessmate.movegen import generate_pseudo_legal_moves, perft
from chessmate.rules import FULL_RULES, SIMPLE_RULES, STANDARD_RULES
from tests import fixtures


def perft_without_unmake(position, depth, rules=STANDARD_RULES):
    """perft 的独立实现：每层都复制局面，只调用 make_move，从不调用 unmake_move。

    代价是指数级的内存与时间，因此只用于 depth <= 2 的对拍。它与 perft 的唯一
    区别就是「不还原、改用副本」，所以两者数字一致即证明 unmake 没有漏还原任何字段。
    """
    if depth <= 0:
        return 1
    total = 0
    for move in generate_pseudo_legal_moves(position, rules):
        child = position.copy()
        child.make_move(move)
        total += perft_without_unmake(child, depth - 1, rules)
    return total


class TestExternalOracle(unittest.TestCase):
    """与社区公开的合法 perft 表对照——本文件唯一的权威数值来源。"""

    def setUp(self):
        self.pos = parse_fen(fixtures.START)

    def test_start_depth_1_to_3_match_published_legal_values(self):
        for depth, expected in ((1, 20), (2, 400), (3, 8902)):
            with self.subTest(depth=depth):
                self.assertEqual(perft(self.pos, depth), expected)

    def test_start_depth_4_diverges_from_legal_perft_as_expected(self):
        """depth 4 起伪合法与合法分道；把两个数字都记下来，使差距可解释、可复现。"""
        pseudo_legal = perft(self.pos, 4)
        published_legal = 197281
        self.assertEqual(pseudo_legal, 197742)
        self.assertEqual(pseudo_legal - published_legal, 461)
        self.assertGreater(pseudo_legal, published_legal)

    def test_kiwipete_depth_1_is_48_minus_the_two_missing_castling_moves(self):
        pos = parse_fen(fixtures.KIWIPETE)
        published_legal_depth1 = 48
        self.assertEqual(perft(pos, 1), published_legal_depth1 - 2)

    def test_perft_depth_zero_is_one(self):
        self.assertEqual(perft(self.pos, 0), 1)
        self.assertEqual(perft(self.pos, -1), 1)


class TestSelfBaselines(unittest.TestCase):
    """本实现的自测基线：非外部权威数值，用于回归时提供「变了就要解释」的信号。

    数值由本实现自己生成（生成命令见 README 的测试一节），因此**不能**作为正确性
    证据——正确性由 TestExternalOracle 与 TestAgainstIndependentImplementation
    两节承担。基线的作用是：任何改动之后，这些数字变了就必须能说出为什么变。
    """

    # 夹具名: (depth1, depth2, depth3)，均为 STANDARD_RULES 下的伪合法计数
    BASELINES = {
        "START": (20, 400, 8902),
        "BACK_RANK_MATE1": (20, 160, 3197),
        "KIWIPETE": (46, 1871, 87310),
        "CASTLING_BOTH_SIDES": (24, 515, 13029),
        "KINGSIDE_CASTLE_ONLY": (24, 515, 13029),
        "KING_CAPTURABLE": (16, 75, 1246),
        "BARE_KINGS": (3, 9, 54),
        "WHITE_EP_AVAILABLE": (31, 747, 23125),
        "BLACK_EP_CAPTURE": (7, 41, 301),
        "PROMOTION_PENDING": (6, 30, 299),
        "PROMOTION_WITH_CAPTURE": (7, 47, 582),
        "PAWN_SINGLE_ONLY": (6, 30, 210),
        "PAWN_BLOCKED_AHEAD": (4, 22, 114),
        "PAWN_FAR_BLOCKED": (6, 35, 254),
        "PAWN_TWO_CAPTURES": (8, 64, 515),
        "PAWN_FULLY_BLOCKED": (5, 25, 170),
    }

    def test_baselines_cover_every_movegen_fixture(self):
        """新增夹具时必须同步加一条基线，否则本测试失败。"""
        for fen in fixtures.MOVEGEN_FENS:
            names = [name for name in dir(fixtures)
                     if isinstance(getattr(fixtures, name), str) and getattr(fixtures, name) == fen]
            self.assertTrue(any(name in self.BASELINES for name in names),
                            f"缺少基线: {names}")

    def test_baselines_are_reproducible(self):
        for name, expected in self.BASELINES.items():
            fen = getattr(fixtures, name)
            for depth, want in enumerate(expected, start=1):
                with self.subTest(fixture=name, depth=depth):
                    self.assertEqual(perft(parse_fen(fen), depth), want)

    def test_castling_rights_change_the_key_without_changing_the_move_list(self):
        """KINGSIDE_CASTLE_ONLY 与 CASTLING_BOTH_SIDES 的棋盘完全相同，
        当前着法生成也完全相同（易位着法尚未实现），但 Zobrist 键必须不同。

        这是「易位权属于局面状态、必须进哈希」这一设计判断最直接的反例检验：
        如果键相同，置换表就会把两者当成同一节点，等到 Stage 6 补上易位着法后
        立刻给出错误答案。
        """
        a = parse_fen(fixtures.KINGSIDE_CASTLE_ONLY)
        b = parse_fen(fixtures.CASTLING_BOTH_SIDES)
        self.assertEqual(a.board, b.board)
        self.assertEqual(a.side, b.side)
        self.assertEqual(
            sorted(m.to_uci() for m in generate_pseudo_legal_moves(a)),
            sorted(m.to_uci() for m in generate_pseudo_legal_moves(b)),
        )
        self.assertNotEqual(a.key, b.key)
        self.assertNotEqual(a, b)

    def test_full_rules_never_reduces_the_count(self):
        """放宽规则只会增加分支，不会减少——FULL 的计数必须 >= STANDARD。"""
        for name in self.BASELINES:
            pos = parse_fen(getattr(fixtures, name))
            self.assertGreaterEqual(perft(pos, 2, FULL_RULES),
                                    perft(pos, 2, STANDARD_RULES), name)

    def test_en_passant_switch_changes_exactly_the_ep_branches(self):
        """BLACK_EP_CAPTURE 上关掉吃过路兵，depth 1 少 1 手、depth 2 少 5 手。

        少的这 5 手就是吃过路兵之后白王 e1 的全部应着（d1/d2/e2/f1/f2）——
        差值可解释，说明规则开关影响的是预期的那一支，而不是别处顺带出错。
        """
        pos = parse_fen(fixtures.BLACK_EP_CAPTURE)
        self.assertEqual(perft(pos, 1, STANDARD_RULES), 7)
        self.assertEqual(perft(pos, 1, SIMPLE_RULES), 6)
        self.assertEqual(perft(pos, 2, STANDARD_RULES), 41)
        self.assertEqual(perft(pos, 2, SIMPLE_RULES), 36)
        self.assertEqual(perft(pos, 2, STANDARD_RULES) - perft(pos, 2, SIMPLE_RULES), 5)


class TestAgainstIndependentImplementation(unittest.TestCase):
    def test_matches_the_copy_based_implementation(self):
        for name in ("START", "BACK_RANK_MATE1", "BARE_KINGS", "WHITE_EP_AVAILABLE",
                     "PROMOTION_WITH_CAPTURE", "CASTLING_BOTH_SIDES", "BLACK_EP_CAPTURE",
                     "KING_CAPTURABLE"):
            pos = parse_fen(getattr(fixtures, name))
            for depth in (1, 2):
                with self.subTest(fixture=name, depth=depth):
                    self.assertEqual(perft(pos, depth),
                                     perft_without_unmake(pos, depth))

    def test_position_is_intact_after_a_full_perft_run(self):
        """perft 内部反复 make/unmake，跑完后局面必须与跑之前完全一致。"""
        for name in ("START", "KIWIPETE", "WHITE_EP_AVAILABLE", "CASTLING_BOTH_SIDES"):
            pos = parse_fen(getattr(fixtures, name))
            snapshot = pos.copy()
            perft(pos, 2)
            with self.subTest(fixture=name):
                self.assertEqual(pos.board, snapshot.board)
                self.assertEqual(pos.side, snapshot.side)
                self.assertEqual(pos.castling, snapshot.castling)
                self.assertEqual(pos.ep_square, snapshot.ep_square)
                self.assertEqual(pos.halfmove, snapshot.halfmove)
                self.assertEqual(pos.fullmove, snapshot.fullmove)
                self.assertEqual(pos.key, snapshot.key)
                self.assertEqual(pos, snapshot)


class TestZobristKeysAgreeWithEquality(unittest.TestCase):
    """置换表的正确性前提：键相同 ⟹ 局面相等。

    这不是在测「没有哈希碰撞」（64 位随机键在小样本下碰撞概率可忽略），而是在测
    键**覆盖了全部会影响局面的字段**：如果 Zobrist 漏掉了 side / castling / ep
    中的任何一项，这里就会出现「同键但局面不等」的分组。

    顺带统计转置数量——depth 3 存在「先走 Nf3 再走 e4」与「先走 e4 再走 Nf3」
    殊途同归的分支，它们应当被归为同一组。这正是置换表能省下重复子树的来源。
    """

    @staticmethod
    def collect_leaves(position, depth, rules=STANDARD_RULES):
        if depth == 0:
            return [position.copy()]
        leaves = []
        for move in generate_pseudo_legal_moves(position, rules):
            undo = position.make_move(move)
            leaves.extend(TestZobristKeysAgreeWithEquality.collect_leaves(position, depth - 1, rules))
            position.unmake_move(undo)
        return leaves

    def test_same_key_implies_equal_position(self):
        pos = parse_fen(fixtures.START)
        for depth in (2, 3):
            groups = defaultdict(list)
            for leaf in self.collect_leaves(pos, depth):
                groups[leaf.key].append(leaf)
            duplicates = sum(len(v) - 1 for v in groups.values())
            with self.subTest(depth=depth):
                for key, members in groups.items():
                    for other in members[1:]:
                        self.assertEqual(members[0], other, f"键 {key} 下出现了不相等的局面")
                # depth 2 没有转置；depth 3 至少有一个（Nf3/e4 与 e4/Nf3 的次序交换）
                self.assertEqual(duplicates > 0, depth >= 3)

    def test_transposition_count_at_depth_3(self):
        """起始局面 depth 3 有 8902 条路径、7602 个不同局面，即 1300 次转置。

        转置率 1300/8902 ≈ 14.6%，这就是「置换表到底能省多少」的直接度量，也是
        Stage 5 引入置换表时的收益参照：即便只在 depth 3 这种极浅的搜索上，
        也已经有近七分之一的工作是重复的；搜索越深，这个比例越高。
        """
        pos = parse_fen(fixtures.START)
        leaves = self.collect_leaves(pos, 3)
        self.assertEqual(len(leaves), 8902)
        self.assertEqual(len({leaf.key for leaf in leaves}), 7602)

    def test_key_distinguishes_side_to_move(self):
        white = parse_fen(fixtures.BASE)
        black = parse_fen(fixtures.BASE_SIDE_BLACK)
        self.assertEqual(white.board, black.board)
        self.assertNotEqual(white.key, black.key)
        self.assertNotEqual(white, black)


if __name__ == "__main__":
    unittest.main()
