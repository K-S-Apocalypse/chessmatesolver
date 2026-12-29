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

# --- Stage 3：合法性过滤与终局判定 --------------------------------------

# **吃过路兵会暴露己方王**：黑方 ...exd3 e.p. 之后 d4 与 e4 两格同时清空，
# 第 4 横线被打开，a4 的黑王暴露在 h4 白后的射程下。这是「静态钉分析」最容易
# 漏掉的一种非法着法，本项目的 make/unmake 过滤天然覆盖它。
# 伪合法列表含 e4d3，合法列表必须不含。
EP_REVEALS_CHECK = "8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1"

# 绝对钉：e2 白马被 e8 黑车钉在 e1 白王前面，马的全部 6 个着法都非法
PINNED_KNIGHT = "k3r3/8/8/8/8/8/4N3/4K3 w - - 0 1"

# 双将：Nf6 与 Bh5 同时将军 e8 黑王。黑方 d7 马可以吃掉 f6 的马（伪合法），
# 但吃掉后 Bh5 仍在将军，因此非法——双将之下只有动王合法。
DOUBLE_CHECK = "4k3/3n4/5N2/7B/8/8/8/4K3 b - - 0 1"

# 逼和：黑王 h8 未被将军但无处可走（g7/h7/g8 全被白后与白王控制）
STALEMATE_POSITION = "7k/5Q2/6K1/8/8/8/8/8 b - - 0 1"

# 已被将杀的局面（BACK_RANK_MATE1 走完 Ra8# 之后的结果）
MATED_POSITION = "R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1"

# --- Stage 3：一步杀题库（每个都已用本实现探测过答案，非猜测） ------------

# 黑方的一步杀：Ra1#。与 BACK_RANK_MATE1 互为镜像，用来验证求解器不假设白方
BLACK_BACK_RANK_MATE1 = "r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1"

# 升变杀：a7a8=Q#。白王 d6 封住 c7/d7/e7，新后封住第 8 横线
PROMOTION_MATE1 = "3k4/P7/3K4/8/8/8/8/8 w - - 0 1"

# 后杀：Qd8#。黑王 g8 被己方 f7/g7/h7 三兵封住退路
QUEEN_BOX_MATE1 = "6k1/5ppp/8/8/8/8/5PPP/3Q2K1 w - - 0 1"

# 车杀：Ra8#。同时检验「王不能走到与敌王相邻的格子」（Kg7/Kh7 非法）
ROOK_KING_MATE1 = "7k/8/6K1/8/8/8/8/R7 w - - 0 1"

# 所有 Stage 3 合法性测试都要遍历的局面
LEGAL_FENS = MOVEGEN_FENS + (
    EP_REVEALS_CHECK,
    PINNED_KNIGHT,
    DOUBLE_CHECK,
    STALEMATE_POSITION,
    MATED_POSITION,
    BLACK_BACK_RANK_MATE1,
    PROMOTION_MATE1,
    QUEEN_BOX_MATE1,
    ROOK_KING_MATE1,
)

# 用于「单字段敏感性」测试的一组变体：棋盘完全相同，只改一个局外字段
BASE = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
BASE_CASTLING_K = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w K - 0 1"
BASE_SIDE_BLACK = "6k1/5ppp/8/8/8/8/5PPP/R5K1 b - - 0 1"
BASE_COUNTERS = "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 42 99"

# 过路兵字段的有无对比（棋盘相同）
EP_NONE = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1"
EP_E3 = "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq e3 0 1"

# --- Stage 4：mate-in-2 题库（每个都已用本实现探测过答案，非猜测） ----------

# 阶梯杀（两步车杀）：1.Rb7 把黑王锁在第 8 横线，黑方只有 Kg8 一手，2.Ra8#。
# 这是「第一手不将军」的典型——Rb7 不是将军，排序必须仍把它搜到。
LADDER_MATE2 = "7k/8/8/8/8/8/1R6/R5K1 w - - 0 1"

# 等着杀：1.Qg5!（**不将军**）之后黑方只有 Kh8 与 f3 两手，两者都被 2.Qg7# 解决。
# 排局里这类「安静键着」很常见，用来验证搜索没有偷偷退化成「只搜将军着法」。
QUIET_KEY_MATE2 = "8/7k/5K2/Q7/5p2/8/8/8 w - - 0 1"

# 将军键着的两步杀：1.Qe6+ Ka3 2.Qb3#。与 QUIET_KEY_MATE2 配对，
# 使「键着是将军」与「键着不是将军」两种情况都有夹具。
CHECKING_KEY_MATE2 = "8/8/8/7p/8/7Q/k1K5/8 w - - 0 1"

# 逼和陷阱：Qc6?? 会立刻把黑王逼和（d8 王无子可动且未被将军），
# 正解是 1.Kd6 Ke8 2.Qg8#。用来验证搜索把逼和当成「无解」而不是「取胜」。
STALEMATE_TRAP_MATE2 = "3k4/8/4K3/8/2Q5/8/8/4p3 w - - 0 1"

