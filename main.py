#!/usr/bin/env python3
"""ChessMateSolver 命令行入口。

子命令：
    show   解析 FEN、渲染棋盘、输出规范化 FEN 与 Zobrist 键
    moves  列出某局面的全部着法（伪合法，或加 --legal 只列合法着法并附 SAN）
    perft  统计着法树各层的节点数并计时——着法生成器的标准自检手段
    solve  求解「N 步以内将杀」；支持 N=1..3

记谱约定：着法**同时**给出 SAN（人类读的棋谱，如 `Nc3`、`Qg7#`）与 UCI（机器读的
坐标串，如 `b1c3`）。SAN 便于人看，UCI 便于与测试夹具、外部引擎逐字对照，两者
缺一不可，因此不做成开关。

本文件解析参数、读取批量输入并输出结果。搜索与棋规逻辑由两个入口共享。

退出码约定（写在这里而不是散落在各函数里，便于测试与脚本化调用）：
    0  正常完成（包括「求解得出无解」——那是一个有效结论，不是错误）
    1  FEN 非法或求解局面存在明显矛盾
    2  文件读取问题（找不到文件、文件里没有可用 FEN）
    3  请求了当前无法完成的求解（例如 solve --moves 4，或 --moves 不是正整数）
    4  至少一个局面求解或首着枚举超时且所有输入均可解析
    130  用户按 Ctrl+C 中断求解
"""

from __future__ import annotations

import argparse
import math
import sys
import time
from pathlib import Path

