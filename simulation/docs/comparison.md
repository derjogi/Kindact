# Can the community and the currency pay their way?

Use **Community comparisons** in the dashboard. For design decisions, inspect
the matched differences before comparing separate totals. An increase in platform
tasks may reflect replacement of existing services. The primary financial test
is whether operations can cover costs *and* withdrawals can be funded over time.

## What stays the same

Each draw creates three copies of the same population, household requests,
economic circumstances, skills and capacity shocks. Current institutions remain
available in all three. The second copy adds matching, reputation and recognition.
The third adds CC, withdrawal expectations, verification and merchant payments.
It also bears higher operating costs by default. Change the coordination cost
share to test that assumption. Neither the existing institutions' budget nor
the time value of participants is booked as Kindact revenue.

The three worlds may diverge after people act. Durable improvements can prevent
work altogether. The same underlying demand is still sampled. See
[community rules](community.md) for what a task means. Treat additionality,
incentive compatibility, fairness and resilience as favourable working hypotheses
that can fail. The simulator never forces their signs.

Use the **Economy** workspace for the existing cadCAD scenarios. The new
comparison engine uses the existing quote and daily settlement functions with a
different population and explicit operating budget, so results are not directly
interchangeable. See [the legacy behaviour checks](legacy-behaviour.md).

## Monthly cash and work sequence

1. Equal launch distributes the opening supply to all residents, including
   nonmembers. Members launch restricts it to the founding cohort. Empty launch
   sets supply and reserve to zero. Operating runway remains separate.
2. Decay applies once to all CC, including locked balances. The perceived
   usefulness of a reward uses individual shopping fit, prior merchant availability,
   cash need, confidence, the opening quote, the cap and prior queue. Before
   any observations, estimate merchant availability using expected adoption.
3. People join, leave, attempt work and receive services. Work is recorded before
   settlement. A genuine completion creates one credential even if its reward is
   zero. Fraudulent claims can earn CC but cannot create a saleable credential.
4. Only active residents submit new cash claims. Pre-existing claims remain
   payable on departure. Personal need and spending alternatives scale demand.
   When cash is never offered, nobody requests it. Limited access requires the
   gate, floor and a positive cap. Promised access permits requests even when
   blocked. Open uses a 100% daily limit while retaining the gate and floor.
   Set both to zero to test removing them. The 30-day pro rata settlement uses
   the opening reserve. A person's experience informs their confidence, with
   partial transmission through their four social contacts. Trust here measures
   withdrawal confidence. Use active ties and help separately for social connection.
5. Residents spend free CC with active merchants. Buyer fit, free balance and
   merchant capacity constrain trade. An assumed fiat transaction fee is valued
   at the opening quote and capped through orders at 1% of household member
   income. The access fee is in USD each active month, influences adoption and
   reduces the amount available to buy household services. These are policy
   experiments. The legacy economy's burned CC cannot pay dollar bills.
6. Each unsold prior credential has an independent chance of a one-time sale at
   the configured fiat price, subject to the external monthly buyer budget. The
   reserve gets the specified share and operations the remainder. Optional CC
   purchases put dollars into the reserve at a 3% premium over the opening quote.
   Purchase budgets are divided across active members with a cap of 1% of
   individual income each. This assumes willing buyers up to those limits.
   They cannot spend purchases or new earnings until next month.
7. Operations pay fixed overhead, a cost per active member and a cost increasing
   with review intensity and submissions. Grants pay for operations alone.
   **Unpaid bills accrue as arrears.** This allows the study to measure how much
   financing would be missing if services continued. It does not imply lenders
   would actually fund the shortfall. Use the first shortfall for a hard stop,
   and test a permanent shutdown at that month.

Every month checks that CC holdings, unpaid claims, the reserve and operations
reconcile separately. No dollar is counted twice. On a funding loss, grants,
purchases and external sales pause. A temporary outage pauses platform activity,
retains fixed overhead and decays CC. Permanent withdrawal freezes outstanding
assets, claims and arrears, stops operating costs and lets residents keep
helping through ordinary channels. It omits liquidation and wind-down costs.

## Read the numbers

- **Operating gap** equals total costs less member fees and the operations
  share of sales. Positive means a deficit before grants. Coverage is earned
  operating income divided by costs. Zero costs use the neutral value 1.
  Operating deficit sums positive monthly deficits. Closing arrears may be
  smaller than cumulative newly unpaid costs if later earnings paid old bills.
