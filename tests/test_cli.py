"""命令行入口的测试。

验证 CLI 的退出码、命令参数与关键输出。

测试方式是直接调用 main(argv) 并用 StringIO 截获输出，不启动子进程：既快，又能
精确断言退出码。force_utf8_stdio 在 StringIO 上会因缺少 reconfigure 而静默跳过，
这正是它设计成「失败不影响核心功能」的原因。
"""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import main as cli
from tests import fixtures

EXAMPLES_FILE = Path(__file__).resolve().parent.parent / "examples" / "sample_positions.fen"


def run(argv):
    """执行 CLI，返回 (退出码, 标准输出文本)。"""
    buffer = io.StringIO()
    with redirect_stdout(buffer):
        code = cli.main(argv)
    return code, buffer.getvalue()


def run_capture_stderr(argv):
    """执行 CLI，返回 (退出码, 标准错误文本)。

    CLI 把「命令行用法/文件层面的错误」写到 stderr，把「局面内容与诊断」写到
    stdout——分开测才能验证这个约定没有被写反。
    """
    buffer = io.StringIO()
    with redirect_stderr(buffer):
        code = cli.main(argv)
    return code, buffer.getvalue()


def run_expect_exit(argv):
    """执行预期会被 argparse 拒绝的命令行，返回退出码（并吞掉它打印的用法提示）。"""
    with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        try:
            cli.main(argv)
        except SystemExit as exc:
            return exc.code
    return None


def perft_table(output):
    """把 perft 输出的表格解析成 {depth: 节点数}。

    不直接在整段文本里搜子串：耗时列的数值是运行环境相关的，可能偶然包含
    我们想断言的节点数字，导致假通过。按列解析才是稳定的断言方式。
    """
    table = {}
    for line in output.splitlines():
        fields = line.split()
        if len(fields) == 4 and fields[0].isdigit():
            table[int(fields[0])] = int(fields[1])
    return table


class TestHelpAndVersion(unittest.TestCase):
    def test_no_command_prints_help(self):
        code, out = run([])
        self.assertEqual(code, 0)
        self.assertIn("usage:", out)
        self.assertIn("perft", out)

    def test_version_flag(self):
        self.assertEqual(run_expect_exit(["--version"]), 0)

    def test_unknown_command_exits_with_error(self):
        self.assertEqual(run_expect_exit(["nope"]), 2)

    def test_fen_and_file_are_mutually_exclusive(self):
        self.assertEqual(
            run_expect_exit(["show", "--fen", fixtures.START, "--file", str(EXAMPLES_FILE)]), 2)

    def test_rules_flag_only_applies_to_move_generating_commands(self):
        """规则集开关只影响着法生成，挂在 show 上没有意义，因此不该被接受。"""
        self.assertEqual(run_expect_exit(["show", "--rules", "simple"]), 2)
        self.assertNotEqual(run_expect_exit(["moves", "--rules", "simple"]), 2)


