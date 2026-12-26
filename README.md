# Finance middle-platform contract-amendment slice

A bid-stage, self-contained Harbor 1.4 vertical slice for a finance
middle-platform feature-evolution task: implement contract amendments with
prospective revenue reallocation, cumulative catch-up, closed-period
protection, idempotency and double-entry ledger consistency.

**Status.** This repository is a pre-bid validation slice, not the final
deliverable for any order. It exists to prove that the core accounting rules,
the Harbor package, the offline verifier and the mutation process actually
work before a proposal is submitted. It does not claim platform acceptance or
a customer engagement.

## What is in the slice

- `instruction.md` and `task.toml` — Harbor 1.4 task definition.
- `environment/workspace/` — Python 3.12 stdlib-only finance slice:
  contracts, monthly revenue recognition, month-end close, append-only
  double-entry ledger, deferred-revenue reports and reconciliation invariants.
- `environment/docker-compose.yaml` — runtime network mode `none`.
- `environment/Dockerfile` — pinned `python:3.12-slim-bookworm` digest.
- `solution/` — reference `finance/contracts.py` and `solve.sh`.
- `tests/` — protected public suite, hidden amendment suite and verifier.
- `scripts/run_mutations.py` — local mutation harness.
- `evidence/` — Harbor oracle/nop verifier logs, job results, and mutation
  results produced on 2026-12-27 (Asia/Shanghai).

## Verified results in this slice

| Check | Result |
| --- | --- |
| Harbor oracle (`harbor run -p . -a oracle`) | reward **1.0**, 18/18 tests pass |
| Harbor nop (`harbor run -p . -a nop`) | reward **0.0**, 12 hidden amendment tests fail, public tests still pass |
| Network isolation | verifier sees only `['lo']` in `/sys/class/net` |
| Mutation harness | **12/12** single-defect mutants killed; empty submission rejected |
| Base tests | 6 public tests pass on the untouched starter; 12 hidden tests fail |

The oracle and nop jobs are stored under `evidence/` as sanitized verifier
logs and job-level result JSON. The raw Harbor job directories are not included.

## Task rules (short form)

- Periods are `YYYY-MM`; money is integer cents.
- Periods before the amendment's effective period are frozen.
- `new_total - recognized_before_effective` is allocated evenly over the
  remaining periods, with the division remainder in the last period.
- Recognized periods at or after the effective period are restated; the sum of
  their differences is one cumulative catch-up posted in the first open period.
- A contract value adjustment posts the difference between old and new total.
- A closed period may not change; an amendment that would change one raises
  `PeriodClosedError`.
- Idempotency keys make a repeated request a no-op and conflicting reuse an
  error.
- Schedules, ledger and reports must reconcile after every mutation.

## Run it

```bash
# From the repository root, with Harbor 0.31+ and Docker available:
harbor run -p . -a oracle
harbor run -p . -a nop

# Local tests and mutations (no Harbor needed):
cd environment/workspace
python -m unittest discover -s tests -p 'test_public.py' -v
cd ../..
python scripts/run_mutations.py
```

The Harbor runtime has no network. The image build uses the pinned base image;
the base image should be available in the Docker cache before an offline
build.

## Relation to the final task

The final delivery for the finance middle-platform order is planned to extend
this slice into a larger cross-module task: billing schedules and invoices,
credit notes, an approval workflow with segregation of duties, deferred
revenue roll-forward and amendment-impact reporting, migration of existing
data, a larger hidden suite, 15+ mutants, milestone/dependency/checkpoint
records, a model trial and an anti-cheat audit. Those parts are **not** in
this repository yet.

## License and provenance

- Code, tests and scripts: MIT (`LICENSE`).
- Documentation and task text: CC BY 4.0 (`LICENSE-DOCS.md`).
- Synthetic data: CC0.
- Every file here was written for this slice; no third-party source code or
  datasets are vendored. `SOURCES_AND_LICENSES.md` records the provenance and
  the domain references (public accounting concepts and the Apache Fineract
  public accounting model, used only as a reference).
