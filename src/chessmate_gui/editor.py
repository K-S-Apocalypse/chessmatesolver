"""Edit a draft board; only publish it after validation."""
import tkinter as tk
from tkinter import ttk

from chessmate.constants import CHAR_TO_PIECE, PIECE_TO_UNICODE
from chessmate.fen import to_fen
from chessmate.position import Position
from .board import Board, PAPER
from .model import load_position


class Editor(tk.Toplevel):
    def __init__(self, parent, position, apply):
        super().__init__(parent, bg=PAPER)
        self.title("编辑局面  ·  ChessMateSolver")
        self.transient(parent)
        self.grab_set()
        self.publish = apply
        self.board = Board(self, size=420)
        self.board.pack(side="left", fill="both", expand=True, padx=8, pady=10)
        self.board.bind("<Button-1>", self.place)
        self.board.bind("<Button-3>", self.place)
        tools = ttk.Frame(self, padding=16)
        tools.pack(side="right", fill="y")
        ttk.Label(tools, text="摆棋", font=("Microsoft YaHei UI", 14, "bold")).pack(anchor="w", pady=(0, 6))
        ttk.Label(tools, text="选择棋子后左键放置，右键删除").pack(anchor="w")
        self.piece = tk.IntVar(self, value=CHAR_TO_PIECE["K"])
        for chars in ("KQRBNP", "kqrbnp"):
            row = ttk.Frame(tools)
            row.pack(pady=3)
            for char in chars:
                code = CHAR_TO_PIECE[char]
                tk.Radiobutton(row, text=PIECE_TO_UNICODE[code], variable=self.piece,
                               value=code, indicatoron=False, font=("Segoe UI Symbol", 18),
                               selectcolor="#ffcf7a", bg="#eef3f0", relief="flat", bd=1, cursor="hand2", width=2).pack(side="left")
        ttk.Button(tools, text="清空棋盘", command=self.clear).pack(fill="x", pady=6)
        self.side = tk.StringVar(self)
        row = ttk.Frame(tools)
        row.pack()
        for label, value in [("白先", "w"), ("黑先", "b")]:
            ttk.Radiobutton(row, text=label, variable=self.side, value=value).pack(side="left")
        self.fields = []
        for name in ("易位权 KQkq 或 -", "过路兵格或 -", "半步计数", "回合数"):
            row = ttk.Frame(tools)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=name).pack(side="left")
            var = tk.StringVar(self)
            ttk.Entry(row, textvariable=var, width=9).pack(side="right")
            self.fields.append(var)
        self.error = ttk.Label(tools, foreground="#9a3924", wraplength=round(self.winfo_fpixels("1i") * 2.5))
        self.error.pack(fill="x", pady=4)
        ttk.Button(tools, text="应用局面", command=self.commit, style="Go.TButton").pack(fill="x")
        self.clear()
        if position is not None:
            self.board.show([row[:] for row in position.board])
            _, side, *fields = to_fen(position).split()
            self.side.set(side)
            for var, text in zip(self.fields, fields):
                var.set(text)

    def clear(self):
        self.board.show([[0]*8 for _ in range(8)])
        self.side.set("w")
        for var, text in zip(self.fields, ("-", "-", "0", "1")):
            var.set(text)
        self.error.configure(text="")

    def place(self, event):
        square = self.board.locate(event.x, event.y)
        if square:
            r, c = square
            self.board.cells[r][c] = 0 if event.num == 3 else self.piece.get()
            self.board.draw()

    def commit(self):
        try:
            rows = to_fen(Position(self.board.cells)).split()[0]
            fields = [var.get().strip() for var in self.fields]
            if any(len(field.split()) != 1 for field in fields):
                raise ValueError("请填写所有字段，无易位权或过路兵格用 - 表示。")
            pos = load_position(" ".join([rows, self.side.get(), *fields]))
        except ValueError as exc:
            self.error.configure(text=str(exc)[:90])
            return
        self.publish(to_fen(pos))
        self.destroy()

    def destroy(self):
        # 窗口有循环引用。变量若留给垃圾回收，可能在搜索线程里析构并等待主线程，
        # 而关闭程序时主线程正等搜索线程结束，双方互等。这里当场释放。
        self.piece = self.side = None
        self.fields = []
        super().destroy()
