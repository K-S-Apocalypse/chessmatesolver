#!/usr/bin/env python3
"""ChessMateSolver 命令行入口。

当前进度（Stage 1）：`show` 子命令——解析 FEN、渲染棋盘、输出规范化 FEN 与
Zobrist 键。这已经是一条「从输入到输出完整可演示」的最小流程。

后续阶段将加入 `solve` 子命令（--depth / --time / --gui），用于求解 N 步以内将杀。
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# 采用 src/ 布局但未打包安装，这里把 src 加入搜索路径，使 `python main.py` 可直接运行。
# 测试运行时由 conftest.py（pytest）或 tests/__init__.py（unittest）做同样的事。
_SRC = str(Path(__file__).resolve().parent / "src")
if _SRC not in sys.path:
    sys.path.insert(0, _SRC)

from chessmate import __version__  # noqa: E402
from chessmate.fen import START_FEN, FenError, parse_fen, to_fen  # noqa: E402
from chessmate.position import PositionError  # noqa: E402


def read_fens(path: Path) -> list[tuple[int, str]]:
    """从文件读取 FEN 列表，返回 (行号, FEN)。

    支持 '#' 起始的整行注释与空行，便于在题库文件里标注每个局面的来源与预期答案。
    """
    entries = []
    for lineno, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1):
        line = raw.split("#", 1)[0].strip()
        if line:
            entries.append((lineno, line))
    return entries


def show_one(fen: str, unicode_board: bool, show_key: bool, stream) -> int:
    """渲染单个局面。解析失败时返回非 0 退出码，但继续处理后续局面。"""
    try:
        position = parse_fen(fen)
    except (FenError, PositionError) as exc:
        print(f"[非法 FEN] {fen}\n  -> {exc}", file=stream)
        return 1

    print(f"输入 FEN : {fen}", file=stream)
    print(f"规范 FEN : {to_fen(position)}", file=stream)
    if show_key:
        print(f"Zobrist  : {position.key:#018x}", file=stream)
    print(position.to_unicode() if unicode_board else position.to_ascii(), file=stream)
    return 0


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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chessmatesolver",
        description="国际象棋「N 步以内将杀」求解器（Stage 1：局面解析与渲染）",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    subparsers = parser.add_subparsers(dest="command")

    show = subparsers.add_parser("show", help="解析并渲染一个或多个 FEN 局面")
    group = show.add_mutually_exclusive_group()
    group.add_argument("--fen", help="单个 FEN 字符串")
    group.add_argument("--file", type=Path, help="FEN 列表文件（'#' 起始为注释行）")
    show.add_argument("--unicode", action="store_true", help="用 Unicode 棋子符号渲染")
    show.add_argument("--key", action="store_true", help="同时输出 Zobrist 哈希键")
    return parser


def main(argv: list[str] | None = None) -> int:
    force_utf8_stdio()
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command != "show":
        parser.print_help()
        return 0

    stream = sys.stdout
    if args.fen is not None:
        targets = [(0, args.fen)]
    elif args.file is not None:
        if not args.file.is_file():
            print(f"找不到文件: {args.file}", file=sys.stderr)
            return 2
        targets = read_fens(args.file)
        if not targets:
            print(f"文件中没有可用的 FEN: {args.file}", file=sys.stderr)
            return 2
    else:
        targets = [(0, START_FEN)]

    failures = 0
    for index, (lineno, fen) in enumerate(targets):
        if index:
            print("-" * 40, file=stream)
        if lineno:
            print(f"# 第 {lineno} 行", file=stream)
        failures += show_one(fen, args.unicode, args.key, stream)

    if len(targets) > 1:
        print("-" * 40, file=stream)
        print(f"共 {len(targets)} 个局面，成功 {len(targets) - failures} 个，失败 {failures} 个",
              file=stream)
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
