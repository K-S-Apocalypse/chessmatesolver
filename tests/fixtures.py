"""测试用局面集合（FEN 夹具）。

Stage 7 会把这里扩充为对照 Stockfish 的正式题库，并从 tests/data/*.fen 加载；
目前先用内联字符串，便于直接看出每个局面在测什么。

命名约定：每个夹具只隔离一种行为。需要「有 X 字段但 X 不可用」这类反例时，会
单独给一个夹具（见 BLACK_EP_AVAILABLE 与 BLACK_EP_CAPTURE 的对比说明）。
"""

# 标准起始局面
START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"

# Kiwipete：国际象棋引擎实现的经典测试局面，同时含易位权与复杂子力
KIWIPETE = "r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq - 0 1"

# 一步杀：Ra8#（底线将杀）。黑王 g8 被己方 f7/g7/h7 三兵封住退路
BACK_RANK_MATE1 = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"

# 白方可吃过路兵：黑方刚走 ...f7f5，白兵在 e5，过路兵目标格 f6
WHITE_EP_AVAILABLE = "rnbqkbnr/ppp1p1pp/8/3pPp2/8/8/PPPP1PPP/RNBQKBNR w KQkq f6 0 3"

# 黑方可吃过路兵：白方刚走 e2e4，过路兵目标格 e3
BLACK_EP_AVAILABLE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"

# 黑方**真的**能吃过路兵：黑兵 d4、白兵 e4、过路兵格 e3。
# 与 BLACK_EP_AVAILABLE 的区别很关键——后者虽然记录了 e3，但黑兵都在第 7 横线，
# 没有任何兵能走到 e3，所以不产生吃过路兵着法。两个夹具分别覆盖「有字段且可用」
# 与「有字段但不可用」，后者正是容易写错成「见 ep_square 就生成着法」的地方。
BLACK_EP_CAPTURE = "4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1"

# 白车 e1 可直接吃掉黑王 e8：伪合法搜索必须允许这种着法而不崩溃
KING_CAPTURABLE = "4k3/8/8/8/8/8/8/4R2K w - - 0 1"

# 王车易位权敏感局面：双方王车都在原位，四项权利齐全
CASTLING_BOTH_SIDES = "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1"

# 白兵即将升变：a7 白兵，王在 h2 / h7
PROMOTION_PENDING = "8/P6k/8/8/8/8/7K/8 w - - 0 1"

# 白兵 b7 既可以推到 b8 升变，也可以吃掉 a8 黑马升变
PROMOTION_WITH_CAPTURE = "n3k3/1P6/8/8/8/8/8/4K3 w - - 0 1"

# --- 兵走法的一组边界局面：每个只隔离一种兵的行为 ---
PAWN_SINGLE_ONLY = "4k3/8/8/8/8/4P3/8/4K3 w - - 0 1"       # e3 兵已过初始行，只能单步
PAWN_BLOCKED_AHEAD = "4k3/8/8/8/8/4p3/4P3/4K3 w - - 0 1"     # e2 兵被 e3 敌兵顶死
PAWN_FAR_BLOCKED = "4k3/8/8/8/p7/8/P7/4K3 w - - 0 1"         # a2 兵：a3 空、a4 有子 -> 只能单步
PAWN_TWO_CAPTURES = "4k3/8/8/3p1p2/4P3/8/8/4K3 w - - 0 1"   # e4 兵：可推 e5，可吃 d5 / f5
PAWN_FULLY_BLOCKED = "4k3/8/8/4p3/4P3/8/8/4K3 w - - 0 1"     # e4 兵正前方有子 -> 零着法

# 只有四段的 FEN（省略半步计数与全步数），解析时应补默认值 0 与 1
FOUR_FIELDS = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - -"

# 只有王翼易位权（Kk），后翼已丧失
KINGSIDE_CASTLE_ONLY = "r3k2r/8/8/8/8/8/8/R3K2R w Kk - 0 1"

# 只剩双王的极简局面
BARE_KINGS = "8/8/8/8/8/8/8/K6k w - - 0 1"

# 着法生成/攻击检测的遍历对象：覆盖有子、少子、含过路兵、含易位权等多种形态。
# 遍历型测试（attack_map 与 is_attacked 交叉验证、make/unmake 往返）都跑这份列表，
# 新增局面时只要加进来就自动获得这几项覆盖。
MOVEGEN_FENS = (
    START,
    KIWIPETE,
    BACK_RANK_MATE1,
    WHITE_EP_AVAILABLE,
    BLACK_EP_CAPTURE,
    KING_CAPTURABLE,
    PROMOTION_PENDING,
    PROMOTION_WITH_CAPTURE,
    KINGSIDE_CASTLE_ONLY,
    CASTLING_BOTH_SIDES,
    BARE_KINGS,
    PAWN_SINGLE_ONLY,
    PAWN_BLOCKED_AHEAD,
    PAWN_FAR_BLOCKED,
    PAWN_TWO_CAPTURES,
    PAWN_FULLY_BLOCKED,
)

# 所有应当被成功解析的 FEN（在 MOVEGEN_FENS 之上再加两个不用于着法生成的特例）
VALID_FENS = MOVEGEN_FENS + (
    BLACK_EP_AVAILABLE,   # 记录了 e3 但没有兵能用，只用来测 FEN 解析
    FOUR_FIELDS,          # 缺省计数字段
)

# 用于「单字段敏感性」测试的一组变体：棋盘完全相同，只改一个局外字段
BASE = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
BASE_CASTLING_K = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w K - 0 1"
BASE_SIDE_BLACK = "6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 0 1"
BASE_COUNTERS = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 42 99"

# 过路兵字段的有无对比（棋盘相同）
EP_NONE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
EP_E3 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
