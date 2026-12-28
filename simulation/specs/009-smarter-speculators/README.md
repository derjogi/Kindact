---
status: complete
created: 2026-04-02
priority: low
tags:
- realism
- agents
- M12
created_at: 2026-12-28T06:30:17.758358793Z
updated_at: 2026-12-28T06:45:02.462308826Z
completed_at: 2026-12-28T06:45:02.462308826Z
transitions:
- status: in-progress
  at: 2026-12-28T06:30:17.758358793Z
- status: complete
  at: 2026-12-28T06:45:02.462308826Z
---

# Smarter Speculator Behavior

> **Status**: complete · **Priority**: low · **Created**: 2026-04-02

## Design

Compare an expected exit price discounted by decay and the outside cash return against the premium-inclusive purchase price. Adjust position size for risk tolerance, liquid backing, confidence and a finite lifetime cash budget. At a high quote, a speculator may request cash if holding has lower discounted value. This is a behavioural hypothesis. See [012](../012-simulator-reliability/README.md).

## Plan

- [x] Add liquidity_score computation to speculator decision block
- [x] Add opportunity cost comparison (risk_free_rate param)
- [x] Implement position-sizing logic
- [x] Add take-profit selling when exchange_rate is high
- [x] Add `risk_free_rate` to scenario params (default 0.0033)
- [x] Update tests for new speculator behavior

## Test

- [x] Speculators buy less when reserve is very small (low liquidity)
- [x] Speculators don't buy when expected return < risk-free rate + demurrage
- [x] Speculators sell (take profit) when exchange rate is near $1
- [x] Check both deposit and exit paths, including a finite budget