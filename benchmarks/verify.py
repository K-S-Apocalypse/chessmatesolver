"""Independent reference checks. See docs/test_report.md for reproduction."""
import argparse
import csv
import random
import sys
from collections import Counter
from contextlib import nullcontext
from pathlib import Path

import chess
import chess.engine

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from chessmate import (FULL_RULES, SIMPLE_RULES, STANDARD_RULES, generate_legal_moves,
                       is_in_check, parse_fen, solve_mate, to_fen, to_san)
from chessmate_gui.model import puzzles

ENGINE_NODES = 50_000


def forced(board, attacker, remaining):
    """Exhaust legal replies using python-chess, without transposition or evaluation."""
    if board.is_checkmate():
        return board.turn != attacker
    if not remaining or board.is_stalemate():
        return False
    attack_turn = board.turn == attacker
    for move in board.legal_moves:
        board.push(move)
        win = forced(board, attacker, remaining - 1)
        board.pop()
        if attack_turn == win:
            return win
    return not attack_turn


def engine_check(engine, board, limit, mate_in):
    """Only compare explicit, in-horizon winning mates for the side to move."""
    if engine is None:
        return "", "disabled"
    if board.is_checkmate() or board.is_stalemate():
        return "terminal", "unknown"
    info = engine.analyse(board, chess.engine.Limit(nodes=ENGINE_NODES), game=object())
    score = info.get("score")
    if score is None or info.get("lowerbound") or info.get("upperbound"):
        return "missing_or_bound", "unknown"
    relative = score.pov(board.turn)
    distance = relative.mate()
    if distance is None or not 1 <= distance <= limit:
        return str(relative), "unknown"
    return str(relative), "match" if distance == mate_in else "mismatch"


def check_line(board, position, result, fen):
    """Check every attack against all defenses, not just the printed line."""
    if not result.solved:
        assert not result.moves, fen
        return
    assert len(result.moves) == 2 * result.mate_in - 1, fen
    for i, move in enumerate(result.moves):
        reference = board.parse_uci(move.to_uci())
        assert board.san(reference) == to_san(position, move, FULL_RULES), (fen, i)
        board.push(reference)
        position.make_move(move)
        assert board.fen(en_passant="fen") == to_fen(position), (fen, i)
        if i % 2 == 0:
            assert forced(board, not board.turn, len(result.moves) - i - 1), (fen, i)
    assert board.is_checkmate(), fen


def verify_puzzles(engine=None):
    for number, (limit, fen) in enumerate(puzzles(), 1):
        board = chess.Board(fen)
        assert board.is_valid(), fen
        expected = next((d for d in range(1, limit + 1)
                         if forced(board, board.turn, 2 * d - 1)), None)
        pos = parse_fen(fen)
        simple = solve_mate(pos, limit, SIMPLE_RULES, time_limit=30)
        standard = solve_mate(pos, limit, STANDARD_RULES, time_limit=30)
        result = solve_mate(pos, limit, FULL_RULES, time_limit=30)
        score, comparison = engine_check(engine, board, limit, result.mate_in)
        check_line(board, pos, result, fen)
        yield {
            "id": number, "limit": limit, "fen": fen,
            "simple": simple.mate_in or "none", "standard": standard.mate_in or "none",
            "full": result.mate_in or "none", "python_chess": expected or "none",
            "uci": " ".join(move.to_uci() for move in result.moves),
            "engine_score": score, "engine_check": comparison,
        }


def check_play(seed=2026, games=10, plies=100):
    rng = random.Random(seed)
    count = 0
    for _ in range(games):
        board = chess.Board()
        pos = parse_fen(board.fen())
        for _ in range(plies):
            fen = board.fen(en_passant="fen")
            assert fen == to_fen(pos), (fen, to_fen(pos))
            assert board.is_check() == is_in_check(pos), fen
            ours = {m.to_uci(): m for m in generate_legal_moves(pos, FULL_RULES)}
            theirs = {m.uci(): m for m in board.legal_moves}
            assert ours.keys() == theirs.keys(), (fen, ours.keys() ^ theirs.keys())
            count += 1
            if not ours:
                break
            uci = rng.choice(sorted(ours))
            assert board.san(theirs[uci]) == to_san(pos, ours[uci], FULL_RULES), (fen, uci)
            board.push(theirs[uci])
            pos.make_move(ours[uci])
            assert board.fen(en_passant="fen") == to_fen(pos), (fen, uci)
    return count


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stockfish", metavar="PATH", help="optional UCI executable")
    parser.add_argument("--csv", type=Path, help="write per-puzzle results")
    args = parser.parse_args()
    if not __debug__:
        raise RuntimeError("Run without -O to enable assertions")
    print("python-chess module", chess.__version__)
    print("Random positions checked:", check_play())
    with (chess.engine.SimpleEngine.popen_uci(args.stockfish) if args.stockfish
          else nullcontext()) as engine:
        if engine:
            engine.configure({"Threads": 1, "Hash": 16})
            print(engine.id["name"], "nodes per position:", ENGINE_NODES)
        rows = list(verify_puzzles(engine))
    if not rows:
        raise RuntimeError("No puzzles found")
    if args.csv:
        with args.csv.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    failures = [r for r in rows if r["full"] != r["python_chess"]
                or r["engine_check"] == "mismatch"]
    matches = sum(r["full"] == r["python_chess"] for r in rows)
    print(f"Full rules vs python-chess: {matches}/{len(rows)}")
    print("Rule differences:", [r["id"] for r in rows
                                if len({r["simple"], r["standard"], r["full"]}) > 1])
    counts = Counter(r["engine_check"] for r in rows)
    print("Engine comparison:", dict(counts))
    comparable = counts["match"] + counts["mismatch"]
    if comparable:
        print(f"Engine matches on comparable cases: {counts['match']}/{comparable}")
    for row in failures:
        print("Mismatch:", row, file=sys.stderr)
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
