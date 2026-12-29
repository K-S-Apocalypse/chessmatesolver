"""FEN（Forsyth-Edwards Notation）解析与序列化。

FEN 是国际象棋局面的标准文本表示，一行六段、空格分隔：

    rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1
    └──────────── ①棋盘 ────────────┘ │ └─③─┘ │ │ └⑥┘
                                    ②走子方  ④过路兵 ⑤半步计数

① 棋盘：8 段以 '/' 分隔，从第 8 横线到第 1 横线；大写为白子、小写为黑子，
   数字 n 表示连续 n 个空格。
② 走子方：'w' 或 'b'。
③ 易位权：'-' 或 KQkq 的子集（K 白短、Q 白长、k 黑短、q 黑长）。
④ 过路兵目标格：'-' 或格名。**只记录目标格，不保证真的有兵能吃**——这是 FEN
   规范的通行约定，本项目遵循它（见 to_fen 的说明）。
⑤ 半步计数：距上次吃子或推兵过去了多少个半着，用于五十步规则。
⑥ 全步数：从 1 开始，黑方走完一手后加一。

⑤⑥ 允许省略（不少题库只给前四段），此时取默认值 0 与 1。它们不参与局面相等性
判定与 Zobrist 键，因为不影响合法着法集合。

校验采取「宽进严出」：能明确判定为非法的输入一律抛 FenError 并给出可读信息，
因为作业评分明确要求覆盖异常输入；对规范未强制的部分（如过路兵格是否真有兵可吃）
则不做额外限制。
"""

from __future__ import annotations

import sys
from typing import Optional

from .constants import (
    BLACK,
    BOARD_SIZE,
    CASTLE_ALL,
    CASTLE_BLACK_KINGSIDE,
    CASTLE_BLACK_QUEENSIDE,
    CASTLE_NONE,
    CASTLE_WHITE_KINGSIDE,
    CASTLE_WHITE_QUEENSIDE,
    CHAR_TO_PIECE,
    EMPTY,
    FILES,
    PIECE_TO_CHAR,
    RANKS,
    WHITE,
)
from .position import Position

START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

CASTLE_CHAR_TO_BIT = {
    "K": CASTLE_WHITE_KINGSIDE,
    "Q": CASTLE_WHITE_QUEENSIDE,
    "k": CASTLE_BLACK_KINGSIDE,
    "q": CASTLE_BLACK_QUEENSIDE,
}
CASTLE_BIT_TO_CHAR = ((CASTLE_WHITE_KINGSIDE, "K"), (CASTLE_WHITE_QUEENSIDE, "Q"),
                      (CASTLE_BLACK_KINGSIDE, "k"), (CASTLE_BLACK_QUEENSIDE, "q"))

# 过路兵目标格所在的横线：白方走子说明黑方刚双步推兵，目标格在第 6 横线；反之在第 3 横线。
EP_ROW_FOR_SIDE = {WHITE: RANKS.index("6"), BLACK: RANKS.index("3")}


class FenError(ValueError):
    """FEN 字符串非法。继承 ValueError，便于调用方统一按值错误处理。"""


def parse_fen(fen: str) -> Position:
    """解析 FEN 字符串为 Position。任何非法输入都抛 FenError。"""
    if not isinstance(fen, str):
        raise FenError(f"FEN 必须是字符串，收到 {type(fen).__name__}")
    text = fen.strip()
    if not text:
        raise FenError("FEN 为空")

    fields = text.split()
    if not 4 <= len(fields) <= 6:
        raise FenError(f"FEN 应有 4 到 6 段，实际 {len(fields)} 段: {text!r}")

    board = _parse_board(fields[0])
    side = _parse_side(fields[1])
    castling = _parse_castling(fields[2])
    ep_square = _parse_ep_square(fields[3], side)
    halfmove = _parse_counter(fields[4], "半步计数", minimum=0) if len(fields) >= 5 else 0
    fullmove = _parse_counter(fields[5], "全步数", minimum=1) if len(fields) >= 6 else 1

    # Position 构造时会校验「每方恰好一个王」，此处无需重复
    return Position(board, side, castling, ep_square, halfmove, fullmove)


