"""Tk desktop client. All widget access stays on the event thread."""
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

from chessmate.difficulty import estimate_difficulty
from chessmate.fen import to_fen
from chessmate.legal import Status
from chessmate.puzzles import catalog
from chessmate.rules import FULL_RULES, STANDARD_RULES, SIMPLE_RULES
from chessmate.search import SearchStopped
from chessmate.trace import SearchTrace
from chessmate.validation import load_pieces
from .board import PAPER
from .layout import build
from .model import Jobs, branch, defenses, load_position, playback

RULES = {"full · 完整升变": FULL_RULES, "standard · 只升后": STANDARD_RULES,
         "simple · 简化": SIMPLE_RULES}
STATES = {Status.ONGOING: "走子", Status.CHECK: "被将军",
          Status.CHECKMATE: "被将杀", Status.STALEMATE: "逼和"}
UNLIMITED = "不限时"


class App:
    def __init__(self, root):
        self.root = root
        root.title("ChessMateSolver  ·  国际象棋残局")
        root.configure(bg=PAPER)
        # Match pixel geometry to Tk's point-sized fonts on high-DPI displays.
        scale = min(root.winfo_fpixels("1i") / 96,
                    root.winfo_screenwidth() / 1080, (root.winfo_screenheight() - 90) / 770)
        scale = max(.8, scale)
        root.tk.call("tk", "scaling", scale * 96 / 72)
        root.minsize(round(922 * scale), round(690 * scale))
        root.geometry(f"{round(1060 * scale)}x{round(770 * scale)}")
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.option_add("*Font", "{Microsoft YaHei UI} 10")
        self.jobs = Jobs()
        self.analysis = None
        self.root_result = None
        self.scoring = False
        self.difficulty_enabled = tk.BooleanVar(root, value=False)
        self.rating_source = None
        self.timer = None
        self.frames = []
        self.root_mate_in = None
        self.index = 0
        self.prefix = None
        self.fen = tk.StringVar(root)
        self.loading_example = False
        self.saved_custom_settings = None
        try:
            self.library = list(catalog())
        except (OSError, ValueError):
            self.library = []

        build(self, root, scale, RULES, UNLIMITED)
        self.clear_position()
        self.message.configure(text="粘贴 FEN，或输入白棋 | 黑棋 | 先手\n例如  Ke5 Qd1 | Kh7 | w")
        self.fen_trace = self.fen.trace_add("write", self.dirty)
        self.poll_id = root.after(60, self.poll)

    def choose(self, event=None):
        if self.saved_custom_settings is None:
            self.saved_custom_settings = self.depth.get(), self.rules.get(), self.limit.get()
            self.rules.current(0)
            self.limit.set(30)
        puzzle = self.library[self.library_box.current()]
        self.depth.set(puzzle.limit)
        self.loading_example = True
        try:
            self.fen.set(puzzle.fen)
        finally:
            self.loading_example = False
        self.load()

    def settings_changed(self, event):
        if self.fen.get().strip():
            self.load()

    def enter_custom(self):
        if self.saved_custom_settings is not None:
            depth, rules, limit = self.saved_custom_settings
            self.depth.set(depth)
            self.rules.set(rules)
            self.limit.set(limit)
            self.saved_custom_settings = None
            self.library_box.set("选择示例题目")

    def dirty(self, *args):
        if not self.loading_example:
            self.enter_custom()
            self.clear_position()
            self.message.configure(text="输入已更改，按回车加载或直接开始求解。")

    def clear_position(self):
        if self.analysis:
            self.analysis.close()
        self.root_result = None
        self.trace = None
        self.first_lines = ()
        self.measurements = []
        self.first_button.configure(text="全部首着")
        self.cancel()
        self.pause()
        self.scope.pack_forget()
        self.stats.pack_forget()
        self.scope.configure(text="")
        self.stats.configure(text="")
        self.rating_source = None
        self.set_rating(None)
        self.line.delete(0, "end")
        self.empty_line.place(in_=self.line, relx=.5, rely=.5, anchor="center")
        self.frames = []
        self.index = 0
        self.root_mate_in = None
        self.prefix = None
        self.options = {}
        self.reply.set("走到对手回合时可选择")
        self.reply.configure(state="disabled")
        self.board.show([[0]*8 for _ in range(8)])
        self.turn.configure(text="等待输入")

    def load(self):
        self.clear_position()
        self.show_scope(int(self.depth.get()))
        try:
            text = self.fen.get()
            pos = load_pieces(text) if "|" in text else load_position(text)
        except ValueError as exc:
            self.message.configure(text=f"局面无效\n{str(exc)[:90]}")
            return False
        self.active_rules = RULES[self.rules.get()]
        self.display(playback(pos, (), self.active_rules))
        state = self.frames[0].state
        if state in (Status.STALEMATE, Status.CHECKMATE):
            self.message.configure(text=self.result_text("起始局面已终局 · " + STATES[state]))
            self.set_rating(None, "暂无法评分")
            return False
        self.message.configure(text="已就绪")
        return True

    def busy(self, value):
        self.analysis_button.configure(state="normal" if self.root_result and not value else "disabled")
        self.first_button.configure(state="normal" if self.root_result and self.root_result.solved
                                    and not value else "disabled")
        if not value:
            self.rating_toggle.state(["!disabled"])
        self.go.configure(state="disabled" if value else "normal")
        self.stop.configure(state="normal" if value else "disabled",
                            text="停止评分" if self.scoring else "停止")

    def toggle_rating(self):
        self.rating_toggle.configure(text="评估难度   开" if self.difficulty_enabled.get() else "评估难度   关")
        if not self.difficulty_enabled.get():
            if self.scoring:
                self.cancel()
            self.set_rating(None)
        elif self.rating_source and self.jobs.future is None:
            self.start_rating(*self.rating_source)

    def set_rating(self, rating, note=""):
        if not self.difficulty_enabled.get():
            rating, note = None, ""
        self.rating = rating
        self.rating_note = note
        if rating is None:
            self.rating_details.pack_forget()
            self.rating_label.pack_forget()
            self.rating_label.configure(text=note)
            if note:
                self.rating_label.pack(side="left", pady=(4, 0))
            return
        title = "整题难度" if rating.complete else "整题初估"
        detail = f"Lichess 估计 {rating.lichess_rating}" if rating.lichess_rating is not None else note
        self.rating_label.configure(text=f"{title}  {rating.score}/100  ·  {rating.level}\n"
                                         f"{rating.star_text}  {detail}")
        self.rating_label.pack(side="left", pady=(4, 0))
        self.rating_details.pack(side="right")

    def show_rating(self):
        rating = self.rating
        if rating is not None:
            messagebox.showinfo("整题难度 · 评分依据",
                                f"{rating.summary()}  {self.rating_note}\n\n{rating.describe()}\n\n"
                                "依据起始局面和原主线估算，切换防守不改变整题难度。",
                                parent=self.root)

    def start_rating(self, result, elapsed):
        position = self.frames[0].position
        initial = estimate_difficulty(position, result, self.active_rules, detailed=False)
        limit = self.limit.get()
        remaining = None if limit == UNLIMITED else max(0, int(limit) - elapsed)
        self.set_rating(initial, "分析中…")
        self.scoring = True
        self.busy(True)
        self.jobs.start_rating(position, result, self.active_rules, remaining)

    def finish_rating(self, future):
        self.scoring = False
        self.busy(False)
        try:
            rating = future.result()
        except Exception as exc:
            self.set_rating(self.rating, "评分失败")
            self.rating_note = f"评分失败，{str(exc)[:90]}"
        else:
            note = {"timeout": "评分超时", "cancelled": "评分已停止"}.get(rating.stopped, "")
            self.set_rating(rating, note)

    def show_scope(self, depth, defense=None):
        target = f"{defense} 后" if defense else "整题"
        rules = self.rules.get().split()[0]
        limit = self.limit.get()
        budget = UNLIMITED if limit == UNLIMITED else f"{limit} 秒"
        self.scope.pack(anchor="w")
        self.scope.configure(text=f"{target}上限 {depth} 步 · {rules} · {budget}")

    def result_text(self, text):
        # 限制双方走法会影响杀步、无解结论和起始局面的终局判定。
        return text if self.active_rules == FULL_RULES else text + "\n简化规则可能漏招，请用 full 复核"

    def start_search(self, position, depth, defense=None):
        self.busy(True)
        self.rating_toggle.state(["disabled"])
        self.show_scope(depth, defense)
        self.stats.configure(text="")
        self.message.configure(text="正在计算防守分支…" if defense else "正在搜索…")
        seconds = None if self.limit.get() == UNLIMITED else int(self.limit.get())
        if defense is None:
            self.trace = SearchTrace()
        self.jobs.start(position, depth, self.active_rules, seconds,
                        self.trace if defense is None else None)
        self.update_replies()

    def solve(self):
        if self.load():
            self.start_search(self.frames[0].position, int(self.depth.get()))

    def open_analysis(self, page="search"):
        if self.analysis or not self.root_result or self.jobs.future is not None:
            return
        from .analysis import Analysis
        self.pause()
        self.analysis = Analysis(self, page)

    def choose_first(self, line):
        """Switch the replay only. The original proof, rating and trace stay fixed."""
        frames = playback(self.frames[0].position, line, self.active_rules)
        if frames[-1].state != Status.CHECKMATE:
            raise ValueError("首着主线未以将杀结束")
        self.display(frames)
        self.jump(1)
        self.message.configure(text=self.result_text(
            f"{self.root_mate_in} 步强制将杀 · {len(self.first_lines)} 种首着"))
        self.show_scope(int(self.depth.get()))
        self.stats.configure(text=self.root_stats)

    def vary(self, event=None):
        # A queued selection event can outlive the position or the current turn.
        move = self.options.get(self.reply.get())
        if move is None:
            return
        if move == self.frames[self.index+1].move:
            self.jump(self.index+1)
            return
        if self.scoring:
            self.cancel()
        self.pause()
        self.prefix, depth = branch(self.frames, self.index, move, self.active_rules,
                                    self.root_mate_in)
        self.start_search(self.prefix[-1].position, depth, self.reply.get())

    def update_replies(self):
        self.options = defenses(self.frames, self.index, self.active_rules)
        if self.options and (self.jobs.future is None or self.scoring):
            self.reply.configure(values=list(self.options), state="readonly")
            current = self.frames[self.index+1].move
            self.reply.set(next(san for san, move in self.options.items() if move == current))
        else:
            self.reply.configure(state="disabled")
            self.reply.set("走到对手回合时可选择")

    def cancel(self):
        if self.jobs.future is not None:
            self.jobs.discard()
            if self.scoring:
                self.scoring = False
                self.busy(False)
                self.set_rating(self.rating, "评分已停止")
                return
            note = "\n保留原棋谱" if self.prefix else ""
            if not self.prefix:
                self.set_rating(None, "暂无法评分")
            self.prefix = None
            if self.frames:
                self.update_replies()
            self.message.configure(text="搜索已取消 · 目标深度结论未知" + note)
        self.busy(False)

    def poll(self):
        self.poll_id = self.root.after(60, self.poll)
        future = self.jobs.future
        if future is None or not future.done():
            return
        self.jobs.future = None
        if self.scoring:
            self.finish_rating(future)
            return
        self.stats.pack(anchor="w")
        prefix, self.prefix = self.prefix, None
        self.busy(False)
        self.update_replies()
        try:
            result, frames, seconds = future.result()
        except SearchStopped as exc:
            reason = "已取消" if exc.reason == "cancelled" else "已超时"
            note = "，保留原棋谱" if prefix else ""
            self.message.configure(text=f"{reason} · 完成 {exc.completed} 步搜索\n目标深度结论未知{note}")
            self.stats.configure(text=f"{exc.nodes:,} 个节点")
            if not prefix:
                self.set_rating(None, "暂无法评分")
        except Exception as exc:
            self.message.configure(text=f"搜索失败\n{str(exc)[:90]}")
        else:
            summary = (f"{result.mate_in} 步强制将杀" if result.solved
                       else f"{result.depth} 步内无强制将杀")
            if prefix:
                if not result.solved:
                    self.message.configure(text="该分支未验证通过，请重新求解")
                    return
                frames = prefix + frames[1:]
                summary = f"该防守后还有 {result.mate_in} 步将杀"
            else:
                self.root_mate_in = result.mate_in
                self.root_result = result
                self.busy(False)
            self.message.configure(text=self.result_text(summary))
            self.stats.configure(text=f"{result.nodes:,} 个节点    ·    {seconds:.3f} 秒\n"
                                      f"置换表复用 {result.tt_hits:,} 次")
            self.display(frames)
            if not prefix:
                self.root_stats = self.stats.cget("text")
            if prefix:
                self.jump(len(prefix)-1)
            elif result.solved:
                self.rating_source = result, seconds
                if self.difficulty_enabled.get():
                    self.start_rating(result, seconds)
            else:
                self.set_rating(None, "暂无法评分")

    def display(self, frames):
        self.empty_line.place_forget()
        self.frames = frames
        self.line.delete(0, "end")
        for frame in frames:
            self.line.insert("end", "   " + frame.label)
        self.jump(0)

    def select(self, event):
        selected = self.line.curselection()
        if selected:
            self.jump(selected[0])

    def jump(self, index, auto=False):
        if not auto:
            self.pause()
        if not self.frames:
            return
        self.index = max(0, min(index, len(self.frames)-1))
        frame = self.frames[self.index]
        pos, move = frame.position, frame.move
        last = (move.from_square, move.to_square) if move else ()
        alert = pos.king_square() if frame.state in (Status.CHECK, Status.CHECKMATE) else None
        self.board.show(pos.board, last, alert)
        who = "黑方" if pos.side else "白方"
        self.turn.configure(text=f"{who}{STATES[frame.state]}   ·   {self.index}/{len(self.frames)-1}")
        self.line.selection_clear(0, "end")
        self.line.selection_set(self.index)
        self.line.see(self.index)
        self.update_replies()

    def flip(self):
        self.board.flipped = not self.board.flipped
        self.board.draw()

    def copy(self):
        if self.frames:
            self.root.clipboard_clear()
            self.root.clipboard_append(to_fen(self.frames[self.index].position))

    def pause(self):
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        self.play_button.configure(text="播放")

    def toggle(self):
        if self.timer is not None or len(self.frames) < 2:
            self.pause()
            return
        if self.index == len(self.frames)-1:
            self.jump(0)
        self.play_button.configure(text="暂停")
        self.timer = self.root.after(850, self.step)

    def step(self):
        self.timer = None
        self.jump(self.index+1, auto=True)
        if self.index < len(self.frames)-1:
            self.timer = self.root.after(850, self.step)
        else:
            self.pause()

    def edit(self, blank=False):
        from .editor import Editor
        self.pause()
        self.cancel()
        pos = self.frames[self.index].position if self.frames and not blank else None
        Editor(self.root, pos, self.apply_editor)

    def apply_editor(self, fen):
        self.fen.set(fen)
        self.load()

    def close(self):
        if self.poll_id is None:
            return
        if self.analysis:
            self.analysis.close()
        self.pause()
        self.root.after_cancel(self.poll_id)
        self.poll_id = None
        self.jobs.close()
        # Release the callback and variables on Tk's thread, even if App stays in a cycle.
        self.fen.trace_remove("write", self.fen_trace)
        self.fen = self.difficulty_enabled = None
        self.root.destroy()


def main(*, self_test=False):
    root = tk.Tk()
    if self_test:
        root.withdraw()
    if root.tk.call("tk", "windowingsystem") == "win32":
        root.iconbitmap(default=str(Path(__file__).with_name("knight.ico")))
    app = App(root)
    if self_test:
        from .self_test import check_installation
        try:
            check_installation(app)
        finally:
            app.close()
    else:
        root.mainloop()
