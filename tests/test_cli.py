"""命令行入口的测试。

CLI 是本项目对外唯一的可演示界面，评阅者会照着 README 敲这些命令，因此它的
退出码与关键输出都属于「验收标准」的一部分，值得单独测。

测试方式是直接调用 main(argv) 并用 StringIO 截获输出，不启动子进程：既快，又能
精确断言退出码。force_utf8_stdio 在 StringIO 上会因缺少 reconfigure 而静默跳过，
这正是它设计成「失败不影响核心功能」的原因。
"""

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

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

    def test_kiwipete_shows_the_two_missing_castling_moves(self):
        code, out = run(["perft", "--depth", "1", "--fen", fixtures.KIWIPETE])
        self.assertEqual(code, 0)
        self.assertEqual(perft_table(out), {1: 46})      # 公开合法值是 48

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


if __name__ == "__main__":
    unittest.main()
