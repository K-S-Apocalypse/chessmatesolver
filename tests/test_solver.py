"""mate-in-1 求解器测试（Stage 3）。

mate-in-1 本身算法上很平凡（遍历全部合法着法看哪个将杀），所以这里的测试重点
不在「能不能算对」，而在三件后续阶段都要依赖的事：

  1. **无解也是正常返回值**。`mate_in=None` 不是异常。迭代加深会在 depth=1 无解
     时继续搜 depth=2，如果无解走异常路径，Stage 4 的结构就会被污染。测试对
     「确实无解」的局面逐个用独立的暴力枚举确认过，而不是只信求解器的说法。
  2. **节点计数口径稳定**。nodes 的定义（根 + 每个被检验的子局面）在 Stage 4
     的 negamax 里会原样沿用，这样跨阶段的节点数才可比。测试用一条通用不变式
     锁住它，而不是给每个局面写死一个数字。
  3. **不修改传入的局面**。求解器会被 GUI/CLI 反复调用同一个局面，任何残留
     状态都会变成极难定位的错误。

求解方向为**当前走子方**，不假设白方——BLACK_BACK_RANK_MATE1 就是专门用来
验证这一点的黑先杀题目。
"""

import dataclasses
import unittest

from chessmate.constants import BLACK, WHITE
from chessmate.fen import parse_fen, to_fen
from chessmate.legal import generate_legal_moves, is_checkmate, status, Status
from chessmate.rules import FULL_RULES, SIMPLE_RULES, STANDARD_RULES
from chessmate.solver import MateResult, solve_mate_in_one
from tests import fixtures


def brute_force_mating_moves(position, rules=STANDARD_RULES):
    """独立枚举所有一步杀着法，作为求解器的对照答案。

    刻意不复用 solve_mate_in_one 的任何代码：只用 generate_legal_moves +
    is_checkmate 这两个更底层的原语，因此两者一致才构成证据。
    """
    mating = []
    for move in generate_legal_moves(position, rules):
        child = position.copy()
        child.make_move(move)
        if is_checkmate(child, rules):
            mating.append(move.to_uci())
    return mating


# 夹具名: (期望的一步杀着法 UCI, 走完之后的 FEN)。均为实测探测结果，非猜测。
MATE1_SOLUTIONS = {
    "BACK_RANK_MATE1": ("a1a8", "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1"),
    "BLACK_BACK_RANK_MATE1": ("a8a1", "6k1/5ppp/8/8/8/8/5PPP/r5K1 w - - 1 2"),
    "PROMOTION_MATE1": ("a7a8q", "Q2k4/8/3K4/8/8/8/8/8 b - - 0 1"),
    "QUEEN_BOX_MATE1": ("d1d8", "3Q2k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1"),
    "ROOK_KING_MATE1": ("a1a8", "R6k/8/6K1/8/8/8/8/8 b - - 1 1"),
}

# 已确认无一步杀的局面（由 brute_force_mating_moves 复核）
NO_MATE1 = (
    "START",
    "KIWIPETE",
    "BARE_KINGS",
    "STALEMATE_POSITION",
    "MATED_POSITION",
    "PINNED_KNIGHT",
    "DOUBLE_CHECK",
    "EP_REVEALS_CHECK",
    "KING_CAPTURABLE",
    "PROMOTION_PENDING",
)


