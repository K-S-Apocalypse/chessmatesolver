"""攻击检测的测试。

攻击检测是合法性判定、将军判定与易位判定的共同基础，一旦有误，后续搜索会给出
看起来合理但实际错误的答案。因此这里的测试重点是三件事：

  1. **is_attacked（反向射线扫描）与 attack_map（正向全量扫描）必须完全一致。**
     两者是同一语义的两套独立实现，互为对照，等价于内置了一个 oracle。
  2. **「攻击」不等于「可走」。** 兵斜前方的空格仍被攻击；滑动棋子的射线会被
     第一个棋子挡住（含己方棋子），挡住的这一格本身算被攻击。
  3. **王被吃掉后不能崩溃。** 伪合法搜索允许出现无王局面，此时 is_in_check 返回
     False 而非抛异常。
"""

import unittest

from chessmate import constants as C
from chessmate.attack import attack_map, is_attacked, is_in_check, piece_attacks
from chessmate.fen import parse_fen
from chessmate.move import Move
from tests import fixtures


class TestIsAttacked(unittest.TestCase):
    def test_king_attacks_all_adjacent_squares(self):
        pos = parse_fen(fixtures.BARE_KINGS)          # 白王 a1、黑王 h1
        for row, col in ((7, 1), (6, 0), (6, 1)):      # b1, a2, b2
            self.assertTrue(is_attacked(pos, row, col, C.WHITE), f"({row},{col})")
        for row, col in ((7, 2), (6, 2)):              # c1, c3 超出王的一步范围
            self.assertFalse(is_attacked(pos, row, col, C.WHITE), f"({row},{col})")

    def test_two_kings_do_not_attack_each_other_when_far_apart(self):
        pos = parse_fen(fixtures.BARE_KINGS)
        self.assertFalse(is_attacked(pos, 7, 7, C.WHITE))   # h1 不被 a1 的白王攻击
        self.assertFalse(is_attacked(pos, 7, 0, C.BLACK))

    def test_pawn_attacks_diagonally_forward_only(self):
        pos = parse_fen(fixtures.PROMOTION_PENDING)    # 白兵 a7
        # b8 是空格，但仍被 a7 的白兵攻击——这正是「攻击 != 可走」
        self.assertEqual(pos.board[0][1], C.EMPTY)
        self.assertTrue(is_attacked(pos, 0, 1, C.WHITE))
        # a8 在兵的正前方，不被攻击
        self.assertFalse(is_attacked(pos, 0, 0, C.WHITE))

    def test_pawn_attack_direction_follows_side(self):
        pos = parse_fen(fixtures.BLACK_EP_CAPTURE)     # 黑兵 d4、白兵 e4
        # 黑兵 d4 向 row 递增方向攻击：c3 与 e3
        self.assertTrue(is_attacked(pos, 5, 2, C.BLACK))
        self.assertTrue(is_attacked(pos, 5, 4, C.BLACK))
        # 反方向（d5 一侧）不被这个黑兵攻击
        self.assertFalse(is_attacked(pos, 3, 3, C.BLACK))
        # 白兵 e4 向 row 递减方向攻击：d5 与 f5
        self.assertTrue(is_attacked(pos, 3, 3, C.WHITE))
        self.assertTrue(is_attacked(pos, 3, 5, C.WHITE))

    def test_sliding_ray_stops_at_first_blocker(self):
        pos = parse_fen(fixtures.START)
        # a1 车向上：a2 有白兵挡住，a2 被攻击，a4 不被攻击
        self.assertTrue(is_attacked(pos, 6, 0, C.WHITE))
        self.assertFalse(is_attacked(pos, 4, 0, C.WHITE))
        # a3 被攻击是 b2 白兵的功劳，不是车——换一个只有车能覆盖的格验证
        self.assertFalse(is_attacked(pos, 3, 0, C.WHITE))    # a5

    def test_rook_attacks_through_empty_file_until_king(self):
        pos = parse_fen(fixtures.KING_CAPTURABLE)      # 白车 e1、黑王 e8，e 线全空
        for row in range(0, 7):
            self.assertTrue(is_attacked(pos, row, 4, C.WHITE), f"e{8 - row}")

    def test_side_parameter_selects_attacker(self):
        pos = parse_fen(fixtures.START)
        # e3 被白方 d2 兵攻击，不被黑方任何棋子攻击
        self.assertTrue(is_attacked(pos, 5, 4, C.WHITE))
        self.assertFalse(is_attacked(pos, 5, 4, C.BLACK))
        # e6 反之
        self.assertTrue(is_attacked(pos, 2, 4, C.BLACK))
        self.assertFalse(is_attacked(pos, 2, 4, C.WHITE))

    def test_knight_attack_ignores_blockers(self):
        pos = parse_fen(fixtures.START)
        # b1 马隔着棋子仍能攻击 a3 / c3；d2 上有白兵，但那格同样被马攻击
        for row, col in ((5, 0), (5, 2), (6, 3)):
            self.assertTrue(is_attacked(pos, row, col, C.WHITE), f"({row},{col})")


