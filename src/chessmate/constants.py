"""棋子编码、棋盘几何与方向表。

棋子用单个小整数编码，而不是元组或字符串：本项目的性能瓶颈在着法生成的
内层循环，小整数的比较与数组索引在 CPython 下显著更快。

编码方案（关键性质：黑方 = 白方 + 8）：

    EMPTY        = 0
    白方 P N B R Q K = 1 2 3 4 5 6
    黑方 P N B R Q K = 9 10 11 12 13 14

于是：
    棋子类型 = p & 7      （1=P 2=N 3=B 4=R 5=Q 6=K）
    所属方   = p & 8      （0=WHITE 8=BLACK，与 side 字段同一套编码）
    换手     = side ^ 8

坐标约定：board[row][col]，row 0 = 第 8 横线（黑方底线），row 7 = 第 1 横线
（白方底线）；col 0 = a 线，col 7 = h 线。与 FEN 的行序一致，便于直接对照。
因此白兵向 row 递减方向推进，在 row 0 升变；黑兵相反，在 row 7 升变。
"""

from __future__ import annotations

EMPTY = 0

# --- 棋子类型（不含颜色） ---
PAWN = 1
KNIGHT = 2
BISHOP = 3
ROOK = 4
QUEEN = 5
KING = 6

# --- 走子方偏移：白 0、黑 8，可直接与棋子类型相加/XOR ---
WHITE = 0
BLACK = 8

# --- 具体棋子 ---
WHITE_PAWN = WHITE + PAWN
WHITE_KNIGHT = WHITE + KNIGHT
WHITE_BISHOP = WHITE + BISHOP
WHITE_ROOK = WHITE + ROOK
WHITE_QUEEN = WHITE + QUEEN
WHITE_KING = WHITE + KING

BLACK_PAWN = BLACK + PAWN
BLACK_KNIGHT = BLACK + KNIGHT
BLACK_BISHOP = BLACK + BISHOP
BLACK_ROOK = BLACK + ROOK
BLACK_QUEEN = BLACK + QUEEN
BLACK_KING = BLACK + KING

BOARD_SIZE = 8

# 白方/黑方兵的初始所在行与升变行（由坐标约定推出）
WHITE_PAWN_START_ROW = 6
BLACK_PAWN_START_ROW = 1
WHITE_PROMOTION_ROW = 0
BLACK_PROMOTION_ROW = 7

# 王车易位时王所在的行：白方底线 row 7，黑方底线 row 0
WHITE_HOME_ROW = 7
BLACK_HOME_ROW = 0

# --- 易位权位掩码：用一个 4 位整数表示，比集合更快且天然可哈希 ---
CASTLE_NONE = 0
CASTLE_WHITE_KINGSIDE = 1 << 0   # K：白方短易位
CASTLE_WHITE_QUEENSIDE = 1 << 1  # Q：白方长易位
CASTLE_BLACK_KINGSIDE = 1 << 2   # k：黑方短易位
CASTLE_BLACK_QUEENSIDE = 1 << 3  # q：黑方长易位
CASTLE_ALL = 0b1111


def is_empty(piece: int) -> bool:
    return piece == EMPTY


def piece_type(piece: int) -> int:
    """取出棋子类型（1..6），丢弃颜色位。EMPTY 返回 0。"""
    return piece & 7


def side_of(piece: int) -> int:
    """取出棋子所属方（WHITE=0 / BLACK=8）。EMPTY 的返回值无意义，调用方应先判空。"""
    return piece & 8


def is_white_piece(piece: int) -> bool:
    return piece != EMPTY and (piece & 8) == 0


def is_black_piece(piece: int) -> bool:
    return piece >= 9


def make_piece(side: int, ptype: int) -> int:
    """由走子方与棋子类型合成棋子编码。"""
    return side | ptype


def opposite(side: int) -> int:
    """换手：WHITE <-> BLACK。"""
    return side ^ BLACK


def is_sliding(ptype: int) -> bool:
    """象/车/后为滑动棋子，走法需沿方向逐格推进直到受阻。"""
    return ptype in (BISHOP, ROOK, QUEEN)


# --- 方向表：以 (d_row, d_col) 表示 ---

KNIGHT_DELTAS = (
    (-2, -1), (-2, 1), (-1, -2), (-1, 2),
    (1, -2), (1, 2), (2, -1), (2, 1),
)

KING_DELTAS = (
    (-1, -1), (-1, 0), (-1, 1),
    (0, -1), (0, 1),
    (1, -1), (1, 0), (1, 1),
)

BISHOP_DELTAS = ((-1, -1), (-1, 1), (1, -1), (1, 1))
ROOK_DELTAS = ((-1, 0), (1, 0), (0, -1), (0, 1))
QUEEN_DELTAS = BISHOP_DELTAS + ROOK_DELTAS

# 白兵 / 黑兵的推进方向（白兵 row 递减，黑兵 row 递增）
PAWN_PUSH_DELTA = {WHITE: -1, BLACK: 1}

# 棋子类型 -> 方向表，供着法生成统一查表
SLIDING_DELTAS = {BISHOP: BISHOP_DELTAS, ROOK: ROOK_DELTAS, QUEEN: QUEEN_DELTAS}

# 马与王都是「单步棋子」：目标格为空或为敌子即可落子，走法查同一张表
STEPPER_DELTAS = {KNIGHT: KNIGHT_DELTAS, KING: KING_DELTAS}

