# When do returning buyers help?

Returning buyers make the biggest difference when they bring additional money.
In 105 synthetic communities, adding loyal buyers to the existing budget raised
the number passing the financial checks from 66 to 67. Allowing those buyers to
spend extra raised it to 80. The return rate, price and resources available to
buyers are assumptions. These counts describe the experiment only.

## Follow one purchase

A verified completion creates one Hypercert. It first goes on sale the following
month. If 100 certificates sell for $50 each, the buyers spend $5,000. Suppose
75 people come back a year later. Each must buy a different certificate.

* **Shared budget.** If the monthly budget still covers 100 sales, returning
  buyers take the first 75 places. At most 25 new buyers can pay that month.
* **Additional budget.** If the 75 bring $3,750 of their own, up to 100 new
  buyers can still pay. Selling all 175 needs enough inventory. Delivering
  the access rights would also require enough resources.

The model tracks groups of buyers by purchase month. Under **Annual** each
paid buyer draws again after 12 months. Under **Loyal** a share of first-time
buyers keeps returning every year. Unfilled renewals lapse. Access starts
with qualifying purchases, so ordinary sales before the first rights month
create no future renewal demand. The model assumes a provider honours the right.
It does not simulate resource capacity, consumption, pricing changes or resale.

## What changed over 20 years?

Each row uses the same 105 draws of 250 residents, starting at seed 10000.
The [smaller launch](funding.md) starts with 50,000 CC, $10,000 for withdrawals,
$5,000 for bills, a $2 monthly fee per active member and 75% of retained sales
going to the reserve. Its original threshold is 20,000 CC. The rows after the
first two remove that threshold and let spare earnings restore the reserve.

| Policy | Financial passes | Passes with more benefit than coordination alone |
|---|---:|---:|
| Smaller launch | 31 | 19 |
| Remove the recurring supply threshold | 54 | 32 |
| Also let spare earnings restore the reserve | 66 | 39 |
| Same rules with no buyers | 5 | 2 |
| 75% annual renewal, shared budget | 67 | 39 |
| 75% annual renewal, additional budget | 78 | 47 |
| 75% loyal buyers, shared budget | 67 | 39 |
| 75% loyal buyers, additional budget | 80 | 49 |
| Loyal with extra funding, provider takes 25% of every sale | 70 | 43 |
| Loyal with extra funding, rights start in year six | 76 | 44 |
| Loyal with extra funding, all sales wait until year six | 55 | 30 |
| Sell every certificate next month at its original price | 85 | 52 |

For example, the price in draw 10046 is about $73.65 and the monthly budget
covers seven new purchases. The original sales model sells 1,615 certificates.
The loyal group buys enough to take total sales to 1,618 with shared funding
and 3,287 with additional money. Only the last case covers the bills, preserves
the reserve and passes the withdrawal checks.

The [summary CSV](access-summary.csv) covers years 3, 5, 10 and 20.
`passed` uses the original [financial checks](comparison.md).
`both` also requires a strictly positive difference in the model's benefit
score compared with coordination alone, however small. This leaves real costs
and the size of the benefit to be assessed separately.

## Read the ledgers

* **Access.** The original check counts months that start open. A payment can
  close the exchange on day one. In the suburban example at seed 5001, 185 of
  240 months started open (77%), but only 2,051 of 7,200 days were open (28%).
  `passed_daily` also requires at least 95% of days open when withdrawals
  are offered. The smaller launch drops from 31 to 29 passes. Open days include
  days with no requests. The monthly simulation submits all new requests at once.
* **Sales.** `gross_sales_usd` is buyer spending. Deduct `provider_usd` to
  get `sales_usd`, the amount shared between the accounts. First sales plus
  renewals equal total sales, and each sale consumes one certificate.
* **Transfers.** Pay withdrawals and bills first. Move only earned surplus
  above the opening operating balance, up to the reserve's opening amount.
  The transfer becomes available for withdrawals next month. It reduces
  operating income by the same amount. Grants cannot fund transfers. The
  fixed-split calculation tests retained sales without transfers, grants or
  new CC buyers, holding the observed payments and costs fixed.
* **Fees.** The deterrence setting raises the membership probability multiplier
  to the specified power. Zero removes the direct deterrent. The affordability
  ceiling of 8% of income and the household charge still apply. In the 35
  three-year comparisons, the $2 fee reduced benefit in 34 cases with the
  original response and six with the direct deterrent off.

## Does a launch without withdrawals pay for itself?

The launch comparison starts with no credits or reserve, holds certificates,
collects no fiat fees and offers no cash-outs. It approximates the cash flow
of the proposed launch and omits the CC fee burn. With no income, opening
cash can only delay a shortfall.

In the dashboard choose **Never** under redemption to see the minimum
monthly service contract. Assume the partner pays before bills fall due.
The payment must cover the average cost and every earlier shortfall after
using the opening cash. At $400 per month, coordination alone covered all 35
cases with the default 50% cost share. At the same fixed and per-member costs
as Kindact, that fell to 18. The version with credits also covered 18.

## Reproduce the comparisons

From `simulation/` with the [environment installed](../README.md#run-locally),
run the following. For a quick check, add `--limit 1` to the access study
or `--groups fees launch` to the launch study. Use a separate output directory
for partial runs.

```bash
./run.sh python -m scripts.study_access --workers 4
./run.sh python -m scripts.study_launch --workers 4
./run.sh python -m scripts.build_explorer
```

After both studies finish, the last command creates `results/Kindact-explorer.html`.
Open it in a browser to compare 51 rules across five experiments, follow the
withdrawal queue in town 5001 or price a monthly contract. The file works
offline. The explorer needs the full 105-town study and the wide, stretch,
long and launch groups. It checks that every comparison has the expected towns.

The first command writes individual cases and summary rows to `results/access/`.
The second writes one file per group to `results/launch/`. The wide, fee and
launch comparisons use 35 draws from seed 42. The stretch group follows those
same draws for 20 years. Suburban and long use seeds 5000–5009 at three and
20 years. Fresh repeats the latter test on seeds 5010–5039. These comparisons
overlap. The 105-point study varies the same [design inputs](../src/kindact_sim/study.py)
on new seeds. The transfer and repeat-purchase scenarios were chosen after
reviewing earlier results. Field evidence is still needed for demand, fees,
costs and participation.