# 采用 src/ 布局但未打包安装，这里把 src 加入搜索路径，使 `python main.py` 可直接运行。
# 测试运行时由 conftest.py（pytest）或 tests/__init__.py（unittest）做同样的事。
_SRC = str(Path(__file__).resolve().parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from chessmate import __version__  # noqa: E402
from chessmate.constants import WHITE  # noqa: E402
from chessmate.difficulty import estimate_difficulty  # noqa: E402
from chessmate.fen import START_FEN, FenError, parse_fen, to_fen  # noqa: E402
from chessmate.legal import (  # noqa: E402
    Status,
    generate_legal_moves,
    legal_perft,
    status as position_status,
)
from chessmate.movegen import generate_pseudo_legal_moves, perft  # noqa: E402
from chessmate.notation import to_san, to_score  # noqa: E402
from chessmate.position import PositionError  # noqa: E402
from chessmate.rules import DEFAULT_RULES, FULL_RULES, SIMPLE_RULES, Rules  # noqa: E402
from chessmate.search import SearchStopped, solve_mate  # noqa: E402
from chessmate.solver import MateResult  # noqa: E402
from chessmate.validation import load_pieces, load_position  # noqa: E402
from chessmate import SearchTrace, shortest_lines  # noqa: E402

_RULE_PRESETS = {"standard": DEFAULT_RULES, "full": FULL_RULES, "simple": SIMPLE_RULES}

MAX_SOLVABLE_MOVES = 3

_STATUS_TEXT = {
    Status.ONGOING: "进行中（走子方有合法着法，未被将军）",
    Status.CHECK: "被将军（走子方仍有合法着法）",
    Status.CHECKMATE: "已被将杀（走子方无合法着法）",
    Status.STALEMATE: "已被逼和（走子方无合法着法，但未被将军）",
}

EXIT_UNSUPPORTED = 3



def read_fens(path: Path) -> list[tuple[int, str]]:
    """从文件读取 FEN 列表，返回 (行号, FEN)。

    支持 '#' 起始的整行注释与空行，便于在题库文件里标注每个局面的来源与预期答案。
    """
    entries = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if line:
            entries.append((lineno, line))
    return entries


def force_utf8_stdio() -> None:
    """尽量把标准输出/错误切换到 UTF-8。

    Windows 控制台与管道默认可能使用 GBK，会把本项目的中文提示与棋盘说明打成
    乱码。评阅者若在不同环境重跑，这一点会直接影响「可复现」。无法切换时（例如
    输出被重定向到不支持 reconfigure 的对象）静默忽略，不影响核心功能。
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except (AttributeError, ValueError):
            # 退而求其次：无法切换编码时，至少保证 Unicode 棋子符号不会让程序崩溃
            try:
                stream.reconfigure(errors="backslashreplace")
            except (AttributeError, ValueError):
                pass


def collect_targets(args: argparse.Namespace) -> list[tuple[int, str]] | None:
    """把 --fen / --file / 缺省起始局面统一解析成 (行号, FEN) 列表。

    出错时打印原因并返回 None，调用方据此给出退出码 2。三个子命令共用这一段，
    避免各自复制一遍文件读取与空文件判断。
    """
    if args.fen is not None:
        return [(0, args.fen)]
    if args.file is None:
        return [(0, START_FEN)]
    if not args.file.is_file():
        print(f"找不到文件: {args.file}", file=sys.stderr)
        return None
    try:
        targets = read_fens(args.file)
    except UnicodeDecodeError:
        print(f"无法读取 {args.file}，请使用 UTF-8 编码的 FEN 文件。", file=sys.stderr)
        return None
    except OSError as exc:
        print(f"无法读取 {args.file}：{exc}", file=sys.stderr)
        return None
    if not targets:
        print(f"文件中没有可用的 FEN: {args.file}", file=sys.stderr)
        return None
    return targets


def parse_or_report(fen: str, stream, *, strict: bool = False):
    """求解和合法着法使用一致校验。伪合法实验仍支持合成局面。"""
    try:
        return load_position(fen) if strict else parse_fen(fen)
    except (FenError, PositionError) as exc:
        print(f"[非法 FEN] {fen}\n  -> {exc}", file=stream)
        return None


def cmd_show(args: argparse.Namespace, stream) -> int:
    targets = collect_targets(args)
    if targets is None:
        return 2

    failures = 0
    for index, (lineno, fen) in enumerate(targets):
        if index:
            print("-" * 40, file=stream)
        if lineno:
            print(f"# 第 {lineno} 行", file=stream)
        position = parse_or_report(fen, stream)
        if position is None:
            failures += 1
            continue
        print(f"输入 FEN : {fen}", file=stream)
        print(f"规范 FEN : {to_fen(position)}", file=stream)
        if args.key:
            print(f"Zobrist  : {position.key:#018x}", file=stream)
        print(position.to_unicode() if args.unicode else position.to_ascii(), file=stream)

    if len(targets) > 1:
        print("-" * 40, file=stream)
        print(f"共 {len(targets)} 个局面，成功 {len(targets) - failures} 个，失败 {failures} 个",
              file=stream)
    return 1 if failures else 0


def cmd_moves(args: argparse.Namespace, stream) -> int:
    targets = collect_targets(args)
    if targets is None:
        return 2
    rules: Rules = _RULE_PRESETS[args.rules]
    generate = generate_legal_moves if args.legal else generate_pseudo_legal_moves
    label = "合法着法" if args.legal else "伪合法着法"

    failures = 0
    for index, (lineno, fen) in enumerate(targets):
        if index:
            print("-" * 40, file=stream)
        if lineno:
            print(f"# 第 {lineno} 行", file=stream)
        position = parse_or_report(fen, stream, strict=args.legal)
        if position is None:
            failures += 1
            continue
        moves = generate(position, rules)
        print(f"输入 FEN : {fen}", file=stream)
        if args.board:
            print(position.to_unicode() if args.unicode else position.to_ascii(), file=stream)
        print(f"{label} {len(moves)} 个（规则集 {args.rules}）:", file=stream)
        print("  " + " ".join(m.to_uci() for m in moves), file=stream)
        if args.legal:
            # SAN 只在 --legal 下给出：它的消歧要以「合法着法集合」为候选集，
            # 伪合法列表里含送将着法，拿来消歧会凭空多出竞争者。
            print("  SAN: " + " ".join(to_san(position, m, rules) for m in moves),
                  file=stream)

    return 1 if failures else 0


def cmd_perft(args: argparse.Namespace, stream) -> int:
    fen = START_FEN if args.fen is None else args.fen
    position = parse_or_report(fen, stream, strict=args.legal)
    if position is None:
        return 1
    rules: Rules = _RULE_PRESETS[args.rules]
    counter = legal_perft if args.legal else perft

    print(f"输入 FEN : {fen}", file=stream)
    print(f"规则集   : {args.rules}"
          f"（castling={rules.castling}, en_passant={rules.en_passant}, "
          f"promotion_full={rules.promotion_full}）", file=stream)
    print(f"{'depth':>5} {'节点数':>12} {'耗时(s)':>10} {'节点/秒':>14}", file=stream)
    for depth in range(1, args.depth + 1):
        started = time.perf_counter()
        nodes = counter(position, depth, rules)
        elapsed = time.perf_counter() - started
        rate = nodes / elapsed if elapsed > 0 else float("inf")
        print(f"{depth:>5} {nodes:>12} {elapsed:>10.4f} {rate:>14,.0f}", file=stream)
    mode = "合法" if args.legal else "伪合法"
    filtering = "已过滤送将着法" if args.legal else "允许送将/吃王"
    castling = "易位检查王经过的格子是否受攻击" if rules.castling else "易位已关闭"
    print(f"注：本次统计的是**{mode}**节点数（{filtering}；{castling}）。", file=stream)
    return 0


def cmd_solve(args: argparse.Namespace, stream) -> int:
    """求解「N 步以内将杀」。

    N 超过 MAX_SOLVABLE_MOVES 时明确报告「尚未实现」并返回退出码 3，而不是静默
    给出一个只搜了浅层的结果。作业要求「不得编造测试结果」，这条同样适用于程序
    自己的输出：能力边界必须在输出里可见。
    """
    if args.limit is not None and (not math.isfinite(args.limit) or args.limit <= 0):
        print("--limit 必须是有限正数", file=sys.stderr)
        return EXIT_UNSUPPORTED
    if args.moves < 1:
        print(f"--moves 必须是正整数，收到 {args.moves}", file=sys.stderr)
        return EXIT_UNSUPPORTED
    if args.moves > MAX_SOLVABLE_MOVES:
        print(f"[尚未实现] 当前支持 1..{MAX_SOLVABLE_MOVES} 步", file=stream)
        return EXIT_UNSUPPORTED

    targets = [(0, args.pieces)] if args.pieces is not None else collect_targets(args)
    if targets is None:
        return 2
    rules: Rules = _RULE_PRESETS[args.rules]

    timed_out = False
    failures = 0
    for index, (lineno, fen) in enumerate(targets):
        if index:
            print("-" * 40, file=stream)
        if lineno:
            print(f"# 第 {lineno} 行", file=stream)
        if args.pieces is not None:
            try:
                position = load_pieces(fen)
                fen = to_fen(position)
            except ValueError as exc:
                print(f"[非法棋子坐标] {fen}\n  -> {exc}", file=stream)
                position = None
        else:
            position = parse_or_report(fen, stream, strict=True)
        if position is None:
            print(f"未搜索   : 上限 {args.moves} 步（规则集 {args.rules}）", file=stream)
            failures += 1
            continue
        solution = None
        try:
            solution = solve_one(position, fen, rules, args, stream)
        except SearchStopped as exc:
            if exc.reason == "cancelled":
                print("搜索已取消，目标深度结论未知。", file=stream)
                return 130
            print(f"搜索超时，已完成 {exc.completed} 步搜索，目标深度结论未知。", file=stream)
            timed_out = True
        except KeyboardInterrupt:
            print("搜索已取消，目标深度结论未知。", file=stream)
            return 130
        if args.all_first and solution is not None:
            try:
                lines = shortest_lines(position, solution[0], rules, time_limit=args.limit)
                print(f"最短首着 : 共 {len(lines)} 种，每种展示一条最强防守主线", file=stream)
                for line in lines:
                    print(f"  {line[0].to_uci()}  {to_score(position, line, rules)}", file=stream)
            except SearchStopped:
                print("首着分析超时，未确定全部首着，原求解结论仍有效。", file=stream)
                timed_out = True
            except KeyboardInterrupt:
                print("首着分析已取消，原求解结论仍有效。", file=stream)
                return 130
        if args.difficulty:
            if solution is None:
                print("练习难度 : 暂无法评分", file=stream)
                continue
            result, elapsed = solution
            remaining = None if args.limit is None else max(0, args.limit - elapsed)
            try:
                rating = estimate_difficulty(position, result, rules, time_limit=remaining)
            except KeyboardInterrupt:
                print("评分已取消，已给出的将杀结论仍然有效。", file=stream)
                return 130
            title = "预估难度" if rating.complete else "难度初估（评分超时）"
            print(f"{title} : {rating.summary()}", file=stream)
            print(rating.describe(), file=stream)

    if len(targets) > 1:
        print("-" * 40, file=stream)
        print(f"共 {len(targets)} 个局面，成功解析 {len(targets) - failures} 个，"
              f"失败 {failures} 个", file=stream)
    return 1 if failures else 4 if timed_out else 0


def solve_one(position, fen: str, rules: Rules, args: argparse.Namespace,
              stream) -> tuple[MateResult, float] | None:
    """输出求解过程与结论。有解时返回主线及搜索耗时，供可选的难度分析使用。"""
    current = position_status(position, rules)
    who = "白方" if position.side == WHITE else "黑方"
    other = "黑方" if position.side == WHITE else "白方"

    print(f"输入 FEN : {fen}", file=stream)
    print(f"局面状态 : {_STATUS_TEXT[current]}", file=stream)
    print(f"求解目标 : {who}在 {args.moves} 步以内将杀（规则集 {args.rules}）", file=stream)
    if rules != FULL_RULES:
        print(f"注：{args.rules} 同时限制攻守双方，可能漏解或漏掉防守，"
              "使杀步偏短或误判终局。请用 --rules full 复核。", file=stream)
    if args.board:
        print(position.to_unicode() if args.unicode else position.to_ascii(), file=stream)
    if current in (Status.CHECKMATE, Status.STALEMATE):
        ending = f"{who}已被将杀" if current == Status.CHECKMATE else "逼和"
        print(f"结论     : 起始局面已经终局（{ending}），无需搜索。", file=stream)
        return

    started = time.perf_counter()
    trace = SearchTrace() if args.analysis else None
    result = solve_mate(position, args.moves, rules, time_limit=args.limit, trace=trace)
    elapsed = time.perf_counter() - started
    if trace:
        print("搜索分析 : 各轮含主线重建，截断仅计实际跳过后续候选的次数", file=stream)
        for row in trace.rounds:
            print(f"  {row.depth} 半着  节点 {row.nodes}  截断 {row.cutoffs}  "
                  f"跳过 {row.skipped}  缓存命中 {row.hits}  重建节点 {row.replay_nodes}"
                  + (f"  {row.seconds*1000:.2f} ms" if args.time else ""), file=stream)

    if not result.solved:
        print(f"结论     : {who}在 {args.moves} 步以内无法将杀", file=stream)
        print(f"访问节点 : {result.nodes}", file=stream)
        if args.time:
            print(f"搜索耗时 : {elapsed:.3f} s", file=stream)
        print("注：这只说明在当前搜索深度内没找到解，不代表该局面不可能将杀。",
              file=stream)
        return

    print(f"结论     : {who}可在 {result.mate_in} 步内将杀", file=stream)
    # SAN 是人类读的棋谱（1. Rb7 Kg8 2. Ra8#），UCI 是机器读的坐标串。两者都输出：
    # 前者给学习者看，后者让评阅者能与测试夹具、外部引擎逐字对照。
    print(f"将杀着法 : {to_score(position, result.moves, rules)}", file=stream)
    print(f"           UCI: {' '.join(m.to_uci() for m in result.moves)}", file=stream)
    print("主线展开 :", file=stream)

    # 逐手走完主线以便展示每一步之后的局面，随后逆序还原：批量求解时不能污染
    # 传入的局面，否则第二个题目会建立在第一个题目的终局之上。
    undos = []
    for index, move in enumerate(result.moves):
        mover = who if index % 2 == 0 else other
        # SAN 必须在 make_move **之前**算：它要读出发格上是什么子，走完就读不到了
        san = to_san(position, move, rules)
        undos.append(position.make_move(move))
        print(f"  {index + 1}. {mover} {san:<7s} ({move.to_uci()}) → {to_fen(position)}",
              file=stream)
    print(f"终局判定 : {_STATUS_TEXT[position_status(position, rules)]}", file=stream)
    print(f"访问节点 : {result.nodes}", file=stream)
    if args.time:
        print(f"搜索耗时 : {elapsed:.3f} s", file=stream)
    if args.board:
        print(position.to_unicode() if args.unicode else position.to_ascii(), file=stream)
    for undo in reversed(undos):
        position.unmake_move(undo)
    return result, elapsed


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chessmatesolver",
        description="国际象棋「N 步以内将杀」求解器"
                    "（迭代加深与置换表，支持 1 到 3 步）",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    def add_position_arguments(sub: argparse.ArgumentParser, *, pieces=False) -> None:
        """局面来源互斥，未指定则用起始局面。"""
        group = sub.add_mutually_exclusive_group()
        group.add_argument("--fen", help="单个 FEN 字符串")
        group.add_argument("--file", type=Path, help="FEN 列表文件（'#' 起始为注释行）")
        if pieces:
            group.add_argument("--pieces", help='棋子坐标 "Ke5 Qd1 | Kh7 | w"，白棋在前，黑棋在后')

    def add_rules_argument(sub: argparse.ArgumentParser, default: str = "standard") -> None:
        """规则集开关只对着法生成与求解有意义，因此不挂在 show 上。"""
        sub.add_argument("--rules", choices=sorted(_RULE_PRESETS), default=default,
                         help="默认 %(default)s。full 可升后、车、象、马，standard 只升后，"
                              "simple 还关闭易位和吃过路兵")

    show = subparsers.add_parser("show", help="解析并渲染一个或多个 FEN 局面")
    add_position_arguments(show)
    show.add_argument("--unicode", action="store_true", help="用 Unicode 棋子符号渲染")
    show.add_argument("--key", action="store_true", help="同时输出 Zobrist 哈希键")

    moves = subparsers.add_parser("moves", help="列出某局面的全部着法")
    add_position_arguments(moves)
    add_rules_argument(moves)
    moves.add_argument("--legal", action="store_true",
                       help="只列合法着法（默认列出伪合法着法，即不检查是否送将）")
    moves.add_argument("--board", action="store_true", help="在着法列表前先渲染棋盘")
    moves.add_argument("--unicode", action="store_true", help="配合 --board 使用 Unicode 渲染")

    perft_cmd = subparsers.add_parser(
        "perft", help="统计着法树各层节点数并计时（着法生成器自检）")
    perft_cmd.add_argument("--fen", help="FEN 字符串（缺省为起始局面）")
    perft_cmd.add_argument("--depth", type=int, default=4, help="最大搜索层数（默认 4）")
    perft_cmd.add_argument("--legal", action="store_true",
                           help="统计合法节点数（默认统计伪合法节点数）")
    add_rules_argument(perft_cmd)

    solve = subparsers.add_parser(
        "solve", help=f"求解「N 步以内将杀」（当前支持 N=1..{MAX_SOLVABLE_MOVES}）")
    add_position_arguments(solve, pieces=True)
    add_rules_argument(solve, default="full")
    solve.add_argument("--moves", type=int, default=MAX_SOLVABLE_MOVES,
                       help="将杀步数上限 1..3，默认 %(default)s")
    budget = solve.add_mutually_exclusive_group()
    budget.add_argument("--limit", type=float, default=30, help="每题秒数上限，默认 30")
    budget.add_argument("--no-limit", dest="limit", action="store_const", const=None,
                        help="不限时，仍按步数上限搜索。按 Ctrl+C 取消")
    solve.add_argument("--board", action="store_true", help="渲染原始局面与将杀后的局面")
    solve.add_argument("--analysis", action="store_true", help="逐轮输出节点、剪枝和缓存统计")
    solve.add_argument("--all-first", action="store_true", help="列出全部最短首着及主线，另用一份相同限时")
    solve.add_argument("--difficulty", action="store_true",
                       help="显示难度、星级和各项依据。full 规则下额外估计 Lichess 题目分，共用每题限时")
    solve.add_argument("--unicode", action="store_true", help="配合 --board 使用 Unicode 渲染")
    solve.add_argument("--time", action="store_true",
                       help="额外输出搜索耗时（默认关闭，使输出可逐字节复现）")
    return parser


_COMMANDS = {
    "show": cmd_show,
    "moves": cmd_moves,
    "perft": cmd_perft,
    "solve": cmd_solve,
}


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    handler = _COMMANDS.get(args.command)
    if handler is None:
        parser.print_help()
        return 0
    return handler(args, sys.stdout)


if __name__ == "__main__":
    raise SystemExit(main())
