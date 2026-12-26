# Prototype mutation results

- Python: 3.14.0
- Baseline reference: public=True hidden=True
- Mutants killed: 12/12
- Empty submission rejected: True

| mutant | file | operator | public | hidden | killed |
| --- | --- | --- | --- | --- | --- |
| effective_period_in_recognized_before | finance/contracts.py | comparison boundary changed from < to <= | pass | fail | yes |
| recognized_through_guard_disabled | finance/contracts.py | guard disabled | pass | fail | yes |
| closed_period_change_allowed | finance/contracts.py | closed-period guard disabled | pass | fail | yes |
| catch_up_entry_skipped | finance/contracts.py | ledger posting removed | pass | fail | yes |
| catch_up_sign_reversed | finance/contracts.py | debit/credit sides swapped | pass | fail | yes |
| value_adjustment_skipped | finance/contracts.py | ledger posting removed | pass | fail | yes |
| recognized_amount_not_restated | finance/contracts.py | recognized_cents assignment changed | pass | fail | yes |
| idempotency_lookup_disabled | finance/contracts.py | early return disabled | pass | fail | yes |
| idempotency_conflict_disabled | finance/contracts.py | conflict guard disabled | pass | fail | yes |
| stale_future_rows_not_deleted | finance/contracts.py | delete statement removed | pass | fail | yes |
| effective_before_start_allowed | finance/contracts.py | validation guard disabled | pass | fail | yes |
| remainder_dropped_in_allocation | finance/money.py | remainder removed | fail | fail | yes |
