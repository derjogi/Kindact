# Can the same sales income fund operations and redemption?

**The reference settings draw down both accounts.** Test the cost of operating the
service separately from money earmarked for selling CC back. A platform can pay
its staff while losing reserve. It can also report high payment success simply
because a closed exchange prevents requests. Read [screen definitions](comparison.md)
before interpreting the ratios.

## A reproducible 36-month comparison

The [funding table](funding.csv) holds the population at 250 suburban residents,
uses ten paired seeds starting at 5000 and applies the [volunteering fit](calibration.md).
The reference starts with 250,000 CC, USD 50,000 reserve and USD 5,000 operating
cash. Half of credential sales goes into each account. Other settings use
[Settings defaults](../src/kindact_sim/comparison.py). Outcomes below are medians,
except the final column which counts individual paths that pass all checks.

| Change | Earned operating coverage | Reserve change, USD | Strict passes |
|---|---:|---:|---:|
| Reference | 57% | −20,130 | 0/10 |
| Allocate 75% to operations | 84% | −22,928 | 0/10 |
| USD 2 monthly member fee | 143% | −20,547 | 0/10 |
| Smaller launch only | 55% | −1,140 | 0/10 |
| Smaller launch, fee and 75% to reserve | 119% | +653 | 10/10 |

Smaller launch means 50,000 CC, USD 10,000 reserve and a 20,000 CC gate. This keeps
the opening backing ratio at 20 cents per CC and the gate at 40% of opening supply.
It changes existing cash liabilities, so do not apply the result to an established
community by arbitrarily cutting balances. The fee applies to active members. In the
last row the median closing active population fell from 203 to 190.5 and median
benefit relative to coordination alone fell from +19.6 to −22.3 model units.
This is a material trade-off even when finances look favourable.

## Try to falsify the promising result

The [candidate stress rows](candidate-stress.csv) rerun the last bundle under
wider circumstances. The 35-point study reuses the [joint uncertainty design](study/settings.json)
and overrides the fee, opening balances, gate and reserve allocation. It uses
the original access priors. Long runs use the same fitted suburban assumptions
and seeds as the initial ten, extended to 240 months.

| Conditions | Solvent | Strict passes | Median time open |
|---|---:|---:|---:|
| Wider design, 36 months | 31/35 | 5/35 | 100% |
| Suburban, 20 years | 10/10 | 5/10 | 94% |
| Suburban, 20 years with no credential buyers | 0/10 | 0/10 | 39% |

The bundle was selected after exploring alternatives. The longer runs reuse
populations. Counts are scenario checks and cannot estimate real success odds.
The model lets arrears accumulate to measure the gap. A real operator might
close earlier. Verify willingness to pay fees, real buyer budgets, eligible
withdrawal demand and the cost per active member before relying on a design.
Collect unmet requests even while the exchange is closed.

## Reading the dashboard funding calculation

The dashboard asks whether one fixed share of realised gross credential sales
could have covered both accounts over each path, removing grants and CC purchases.
It keeps observed fees, demand, supply and payouts fixed. The same split must

- pay withdrawals with opening cash and prior sales, since current sales arrive later,
- maintain the reserve floor at each close when redemption is offered,
- meet all operating costs on time using fees, opening runway and remaining sales,
- restore both opening cash balances by the end.

For example, USD 100 in sales, USD 45 in withdrawals and USD 40 in operating cost
after fees allow 45–60% to reserve if timing and the backing floor permit it.
With USD 60 net cost, the combined gap is at least USD 5. The exported minimum
extra sales column is a lower bound. It ignores timing, outstanding claims and
any behavioural response. These limits can rule a split out for the observed path.
Rerun the simulator with a candidate split before relying on it.

## Reproduce

From the simulation folder, run the following.

```bash
./run.sh python scripts/check_funding.py > docs/funding.csv
./run.sh python scripts/stress_candidate.py > docs/candidate-stress.csv
```

For the larger proposed matrix use `scripts/community_matrix.py`. Seven community
profiles, three sizes, five conditions, 100 seeds and three arms give 31,500
trajectories over 20 years. This resource-intensive design is separate from the
reported experiments. The first command below runs one matched triplet. Omit
`--last 1` for the whole matrix. Use nonoverlapping ranges for concurrent jobs.
Resume in the same folder only with unchanged code and settings. Collect reports
the number completed so partial results remain identifiable.

```bash
./run.sh python scripts/community_matrix.py --first 1 --last 1
./run.sh python scripts/community_matrix.py --collect
```
