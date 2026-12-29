"""Modal exploration of the original solve. Optional work runs off the Tk thread."""
from threading import Event
import tkinter as tk
from tkinter import ttk

from chessmate import SearchStopped, shortest_lines, to_san, to_score
from .charts import Chart
from .layout import FONT, GREEN, HEADER, INK, MINT, MUTED, WHITE
from .model import compare


class Analysis(tk.Toplevel):
    def __init__(self, app, page):
        super().__init__(app.root, bg=WHITE)
        self.app = app
        self.title("搜索分析 · ChessMateSolver")
        self.protocol("WM_DELETE_WINDOW", self.close)
        self.bind("<Escape>", lambda e: self.close())
        self.resizable(False, False)
        self.scale = self.winfo_fpixels("1i") / 96
        self.position = app.frames[0].position.copy()
        self.rules = app.active_rules
        self.result = app.root_result
        self.future = self.timer = None
        self.buttons = {}
        header = tk.Frame(self, bg=HEADER, padx=self.px(20), pady=self.px(12))
        header.pack(fill="x")
        for key, title in [("search", "搜索过程"), ("first", "最短首着"), ("compare", "配置对比")]:
            b = ttk.Button(header, text=title, command=lambda k=key: self.show(k), cursor="hand2")
            b.pack(side="left", padx=self.px(4))
            self.buttons[key] = b
        if not self.result.solved:
            self.buttons["first"].state(["disabled"])
        summary = (f"{self.result.mate_in} 步强制将杀" if self.result.solved
                   else f"{self.result.depth} 步内无解")
        self.summary = tk.Label(header, fg=WHITE, bg=HEADER, font=(FONT, 10),
                                text=app.result_text(f"原局面   /   {app.rules.get().split()[0]}   /   {summary}"))
        self.summary.pack(side="right")
        self.body = tk.Frame(self, bg=WHITE, width=self.px(752), height=self.px(470))
        self.body.pack(padx=self.px(22), pady=self.px(12))
        self.body.pack_propagate(False)
        footer = tk.Frame(self, bg=MINT, padx=self.px(22), pady=self.px(9))
        footer.pack(fill="x")
        self.note = tk.Label(footer, fg=GREEN, bg=MINT, font=(FONT, 9))
        self.note.pack(side="left")
        ttk.Button(footer, text="关闭", command=self.close).pack(side="right")
        self.action = ttk.Button(footer, style="Go.TButton", cursor="hand2",
                                 command=lambda: self.action_callback())
        self.action.pack(side="right", padx=self.px(10))
        self.show(page)
        self.update_idletasks()
        if app.root.winfo_viewable():
            self.transient(app.root)
            x = app.root.winfo_rootx() + (app.root.winfo_width()-self.winfo_width())//2
            y = app.root.winfo_rooty() + (app.root.winfo_height()-self.winfo_height())//2
            self.geometry(f"+{max(0,x)}+{max(0,y)}")
        self.grab_set()

    def px(self, n):
        return round(n * self.scale)

    def label(self, text, size=10, color=MUTED, bold=False):
        item = tk.Label(self.body, text=text, fg=color, bg=WHITE, anchor="w", justify="left",
                        font=(FONT, size, "bold" if bold else "normal"))
        item.pack(fill="x", pady=self.px(2))
        return item

    def show(self, page):
        self.stop(retry=False)
        self.page = page
        for key, button in self.buttons.items():
            button.configure(style="Header.TButton" if key == page else "TButton")
        for child in self.body.winfo_children():
            child.destroy()
        self.action.pack_forget()
        if page == "search":
            self.search()
        elif page == "first":
            self.first()
        else:
            self.comparison()

    def search(self):
        rows = self.app.trace.rounds
        cuts = sum(r.cutoffs for r in rows)
        self.label(f"{self.result.nodes:,} 个节点      {cuts:,} 次截断      "
                   f"{self.result.tt_hits:,} 次缓存命中", 13, INK, True)
        self.chart = Chart(self.body, 35+len(rows)*39)
        self.chart.bind_rounds(rows, self.select_round)
        bar = tk.Frame(self.body, bg=WHITE)
        bar.pack(fill="x", pady=(self.px(9), 0))
        self.sample_title = tk.Label(bar, bg=WHITE, fg=INK, font=(FONT, 11, "bold"))
        self.sample_title.pack(side="left")
        for title, step in [("下一例", 1), ("上一例", -1)]:
            ttk.Button(bar, text=title, command=lambda d=step: self.sample(d)).pack(
                side="right", padx=self.px(3))
        self.tree = Chart(self.body, 170)
        self.detail = self.label("", 9)
        self.label("α 是当前一方已能保证的分数下界。达到对手可接受的上限 β 后，继续搜索不会改变上层选择。", 9)
        self.select_round(len(rows)-1)
        self.note.configure(text="点击深度行切换轮次。每轮最多展示 8 个实际搜索节点的局部树。")

    def select_round(self, index):
        rows = self.app.trace.rounds
        self.chart.rounds(rows, index)
        self.row = row = rows[index]
        self.detail.configure(text=f"本轮合计跳过 {row.skipped:,} 个直接候选。"
                              f"访问量含主线重建的 {row.replay_nodes:,} 个节点，截断只计实际跳过候选的情况。")
        self.example = 0
        self.sample(0)

    def sample(self, step):
        examples = self.row.samples
        if not examples:
            self.tree.delete("all")
            self.sample_title.configure(text="本轮没有展开可展示的分支")
            return
        self.example = (self.example + step) % len(examples)
        self.sample_title.configure(text=f"局部搜索树    /    {self.row.depth} 半着    ·    "
                                    f"{self.example+1} / {len(examples)}")
        self.tree.branch(examples[self.example], self.position, self.rules)

    def first(self):
        self.label("通往最短将杀的所有首着", 14, INK, True)
        self.label("每种首着展示一条对手尽力拖延的主线。双击一行，回到棋盘查看该变化。")
        if not self.app.first_lines:
            limit = self.app.limit.get()
            self.run(shortest_lines, "正在检查其他合法首着…", time_limit=int(limit) if limit.isdigit() else None)
            return
        lines = self.app.first_lines
        self.label(f"共 {len(lines)} 种首着    ·    每条主线均为 {self.result.mate_in} 步将杀", 11, GREEN, True)
        holder = tk.Frame(self.body, bg=WHITE)
        holder.pack(fill="both", expand=True, pady=self.px(10))
        style = ttk.Style(self)
        style.configure("Lines.Treeview", rowheight=self.px(38), font=("Consolas", 12))
        style.map("Lines.Treeview", background=[("selected", GREEN)], foreground=[("selected", WHITE)])
        table = self.table = ttk.Treeview(holder, columns=("first", "uci", "score"), show="headings",
                                         style="Lines.Treeview", selectmode="browse")
        for col, name, width in [("first", "首着", 116), ("uci", "坐标", 100), ("score", "最强防守主线", 490)]:
            table.heading(col, text=name, anchor="w")
            table.column(col, width=self.px(width), minwidth=1)
        scroll = ttk.Scrollbar(holder, command=table.yview)
        scroll.pack(side="right", fill="y")
        table.configure(yscrollcommand=scroll.set)
        table.pack(side="left", fill="both", expand=True)
        for i, line in enumerate(lines):
            san = to_san(self.position, line[0], self.rules)
            table.insert("", "end", iid=str(i), values=(san, line[0].to_uci(), to_score(self.position, line, self.rules)))
            if line[0] == self.app.frames[1].move:
                table.selection_set(str(i))
                table.focus(str(i))
                table.see(str(i))
        table.bind("<Double-1>", lambda e: self.apply() if table.identify_row(e.y) else None)
        table.bind("<Return>", lambda e: self.apply())
        self.note.configure(text="切换首着只改变回放。搜索统计与难度仍依据原主线。")
        self.set_action("在棋盘查看", self.apply)

    def apply(self):
        selected = self.table.selection()
        if selected:
            self.app.choose_first(self.app.first_lines[int(selected[0])])
            self.close()

    def comparison(self):
        self.label("同一局面，逐项开启优化", 14, INK, True)
        self.label(f"每组独立搜索至 {self.result.depth} 步上限，限时 3 秒。各组均含主线重建，计时不含难度分析。")
        if self.app.measurements:
            Chart(self.body, 292).comparisons(self.app.measurements)
        self.label("全宽搜索会尝试全部合法着法。排序与缓存本身也耗时，节点更少的配置可能更慢。")
        self.label("末手筛选仅在第三轮启用。超时组未完成，不能据此判断无解。")
        self.note.configure(text="单次实测受机器负载影响。每组均与原求解结论核对。")
        self.set_action("重新对比" if self.app.measurements else "开始对比",
                        lambda: self.run(compare, "正在依次测量 5 组配置，最多约 15 秒…"))

    def set_action(self, label, callback):
        # 注册一次 Tcl 命令即可，避免反复切页时积累旧回调。
        self.action_callback = callback
        self.action.configure(text=label)
        self.action.pack(side="right", padx=self.px(10))

    def run(self, calculate, message, **kwargs):
        self.cancel = Event()
        self.note.configure(text=message)
        self.future = self.app.jobs.pool.submit(calculate, self.position.copy(), self.result,
                                                self.rules, cancel=self.cancel, **kwargs)
        self.set_action("停止", self.stop)
        self.timer = self.after(50, self.poll)

    def poll(self):
        self.timer = None
        if not self.future.done():
            self.timer = self.after(50, self.poll)
            return
        task, self.future = self.future, None
        try:
            data = task.result()
        except SearchStopped:
            self.retry("分析超时，未确定全部首着。原主线已保留。")
        except Exception as exc:
            self.retry(f"分析失败，{str(exc)[:40]}")
        else:
            if self.page == "first":
                self.app.first_lines = data
                self.app.first_button.configure(text=f"全部首着  ·  {len(data)}")
            else:
                self.app.measurements = data
            self.show(self.page)

    def retry(self, message):
        self.note.configure(text=message)
        if self.page == "first":
            self.set_action("重新分析", lambda: self.show("first"))
        else:
            self.set_action("重新对比", lambda: self.run(compare, "正在重新测量…"))

    def stop(self, *, retry=True):
        if self.future is not None:
            self.cancel.set()
            self.future.cancel()
            self.future = None
            self.after_cancel(self.timer)
            self.timer = None
            if retry:
                self.retry("分析已停止，原主线已保留。")

    def close(self):
        self.destroy()

    def destroy(self):
        self.stop(retry=False)
        self.action_callback = None
        self.app.analysis = None
        super().destroy()
