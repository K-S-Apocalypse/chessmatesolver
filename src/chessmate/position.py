"""局面状态表示（Position）。

**为什么 8×8 矩阵不足以表示一个局面。** 这是本项目一个核心的设计判断：
决定「当前有哪些合法着法」的状态，除了棋盘上的子力分布，还包括三项局外状态。

    board         8×8 矩阵，子力分布
    side          轮到谁走
    castling      易位权（4 位掩码）——同样的子力布局，易位权不同则着法集合不同
    ep_square     吃过路兵的目标格——同样的布局，上一手是否双步推兵不同则着法集合不同

因此「搜索树的一个节点」= 上面四项的元组，而不是那张矩阵。这一点直接决定了
Zobrist 键必须包含全部四项，否则置换表会把不同局面当成同一节点复用缓存结果，
导致搜索给出错误答案。

halfmove / fullmove 两个计数**不参与** __eq__ / __hash__ / Zobrist 键：它们只服务
于五十步规则与记谱，不影响合法着法集合；把它们纳入键会白白降低置换表命中率。

内部缓存 _key（Zobrist 哈希）与 _king（双方王的坐标）由所有修改棋盘的接口负责
增量维护，外部代码不应直接改写 board。
"""

from __future__ import annotations

from typing import NamedTuple, Optional

from . import zobrist
from .constants import (
    BLACK,
    BOARD_SIZE,
    CASTLE_ALL,
    CASTLE_NONE,
    CASTLING_RIGHT_LOSS,
    CASTLING_ROOK_SQUARES,
    EMPTY,
    FILES,
    KING,
    PAWN,
    PIECE_TO_CHAR,
    PIECE_TO_UNICODE,
    RANKS,
    WHITE,
    make_piece,
    opposite,
    piece_type,
    side_of,
    square_index,
)
from .move import Move


class PositionError(ValueError):
    """局面状态非法（例如某一方没有王或有两个王）。"""


class UndoInfo(NamedTuple):
    """撤销一手棋所需的全部快照。

    为什么不用「反向操作」推导 Zobrist 键，而是直接存 prev_key：反向推导要求
    每一步增量操作都严格自逆，一旦某个字段（易位权、过路兵列）的更新顺序写错，
    错误会在搜索中静默累积成成千上万个错误键，且极难定位。存一个整数只多占
    64 位空间，却把正确性从「推导正确」降级为「赋值正确」。

    captured_square 单列一项而不是由 move 推出：吃过路兵时被吃的兵不在
    move.to_square 上，而在 (from_row, to_col)，这个信息只有 make 时才知道。
    """

    move: Move
    captured_piece: int
    captured_square: Optional[tuple[int, int]]
    prev_castling: int
    prev_ep_square: Optional[tuple[int, int]]
    prev_halfmove: int
    prev_fullmove: int
    prev_key: int


