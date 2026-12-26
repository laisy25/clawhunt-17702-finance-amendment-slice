# Sources, authorship, licenses and traceability

## 1. Summary

This repository is a **bid-stage vertical slice**, not a final order
deliverable and not a claim of platform acceptance. All Python code, tests,
task text, fixtures and evidence were written for this slice. No third-party
source code, benchmark, dataset, image, font or document is vendored.

- **Authorship:** the task, starter, reference solution, tests, verifier and
  mutation harness were authored for this slice with AI assistance; the
  responsible project lead is `laisy25`. No human senior-engineer title, real
  customer engagement or vendor affiliation is claimed.
- **Data:** synthetic only. Contract IDs, prices, periods and journal amounts
  are hand-written test fixtures. There is no production data, personal data,
  credential, secret, customer name or real financial record.
- **Runtime:** Python 3.12 standard library only, SQLite. The container runs
  with network mode `none` and the verifier checks that `/sys/class/net`
  contains only `lo`.

## 2. Provenance table

| Component | Source | License |
| --- | --- | --- |
| Task statement (`instruction.md`) | Original; written for this slice | CC BY 4.0 |
| Starter package (`environment/workspace/finance/**`, `tests/test_public.py`) | Original; written for this slice | MIT |
| Reference solution (`solution/finance/contracts.py`, `solution/solve.sh`) | Original; written for this slice after the task statement | MIT |
| Hidden suite (`tests/hidden/test_amendments.py`) and verifier (`tests/run_verifier.py`, `tests/test.sh`) | Original; written for this slice | MIT |
| Mutation harness and results (`scripts/`, `evidence/mutation_results.*`) | Original; generated on this machine | MIT / CC BY 4.0 |
| Dockerfile and compose file | Original; base image is `python:3.12-slim-bookworm` pinned by digest | MIT for the files; base image carries its own upstream licenses |
| README and docs | Original | CC BY 4.0 |

## 3. Domain references (not copied)

The accounting rules are a **simplified original specification** for a
synthetic middle-platform exercise. They are informed by publicly documented
concepts:

- Revenue-recognition concepts associated with IFRS 15 / 企业会计准则第14号——
  收入: contract modification, reallocation of the remaining transaction price
  and cumulative catch-up. No standard text is reproduced.
- The Apache Fineract public accounting model
  (https://github.com/apache/fineract, Apache-2.0, commit
  `c9fdd9e5541d499a4350437adb8ba1df03e1b7a4`) — used only as a reference for
  double-entry journals, period close and trial-balance reconciliation. No
  Fineract source code, schema or text is included.

If a later delivery uses any Fineract code directly, it will carry the
Apache-2.0 license, NOTICE and file-level attribution. This slice does not.

## 4. What was actually run

On 2026-12-27 (Asia/Shanghai), with Python 3.14.0 on the host and the pinned
container image under Harbor 0.31.0:

- `harbor run -p . -a oracle` → reward 1.0, 18/18 tests, 0 errors, 0 skipped;
  verifier network interfaces `['lo']`.
- `harbor run -p . -a nop` → reward 0.0, 6 public tests pass, 12 hidden
  amendment tests error with `NotImplementedError`.
- `python scripts/run_mutations.py` → 12/12 single-defect mutants killed;
  the empty submission is rejected.
- Local `python -m unittest` runs of the public suite on the untouched starter
  (6 passed) and of the public + hidden suites on the reference (18 passed).

Raw sanitized verifier logs and job-level result JSON are in `evidence/`.
The raw Harbor job directories (container IDs, host paths) are not included.

## 5. Limits, stated plainly

- This slice covers contract amendments for a **single performance
  obligation**. It has no billing/invoice/credit-note module, no approval
  workflow, no multi-performance-obligation allocation, no migration from an
  older schema, no model trial, no 15+ mutant campaign, and no milestone /
  dependency-graph / checkpoint package.
- Those are planned for the final delivery and are **not** present here.
- The slice is not a substitute for a real enterprise codebase. The final
  proposal states the clean-room provenance explicitly and does not claim that
  this slice is a real customer system.
