"""Reproducible, synthetic 12-pair feasibility study. No data downloads."""

import argparse
import csv
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np

HERE = Path("results/pilot")
N = 12


@dataclass(frozen=True)
class Case:
    case: str
    question: str
    # Conditional probabilities in the order used below, K = Kindact, C = usual practice.
    deliver_c: float = 0.80
    deliver_k: float = 0.80
    retain_c: float = 0.90
    retain_k: float = 0.90
    difficulty: float = 0.12
    miss_c: float = 0.03
    miss_k: float = 0.03
    false_c: float = 0.02
    false_k: float = 0.02
    missing_c: float = 0.04
    missing_k: float = 0.04
    false_recheck_k: float = 0.0
    dropout_k: float = 0.0
    outage: float = 0.0
    late: float = 0.0
    harm: float = 0.0
    extra_k: int = 0
    check: int = 50
    reward: int = 150
    cash: int = 6000


def cases():
    gain = {"deliver_k": 0.92, "retain_k": 0.95, "difficulty": 0.08}
    return [
        Case("equal", "Both methods perform equally. How often does the screen favour Kindact?"),
        Case(
            "modest",
            "A five-point gain in delivery and two points in persistence.",
            deliver_k=0.85,
            retain_k=0.92,
        ),
        Case("strong", "A twelve-point gain in delivery and five points in persistence.", **gain),
        Case("friction", "Extra process costs ten points of delivery.", deliver_k=0.70),
        Case(
            "ceiling",
            "The partner already performs very well.",
            deliver_c=0.93,
            deliver_k=0.97,
            difficulty=0.03,
            retain_c=0.97,
            retain_k=0.98,
        ),
        Case(
            "hard",
            "Difficult providers on both sides. Kindact delivers more.",
            deliver_c=0.52,
            deliver_k=0.67,
            retain_c=0.83,
            retain_k=0.87,
        ),
        Case(
            "temporary",
            "More initial completions but many lapse.",
            deliver_k=0.92,
            retain_k=0.65,
            difficulty=0.08,
        ),
        Case(
            "durability",
            "Same initial completions. Better follow-up prevents decay.",
            retain_c=0.70,
            retain_k=0.96,
        ),
        Case("exit", "One in six assigned Kindact tasks loses its implementer.", dropout_k=1 / 6, **gain),
        Case("unreachable", "One in four Kindact rechecks is missing.", missing_k=0.25, **gain),
        Case(
            "bias",
            "Equal true delivery. More good control work is rejected at intake.",
            miss_c=0.20,
            miss_k=0.01,
        ),
        Case(
            "collusion",
            "Half of inadequate Kindact submissions pass intake. Retests are independent.",
            false_k=0.50,
        ),
        Case(
            "compromised",
            "Half of bad submissions pass intake and half of failed Kindact rechecks are misreported.",
            false_k=0.50,
            false_recheck_k=0.50,
        ),
        Case("outage", "One in five trials loses the entire retest window.", outage=0.20, **gain),
        Case("payments", "A 2% chance of delay on each payment, independently.", late=0.02, **gain),
        Case("harm", "One in ten trials has an unresolved material complaint.", harm=0.10, **gain),
        Case(
            "combined",
            "Dropout, hard-to-reach providers, a shared outage and slow payments.",
            missing_k=0.16,
            dropout_k=0.10,
            outage=0.08,
            late=0.015,
            **gain,
        ),
        Case(
            "extra_support",
            "Kindact needs an extra €300 of dedicated support before launch.",
            extra_k=300,
            **gain,
        ),
        Case("double_check", "Review fees double on both sides.", check=100, **gain),
        Case("expenses", "The all-in delivery price rises by €30.", reward=180, **gain),
        Case("partner_cut", "Only three quarters of the grant clears before launch.", cash=4500, **gain),
        Case("no_grant", "A sponsor promises money but no funds arrive.", cash=0),
    ]


