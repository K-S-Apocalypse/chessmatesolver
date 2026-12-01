"""SAN 记谱层测试：notation.py。

SAN 与 UCI 的关系是「同一着法的两种写法」，因此本文件的正确性证据也分两层：

  1. **具体值对照**。每种记法各挑一个已探测过的答案钉死：棋子字母、兵推/兵吃、
     吃过路兵、升变与低升变、三档消歧、将军/将杀后缀、易位、PGN 回合号。
     这些期望值全部来自实际运行本实现的输出，不是从规则书上猜的。
  2. **结构性对拍**（TestSanStructure）。对 NOTATION_FENS 里每个局面的**每个合法
     着法**断言三条与局面一致的不变式：SAN 里的落点等于 `move.to_square`；首字母
     等于出发格上的棋子；含 `x` 当且仅当这一手吃子。外加一条更强的性质：
     **SAN 在合法着法列表上是单射**——这正是消歧规则要保证的东西，
     两个不同的合法着法不可能写出同一个 SAN。

另外专门盯两类容易出错的地方：

  - **逼和不加后缀**。将杀写 `#`、将军写 `+`，而逼和是「无合法着法但未被将军」，
    不该有任何后缀。TestCheckSuffixes 用 STALEMATE_TRAP_MATE2 的 Qc6 钉住这一点，
    并顺带断言走完确实逼和，保证测的是真逼和而不是碰巧没有后缀。
  - **记谱不得改动局面**。to_san 内部要 make + unmake 才能判将军，一旦漏了 unmake
    就会污染调用方的局面（批量求解时后果是第二道题建立在第一道题的终局上）。
    TestPurity 对 FEN 与 Zobrist 键都做前后比对。
"""

import re
import unittest

from chessmate.constants import (
    CASTLE_BLACK_KINGSIDE,
    CASTLE_BLACK_QUEENSIDE,
    CASTLE_WHITE_KINGSIDE,
    CASTLE_WHITE_QUEENSIDE,
    EMPTY,
    FILES,
    KING,
    PAWN,
    piece_type,
    square_name,
)
from chessmate.fen import parse_fen, to_fen
from chessmate.legal import (
    generate_legal_moves,
    is_stalemate,
    legal_move_by_uci,
)
from chessmate.move import Move
from chessmate.notation import (
    SAN_PIECE_LETTERS,
    to_san,
    to_san_line,
    to_score,
)
from chessmate.rules import FULL_RULES, STANDARD_RULES
from chessmate.search import solve_mate
from tests import fixtures

# SAN 的完整语法：易位，或「字母? 消歧? x? 落点 =升变? 后缀?」
SAN_RE = re.compile(
    r"^(O-O-O|O-O|[KQRBN]?[a-h]?[1-8]?x?[a-h][1-8](=[QRBN])?[+#]?)$"
)


def line_of(fen: str, uci_moves, rules=STANDARD_RULES) -> list:
    """按 UCI 串走出一条主线，返回 Move 列表（不改变传入的局面语义）。

    用 UCI 而不是 SAN 来指定着法，测试才不会「自己证明自己」：SAN 是被测对象，
    输入必须来自与它无关的表示。
    """
    position = parse_fen(fen)
    moves = []
    for uci in uci_moves:
        move = legal_move_by_uci(position, uci, rules)
        assert move is not None, f"{fen} 中 {uci} 不是合法着法"
        moves.append(move)
        position.make_move(move)
    return moves


def san_of(fen: str, uci: str, rules=STANDARD_RULES) -> str:
    """单个着法的 SAN 快捷方式。"""
    position = parse_fen(fen)
    move = legal_move_by_uci(position, uci, rules)
    assert move is not None, f"{fen} 中 {uci} 不是合法着法"
    return to_san(position, move, rules)


