"""用户求解入口的局面检查。底层 parse_fen 仍可读取合成测试局面。"""

from .attack import is_in_check
from .constants import (
    BLACK, CASTLING_ROOK_SQUARES, CHAR_TO_PIECE, EMPTY, KING, PAWN, PAWN_PUSH_DELTA, ROOK,
    WHITE, WHITE_HOME_ROW, make_piece, parse_square_name, piece_type, side_of, square_name,
)
from .fen import CASTLE_BIT_TO_CHAR, parse_fen, to_fen
from .position import Position, PositionError


def load_pieces(text: str) -> Position:
    """白棋 | 黑棋 | 走子方 [易位权 过路兵格 [半步计数 回合数]]。"""
    parts = text.split("|")
    if len(parts) != 3:
        raise PositionError("按「白棋 | 黑棋 | 走子方」输入，例如 Ke5 Qd1 | Kh7 | w")
    fields = parts[2].split()
    if not fields or fields[0] not in ("w", "b"):
        raise PositionError("走子方必须是 w（白先）或 b（黑先）")
    if len(fields) == 1:
        fields.extend(["-", "-"])
    elif len(fields) not in (3, 5):
        raise PositionError("走子方后可加「易位权 过路兵格」或「易位权 过路兵格 半步计数 回合数」")

    board = [[EMPTY] * 8 for _ in range(8)]
    for side, group in enumerate(parts[:2]):
        for token in group.split():
            if len(token) != 3 or token[0] not in CHAR_TO_PIECE:
                raise PositionError(f"无法识别 {token}，请用 K/Q/R/B/N/P 加格名，例如 Ke5")
            row, col = parse_square_name(token[1:])
            if board[row][col] != EMPTY:
                raise PositionError(f"{square_name(row, col)} 重复放置棋子")
            symbol = token[0].lower() if side else token[0].upper()
            board[row][col] = CHAR_TO_PIECE[symbol]
    placement = to_fen(Position(board)).split()[0]
    return load_position(" ".join([placement, *fields]))


def load_position(fen: str) -> Position:
    """解析待求解的 FEN 并检查局面中的明显矛盾，不逆推对局历史。"""
    pos = parse_fen(fen)  # Position 已检查双方各有一个王。
    white = pos.king_square(WHITE)
    black = pos.king_square(BLACK)
    if max(abs(white[0] - black[0]), abs(white[1] - black[1])) <= 1:
        raise PositionError(f"白王 {square_name(*white)} 与黑王 {square_name(*black)} 不能相邻。")

    for row in (0, 7):
        for col, piece in enumerate(pos.board[row]):
            if piece_type(piece) == PAWN:
                raise PositionError(f"底线 {square_name(row, col)} 不能有未升变的兵。")

    pieces = [p for rank in pos.board for p in rank if p != EMPTY]
    for side, color in ((WHITE, "白"), (BLACK, "黑")):
        if pieces.count(make_piece(side, PAWN)) > 8:
            raise PositionError(f"{color}方不能有超过 8 个兵。")
        if sum(side_of(p) == side for p in pieces) > 16:
            raise PositionError(f"{color}方不能有超过 16 枚棋子。")

    if is_in_check(pos, pos.them()):
        king = square_name(*pos.king_square(pos.them()))
        raise PositionError(f"非走子方的王 {king} 正在被将军，请检查走子方或棋子位置。")

    # 有易位权时王和对应的车必须在原位，通路暂时受阻仍可保有易位权。
    for bit, symbol in CASTLE_BIT_TO_CHAR:
        if not pos.castling & bit:
            continue
        (row, col), _ = CASTLING_ROOK_SQUARES[bit]
        side = WHITE if row == WHITE_HOME_ROW else BLACK
        if (pos.board[row][4] != make_piece(side, KING)
                or pos.board[row][col] != make_piece(side, ROOK)):
            color = "白" if side == WHITE else "黑"
            raise PositionError(
                f"易位权 {symbol} 要求{color}王在 {square_name(row, 4)}、"
                f"{color}车在 {square_name(row, col)}。请修正棋子或移除该权利。"
            )

    if pos.ep_square is not None:
        _check_double_push(pos)
    return pos


def _check_double_push(pos: Position) -> None:
    # 目标格是对方兵上一步双推的中点，横线由 parse_fen 验证。
    # 即使己方没有相邻的兵可以吃过路兵，也允许记录目标格。
    row, col = pos.ep_square
    delta = PAWN_PUSH_DELTA[pos.them()]
    origin, end = row - delta, row + delta
    target = square_name(row, col)
    if pos.board[row][col] != EMPTY:
        raise PositionError(f"过路兵目标格 {target} 必须为空。")
    if pos.board[end][col] != make_piece(pos.them(), PAWN):
        raise PositionError(f"过路兵格 {target} 要求 {square_name(end, col)} 有对方刚双推的兵。")
    if pos.board[origin][col] != EMPTY:
        raise PositionError(f"过路兵格 {target} 对应的出发格 {square_name(origin, col)} 必须为空。")
    if pos.halfmove != 0:
        raise PositionError(f"记录过路兵格 {target} 时，上一步是推兵，半步计数应为 0。")
