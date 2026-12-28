---
status: complete
created: 2026-12-28
priority: high
created_at: 2026-12-28T06:29:40.857183795Z
updated_at: 2026-12-28T06:45:02.463252034Z
completed_at: 2026-12-28T06:45:02.463252034Z
transitions:
- status: complete
  at: 2026-12-28T06:45:02.463252034Z
---

# Reconcile simulation cash flows and reproduce scenario paths

## Problem

The old default population with seed 42 made no withdrawal requests in any of eight 36-month scenarios. The cash gate hid demand and the floor did not stop payouts. The bootstrap closing wallet sum exceeded reported supply by about 11,188 CC. A price setting had no effect and the no-purchases population still bought assets.

## Decisions

- Use the circulating supply and backing thresholds in the [requirements](../../../Kindact_PRD.md). Reassess them daily at settlement. Credit this month's paid purchases and work after clearing.
- Give funded shocks the same initial conditions as a separate funded reference. Keep an empty bootstrap available. A funded run cannot establish that the community can accumulate its starting reserve.
- Keep claims inside their owners' balances. Decay, trade, fees, deposits and withdrawals are individual flows. Create one immutable credential per verified work item. Replace it with a sold record exactly once.
- Use month numbers starting at one throughout. Keep conditional triggers, overrides, initial populations and random streams local to each draw. Distinguish the distribution across draws from an individual ledger.
- See [006](../006-remove-demurrage-evasion/README.md), [007](../007-redemption-pool/README.md), [009](../009-smarter-speculators/README.md) and [011](../011-fix-supply-and-monte-carlo-bugs/README.md).

## Verification

- [x] Reconcile balances, issuance, inventory, claims and dollars every month. Check the floor, threshold, withdrawals in reverse order, decay, exits and recovery.
- [x] Check all preset timings and control comparisons. Use direct assertions for the price and purchase controls.
- [x] Drive Streamlit through valid and invalid inputs, preset changes, saves, restores and draw selection.
- [x] Run all 15 scenarios with four population files and three draws each, 6,480 months in total. See [the reproduction script](../../scripts/check_scenarios.py).
- [x] Run 157 tests under Python 3.12 and cadCAD 0.5.3. Statement and branch coverage included app.py and the source package. Run a 240-month draw and a separate 100-draw one-month smoke test.

## Interpretation

In the default population, seed 42, draw 1, the three-year funded comparison paid $13,608 with no queue left. The bank run paid $39,736 and still had 91,120 CC pending. These are sample paths with a common opening ledger. A positive closing cash balance does not mean every request could be honoured. [Model assumptions and limits](../../docs/events-and-agent-behaviour.md) remain part of interpreting any comparison.