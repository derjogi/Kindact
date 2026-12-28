---
status: complete
created: 2026-04-02
priority: low
tags:
- cleanup
- S7
created_at: 2026-12-28T06:29:58.847181294Z
updated_at: 2026-12-28T06:45:02.457775878Z
completed_at: 2026-12-28T06:45:02.457775878Z
transitions:
- status: in-progress
  at: 2026-12-28T06:29:58.847181294Z
- status: complete
  at: 2026-12-28T06:45:02.457775878Z
---

# Remove Demurrage Evasion Scenario

> **Status**: complete · **Priority**: low · **Created**: 2026-04-02

## Overview

Demurrage is a protocol-level mechanism applied automatically to all on-chain balances. There is no evasion possible within the system. The "demurrage_evasion" scenario and associated event handling should be removed.

Addresses red-team feedback point S7.

## Plan

- [x] Remove `demurrage_evasion` and `demurrage_evasion_end` event types from scenarios.py
- [x] Remove `evasion_pct` parameter from `apply_demurrage` in mechanisms.py
- [x] Remove `_demurrage_evasion_pct` param handling from update_agents
- [x] Remove `demurrage_evasion` scenario from SCENARIOS dict
- [x] Clean up any related tests

## Test

- [x] All remaining scenarios still pass
- [x] apply_demurrage no longer accepts evasion parameters

## Outcome

The exit_wave test lets members leave and request cash. Their remaining wallets and claims continue to decay. See [012](../012-simulator-reliability/README.md).