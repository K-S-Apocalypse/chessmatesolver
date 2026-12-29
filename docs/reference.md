# 命令、样例与测试索引

[返回项目首页](../README.md)

## 安装与运行

求解时可加 `--analysis --time` 显示每轮统计、加 `--all-first` 列出全部最短首着及主线。参见 [快速演示](../README.md#快速演示)。

**环境**：Python 3.10 或更高（开发环境为 Python 3.13.15 / Windows 11）。
**依赖**：无。核心功能仅使用标准库，`requirements.txt` 故意为空。

无需安装，直接运行：

```bash
# 渲染单个局面
python main.py show --fen "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"

# 输出 Zobrist 键并用 Unicode 棋子渲染
python main.py show --key --unicode

# 批量处理题库文件（'#' 起始为注释行）
python main.py show --file examples/sample_positions.fen

# 不带参数则显示标准起始局面
python main.py show

# 列出某局面的全部伪合法着法（UCI 记谱）
python main.py moves --fen "4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1"

# 只列合法着法（过滤掉走完后己方被将军的那些），并附一行 SAN 记谱
python main.py moves --legal --fen "8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1"

# 换规则集对照：关掉吃过路兵后 d4e3 消失，着法数 7 -> 6
python main.py moves --fen "4k3/8/8/8/3pP3/8/8/4K3 b - e3 0 1" --rules simple

# perft 自检：统计着法树各层节点数并计时（加 --legal 统计合法节点数）
python main.py perft --depth 4
python main.py perft --legal --depth 4

# 求解一步杀：给出 SAN 棋谱（附 UCI）、终局局面与访问节点数
python main.py solve --fen "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"

# 求解两步杀：逐半着打印主线（指定两步上限）
python main.py solve --moves 2 --fen "7k/8/8/8/8/8/1R6/R5K1 w - - 0 1"

# 连棋盘一起渲染（原始局面 + 将杀后的局面）
python main.py solve --fen "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1" --board --unicode

# 额外输出搜索耗时（默认关闭，以保证输出可逐字节复现）
python main.py solve --moves 2 --fen "7k/8/8/8/8/8/1R6/R5K1 w - - 0 1" --time

# 批量求解题库
python main.py solve --moves 1 --file examples/mate_in_one.fen
python main.py solve --moves 2 --file examples/mate_in_two.fen
python main.py solve --moves 3 --rules full --limit 30 --file examples/mate_in_three.fen

# 不限时，仍只搜三步以内。按 Ctrl+C 停止
python main.py solve --no-limit --fen "8/7k/8/4K3/8/8/8/3Q4 w - - 0 1"
```

`solve` 的 `--moves` 支持 1 到 3，默认 3，`--rules` 默认 `full`。`moves` 和 `perft` 仍默认 `standard`。`--limit` 指每题的搜索秒数，默认 30，必须为有限正数。
`--no-limit` 与 `--limit` 互斥。搜索时按 Ctrl+C 会终止本批任务并返回 130。
正常完成返回 0，包含指定步数内无解和起始局面已终局。FEN 或棋子坐标错误、求解局面矛盾返回 1，文件错误返回 2，
不支持的步数或无效限时返回 3，主搜索或全部首着枚举超时返回 4。批量运行会继续处理下一题，若同时有非法 FEN 和超时则返回 1。

**Windows 编码提示**：控制台默认可能是 GBK，会让中文与 Unicode 棋子变成乱码。
`main.py` 已在启动时把标准输出切换为 UTF-8；若仍有问题，可执行 `chcp 65001`
或设置环境变量 `PYTHONIOENCODING=utf-8`。

### 运行测试

核心测试只需标准库。未安装 python-chess 时会跳过引擎报告分类、独立分支核验和三步杀专项样本检查。窗口测试需显式启用，在 PowerShell 中设置 `$env:CHESSMATE_TK_TEST = "1"`，或在 Linux 下运行 `CHESSMATE_TK_TEST=1 xvfb-run -a python -m unittest discover -s tests -t .`。

```bash
# 方式一：标准库，无需安装
python -m unittest discover -s tests -t .

# 方式二：若已安装 pytest
python -m pip install -r requirements-dev.txt
pytest
```

---

## 功能展示

```
$ python main.py show --fen "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1" --key --unicode
输入 FEN : 6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1
规范 FEN : 6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1
Zobrist  : 0xa248c62354a7e7b7
  ┌───┬───┬───┬───┬───┬───┬───┬───┐
8 │ . │ . │ . │ . │ . │ . │ ♚ │ . │
  ├───┼───┼───┼───┼───┼───┼───┼───┤
7 │ . │ . │ . │ . │ . │ ♟ │ ♟ │ ♟ │
  ...
1 │ ♖ │ . │ . │ . │ . │ . │ ♔ │ . │
  └───┴───┴───┴───┴───┴───┴───┴───┘
    a   b   c   d   e   f   g   h
走子方: 白方
```

完整样例输出见 [`examples/expected_output.txt`](../examples/expected_output.txt)，
可离线核对，无需实际运行。

### 着法生成与 perft 自检

```
$ python main.py moves --fen "8/P6k/8/8/8/8/7K/8 w - - 0 1" --rules full
输入 FEN : 8/P6k/8/8/8/8/7K/8 w - - 0 1
伪合法着法 9 个（规则集 full）:
  a7a8q a7a8r a7a8b a7a8n h2g3 h2h3 h2g2 h2g1 h2h1

$ python main.py moves --fen "8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1" --legal
输入 FEN : 8/8/8/8/k2Pp2Q/8/8/3K4 b - d3 0 1
合法着法 6 个（规则集 standard）:
  a4a5 a4b5 a4b4 a4a3 a4b3 e4e3
  SAN: Ka5 Kb5 Kb4 Ka3 Kb3 e3

$ python main.py perft --depth 4
输入 FEN : rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1
规则集   : standard（castling=True, en_passant=True, promotion_full=False）
depth          节点数      耗时(s)           节点/秒
    1           20     0.0000        613,497
    2          400     0.0004      1,100,716
    3         8902     0.0068      1,313,289
    4       197742     0.1483      1,333,753
注：本次统计的是**伪合法**节点数（允许送将/吃王；易位检查王经过的格子是否受攻击）。
```

`SAN:` 一行只在 `--legal` 下出现。原因是 SAN 的消歧必须以**合法着法集合**为候选集：
拿伪合法列表去消歧，会把送将着法也算成竞争者，写出实际下不出来的 `Rad8` 之类记谱。

depth 1/2/3 的节点数与社区公开的合法 perft 值逐位相同，这是着法生成器正确性的
外部对照证据。纯 Python 的伪合法吞吐约 **130 万节点/秒**；加上 `--legal` 过滤后
降到约 **18.6 万节点/秒**（均为 Python 3.13 / Windows 11 / 单核实测）。耗时列依赖
运行环境，重跑会变化，节点数列不变。

完整样例输出见 [`examples/movegen_output.txt`](../examples/movegen_output.txt)。

### 求解一步杀

```
$ python main.py solve --fen "6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1"
输入 FEN : 6k1/5ppp/8/8/8/8/5PPP/R5K1 w - - 0 1
局面状态 : 进行中（走子方有合法着法，未被将军）
求解目标 : 白方在 3 步以内将杀（规则集 full）
结论     : 白方可在 1 步内将杀
将杀着法 : 1. Ra8#
           UCI: a1a8
主线展开 :
  1. 白方 Ra8#    (a1a8) → R5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 1 1
终局判定 : 已被将杀（走子方无合法着法）
访问节点 : 3

$ python main.py solve --fen "r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1"
输入 FEN : r5k1/5ppp/8/8/8/8/5PPP/6K1 b - - 0 1
局面状态 : 进行中（走子方有合法着法，未被将军）
求解目标 : 黑方在 3 步以内将杀（规则集 full）
结论     : 黑方可在 1 步内将杀
将杀着法 : 1... Ra1#
           UCI: a8a1
主线展开 :
  1. 黑方 Ra1#    (a8a1) → 6k1/5ppp/8/8/8/8/5PPP/r5K1 w - - 1 2
终局判定 : 已被将杀（走子方无合法着法）
访问节点 : 3
```

记谱是**双写**的：`将杀着法` 行给 SAN（人类读的棋谱），紧接着的 `UCI:` 行给坐标串
（机器读的），`主线展开` 每行也是 SAN 在前、括号里附 UCI。两者不做成开关二选一——
SAN 给学习者看，UCI 让评阅者能与测试夹具、外部引擎逐字对照，缺一个都会降低可核对性。

第二个例子是同一构型的**黑先**版本：求解方向是「当前走子方」，不假设白方；它的主线
以黑方着法开头，按 PGN 惯例写成 `1... Ra1#`（三个点表示白方那一手被省略）。
访问 3 个节点 = 根局面 + 将杀子节点 + 主线重建时重新确认的同一子节点。

无解时的输出同样明确，并且措辞限定在搜索深度之内：

```
$ python main.py solve --moves 1 --fen "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
...
结论     : 白方在 1 步以内无法将杀
访问节点 : 21
注：这只说明在当前搜索深度内没找到解，不代表该局面不可能将杀。
```

### 求解两步杀

```
$ python main.py solve --moves 2 --fen "7k/8/8/8/8/8/1R6/R5K1 w - - 0 1"
输入 FEN : 7k/8/8/8/8/8/1R6/R5K1 w - - 0 1
局面状态 : 进行中（走子方有合法着法，未被将军）
求解目标 : 白方在 2 步以内将杀（规则集 full）
结论     : 白方可在 2 步内将杀
将杀着法 : 1. Rb7 Kg8 2. Ra8#
           UCI: b2b7 h8g8 a1a8
主线展开 :
  1. 白方 Rb7     (b2b7) → 7k/1R6/8/8/8/8/8/R5K1 b - - 1 1
  2. 黑方 Kg8     (h8g8) → 6k1/1R6/8/8/8/8/8/R5K1 w - - 2 2
  3. 白方 Ra8#    (a1a8) → R5k1/1R6/8/8/8/8/8/6K1 b - - 3 2
终局判定 : 已被将杀（走子方无合法着法）
访问节点 : 584
```

这是阶梯杀，`1.Rb7` **不将军**——它只是把黑王锁在第 8 横线。搜索不做「只搜将军
着法」的裁剪，所以这类安静键着（quiet key）的排局能解出来：

```
$ python main.py solve --moves 2 --fen "8/7k/5K2/Q7/5p2/8/8/8 w - - 0 1"
结论     : 白方可在 2 步内将杀
将杀着法 : 1. Qg5 Kh8 2. Qg7#
           UCI: a5g5 h7h8 g5g7
访问节点 : 1752
```

逼和陷阱也能绕开。下例 `1.Qc6??` 会立刻逼和，正解是 `1.Kd6!`：

```
$ python main.py solve --moves 2 --fen "3k4/8/4K3/8/2Q5/8/8/8 w - - 0 1"
将杀着法 : 1. Kd6 Ke8 2. Qg8#
           UCI: e6d6 d8e8 c4g8
访问节点 : 472
```

[离线样例](../examples/solve_output.txt)包含 22 段命令输出。另有[一步题](../examples/mate_in_one.fen)、
[两步题](../examples/mate_in_two.fen)和[三步题](../examples/mate_in_three.fen)。
两步文件第 4、6、8 题已去掉底线兵，保留为 CLI 示例。原始合成局面仍可用于底层测试。

### 合法 perft：Stage 3 最有力的外部对照

```
$ python main.py perft --legal --depth 4
depth          节点数      耗时(s)           节点/秒
    1           20     0.0001        134,138
    2          400     0.0022        179,003
    3         8902     0.0480        185,472
    4       197281     1.0750        183,513
注：本次统计的是**合法**节点数（已过滤送将着法；易位检查王经过的格子是否受攻击）。
```

depth 1–4 的 **20 / 400 / 8902 / 197281** 与社区公布的合法 perft 表逐位相同。
节点总数相等仍可能掩盖相互抵消的错误，因此随机对局还逐个比较了合法着法集合。

---

## 测试索引

| 测试文件 | 覆盖内容 |
| :--- | :--- |
| `test_analysis.py` | 截断样本、首着集合、限时、配置对比、合法输入和防守覆盖计分 |
| `test_constants.py` | 棋子编码的位运算性质、坐标往返、方向表合法性、字符表双射 |
| `test_fen.py` | 往返一致性、逐格核对、连续空格数字、超长计数与进位边界 |
| `test_position.py` | 相等性语义（四项状态决定判等、计数不决定）、拷贝独立性、底层修改器与哈希同步 |
| `test_zobrist.py` | 增量键 == 全量重算键、对易位权/过路兵/走子方的敏感性、原语自逆性 |
| `test_move.py` | UCI 记谱往返、易位表示为王的移动、排序键的确定性 |
| `test_rules.py` | 三档规则预设的差异、不可变性与可哈希性 |
| `test_attack.py` | **`attack_map`（正向全量）与 `is_attacked`（反向射线）两套独立实现互相验证**；兵的攻击范围 ≠ 可走范围；射线被首个棋子阻挡；王被吃掉后 `is_in_check` 返回 False 而不崩溃 |
| `test_movegen.py` | 逐条规则的最小反例（兵的四种走法、马跳、滑动阻挡、升变、吃过路兵）+ 全夹具性质断言（不吃己方子、起点终点不同格、只有兵能升变且只在底线、双步推只在初始行、生成不改动局面） |
| `test_make_unmake.py` | 全夹具 × 全着法的 make→unmake 往返，逐位断言 FEN 与 Zobrist 键；易位权丧失的三种触发（王离开、车离开、车被吃）；过路兵格的产生与清除；半步/全步计数；升变与易位时车的还原 |
| `test_perft.py` | **与公开合法 perft 值对照**（起始局面 20/400/8902）；depth 4 的伪合法/合法差距 461 被固定下来；**与「不使用 unmake」的独立实现对拍**；同键 ⟹ 局面相等的分组验证与转置率统计 |
| `test_legal.py` | **合法 perft depth 1–4 = 20/400/8902/197281 与公布值逐位相同**；**合法列表 == 按定义独立重算的列表**（不调用 `legal.py` 的任何函数）；被过滤掉的着法逐个复验确实送将；吃过路兵暴露己方王、绝对钉、双将、王不能走到敌王相邻格四类最小反例；将杀/逼和/将军/进行中四种 `Status` 的互斥性与一致性 |
| `test_solver.py` | 5 道一步杀题的答案与终局 FEN；**每个「无解」结论都用独立暴力枚举复核**；节点计数口径的通用不变式（根 + 已检验子局面）；求解不修改传入局面；`MateResult` 冻结不可改；求解方向为当前走子方（黑先题目）；逼和不被误报为将杀 |
| `test_search.py` | **与一份独立编写的全宽穷举 oracle（无剪枝、无排序、无缓存）对拍 mate-in-1 与 mate-in-2 的每一个结论**；与 Stage 3 的 `solve_mate_in_one` 交叉验证；已知解的主线与节点数被固定；每条主线都被**实际走出来**并断言终局确实是将杀、长度恰为 `2N-1`、每一手在走的当时都合法；迭代加深报告的是最短解；逼和不计为取胜；关闭剪枝/排序后**结论不变**；关闭两者时节点数**恰好等于全宽合法着法树**；剪枝倍率实测；分数语义（`-MATE_SCORE` 为被杀、`MATE_SCORE - ply` 使短解更优）；`order_moves` 的稳定性与分组正确性；`generate_legal_moves_with_check` 的将军标记与独立复算一致；升变规则开关下只有 `full` 能解出的两步杀；求解不修改传入局面 |
| `test_notation.py` | SAN 的每种记法各钉一个已探测的答案（棋子字母、兵推/兵吃/吃过路兵、升变与低升变、三档消歧、`+`/`#` 后缀、易位、PGN 回合号）；**逼和不加后缀**（并断言走完确实逼和，保证测的是真逼和）；记谱不改动局面（FEN 与 Zobrist 键前后比对）；**结构性对拍**：每个夹具的每个合法着法都断言 SAN 的落点 == `move.to_square`、首字母 == 出发格上的棋子、含 `x` 当且仅当吃子，且 **SAN 在合法着法列表上是单射**（这正是消歧规则要保证的性质） |
| `test_cli.py` | 四个子命令的退出码与关键输出；`--rules` / `--legal` / `--time` 开关对输出的可见影响；`--moves 4` 返回 3 并说明原因；两步杀主线逐半着打印；**SAN 与 UCI 双写**（两者都必须出现）；`moves --legal` 才给 SAN 行；非法 FEN / 缺失文件 / 空文件的错误路径；批量求解不因单个坏输入中断；stdout 与 stderr 的分工 |
| `test_mate_three.py` | 三步杀、双方先手、置换表、超时和取消 |
| `test_mate_three_campaign.py` | 1,000 道专项样本的来源与特殊首着、镜像去重、排除短杀和简化规则下的防守 |
| `test_rating_switch.py` | CLI 按需评分、无解时不评分和停止后保留初估 |
| `test_validation.py` | 共享校验、易位和过路兵边界、混合批量输入与编码错误 |
| `test_desktop.py` | 自定义设置与题库隔离、摆棋和 FEN 求解一致性、旧结果清理、简化规则提示、关闭窗口时释放 Tk 变量和取消后台任务、长短防守分支切换 |
| `test_verify.py` | 引擎评分视角、未判定与分歧的分类、等长防守和较弱防守的核验，可选安装 python-chess |

**已覆盖的边界与异常情况**

- 棋盘行数不是 8、某行展开后不是 8 格
- 非法字符、数字 `0` 与 `9`、Unicode 数字（`isdigit()` 为真但非 ASCII）
- 走子方不是 `w`/`b`、易位权含非法字符或重复
- 过路兵格与走子方矛盾（白方走子却给了第 3 横线的目标格）
- 半步计数为负或非数字、全步数为 0
- 缺少王、某一方有两个王
- 四段简写 FEN 与六段完整 FEN 表示同一局面时必须判等
- **记录了过路兵格但没有兵能用**（`ep_square` 不得凭空造出着法）
- **双步推的途经格被占**与**落点被占**分别处理（前者禁止，后者允许吃子）
- 兵正前方有子时着法数为零；兵不能直吃
- 边角棋子的方向表越界（a 线、h 线、第 1、8 横线）
- **王被吃掉后的无王局面**：伪合法搜索会短暂出现，`is_in_check` 返回 False，
  `unmake_move` 仍能精确还原
- perft `--depth 0` 与负数深度不崩溃
- **吃过路兵导致己方王横向暴露**：`...exd3 e.p.` 同时移走两个兵，该着法伪合法
  但非法。这是静态钉分析最容易漏掉的一类，有专门的夹具与断言
- **绝对钉**：被钉住的马 6 个着法全部非法
- **双将**：吃掉其中一个将军子的着法仍然非法，只有动王可行
- **王不能走到与敌王相邻的格子**：伪合法但非法
- **已被将杀或逼和**时，桌面端与 CLI 直接报告终局。直接调用底层搜索时只访问根节点
- **逼和 ≠ 将杀**：`Status.STALEMATE` 与 `Status.CHECKMATE` 互斥，求解器不得
  把逼和报成将杀
- **`--moves` 为 0 或负数**：拒绝并返回退出码 3（`solve_mate` 层面则抛 `ValueError`）
- **搜索中的空着法列表**：「对手的所有应着都输」是一个全称命题，对**空集合平凡
  成立**。若不显式区分，逼和会被误判成将杀。`test_search.py` 里的 oracle 用一个
  显式的空列表判断挡住这一点，并有专门测试验证 oracle 自己也不会上当
- **一个局面有多条等价的两步杀**：`CHECKING_KEY_MATE2` 有两条。断言的是「报告
  的那一条确实能将杀、长度最短」，而不是「报告的是我预先写下的那一条」
- **求解不修改传入的局面**：逐位断言 FEN、Zobrist 键与相等性

### 测试的三个层次

1. **外部对照**：合法 perft 起始局面 depth 1–4 = 20 / 400 / 8902 / 197281，
   与公开的合法 perft 表核对。Stage 2 时只有
   depth 1–3 能对上；Stage 3 补上合法性过滤之后 **depth 4 也能对上了**。
2. **实现间对拍**：`attack.py` 里有正向、反向两套独立实现；`test_perft.py` 与
   `test_legal.py` 各有一份「只 copy 不 unmake」的独立 perft；`test_legal.py`
   按定义独立重算合法着法列表；`test_solver.py` 用暴力枚举复核每一个「无解」
   结论；`test_search.py` 里有一份**全宽穷举的 mate 判定 oracle**（无剪枝、无排序、
   无缓存，也不调用 `search.py` 的任何函数），与 `solve_mate` 在全部夹具上对拍
   mate-in-1 与 mate-in-2 的结论。这些都是互为 oracle 的关系，能抓住单侧写错。
   编写这份 oracle 时它自己先错了两次——把「已被将杀的局面」当成取胜、把剩余步数
   重复扣减——两次都被对拍暴露出来，正是这一层次存在的意义。
3. **自测基线**：其余 perft 数值与搜索的「访问节点」数由本实现生成，**不构成
   正确性证据**，只用于回归时提供「数字变了就必须能解释为什么」的信号——例如
   Stage 4 优化主线重建时，底线杀的节点数从 22 降到 3，这是一次**有意的**变化，
   必须能被解释。这一区分在 `test_perft.py`、`test_legal.py` 与 `test_search.py`
   的 docstring 里写明了。

可选脚本 `benchmarks/verify.py` 使用 python-chess 生成合法着法并独立枚举，
还可以调用本地 Stockfish。两者只用于测试，均不参与主程序求解。

---

## 目录结构

```text
chessmatesolver/
├── .github/workflows/ci.yml  Linux 和 Windows 回归测试、Windows 单文件构建与自检
├── ChessMateSolver.spec      PyInstaller 构建配置
├── src/chessmate/          核心包（纯逻辑，无第三方依赖、无图形界面）
│   ├── constants.py        棋子编码、坐标约定、方向表、易位几何表
│   ├── rules.py            规则集开关（三档预设）
│   ├── move.py             Move 数据类与 UCI 记谱
│   ├── position.py         Position：棋盘矩阵 + 三项局外状态；make/unmake
│   ├── fen.py              FEN 解析与序列化
│   ├── puzzles.py          题目名称、步数上限、局面和预期结果
│   ├── validation.py       桌面端与命令行共用的求解输入校验
│   ├── zobrist.py          Zobrist 随机表与增量哈希
│   ├── attack.py           攻击检测（反向射线 + 正向攻击矩阵两套实现）
│   ├── movegen.py          伪合法着法生成、perft 自检、UCI 着法查找
│   ├── legal.py            合法性过滤、Status、将杀/逼和判定、legal_perft
│   ├── solver.py           MateResult 与 mate-in-1 暴力求解器（现为测试参照）
│   ├── search.py           negamax + Alpha-Beta + 迭代加深、置换表、超时和取消
│   ├── trace.py           每轮统计和局部搜索树样本
│   ├── variations.py      等长首着判定与逐条主线重建
│   ├── difficulty.py       将杀练习难度、等长首着统计与防守变化分析
│   ├── calibration.py      用局面和主线特征估计 Lichess 题目分
│   └── notation.py         SAN 标准代数记谱（消歧、将军/将杀后缀、PGN 回合号）
├── src/chessmate_gui/      Tkinter 窗口、棋盘、编辑器、搜索图表与回放模型
├── gui.py                  桌面入口
├── benchmarks/             独立核验脚本、性能实验和原始数据
├── tests/                  单元测试（兼容 unittest 与 pytest）
│   └── fixtures.py         FEN 夹具集合，每个夹具只隔离一种行为
├── examples/               示例题库与可离线核对的期望输出
│   ├── puzzles.csv             桌面与独立核验共用的 54 项任务
│   ├── sample_positions.fen    FEN 解析与渲染题库（含一个故意的非法输入）
│   ├── mate_in_one.fen         一步杀题库（标准档 7 道有解 + 3 道无解）
│   ├── mate_in_two.fen         两步杀题库（5 道有解 + 1 道仅 full 规则有解 + 3 道无解）
│   ├── mate_in_three.fen       三步杀题库（黑白镜像与防守分支练习）
│   ├── expected_output.txt     show 子命令的期望输出
│   ├── movegen_output.txt      moves / perft 子命令的期望输出
│   └── solve_output.txt        solve 子命令与 --legal 开关的期望输出
├── docs/                   项目规划、规则范围、验证报告与协作记录
├── main.py                 命令行入口（show / moves / perft / solve）
├── requirements.txt        运行依赖（为空）
└── requirements-dev.txt    开发依赖（pytest、python-chess）
```