class TestKnownSolutions(unittest.TestCase):
    def test_finds_the_expected_mating_move(self):
        for name, (expected, _) in MATE1_SOLUTIONS.items():
            result = solve_mate_in_one(parse_fen(getattr(fixtures, name)))
            with self.subTest(fixture=name):
                self.assertTrue(result.solved)
                self.assertEqual(result.mate_in, 1)
                self.assertEqual([m.to_uci() for m in result.moves], [expected])

    def test_the_reported_move_really_delivers_mate(self):
        """不信求解器的结论，自己走一遍再看终局状态。"""
        for name, (expected, mate_fen) in MATE1_SOLUTIONS.items():
            pos = parse_fen(getattr(fixtures, name))
            result = solve_mate_in_one(pos)
            child = pos.copy()
            child.make_move(result.moves[0])
            with self.subTest(fixture=name):
                self.assertEqual(to_fen(child), mate_fen)
                self.assertEqual(status(child), Status.CHECKMATE)
                self.assertTrue(is_checkmate(child))

    def test_result_matches_the_independent_brute_force_enumeration(self):
        for name in list(MATE1_SOLUTIONS) + list(NO_MATE1):
            pos = parse_fen(getattr(fixtures, name))
            mating = brute_force_mating_moves(pos)
            result = solve_mate_in_one(pos)
            with self.subTest(fixture=name):
                self.assertEqual(result.solved, bool(mating))
                if mating:
                    self.assertIn(result.moves[0].to_uci(), mating)

    def test_solver_solves_for_the_side_to_move_not_always_white(self):
        white = solve_mate_in_one(parse_fen(fixtures.BACK_RANK_MATE1))
        black = solve_mate_in_one(parse_fen(fixtures.BLACK_BACK_RANK_MATE1))
        self.assertEqual(white.side, WHITE)
        self.assertEqual(black.side, BLACK)
        self.assertTrue(white.solved and black.solved)
        self.assertEqual(white.moves[0].to_uci(), "a1a8")
        self.assertEqual(black.moves[0].to_uci(), "a8a1")

    def test_mating_move_is_always_a_legal_move(self):
        for name in MATE1_SOLUTIONS:
            pos = parse_fen(getattr(fixtures, name))
            result = solve_mate_in_one(pos)
            legal = {m.to_uci() for m in generate_legal_moves(pos)}
            with self.subTest(fixture=name):
                self.assertIn(result.moves[0].to_uci(), legal)

    def test_returns_the_first_mating_move_in_generation_order(self):
        """答案是「生成顺序里的第一个将杀着法」，因此完全确定、可复现。

        这一点很重要：如果返回的是任意一个将杀着法，测试就得写成集合比较，
        而集合比较掩盖了「顺序是否稳定」这个回归信号。
        """
        for name in MATE1_SOLUTIONS:
            pos = parse_fen(getattr(fixtures, name))
            legal = [m.to_uci() for m in generate_legal_moves(pos)]
            mating = set(brute_force_mating_moves(pos))
            first = next(u for u in legal if u in mating)
            with self.subTest(fixture=name):
                self.assertEqual(solve_mate_in_one(pos).moves[0].to_uci(), first)


class TestNoSolution(unittest.TestCase):
    def test_reports_no_mate_without_raising(self):
        """无解必须走返回值而不是异常——迭代加深依赖这一点。"""
        for name in NO_MATE1:
            pos = parse_fen(getattr(fixtures, name))
            try:
                result = solve_mate_in_one(pos)
            except Exception as exc:                      # pragma: no cover
                self.fail(f"{name} 抛出了异常: {exc!r}")
            with self.subTest(fixture=name):
                self.assertFalse(result.solved)
                self.assertIsNone(result.mate_in)
                self.assertEqual(result.moves, ())

    def test_no_mate_is_confirmed_by_brute_force(self):
        """「无解」这个结论必须由独立枚举复核，不能只信求解器。"""
        for name in NO_MATE1:
            with self.subTest(fixture=name):
                self.assertEqual(brute_force_mating_moves(parse_fen(getattr(fixtures, name))), [])

    def test_terminal_positions_report_no_mate(self):
        """已经被将杀或已经逼和的局面，走子方无着可走，nodes 只有根局面 1 个。"""
        for name in ("MATED_POSITION", "STALEMATE_POSITION"):
            result = solve_mate_in_one(parse_fen(getattr(fixtures, name)))
            with self.subTest(fixture=name):
                self.assertFalse(result.solved)
                self.assertEqual(result.nodes, 1)

    def test_stalemate_is_not_reported_as_a_mate(self):
        """逼和不是将杀。混淆这两者是求解器最典型的错误之一。"""
        pos = parse_fen(fixtures.STALEMATE_POSITION)
        self.assertEqual(status(pos), Status.STALEMATE)
        self.assertFalse(solve_mate_in_one(pos).solved)
        # 白方走 Qf7 会逼和（不是将杀），所以白方视角下也不能声称找到了将杀
        self.assertFalse(is_checkmate(pos))


class TestNodeCounting(unittest.TestCase):
    def test_node_count_follows_one_rule_for_every_fixture(self):
        """nodes == 1(根) + 已检验的子局面数。

        用通用不变式而不是逐局面写死数字：找到将杀时只检验到那一个着法为止，
        落空时检验全部合法着法。任何改动让计数偏离这个口径都会被抓到。
        """
        for name in sorted(n for n in dir(fixtures)
                           if isinstance(getattr(fixtures, n), str) and n.isupper()):
            fen = getattr(fixtures, name)
            pos = parse_fen(fen)
            legal = [m.to_uci() for m in generate_legal_moves(pos)]
            result = solve_mate_in_one(pos)
            expected = 1 + (legal.index(result.moves[0].to_uci()) + 1
                            if result.solved else len(legal))
            with self.subTest(fixture=name):
                self.assertEqual(result.nodes, expected)

    def test_node_count_is_bounded_by_the_legal_move_count(self):
        for name in MATE1_SOLUTIONS:
            pos = parse_fen(getattr(fixtures, name))
            result = solve_mate_in_one(pos)
            with self.subTest(fixture=name):
                self.assertGreaterEqual(result.nodes, 2)
                self.assertLessEqual(result.nodes, 1 + len(generate_legal_moves(pos)))

    def test_finding_mate_early_is_cheaper_than_exhausting_the_list(self):
        """PROMOTION_MATE1 第一手就中（nodes=2），START 全部落空（nodes=21）。

        这条对比把「早停」的收益变成可见数字，也是 Stage 5 走法排序要放大的效果。
        """
        early = solve_mate_in_one(parse_fen(fixtures.PROMOTION_MATE1))
        exhausted = solve_mate_in_one(parse_fen(fixtures.START))
        self.assertEqual(early.nodes, 2)
        self.assertEqual(exhausted.nodes, 21)
        self.assertLess(early.nodes, exhausted.nodes)