# --- 棋子 <-> FEN / ASCII 字符 ---
PIECE_TO_CHAR = {
    EMPTY: ".",
    WHITE_PAWN: "P", WHITE_KNIGHT: "N", WHITE_BISHOP: "B",
    WHITE_ROOK: "R", WHITE_QUEEN: "Q", WHITE_KING: "K",
    BLACK_PAWN: "p", BLACK_KNIGHT: "n", BLACK_BISHOP: "b",
    BLACK_ROOK: "r", BLACK_QUEEN: "q", BLACK_KING: "k",
}
CHAR_TO_PIECE = {ch: piece for piece, ch in PIECE_TO_CHAR.items() if piece != EMPTY}

# Unicode 棋子符号，供文本棋盘渲染使用（GUI 与 CLI 共用，零图片依赖）
PIECE_TO_UNICODE = {
    WHITE_KING: "♔", WHITE_QUEEN: "♕", WHITE_ROOK: "♖",
    WHITE_BISHOP: "♗", WHITE_KNIGHT: "♘", WHITE_PAWN: "♙",
    BLACK_KING: "♚", BLACK_QUEEN: "♛", BLACK_ROOK: "♜",
    BLACK_BISHOP: "♝", BLACK_KNIGHT: "♞", BLACK_PAWN: "♟",
}

# 升变可选的棋子类型：后、车、象、马（不可升变为王，也不保留为兵）
PROMOTION_TYPES = (QUEEN, ROOK, BISHOP, KNIGHT)
PROMOTION_TYPE_NAMES = {QUEEN: "q", ROOK: "r", BISHOP: "b", KNIGHT: "n"}
PROMOTION_NAME_TO_TYPE = {name: ptype for ptype, name in PROMOTION_TYPE_NAMES.items()}

# Move.promotion 字段的「不升变」取值。与 EMPTY 同为 0，但语义不同，
# 单列一个名字避免读者误以为和棋盘空格有关。
NO_PROMOTION = 0

FILES = "abcdefgh"
RANKS = "87654321"   # 与 row 0..7 一一对应


def in_board(row: int, col: int) -> bool:
    return 0 <= row < BOARD_SIZE and 0 <= col < BOARD_SIZE


def square_index(row: int, col: int) -> int:
    """二维坐标压平为 0..63 的一维索引，供 Zobrist 随机表等使用。"""
    return row * BOARD_SIZE + col


def square_of_index(index: int) -> tuple[int, int]:
    return divmod(index, BOARD_SIZE)


def square_name(row: int, col: int) -> str:
    """(row, col) -> 代数记谱格名，如 (4, 4) -> "e4"。"""
    return FILES[col] + RANKS[row]


def parse_square_name(name: str) -> tuple[int, int]:
    """"e4" -> (row, col)。格名非法时抛 ValueError。"""
    name = name.strip().lower()
    if len(name) != 2 or name[0] not in FILES or name[1] not in RANKS:
        raise ValueError(f"非法格名: {name!r}（应形如 'e4'）")
    return RANKS.index(name[1]), FILES.index(name[0])


# --- 易位几何表 ---
# 这两张表放在文件末尾，因为它们依赖 square_index。
#
# 易位权由「特定棋子是否离开过特定格子」决定，而不是由走法类型决定：
# 王离开 e1/e8 就失去两侧易位权，车离开 a1/h1/a8/h8 失去对应一侧。
# 此外车若被吃掉，落点也要清除对应权利。用一张 64 格查表统一处理这三种情况，
# 使 make_move 里的易位权更新变成一次按位与，无需为每种情形写分支。
CASTLING_RIGHT_LOSS = [CASTLE_NONE] * (BOARD_SIZE * BOARD_SIZE)
CASTLING_RIGHT_LOSS[square_index(WHITE_HOME_ROW, 4)] = (
    CASTLE_WHITE_KINGSIDE | CASTLE_WHITE_QUEENSIDE
)                                                          # e1：白王
CASTLING_RIGHT_LOSS[square_index(WHITE_HOME_ROW, 0)] = CASTLE_WHITE_QUEENSIDE   # a1
CASTLING_RIGHT_LOSS[square_index(WHITE_HOME_ROW, 7)] = CASTLE_WHITE_KINGSIDE    # h1
CASTLING_RIGHT_LOSS[square_index(BLACK_HOME_ROW, 4)] = (
    CASTLE_BLACK_KINGSIDE | CASTLE_BLACK_QUEENSIDE
)                                                          # e8：黑王
CASTLING_RIGHT_LOSS[square_index(BLACK_HOME_ROW, 0)] = CASTLE_BLACK_QUEENSIDE   # a8
CASTLING_RIGHT_LOSS[square_index(BLACK_HOME_ROW, 7)] = CASTLE_BLACK_KINGSIDE    # h8

# 易位权位 -> (车的原格, 车的新格)。易位在本项目中编码为「王的走法」（如 e1g1），
# 车的搬移由 make_move 查这张表完成，Move 本身无需额外字段。
CASTLING_ROOK_SQUARES = {
    CASTLE_WHITE_KINGSIDE:  ((WHITE_HOME_ROW, 7), (WHITE_HOME_ROW, 5)),  # h1 -> f1
    CASTLE_WHITE_QUEENSIDE: ((WHITE_HOME_ROW, 0), (WHITE_HOME_ROW, 3)),  # a1 -> d1
    CASTLE_BLACK_KINGSIDE:  ((BLACK_HOME_ROW, 7), (BLACK_HOME_ROW, 5)),  # h8 -> f8
    CASTLE_BLACK_QUEENSIDE: ((BLACK_HOME_ROW, 0), (BLACK_HOME_ROW, 3)),  # a8 -> d8
}
