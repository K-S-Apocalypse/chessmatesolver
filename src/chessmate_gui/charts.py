"""Canvas charts for the original position. All geometry uses logical pixels."""
import tkinter as tk

from chessmate.notation import to_san, to_score
from .layout import FONT, GREEN, HEADER, INK, LINE, MINT, MUTED, WHITE


class Chart(tk.Canvas):
    def __init__(self, parent, height):
        self.scale = parent.winfo_fpixels("1i") / 96
        super().__init__(parent, bg=WHITE, height=self.px(height), width=self.px(752),
                         highlightthickness=0)
        self.pack(fill="x")

    def px(self, n):
        return round(n * self.scale)

    def text(self, x, y, value, color=INK, size=10, bold=False, anchor="w"):
        self.create_text(self.px(x), self.px(y), anchor=anchor, fill=color, text=value,
                         font=(FONT, size, "bold" if bold else "normal"))

    def rect(self, x, y, w, h, fill):
        self.create_rectangle(self.px(x), self.px(y), self.px(x+w), self.px(y+h),
                              fill=fill, outline="")

    def bar(self, x, y, width, fraction, color):
        self.rect(x, y-5, width, 10, "#e6eeeb")
        if fraction:
            self.rect(x, y-5, max(2, width*fraction), 10, color)

    def bind_rounds(self, rows, select):
        """Bind once per chart. Redrawing a selection must not register more Tcl callbacks."""
        def clicked(event):
            i = int((event.y/self.scale - 35)//39)
            if 0 <= i < len(rows):
                select(i)

        self.configure(cursor="hand2")
        self.bind("<Button-1>", clicked)

    def rounds(self, rows, selected):
        self.delete("all")
        for x, title in [(16, "搜索深度"), (160, "访问节点"), (394, "截断"),
                         (481, "缓存命中"), (590, "耗时 / ms"), (672, "结论")]:
            self.text(x, 18, title, MUTED, 9, anchor="w" if x in (16, 672) else "e")
        maximum = max(r.nodes for r in rows)
        for i, r in enumerate(rows):
            y = 54 + i*39
            if i == selected:
                self.rect(0, y-19, 752, 38, MINT)
                self.rect(0, y-19, 4, 38, GREEN)
            self.text(16, y, f"{r.depth} 半着", GREEN, bold=True)
            self.text(160, y, f"{r.nodes:,}", anchor="e")
            self.bar(177, y, 142, r.nodes / maximum, GREEN)
            for x, value in [(394, f"{r.cutoffs:,}"), (481, f"{r.hits:,}"),
                             (590, f"{r.seconds*1000:,.2f}")]:
                self.text(x, y, value, anchor="e")
            self.text(672, y, "找到解" if r.solved else "未找到", GREEN if r.solved else MUTED)

    def branch(self, sample, position, rules):
        self.delete("all")
        pos = position.copy()
        path = to_score(pos, sample.path, rules) if sample.path else "起始局面"
        for move in sample.path:
            pos.make_move(move)
        self.text(376, 20, f"{path}    ·    {'黑' if pos.side else '白'}方走子",
                  HEADER, 11, True, "center")
        # Show the edge that caused the cutoff, even for a very long sibling list.
        n = sample.tried
        groups = []
        if n > 2:
            groups.append((f"前 {n-2} 着", "已搜索", MINT, GREEN))
        for i in range(max(0, n-2), n):
            trigger = i == n-1 and sample.skipped
            groups.append((to_san(pos, sample.moves[i], rules), "触发截断" if trigger else "已搜索",
                           GREEN if trigger else MINT, WHITE if trigger else GREEN))
        for move in sample.moves[n:n+2]:
            groups.append((to_san(pos, move, rules), "跳过", "#f9e9d0", "#8d5311"))
        if sample.skipped > 2:
            groups.append((f"另 {sample.skipped-2} 着", "跳过", "#f9e9d0", "#8d5311"))
        gap = min(158, 744/len(groups))
        for i, (name, label, bg, color) in enumerate(groups):
            x = 376 + (i-(len(groups)-1)/2)*gap
            self.create_line(*(self.px(v) for v in (376, 36, 376, 51, x, 51, x, 70)),
                             fill="#b77929" if label == "跳过" else "#6f9e8e",
                             width=self.px(1.5), dash=(4, 3) if label == "跳过" else None)
            self.rect(x-gap/2+5, 70, gap-10, 57, bg)
            self.text(x, 87, name, color, 11, True, "center")
            self.text(x, 111, label, color, 9, anchor="center")
        note = (f"α = {sample.alpha} ≥ β = {sample.beta}，其余 {sample.skipped} 个候选无需再搜。"
                if sample.skipped else "当前节点的候选均已搜索，没有跳过分支。")
        self.text(376, 151, note, MUTED, 10, anchor="center")

    def comparisons(self, rows):
        self.delete("all")
        for x, title in [(16, "配置"), (175, "耗时 / ms"), (506, "访问节点"),
                         (609, "缓存命中"), (699, "结论")]:
            self.text(x, 20, title, MUTED, 9, anchor="w" if x == 16 else "e")
        longest = max((r.seconds for r in rows if r.hits is not None), default=0)
        for i, r in enumerate(rows):
            y = 64 + i*49
            self.rect(12, y-25, 728, 1, LINE)
            self.text(16, y, r.label, bold=True)
            if r.hits is None:
                self.text(175, y, "超过 3 秒，未完成", "#985911")
                continue
            self.text(175, y, f"{r.seconds*1000:,.2f}", anchor="e")
            self.bar(192, y, 194, r.seconds / longest if longest else 0, GREEN)
            self.text(506, y, f"{r.nodes:,}", anchor="e")
            self.text(609, y, f"{r.hits:,}", anchor="e")
            self.text(699, y, "一致", GREEN, anchor="e")
