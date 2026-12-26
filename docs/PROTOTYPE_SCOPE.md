# Prototype scope and final-delivery plan

## Purpose

This package validates the riskiest part of a proposed finance
middle-platform feature-evolution task before a bid is submitted:

- the accounting rules (remaining-price reallocation, cumulative catch-up,
  closed-period protection, contract value adjustment);
- the cross-module consistency between contracts, monthly revenue schedule,
  double-entry ledger, close and reports;
- the Harbor package, offline verifier and oracle/nop behavior;
- the mutation process.

It is a **vertical slice**, not the final task.

## In this slice

- One performance obligation per contract.
- Contract creation, sequential monthly recognition, month-end close.
- Amendment effective period, new end, new total.
- Cumulative catch-up and contract value adjustment entries.
- Idempotency keys and conflicting-reuse detection.
- Ledger append-only triggers and reconciliation invariants.
- 6 public tests, 12 hidden amendment tests, 12 semantic mutants.
- Harbor 1.4 package, oracle/nop, offline runtime.

## Not in this slice (planned for the final delivery)

- Billing schedule, invoice and credit-note modules; VAT and receivable aging.
- Amendment approval workflow, threshold policy and segregation of duties.
- Multiple performance obligations and relative standalone-selling-price
  allocation; separate-contract versus modification determination.
- Deferred-revenue roll-forward and amendment-impact reports.
- Migration from a legacy schema and backfill.
- 25+ hidden acceptance cases, 15+ mutants, model trial, anti-cheat audit.
- Milestones, dependency graph, per-milestone checkpoints, timestamp/wait/token
  records.
- Final repository, fixed tag, commit, source/license audit and the final
  non-public delivery notes.

## Current evidence

See `../evidence/` and the root `README.md`. The oracle run passes 18/18 tests
with reward 1.0; the nop run fails all 12 hidden amendment tests with reward
0.0; 12/12 single-defect mutants are killed; the verifier sees only `lo` in
`/sys/class/net`.
