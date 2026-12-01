"""规则集开关。

设计取舍：**局面状态始终完整，规则实现渐进解锁。**

Position 从第一个版本起就携带 castling rights 与 ep square 字段，Zobrist 键也
从一开始就把这两项哈希进去。这样后期「打开」王车易位与吃过路兵时，只需在着法
生成里增加分支，而不必改动状态结构、哈希键或已有测试——否则置换表的键会变，
所有缓存与回归测试都要返工。

三档预设用于对照实验：同一局面在不同规则集下的求解结果差异，能直观展示被简化
规则的影响范围（见 docs/rules_scope.md）。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rules:
    """规则开关。frozen 使其可哈希，便于在搜索缓存中作为键的一部分。

    castling        是否允许王车易位
    en_passant      是否允许吃过路兵
    promotion_full  True  = 允许升变为后/车/象/马四种
                    False = 只允许升变为后（大幅缩小分支因子，多数将杀题足够）
    """

    castling: bool = True
    en_passant: bool = True
    promotion_full: bool = False


# 完整规则：与标准国际象棋一致
FULL_RULES = Rules(castling=True, en_passant=True, promotion_full=True)

# 默认档：除「升变只到后」外全部开启。升变限制是性价比最高的简化——
# 它把每次到底线的分支从 4 降到 1，而绝大多数将杀题的升变着就是升后。
STANDARD_RULES = Rules(castling=True, en_passant=True, promotion_full=False)

# 最小档：只保留六种棋子的基本走法与兵的双步/斜吃/升后。
# 用于 Stage 3 之前跑通搜索链路，以及作为对照实验的基线。
SIMPLE_RULES = Rules(castling=False, en_passant=False, promotion_full=False)

DEFAULT_RULES = STANDARD_RULES
