# ChessMateSolver

用 Python 实现的国际象棋**一至三步强制将杀求解器**。面向国际象棋学习者和题目整理者。可以自行摆棋、输入 FEN 或直接列出棋子坐标。
程序为当前走子方寻找最短的强制将杀，并展示对手尽量延迟将杀时的一条主线。

北京大学 2026 秋 CS101 课程大作业。

[下载 Windows x64 单文件版](https://github.com/K-S-Apocalypse/chessmatesolver/releases/latest/download/ChessMateSolver.exe) · [发布说明与 SHA-256](https://github.com/K-S-Apocalypse/chessmatesolver/releases/latest) · [查看 CI 结果](https://github.com/K-S-Apocalypse/chessmatesolver/actions/workflows/ci.yml)

[课程报告 PDF](docs/course_report.pdf) · [Markdown 原稿](docs/course_report.md) · [报告对应代码 b21c527](https://github.com/K-S-Apocalypse/chessmatesolver/tree/b21c527d70a7227106e39cd273c0109d7f4cebaf) · [原提交快照 cs101-final](https://github.com/K-S-Apocalypse/chessmatesolver/tree/cs101-final)

---

## 快速演示

Windows x64 用户可直接双击下载的 `ChessMateSolver.exe`，无需安装 Python。可在下载目录用 PowerShell 执行 `Get-FileHash .\ChessMateSolver.exe -Algorithm SHA256`，与发布页的校验值核对。

从源码运行需要 Python 3.10+，桌面端还需要 Tkinter。在项目根目录执行以下命令。

```bash
python gui.py
python main.py solve --pieces "Ke5 Qd1 | Kh7 | w"
python main.py solve --fen "8/7k/8/4K3/8/8/8/3Q4 w - - 0 1"
```

两条求解命令均返回 **`1. Kf6 Kg8 2. Qg4+ Kf8 3. Qc8#`**。可以在桌面端切换防守，观察对手如何延长将杀过程。

1. 选题库第 20 题，点「开始求解」。点击棋谱中的 `1. Kf6`。
2. 在「防守分支」里选 `Kh6`。白方下一手 `Qh1#` 即可将杀。
3. 再点 `1. Kf6`，切回 `Kg8`。这次需要两步才能将杀，点「播放」看完整变化。

![坐标输入与三步主线，选中 Kf6 后可切换黑方防守](docs/images/desktop.png)

[查看改走 Kh6 后的将杀截图](docs/images/variation.png)

桌面自定义题和命令行 `solve` 现在都默认搜索三步并允许四种升变。以前的 CLI 默认设置可用 `--moves 1 --rules standard` 复现。对照第 1 题，`full` 能找到 `1. e8=R Kh5 2. Rh8#`，只升后的 `standard` 在两步内无解。

## 搜索分析与多解首着

选中第 20 题，完成求解后即可使用以下功能。无需开启难度评分。

- **搜索分析**　点击棋盘上方的按钮，在 1、3、5 半着三行中切换。条形长度表示该轮访问节点数。用“上一例”和“下一例”查看实际截断的位置和跳过的候选。
- **全部首着**　点击主线棋谱旁的按钮，或打开分析窗口的“最短首着”。第 20 题可以先走 `Kf6`、`Qg4` 或 `Qg1`。双击一行即可在棋盘上查看对应主线，再尝试切换防守。
- **配置对比**　点击“开始对比”，在同一局面逐项启用剪枝、置换表、将军排序和末手筛选。每组限时 3 秒。超时组不参与耗时比较。[查看实测示例](docs/images/compare.png)

![第 20 题的搜索轮次与剪枝实例](docs/images/search.png)

![三种等长首着各有一条最强防守主线](docs/images/first_moves.png)

首着枚举单独使用一份与主搜索相同的限时。停止分析、切换分析页或超时时，原主线仍可回放。切换首着后，整题统计和评分保留原主线的结果。重新输入局面或更改搜索设置会清除分析记录。

```bash
python main.py solve --pieces "Ke5 Qd1 | Kh7 | w" --all-first --analysis --time
```

`--analysis` 给出逐轮统计，`--time` 补充耗时。`--all-first` 枚举所有能在最短步数内强制将杀的首着，每种只列一条最长防守主线。首着枚举超时返回 4，已得到的将杀结论仍有效。

## 求解自己的题目

桌面端启动后直接进入自定义局面，默认 **3 步、`full` 规则、每题 30 秒**。

- **新建摆棋**打开空棋盘。选择棋子后左键放置，右键删除，指定白先或黑先，再点「应用局面」。点击「编辑局面」可以从当前显示的局面继续调整。
- **FEN 输入**支持粘贴四至六段 FEN。按回车预览，或直接点「开始求解」。更改输入会清空旧棋谱、棋盘和统计。
- **棋子坐标**在同一输入框填写 `Ke5 Qd1 | Kh7 | w`。竖线分隔白棋、黑棋、走子方，棋子之间用空格分隔。颜色由分组决定。K、Q、R、B、N、P 分别表示王、后、车、象、马、兵。走子方填 `w` 或 `b`。
- **示例题库**按题目设置推荐步数。重新输入 FEN 或应用摆棋后，自动恢复进入题库前的自定义步数、规则和限时。设置在当前窗口内保留。
- **评估难度**默认关闭。打开后可点击「评分依据」查看六项得分及原因。关闭评分会保留棋谱和回放位置。
- **搜索超时**后可在限时下拉框选择「不限时」，再点「开始求解」。随时可以点「停止」。超时和取消都表示目标深度的结果未知。若起始局面已被将杀或逼和，直接显示终局。

易位权和过路兵格会改变合法着法。空棋盘默认这两项均为 `-`，题目另有指定时请填写。求解前会检查双方的王、底线兵、易位权和过路兵信息。[校验范围](docs/rules_scope.md)列出具体条件。

坐标输入默认无易位权和过路兵格。可在走子方后加这两个字段，也可再加半步计数和回合数。例子 `Kh7 Bg7 Ra5 Pg5 Pf3 Pg3 | Kh5 Pf5 | w - f6 0 2` 可走 `gxf6#`。命令行的 `--pieces`、`--fen`、`--file` 三选一，批量文件仍使用 FEN。

## 课程知识与核心设计

| 问题 | 设计与取舍 |
| --- | --- |
| 怎样还原局面？ | 8×8 矩阵配合走子方、易位权和过路兵格。递归时保存改动，返回时撤销。增量 Zobrist 键用于查找重复局面。 |
| 如何证明最短？ | 迭代加深依次搜索 1、3、5 个半着。进攻方只需找到一种必胜着法，防守方任一应对能逃脱就能推翻它。Negamax 在换手时取负，按杀步距离决定双方选择。 |
| 怎样减少重复工作？ | Alpha-Beta 跳过不能改变上层选择的分支。置换表同时区分局面键、剩余深度和已走半着，保留精确值或上下界。主线按完整窗口重建。 |
| 为什么有多个首着？ | 已知最短杀步后，对其余合法首着逐一搜索。对手在剩余深度的分数若为负，该着就能强制取胜。若能更快取胜，先前较浅的搜索就已成功。 |
| 如何解释剪枝？ | [逐轮记录](src/chessmate/trace.py)从实际搜索取样，每轮最多保留 8 处局部分支。截断次数只统计真正跳过同层后续候选的情况，跳过数不包含这些候选的子树。节点数含缓存命中和主线重建。 |

设平均分支数为 b，半着深度为 d，缓存条目为 T。单次全宽搜索最坏时间为 O(b^d)，搜索额外空间为 O(bd + T)。第 20 题逐轮访问 30、894、3,014 个节点，第三轮含 419 个主线重建节点。对比不同配置时，额外排序可能让节点较少的运行反而更慢。

[设计与历史实验](docs/design.md) · [命令、样例与测试索引](docs/reference.md) · [规则范围](docs/rules_scope.md)

## 练习难度

桌面端的「评估难度」默认关闭。可在求解前勾选，也可在解出后直接开启。关掉开关会停止评分并隐藏分数，棋谱与求解结论保留。开启时先显示主线和难度初估，再用本题剩余的搜索时间分析首着和防守。点击「停止评分」可保留初估和棋谱。切换防守会优先计算所选分支，整题评分始终对应起始局面与原主线。若切换时评分仍在进行，保留初估。

命令行在 `solve` 后加 `--difficulty` 可查看同样的评分和明细。

```bash
python main.py solve --difficulty --pieces "Ke5 Qd1 | Kh7 | w"
python main.py solve --difficulty --fen "8/4P3/8/K7/7k/8/6Q1/8 w - - 0 1"
python main.py solve --difficulty --file examples/mate_in_two.fen --moves 2
```

使用 `full` 规则时，完整分析还会给出 **Lichess 题目参考分**。该分数由本地模型估计，无需联网。模型用 360 道 [Lichess 公开题目](https://database.lichess.org/#puzzles)拟合，在另外 180 道题上的平均绝对误差约为 249 个评分点。三步杀的误差约为 300 点，尤其容易低估高难度题。详见[校准报告与复现步骤](docs/difficulty_calibration.md)。

[评分模块](src/chessmate/difficulty.py)保留独立的百分制和星级，按下表加分。分数越高，预计练习难度越大。六项权重属于设计假设。Lichess 参考分还结合了其他局面特征，不能从百分制直接换算，也不能推断个人棋力。

| 项目 | 上限 | 计分方式 |
| --- | ---: | --- |
| 将杀深度 | 30 | 实际最短杀步为 1、2、3 步时分别计 0、15、30 分 |
| 首着隐蔽性 | 20 | 将军计 0 分，未将军的吃子或升变计 10 分，其余计 20 分 |
| 候选着法 | 10 | 除主线首着外，每满 4 种合法首着加 1 分 |
| 特殊战术 | 10 | 原主线中进攻方走过易位、吃过路兵或低升变，合计加 10 分 |
| 首着唯一性 | 15 | 可达成最短杀的首着有 1、2、3、4 种及以上时分别计 15、8、4、0 分。所有合法首着都能成功时计 0 分 |
| 防守变化 | 15 | 主线首着后，能应对所有防守的下一步进攻着法最少需要几种。每多于 1 种加 5 分，最多 15 分 |

例如有三种防守时，如果同一手棋能应对全部防守，防守变化计 0 分。如果最少需要两种走法，则计 5 分。三步题允许对手走弱后提前将杀。多解题的首着隐蔽性、特殊战术和防守变化可能随所选主线变化。

初估取前四项之和除以 70，折算至百分制并四舍五入。完整评分直接累加六项。0–20、21–40、41–60、61–80、81–100 分依次对应一至五星，分别为入门、简单、中等、困难、挑战。

评分使用独立的搜索状态，求解节点数和耗时只统计主搜索。若评分超时，保留初估和已找到的将杀结论。求解超时、起始局面已终局或步数上限内无解时，均不给出分数。

## 测试与复现

[GitHub Actions](.github/workflows/ci.yml) 在推送到 main 和提交 PR 时运行 Linux（Python 3.10）及 Windows（Python 3.13）测试。两端均启用 Tk，Windows 还会构建单文件版并执行 `--self-test`。下文的两组大规模压力测试可单独运行。

在项目根目录运行。核心功能仅依赖标准库，独立核验需要开发依赖。无图形环境可省略设置窗口测试变量的命令。

```powershell
python -m pip install -r requirements-dev.txt
$env:CHESSMATE_TK_TEST = "1"
python -m unittest discover -s tests -t .
python benchmarks/verify.py --first-csv first-local.csv
```

Windows、Python 3.13.15 下启用 Tk 测试后 557 项通过。禁用第三方包时 547 项通过，另有 10 项跳过。随机对局核对 1,000 个局面，54 项任务、94 个防守分支均与 python-chess 一致。21 项有多个最短首着，合计检查 [119 条首着主线](benchmarks/first_moves.csv)。此前用 Stockfish 18 核验时，46 项可比较杀步一致，8 项未判定。

在项目根目录运行 `python -m benchmarks.robustness` 可单独复测随机残局、FEN 变异、中断恢复和黑白镜像。[鲁棒性测试记录](docs/test_report.md#鲁棒性测试)列出样本分布、随机种子和复现参数。

运行 `python -m benchmarks.mate_three --workers 4` 可复测 [1,000 个最短恰好三步的随机局面](benchmarks/mate_three.csv)。其中 400 个为复杂局面，600 个有易位、吃过路兵或升变首着。python-chess 独立核验了全部 3,603 条首着主线。[抽样和验证方法](docs/test_report.md#三步杀专项测试)

`solve`、`moves --legal` 与 `perft --legal` 共用局面检查。例如 `4k3/8/8/8/8/8/4R3/K7 w - - 0 1` 中非走子方已受将，三个命令都会拒绝。伪合法实验仍能读入合成局面。超时和取消表示目标深度结论未知。

[验证报告](docs/test_report.md) · [实机试用任务](docs/usability.md) · [阶段记录](docs/roadmap.md)

## Windows 单文件构建

在 Windows x64、带 Tkinter 的 Python 3.13 环境中，从项目根目录执行以下 PowerShell 命令。只有构建时需要 PyInstaller。

```powershell
python -m pip install pyinstaller==6.22.3
python -m PyInstaller --noconfirm ChessMateSolver.spec
$test = Start-Process -FilePath .\dist\ChessMateSolver.exe -ArgumentList '--self-test' -WindowStyle Hidden -Wait -PassThru
$test.ExitCode
```

生成的 `dist\ChessMateSolver.exe` 可单独复制，包含运行环境、54 道示例题和本地评分模型。自检成功返回 0。最终用户无需安装 Python、Stockfish 或开发依赖。仓库保留[构建配置](ChessMateSolver.spec)，构建产物不纳入源码版本控制。

## 局限与改进

- 两个入口都只开放 1–3 步。分支多的局面可能超时，目标深度的答案仍然未知。
- `standard` 只允许升后，`simple` 还关闭易位和吃过路兵。两档都限制攻守双方，可能漏解、低估杀步或误判终局。请切回默认的 `full` 重新求解，命令行使用 `--rules full`。[防守反例](docs/rules_scope.md#简化规则对防守的影响)
- `full` 包含易位、吃过路兵和四种升变。当前不判五十步规则、三次重复或子力不足和棋。
- 求解入口检查局面中可直接识别的矛盾，无法证明局面能由合法对局到达。
- 目前不接受 SAN 棋谱作为输入，不支持 Chess960。题库以教学构造题为主，无法代表所有实战局面。

## 来源与 AI 使用声明

项目采用 FEN、SAN、UCI 记法与 Zobrist 哈希，核心搜索和着法生成位于 `src/chessmate/`。
[题库](examples/puzzles.csv)来自项目示例、测试夹具与本地候选题。前 20 项沿用原题号，第 21 至 51 项来自候选题，第 52 至 54 项分别用镜像过路兵题、移除底线兵的升变题和 Kiwipete 三步复测构成。Codex 使用独立合法着法枚举复核了每项答案。
[python-chess](https://github.com/niklasf/python-chess) 和
[Stockfish](https://github.com/official-stockfish/Stockfish) 用于外部核验，不随源代码分发。

本轮使用 OpenAI Codex 阅读既有实现、扩充题库、修复回放与 CLI 提示、编写测试和整理实测报告。
Codex 还协助编写练习难度模块、接入桌面端和命令行，并从 Lichess 公开题库抽样、拟合模型、复跑评分和整理[难度评估](docs/difficulty_calibration.md)。
[协作记录](docs/ai_collaboration.md)列出了问题、改动和复核方法。
项目作者提出支持任意自定义题目、在三步内给出最短强制杀法或限深无解的目标，确定先验证求解流程，再完善交付，并提出优先展示搜索过程和多解首着。Codex 实现分析窗口和首着枚举，增加独立对照与回归测试。

## 许可证

[MIT](LICENSE)。
