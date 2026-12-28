---
status: complete
created: 2026-04-02
priority: medium
tags:
- realism
- fairness
- S8
created_at: 2026-12-28T06:29:40.955697236Z
updated_at: 2026-12-28T06:45:02.461217664Z
completed_at: 2026-12-28T06:45:02.461217664Z
transitions:
- status: in-progress
  at: 2026-12-28T06:29:40.955697236Z
- status: complete
  at: 2026-12-28T06:45:02.461217664Z
---

# Redemption Pool (Pro-Rata Distribution)

> **Status**: complete · **Priority**: medium · **Created**: 2026-04-02

## Design

Pool requests by owner before paying any claimant. Each morning recheck the supply threshold and backing floor, then pay the lesser of outstanding demand at the current quote or the allowed fraction of cash. Reprice the next day. All requests in a month enter together. Apply the common fill fraction and average price to each claimant. See [012](../012-simulator-reliability/README.md).

The original 30% approximation mixed dollars with CC and ignored shrinking cash. With 30 full days and no inflows, 1 − 0.99³⁰ releases about 26.03% of opening dollars. An earlier gate closure reduces that amount. Unfilled CC stay locked in the wallet and decay with it. Old claims share capacity with new ones.

## Plan

- [x] Refactor agent_decisions to collect redemption requests in pass 1 (no immediate deduction)
- [x] Implement pro-rata distribution after all agents have declared
- [x] Update agent_updates with actual redemption amounts
- [x] Apply the daily cash cap and reprice after each payout
- [x] Update redemption_queue to track pro-rata shortfalls
- [x] Update tests

## Test

- [x] When total desired < cap, all agents get full redemption
- [x] When total desired > cap, all agents get proportionally reduced amounts
- [x] No agent gets zero while another gets full amount (the old bug)
- [x] Bank run scenario: cap is distributed evenly across many panicking agents