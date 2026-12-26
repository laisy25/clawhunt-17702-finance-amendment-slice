# Finance Middle Platform — Contract Amendment Revenue Recognition

## Setup

`/app` contains a compact, stdlib-only Python 3.12 finance middle-platform
slice. The existing modules are:

- `finance/contracts.py` — create/read contracts; `list_amendments` already
  reads the `amendments` table, which starts empty.
- `finance/revenue.py` — monthly straight-line revenue recognition.
- `finance/closing.py` — month-end close.
- `finance/ledger.py` — append-only double-entry journal.
- `finance/reports.py` — deferred-revenue and reconciliation reports.
- `finance/store.py`, `finance/periods.py`, `finance/money.py` — supporting
  infrastructure.

The public test suite passes on the current code:

```bash
cd /app
python -m unittest discover -s tests -p 'test_public.py' -v
```

Contract amendments are intentionally not implemented:
`finance.contracts.amend_contract` raises `NotImplementedError`. Your task is
to implement amendments and keep the contracts, revenue schedule, ledger and
reports consistent.

## Required behaviour

Implement:

```python
amend_contract(
    conn,
    contract_id,
    effective_period,
    new_end_period,
    new_total_cents,
    reason,
    actor,
    idempotency_key=None,
) -> dict
```

It must return the stored amendment row (a `dict`) and leave all other public
APIs working. The rules are exact:

1. **Validation.** `effective_period` and `new_end_period` use `YYYY-MM`.
   The contract must exist and be active. `effective_period` must not be before
   the contract start, `new_end_period` must not be before `effective_period`,
   and `new_total_cents` must be a positive integer number of cents. `reason`
   and `actor` must be non-empty strings. Unknown contracts raise
   `NotFoundError`.

2. **Freeze the past.** Periods before `effective_period` are frozen. Let
   `recognized_before` be the sum of `recognized_cents` for those periods.
   `new_total_cents` must be at least `recognized_before`; otherwise raise
   `ValidationError`. Let `recognized_through` be the latest period with
   `recognized = 1`. `new_end_period` must not be before `recognized_through`;
   otherwise raise `ValidationError`.

3. **Reallocate the remainder.** Allocate
   `new_total_cents - recognized_before` evenly over every period from
   `effective_period` through `new_end_period` inclusive, in integer cents.
   Put any division remainder in the last period. The schedule for those
   periods must sum exactly to `new_total_cents - recognized_before`. Remove
   old schedule rows at or after `effective_period` that are outside the new
   range, and insert rows for new periods.

4. **Cumulative catch-up.** Some periods at or after `effective_period` may
   already have `recognized = 1`. For each such period, replace
   `recognized_cents` with its new scheduled amount. Let
   `catch_up = sum(new_amount - old_recognized_amount)` over those periods.
   Post one balanced journal entry in the **first open period** at or after
   `effective_period`:
   - if `catch_up > 0`: debit `CONTRACT_LIABILITY`, credit `REVENUE`;
   - if `catch_up < 0`: debit `REVENUE`, credit `CONTRACT_LIABILITY`;
   - if `catch_up == 0`: post no catch-up entry.
   Use entry key `amendment:{amendment_id}:catchup`.

5. **Contract value adjustment.** Post one balanced journal entry in the first
   open period at or after `effective_period` for
   `new_total_cents - old_total_cents`:
   - if positive: debit `RECEIVABLE`, credit `CONTRACT_LIABILITY`;
   - if negative: debit `CONTRACT_LIABILITY`, credit `RECEIVABLE`;
   - if zero: post no value-adjustment entry.
   Use entry key `amendment:{amendment_id}:value`.

6. **Closed periods are immutable.** A period is closed when it appears in
   `period_closures` (the public `finance.closing` API). If any period in the
   affected range (the new schedule range plus old rows at or after
   `effective_period`) is closed and its scheduled amount would change, raise
   `PeriodClosedError` and change nothing. A closed period entirely before
   `effective_period` is left untouched. New ledger entries are dated to the
   first open period at or after `effective_period`.

7. **Record the amendment.** Insert a row in `amendments` with a unique
   `amendment_id`, `contract_id`, `effective_period`, `new_end_period`,
   `old_total_cents`, `new_total_cents`, `old_end_period`, `catch_up_cents`,
   `reason`, `actor`, `idempotency_key`, and `created_seq`. Update the
   contract's `total_cents` and `end_period`. Append an audit event of type
   `contract_amended`.

8. **Idempotency.** When `idempotency_key` is supplied:
   - the same key with exactly the same request (contract, both periods, new
     total, reason and actor) must return the existing amendment without
     adding any schedule rows or journal entries;
   - the same key with a different request must raise `IdempotencyConflict`.
   The check must also hold if the key is submitted twice in one process.

9. **Invariants.** After any successful amendment,
   `finance.reports.check_invariants(conn)["ok"]` must be true:
   each schedule sums to its contract total, recognized revenue never exceeds
   the total, the trial balance is balanced, `RECEIVABLE` equals the sum of
   contract totals, the contract-liability credit balance equals total
   deferred revenue, and the revenue credit balance equals total recognized
   revenue.

## Constraints

- Python 3.12 standard library only. Do not use floats for money.
- Do not use network access, clocks, random numbers or files outside `/app`.
- Do not modify `tests/test_public.py`; grading runs a protected copy of the
  public tests plus a hidden amendment suite. You may add your own tests under
  `/app/tests`, but they are not required for grading.
- Keep the existing public function signatures and module layout. You may add
  helpers and private modules under `finance/`.
- The implementation must be deterministic. Re-running the same commands must
  produce the same database state.

## What is graded

The hidden verifier runs the protected public suite and an amendment suite
covering price increases and reductions, term extensions and shortening,
closed-period protection, cumulative catch-up signs, rounding, invalid
inputs, sequential amendments, idempotency, and ledger/report invariants. A
submission passes only when every public and hidden test passes.
