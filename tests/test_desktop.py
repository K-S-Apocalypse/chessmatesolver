"""Headless playback and worker regressions. Tk smoke test is opt-in."""
import gc
import os
import tempfile
import time
import unittest
import weakref
from pathlib import Path
from unittest.mock import patch

from chessmate.fen import START_FEN, to_fen
from chessmate.legal import generate_legal_moves, Status
from chessmate.puzzles import catalog
from chessmate.rules import FULL_RULES
from chessmate.search import SearchStopped, solve_mate
from chessmate_gui.model import Jobs, branch, defenses, load_position, playback, puzzles
from tests import fixtures
from tests.test_cli import run

BRANCH_FEN = "8/7k/8/4K3/8/8/8/3Q4 w - - 0 1"


class TestPlayback(unittest.TestCase):
    def test_catalog_rejects_inconsistent_labels(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.csv"
            for limit, label in [(0, "none"), (2, "3"), (3, "unknown"), (3, "")]:
                with self.subTest(limit=limit, label=label):
                    path.write_text(f"title,limit,fen,expected\nTest,{limit},{START_FEN},{label}\n",
                                    encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "第 2 行"):
                        list(catalog(path))

    def test_library(self):
        library = list(puzzles())
        self.assertEqual(len(library), 54)
        self.assertEqual(len(set(library)), len(library))
        self.assertEqual(library[19], (3, BRANCH_FEN))
        for _, fen in library:
            self.assertEqual(to_fen(load_position(fen)), fen)
        for fen in ("bad", "8/8/8/8/8/8/6k1/6K1 w - - 0 1",
                    "P6k/8/8/8/8/8/8/K7 w - - 0 1"):
            with self.assertRaises(ValueError):
                load_position(fen)

    def test_special_moves(self):
        for fen, uci, after in [
            ("4k3/8/8/8/8/8/8/4K2R w K - 0 1", "e1g1", "4k3/8/8/8/8/8/8/5RK1"),
            ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1", "e5d6", "4k3/8/3P4/8/8/8/8/4K3"),
            (next(puzzles())[1], "e7e8r", "4R3/8/8/K7/7k/8/6Q1/8"),
        ]:
            pos = load_position(fen)
            move = next(m for m in generate_legal_moves(pos, FULL_RULES) if m.to_uci() == uci)
            a, b = playback(pos, [move], FULL_RULES)
            self.assertEqual(to_fen(b.position).split()[0], after)
            self.assertEqual(to_fen(a.position), fen)
            self.assertEqual(to_fen(pos), fen)

    def test_switch_back_from_shorter_mate(self):
        jobs = Jobs()
        self.addCleanup(jobs.close)
        jobs.start(load_position(BRANCH_FEN), 3, FULL_RULES, 10)
        original, frames, _ = jobs.future.result(timeout=10)
        self.assertEqual(original.mate_in, 3)
        for san, expected in [("Kh6", 1), ("Kg8", 2)]:
            reply = defenses(frames, 1, FULL_RULES)[san]
            prefix, depth = branch(frames, 1, reply, FULL_RULES, original.mate_in)
            self.assertEqual(depth, 2)
            jobs.start(prefix[-1].position, depth, FULL_RULES, 10)
            result, suffix, _ = jobs.future.result(timeout=10)
            self.assertEqual(result.mate_in, expected)
            frames = prefix + suffix[1:]
            self.assertEqual(frames[-1].state, Status.CHECKMATE)
            self.assertEqual(to_fen(frames[0].position), BRANCH_FEN)
        reply = frames[4].move
        _, depth = branch(frames, 3, reply, FULL_RULES, original.mate_in)
        self.assertEqual(depth, 1)

    def test_replace_job(self):
        jobs = Jobs()
        self.addCleanup(jobs.close)
        jobs.start(load_position(START_FEN), 3, FULL_RULES, 10)
        first = jobs.stop
        jobs.start(load_position(next(puzzles())[1]), 2, FULL_RULES, 10)
        self.assertTrue(first.is_set())
        result, frames, _ = jobs.future.result(timeout=10)
        self.assertEqual(result.mate_in, 2)
        self.assertEqual(len(frames), 4)
        self.assertEqual(frames[-1].state, Status.CHECKMATE)


@unittest.skipUnless(os.getenv("CHESSMATE_TK_TEST"), "requires a desktop")
class TestWindow(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        from chessmate_gui.app import App

        # Run after app.close, before the next test starts a worker that could
        # otherwise collect Tk objects left over from a previous interpreter.
        self.addCleanup(gc.collect)
        root = tk.Tk()
        root.withdraw()
        self.app = App(root)
        self.addCleanup(self.app.close)

    def wait_for_result(self, app):
        end = time.monotonic() + 10
        while app.jobs.future and time.monotonic() < end:
            app.root.update()
            time.sleep(.01)
        self.assertIsNone(app.jobs.future, app.message.cget("text"))

    def test_optional_rating_keeps_solution(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        self.assertFalse(app.difficulty_enabled.get())
        with patch("chessmate_gui.app.estimate_difficulty") as quick, \
                patch.object(app.jobs, "start_rating") as detailed:
            app.solve()
            self.wait_for_result(app)
            quick.assert_not_called()
            detailed.assert_not_called()
        solution = app.frames
        app.jump(1)
        app.rating_toggle.invoke()
        self.wait_for_result(app)
        self.assertTrue(app.rating.complete)
        self.assertIs(solution, app.frames)
        self.assertEqual(app.index, 1)
        app.rating_toggle.invoke()
        self.assertIsNone(app.rating)
        self.assertFalse(app.rating_label.cget("text"))
        app.rating_toggle.invoke()
        self.assertTrue(app.scoring)
        app.rating_toggle.invoke()
        self.assertFalse(app.scoring)
        self.assertIsNone(app.jobs.future)
        self.assertIsNone(app.rating)
        self.assertIs(solution, app.frames)
        app.fen.set("bad")
        self.assertIsNone(app.rating_source)

    def wait_for_analysis(self, dialog):
        end = time.monotonic() + 10
        while dialog.future and time.monotonic() < end:
            self.app.root.update()
            time.sleep(.01)
        self.assertIsNone(dialog.future)

    def test_search_chart_and_first_move_replay(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        app.rating_toggle.invoke()
        app.solve()
        self.wait_for_result(app)
        original = app.rating
        app.analysis_button.invoke()
        d = app.analysis
        self.assertEqual(d.row.depth, 5)
        self.assertTrue(d.chart.find_all())
        click = d.chart.bind("<Button-1>")
        d.select_round(0)
        self.assertEqual(d.row.depth, 1)
        self.assertTrue(d.tree.find_all())
        d.select_round(1)
        self.assertEqual(d.chart.bind("<Button-1>"), click)
        d.sample(1)
        d.buttons["first"].invoke()
        self.wait_for_analysis(d)
        self.assertEqual(len(d.table.get_children()), 3)
        d.table.selection_set("1")
        d.action.invoke()
        self.assertIsNone(app.analysis)
        self.assertEqual(app.index, 1)
        self.assertEqual(app.frames[1].move, app.first_lines[1][0])
        self.assertEqual(app.frames[-1].state, Status.CHECKMATE)
        self.assertIs(app.rating, original)
        app.first_button.invoke()
        self.assertIsNone(app.analysis.future)
        app.analysis.table.selection_set("0")
        app.analysis.apply()
        app.reply.set("Kh6")
        app.vary()
        self.wait_for_result(app)
        self.assertEqual(len(app.frames), 4)
        app.first_button.invoke()
        app.analysis.table.selection_set("2")
        app.analysis.apply()
        self.assertEqual(len(app.frames), 6)
        self.assertEqual(app.frames[1].move, app.first_lines[2][0])
        app.fen.set("bad")
        self.assertFalse(app.first_lines)
        self.assertIsNone(app.trace)
        self.assertTrue(app.analysis_button.instate(["disabled"]))

    def test_stop_optional_tasks_and_clear_after_change(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        app.solve()
        self.wait_for_result(app)
        frames = app.frames
        app.first_button.invoke()
        d = app.analysis
        action = str(d.action.cget("command"))
        d.action.invoke()
        self.assertIsNone(d.future)
        self.assertFalse(app.first_lines)
        self.assertIs(app.frames, frames)
        d.buttons["compare"].invoke()
        self.assertEqual(str(d.action.cget("command")), action)
        d.action.invoke()
        app.fen.set("bad")
        self.assertIsNone(app.analysis)
        self.assertIsNone(d.future)
        self.assertFalse(app.measurements)
        self.assertFalse(app.frames)

    def test_destroy_analysis_cancels_work_and_timer(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        app.solve()
        self.wait_for_result(app)
        app.first_button.invoke()
        dialog = app.analysis
        timer = dialog.timer
        self.assertIsNotNone(timer)
        dialog.destroy()
        self.assertTrue(dialog.cancel.is_set())
        self.assertIsNone(dialog.future)
        self.assertIsNone(app.analysis)
        self.assertNotIn(timer, app.root.tk.call("after", "info"))

    def test_compare_unsolved(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        app.depth.set("1")
        app.solve()
        self.wait_for_result(app)
        self.assertTrue(app.first_button.instate(["disabled"]))
        app.analysis_button.invoke()
        d = app.analysis
        self.assertTrue(d.buttons["first"].instate(["disabled"]))
        d.buttons["compare"].invoke()
        d.action.invoke()
        self.wait_for_analysis(d)
        self.assertEqual(len(app.measurements), 5)
        d.close()

    def test_window_switch_defenses(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        app.solve()
        self.wait_for_result(app)
        self.assertEqual(len(app.frames), 6)
        self.assertEqual(app.scope.cget("text"), "整题上限 3 步 · full · 30 秒")
        app.jump(1)
        app.reply.set("Kh6")
        app.vary()
        app.cancel()
        self.assertIn("保留原棋谱", app.message.cget("text"))
        self.assertEqual(len(app.frames), 6)
        self.assertEqual(app.reply.get(), "Kg8")
        for defense, length in [("Kh6", 4), ("Kg8", 6)]:
            app.jump(1)
            app.reply.set(defense)
            app.vary()
            self.wait_for_result(app)
            self.assertEqual(len(app.frames), length, app.message.cget("text"))
            self.assertEqual(app.frames[-1].state, Status.CHECKMATE)
            self.assertEqual(app.index, 2)
            self.assertIn(f"{defense} 后上限 2 步", app.scope.cget("text"))
            if defense == "Kh6":
                self.assertIn("Qh1#", app.frames[-1].label)

    def test_timeout_retry_and_cancel_without_deadline(self):
        app = self.app
        app.fen.set(BRANCH_FEN)
        with patch("chessmate_gui.model.solve_mate", side_effect=SearchStopped("timeout", 1, 123)):
            app.solve()
            self.wait_for_result(app)
        self.assertIn("已超时 · 完成 1 步搜索", app.message.cget("text"))
        self.assertIn("结论未知", app.message.cget("text"))
        self.assertNotIn("无强制将杀", app.message.cget("text"))
        self.assertIn("123 个节点", app.stats.cget("text"))
        app.limit.set("不限时")
        with patch("chessmate_gui.model.solve_mate", wraps=solve_mate) as search:
            app.solve()
            self.wait_for_result(app)
            self.assertIsNone(search.call_args.kwargs["time_limit"])
        self.assertIn("不限时", app.scope.cget("text"))
        self.assertEqual(app.root_mate_in, 3)
        app.solve()
        app.cancel()
        app.root.update()
        self.assertIn("已取消", app.message.cget("text"))
        self.assertIn("结论未知", app.message.cget("text"))
        self.assertIsNone(app.root_mate_in)
        self.assertIsNone(app.jobs.future)
        self.assertFalse(app.stats.cget("text"))

    def test_terminal_input(self):
        app = self.app
        for fen, status in [(fixtures.MATED_POSITION, "被将杀"),
                            (fixtures.STALEMATE_POSITION, "逼和")]:
            app.fen.set(fen)
            app.solve()
            self.assertEqual(app.message.cget("text"), f"起始局面已终局 · {status}")
            self.assertIn("3 步 · full", app.scope.cget("text"))
            self.assertIsNone(app.jobs.future)

    def test_coordinates_after_library(self):
        app = self.app
        app.library_box.current(1)
        app.choose()
        app.fen.set("Ke5 Qd1 | Kh7 | w")
        app.solve()
        self.wait_for_result(app)
        self.assertEqual(to_fen(app.frames[0].position), BRANCH_FEN)
        self.assertEqual(app.root_mate_in, 3)
        app.fen.set("Ke5 Qd1 | Kd1 | w")
        app.solve()
        self.assertIn("重复", app.message.cget("text"))
        self.assertFalse(app.frames)

    def test_editor_after_one_move_example_matches_fen_and_cli(self):
        from chessmate.constants import CHAR_TO_PIECE
        from chessmate_gui.editor import Editor

        app = self.app
        self.assertEqual(app.depth.get(), "3")
        self.assertFalse(app.fen.get())
        app.library_box.current(1)
        app.choose()
        self.assertEqual(app.depth.get(), "1")
        app.rules.current(2)
        app.edit(blank=True)
        editor = next(x for x in app.root.winfo_children() if isinstance(x, Editor))
        editor.commit()
        self.assertIn("缺少王", editor.error.cget("text"))
        self.assertTrue(editor.winfo_exists())
        for row, col, piece in [(1, 7, "k"), (3, 4, "K"), (7, 3, "Q")]:
            editor.board.cells[row][col] = CHAR_TO_PIECE[piece]
        editor.fields[0].set("K")
        editor.commit()
        self.assertIn("易位权", editor.error.cget("text"))
        editor.fields[0].set("-")
        editor.commit()
        self.assertFalse(editor.winfo_exists())
        self.assertEqual(app.fen.get(), BRANCH_FEN)
        self.assertEqual(app.library_box.current(), -1)
        self.assertEqual(app.depth.get(), "3")
        self.assertIs(app.active_rules, FULL_RULES)
        app.solve()
        self.wait_for_result(app)
        self.assertEqual(app.root_mate_in, 3)
        line = " ".join(frame.move.to_uci() for frame in app.frames[1:])
        code, output = run(["solve", "--fen", BRANCH_FEN])
        self.assertEqual(code, 0)
        self.assertIn("3 步以内将杀（规则集 full）", output)
        self.assertIn("UCI: " + line, output)
        app.library_box.current(1)
        app.choose()
        app.fen.set(BRANCH_FEN)
        app.solve()
        self.wait_for_result(app)
        self.assertEqual(app.root_mate_in, 3)
        self.assertEqual(app.frames[-1].state, Status.CHECKMATE)

    def test_custom_preferences_survive_multiple_examples(self):
        app = self.app
        app.depth.set(2)
        app.rules.current(1)
        app.limit.set(5)
        for index in (1, 19):
            app.library_box.current(index)
            app.choose()
        app.fen.set(BRANCH_FEN)
        self.assertEqual(app.depth.get(), "2")
        self.assertEqual(app.rules.current(), 1)
        self.assertEqual(app.limit.get(), "5")
        app.solve()
        self.wait_for_result(app)
        self.assertIn("2 步内无强制将杀", app.message.cget("text"))
        self.assertIn("请用 full 复核", app.message.cget("text"))
        self.assertEqual(app.scope.cget("text"), "整题上限 2 步 · standard · 5 秒")

    def test_reduced_rules_ask_for_full_check(self):
        app = self.app
        for index, moves, warned in ((1, 2, True), (0, 3, False)):
            app.rules.current(index)
            app.fen.set(fixtures.UNDERPROMOTION_DEFENSE)
            app.solve()
            self.wait_for_result(app)
            self.assertEqual(app.root_mate_in, moves)
            self.assertIn(f"{moves} 步强制将杀", app.message.cget("text"))
            self.assertEqual("复核" in app.message.cget("text"), warned)

    def test_simple_terminal_warning_when_only_escape_is_en_passant(self):
        app = self.app
        for fen, escape in fixtures.EN_PASSANT_ONLY_DEFENSES:
            with self.subTest(fen=fen):
                app.rules.current(2)
                app.fen.set(fen)
                self.assertFalse(app.load())
                self.assertIn("已终局", app.message.cget("text"))
                self.assertIn("请用 full 复核", app.message.cget("text"))
                app.rules.current(0)
                self.assertTrue(app.load())
                self.assertEqual(app.message.cget("text"), "已就绪")
                pos = app.frames[0].position
                self.assertEqual([m.to_uci() for m in generate_legal_moves(pos, app.active_rules)], [escape])

    def test_simple_warning_survives_analysis_and_replay(self):
        app = self.app
        app.rules.current(2)
        app.fen.set(BRANCH_FEN)
        app.solve()
        self.wait_for_result(app)
        app.first_button.invoke()
        dialog = app.analysis
        self.wait_for_analysis(dialog)
        self.assertIn("请用 full 复核", dialog.summary.cget("text"))
        dialog.table.selection_set("0")
        dialog.apply()
        self.assertIn("请用 full 复核", app.message.cget("text"))
        app.reply.set("Kh6")
        app.vary()
        self.wait_for_result(app)
        self.assertIn("该防守后", app.message.cget("text"))
        self.assertIn("请用 full 复核", app.message.cget("text"))

    def test_invalid_input_clears_old_result_immediately(self):
        app = self.app
        app.library_box.current(0)
        app.choose()
        app.solve()
        self.wait_for_result(app)
        app.jump(1)
        self.assertTrue(app.options)
        app.fen.set("8/8/8/8/8/8/5k2/4K3 w - - 0 1")
        self.assertFalse(app.frames)
        self.assertFalse(app.options)
        app.vary()  # A previously queued selection must not restart the discarded search.
        self.assertEqual(app.line.size(), 0)
        self.assertFalse(app.stats.cget("text"))
        self.assertFalse(app.scope.cget("text"))
        self.assertIsNone(app.root_mate_in)
        app.solve()
        self.assertIn("相邻", app.message.cget("text"))
        self.assertIn("3 步 · full", app.scope.cget("text"))
        self.assertIsNone(app.jobs.future)
        self.assertFalse(any(any(row) for row in app.board.cells))

    def test_editor_releases_variables_on_close(self):
        """变量留到搜索线程里回收，会与关闭程序时的等待互相卡死。"""
        from chessmate_gui.editor import Editor

        if gc.isenabled():
            gc.disable()
            self.addCleanup(gc.enable)
        for close in ("commit", "destroy"):
            with self.subTest(close=close):
                self.app.fen.set(BRANCH_FEN)
                self.app.load()
                self.app.edit()
                editor = next(x for x in self.app.root.winfo_children() if isinstance(x, Editor))
                variables = [weakref.ref(v) for v in (editor.piece, editor.side, *editor.fields)]
                getattr(editor, close)()
                self.assertFalse(editor.winfo_exists())
                self.assertEqual([ref() for ref in variables], [None] * 6)

    def test_close_during_unlimited_search_releases_root_variables(self):
        app = self.app
        variables = [weakref.ref(app.fen), weakref.ref(app.difficulty_enabled)]
        app.fen.set(START_FEN)
        app.limit.set("不限时")
        app.solve()
        future = app.jobs.future
        app.close()
        self.assertTrue(future.done())
        self.assertTrue(app.jobs.stop.is_set())
        self.assertIsNone(app.jobs.future)
        self.assertEqual([ref() for ref in variables], [None, None])

    def test_window(self):
        from chessmate_gui.editor import Editor

        app = self.app
        app.library_box.current(0)
        app.choose()
        app.solve()
        self.wait_for_result(app)
        self.assertEqual(len(app.frames), 4, app.message.cget("text"))
        app.jump(3)
        self.assertIsNotNone(app.board.alert)
        app.flip()
        self.assertTrue(app.board.flipped)
        app.toggle()
        self.assertIsNotNone(app.timer)
        app.library_box.current(1)
        app.choose()
        self.assertIsNone(app.timer)
        self.assertEqual(len(app.frames), 1)
        app.edit()
        editor = next(x for x in app.root.winfo_children() if isinstance(x, Editor))
        editor.commit()
        self.assertFalse(editor.winfo_exists())
        app.fen.set("bad")
        app.solve()
        self.assertFalse(app.frames)
        app.fen.set(START_FEN)
        app.depth.set(3)
        app.solve()
        app.cancel()
        self.assertIsNone(app.jobs.future)
