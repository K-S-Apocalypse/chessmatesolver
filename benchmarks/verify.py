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
from chessmate import (FULL_RULES, SIMPLE_RULES, STANDARD_RULES, SearchStopped, generate_legal_moves,
                       is_in_check, parse_fen, shortest_lines, solve_mate, to_fen, to_san)
from chessmate.puzzles import catalog
from chessmate.legal import generate_legal_checks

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


def shortest(board, limit):
    return next((d for d in range(1, limit + 1)
                 if forced(board, board.turn, 2 * d - 1)), None)


def check_defenses(number, board, line, rows, prefix=()):
    """Follow one optimal attack at each node and check every legal defense."""
    if len(line) == 1:  # check_line already verified the final mate.
        return
    attack = board.parse_uci(line[0].to_uci())
    path = prefix + (board.san(attack),)
    board.push(attack)
    fen = board.fen(en_passant="fen")
    limit = len(line) // 2
    ours = {m.to_uci() for m in generate_legal_moves(parse_fen(fen), FULL_RULES)}
    replies = {m.uci(): m for m in board.legal_moves}
    selected = line[1].to_uci()
    assert ours == replies.keys() and selected in ours, (number, fen, "full", limit,
                                                         ours ^ replies.keys(), selected)
    for uci, move in sorted(replies.items()):
        defense = board.san(move)
        child = board.copy(stack=False)
        child.push(move)
        child_fen = child.fen(en_passant="fen")
        expected = shortest(child, limit)
        pos = parse_fen(child_fen)
        result = solve_mate(pos, limit, FULL_RULES, time_limit=30)
        row = {
            "id": number, "path": " ".join(path), "defense": defense,
            "selected": uci == selected, "strongest": expected == limit,
            "limit": limit, "full": result.mate_in, "python_chess": expected,
            "fen": child_fen,
        }
        assert expected and result.mate_in == expected, row
        assert not row["selected"] or row["strongest"], row
        check_line(child.copy(), pos, result, child_fen)
        rows.append(row)
        # Preserve the actual printed continuation even when a fresh search
        # chooses another equally short win.
        continuation = line[2:] if row["selected"] else result.moves
        check_defenses(number, child, continuation, rows, path + (defense,))


def check_firsts(number, board, pos, result):
    """Test every legal first move with the independent AND/OR oracle."""
    expected = set()
    if result.solved:
        for move in board.legal_moves:
            child = board.copy(stack=False)
            child.push(move)
            if forced(child, board.turn, 2 * result.mate_in - 2):
                expected.add(move.uci())
    lines = shortest_lines(pos, result, FULL_RULES, time_limit=30)
    actual = [line[0].to_uci() for line in lines]
    assert len(actual) == len(expected) and set(actual) == expected, (number, actual, expected)
    for line in lines:
        replay = board.copy(stack=False)
        # Each defender must stretch the game to the root's shortest horizon.
        assert len(line) == 2 * result.mate_in - 1
        for i, move in enumerate(line):
            replay.push_uci(move.to_uci())
            remaining = len(line) - i - 1
            if i % 2 == 0:
                assert forced(replay, board.turn, remaining), (number, line, i)
            else:
                assert not forced(replay, board.turn, remaining - 1), (number, line, i)
        assert replay.is_checkmate(), (number, line)
    return {"id": number, "mate_in": result.mate_in or "none", "count": len(lines),
            "firsts": " ".join(actual), "python_chess": " ".join(sorted(expected))}


def verify_puzzles(engine=None, defense_rows=None, first_rows=None):
    if defense_rows is None:
        defense_rows = []
    for number, puzzle in enumerate(catalog(), 1):
        limit, fen = puzzle.limit, puzzle.fen
        board = chess.Board(fen)
        assert board.is_valid(), fen
        expected = shortest(board, limit)
        label = "stalemate" if board.is_stalemate() else str(expected or "none")
        assert label == puzzle.expected, (number, fen, "full", limit, puzzle.expected, label)
        pos = parse_fen(fen)
        results = {}
        for name, rules in [("simple", SIMPLE_RULES), ("standard", STANDARD_RULES), ("full", FULL_RULES)]:
            try:
                results[name] = solve_mate(pos, limit, rules, time_limit=30)
            except SearchStopped as exc:
                raise RuntimeError((number, fen, name, limit, exc.reason, exc.completed)) from exc
        result = results["full"]
        if first_rows is not None:
            first_rows.append(check_firsts(number, board, pos, result))
        score, comparison = engine_check(engine, board, limit, result.mate_in)
        try:
            check_line(board.copy(), pos, result, fen)
            if result.solved:
                check_defenses(number, board, result.moves, defense_rows)
        except (AssertionError, ValueError, SearchStopped) as exc:
            raise AssertionError((number, fen, "full", limit, result, exc)) from exc
        yield {
            "id": number, "limit": limit, "fen": fen,
            "simple": results["simple"].mate_in or "none",
            "standard": results["standard"].mate_in or "none",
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
            checks = {m.to_uci() for m in generate_legal_checks(pos, FULL_RULES)}
            expected_checks = {uci for uci, m in theirs.items() if board.gives_check(m)}
            assert checks == expected_checks, (fen, checks ^ expected_checks)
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
    parser.add_argument("--defenses-csv", type=Path, help="write per-defense results")
    parser.add_argument("--first-csv", type=Path, help="verify every shortest first move and write results")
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
        defenses = []
        firsts = [] if args.first_csv else None
        rows = list(verify_puzzles(engine, defenses, firsts))
    if not rows:
        raise RuntimeError("No puzzles found")
    print("Defense branches checked:", len(defenses))
    if firsts is not None:
        print("Shortest lines:", sum(row["count"] for row in firsts),
              "multiple winning keys:", sum(row["count"] > 1 for row in firsts))
    for path, data in [(args.csv, rows), (args.defenses_csv, defenses), (args.first_csv, firsts)]:
        if not path or not data:
            continue
        with path.open("w", encoding="utf-8", newline="") as file:
            writer = csv.DictWriter(file, fieldnames=data[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(data)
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