class TestShow(unittest.TestCase):
    def test_defaults_to_the_start_position(self):
        code, out = run(["show"])
        self.assertEqual(code, 0)
        self.assertIn("规范 FEN : " + fixtures.START, out)
        self.assertIn("走子方: 白方", out)

    def test_renders_the_given_fen(self):
        code, out = run(["show", "--fen", fixtures.BACK_RANK_MATE1])
        self.assertEqual(code, 0)
        self.assertIn("输入 FEN : " + fixtures.BACK_RANK_MATE1, out)
        self.assertIn("+---", out)          # ASCII 边框

    def test_unicode_flag_switches_the_renderer(self):
        code, out = run(["show", "--fen", fixtures.START, "--unicode"])
        self.assertEqual(code, 0)
        self.assertIn("♜", out)
        self.assertNotIn("+---", out)

    def test_key_flag_prints_the_zobrist_key(self):
        code, out = run(["show", "--fen", fixtures.START, "--key"])
        self.assertEqual(code, 0)
        self.assertIn("Zobrist  : 0x", out)
        code, plain = run(["show", "--fen", fixtures.START])
        self.assertNotIn("Zobrist", plain)

    def test_invalid_fen_returns_1_and_reports_the_reason(self):
        code, out = run(["show", "--fen", "not-a-fen"])
        self.assertEqual(code, 1)
        self.assertIn("[非法 FEN]", out)
        self.assertIn("not-a-fen", out)

    def test_missing_file_returns_2(self):
        code, err = run_capture_stderr(
            ["show", "--file", str(EXAMPLES_FILE.parent / "no_such_file.fen")])
        self.assertEqual(code, 2)
        self.assertIn("找不到文件", err)

    def test_file_with_only_comments_returns_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "empty.fen"
            path.write_text("# 只有注释\n\n", encoding="utf-8")
            code, err = run_capture_stderr(["show", "--file", str(path)])
        self.assertEqual(code, 2)
        self.assertIn("没有可用的 FEN", err)

    def test_batch_file_reports_per_line_and_a_summary(self):
        """examples/sample_positions.fen 的最后一项是故意的非法 FEN，用来演示
        「批处理不因单个坏输入中断」的行为：退出码 1，但前面的局面照常输出。"""
        self.assertTrue(EXAMPLES_FILE.is_file(), EXAMPLES_FILE)
        code, out = run(["show", "--file", str(EXAMPLES_FILE)])
        self.assertEqual(code, 1)
        self.assertIn("个局面，成功", out)
        self.assertIn("失败 1 个", out)
        self.assertIn("[非法 FEN]", out)
        self.assertEqual(out.count("规范 FEN"), 9)


class TestMoves(unittest.TestCase):
    def test_lists_the_twenty_start_position_moves(self):
        code, out = run(["moves"])
        self.assertEqual(code, 0)
        self.assertIn("伪合法着法 20 个", out)
        for uci in ("e2e4", "g1f3", "a2a4"):
            self.assertIn(uci, out)

    def test_board_flag_renders_before_the_list(self):
        code, out = run(["moves", "--fen", fixtures.BARE_KINGS, "--board"])
        self.assertEqual(code, 0)
        self.assertIn("+---", out)
        self.assertIn("伪合法着法 3 个", out)

    def test_rules_switch_changes_the_move_list(self):
        """吃过路兵开关：standard 有 d4e3，simple 没有，数量差 1。"""
        fen = fixtures.BLACK_EP_CAPTURE
        _, standard = run(["moves", "--fen", fen, "--rules", "standard"])
        _, simple = run(["moves", "--fen", fen, "--rules", "simple"])
        self.assertIn("伪合法着法 7 个", standard)
        self.assertIn("d4e3", standard)
        self.assertIn("伪合法着法 6 个", simple)
        self.assertNotIn("d4e3", simple)

    def test_full_rules_offers_four_promotions(self):
        _, standard = run(["moves", "--fen", fixtures.PROMOTION_PENDING])
        _, full = run(["moves", "--fen", fixtures.PROMOTION_PENDING, "--rules", "full"])
        self.assertIn("伪合法着法 6 个", standard)
        self.assertIn("伪合法着法 9 个", full)
        for uci in ("a7a8q", "a7a8r", "a7a8b", "a7a8n"):
            self.assertIn(uci, full)

    def test_invalid_fen_returns_1(self):
        code, out = run(["moves", "--fen", "8/8"])
        self.assertEqual(code, 1)
        self.assertIn("[非法 FEN]", out)


