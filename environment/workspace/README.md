# Finance middle-platform slice

This workspace is a compact, dependency-free Python 3.12 slice of a finance
middle platform. It models contract revenue at monthly granularity with an
append-only double-entry ledger.

## Modules

| Module | Responsibility |
| --- | --- |
| `finance/contracts.py` | Contract creation and lookups. `amend_contract` is the unimplemented feature. |
| `finance/revenue.py` | Sequential monthly revenue recognition. |
| `finance/closing.py` | Month-end close. A period cannot close while an active contract still has unrecognized positive revenue in it. |
| `finance/ledger.py` | Balanced journal entries with append-only tables. Accounts: `RECEIVABLE`, `CONTRACT_LIABILITY`, `REVENUE`. |
| `finance/reports.py` | Contract summary, deferred-revenue report, ledger summary and reconciliation invariants. |
| `finance/store.py` | SQLite schema and transaction helper. |
| `finance/periods.py` | `YYYY-MM` period helpers. |
| `finance/money.py` | Integer-cent allocation and formatting. |
| `finance/errors.py` | Domain exception types. |

## Running the tests

```bash
cd /app
python -m unittest discover -s tests -p 'test_public.py' -v
```

The public suite passes on the current checkout. The hidden verifier also runs
an amendment suite; `finance.contracts.amend_contract` currently raises
`NotImplementedError`. See the task statement for the amendment contract.

## Design notes

- Money is always an integer number of cents. Monthly allocation puts the
  division remainder in the last period so a schedule sums exactly to its
  transaction price.
- Recognition is sequential: a later month cannot be recognized before an
  earlier month. Recognition is idempotent.
- Closing a period freezes it: no recognition or amendment may change it.
- Journal entries and lines are append-only, enforced by SQLite triggers.