def capacity(c):
    fixed = 1200 + c.extra_k
    need = fixed + 2 * N * (c.reward + c.check)
    return {
        "need_eur": need,
        "short_eur": max(0, need - c.cash),
        "funded_pairs": max(0, min(N, (c.cash - fixed) // (2 * (c.reward + c.check)))),
    }


def trial(c, repeats, seed):
    info = {**asdict(c), **capacity(c)}
    if info["short_eur"]:
        return dict(**info, n=0)
    rng = np.random.default_rng(seed)
    dims = (repeats, N)
    difficulty = np.where(rng.random(dims) < 0.5, -c.difficulty, c.difficulty)
    outage = rng.random((repeats, 1)) < c.outage
    harm = rng.random(repeats) < c.harm

    def arm(label):
        def val(key):
            return getattr(c, key + "_" + label)

        def coin(prob):
            return rng.random(dims) < prob

        drop = coin(c.dropout_k if label == "k" else 0)
        delivered = coin(np.clip(val("deliver") + difficulty, 0, 1)) & ~drop
        accepted = np.where(delivered, ~coin(val("miss")), coin(val("false"))) & ~drop
        durable = delivered & coin(val("retain"))
        # Gold-standard durability can include good work unfairly denied payment.
        retest_ok = durable | coin(c.false_recheck_k if label == "k" else 0.0)
        seen = accepted & retest_ok & ~coin(val("missing")) & ~outage
        delayed = (accepted & coin(c.late)).any(1)
        paid = accepted.sum(1)
        cost = 600 + (c.extra_k if label == "k" else 0) + c.check * N + c.reward * paid
        assert np.all(cost <= 600 + (c.extra_k if label == "k" else 0) + N * (c.check + c.reward))
        return seen, durable.sum(1), paid, cost, delayed, (accepted & ~delivered).sum(1)

    k, tk, pk, ck, lk, wk = arm("k")
    b, tb, pb, cb, lb, wb = arm("c")
    sk, sb = k.sum(1), b.sum(1)
    delta = sk - sb
    assert np.all((k & ~b).sum(1) - (b & ~k).sum(1) == delta)
    assert np.all(ck + cb <= c.cash)
    count_ok = (sk >= 9) & (delta >= 2)
    comparable = (sb > 0) & (sk > 0)
    cost_ok = comparable & (ck * sb <= cb * sk)
    reliable = ~(lk | lb | harm)
    screen = count_ok & cost_ok & reliable

    def avg(a):
        return round(float(a.mean()), 6)

    return dict(
        **info,
        n=repeats,
        observed_k=avg(sk),
        observed_c=avg(sb),
        actual_k=avg(tk),
        actual_c=avg(tb),
        paid_k=avg(pk),
        paid_c=avg(pb),
        false_paid_k=avg(wk),
        false_paid_c=avg(wb),
        cost_k=avg(ck),
        cost_c=avg(cb),
        euro_per_success_k=round(ck.sum() / sk.sum(), 4) if sk.sum() else "",
        euro_per_success_c=round(cb.sum() / sb.sum(), 4) if sb.sum() else "",
        k_only=avg((k & ~b).sum(1)),
        c_only=avg((b & ~k).sum(1)),
        delta_mean=avg(delta),
        delta_p10=float(np.quantile(delta, 0.1)),
        delta_p90=float(np.quantile(delta, 0.9)),
        count_pass=avg(count_ok),
        late_any=avg(lk | lb),
        no_ratio=avg(~comparable),
        advance=avg(screen),
        repeat_both=round(float(screen.mean()) ** 2, 6),
        sign_error=avg(screen & (tk <= tb)),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=50000)
    parser.add_argument("--seed", type=int, default=251227)
    parser.add_argument("--output", type=Path, default=HERE / "pilot.csv")
    args = parser.parse_args()
    if args.runs <= 0:
        parser.error("runs must be positive")
    rows = [trial(c, args.runs, args.seed) for c in cases()]
    args.output.parent.mkdir(exist_ok=True, parents=True)
    with args.output.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    print(f"{sum(r['n'] for r in rows):,} synthetic trials, {sum(r['n'] == 0 for r in rows)} funding stops.")


if __name__ == "__main__":
    main()
