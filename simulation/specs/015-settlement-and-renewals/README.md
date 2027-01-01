---
status: complete
created: 2026-12-29
priority: medium
created_at: 2026-12-29T13:49:42.184606500Z
updated_at: 2027-01-01T14:44:06.781654300Z
completed_at: 2027-01-01T14:44:06.781654300Z
transitions:
- status: complete
  at: 2027-01-01T14:44:06.781654300Z
---
# Daily withdrawal access, reserve transfers and Hypercert renewals

## Purpose

Reproduce the follow-up studies in the [paired community model](../014-community-sustainability/README.md).
Keep the previous sales behaviour and monthly financial test available so comparisons remain meaningful.

## Decisions

* Count days when clearing can start, including days with no requests. Track actual payments separately.
* Let spare earned operating cash restore the opening reserve only after settling bills and payouts. Exclude grants.
* Model one year of resource access per paid certificate. Vary annual decisions versus a loyal group, the source of renewal funds, provider costs and start dates. An unfilled renewal expires.
* Preserve the fee affordability ceiling and household charges when testing direct fee deterrence.
* Compare the cost of the same no-cash-out launch under alternative coordination costs.

## Checks

The [reproduction guide](../../docs/access.md) covers the controls and ledger definitions.
The 105-point study reproduced 7,560 saved renewal observations across four horizons,
420 threshold comparisons and 420 transfer comparisons. The original smaller launch
passed in 31 cases. Requiring 95% of days open reduced that count to 29.
Seed 5001 reproduced 2,051 open days in 240 months. Dashboard tests exercise the
new settings, downloaded results and service contract calculation.

The [offline explorer](../../scripts/build_explorer.py) checks for missing or
duplicated towns. All 51 comparisons, the queue controls and the monthly
contract slider passed browser checks at widths of 375 and 1,160 pixels.

## Limits

Buyer demand, the fee response and resource delivery are hypothetical. Separate
[pricing and pilot experiments](../016-independent-stress-tests/README.md) use different assumptions.