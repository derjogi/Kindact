---
status: complete
created: 2026-12-28
priority: medium
created_at: 2026-12-28T08:16:15.321167382Z
updated_at: 2026-12-28T08:22:25.878776998Z
completed_at: 2026-12-28T08:22:25.878776998Z
transitions:
- status: in-progress
  at: 2026-12-28T08:16:18.512665225Z
- status: complete
  at: 2026-12-28T08:22:25.878776998Z
---

# Contributor Decisions

## Purpose

Separate missing opportunities from refusals. Make reward response conditional on
personal motivation, usable value and previous experience. Keep the historical
rule selectable and preserve replay of old dashboard snapshots.

## Decisions and evidence

See [research and assumptions](../../docs/contributor-decisions.md) and
[30 combinations of profiles and conditions](../../docs/work-sensitivity.csv).
Follow first workers for one subsequent month. Check the denominator against
actual work and offer IDs, including zero-pay work and compact histories.
The model counts verified completions as acceptances. A future study should
measure accepted but unfinished tasks separately.

## Verification

169 tests passed, including withdrawal conservation under exit, isolated large
withdrawals, historical snapshot migration and same-seed comparisons. Checked
180 preset draws and 600 sensitivity draws. None of these validate the assumed
population shares against field data.

Related work includes [merchant acceptance](../002-merchant-acceptance-dynamics/README.md) and [simulator reliability](../012-simulator-reliability/README.md).
