"""Headless playback and worker regressions. Tk smoke test is opt-in."""
import gc
import os
import time
import unittest

from chessmate.fen import START_FEN, to_fen
from chessmate.legal import generate_legal_moves, Status
from chessmate.rules import FULL_RULES
from chessmate_gui.model import Jobs, branch, defenses, load_position, playback, puzzles

BRANCH_FEN = "8/7k/8/4K3/8/8/8/3Q4 w - - 0 1"


class TestPlayback(unittest.TestCase):
    def test_library(self):
        for _, fen in puzzles():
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
        # Run after app.close, before the next test starts a worker that could
        # otherwise collect Tk objects left over from a previous interpreter.
        self.addCleanup(gc.collect)

    def wait_for_result(self, app):
        end = time.monotonic() + 10
        while app.jobs.future and time.monotonic() < end:
            app.root.update()
            time.sleep(.01)
        self.assertIsNone(app.jobs.future, app.message.cget("text"))

    def test_window_switch_defenses(self):
        import tkinter as tk
        from chessmate_gui.app import App

        root = tk.Tk()
        root.withdraw()
        app = App(root)
        self.addCleanup(app.close)
        app.fen.set(BRANCH_FEN)
        app.depth.set(3)
        app.solve()
        self.wait_for_result(app)
        self.assertEqual(len(app.frames), 6)
        for defense, length in [("Kh6", 4), ("Kg8", 6)]:
            app.jump(1)
            app.reply.set(defense)
            app.vary()
            self.wait_for_result(app)
            self.assertEqual(len(app.frames), length, app.message.cget("text"))
            self.assertEqual(app.frames[-1].state, Status.CHECKMATE)
            self.assertEqual(app.index, 2)

    def test_window(self):
        import tkinter as tk
        from chessmate_gui.app import App
        from chessmate_gui.editor import Editor

        root = tk.Tk()
        root.withdraw()
        app = App(root)
        self.addCleanup(app.close)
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
        editor = next(x for x in root.winfo_children() if isinstance(x, Editor))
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