class TestPieceLetters(unittest.TestCase):
    """棋子字母：K/Q/R/B/N，兵不写字母。"""

    def test_knight_is_n(self):
        self.assertEqual(san_of(fixtures.START, "b1c3"), "Nc3")
        self.assertEqual(san_of(fixtures.START, "g1f3"), "Nf3")

    def test_pawn_omits_letter(self):
        self.assertEqual(san_of(fixtures.START, "e2e4"), "e4")
        self.assertEqual(san_of(fixtures.START, "a2a3"), "a3")

    def test_rook_is_r(self):
        self.assertEqual(san_of(fixtures.BACK_RANK_MATE1, "a1a8"), "Ra8#")

    def test_queen_is_q(self):
        self.assertEqual(san_of(fixtures.QUEEN_BOX_MATE1, "d1d8"), "Qd8#")

    def test_king_is_k(self):
        self.assertEqual(san_of(fixtures.STALEMATE_TRAP_MATE2, "e6d6"), "Kd6")

    def test_bishop_is_b(self):
        self.assertEqual(san_of(fixtures.KIWIPETE, "d2g5"), "Bg5")
        self.assertEqual(san_of(fixtures.KIWIPETE, "d2e3"), "Be3")

    def test_letters_table_covers_all_non_pawn_types(self):
        self.assertEqual(set(SAN_PIECE_LETTERS.values()), set("NBRQK"))


class TestPawnNotation(unittest.TestCase):
    """兵的记法特殊：不吃子只写落点，吃子必须带出发直线。"""

    def test_capture_carries_origin_file(self):
        self.assertEqual(san_of(fixtures.PAWN_TWO_CAPTURES, "e4d5"), "exd5")
        self.assertEqual(san_of(fixtures.PAWN_TWO_CAPTURES, "e4f5"), "exf5")

    def test_push_writes_only_destination(self):
        self.assertEqual(san_of(fixtures.PAWN_TWO_CAPTURES, "e4e5"), "e5")

    def test_en_passant_is_a_capture(self):
        # 被吃的兵在 e4 而不是落点 e3，只按落点判断会漏掉这个 x
        self.assertEqual(san_of(fixtures.BLACK_EP_CAPTURE, "d4e3"), "dxe3")


class TestPromotion(unittest.TestCase):
    """升变写 =X；低升变同样要写对字母。

    注意两种记法的位置不同：UCI 把棋子字母附在**末尾**（`a7a8q`），SAN 写成
    `a8=Q`——所以这些用例同时钉住了「读 UCI」与「写 SAN」两头。
    """

    def test_promotion_to_queen(self):
        self.assertEqual(san_of(fixtures.PROMOTION_PENDING, "a7a8q"), "a8=Q")

    def test_promotion_with_capture(self):
        self.assertEqual(san_of(fixtures.PROMOTION_WITH_CAPTURE, "b7a8q"), "bxa8=Q+")

    def test_promotion_mate(self):
        self.assertEqual(san_of(fixtures.PROMOTION_MATE1, "a7a8q"), "a8=Q#")

    def test_underpromotion_to_rook(self):
        # 默认档只生成升后，必须显式切到 FULL_RULES 才有这一步
        self.assertEqual(san_of(fixtures.UNDERPROMOTION_MATE2, "e7e8r", FULL_RULES), "e8=R")


