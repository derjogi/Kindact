---
status: complete
created: 2026-12-29
priority: medium
created_at: 2026-12-29T13:59:40.708566500Z
updated_at: 2026-12-29T21:09:47.726421300Z
completed_at: 2026-12-29T21:09:47.726421300Z
transitions:
- status: complete
  at: 2026-12-29T21:09:47.726421300Z
---
# Independent currency and pilot stress tests

## Purpose

Preserve two additional experiments from the design review without changing the
[matched community study](../014-community-sustainability/README.md).

## Decisions

* Compare the curve and capped quotes under common random draws. Track the
  reserve, balances, outstanding claims and certificate inventory independently.
* Compare recurring versus one-time supply qualification while retaining the
  cash, outage and backing checks.
* Test a proposed 12-pair pilot with the same pay and independent checks in both
  groups. Skip any trial that cannot be fully funded. Compare simulated and
  enumerated probabilities of passing the screen.

## Verification

The [reproduction guide](../../docs/independent.md) covers 48 scenarios at three
and ten years, 99 demand combinations, 850,000 pilot simulations and five
funding stops. The pilot advanced in 19.67% of equal-performance simulations,
close to the 19.63% exact probability. All 25 independent experiment tests passed.

These are synthetic sensitivity checks. The [access study](../015-settlement-and-renewals/README.md)
uses a separate market and household model.