def to_fen(position: Position) -> str:
    """把 Position 序列化为规范六段 FEN（易位权按 KQkq 顺序输出）。"""
    rows = []
    for row in range(BOARD_SIZE):
        line = []
        empty_run = 0
        for col in range(BOARD_SIZE):
            piece = position.board[row][col]
            if piece == EMPTY:
                empty_run += 1
                continue
            if empty_run:
                line.append(str(empty_run))
                empty_run = 0
            line.append(PIECE_TO_CHAR[piece])
        if empty_run:
            line.append(str(empty_run))
        rows.append("".join(line))

    side_char = "w" if position.side == WHITE else "b"
    castling_text = "".join(ch for bit, ch in CASTLE_BIT_TO_CHAR if position.castling & bit) or "-"
    ep_text = "-" if position.ep_square is None else _format_square(*position.ep_square)
    return (
        f"{'/'.join(rows)} {side_char} {castling_text} {ep_text} "
        f"{position.halfmove} {position.fullmove}"
    )


# --- 各段解析 -------------------------------------------------------------

def _parse_board(field: str) -> list[list[int]]:
    rows = field.split("/")
    if len(rows) != BOARD_SIZE:
        raise FenError(f"棋盘段应有 {BOARD_SIZE} 行（以 '/' 分隔），实际 {len(rows)} 行: {field!r}")

    board: list[list[int]] = []
    for row_index, row_text in enumerate(rows):
        if not row_text:
            raise FenError(f"第 {RANKS[row_index]} 横线的描述为空")
        if len(row_text) > BOARD_SIZE:
            raise FenError(f"第 {RANKS[row_index]} 横线的描述超过 {BOARD_SIZE} 格")
        cells: list[int] = []
        for index, ch in enumerate(row_text):
            if ch in "12345678":
                if index and row_text[index - 1] in "12345678":
                    raise FenError(f"第 {RANKS[row_index]} 横线含连续数字，请合并相邻空格")
                cells.extend([EMPTY] * int(ch))
            elif ch in CHAR_TO_PIECE:
                cells.append(CHAR_TO_PIECE[ch])
            else:
                raise FenError(
                    f"棋盘段含非法字符 {ch!r}（第 {RANKS[row_index]} 横线）；"
                    f"只允许 1-8 的空格数与棋子字符 {''.join(sorted(CHAR_TO_PIECE))}"
                )
        if len(cells) != BOARD_SIZE:
            raise FenError(
                f"第 {RANKS[row_index]} 横线展开后有 {len(cells)} 格，应为 {BOARD_SIZE} 格: {row_text!r}"
            )
        board.append(cells)
    return board


def _parse_side(field: str) -> int:
    if field == "w":
        return WHITE
    if field == "b":
        return BLACK
    raise FenError(f"走子方段应为 'w' 或 'b'，实际 {field!r}")


def _parse_castling(field: str) -> int:
    if field == "-":
        return CASTLE_NONE
    rights = CASTLE_NONE
    for ch in field:
        bit = CASTLE_CHAR_TO_BIT.get(ch)
        if bit is None:
            raise FenError(
                f"易位权段含非法字符 {ch!r}: {field!r}（只允许 KQkq 的组合或 '-'）"
            )
        if rights & bit:
            raise FenError(f"易位权段中 {ch!r} 重复出现: {field!r}")
        rights |= bit
    return rights & CASTLE_ALL


def _parse_ep_square(field: str, side: int) -> Optional[tuple[int, int]]:
    if field == "-":
        return None

    text = field.lower()
    if len(text) != 2 or text[0] not in FILES or text[1] not in RANKS:
        raise FenError(f"过路兵段应为 '-' 或形如 'e3' 的格名，实际 {field!r}")

    row, col = RANKS.index(text[1]), FILES.index(text[0])
    expected_row = EP_ROW_FOR_SIDE[side]
    if row != expected_row:
        who = "白" if side == WHITE else "黑"
        raise FenError(
            f"过路兵格 {text!r} 与走子方矛盾：{who}方走子时目标格必须在第 "
            f"{RANKS[expected_row]} 横线"
        )
    return (row, col)


def _parse_counter(field: str, label: str, minimum: int) -> int:
    # 为搜索中的计数进位预留一位，避免合法输入在生成后续 FEN 时超出解释器转换上限。
    limit = getattr(sys, "get_int_max_str_digits", lambda: 0)()
    if len(field) >= min(limit or 4300, 4300):
        raise FenError(f"{label}段数字过长，请检查输入。")
    # isascii() 是为了排除 '²'、'٩' 这类 isdigit() 为真但语义不符的 Unicode 数字
    if not (field.isascii() and field.isdigit()):
        raise FenError(f"{label}段应为非负整数，实际 {field!r}")
    try:
        value = int(field)
    except ValueError as exc:
        raise FenError(f"{label}段数字过长，请检查输入。") from exc
    if value < minimum:
        raise FenError(f"{label}段应 >= {minimum}，实际 {value}")
    return value


def _format_square(row: int, col: int) -> str:
    return FILES[col] + RANKS[row]
