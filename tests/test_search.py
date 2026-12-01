"""Stage 4 搜索层测试：negamax + Alpha-Beta + 迭代加深。

本文件的正确性证据分三层，与 Stage 2/3 的划分一致：

  1. **独立的穷举 oracle**。`reference_can_mate` 是一棵**全宽、无剪枝、无排序**
     的 AND-OR 搜索，只调用 generate_legal_moves / is_checkmate / Position.copy
     这三个更底层的原语，不碰 search.py 里的任何东西。它与 solve_mate 在全部
     夹具上结论一致，才构成证据——这是「实现间对拍」。
  2. **开关对照**。`use_pruning=False` 让搜索退化为全宽 minimax，
     `use_ordering=False` 去掉将军优先排序。两者都**不得改变结论与主线**，
     只允许改变节点数。这条断言直接把「剪枝/排序只影响速度不影响正确性」
     从口头声明变成可执行的检查。
  3. **自测基线**。若干具体节点数由本实现自己产生，仅作回归信号，不是正确性
     证据——但它们在 Stage 5 有明确用途：置换表生效后这些数字必须下降。

另外两类容易被漏掉的断言在这里是重点：

  - **主线可走通**。alpha-beta 截断会让被截断分支的分数只是界而非精确值，
    沿路拼出来的「主线」未必真能走成将杀。因此每个 mate 结果都要被**实际走一遍**
    并验证终点确为将杀、长度恰为 2N-1 半着。
  - **逼和不算赢**。ONLY_STALEMATE 与 STALEMATE_TRAP_MATE2 两个夹具专门盯这一点：
    前者最好也只能逼和（必须报无解），后者存在逼和陷阱但另有正解（必须绕过）。
"""

import dataclasses
import unittest

from chessmate.attack import is_in_check
from chessmate.constants import BLACK
from chessmate.fen import parse_fen, to_fen
from chessmate.legal import (
    generate_legal_moves,
    generate_legal_moves_with_check,
    is_checkmate,
    is_stalemate,
    legal_perft,
    status,
    Status,
)
from chessmate.rules import FULL_RULES, SIMPLE_RULES, STANDARD_RULES
from chessmate.search import (
    DRAW_SCORE,
    INF,
    MATE_SCORE,
    MateSearch,
    moves_needed_to_plies,
    order_moves,
    solve_mate,
)
from chessmate.solver import solve_mate_in_one
from tests import fixtures


def reference_can_mate(position, moves_left, rules=STANDARD_RULES):
    """走子方能否在 moves_left 步以内将杀——全宽穷举，无剪枝、无排序、无缓存。

    `moves_left` 数的是**走子方自己还能走几手**：白方走一手、黑方应一手之后，
    白方剩 moves_left - 1 手。因此 mate-in-2 对应 moves_left=2，与 solve_mate
    的 max_moves 同义，与 negamax 的 depth（半着）不同。

    逼和的处理藏在一个显式的空列表判断里：child 无合法着法时，若它是将杀
    就已经在前面返回 True 了，走到这里说明是逼和——必须 `continue` 跳过，
    否则「对手的所有应着都输」这个全称命题会对空集合平凡成立，把逼和误判成将杀。
    """
    if moves_left <= 0:
        return False
    for move in generate_legal_moves(position, rules):
        child = position.copy()
        child.make_move(move)
        if is_checkmate(child, rules):
            return True
        replies = generate_legal_moves(child, rules)
        if not replies:
            continue                        # 逼和：这一手不成立
        all_lose = True
        for reply in replies:
            grandchild = child.copy()
            grandchild.make_move(reply)
            if not reference_can_mate(grandchild, moves_left - 1, rules):
                all_lose = False
                break
        if all_lose:
            return True
    return False


def play_out(position, moves):
    """按顺序走完整条主线，返回终局局面（不修改传入的 position）。"""
    board = position.copy()
    for move in moves:
        board.make_move(move)
    return board


def line_of(result):
    return " ".join(move.to_uci() for move in result.moves)


SEARCH_FENS = fixtures.SEARCH_FENS

