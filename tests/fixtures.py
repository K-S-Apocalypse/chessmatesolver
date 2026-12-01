"""测试用局面集合（FEN 夹具）。

Stage 7 会把这里扩充为对照 Stockfish 的正式题库，并从 tests/data/*.fen 加载；
Stage 1 阶段先用内联字符串，便于直接看出每个局面在测什么。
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

# 白兵即将升变：a7 白兵，王在 h2 / h7
PROMOTION_PENDING = "8/P6k/8/8/8/8/7K/8 w - - 0 1"

# 只有四段的 FEN（省略半步计数与全步数），解析时应补默认值 0 与 1
FOUR_FIELDS = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - -"

# 只有王翼易位权（Kk），后翼已丧失
KINGSIDE_CASTLE_ONLY = "r3k2r/8/8/8/8/8/8/R3K2R w Kk - 0 1"

# 只剩双王的极简局面
BARE_KINGS = "8/8/8/8/8/8/8/K6k w - - 0 1"

# 所有应当被成功解析的 FEN
VALID_FENS = (
    START,
    KIWIPETE,
    BACK_RANK_MATE1,
    WHITE_EP_AVAILABLE,
    BLACK_EP_AVAILABLE,
    PROMOTION_PENDING,
    FOUR_FIELDS,
    KINGSIDE_CASTLE_ONLY,
    BARE_KINGS,
)

# 用于「单字段敏感性」测试的一组变体：棋盘完全相同，只改一个局外字段
BASE = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
BASE_CASTLING_K = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w K - 0 1"
BASE_SIDE_BLACK = "6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 0 1"
BASE_COUNTERS = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 42 99"

# 过路兵字段的有无对比（棋盘相同）
EP_NONE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
EP_E3 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"
