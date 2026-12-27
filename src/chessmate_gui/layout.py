"""Desktop layout. Widget callbacks and job lifetimes live in App."""
from tkinter import ttk
import tkinter as tk

from .board import Board, GREEN, INK, PAPER

HEADER = "#15372f"
WHITE = "#ffffff"
LINE = "#d8e3de"
MUTED = "#526d64"
MINT = "#e2f2e9"
GOLD = "#ffcf7a"
FONT = "Microsoft YaHei UI"


def theme(root, px):
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=(FONT, 10), background=WHITE, foreground=INK,
                    bordercolor=LINE, lightcolor=WHITE, darkcolor=LINE)
    root.option_add("*TCombobox*Listbox.font", "{Microsoft YaHei UI} 10")
    root.option_add("*TCombobox*Listbox.selectBackground", GREEN)
    style.configure("TButton", width=0, relief="flat", padding=(px(9), px(5)),
                    background="#edf3f0", borderwidth=0, focuscolor=GREEN)
    for name, normal, hover, pressed, fg in (
        ("TButton", "#edf3f0", "#d9ebe2", "#c4ded0", INK),
        ("Go.TButton", GREEN, "#0d7658", "#08533f", WHITE),
        ("Header.TButton", GOLD, "#ffdeaa", "#e5b360", HEADER),
    ):
        style.configure(name, background=normal, foreground=fg, focuscolor=fg,
                        bordercolor=normal, lightcolor=normal, darkcolor=normal)
        style.map(name, foreground=[("disabled", "#879790")],
                  background=[("disabled", "#edf1ef"), ("pressed", pressed), ("active", hover)])
    for name in ("Go.TButton", "Header.TButton"):
        style.configure(name, font=(FONT, 10, "bold"), padding=(px(14), px(7)))
    style.configure("Rating.Toolbutton", background="#edf3f0", foreground=MUTED,
                    font=(FONT, 10, "bold"), padding=(px(9), px(4)), borderwidth=0)
    style.map("Rating.Toolbutton", background=[("selected", GREEN), ("active", MINT)],
              foreground=[("disabled", "#a4b4ae"), ("selected", WHITE)], relief=[("selected", "flat")])
    for name in ("TCombobox", "TEntry"):
        style.configure(name, fieldbackground=WHITE, padding=px(5), arrowsize=px(13),
                        arrowcolor=GREEN, bordercolor=LINE, darkcolor=LINE, lightcolor=WHITE)
        style.map(name, fieldbackground=[("disabled", "#f4f6f5"), ("readonly", WHITE)],
                  foreground=[("disabled", MUTED), ("readonly", INK)],
                  selectbackground=[("readonly", WHITE)], selectforeground=[("readonly", INK)],
                  bordercolor=[("focus", GREEN), ("active", "#8fb3a1")])
    style.configure("TSeparator", background=LINE)