class TestPieceAttacks(unittest.TestCase):
    def test_pawn_yields_exactly_two_diagonals(self):
        board = [[C.EMPTY] * 8 for _ in range(8)]
        board[6][3] = C.WHITE_PAWN                      # d2
        self.assertEqual(set(piece_attacks(board, 6, 3, C.WHITE_PAWN)),
                         {(5, 2), (5, 4)})              # c3, e3

    def test_pawn_on_edge_yields_one_diagonal(self):
        board = [[C.EMPTY] * 8 for _ in range(8)]
        board[6][0] = C.WHITE_PAWN                      # a2 只有 b3 一个方向
        self.assertEqual(set(piece_attacks(board, 6, 0, C.WHITE_PAWN)), {(5, 1)})

    def test_knight_in_corner_yields_two_squares(self):
        board = [[C.EMPTY] * 8 for _ in range(8)]
        self.assertEqual(set(piece_attacks(board, 7, 0, C.WHITE_KNIGHT)),
                         {(5, 1), (6, 2)})              # b3, c2

    def test_knight_from_start_b1_includes_occupied_square(self):
        """piece_attacks 是「攻击范围」，包含被己方兵占据的 d2——与可走着法不同。"""
        pos = parse_fen(fixtures.START)
        self.assertEqual(set(piece_attacks(pos.board, 7, 1, C.WHITE_KNIGHT)),
                         {(5, 0), (5, 2), (6, 3)})      # a3, c3, d2

    def test_king_in_center_yields_eight_squares(self):
        board = [[C.EMPTY] * 8 for _ in range(8)]
        self.assertEqual(len(set(piece_attacks(board, 4, 4, C.WHITE_KING))), 8)

    def test_sliding_stops_at_blocker_but_includes_it(self):
        pos = parse_fen(fixtures.START)
        # a1 车：向上的射线被 a2 白兵挡住、向右的被 b1 白马挡住，两个阻挡格本身都算被攻击
        self.assertEqual(set(piece_attacks(pos.board, 7, 0, C.WHITE_ROOK)),
                         {(6, 0), (7, 1)})

    def test_sliding_on_clear_ray_reaches_the_end(self):
        pos = parse_fen(fixtures.KING_CAPTURABLE)
        attacked = set(piece_attacks(pos.board, 7, 4, C.WHITE_ROOK))
        self.assertIn((0, 4), attacked)                 # e8（黑王所在格）
        self.assertIn((7, 0), attacked)                 # a1
        self.assertEqual(len(attacked), 14)             # 上 7 + 左 4 + 右 3（含 h1 白王）

    def test_bishop_yields_only_diagonals(self):
        board = [[C.EMPTY] * 8 for _ in range(8)]
        attacked = set(piece_attacks(board, 4, 4, C.WHITE_BISHOP))
        self.assertTrue(all(abs(r - 4) == abs(c - 4) for r, c in attacked))
        self.assertEqual(len(attacked), 13)

    def test_queen_is_union_of_rook_and_bishop(self):
        board = [[C.EMPTY] * 8 for _ in range(8)]
        rook = set(piece_attacks(board, 4, 4, C.WHITE_ROOK))
        bishop = set(piece_attacks(board, 4, 4, C.WHITE_BISHOP))
        queen = set(piece_attacks(board, 4, 4, C.WHITE_QUEEN))
        self.assertEqual(queen, rook | bishop)
        self.assertEqual(rook & bishop, set())

    def test_attacks_ignore_what_occupies_the_target_square(self):
        """攻击范围与目标格上是空、己方子还是敌子无关；这一点由 is_attacked 复用。"""
        board = [[C.EMPTY] * 8 for _ in range(8)]
        board[4][4] = C.WHITE_KNIGHT
        board[2][3] = C.WHITE_PAWN                       # 己方子
        board[2][5] = C.BLACK_ROOK                       # 敌子
        attacked = set(piece_attacks(board, 4, 4, C.WHITE_KNIGHT))
        self.assertIn((2, 3), attacked)
        self.assertIn((2, 5), attacked)


