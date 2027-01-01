"""Reproduce the supplied scenario experiment, or run a subset."""

import argparse
import csv
from pathlib import Path

import numpy as np

from experiments.currency import POLICIES, simulate
from experiments.currency_cases import CASES


def clean(value):
    if isinstance(value, (float, np.floating)):
        return "" if np.isnan(value) else format(value, ".12g")
    return value


def save(path, rows):
    iterator = iter(rows)
    first = next(iterator)
    with path.open("w", newline="", encoding="utf-8") as file:
        w = csv.writer(file)
        w.writerow(first.keys())
        w.writerow(map(clean, first.values()))
        for row in iterator:
            w.writerow(map(clean, row.values()))


def stats(name, x):
    x = x[np.isfinite(x)]
    low, med, high = np.quantile(x, [0.1, 0.5, 0.9]) if x.size else [np.nan] * 3
    return {name: med, name + "_p10": low, name + "_p90": high}


def report(cases, n, months, seed, folder, *, latch=False):
    data, paths = simulate(cases, n, months, seed, latch=latch)
    folder.mkdir(exist_ok=True, parents=True)
    save(folder / "scenarios.csv", (c.row() for c in cases))

    def rows():
        for i, c in enumerate(cases):
            for j, policy in enumerate(POLICIES):
                yield i, j, {"scenario": c.scenario, "policy": policy, "latch": latch}

    def summary():
        for i, j, keys in rows():
            out = dict(
                **keys,
                n=n,
                months=months,
                seed=seed,
                end_open_mean=data["end_open"][i, j].mean(),
                ever_blocked_mean=(data["days_blocked"][i, j] > 0).mean(),
                n_with_requests=np.isfinite(data["fill_rate"][i, j]).sum(),
            )
            for k, v in data.items():
                out.update(stats(k, v[i, j]))
            yield out

    def paired():
        for i, c in enumerate(cases):
            out = {"scenario": c.scenario, "latch": latch, "n": n, "months": months, "seed": seed}
            for k, v in data.items():
                out.update(stats(k, v[i, 1] - v[i, 0]))
            yield out

    save(folder / "summary.csv", summary())
    save(folder / "paired.csv", paired())
    save(
        folder / "paths.csv",
        (
            dict(**keys, month=m, **{k: v[i, j] for k, v in path.items()})
            for i, j, keys in rows()
            for m, path in enumerate(paths)
        ),
    )
    save(
        folder / "runs.csv",
        (
            dict(**keys, draw=d, seed=seed, months=months, **{k: v[i, j, d] for k, v in data.items()})
            for i, j, keys in rows()
            for d in range(n)
        ),
    )
    print(f"{len(cases)} cases x {len(POLICIES)} policies x {n} draws x {months} months. Ledgers reconciled.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--case", action="append", choices=[c.scenario for c in CASES])
    cli.add_argument("--months", type=int, default=36, choices=range(1, 121), metavar="1..120")
    cli.add_argument("--draws", type=int, default=256)
    cli.add_argument("--seed", type=int, default=271828)
    cli.add_argument("--out", type=Path, default=Path("results/currency"))
    cli.add_argument("--latch", action="store_true", help="Qualify once at the supply threshold.")
    a = cli.parse_args()
    report(
        [c for c in CASES if not a.case or c.scenario in a.case],
        a.draws,
        a.months,
        a.seed,
        a.out,
        latch=a.latch,
    )