class TestPerft(unittest.TestCase):
    def test_defaults_to_start_position_depth_four(self):
        code, out = run(["perft"])
        self.assertEqual(code, 0)
        self.assertIn("输入 FEN : " + fixtures.START, out)
        # depth 1..3 与社区公开的合法 perft 值一致；depth 4 是伪合法值，比合法值大 461
        self.assertEqual(perft_table(out), {1: 20, 2: 400, 3: 8902, 4: 197742})

    def test_depth_option_limits_the_output(self):
        code, out = run(["perft", "--depth", "2"])
        self.assertEqual(code, 0)
        self.assertEqual(perft_table(out), {1: 20, 2: 400})

    def test_kiwipete_includes_castling_moves(self):
        for flags in ([], ["--legal"]):
            args = ["perft", "--depth", "1", "--fen", fixtures.KIWIPETE, *flags]
            code, out = run(args)
            self.assertEqual(code, 0)
            self.assertEqual(perft_table(out), {1: 48})
            self.assertIn("易位检查", out)
            code, out = run(args + ["--rules", "simple"])
            self.assertEqual(code, 0)
            self.assertEqual(perft_table(out), {1: 46})
            self.assertIn("易位已关闭", out)

    def test_rules_switch_is_reported(self):
        code, out = run(["perft", "--depth", "1", "--fen", fixtures.BLACK_EP_CAPTURE,
                         "--rules", "simple"])
        self.assertEqual(code, 0)
        self.assertIn("castling=False", out)
        self.assertIn("en_passant=False", out)
        self.assertEqual(perft_table(out), {1: 6})

    def test_invalid_fen_returns_1(self):
        code, out = run(["perft", "--fen", "bogus", "--depth", "1"])
        self.assertEqual(code, 1)
        self.assertIn("[非法 FEN]", out)

    def test_zero_depth_prints_only_the_header(self):
        """depth <= 0 时循环体不执行，不应崩溃。"""
        code, out = run(["perft", "--depth", "0"])
        self.assertEqual(code, 0)
        self.assertIn("节点数", out)
        self.assertEqual(perft_table(out), {})


class TestLegalSwitch(unittest.TestCase):
    """--legal 把 moves / perft 从伪合法切到合法。"""

    def test_moves_legal_filters_the_en_passant_that_reveals_check(self):
        fen = fixtures.EP_REVEALS_CHECK
        _, pseudo = run(["moves", "--fen", fen])
        _, legal = run(["moves", "--fen", fen, "--legal"])
        self.assertIn("伪合法着法 7 个", pseudo)
        self.assertIn("e4d3", pseudo)
        self.assertIn("合法着法 6 个", legal)
        self.assertNotIn("e4d3", legal)

    def test_moves_legal_label_differs_from_pseudo_legal(self):
        """标签必须跟着变，否则输出会谎报自己统计的是什么。"""
        _, pseudo = run(["moves", "--fen", fixtures.START])
        _, legal = run(["moves", "--fen", fixtures.START, "--legal"])
        self.assertIn("伪合法着法", pseudo)
        self.assertNotIn("伪合法着法", legal)
        self.assertIn("合法着法 20 个", legal)

    def test_moves_legal_prints_san_but_pseudo_legal_does_not(self):
        """SAN 只在 --legal 下给出：消歧的候选集必须是合法着法集合。

        伪合法列表里含送将着法，拿它消歧会凭空多出竞争者，写出不存在的 `Rad8`。
        """
        _, pseudo = run(["moves", "--fen", fixtures.BLACK_EP_CAPTURE])
        _, legal = run(["moves", "--fen", fixtures.BLACK_EP_CAPTURE, "--legal"])
        self.assertNotIn("SAN:", pseudo)
        self.assertIn("SAN:", legal)
        self.assertIn("dxe3", legal)          # 吃过路兵记作兵吃子，带出发直线

    def test_perft_legal_reproduces_the_published_value_at_depth_four(self):
        """perft --legal --depth 4 必须打出公布的合法值 197281。

        这是整条 CLI 链路上最有说服力的一行输出：评阅者不需要读代码就能核对。
        伪合法值是 197742，差 461，两者绝不能混。
        """
        code, out = run(["perft", "--legal", "--depth", "4"])
        self.assertEqual(code, 0)
        self.assertEqual(perft_table(out), {1: 20, 2: 400, 3: 8902, 4: 197281})
        self.assertIn("合法", out)

    def test_perft_legal_note_says_legal_not_pseudo_legal(self):
        _, legal = run(["perft", "--legal", "--depth", "1"])
        _, pseudo = run(["perft", "--depth", "1"])
        self.assertIn("**合法**节点数", legal)
        self.assertIn("**伪合法**节点数", pseudo)

    def test_perft_legal_is_smaller_than_pseudo_legal_at_depth_four(self):
        _, pseudo = run(["perft", "--depth", "4"])
        _, legal = run(["perft", "--legal", "--depth", "4"])
        self.assertEqual(perft_table(pseudo)[4] - perft_table(legal)[4], 461)


