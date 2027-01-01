# Two independent checks

These experiments use different populations, clocks and budgets from the
[community comparison](community.md). Run each from `simulation/` after
[installing the environment](../README.md#run-locally). All inputs are synthetic.

## What protects holders during a rush for cash?

The [aggregate model](../experiments/currency.py) tracks free balances for
residents, merchants and outside buyers, plus locked claims. It compares the
original price curve with a quote capped at the smaller of $1 and the dollars
backing one CC. Both policies use the same random draws. Work and certificate
sales happen monthly. Each day clears claims up to the payout limit, then
balances and queued CC decay together. The model checks both ledgers and
certificate inventory. It omits operating costs and individual relationships.

Start with 2,500 participants, 500,000 CC and $100,000 in reserve. Under the
original curve, the median backing for 100 CC after three years is $19.22
in the reference case, $7.23 when certificate buyers leave after year one,
and $60.54 with strong purchasing. Genuine work without new money can still
dilute backing. In the scenario without external cash, withdrawals or fraud,
the same 100 CC end with $9.07 behind them.

Two stress cases isolate different causes of blocked payments.

* With a $1 million reserve and 10 million CC, holders request 90% immediately.
  The curve leaves a median 270 days with claims waiting and the exchange
  closed. The backing cap reduces that count to zero. A lower price also pays
  fewer dollars per CC.
* Starting at 111,000 CC, a rush can push supply below the recurring 100,000 CC
  threshold. Requiring that threshold only once removes the median 1,046
  blocked days in this scenario. The backing floor, cash limit and outages
  still apply. This differs from starting with a zero threshold.

```bash
./run.sh python -m experiments.run_currency
./run.sh python -m experiments.run_currency --months 120 --out results/decade
./run.sh python -m experiments.run_currency --latch --out results/once
./run.sh python -m experiments.sweep
```

Each of the first three commands evaluates [48 scenarios](../experiments/currency_cases.py)
under two prices with 256 paired draws. The first writes inputs, paths, individual
runs, paired differences and summary statistics to `results/currency/`.
The last command varies buyer budgets, rewards and liquidity needs across 99
combinations with 128 draws. Its screen requires an open exchange at the end,
at least $0.20 of backing per CC and 95% of requests filled. A draw without
requests has no measured fill rate. The budget sweep models demand for the
whole market. Use [the renewal study](access.md) for individual buyer cohorts.

## Could a 90-day pilot give a misleading answer?

The [pilot model](../experiments/pilot.py) tests a proposed design. For example,
take 24 outdated public listings from independent providers. Match them by
difficulty and randomly assign one listing in each pair to Kindact and the
other to the partner's usual process. Pay both groups on the same terms.
This tests the coordination process with equal funding. It cannot isolate
the effect of introducing credits.

| Maximum cost | Per group | Both groups |
|---|---:|---:|
| 12 accepted corrections at €150 | €1,800 | €3,600 |
| Independent checks and retests at €50 each | €600 | €1,200 |
| Coordination, accessibility, appeals and audit | €600 | €1,200 |
| Total | €3,000 | €6,000 |

The model stops before assignment if the full budget is unavailable. A real
trial would need quotes and funding confirmed before commitments. Record
donated time, expenses, crossover between teams and any changes to the protocol.

1. By day 14, agree the eligible listings, verification rules and allocation.
2. By day 60, independently check the correction, provider confirmation
   and published contact route. An approval triggers payment within seven days.
3. On day 88, a different checker retests all 24 entries. Count a success only
   if both checks pass. A listing that becomes stale again loses its outcome
   credit. The worker keeps the payment. Missing results count as failures.
4. On day 90, compare durable successes, cost per success and the paired outcomes.
   With zero successes the cost ratio is undefined.

The proposed screen requires at least nine Kindact successes, a lead of two,
no higher cost per success, no late payments and no unresolved material harm.
With equally effective methods the screen still passed **19.67%** of 50,000
trials. The independent enumeration gives **19.63%**. Passing this small test
would justify further investigation. It cannot establish an improvement.

```bash
./run.sh python -m experiments.pilot
./run.sh python -m experiments.pilot_exact
```

The first command runs 850,000 trials across 17 funded cases, including biased
checks, missing retests, false approvals and payment delays. Five scenarios
stop for lack of funds. Compare `advance` in `results/pilot/pilot.csv` with
the exact probabilities for different minimums and leads in
`results/pilot/thresholds.csv`. The [enumeration](../experiments/pilot_exact.py)
shares difficulty within each pair and accounts for trial-wide disruptions.