class TestDisambiguation(unittest.TestCase):
    """消歧「够用就好」：先直线，再横线，都不够才写完整格名。"""

    def test_rank_disambiguation(self):
        self.assertEqual(san_of(fixtures.TWO_ROOKS_SAME_FILE, "a1a4"), "R1a4")
        self.assertEqual(san_of(fixtures.TWO_ROOKS_SAME_FILE, "a8a4"), "R8a4")

    def test_file_disambiguation(self):
        self.assertEqual(san_of(fixtures.TWO_ROOKS_SAME_RANK, "a8b8"), "Rab8+")
        self.assertEqual(san_of(fixtures.TWO_ROOKS_SAME_RANK, "e8b8"), "Reb8+")

    def test_full_square_disambiguation(self):
        self.assertEqual(san_of(fixtures.THREE_KNIGHTS, "b3d4"), "Nb3d4")
        self.assertEqual(san_of(fixtures.THREE_KNIGHTS, "b5d4"), "N5d4")
        self.assertEqual(san_of(fixtures.THREE_KNIGHTS, "f3d4"), "Nfd4")

    def test_no_disambiguation_when_unique(self):
        self.assertEqual(san_of(fixtures.START, "b1c3"), "Nc3")

    def test_king_is_never_disambiguated(self):
        # 每方只有一个王，所以王的 SAN 永远是 K + 落点，不带出发格
        seen = 0
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                if move.is_castling:
                    continue
                if piece_type(position.piece_at(*move.from_square)) != KING:
                    continue
                seen += 1
                san = to_san(position, move, STANDARD_RULES)
                self.assertRegex(san, r"^K[a-h][1-8][+#]?$", f"{fen} {move.to_uci()}")
        self.assertGreater(seen, 10, "夹具里应当有足够多的王着法，否则这条断言形同虚设")


class TestCheckSuffixes(unittest.TestCase):
    """后缀：将军 `+`，将杀 `#`，其余（含逼和）不加。"""

    def test_check_suffix(self):
        self.assertEqual(san_of(fixtures.CHECKING_KEY_MATE2, "h3e6"), "Qe6+")

    def test_mate_suffix(self):
        self.assertEqual(san_of(fixtures.BACK_RANK_MATE1, "a1a8"), "Ra8#")

    def test_quiet_move_has_no_suffix(self):
        self.assertEqual(san_of(fixtures.QUIET_KEY_MATE2, "a5g5"), "Qg5")

    def test_stalemate_has_no_suffix(self):
        # Qc6 之后黑王无子可动但未被将军 —— 逼和不是将杀，不能写 #
        self.assertEqual(san_of(fixtures.STALEMATE_TRAP_MATE2, "c4c6"), "Qc6")
        position = parse_fen(fixtures.STALEMATE_TRAP_MATE2)
        position.make_move(legal_move_by_uci(position, "c4c6"))
        self.assertTrue(is_stalemate(position), "夹具应当确实导致逼和，否则这条断言没意义")

    def test_mate_and_check_are_mutually_exclusive(self):
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                san = to_san(position, move, STANDARD_RULES)
                self.assertNotIn("+#", san)


class TestCastling(unittest.TestCase):
    """易位写 O-O / O-O-O，不写字母也不写落点。

    易位的**着法生成**尚未实现（见 README 局限），所以这里手工构造 Move。
    构造方式与 movegen 将来的输出一致：王的移动 + castling 位掩码。
    """

    def _castling_san(self, fen, move):
        return to_san(parse_fen(fen), move, STANDARD_RULES)

    def test_white_kingside(self):
        move = Move(7, 4, 7, 6, castling=CASTLE_WHITE_KINGSIDE)
        self.assertEqual(self._castling_san(fixtures.CASTLING_BOTH_SIDES, move), "O-O")

    def test_white_queenside(self):
        move = Move(7, 4, 7, 2, castling=CASTLE_WHITE_QUEENSIDE)
        self.assertEqual(self._castling_san(fixtures.CASTLING_BOTH_SIDES, move), "O-O-O")

    def test_black_kingside(self):
        move = Move(0, 4, 0, 6, castling=CASTLE_BLACK_KINGSIDE)
        self.assertEqual(
            self._castling_san("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", move), "O-O")

    def test_black_queenside(self):
        move = Move(0, 4, 0, 2, castling=CASTLE_BLACK_QUEENSIDE)
        self.assertEqual(
            self._castling_san("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", move), "O-O-O")


