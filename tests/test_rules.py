"""Rules 开关的测试。

规则集本身很简单，但仍值得单独测：三档预设之间的差异就是 docs/rules_scope.md 里
「本项目简化了什么」的准确表述，测试能防止后续改动悄悄改变这层声明。
"""

import unittest
from dataclasses import replace

from chessmate import generate_legal_moves, parse_fen, solve_mate, to_san
from chessmate.rules import (
    DEFAULT_RULES,
    FULL_RULES,
    SIMPLE_RULES,
    STANDARD_RULES,
    Rules,
)


class TestPresets(unittest.TestCase):
    def test_full_rules_enables_everything(self):
        self.assertTrue(FULL_RULES.castling)
        self.assertTrue(FULL_RULES.en_passant)
        self.assertTrue(FULL_RULES.promotion_full)

    def test_standard_rules_only_limits_promotion(self):
        """默认档保留易位与吃过路兵，只把升变限制为「升后」。"""
        self.assertTrue(STANDARD_RULES.castling)
        self.assertTrue(STANDARD_RULES.en_passant)
        self.assertFalse(STANDARD_RULES.promotion_full)

    def test_simple_rules_strips_all_three(self):
        self.assertFalse(SIMPLE_RULES.castling)
        self.assertFalse(SIMPLE_RULES.en_passant)
        self.assertFalse(SIMPLE_RULES.promotion_full)

    def test_default_is_standard(self):
        self.assertEqual(DEFAULT_RULES, STANDARD_RULES)
        self.assertEqual(Rules(), STANDARD_RULES)

    def test_presets_are_pairwise_distinct(self):
        presets = (FULL_RULES, STANDARD_RULES, SIMPLE_RULES)
        self.assertEqual(len(set(presets)), len(presets))


class TestSpecialMates(unittest.TestCase):
    def test_only_winning_move_requires_special_rule(self):
        cases = [
            ("8/8/8/6B1/1Q6/3k2N1/8/R3K3 w Q - 0 1", "castling", "O-O-O#"),
            ("8/6BK/8/R4pPk/8/5PP1/8/8 w - f6 0 2", "en_passant", "gxf6#"),
        ]
        for fen, flag, expected in cases:
            with self.subTest(flag=flag):
                pos = parse_fen(fen)
                labels = [to_san(pos, m, FULL_RULES) for m in generate_legal_moves(pos, FULL_RULES)]
                self.assertEqual([s for s in labels if s.endswith("#")], [expected])
                for rules in (STANDARD_RULES, FULL_RULES):
                    result = solve_mate(pos, 1, rules)
                    self.assertEqual(result.mate_in, 1)
                    self.assertEqual(to_san(pos, result.moves[0], rules), expected)
                disabled = replace(FULL_RULES, **{flag: False})
                for rules in (disabled, SIMPLE_RULES):
                    self.assertFalse(solve_mate(pos, 1, rules).solved)


class TestSemantics(unittest.TestCase):
    def test_rules_are_frozen(self):
        """frozen 使 Rules 不可变，可安全地在搜索过程中共享与作为字典键。

        FrozenInstanceError 是 AttributeError 的子类。
        """
        with self.assertRaises(AttributeError):
            FULL_RULES.castling = False  # type: ignore[misc]

    def test_rules_are_hashable(self):
        self.assertEqual(len({FULL_RULES, STANDARD_RULES, SIMPLE_RULES}), 3)
        self.assertEqual(hash(FULL_RULES), hash(Rules(True, True, True)))

    def test_equality_is_structural(self):
        self.assertEqual(Rules(castling=False, en_passant=True, promotion_full=True),
                         Rules(False, True, True))
        self.assertNotEqual(FULL_RULES, STANDARD_RULES)

    def test_replace_produces_independent_variant(self):
        """dataclasses.replace 是构造对照实验用变体的推荐方式。"""
        variant = replace(STANDARD_RULES, castling=False)
        self.assertFalse(variant.castling)
        self.assertTrue(STANDARD_RULES.castling)   # 原预设不受影响
        self.assertTrue(variant.en_passant)        # 其余字段继承

    def test_field_count_is_stable(self):
        """新增开关时此测试会失败，提醒同步更新 rules_scope.md 的声明。"""
        from dataclasses import fields

        self.assertEqual({f.name for f in fields(Rules)},
                         {"castling", "en_passant", "promotion_full"})


if __name__ == "__main__":
    unittest.main()
