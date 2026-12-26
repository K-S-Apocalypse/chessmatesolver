"""Resizable board shared by the solver and the position editor."""
import tkinter as tk

from chessmate.constants import BLACK, PIECE_TO_UNICODE

PAPER = "#eef2ef"
INK = "#192e2a"
GREEN = "#10664f"
SQUARES = ("#f5ecd6", "#779b87")


class Board(tk.Canvas):
    def __init__(self, parent, size=470):
        scale = parent.winfo_fpixels("1i") / 96
        self.margin = round(18 * scale)
        size = round(size * scale)
        super().__init__(parent, width=size, height=size, bg=PAPER, highlightthickness=0)
        self.flipped = False
        self.cells = None
        self.last = ()
        self.alert = None
        self.bind("<Configure>", self.draw)

    def show(self, cells, last=(), alert=None):
        self.cells, self.last, self.alert = cells, last, alert
        self.draw()

    def geometry_info(self):
        w, h = self.winfo_width(), self.winfo_height()
        step = max(1, (min(w, h) - 2 * self.margin) // 8)
        return w // 2 - 4 * step, h // 2 - 4 * step, step

    def square(self, r, c):
        return (7-r, 7-c) if self.flipped else (r, c)

    def locate(self, x, y):
        left, top, step = self.geometry_info()
        row, col = (y-top)//step, (x-left)//step
        if 0 <= row < 8 and 0 <= col < 8:
            return self.square(row, col)

    def draw(self, event=None):
        if self.cells is None:
            return
        self.delete("all")
        left, top, step = self.geometry_info()
        font = ("Segoe UI Symbol", -max(1, int(step * .86)))
        for i in range(8):
            r, c = self.square(i, i)
            self.create_text(left-self.margin/2, top+(i+.5)*step, text=8-r, fill="#536b63", font=("Segoe UI", 9, "bold"))
            self.create_text(left+(i+.5)*step, top+8*step+self.margin/2, text="abcdefgh"[c], fill="#536b63", font=("Segoe UI", 9, "bold"))
            for j in range(8):
                row, col = self.square(i, j)
                x, y = left+j*step, top+i*step
                color = SQUARES[(i+j) % 2]
                if (row, col) in self.last:
                    color = ("#f6da76", "#e5bd55")[(i+j) % 2]
                if (row, col) == self.alert:
                    color = "#ee8375"
                self.create_rectangle(x, y, x+step, y+step, fill=color, outline="")
                piece = self.cells[row][col]
                if piece:
                    center = x+step/2, y+step/2
                    if not piece & BLACK:
                        self.create_text(*center, text=PIECE_TO_UNICODE[piece | BLACK],
                                         fill="white", font=font)
                    self.create_text(*center, text=PIECE_TO_UNICODE[piece],
                                     fill="#142322", font=font)