class TestPurity(unittest.TestCase):
    """记谱是只读操作：FEN 与 Zobrist 键都必须原样不变。"""

    def test_to_san_restores_position(self):
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            key_before, fen_before = position.key, to_fen(position)
            for move in generate_legal_moves(position, STANDARD_RULES):
                to_san(position, move, STANDARD_RULES)
            self.assertEqual(to_fen(position), fen_before, fen)
            self.assertEqual(position.key, key_before, fen)

    def test_to_san_line_restores_position(self):
        position = parse_fen(fixtures.LADDER_MATE2)
        key_before, fen_before = position.key, to_fen(position)
        moves = line_of(fixtures.LADDER_MATE2, ["b2b7", "h8g8", "a1a8"])
        to_san_line(position, moves, STANDARD_RULES)
        self.assertEqual(to_fen(position), fen_before)
        self.assertEqual(position.key, key_before)

    def test_to_score_restores_position(self):
        position = parse_fen(fixtures.BLACK_MATE2)
        fen_before = to_fen(position)
        moves = line_of(fixtures.BLACK_MATE2, ["h5g6", "h8g8", "e5e8"])
        to_score(position, moves, STANDARD_RULES)
        self.assertEqual(to_fen(position), fen_before)


class TestSanLine(unittest.TestCase):
    """to_san_line 返回与输入等长的 SAN 列表。"""

    def test_matches_per_move_san(self):
        fen = fixtures.LADDER_MATE2
        moves = line_of(fen, ["b2b7", "h8g8", "a1a8"])
        self.assertEqual(to_san_line(parse_fen(fen), moves), ["Rb7", "Kg8", "Ra8#"])

    def test_empty_line(self):
        self.assertEqual(to_san_line(parse_fen(fixtures.START), []), [])

    def test_accepts_iterator(self):
        fen = fixtures.CHECKING_KEY_MATE2
        moves = line_of(fen, ["h3e6", "a2a3", "e6b3"])
        self.assertEqual(to_san_line(parse_fen(fen), iter(moves)), ["Qe6+", "Ka3", "Qb3#"])


class TestScoreNumbering(unittest.TestCase):
    """PGN 回合号：只出现在白方着法之前；黑先开局写 `N...`。"""

    def test_white_first_single_move(self):
        fen = fixtures.BACK_RANK_MATE1
        moves = line_of(fen, ["a1a8"])
        self.assertEqual(to_score(parse_fen(fen), moves), "1. Ra8#")

    def test_white_first_full_line(self):
        fen = fixtures.LADDER_MATE2
        moves = line_of(fen, ["b2b7", "h8g8", "a1a8"])
        self.assertEqual(to_score(parse_fen(fen), moves), "1. Rb7 Kg8 2. Ra8#")

    def test_black_first_uses_ellipsis_then_next_number(self):
        # 黑方那一手是第 1 回合的后半，白方接着走的是**第 2 回合**，不是第 1
        fen = fixtures.BLACK_MATE2
        moves = line_of(fen, ["h5g6", "h8g8", "e5e8"])
        self.assertEqual(to_score(parse_fen(fen), moves), "1... Kg6 2. Kg8 Re8#")

    def test_black_first_single_move(self):
        fen = fixtures.BLACK_BACK_RANK_MATE1
        moves = line_of(fen, ["a8a1"])
        self.assertEqual(to_score(parse_fen(fen), moves), "1... Ra1#")

    def test_number_comes_from_fullmove_field(self):
        # 回合号不能硬编码成 1：从中局残局开始记谱要接着编号
        white = parse_fen("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 42 99")
        moves = line_of("6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 42 99", ["a1a8"])
        self.assertEqual(to_score(white, moves), "99. Ra8#")

        black = parse_fen("6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 42 99")
        moves = line_of("6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 42 99", ["g8f8"])
        self.assertEqual(to_score(black, moves), "99... Kf8")

    def test_solved_mate_lines_are_readable(self):
        # 题库里每个有解的两步杀都要能记成合法 PGN 串（语法层面）
        for fen in (fixtures.LADDER_MATE2, fixtures.QUIET_KEY_MATE2,
                    fixtures.CHECKING_KEY_MATE2, fixtures.STALEMATE_TRAP_MATE2,
                    fixtures.BLACK_MATE2):
            result = solve_mate(parse_fen(fen), 2, STANDARD_RULES)
            self.assertTrue(result.solved, fen)
            score = to_score(parse_fen(fen), result.moves, STANDARD_RULES)
            # 白先写 `1. Rb7 ...`，黑先写 `1... Kg6 ...`，两者都以回合号开头
            self.assertRegex(score, r"^\d+\.", f"{fen} -> {score}")
            self.assertTrue(score.endswith("#"), f"{fen} -> {score}")


