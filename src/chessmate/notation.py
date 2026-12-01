"""SAN 记谱（Standard Algebraic Notation，标准代数记谱法）。

UCI 长记谱（`b1c3`）是给程序看的：它只说「哪个格子到哪个格子」，不看盘面上是
什么子，也从不消歧。人类读的是 SAN（`Nc3`）：棋子字母 + 落点，必要时补出发直线
或横线来消歧，吃子加 `x`，升变加 `=Q`，将军加 `+`，将杀加 `#`。

**为什么 SAN 必须在生成时就知道局面，而 UCI 不用。**
`Move` 本身只带坐标，所以 `Move.to_uci()` 是纯函数；SAN 不是——同一个
`b1c3`，盘上是马就写 `Nc3`，是后（不可能，仅举例）就写 `Qc3`；再比如两个马都能
跳到 f3 时必须写 `Nbd2` 或 `Ngf3`。因此本模块的每个函数都要接收 `Position`，
并且**必须在走这一手之前调用**（走完之后再算就读不到出发的棋子了）。

这也是 `move.py` 里把 SAN 留给独立模块的原因：把「需要局面」的记谱与「不需要
局面」的 `Move` 数据类分开，`Move` 才能保持不可变、可哈希，可以直接放进置换表。

**本模块不做任何 I/O**：只返回字符串，不 print。这是刻意的——CLI 与将来的图形
界面都要用同一套记谱，谁负责把字符串画到哪里是调用方的事。
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Iterable

from .attack import is_in_check
from .constants import (
    BISHOP,
    EMPTY,
    KING,
    KNIGHT,
    PAWN,
    QUEEN,
    ROOK,
    WHITE,
    FILES,
    PROMOTION_TYPE_NAMES,
    RANKS,
    piece_type,
    square_name,
)
from .legal import generate_legal_moves, has_legal_move
from .move import Move
from .rules import DEFAULT_RULES, Rules

if TYPE_CHECKING:
    from .position import Position

# 兵不写字母（SAN 约定），其余五种棋子各占一个大写字母
SAN_PIECE_LETTERS = {
    KNIGHT: "N",
    BISHOP: "B",
    ROOK: "R",
    QUEEN: "Q",
    KING: "K",
}


def _is_capture(position: "Position", move: Move) -> bool:
    """这一手是否吃子。

    吃过路兵必须单独判：被吃的兵不在 `to_square` 上，看落点会漏掉它。
    """
    if move.is_en_passant:
        return True
    return position.board[move.to_row][move.to_col] != EMPTY


def _disambiguation(
    position: "Position",
    move: Move,
    candidates: list[Move],
    piece: int,
) -> str:
    """返回消歧前缀：""、出发直线（"b"）、出发横线（"1"）或完整格名（"b1"）。

    SAN 的消歧规则是**够用就好**：先看直线能否区分（绝大多数情况能），不能再看
    横线，两者都不够才写完整格名。三个都写（`Nb1d2`）虽然不算错，但不是标准写法，
    也不符合「棋谱要短」的初衷。

    `candidates` 必须是同一局面下的**合法**着法列表。用伪合法列表会算错：一个
    送将的着法本不该参与竞争，却可能凭空制造出「需要消歧」的假象。
    """
    rivals = [
        other
        for other in candidates
        if other != move
        and other.to_square == move.to_square
        and position.board[other.from_row][other.from_col] == piece
    ]
    if not rivals:
        return ""
    from_file = FILES[move.from_col]
    from_rank = RANKS[move.from_row]
    if all(FILES[other.from_col] != from_file for other in rivals):
        return from_file
    if all(RANKS[other.from_row] != from_rank for other in rivals):
        return from_rank
    return from_file + from_rank


def to_san(
    position: "Position",
    move: Move,
    rules: Rules = DEFAULT_RULES,
) -> str:
    """把一个**合法**着法记成 SAN。必须在走这一手之前的局面上调用。

    将军/将杀后缀需要走完之后才能判定，因此内部会 make + 判定 + unmake，
    调用结束后局面原样不变。
    """
    if move.is_castling:
        # 易位不写字母也不写落点：O-O 是短易位，O-O-O 是长易位。
        # 判定依据是 Move.castling 存的易位权位，而不是「王走了两格」——后者在
        # Chess960 下会失效，本项目虽然不做 Chess960，但用位掩码同样直接。
        kingside = (move.to_col - move.from_col) > 0
        text = "O-O" if kingside else "O-O-O"
    else:
        piece = position.board[move.from_row][move.from_col]
        ptype = piece_type(piece)
        target = square_name(move.to_row, move.to_col)
        capture = _is_capture(position, move)

        if ptype == PAWN:
            # 兵的记法特殊：不吃子时只写落点（e4），吃子时必须带出发直线（exd5）。
            # 兵永远不需要额外消歧——出发直线已经唯一确定了是哪个兵。
            text = (FILES[move.from_col] + "x" + target) if capture else target
            if move.is_promotion:
                text += "=" + PROMOTION_TYPE_NAMES[move.promotion].upper()
        else:
            letter = SAN_PIECE_LETTERS[ptype]
            # 王不可能有竞争者（每方只有一个），跳过消歧计算省一次着法生成
            prefix = "" if ptype == KING else _disambiguation(
                position, move, generate_legal_moves(position, rules), piece
            )
            text = letter + prefix + ("x" if capture else "") + target

    undo = position.make_move(move)
    if is_in_check(position):
        # 无合法着法即为将杀；否则只是将军。逼和不会走到这里（未被将军）。
        text += "#" if not has_legal_move(position, rules) else "+"
    position.unmake_move(undo)
    return text


def to_san_line(
    position: "Position",
    moves: Iterable[Move],
    rules: Rules = DEFAULT_RULES,
) -> list[str]:
    """把一串着法逐手记成 SAN，返回等长的列表。局面在调用后原样还原。

    必须**边走边记**：SAN 依赖走这一手之前的局面，走完再回头算是算不出来的。
    """
    texts: list[str] = []
    undos = []
    for move in moves:
        texts.append(to_san(position, move, rules))
        undos.append(position.make_move(move))
    for undo in reversed(undos):
        position.unmake_move(undo)
    return texts


def to_score(
    position: "Position",
    moves: Iterable[Move],
    rules: Rules = DEFAULT_RULES,
) -> str:
    """整条主线记成带回合号的棋谱串，如 `1. Rb7 Kg8 2. Ra8#`。

    回合号取自局面的 `fullmove` 字段（不是硬编码 1），因此从一个中局残局开始
    记录也能得到正确的编号。

    编号规则（与 PGN 一致）：**回合号只出现在白方着法之前**，黑方着法紧跟在同一
    回合的白方着法之后，不带号。唯一的例外是主线以黑方着法开头——此时白方那一手
    被省略了，按惯例写成 `1... Ra1#`，三个点表示省略。

    所以黑先的两步杀是 `1... Kg6 2. Kg8 Re8#`，而不是 `1... Kg6 Kg8 2... Re8#`：
    后者看起来「每一手都带号」很整齐，但不符合 PGN，任何棋谱软件都读不进去。
    """
    texts = to_san_line(position, moves, rules)
    start = position.fullmove
    white_first = position.side == WHITE
    parts: list[str] = []
    for index, text in enumerate(texts):
        # 走子方随半着交替：偶数下标是开局时的走子方，奇数下标是对方
        whites_move = ((index % 2) == 0) == white_first
        # 回合号：白先时第 0、1 个半着同属 start 回合；黑先时第 0 个半着是 start
        # 回合的黑方着法，白方那一手要到 start+1 回合才出现，所以偏移半个回合。
        number = start + (index + (0 if white_first else 1)) // 2
        if whites_move:
            parts.append(f"{number}. {text}")
        elif index == 0:
            parts.append(f"{number}... {text}")
        else:
            parts.append(text)
    return " ".join(parts)