class TestImmutabilityAndPurity(unittest.TestCase):
    def test_solving_does_not_mutate_the_position(self):
        for name in list(MATE1_SOLUTIONS) + list(NO_MATE1):
            pos = parse_fen(getattr(fixtures, name))
            before = pos.copy()
            text = to_fen(pos)
            key = pos.key
            solve_mate_in_one(pos)
            with self.subTest(fixture=name):
                self.assertEqual(to_fen(pos), text)
                self.assertEqual(pos.key, key)
                self.assertEqual(pos, before)

    def test_solving_twice_gives_the_same_answer(self):
        for name in MATE1_SOLUTIONS:
            pos = parse_fen(getattr(fixtures, name))
            with self.subTest(fixture=name):
                self.assertEqual(solve_mate_in_one(pos), solve_mate_in_one(pos))

    def test_result_is_frozen(self):
        result = solve_mate_in_one(parse_fen(fixtures.BACK_RANK_MATE1))
        with self.assertRaises(dataclasses.FrozenInstanceError):
            result.mate_in = 2
        with self.assertRaises(dataclasses.FrozenInstanceError):
            result.nodes = 0

    def test_result_is_hashable_and_its_moves_are_a_tuple(self):
        result = solve_mate_in_one(parse_fen(fixtures.BACK_RANK_MATE1))
        self.assertIsInstance(result.moves, tuple)
        self.assertIsInstance(hash(result), int)
        self.assertEqual(result, dataclasses.replace(result))


class TestDescribe(unittest.TestCase):
    def test_describe_mentions_side_moves_and_node_count(self):
        result = solve_mate_in_one(parse_fen(fixtures.BACK_RANK_MATE1))
        text = result.describe()
        self.assertIn("白方", text)
        self.assertIn("a1a8", text)
        self.assertIn(str(result.nodes), text)

    def test_describe_for_black(self):
        result = solve_mate_in_one(parse_fen(fixtures.BLACK_BACK_RANK_MATE1))
        self.assertIn("黑方", result.describe())
        self.assertIn("a8a1", result.describe())

    def test_describe_for_no_solution_states_the_searched_depth(self):
        text = solve_mate_in_one(parse_fen(fixtures.START)).describe()
        self.assertIn("无法将杀", text)
        self.assertIn("1", text)

    def test_describe_does_not_claim_impossible(self):
        """无解的措辞必须是「N 步以内无法将杀」，不能是「不可能将杀」。"""
        text = solve_mate_in_one(parse_fen(fixtures.START)).describe()
        self.assertNotIn("不可能", text)


class TestRulesSwitch(unittest.TestCase):
    def test_simple_rules_still_solve_every_known_mate1(self):
        """五个已知一步杀都不依赖易位或吃过路兵，关掉这些开关答案不变。

        这条测试的价值在于「预期不变」：它锁住了题库与规则开关之间*没有*耦合，
        一旦将来某个夹具开始依赖被关掉的规则，这里就会失败并提醒补充说明。
        """
        for name, (expected, _) in MATE1_SOLUTIONS.items():
            result = solve_mate_in_one(parse_fen(getattr(fixtures, name)), SIMPLE_RULES)
            with self.subTest(fixture=name):
                self.assertEqual(result.moves[0].to_uci(), expected)

    def test_full_rules_do_not_change_any_known_answer(self):
        for name, (expected, _) in MATE1_SOLUTIONS.items():
            result = solve_mate_in_one(parse_fen(getattr(fixtures, name)), FULL_RULES)
            with self.subTest(fixture=name):
                self.assertEqual(result.moves[0].to_uci(), expected)

    def test_rules_switch_changes_the_node_count_when_no_mate_exists(self):
        """PROMOTION_PENDING 无一步杀，但 FULL 多出 3 个升变分支要检验。

        节点数随规则开关变化，说明开关确实进入了搜索路径，而不是只在生成层生效。
        """
        pos = parse_fen(fixtures.PROMOTION_PENDING)
        standard = solve_mate_in_one(pos, STANDARD_RULES)
        full = solve_mate_in_one(pos, FULL_RULES)
        self.assertFalse(standard.solved or full.solved)
        self.assertEqual(standard.nodes, 7)
        self.assertEqual(full.nodes, 10)


if __name__ == "__main__":
    unittest.main()