- **Reserve change** includes the reserve share of sales and CC purchases less
  actual cash paid. Inspect closing backing, exchange-blocked months, withdrawals,
  service ratio and pending CC alongside it. Growing cash with a permanently
  closed exchange is a poor result. The request service ratio divides cumulative
  settled CC by initial requests, including pending CC lost to decay in the
  denominator. With zero requests it defaults to one. Average wait is weighted
  by pending balances and starts at the oldest unresolved request per wallet.
- **Solvent** means no new unpaid costs and no month-end backing floor breach
  for currency offering redemption. **Sustainable** is a stricter screening rule
  requiring solvency, coverage of at least one, no net reserve drawdown, at
  least 95% of requested CC settled, exchange access in at least 95% of months if offered,
  and no platform shutdown. This threshold is illustrative. Examine exchange
  access and arrears separately. The test can pass with continued outside
  credential buyers. Re-run without purchases, grants or sales to assess dependence.
  External dependency is their share of all incoming cash, including resident
  CC purchases. Zero inflows give a zero share. This metric describes reliance
  on income beyond fees, not the geographic origin of the money.
- **Distribution** includes CC Gini and top shares across all wallets at close,
  reward and redemption totals and decay losses for the poorest and richest
  fifths by initial income, opening members versus others, and final-month
  hourly CC quantiles among those who attempted platform work. Zero holdings
  return zero Gini. No CC comparison is meaningful in the other arms.
- **Additionality** uses the difference from conventional activity. Columns
  starting with vs_coordination isolate the effect beyond coordination in the
  same draw. Stocks use final-month observations, flows use cumulative totals.
  Harm counts person-months. Neither urgency-weighted benefits nor hours are
  converted into money. A higher benefit score need not offset an operating loss.

## Reproduce the experiments

Run these commands from simulation after installing dependencies.

```sh
python scripts/study_communities.py
python scripts/paired_effects.py
python scripts/check_scale.py
python -m pytest -q
```

The first command writes settings, per-draw results, summary and sensitivity
tables under results/study. The default design covers 35 matched sets of
assumptions across seven profiles, five motivation theories and 19 continuous
uncertainties, using stratified Latin hypercube sampling. Each row has its own
population seed. Categories are balanced separately, so a particular combination
may be absent. Seven policy or shock cases each include all three matched arms.
Use more points for precise estimates. The scale check exercises 100, 1,000
and 10,000 residents over 240 months with a year of funding loss. It holds
currency supply and funding fixed as population grows, so it tests execution
and accounting, not an optimal budget at each size.

The [settings](study/settings.json), [summary](study/summary.csv) and
[rank correlations](study/sensitivity.csv) capture one reproducible design.
For disaster and withdrawal, recovery is the first of three consecutive
months at 95% or more of paired unshocked service benefit, starting at shock
end or permanent closure. Blank means no recovery observed or no shock tested.
Correlation is a screening tool. It can miss non-monotone effects and confound
other varying factors. Recheck a candidate using the dashboard's single-change
experiments with matched seeds. The design is a stress range, not a population
distribution. See [baseline calibration](calibration.md) before interpreting
synthetic participation rates.

## What the pilot sweep suggests

The [paired effects](study/paired.csv) are within-point changes. The median of
the changes can differ from subtracting two medians. Inputs to the sweep use
the original profile priors. Calibration is a separate diagnostic.

- A USD 2 monthly member fee reduced the operating gap in 35 of 35 designs.
  The typical reduction was USD 11,943 over 36 months. The community benefit
  measure fell in 34 designs. The lowest income fifth redeemed fewer CC in all
  35. Check willingness to pay and consider a waiver experiment before assuming
  that everybody can afford this option. Lower withdrawals alone do not prove
  that a household is worse off.
- Allocating 75% of sales to operations reduced the gap in 31 designs but
  worsened the change in reserve in 31. The median paired shifts were a
  USD 2,547 smaller operating gap and USD 2,143 less reserve growth.
- The typical reference exchange was open 22 months out of 36 even though
  nearly all submitted requests were settled. With conditional entry,
  potential requests in closed months do not join the queue. Measure service
  availability alongside claims paid in any real-world pilot.

These are signals for choosing field experiments. The fee amount, receipt
rates, cost ranges, offer priority and benefit weights all need local evidence.