class TestAttackMap(unittest.TestCase):
    def test_agrees_with_is_attacked_on_every_fixture(self):
        """两套独立实现必须在全部 64 格 × 双方上给出相同答案。"""
        for fen in fixtures.MOVEGEN_FENS:
            pos = parse_fen(fen)
            for side in (C.WHITE, C.BLACK):
                attacked = attack_map(pos, side)
                for row in range(8):
                    for col in range(8):
                        self.assertEqual(
                            attacked[row][col], is_attacked(pos, row, col, side),
                            f"{fen} side={side} ({row},{col})",
                        )

    def test_shape_and_element_types(self):
        pos = parse_fen(fixtures.START)
        attacked = attack_map(pos, C.WHITE)
        self.assertEqual(len(attacked), 8)
        self.assertTrue(all(len(r) == 8 for r in attacked))
        self.assertTrue(all(isinstance(v, bool) for r in attacked for v in r))

    def test_start_position_attack_footprint(self):
        """开局白方攻击的格子：第 2、3 横线全部，加上马能跳到的 a3/c3/f3/h3。"""
        pos = parse_fen(fixtures.START)
        attacked = attack_map(pos, C.WHITE)
        self.assertTrue(all(attacked[6][c] for c in range(8)))     # 第 3 横线
        self.assertTrue(all(attacked[5][c] for c in range(8)))     # 第 4 横线（兵的第二步）
        self.assertFalse(any(attacked[4][c] for c in range(8)))    # 第 5 横线尚不可达
        for col in (0, 2, 5, 7):
            self.assertTrue(attacked[5][col], C.square_name(5, col))

    def test_input_position_is_not_modified(self):
        pos = parse_fen(fixtures.KIWIPETE)
        before = (pos.board, pos.side, pos.key)
        attack_map(pos, C.WHITE)
        attack_map(pos, C.BLACK)
        self.assertEqual((pos.board, pos.side, pos.key), before)


class TestIsInCheck(unittest.TestCase):
    def test_start_position_neither_side_in_check(self):
        pos = parse_fen(fixtures.START)
        self.assertFalse(is_in_check(pos, C.WHITE))
        self.assertFalse(is_in_check(pos, C.BLACK))

    def test_rook_gives_check_along_file(self):
        pos = parse_fen(fixtures.KING_CAPTURABLE)
        self.assertTrue(is_in_check(pos, C.BLACK))
        self.assertFalse(is_in_check(pos, C.WHITE))

    def test_pawn_gives_check(self):
        pos = parse_fen("4k3/3P4/8/8/8/8/8/4K3 w - - 0 1")
        self.assertTrue(is_in_check(pos, C.BLACK))
        self.assertFalse(is_in_check(pos, C.WHITE))

    def test_default_side_is_the_side_to_move(self):
        black_to_move = parse_fen(fixtures.KING_CAPTURABLE.replace(" w ", " b "))
        self.assertEqual(black_to_move.side, C.BLACK)
        self.assertTrue(is_in_check(black_to_move))            # 默认查走子方（黑）
        self.assertFalse(is_in_check(black_to_move, C.WHITE))

    def test_own_piece_blocks_the_check(self):
        """e 线上插入一枚黑子后，车对黑王的将军被阻断。"""
        pos = parse_fen("4k3/8/8/8/8/8/4n3/4R2K w - - 0 1")
        self.assertFalse(is_in_check(pos, C.BLACK))

    def test_missing_king_returns_false_instead_of_raising(self):
        """伪合法搜索会短暂出现「王已被吃掉」的局面，此时不构成将军且不得崩溃。"""
        pos = parse_fen(fixtures.KING_CAPTURABLE)
        undo = pos.make_move(Move.from_uci("e1e8"))
        try:
            self.assertIsNone(pos.king_square(C.BLACK))
            self.assertFalse(is_in_check(pos, C.BLACK))
        finally:
            pos.unmake_move(undo)


if __name__ == "__main__":
    unittest.main()
