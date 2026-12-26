"""Fit on training games only. Use --evaluate to report the locked holdout."""
import argparse
import csv
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import correlation, fmean, linear_regression, median, pstdev

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "src"))
from chessmate import FULL_RULES, legal_move_by_uci, parse_fen
from chessmate.calibration import INTERCEPT, WEIGHTS, features, predict_rating


@dataclass
class Observation:
    puzzle: str
    rating: int
    x: dict[str, float]


def read_sample(split):
    data = []
    with (HERE / "lichess_mates.csv").open(encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["split"] != split or row["status"] != "ok":
                continue
            pos = parse_fen(row["fen"])
            replay = pos.copy()
            line = []
            for uci in row["line"].split():
                move = legal_move_by_uci(replay, uci, FULL_RULES)
                if move is None:
                    raise ValueError((row["puzzle_id"], uci))
                line.append(move)
                replay.make_move(move)
            x = features(pos, tuple(line), int(row["score"]))
            data.append(Observation(row["puzzle_id"], int(row["rating"]), x))
    return data


def fit(data, penalty):
    """Ridge on standardized columns, with an unpenalized intercept."""
    keys = list(data[0].x)
    y = [r.rating for r in data]
    columns = [[r.x[key] for r in data] for key in keys]
    means = [fmean(c) for c in columns]
    scales = [pstdev(c) or 1 for c in columns]
    z = [[(x - m) / s for x in col] for col, m, s in zip(columns, means, scales)]

    def dot(a, b):
        return sum(x * v for x, v in zip(a, b))

    # Solve (Z^T Z + penalty I) b = Z^T y. Positive penalty gives nonzero pivots.
    matrix = [[dot(a, b) for b in z] + [dot(a, y)] for a in z]
    for i, row in enumerate(matrix):
        row[i] += penalty
    for i in range(len(keys)):
        pivot = [v / matrix[i][i] for v in matrix[i]]
        matrix[i] = pivot
        for j, row in enumerate(matrix):
            if j != i:
                matrix[j] = [v - row[i] * p for v, p in zip(row, pivot)]
    weights = [row[-1] / s for row, s in zip(matrix, scales)]
    return round(fmean(y) - dot(means, weights), 6), dict(zip(keys, (round(w, 6) for w in weights)))


def predict(model, x):
    intercept, weights = model
    return round(intercept + sum(weights[k] * v for k, v in x.items()))


def train(data):
    # Rows are already in deterministic puzzle-ID hash order.
    errors = {}
    for penalty in (1, 10, 30, 100, 300):
        residuals = []
        for fold in range(5):
            model = fit([r for i, r in enumerate(data) if i % 5 != fold], penalty)
            residuals.extend(abs(predict(model, r.x) - r.rating) for r in data[fold::5])
        errors[penalty] = fmean(residuals)
    print("5-fold training MAE:", errors)
    return fit(data, min(errors, key=errors.get))


def ranks(values):
    """Average rank for ties, common with the integer 0–100 scale."""
    counts = Counter(values)
    lookup = {}
    before = 0
    for value in sorted(counts):
        lookup[value] = before + (counts[value] + 1) / 2
        before += counts[value]
    return [lookup[v] for v in values]


def evaluate(training, holdout, model, output):
    if model != (INTERCEPT, WEIGHTS):
        raise ValueError("Refit coefficients differ from the installed model")
    means = {d: fmean(r.rating for r in training if r.x["mate_in"] == d) for d in (1, 2, 3)}
    slope, offset = linear_regression([r.x["score"] for r in training], [r.rating for r in training])
    print("Depth means:", means, "Score conversion:", slope, offset)
    rows = []
    for r in holdout:
        score, depth = r.x["score"], r.x["mate_in"]
        rows.append(dict(puzzle_id=r.puzzle, mate=depth, rating=r.rating, score=score,
                         depth_mean=round(means[depth]), linear=round(score * slope + offset),
                         estimate=predict_rating(r.x)))
    if output:
        with output.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=rows[0].keys(), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    for depth in (None, 1, 2, 3):
        group = [row for row in rows if depth is None or row["mate"] == depth]
        actual = [r["rating"] for r in group]
        print("Depth:", depth, "N:", len(group), "MAE | median AE | Spearman | Pearson | within 200")
        for name in ("depth_mean", "linear", "estimate"):
            predicted = [r[name] for r in group]
            errors = [abs(x - y) for x, y in zip(actual, predicted)]
            varied = len(set(predicted)) > 1
            rho = correlation(ranks(actual), ranks(predicted)) if varied else float("nan")
            pearson = correlation(actual, predicted) if varied else float("nan")
            print(name, f"{fmean(errors):.2f} {median(errors):.1f} {rho:.3f} {pearson:.3f}",
                  sum(e <= 200 for e in errors))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evaluate", action="store_true")
    parser.add_argument("--predictions", type=Path, help="write holdout predictions with --evaluate")
    args = parser.parse_args()
    if args.predictions and not args.evaluate:
        parser.error("--predictions requires --evaluate")
    training = read_sample("train")
    model = train(training)
    print("Training size:", len(training), "Model:", model)
    if args.evaluate:
        evaluate(training, read_sample("holdout"), model, args.predictions)


if __name__ == "__main__":
    main()