class TestSolve(unittest.TestCase):
    def test_time_budget(self):
        args = ["solve", "--fen", fixtures.BACK_RANK_MATE1]
        for flags, seconds in [([], 30), (["--limit", "5"], 5), (["--no-limit"], None)]:
            with self.subTest(flags=flags), patch("main.solve_mate", wraps=cli.solve_mate) as search:
                code, output = run(args + flags)
                self.assertEqual(code, 0)
                self.assertEqual(search.call_args.kwargs["time_limit"], seconds)
                self.assertIn("Ra8#", output)
        self.assertEqual(run_expect_exit(args + ["--limit", "5", "--no-limit"]), 2)

    def test_terminal_position_skips_search(self):
        for fen, ending in [(fixtures.MATED_POSITION, "黑方已被将杀"),
                            (fixtures.STALEMATE_POSITION, "逼和")]:
            with self.subTest(fen=fen), patch("main.solve_mate") as search:
                code, output = run(["solve", "--fen", fen, "--limit", "1e-10"])
                self.assertEqual(code, 0)
                search.assert_not_called()
                self.assertIn("3 步以内将杀（规则集 full）", output)
                self.assertIn(f"已经终局（{ending}），无需搜索", output)
                self.assertNotIn("无法将杀", output)

    def test_interrupt_stops_batch_without_reporting_no_mate(self):
        for error in [KeyboardInterrupt(), cli.SearchStopped("cancelled", 1, 30)]:
            with self.subTest(error=error), patch("main.solve_mate", side_effect=error) as search:
                code, output = run(["solve", "--file", str(EXAMPLES_FILE), "--no-limit"])
                self.assertEqual(code, 130)
                search.assert_called_once()
                self.assertIn("已取消，目标深度结论未知", output)
                self.assertNotIn("无法将杀", output)

    def test_invalid_position_shows_requested_scope(self):
        code, output = run(["solve", "--fen", "bad", "--moves", "2", "--rules", "simple"])
        self.assertEqual(code, 1)
        self.assertIn("未搜索   : 上限 2 步（规则集 simple）", output)
        self.assertNotIn("无法将杀", output)

    def test_defaults_to_the_start_position_and_finds_nothing(self):
        code, out = run(["solve"])
        self.assertEqual(code, 0)
        self.assertIn("输入 FEN : " + fixtures.START, out)
        self.assertIn("3 步以内将杀（规则集 full）", out)
        self.assertIn("3 步以内无法将杀", out)

    def test_explicit_legacy_defaults(self):
        code, out = run(["solve", "--moves", "1", "--rules", "standard"])
        self.assertEqual(code, 0)
        self.assertIn("1 步以内将杀（规则集 standard）", out)
        self.assertIn("访问节点 : 21", out)

    def test_solves_the_back_rank_mate(self):
        code, out = run(["solve", "--fen", fixtures.BACK_RANK_MATE1])
        self.assertEqual(code, 0)
        self.assertIn("将杀着法 : 1. Ra8#", out)
        self.assertIn("UCI: a1a8", out)
        self.assertIn("主线展开 :", out)
        self.assertIn(fixtures.MATED_POSITION, out)
        self.assertIn("已被将杀", out)
        # 迭代加深第一轮就命中，根节点 + 将杀子节点 + 主线重建时的同一子节点
        self.assertIn("访问节点 : 3", out)

    def test_solves_for_black(self):
        code, out = run(["solve", "--fen", fixtures.BLACK_BACK_RANK_MATE1])
        self.assertEqual(code, 0)
        self.assertIn("黑方", out)
        self.assertIn("将杀着法 : 1... Ra1#", out)
        self.assertIn("UCI: a8a1", out)

    def test_san_and_uci_are_both_printed(self):
        """SAN 给人读、UCI 给机器核对，两者都要出现，不做成二选一的开关。"""
        _, out = run(["solve", "--fen", fixtures.BACK_RANK_MATE1])
        self.assertIn("将杀着法 : 1. Ra8#", out)
        self.assertIn("UCI: a1a8", out)

    def test_reports_the_position_status_before_solving(self):
        _, stalemate = run(["solve", "--fen", fixtures.STALEMATE_POSITION])
        self.assertIn("已被逼和", stalemate)
        _, check = run(["solve", "--fen", fixtures.DOUBLE_CHECK])
        self.assertIn("被将军", check)
        _, mated = run(["solve", "--fen", fixtures.MATED_POSITION])
        self.assertIn("已被将杀", mated)

    def test_no_solution_does_not_claim_impossibility(self):
        """无解的措辞必须限定在当前深度内，不能说成「不可能将杀」。"""
        _, out = run(["solve", "--moves", "1", "--fen", fixtures.START])
        self.assertIn("无法将杀", out)
        self.assertIn("不代表该局面不可能将杀", out)
        self.assertNotIn("将杀着法", out)

    def test_board_flag_renders_both_positions(self):
        _, without = run(["solve", "--fen", fixtures.BACK_RANK_MATE1])
        _, with_board = run(["solve", "--fen", fixtures.BACK_RANK_MATE1, "--board"])
        self.assertNotIn("+---", without)
        # 每个 ASCII 棋盘有两道边框，两个棋盘共 4 道；"8 | " 每盘一次，共 2 次
        self.assertEqual(with_board.count("+---"), 4)
        self.assertEqual(with_board.count("8 | "), 2)

    def test_board_flag_with_unicode_does_not_render_ascii_borders(self):
        _, out = run(["solve", "--fen", fixtures.BACK_RANK_MATE1, "--board", "--unicode"])
        self.assertNotIn("+---", out)
        self.assertIn("♚", out)                 # g8 的黑王，两个局面里都在
        self.assertEqual(out.count("8 │"), 2)

    def test_moves_four_exits_with_3_and_says_why(self):
        """未实现的能力必须显式报告，不能静默按 depth=2 求解。"""
        code, out = run(["solve", "--moves", "4", "--fen", fixtures.BACK_RANK_MATE1])
        self.assertEqual(code, 3)
        self.assertIn("尚未实现", out)
        self.assertIn("1..3", out)
        self.assertNotIn("将杀着法", out)

    def test_moves_two_is_supported(self):
        code, out = run(["solve", "--moves", "2", "--fen", fixtures.LADDER_MATE2])
        self.assertEqual(code, 0)
        self.assertIn("白方可在 2 步内将杀", out)
        self.assertIn("将杀着法 : 1. Rb7 Kg8 2. Ra8#", out)
        self.assertIn("UCI: b2b7 h8g8 a1a8", out)

    def test_mate_in_two_prints_every_half_move_of_the_line(self):
        """主线展开必须逐半着列出，交替标注走子方，并同时给出 SAN 与 UCI。"""
        _, out = run(["solve", "--moves", "2", "--fen", fixtures.LADDER_MATE2])
        self.assertIn("1. 白方 Rb7", out)
        self.assertIn("2. 黑方 Kg8", out)
        self.assertIn("3. 白方 Ra8#", out)
        self.assertIn("(b2b7)", out)
        self.assertIn("(h8g8)", out)
        self.assertIn("(a1a8)", out)
        self.assertIn("终局判定 : 已被将杀", out)

    def test_iterative_deepening_reports_the_shortest_mate(self):
        """一步杀的局面即使给了 --moves 2，也必须报 1 步而不是 2 步。"""
        _, out = run(["solve", "--moves", "2", "--fen", fixtures.BACK_RANK_MATE1])
        self.assertIn("白方可在 1 步内将杀", out)
        self.assertNotIn("2 步内将杀", out)

    def test_stalemate_trap_is_routed_around(self):
        """Qc6?? 会逼和，输出必须给出绕开它的正解。"""
        _, out = run(["solve", "--moves", "2", "--fen", "3k4/8/4K3/8/2Q5/8/8/8 w - - 0 1"])
        self.assertIn("将杀着法 : 1. Kd6 Ke8 2. Qg8#", out)
        self.assertIn("UCI: e6d6 d8e8 c4g8", out)
        self.assertNotIn("c4c6", out)

    def test_position_with_only_a_stalemate_reports_no_mate(self):
        _, out = run(["solve", "--moves", "2", "--fen", "8/7k/8/1Q6/8/8/1K6/8 w - - 0 1"])
        self.assertIn("无法将杀", out)
        self.assertNotIn("将杀着法", out)

    def test_underpromotion_mate_needs_the_full_ruleset(self):
        """自定义题默认允许升变为车，显式只升后时两步内无解。"""
        fen = "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1"
        _, standard = run(["solve", "--moves", "2", "--fen", fen, "--rules", "standard"])
        self.assertIn("无法将杀", standard)
        self.assertIn("请用 --rules full 复核", standard)
        _, full = run(["solve", "--fen", fen])
        self.assertIn("将杀着法 : 1. e8=R Kh5 2. Rh8#", full)
        self.assertIn("UCI: e7e8r h4h5 e8h8", full)

    def test_reduced_rules_warn_that_defenses_are_missing(self):
        """standard 不计黑方 1... c1=N+，把三步杀报成两步，必须提示复核。"""
        args = ["solve", "--fen", fixtures.UNDERPROMOTION_DEFENSE, "--rules"]
        for preset in ("standard", "simple"):
            code, output = run(args + [preset, "--all-first", "--difficulty"])
            self.assertEqual(code, 0)
            self.assertIn("2 步内将杀", output)
            self.assertEqual(output.count("请用 --rules full 复核"), 1)
        _, full = run(args + ["full"])
        self.assertIn("3 步内将杀", full)
        self.assertIn("c1=N+", full)
        self.assertNotIn("复核", full)

    def test_simple_can_miss_the_only_escape_from_check(self):
        for fen, escape in fixtures.EN_PASSANT_ONLY_DEFENSES:
            for preset in ("simple", "standard", "full"):
                with self.subTest(fen=fen, rules=preset):
                    args = ["--fen", fen, "--rules", preset]
                    code, output = run(["solve", *args, "--moves", "1"])
                    self.assertEqual(code, 0)
                    self.assertEqual("起始局面已经终局" in output, preset == "simple")
                    self.assertEqual("请用 --rules full 复核" in output, preset != "full")
                    _, moves = run(["moves", "--legal", *args])
                    self.assertEqual(escape in moves, preset != "simple")

    def test_time_flag_is_off_by_default_so_output_is_reproducible(self):
        """examples/solve_output.txt 要能逐字节复现，因此耗时默认不打印。"""
        _, plain = run(["solve", "--moves", "2", "--fen", fixtures.LADDER_MATE2])
        self.assertNotIn("搜索耗时", plain)
        _, timed = run(["solve", "--moves", "2", "--fen", fixtures.LADDER_MATE2, "--time"])
        self.assertIn("搜索耗时 : ", timed)

    def test_moves_zero_is_rejected(self):
        code, err = run_capture_stderr(["solve", "--moves", "0"])
        self.assertEqual(code, 3)
        self.assertIn("正整数", err)

    def test_negative_moves_is_rejected(self):
        self.assertEqual(run_capture_stderr(["solve", "--moves", "-1"])[0], 3)

    def test_invalid_fen_returns_1(self):
        code, out = run(["solve", "--fen", "not-a-fen"])
        self.assertEqual(code, 1)
        self.assertIn("[非法 FEN]", out)

    def test_missing_file_returns_2(self):
        code, err = run_capture_stderr(
            ["solve", "--file", str(EXAMPLES_FILE.parent / "no_such_file.fen")])
        self.assertEqual(code, 2)
        self.assertIn("找不到文件", err)

    def test_batch_solve_continues_past_a_bad_fen(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "puzzles.fen"
            path.write_text(
                f"{fixtures.BACK_RANK_MATE1}\n"
                f"# 一行注释\n"
                f"broken-fen\n"
                f"{fixtures.START}\n",
                encoding="utf-8",
            )
            code, out = run(["solve", "--file", str(path)])
        self.assertEqual(code, 1)                       # 有一个坏 FEN
        self.assertIn("将杀着法 : 1. Ra8#", out)
        self.assertIn("[非法 FEN]", out)
        self.assertIn("共 3 个局面", out)
        self.assertIn("失败 1 个", out)

    def test_rules_switch_is_accepted_by_solve(self):
        code, out = run(["solve", "--fen", fixtures.PROMOTION_MATE1, "--rules", "full"])
        self.assertEqual(code, 0)
        self.assertIn("将杀着法 : 1. a8=Q#", out)
        self.assertIn("UCI: a7a8q", out)

    def test_help_mentions_solve(self):
        _, out = run([])
        self.assertIn("solve", out)


if __name__ == "__main__":
    unittest.main()