def build(app, root, scale, rules, unlimited):
    def px(n):
        return round(n * scale)

    def card(parent):
        return tk.Frame(parent, bg=WHITE, highlightthickness=1, highlightbackground=LINE)

    def label(parent, text, size=10, color=INK, bold=False, **kwargs):
        return tk.Label(parent, text=text, fg=color, bg=parent.cget("bg"), bd=0,
                        font=(FONT, size, "bold" if bold else "normal"), **kwargs)

    def button(parent, text, action, style="TButton", **kwargs):
        return ttk.Button(parent, text=text, command=action, style=style, cursor="hand2", **kwargs)

    theme(root, px)
    header = tk.Frame(root, bg=HEADER, padx=px(22), pady=px(11))
    header.pack(fill="x")
    tk.Label(header, text="♞", font=("Segoe UI Symbol", 23), fg=GOLD,
             bg=HEADER).pack(side="left")
    tk.Label(header, text="ChessMateSolver", font=("Segoe UI", 17, "bold"),
             bg=HEADER, fg=WHITE).pack(side="left", padx=(px(6), px(13)))
    label(header, "三步将杀", 10, "#b8d9ca").pack(side="left")
    button(header, "＋  新建摆棋", lambda: app.edit(blank=True), "Header.TButton").pack(
        side="right", padx=(px(14), 0))
    titles = [f"{n:02}   {p.title}  ·  {p.limit} 步内  ·  {'黑' if p.fen.split()[1]=='b' else '白'}先"
              for n, p in enumerate(app.library, 1)]
    box = app.library_box = ttk.Combobox(header, state="readonly", values=titles, width=32)
    if not titles:
        box.set("题库不可用，仍可自定义输入")
        box.configure(state="disabled")
    else:
        box.set("选择示例题目")
    box.pack(side="right")
    box.bind("<<ComboboxSelected>>", app.choose)
    label(header, "题库", 10, WHITE).pack(side="right", padx=px(10))

    bar = tk.Frame(root, bg=WHITE, padx=px(24), pady=px(10))
    bar.pack(fill="x")
    label(bar, "FEN 或坐标", 10, INK, True).pack(side="left", padx=(0, px(14)))
    entry = ttk.Entry(bar, textvariable=app.fen, font=("Consolas", 11))
    entry.pack(side="left", expand=True, fill="x")
    entry.bind("<Return>", lambda event: app.load())
    button(bar, "加载局面", app.load).pack(side="left", padx=(px(10), 0))

    body = tk.Frame(root, bg=PAPER, padx=px(18), pady=px(14))
    body.pack(fill="both", expand=True)
    side = tk.Frame(body, bg=PAPER, width=px(348))
    side.pack(side="right", fill="y", padx=(px(14), 0))
    side.pack_propagate(False)
    left = card(body)
    left.pack(side="left", fill="both", expand=True)
    tools = tk.Frame(left, bg=WHITE)
    tools.pack(fill="x", padx=px(16), pady=(px(11), px(4)))
    app.turn = label(tools, "", 11, GREEN, True)
    app.turn.pack(side="left")
    for title, action in (("编辑局面", app.edit), ("翻转", app.flip), ("复制 FEN", app.copy)):
        button(tools, title, action).pack(side="right", padx=(px(5), 0))
    app.analysis_button = button(tools, "搜索分析", app.open_analysis)
    app.analysis_button.pack(side="right", padx=(px(5), 0))

    controls = tk.Frame(left, bg=WHITE)
    controls.pack(side="bottom", pady=(px(4), px(12)))
    for title, action in [("起点", lambda: app.jump(0)), ("上一步", lambda: app.jump(app.index - 1)),
                          ("播放", app.toggle), ("下一步", lambda: app.jump(app.index + 1)),
                          ("终点", lambda: app.jump(len(app.frames) - 1))]:
        play = title == "播放"
        item = button(controls, title, action, "Go.TButton" if play else "TButton", width=6)
        item.pack(side="left", padx=px(3))
        if play:
            app.play_button = item
    app.board = Board(left)
    app.board.pack(fill="both", expand=True, padx=px(6))
    app.board.configure(bg=WHITE)

    settings = card(side)
    settings.configure(padx=px(15), pady=px(12))
    settings.pack(fill="x")
    heading = tk.Frame(settings, bg=WHITE)
    heading.pack(fill="x")
    label(heading, "求解设置", 12, INK, True).pack(side="left")
    app.rating_toggle = ttk.Checkbutton(heading, text="评估难度   关", style="Rating.Toolbutton",
        variable=app.difficulty_enabled, command=app.toggle_rating, cursor="hand2")
    app.rating_toggle.pack(side="right")
    inputs = tk.Frame(settings, bg=WHITE)
    inputs.pack(fill="x", pady=(px(7), px(12)))

    def choice(col, title, values, index, weight):
        inputs.columnconfigure(col, weight=weight, uniform="selection")
        margin = (px(7) if col else 0, 0)
        label(inputs, title, 9, MUTED).grid(row=0, column=col, sticky="w", padx=margin, pady=(0, px(3)))
        field = ttk.Combobox(inputs, state="readonly", values=values, width=1)
        field.grid(row=1, column=col, sticky="ew", padx=margin)
        field.current(index)
        field.bind("<<ComboboxSelected>>", app.settings_changed)
        return field

    app.depth = choice(0, "步数上限", (1, 2, 3), 2, 22)
    app.rules = choice(1, "走子规则", tuple(rules), 0, 50)
    app.limit = choice(2, "限时（秒）", (1, 5, 10, 30, 60, 120, unlimited), 3, 28)
    actions = tk.Frame(settings, bg=WHITE)
    actions.pack(fill="x")
    app.go = button(actions, "开始求解", app.solve, "Go.TButton")
    app.go.pack(side="left", fill="x", expand=True)
    app.stop = button(actions, "停止", app.cancel, width=8)
    app.stop.pack(side="right", fill="y", padx=(px(8), 0))

    result = tk.Frame(side, bg=MINT, padx=px(16), pady=px(10))
    result.pack(fill="x", pady=px(10))
    app.message = label(result, "", 12, GREEN, True, wraplength=px(311), justify="left")
    app.message.pack(anchor="w")
    app.scope = label(result, "", 9, INK, wraplength=px(310))
    app.stats = label(result, "", 9, MUTED, wraplength=px(310), justify="left")
    rating_row = tk.Frame(result, bg=MINT)
    rating_row.pack(side="bottom", fill="x")
    app.rating_label = label(rating_row, "", 10, GREEN, justify="left")
    app.rating_details = button(rating_row, "评分依据", app.show_rating)

    moves = card(side)
    moves.pack(fill="both", expand=True)
    moves.configure(padx=px(15), pady=px(11))
    title = tk.Frame(moves, bg=WHITE)
    title.pack(fill="x")
    label(title, "主线棋谱", 12, INK, True).pack(side="left")
    app.first_button = button(title, "全部首着", lambda: app.open_analysis("first"))
    app.first_button.pack(side="right")
    reply_row = tk.Frame(moves, bg=WHITE)
    reply_row.pack(side="bottom", fill="x")
    label(reply_row, "防守分支", 10, INK, True).pack(side="left", padx=(0, px(12)))
    app.reply = ttk.Combobox(reply_row, state="disabled", width=1)
    app.reply.pack(fill="x", expand=True)
    app.reply.bind("<<ComboboxSelected>>", app.vary)
    app.line = tk.Listbox(moves, font=("Consolas", 12), highlightthickness=0, height=6,
                          relief="flat", selectbackground=GREEN, exportselection=False,
                          activestyle="none", fg=INK, bg=WHITE, cursor="hand2")
    app.line.pack(expand=True, fill="both", pady=px(6))
    app.line.bind("<<ListboxSelect>>", app.select)
    app.empty_line = label(moves, "棋谱将在求解后显示", 10, MUTED)