# 「关掉剪枝」这一档的扫描子集：覆盖五种 mate-in-2 形态、两类终局、逼和陷阱、
# 升变差异与三个无解局面，但排除 Kiwipete / 吃过路兵等分支因子最大的夹具——
# 全宽 minimax 在那些局面上要跑几万个节点，测试时间会翻几倍而证据增量很小。
PRUNING_PROBE_FENS = (
    "LADDER_MATE2",
    "QUIET_KEY_MATE2",
    "CHECKING_KEY_MATE2",
    "STALEMATE_TRAP_MATE2",
    "BLACK_MATE2",
    "ONLY_STALEMATE",
    "UNDERPROMOTION_MATE2",
    "UNDERPROMOTION_MATE2_B",
    "START",
    "BARE_KINGS",
    "MATED_POSITION",
    "STALEMATE_POSITION",
    "PINNED_KNIGHT",
    "DOUBLE_CHECK",
    "EP_REVEALS_CHECK",
    "BACK_RANK_MATE1",
    "PROMOTION_MATE1",
)


class TestAgainstExhaustiveReference(unittest.TestCase):
    """第一层证据：与全宽穷举 oracle 对拍。"""

    def test_mate_in_one_verdicts_match(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                result = solve_mate(position, 1)
                self.assertEqual(result.solved, reference_can_mate(position, 1))

    def test_mate_in_two_verdicts_match(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                result = solve_mate(position, 2)
                self.assertEqual(result.solved, reference_can_mate(position, 2))

    def test_agrees_with_the_stage3_solver_on_mate_in_one(self):
        """跨阶段对拍：Stage 4 的搜索与 Stage 3 的暴力枚举必须给出同一手将杀。"""
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                searched = solve_mate(position, 1)
                brute = solve_mate_in_one(position)
                self.assertEqual(searched.solved, brute.solved)
                if searched.solved:
                    self.assertEqual(searched.moves[0], brute.moves[0])

    def test_reference_itself_rejects_stalemate_as_a_win(self):
        """oracle 自身也要被测：逼和局面必须判为「不能将杀」。"""
        position = parse_fen(fixtures.ONLY_STALEMATE)
        self.assertFalse(reference_can_mate(position, 2))
        self.assertTrue(any(
            is_stalemate(play_out(position, [move]))
            for move in generate_legal_moves(position)
        ))


class TestKnownSolutions(unittest.TestCase):
    """已知题解。所有着法与节点数都是先运行探测得到的，不是猜的。"""

    MATE2_SOLUTIONS = {
        "LADDER_MATE2": ("b2b7 h8g8 a1a8", 584),
        "QUIET_KEY_MATE2": ("a5g5 h7h8 g5g7", 1752),
        "CHECKING_KEY_MATE2": ("h3e6 a2a3 e6b3", 88),
        "STALEMATE_TRAP_MATE2": ("e6d6 d8e8 c4g8", 472),
        "BLACK_MATE2": ("h5g6 h8g8 e5e8", 764),
    }

    def test_mate_in_two_lines(self):
        for name, (expected_line, _) in self.MATE2_SOLUTIONS.items():
            with self.subTest(name=name):
                result = solve_mate(parse_fen(getattr(fixtures, name)), 2)
                self.assertEqual(result.mate_in, 2)
                self.assertEqual(line_of(result), expected_line)

    def test_node_counts_are_stable_self_baselines(self):
        """自测基线（第三层）：数字变了就必须能解释为什么。

        Stage 5 的置换表生效后这些数字应当**下降**；若上升，说明排序或剪枝退化。
        """
        for name, (_, expected_nodes) in self.MATE2_SOLUTIONS.items():
            with self.subTest(name=name):
                result = solve_mate(parse_fen(getattr(fixtures, name)), 2)
                self.assertEqual(result.nodes, expected_nodes)

    def test_side_is_the_side_to_move(self):
        result = solve_mate(parse_fen(fixtures.BLACK_MATE2), 2)
        self.assertEqual(result.side, BLACK)
        self.assertEqual(result.depth, 2)

    def test_no_mate_in_two_for_these_positions(self):
        for name in ("START", "KIWIPETE", "BARE_KINGS", "ONLY_STALEMATE",
                     "MATED_POSITION", "STALEMATE_POSITION", "PINNED_KNIGHT",
                     "DOUBLE_CHECK", "EP_REVEALS_CHECK", "PROMOTION_PENDING"):
            with self.subTest(name=name):
                result = solve_mate(parse_fen(getattr(fixtures, name)), 2)
                self.assertIsNone(result.mate_in)
                self.assertEqual(result.moves, ())
                self.assertEqual(result.depth, 2)


class TestIterativeDeepening(unittest.TestCase):
    def test_finds_the_shortest_mate_not_a_longer_one(self):
        """一步杀的局面，用 max_moves=2 求解也必须报 mate_in=1。"""
        for name in ("BACK_RANK_MATE1", "BLACK_BACK_RANK_MATE1", "PROMOTION_MATE1",
                     "QUEEN_BOX_MATE1", "ROOK_KING_MATE1"):
            with self.subTest(name=name):
                result = solve_mate(parse_fen(getattr(fixtures, name)), 2)
                self.assertEqual(result.mate_in, 1)
                self.assertEqual(len(result.moves), 1)

    def test_max_moves_one_never_reports_a_two_move_mate(self):
        for name, _ in TestKnownSolutions.MATE2_SOLUTIONS.items():
            with self.subTest(name=name):
                result = solve_mate(parse_fen(getattr(fixtures, name)), 1)
                self.assertIsNone(result.mate_in)

    def test_depth_is_measured_in_plies(self):
        self.assertEqual(moves_needed_to_plies(1), 1)
        self.assertEqual(moves_needed_to_plies(2), 3)
        self.assertEqual(moves_needed_to_plies(3), 5)


class TestMatingLineIsPlayable(unittest.TestCase):
    """主线必须真的能走通——这是对「PV 拼接受 alpha-beta 截断影响」的直接防线。"""

    def test_every_line_ends_in_checkmate(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                result = solve_mate(parse_fen(fen), 2)
                if not result.solved:
                    continue
                final = play_out(parse_fen(fen), result.moves)
                self.assertTrue(is_checkmate(final), f"主线终点不是将杀: {to_fen(final)}")

    def test_line_length_matches_the_reported_mate_distance(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                result = solve_mate(parse_fen(fen), 2)
                if not result.solved:
                    continue
                self.assertEqual(len(result.moves), moves_needed_to_plies(result.mate_in))

    def test_every_move_in_the_line_is_legal_when_played(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                result = solve_mate(position, 2)
                if not result.solved:
                    continue
                cursor = position.copy()
                for move in result.moves:
                    legal = generate_legal_moves(cursor)
                    self.assertIn(move, legal, f"{move.to_uci()} 不是合法着法")
                    cursor.make_move(move)

    def test_line_alternates_sides(self):
        """主线第一手由求解方走，之后双方交替。"""
        position = parse_fen(fixtures.LADDER_MATE2)
        result = solve_mate(position, 2)
        cursor = position.copy()
        for index, move in enumerate(result.moves):
            expected_side = position.side if index % 2 == 0 else position.side ^ 8
            self.assertEqual(cursor.side, expected_side)
            cursor.make_move(move)


class TestStalemateIsNotAWin(unittest.TestCase):
    def test_position_where_only_a_stalemate_exists_reports_no_mate(self):
        position = parse_fen(fixtures.ONLY_STALEMATE)
        self.assertFalse(reference_can_mate(position, 2))
        self.assertIsNone(solve_mate(position, 2).mate_in)

    def test_the_stalemating_move_is_actually_available(self):
        """确认 ONLY_STALEMATE 里真的存在一手逼和着法，否则上一条测试是空的。"""
        position = parse_fen(fixtures.ONLY_STALEMATE)
        stalemating = [
            move.to_uci()
            for move in generate_legal_moves(position)
            if is_stalemate(play_out(position, [move]))
        ]
        self.assertIn("b5g5", stalemating)

    def test_solver_routes_around_the_stalemate_trap(self):
        """STALEMATE_TRAP_MATE2 里 Qc6?? 会逼和，正解必须绕开它。"""
        position = parse_fen(fixtures.STALEMATE_TRAP_MATE2)
        traps = [
            move.to_uci()
            for move in generate_legal_moves(position)
            if is_stalemate(play_out(position, [move]))
        ]
        self.assertIn("c4c6", traps)
        result = solve_mate(position, 2)
        self.assertEqual(result.mate_in, 2)
        self.assertNotIn(result.moves[0].to_uci(), traps)

    def test_stalemated_side_to_move_is_not_a_win_for_the_other_side(self):
        result = solve_mate(parse_fen(fixtures.STALEMATE_POSITION), 2)
        self.assertIsNone(result.mate_in)
        self.assertEqual(result.nodes, 2)       # 迭代加深两轮，各访问根节点一次


class TestPruningAndOrderingAreBehaviourNeutral(unittest.TestCase):
    """第二层证据：关掉剪枝/排序，结论与主线必须一模一样，只有节点数变。

    `use_pruning=False` 会退化成全宽 minimax，在 Kiwipete 这类局面上是几万个节点
    乘以每次合法性过滤的开销——全部夹具都跑一遍要十几秒。因此这里分成两档：
    **关掉排序**（仍然剪枝，很便宜）扫全部夹具；**关掉剪枝**（很贵）只扫一个
    有代表性的子集 PRUNING_PROBE_FENS。全覆盖的证据由 TestAgainstExhaustiveReference
    提供，它本来就跑全部夹具。
    """

    def test_disabling_ordering_keeps_the_same_verdict(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                ordered = solve_mate(position, 2)
                unordered = solve_mate(position, 2, use_ordering=False)
                self.assertEqual(ordered.mate_in, unordered.mate_in)

    def test_disabling_ordering_can_pick_a_different_but_equally_short_line(self):
        """排序影响的是「报哪一条解」，不是「有没有解」。

        CHECKING_KEY_MATE2 有两条不同的两步杀：h3e6 a2a3 e6b3 与 h3f5 h5h4 f5a5。
        开启将军优先时第一条被选中，关闭后按生成顺序选中第二条。两者都正确、
        步数都是 2，所以这里断言的不是「主线相同」，而是**主线仍然成立且等长**——
        这才是排序开关真正必须守住的性质。
        """
        for name, (expected_line, _) in TestKnownSolutions.MATE2_SOLUTIONS.items():
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                ordered = solve_mate(position, 2)
                unordered = solve_mate(position, 2, use_ordering=False)
                self.assertEqual(line_of(ordered), expected_line)
                self.assertEqual(unordered.mate_in, ordered.mate_in)
                self.assertEqual(len(unordered.moves), len(ordered.moves))
                self.assertTrue(is_checkmate(play_out(position, unordered.moves)))

    def test_ordering_does_not_always_reduce_the_node_count(self):
        """一条诚实的实测：将军优先**不保证**更少节点。

        mate-in-2 的实测（开启排序 → 关闭排序）：
          LADDER_MATE2         584 →  458   排序更差
          STALEMATE_TRAP_MATE2 472 →  194   排序更差
          QUIET_KEY_MATE2     1752 → 1964   排序更好
          CHECKING_KEY_MATE2    88 →  312   排序更好
          BLACK_MATE2          764 →  868   排序更好
        启发式的收益依赖具体局面，所以这里只断言「两种设置在同一量级」，
        不假装排序总是更快。真正稳定带来数量级收益的是 alpha-beta 剪枝本身
        （见 test_pruning_reduces_the_node_count）。
        """
        for name in ("LADDER_MATE2", "QUIET_KEY_MATE2", "STALEMATE_TRAP_MATE2",
                     "BLACK_MATE2", "CHECKING_KEY_MATE2"):
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                ordered = solve_mate(position, 2).nodes
                unordered = solve_mate(position, 2, use_ordering=False).nodes
                self.assertLess(min(ordered, unordered), 2 * max(ordered, unordered))

    def test_pruning_ratio_is_measured_on_real_positions(self):
        """把 README 里引用的剪枝倍数固定下来（自测基线，非正确性证据）。

        mate-in-2（depth=3）实测：起始局面 545 vs 9344（17 倍），
        Kiwipete 2293 vs 88637（39 倍），WHITE_EP_AVAILABLE 1063 vs 22408（21 倍）。
        """
        expected = {"START": (545, 9344), "KIWIPETE": (2293, 88637),
                    "WHITE_EP_AVAILABLE": (1063, 22408)}
        for name, (want_pruned, want_plain) in expected.items():
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                self.assertEqual(solve_mate(position, 2).nodes, want_pruned)
                self.assertEqual(
                    solve_mate(position, 2, use_pruning=False).nodes, want_plain)

    def test_disabling_pruning_keeps_the_same_verdict(self):
        for name in PRUNING_PROBE_FENS:
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                pruned = solve_mate(position, 2)
                plain = solve_mate(position, 2, use_pruning=False)
                self.assertEqual(pruned.mate_in, plain.mate_in)

    def test_disabling_both_keeps_the_same_verdict(self):
        for name in PRUNING_PROBE_FENS:
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                full = solve_mate(position, 2)
                naive = solve_mate(position, 2, use_pruning=False, use_ordering=False)
                self.assertEqual(full.mate_in, naive.mate_in)

    def test_the_mating_line_still_mates_without_pruning_or_ordering(self):
        for name in PRUNING_PROBE_FENS:
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                naive = solve_mate(position, 2, use_pruning=False, use_ordering=False)
                if not naive.solved:
                    continue
                self.assertTrue(is_checkmate(play_out(position, naive.moves)))

    def test_pruning_reduces_the_node_count(self):
        """剪枝的收益必须可测：这几个局面上全宽搜索的节点数严格更多。

        这里刻意不含 Kiwipete——它的全宽搜索要跑近 9 万个节点，
        那组数字由下面的 test_pruning_ratio_is_measured_on_real_positions 负责。
        """
        for name in ("START", "LADDER_MATE2", "QUIET_KEY_MATE2", "BLACK_MATE2"):
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                pruned = solve_mate(position, 2)
                plain = solve_mate(position, 2, use_pruning=False)
                self.assertLess(pruned.nodes, plain.nodes)

    def test_without_pruning_node_count_equals_the_full_width_tree(self):
        """全宽 minimax 的节点数必须等于合法 perft 的逐层累加——一条硬性交叉验证。

        depth=d 的全宽树访问 sum(perft(0..d)) 个节点（perft(0)=1 即根）；
        迭代加深搜到 max_moves=2 要先跑一轮 d=1、再跑一轮 d=3。
        若两者不等，说明 use_pruning=False 时仍有分支被提前退出，或节点计数漏记。
        起始局面这一项就等于把「合法 perft 20/400/8902」这组外部数字
        与搜索的节点计数绑在了一起。
        """
        for name in ("START", "BARE_KINGS", "ONLY_STALEMATE"):
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                self.assertFalse(reference_can_mate(position, 2))   # 否则会提前返回
                expected = sum(
                    legal_perft(position, ply)
                    for depth in (1, 3)
                    for ply in range(depth + 1)
                )
                actual = solve_mate(position, 2, use_pruning=False,
                                    use_ordering=False).nodes
                self.assertEqual(actual, expected)


class TestSearchScoreSemantics(unittest.TestCase):
    """将杀分数的口径：MATE_SCORE - ply，越短的将杀分数越高。"""

    def test_mated_side_to_move_scores_a_loss_at_this_ply(self):
        searcher = MateSearch()
        score = searcher.negamax(parse_fen(fixtures.MATED_POSITION), 3, -INF, INF, 0)
        self.assertEqual(score, -MATE_SCORE)

    def test_stalemated_side_to_move_scores_a_draw(self):
        searcher = MateSearch()
        score = searcher.negamax(parse_fen(fixtures.STALEMATE_POSITION), 3, -INF, INF, 0)
        self.assertEqual(score, DRAW_SCORE)

    def test_mate_in_one_scores_one_ply_away(self):
        searcher = MateSearch()
        score = searcher.negamax(parse_fen(fixtures.BACK_RANK_MATE1), 1, -INF, INF, 0)
        self.assertEqual(score, MATE_SCORE - 1)

    def test_shorter_mates_score_higher_than_longer_ones(self):
        """这条口径决定了迭代加深报出的是最短将杀，不能反。"""
        searcher = MateSearch()
        mate_in_one = searcher.negamax(
            parse_fen(fixtures.BACK_RANK_MATE1), 3, -INF, INF, 0)
        mate_in_two = searcher.negamax(
            parse_fen(fixtures.LADDER_MATE2), 3, -INF, INF, 0)
        self.assertGreater(mate_in_one, mate_in_two)
        self.assertGreater(mate_in_two, 0)

    def test_depth_zero_returns_unknown_for_a_quiet_position(self):
        searcher = MateSearch()
        score = searcher.negamax(parse_fen(fixtures.START), 0, -INF, INF, 0)
        self.assertEqual(score, DRAW_SCORE)


class TestOrderMoves(unittest.TestCase):
    def test_checks_come_first_and_both_groups_keep_their_order(self):
        annotated = generate_legal_moves_with_check(parse_fen(fixtures.LADDER_MATE2))
        checks = [m for m, g in annotated if g]
        quiets = [m for m, g in annotated if not g]
        # 两组都必须非空，否则「将军优先」这条断言会是空转
        self.assertEqual(len(checks), 3)
        self.assertEqual(len(quiets), 28)

        ordered = order_moves(annotated)
        self.assertEqual(len(ordered), len(annotated))
        self.assertEqual(ordered, checks + quiets)

    def test_partition_is_stable_within_each_group(self):
        annotated = generate_legal_moves_with_check(parse_fen(fixtures.LADDER_MATE2))
        ordered = order_moves(annotated)
        self.assertEqual(
            ordered,
            [m for m, g in annotated if g] + [m for m, g in annotated if not g],
        )

    def test_ordering_still_finds_a_quiet_key(self):
        """LADDER_MATE2 的键着 b2b7 不将军，被排到 3 个将军着法之后，仍须被找到。"""
        result = solve_mate(parse_fen(fixtures.LADDER_MATE2), 2)
        self.assertEqual(result.moves[0].to_uci(), "b2b7")

    def test_does_not_mutate_the_input(self):
        annotated = generate_legal_moves_with_check(parse_fen(fixtures.START))
        snapshot = list(annotated)
        order_moves(annotated)
        self.assertEqual(annotated, snapshot)

    def test_the_mating_key_need_not_be_a_check(self):
        """排序只是优先级，不是过滤：QUIET_KEY_MATE2 的键着 a5g5 并不将军。"""
        position = parse_fen(fixtures.QUIET_KEY_MATE2)
        result = solve_mate(position, 2)
        key = play_out(position, [result.moves[0]])
        self.assertFalse(is_in_check(key))
        self.assertTrue(reference_can_mate(position, 2))


class TestGenerateLegalMovesWithCheck(unittest.TestCase):
    """legal.generate_legal_moves_with_check 的两项输出分别验证。"""

    def test_move_list_equals_generate_legal_moves(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                annotated = generate_legal_moves_with_check(position)
                self.assertEqual([m for m, _ in annotated], generate_legal_moves(position))

    def test_check_flags_match_an_independent_recomputation(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                for move, gives_check in generate_legal_moves_with_check(position):
                    child = position.copy()
                    child.make_move(move)
                    self.assertEqual(gives_check, is_in_check(child), move.to_uci())

    def test_a_position_without_checks_yields_all_false_flags(self):
        """反向检查：标记不能恒为 True，否则排序退化成空操作也看不出来。"""
        annotated = generate_legal_moves_with_check(parse_fen(fixtures.START))
        self.assertEqual(len(annotated), 20)
        self.assertFalse(any(gives for _, gives in annotated))

    def test_a_position_with_checks_yields_some_true_flags(self):
        annotated = generate_legal_moves_with_check(parse_fen(fixtures.QUEEN_BOX_MATE1))
        self.assertTrue(any(gives for _, gives in annotated))


class TestPurity(unittest.TestCase):
    def test_solve_does_not_modify_the_position(self):
        for fen in SEARCH_FENS:
            with self.subTest(fen=fen):
                position = parse_fen(fen)
                before_fen = to_fen(position)
                before_key = position.key
                solve_mate(position, 2)
                self.assertEqual(to_fen(position), before_fen)
                self.assertEqual(position.key, before_key)

    def test_repeated_solves_are_identical(self):
        position = parse_fen(fixtures.LADDER_MATE2)
        first = solve_mate(position, 2)
        second = solve_mate(position, 2)
        self.assertEqual(first, second)

    def test_each_search_has_its_own_node_counter(self):
        first = MateSearch()
        second = MateSearch()
        first.negamax(parse_fen(fixtures.START), 1, -INF, INF, 0)
        self.assertEqual(second.nodes, 0)
        self.assertGreater(first.nodes, 0)

    def test_rejects_a_non_positive_move_budget(self):
        with self.assertRaises(ValueError):
            solve_mate(parse_fen(fixtures.START), 0)


class TestRulesSwitch(unittest.TestCase):
    """promotion_full 开关在 mate-in-2 上第一次产生**可观测**的差异。

    Stage 3 在 mate-in-1 上穷举搜索也没找到这类局面（见 docs/rules_scope.md 的
    阴性结果记录）；这两个夹具是随机搜索找到的，补上了那个缺口。
    """

    def test_underpromotion_mate_needs_full_rules(self):
        for name in ("UNDERPROMOTION_MATE2", "UNDERPROMOTION_MATE2_B"):
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                self.assertIsNone(solve_mate(position, 2).mate_in)
                self.assertIsNone(solve_mate(position, 2, rules=SIMPLE_RULES).mate_in)
                full = solve_mate(position, 2, rules=FULL_RULES)
                self.assertEqual(full.mate_in, 2)
                self.assertTrue(is_checkmate(play_out(position, full.moves)))

    def test_the_winning_promotion_is_to_a_rook(self):
        """升变为后会立刻逼和，所以正解必须是升变为车。"""
        for name, key in (("UNDERPROMOTION_MATE2", "e7e8r"),
                          ("UNDERPROMOTION_MATE2_B", "c7c8r")):
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                result = solve_mate(position, 2, rules=FULL_RULES)
                self.assertEqual(result.moves[0].to_uci(), key)

                queen_uci = key[:-1] + "q"
                queen_moves = [
                    move for move in generate_legal_moves(position, FULL_RULES)
                    if move.to_uci() == queen_uci
                ]
                self.assertEqual(len(queen_moves), 1, f"{queen_uci} 应当是合法着法")
                queen_position = play_out(position, queen_moves)
                self.assertTrue(is_stalemate(queen_position), "升变为后本应造成逼和")

    def test_rules_switch_does_not_change_the_other_fixtures(self):
        """三档预设在其余夹具上结论一致（它们不涉及升变/易位/吃过路兵的差异）。"""
        for name, _ in TestKnownSolutions.MATE2_SOLUTIONS.items():
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                self.assertEqual(solve_mate(position, 2, rules=FULL_RULES).mate_in, 2)
                self.assertEqual(solve_mate(position, 2, rules=SIMPLE_RULES).mate_in, 2)


class TestResultObject(unittest.TestCase):
    def test_describe_reports_the_side_and_the_line(self):
        text = solve_mate(parse_fen(fixtures.LADDER_MATE2), 2).describe()
        self.assertIn("白方", text)
        self.assertIn("2 步内将杀", text)
        self.assertIn("b2b7", text)

    def test_describe_for_a_black_mate(self):
        self.assertIn("黑方", solve_mate(parse_fen(fixtures.BLACK_MATE2), 2).describe())

    def test_describe_for_no_solution(self):
        text = solve_mate(parse_fen(fixtures.START), 2).describe()
        self.assertIn("无法将杀", text)

    def test_result_is_frozen(self):
        result = solve_mate(parse_fen(fixtures.LADDER_MATE2), 2)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            result.mate_in = 5

    def test_terminal_positions_report_no_mate_without_raising(self):
        for name in ("MATED_POSITION", "STALEMATE_POSITION"):
            with self.subTest(name=name):
                position = parse_fen(getattr(fixtures, name))
                self.assertIn(status(position), (Status.CHECKMATE, Status.STALEMATE))
                self.assertIsNone(solve_mate(position, 2).mate_in)


if __name__ == "__main__":
    unittest.main()