# 白方最好也只能逼和（Qg5 就是那手逼和着），两步以内**没有**将杀。
# 与 STALEMATE_TRAP_MATE2 对照：同样是「存在逼和着法」，一个另有解、一个无解。
ONLY_STALEMATE = "7p/7k/8/1Q6/8/8/1K6/8 w - - 0 1"

# 黑方先走的两步杀：1...Kg6! 之后白王在 h8 无路可走（g7/h7 都被黑王控制），
# 白方只能动 c3 的马，2...Re8#。用来验证求解器不假设白方。
BLACK_MATE2 = "7K/8/8/4r1Pk/8/8/2N5/8 b - - 0 1"

# **只有升变为车才能解出**的两步杀（默认档只升后，会解不出来）：
#   1.e8=Q?? 是逼和——黑王 h4 的 h5/g5/h3/g4/g3 全被 Qe8 与 Qg2 控制且未被将军；
#   1.e8=R!  放走 h5，黑方 1...Kh5 之后 2.Rh8#（R 封 h 线，Qg2 封 g 线）。
# 这是 promotion_full 开关在 mate-in-2 上产生**可观测差异**的实证，
# 补上了 Stage 3 在 mate-in-1 上穷举搜索也没能找到的那类局面。
UNDERPROMOTION_MATE2 = "8/4P3/8/K7/7k/8/6Q1/2p5 w - - 0 1"

# 同型的第二个例子：1.c8=Q?? 逼和（Ka7 的 a6/b6/b7 全被 Qc8 与 Rb1 控制），
# 1.c8=R! 逼出 1...Ka6（b6/b7 被 Rb1 控制）2.Ra8#。
UNDERPROMOTION_MATE2_B = "8/k1P5/8/8/3K4/8/8/1R2p3 w - - 0 1"

# 防守方的低升变：1.Bf6 之后只有 1...c1=N+ 能拖延，standard 报两步，full 是三步。
UNDERPROMOTION_DEFENSE = "6k1/6B1/8/6N1/8/1K6/2pp4/7R w - - 0 1"

# 只有吃过路兵能解将，分别覆盖白先和黑先。
EN_PASSANT_ONLY_DEFENSES = (
    ("8/8/8/k1bpP2b/4K3/5r2/8/3r4 w - d6 0 1", "e5d6"),
    ("6R1/8/R7/7k/5pP1/7K/8/8 b - g3 0 1", "f4g3"),
)

# 两步以内无解的复杂中局：Kiwipete。用来量测剪枝收益（见 tests/test_search.py）
KIWIPETE_MATE_SEARCH = KIWIPETE

SEARCH_FENS = LEGAL_FENS + (
    LADDER_MATE2,
    QUIET_KEY_MATE2,
    CHECKING_KEY_MATE2,
    STALEMATE_TRAP_MATE2,
    ONLY_STALEMATE,
    BLACK_MATE2,
    UNDERPROMOTION_MATE2,
    UNDERPROMOTION_MATE2_B,
)

# --- SAN 记谱：消歧夹具（同种棋子能走到同一格，必须写出出发格） -------------
# 消歧规则是「够用就好」：先试直线，再试横线，都不够才写完整格名。
# 这三个局面各隔离一档，且都探测过——非走子方没有被将军，是可达局面。

# 两车同在 a 线：Ra4 有两个来源，用横线区分 -> R1a4 / R8a4
TWO_ROOKS_SAME_FILE = "R7/8/8/8/8/7k/8/R6K w - - 0 1"

# 两车同在第 8 横线：Rb8 有两个来源，用直线区分 -> Rab8+ / Reb8+
TWO_ROOKS_SAME_RANK = "R3R3/8/8/8/8/8/8/1k5K w - - 0 1"

# 三匹马都能到 d4，且直线与横线各有一对重复 -> Nb3d4 / N5d4 / Nfd4
THREE_KNIGHTS = "7k/8/8/1N6/8/1N3N2/8/7K w - - 0 1"

DISAMBIGUATION_FENS = (
    TWO_ROOKS_SAME_FILE,
    TWO_ROOKS_SAME_RANK,
    THREE_KNIGHTS,
)

# 记谱测试要遍历的局面：只收「合法且非走子方未被将军」的正常局面。
# KING_CAPTURABLE 这类刻意构造的非法局面不在其中——它的 SAN 会写成吃王，
# 没有记谱学意义。
NOTATION_FENS = (
    START,
    KIWIPETE,
    BACK_RANK_MATE1,
    BLACK_EP_CAPTURE,
    CASTLING_BOTH_SIDES,
    PROMOTION_PENDING,
    PROMOTION_WITH_CAPTURE,
    PAWN_TWO_CAPTURES,
    BASE_COUNTERS,
) + DISAMBIGUATION_FENS