class TestSanStructure(unittest.TestCase):
    """结构性对拍：对每个合法着法断言与局面一致的不变式。"""

    def test_all_san_are_well_formed(self):
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                san = to_san(position, move, STANDARD_RULES)
                self.assertRegex(san, SAN_RE, f"{fen} {move.to_uci()} -> {san}")

    def test_destination_square_appears_in_san(self):
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                if move.is_castling:
                    continue
                san = to_san(position, move, STANDARD_RULES)
                target = square_name(move.to_row, move.to_col)
                self.assertIn(target, san, f"{fen} {move.to_uci()} -> {san}")

    def test_letter_matches_piece_on_origin_square(self):
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                if move.is_castling:
                    continue
                san = to_san(position, move, STANDARD_RULES)
                piece = position.piece_at(*move.from_square)
                if piece_type(piece) == PAWN:
                    # 兵的 SAN 以落点或「出发直线 + x」开头，绝不会出现大写字母开头
                    self.assertNotIn(san[0], "KQRBN", f"{fen} {move.to_uci()} -> {san}")
                else:
                    self.assertEqual(san[0], SAN_PIECE_LETTERS[piece_type(piece)],
                                     f"{fen} {move.to_uci()} -> {san}")

    def test_capture_marker_iff_something_is_taken(self):
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                san = to_san(position, move, STANDARD_RULES)
                taken = (move.is_en_passant
                         or position.piece_at(*move.to_square) != EMPTY)
                self.assertEqual("x" in san, taken, f"{fen} {move.to_uci()} -> {san}")

    def test_san_is_injective_over_legal_moves(self):
        # 这正是消歧规则要保证的性质：两个不同的合法着法不可能记成同一个 SAN
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            moves = generate_legal_moves(position, STANDARD_RULES)
            sans = [to_san(position, m, STANDARD_RULES) for m in moves]
            self.assertEqual(len(sans), len(set(sans)), f"{fen} 出现重复 SAN: {sans}")

    def test_pawn_san_starts_with_own_file_on_capture(self):
        seen_capture = 0
        for fen in fixtures.NOTATION_FENS:
            position = parse_fen(fen)
            for move in generate_legal_moves(position, STANDARD_RULES):
                if piece_type(position.piece_at(*move.from_square)) != PAWN:
                    continue
                san = to_san(position, move, STANDARD_RULES)
                taken = (move.is_en_passant
                         or position.piece_at(*move.to_square) != EMPTY)
                if taken:
                    seen_capture += 1
                    # 兵吃子必须写「出发直线 x 落点」，只写落点会分不清是哪个兵
                    self.assertEqual(san[:2], FILES[move.from_col] + "x",
                                     f"{fen} {move.to_uci()} -> {san}")
                else:
                    self.assertNotIn("x", san, f"{fen} {move.to_uci()} -> {san}")
                    self.assertEqual(san[0], FILES[move.to_col],
                                     f"{fen} {move.to_uci()} -> {san}")
        self.assertGreater(seen_capture, 0, "夹具里应当至少有一步兵吃子")


if __name__ == "__main__":
    unittest.main()
