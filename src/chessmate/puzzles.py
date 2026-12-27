"""Shared exercise catalog. Expected results apply to full rules only."""
import csv
import sys
from dataclasses import dataclass
from pathlib import Path

_ROOT = Path(sys._MEIPASS) if hasattr(sys, "_MEIPASS") else Path(__file__).resolve().parents[2]
CATALOG = _ROOT / "examples" / "puzzles.csv"


@dataclass(frozen=True)
class Puzzle:
    title: str
    limit: int
    fen: str
    expected: str


def catalog(path=CATALOG):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["title", "limit", "fen", "expected"]:
            raise ValueError(f"{path} 题库表头不正确")
        for row in reader:
            limit = row["limit"]
            if None in row or limit not in ("1", "2", "3") or not row["title"] or not row["fen"]:
                raise ValueError(f"{path} 第 {reader.line_num} 行题目不完整或上限无效")
            expected = row["expected"]
            if expected not in ("none", "stalemate") and (
                    expected not in ("1", "2", "3") or int(expected) > int(limit)):
                raise ValueError(f"{path} 第 {reader.line_num} 行预期结果无效")
            yield Puzzle(row["title"], int(limit), row["fen"], expected)