class Position:
    __slots__ = ("board", "side", "castling", "ep_square", "halfmove", "fullmove", "_key", "_king")

    def __init__(
        self,
        board: list[list[int]],
        side: int = WHITE,
        castling: int = CASTLE_NONE,
        ep_square: Optional[tuple[int, int]] = None,
        halfmove: int = 0,
        fullmove: int = 1,
    ) -> None:
        if len(board) != BOARD_SIZE or any(len(r) != BOARD_SIZE for r in board):
            raise PositionError(f"棋盘必须是 {BOARD_SIZE}x{BOARD_SIZE} 矩阵")
        if side not in (WHITE, BLACK):
            raise PositionError(f"非法走子方: {side!r}")

        self.board = [row[:] for row in board]
        self.side = side
        self.castling = castling & CASTLE_ALL
        self.ep_square = ep_square
        self.halfmove = halfmove
        self.fullmove = fullmove

        self._king: dict[int, Optional[tuple[int, int]]] = {WHITE: None, BLACK: None}
        self._key = 0
        self._rebuild_cache()

    # --- 缓存维护 ---------------------------------------------------------

    def _rebuild_cache(self) -> None:
        """扫描棋盘重建王位置缓存，并校验「每方恰好一个王」这一不变式。"""
        self._king = {WHITE: None, BLACK: None}
        self._key = 0
        for row in range(BOARD_SIZE):
            for col in range(BOARD_SIZE):
                piece = self.board[row][col]
                if piece == EMPTY:
                    continue
                self._key = zobrist.toggle_piece(self._key, piece, row, col)
                if piece_type(piece) == KING:
                    side = side_of(piece)
                    if self._king[side] is not None:
                        raise PositionError(f"{'白' if side == WHITE else '黑'}方存在两个王")
                    self._king[side] = (row, col)
        if self.side == BLACK:
            self._key = zobrist.toggle_side(self._key)
        self._key = zobrist.set_castling(self._key, CASTLE_NONE, self.castling)
        if self.ep_square is not None:
            self._key = zobrist.set_ep_file(self._key, None, self.ep_square[1])

        for side in (WHITE, BLACK):
            if self._king[side] is None:
                raise PositionError(f"{'白' if side == WHITE else '黑'}方缺少王")

    def _set_piece(self, row: int, col: int, piece: int) -> None:
        """底层写入：同时更新棋盘、Zobrist 键与王位置缓存。要求该格当前为空。"""
        assert self.board[row][col] == EMPTY, f"({row},{col}) 非空，应先用 remove"
        self.board[row][col] = piece
        self._key = zobrist.toggle_piece(self._key, piece, row, col)
        if piece_type(piece) == KING:
            self._king[side_of(piece)] = (row, col)

    def _clear_piece(self, row: int, col: int) -> int:
        """底层移除：返回被移除的棋子。要求该格当前非空。"""
        piece = self.board[row][col]
        assert piece != EMPTY, f"({row},{col}) 本就是空格"
        self.board[row][col] = EMPTY
        self._key = zobrist.toggle_piece(self._key, piece, row, col)
        if piece_type(piece) == KING:
            self._king[side_of(piece)] = None
        return piece

    # --- 只读访问 ---------------------------------------------------------

    @property
    def key(self) -> int:
        """当前局面的 Zobrist 哈希（增量维护，O(1) 读取）。"""
        return self._key

    def piece_at(self, row: int, col: int) -> int:
        return self.board[row][col]

    def king_square(self, side: Optional[int] = None) -> Optional[tuple[int, int]]:
        """指定方的王所在格；默认返回当前走子方的王。"""
        return self._king[self.side if side is None else side]

    def us(self) -> int:
        return self.side

    def them(self) -> int:
        return opposite(self.side)

    def copy(self) -> "Position":
        """深拷贝。跳过 __init__ 的校验扫描，直接搬运已算好的缓存。"""
        new = Position.__new__(Position)
        new.board = [row[:] for row in self.board]
        new.side = self.side
        new.castling = self.castling
        new.ep_square = self.ep_square
        new.halfmove = self.halfmove
        new.fullmove = self.fullmove
        new._key = self._key
        new._king = dict(self._king)
        return new

    # --- 走子与撤销 -------------------------------------------------------

    def make_move(self, move: Move) -> UndoInfo:
        """在**当前局面**上就地执行一手棋，返回可撤销的快照。

        只接受伪合法着法（movegen 生成、不检查是否送将）。这是搜索性能的关键取舍：
        make/unmake 在 mate-in-3 搜索里会被调用数百万次，任何多余的校验都直接
        变成常数倍开销；「是否送将」交给上层 legality 过滤统一处理。

        也因此这里**不重新校验「每方恰好一个王」**：搜索允许生成吃掉王的着法，
        中途局面可能瞬时无王，只要 unmake 能精确还原即可。
        """
        board = self.board
        from_row, from_col = move.from_row, move.from_col
        to_row, to_col = move.to_row, move.to_col

        piece = board[from_row][from_col]
        assert piece != EMPTY, f"({from_row},{from_col}) 上没有棋子可走"

        # 吃过路兵：被吃的兵与王的落点不同格
        cap_row, cap_col = (from_row, to_col) if move.is_en_passant else (to_row, to_col)
        captured = board[cap_row][cap_col]

        undo = UndoInfo(
            move=move,
            captured_piece=captured,
            captured_square=(cap_row, cap_col) if captured != EMPTY else None,
            prev_castling=self.castling,
            prev_ep_square=self.ep_square,
            prev_halfmove=self.halfmove,
            prev_fullmove=self.fullmove,
            prev_key=self._key,
        )

        if captured != EMPTY:
            self._clear_piece(cap_row, cap_col)
        self._clear_piece(from_row, from_col)
        self._set_piece(to_row, to_col, make_piece(side_of(piece), move.promotion)
                        if move.is_promotion else piece)

        if move.is_castling:
            rook_from, rook_to = CASTLING_ROOK_SQUARES[move.castling]
            rook = self._clear_piece(*rook_from)
            self._set_piece(*rook_to, rook)

        # 易位权更新：查表按位与，一次覆盖「王离开」「车离开」「车被吃」三种情形
        new_castling = self.castling
        new_castling &= ~CASTLING_RIGHT_LOSS[square_index(from_row, from_col)]
        new_castling &= ~CASTLING_RIGHT_LOSS[square_index(to_row, to_col)]
        if captured != EMPTY:
            new_castling &= ~CASTLING_RIGHT_LOSS[square_index(cap_row, cap_col)]

        # 双步推兵才产生过路兵目标格；单步推、吃子、其它棋子一律清除
        ptype = piece_type(piece)
        new_ep: Optional[tuple[int, int]] = None
        if ptype == PAWN and abs(to_row - from_row) == 2:
            new_ep = ((from_row + to_row) // 2, from_col)

        # 键的三项局外状态必须先读旧值再赋新值，顺序反了就会用新值算旧值
        old_ep_col = self.ep_square[1] if self.ep_square is not None else None
        new_ep_col = new_ep[1] if new_ep is not None else None
        key = zobrist.toggle_side(self._key)
        key = zobrist.set_castling(key, self.castling, new_castling)
        key = zobrist.set_ep_file(key, old_ep_col, new_ep_col)
        self._key = key

        self.castling = new_castling
        self.ep_square = new_ep
        self.halfmove = 0 if (ptype == PAWN or captured != EMPTY) else self.halfmove + 1
        # 回合数只在黑方走完时 +1；因此 side 必须最后赋值，此处 self.side 仍是走子方
        if self.side == BLACK:
            self.fullmove += 1
        self.side = opposite(self.side)
        return undo

    def unmake_move(self, undo: UndoInfo) -> None:
        """撤销 make_move 执行的那一手，把局面**逐位还原**到走子之前。

        Zobrist 键直接赋回 prev_key，而不是把增量操作反着做一遍（见 UndoInfo 说明）。
        """
        move = undo.move
        board = self.board
        from_row, from_col = move.from_row, move.from_col
        to_row, to_col = move.to_row, move.to_col

        # 先换手：此后 self.side 就是当初走子的一方，升变还原要用它拼出兵的编码
        self.side = opposite(self.side)
        original = make_piece(self.side, PAWN) if move.is_promotion else board[to_row][to_col]

        if move.is_castling:
            rook_from, rook_to = CASTLING_ROOK_SQUARES[move.castling]
            rook = self._clear_piece(*rook_to)
            self._clear_piece(to_row, to_col)
            self._set_piece(from_row, from_col, original)
            self._set_piece(*rook_from, rook)
        else:
            self._clear_piece(to_row, to_col)
            self._set_piece(from_row, from_col, original)

        if undo.captured_square is not None:
            cap_row, cap_col = undo.captured_square
            self._set_piece(cap_row, cap_col, undo.captured_piece)

        self.castling = undo.prev_castling
        self.ep_square = undo.prev_ep_square
        self.halfmove = undo.prev_halfmove
        self.fullmove = undo.prev_fullmove
        self._key = undo.prev_key

    # --- 相等性与哈希 -----------------------------------------------------

    def __eq__(self, other: object) -> bool:
        """只比较影响合法着法集合的四项状态；步数计数不参与。

        与 __hash__ / Zobrist 键保持一致：ep_square 的横线由 side 唯一决定，
        所以哈希里只存过路兵的列，不会把两个 __eq__ 相等的局面映射到不同哈希。
        """
        if not isinstance(other, Position):
            return NotImplemented
        return (
            self.side == other.side
            and self.castling == other.castling
            and self.ep_square == other.ep_square
            and self.board == other.board
        )

    def __hash__(self) -> int:
        """直接用 Zobrist 键作为哈希。

        与 __eq__ 一致的充要条件是：__eq__ 判定相等的两个局面必有相同的键。由于
        键恰好由 __eq__ 比较的那四项状态算出，这一条成立；反之不成立（键相同但
        状态不同即 Zobrist 碰撞），而哈希允许碰撞，字典会退回 __eq__ 逐一比对。

        注意 hash(position) 的数值不必等于 position.key：CPython 对 __hash__ 的
        返回值，能放进有符号 64 位（Py_ssize_t）时原样采用，放不下时才退回 int 的
        模 (2**61-1) 归约。测试只断言「相等的局面哈希相等」，不依赖具体数值关系。
        """
        return self._key

    # --- 渲染 -------------------------------------------------------------

    def to_ascii(self) -> str:
        """带边框的 ASCII 棋盘，每格用 FEN 字符表示，供 CLI 与文档使用。

        边框宽度与文件名行的缩进都从实际渲染出的行宽反推，避免手写常量对不齐。
        """
        row_lines = []
        for row in range(BOARD_SIZE):
            cells = " ".join(PIECE_TO_CHAR[self.board[row][col]] for col in range(BOARD_SIZE))
            row_lines.append(f"{RANKS[row]} | {cells} |")

        # row_lines[i] 形如 "8 | r n b q k b n r |"
        first = row_lines[0]
        inner_width = len(first) - len("8 ") - 2          # 去掉 "8 " 前缀与首尾两个 "|"
        indent = " " * (first.index("|") + 2)             # 棋子字符在行内的起始列
        border = "  +" + "-" * inner_width + "+"
        turn = "白方" if self.side == WHITE else "黑方"
        return "\n".join(
            [border, *row_lines, border, indent + " ".join(FILES), f"走子方: {turn}"]
        )

    def to_unicode(self) -> str:
        """用 Unicode 棋子符号渲染，比 ASCII 紧凑，GUI 未就绪时的替代可视化。"""
        lines = ["  ┌───┬───┬───┬───┬───┬───┬───┬───┐"]
        for row in range(BOARD_SIZE):
            cells = "│".join(
                f" {PIECE_TO_UNICODE.get(self.board[row][col], '.')} "
                for col in range(BOARD_SIZE)
            )
            lines.append(f"{RANKS[row]} │{cells}│")
            if row != BOARD_SIZE - 1:
                lines.append("  ├───┼───┼───┼───┼───┼───┼───┼───┤")
        lines.append("  └───┴───┴───┴───┴───┴───┴───┴───┘")
        lines.append("    a   b   c   d   e   f   g   h")
        lines.append(f"走子方: {'白方' if self.side == WHITE else '黑方'}")
        return "\n".join(lines)

    def __repr__(self) -> str:
        from .fen import to_fen  # 延迟导入，避免 position <-> fen 循环依赖

        return f"Position({to_fen(self)!r})"
