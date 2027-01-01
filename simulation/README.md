# Kindact economic simulator

The main design question is whether earned cash can sustain operations and meet
withdrawal expectations. Additional useful work, aligned incentives, fairness and
resilience are favourable working assumptions. The simulator still measures
when these assumptions fail. All dollar amounts are USD. CC are the proposed
coordination currency. Treat every result as conditional on model inputs.

## Choose a workspace

- **Community comparisons** puts the same people, needs and shocks into three
  worlds. Existing institutions operate throughout. The second world adds a
  coordination platform and the third adds currency. Start with **Compare
  communities**, then **Compare and test sensitivity**. The download contains
  settings, monthly observations, per-draw results, funding bounds and optional
  sensitivity results. A different seed creates another population.
- **Economy** is the original cadCAD simulator for detailed financial scenarios.
  See [cash expectations and unpaid work](docs/legacy-behaviour.md) and
  [contributor decisions](docs/contributor-decisions.md). Use work model 0 and
  cash-out policy 0 for historical replay. Earlier results retain their own rules.

## Read the evidence

1. [What counts as work, benefit and harm](docs/community.md) explains the seven
   community profiles and how help can be displaced.
2. [Baseline checks](docs/calibration.md) compare volunteering levels with
   Australian observations. These checks do not validate the proposed currency.
3. [Stress study](docs/comparison.md) varies costs, adoption, motivations,
   governance and redemption conditions. The [summary](docs/study/summary.csv)
   counts tested paths. Counts depend on the experimental design.
4. [Funding tests](docs/funding.md) examine the operating account and cash reserve
   separately, including a candidate launch design and its failure cases.
5. [Withdrawal access and repeat buyers](docs/access.md) compares 23 policies
   on the same 105 communities. Try the controls in **Community comparisons**.
   Renewals and reserve transfers start off. You can also [build an offline
   explorer](docs/access.md#reproduce-the-comparisons) from both studies.
6. [Currency stress tests and a 90-day pilot](docs/independent.md) explains two
   independent experiments. One compares pricing rules. The other tests whether
   a small paid pilot could mistake chance for a better result.

## Run locally

From the repository root, use Python 3.11 or later.

```bash
cd simulation
python -m venv .venv
./run.sh python -m pip install -e ".[dev]"
./run.sh python -m pytest -q
./run.sh streamlit run app.py
```

## Try the Economy workspace

1. Select **bootstrap**, the dashboard default. Leave the default population, seed 42, one run and 36 months. Fifty people start with empty wallets and no cash reserve. Someone must pay cash into the system before any cash can come out.
2. Select **funded_reference**. The same 50 people each begin with 5,000 CC. There is $50,000 in the reserve. That is 20 cents per CC. Use this as the comparison for a funded shock. It tests an existing currency.
3. Switch to **bank_run** without touching the other settings. The same people and money are present at the start. Now 70% of active members try to withdraw in the first eligible month. Look at new requests, payments, decay while waiting and the closing queue. Even an open exchange can have a backlog.
4. Save the two results under unique names. Reload a result to restore its controls. Increase the draw count to check whether the pattern holds for different populations. Each draw uses a reproducible stream. After a shock the sequence of random decisions can diverge from the comparison.

To reproduce the included cross-check, run the following from this directory. It exercises all 15 scenarios with four population files and three draws each. It exits with an error on an accounting failure or a missing key shock.

```bash
mkdir -p results
./run.sh python scripts/check_scenarios.py > results/scenarios.csv
```

## Use the Economy model from Python

```python
from kindact_sim.run import run_simulation

df = run_simulation("bank_run", n_runs=3, seed=42, timesteps=36,
                    param_overrides={"daily_redemption_cap": .01}, compact=True)
for draw, rows in df.groupby("run"):
    end = rows.iloc[-1]
    paid = sum(month["reserve_out_redemptions"] for month in end.events_log)
    print(draw, paid, end.queued_cc)
```

Each row is one month-end. The last row of each draw contains the full monthly ledger. Full mode retains all wallets and claims. Compact mode keeps the same summary and final confidence distribution, releasing old object histories as the draw runs. Runtime still grows with population, horizon and draw count.

## Changes to existing runs

- Scenario dates start at month 1. Old seeds will give different outcomes after correcting accounting and behaviour. For the former empty start on a funded shock, set both opening amounts to zero. `exit_wave` replaces `demurrage_evasion`.
- Use `hypercert_min_price` and `hypercert_max_price` for starting and mature reference prices. The historic `hypercert_sale_prob` name means expected external bids per month at full adoption. It can exceed one. The agent preset `69NoPurchases` disables both Hypercert channels and speculative CC purchases.
- Save files use versioned compressed JSON in `results/`. Earlier pickle files are untouched and cannot be loaded here. Inspect a trusted legacy run in a separate checkout of [the former version](https://github.com/derjogi/Kindact/tree/95213a87cdb051305e115d1dc107352c930a3ec4/simulation) with its original environment. Rerun its assumptions before comparing results.
- The [behaviour guide](docs/events-and-agent-behaviour.md) explains the clock, cash limits, accounting, assumptions and each preset. The [repair record](specs/012-simulator-reliability/README.md) lists the defects and tests.
