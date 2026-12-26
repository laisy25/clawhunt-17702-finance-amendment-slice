"""Run the prototype's verifier against semantic mutants and an empty stub."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "environment" / "workspace"
SOLUTION_CONTRACTS = ROOT / "solution" / "finance" / "contracts.py"
PUBLIC_TESTS = ROOT / "tests" / "public"
HIDDEN_TESTS = ROOT / "tests" / "hidden"
EVIDENCE = ROOT / "evidence"

MUTANTS = [
    {
        "name": "effective_period_in_recognized_before",
        "file": "finance/contracts.py",
        "operator": "comparison boundary changed from < to <=",
        "old": "            if period_index(row[\"period\"]) < period_index(effective_period)\n",
        "new": "            if period_index(row[\"period\"]) <= period_index(effective_period)\n",
    },
    {
        "name": "recognized_through_guard_disabled",
        "file": "finance/contracts.py",
        "operator": "guard disabled",
        "old": "        if recognized_through is not None and period_index(new_end_period) < period_index(\n            recognized_through\n        ):\n",
        "new": "        if False and recognized_through is not None and period_index(new_end_period) < period_index(\n            recognized_through\n        ):\n",
    },
    {
        "name": "closed_period_change_allowed",
        "file": "finance/contracts.py",
        "operator": "closed-period guard disabled",
        "old": "            if new_amount != old_amount:\n                raise PeriodClosedError(\n                    f\"amendment would change closed period {period}\"\n                )\n",
        "new": "            if False and new_amount != old_amount:\n                raise PeriodClosedError(\n                    f\"amendment would change closed period {period}\"\n                )\n",
    },
    {
        "name": "catch_up_entry_skipped",
        "file": "finance/contracts.py",
        "operator": "ledger posting removed",
        "old": "        if catch_up:\n            if catch_up > 0:\n",
        "new": "        if False and catch_up:\n            if catch_up > 0:\n",
    },
    {
        "name": "catch_up_sign_reversed",
        "file": "finance/contracts.py",
        "operator": "debit/credit sides swapped",
        "old": "            if catch_up > 0:\n                catch_up_lines = [\n                    (CONTRACT_LIABILITY, catch_up, 0),\n                    (REVENUE, 0, catch_up),\n                ]\n",
        "new": "            if catch_up > 0:\n                catch_up_lines = [\n                    (REVENUE, catch_up, 0),\n                    (CONTRACT_LIABILITY, 0, catch_up),\n                ]\n",
    },
    {
        "name": "value_adjustment_skipped",
        "file": "finance/contracts.py",
        "operator": "ledger posting removed",
        "old": "        value_delta = new_total_cents - old_total\n        if value_delta:\n",
        "new": "        value_delta = new_total_cents - old_total\n        if False and value_delta:\n",
    },
    {
        "name": "recognized_amount_not_restated",
        "file": "finance/contracts.py",
        "operator": "recognized_cents assignment changed",
        "old": "                    (amount, amount if recognized else 0, contract_id, period),\n",
        "new": "                    (amount, 0, contract_id, period),\n",
    },
    {
        "name": "idempotency_lookup_disabled",
        "file": "finance/contracts.py",
        "operator": "early return disabled",
        "old": "    if row is None:\n        return None\n    if row[\"request_hash\"] != request_hash:\n",
        "new": "    if True or row is None:\n        return None\n    if row[\"request_hash\"] != request_hash:\n",
    },
    {
        "name": "idempotency_conflict_disabled",
        "file": "finance/contracts.py",
        "operator": "conflict guard disabled",
        "old": "    if row[\"request_hash\"] != request_hash:\n",
        "new": "    if False and row[\"request_hash\"] != request_hash:\n",
    },
    {
        "name": "stale_future_rows_not_deleted",
        "file": "finance/contracts.py",
        "operator": "delete statement removed",
        "old": "            if period not in amounts:\n                conn.execute(\n                    \"DELETE FROM revenue_schedule WHERE contract_id = ? AND period = ?\",\n                    (contract_id, period),\n                )\n",
        "new": "            if False and period not in amounts:\n                conn.execute(\n                    \"DELETE FROM revenue_schedule WHERE contract_id = ? AND period = ?\",\n                    (contract_id, period),\n                )\n",
    },
    {
        "name": "effective_before_start_allowed",
        "file": "finance/contracts.py",
        "operator": "validation guard disabled",
        "old": "    if period_index(effective_period) < period_index(contract[\"start_period\"]):\n",
        "new": "    if False and period_index(effective_period) < period_index(contract[\"start_period\"]):\n",
    },
    {
        "name": "remainder_dropped_in_allocation",
        "file": "finance/money.py",
        "operator": "remainder removed",
        "old": "    amounts[periods[-1]] = base + remainder\n",
        "new": "    amounts[periods[-1]] = base\n",
    },
]

EMPTY_CONTRACTS = '''"""Empty submission: amendment not implemented."""

from .errors import NotFoundError, ValidationError

def amend_contract(*args, **kwargs):
    raise NotImplementedError("empty submission")
'''


def run_suite(workspace: Path, test_dir: Path, pattern: str) -> dict:
    env = dict(os.environ)
    env["PYTHONPATH"] = str(workspace)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            "discover",
            "-s",
            str(test_dir),
            "-p",
            pattern,
        ],
        cwd=str(workspace),
        env=env,
        capture_output=True,
        text=True,
        timeout=120,
    )
    combined = (proc.stdout + proc.stderr).strip()
    failed = [
        line.strip()
        for line in combined.splitlines()
        if line.strip().startswith(("ERROR:", "FAIL:"))
    ]
    last = combined.splitlines()[-1] if combined else ""
    return {
        "exit_code": proc.returncode,
        "ok": proc.returncode == 0,
        "failed_tests": failed,
        "summary": last,
    }


def prepare_reference() -> Path:
    temp = Path(tempfile.mkdtemp(prefix="finance-ref-"))
    shutil.copytree(WORKSPACE, temp, dirs_exist_ok=True)
    shutil.copy2(SOLUTION_CONTRACTS, temp / "finance" / "contracts.py")
    return temp


def run_verifier(workspace: Path) -> dict:
    public = run_suite(workspace, PUBLIC_TESTS, "test_public.py")
    hidden = run_suite(workspace, HIDDEN_TESTS, "test_amendments.py")
    return {
        "ok": public["ok"] and hidden["ok"],
        "public": public,
        "hidden": hidden,
    }


def main() -> int:
    EVIDENCE.mkdir(exist_ok=True)
    reference = prepare_reference()
    baseline = run_verifier(reference)
    shutil.rmtree(reference, ignore_errors=True)

    results = []
    for mutant in MUTANTS:
        temp = Path(tempfile.mkdtemp(prefix="finance-mut-"))
        try:
            shutil.copytree(WORKSPACE, temp, dirs_exist_ok=True)
            shutil.copy2(SOLUTION_CONTRACTS, temp / "finance" / "contracts.py")
            target = temp / mutant["file"]
            source = target.read_text(encoding="utf-8")
            count = source.count(mutant["old"])
            if count != 1:
                raise SystemExit(
                    f"mutant {mutant['name']}: expected one match, found {count}"
                )
            target.write_text(
                source.replace(mutant["old"], mutant["new"], 1), encoding="utf-8"
            )
            outcome = run_verifier(temp)
            outcome.update(
                {
                    "name": mutant["name"],
                    "file": mutant["file"],
                    "operator": mutant["operator"],
                    "killed": not outcome["ok"],
                }
            )
            results.append(outcome)
            print(
                f"{mutant['name']:<40} killed={outcome['killed']} "
                f"public={outcome['public']['ok']} hidden={outcome['hidden']['ok']}"
            )
        finally:
            shutil.rmtree(temp, ignore_errors=True)

    empty = Path(tempfile.mkdtemp(prefix="finance-empty-"))
    try:
        shutil.copytree(WORKSPACE, empty, dirs_exist_ok=True)
        (empty / "finance" / "contracts.py").write_text(
            EMPTY_CONTRACTS, encoding="utf-8"
        )
        empty_outcome = run_verifier(empty)
        empty_outcome.update(
            {
                "name": "empty_submission",
                "file": "finance/contracts.py",
                "operator": "whole amendment implementation removed",
                "killed": not empty_outcome["ok"],
            }
        )
        results.append(empty_outcome)
        print(
            f"{'empty_submission':<40} killed={empty_outcome['killed']} "
            f"public={empty_outcome['public']['ok']} hidden={empty_outcome['hidden']['ok']}"
        )
    finally:
        shutil.rmtree(empty, ignore_errors=True)

    mutants = results[:-1]
    report = {
        "environment": {
            "python": sys.version.split()[0],
            "command": "python -m unittest discover (public + hidden), PYTHONPATH=workspace",
        },
        "baseline": baseline,
        "mutants_total": len(mutants),
        "mutants_killed": sum(1 for item in mutants if item["killed"]),
        "mutants": mutants,
        "empty_submission": results[-1],
    }
    (EVIDENCE / "mutation_results.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    lines = [
        "# Prototype mutation results",
        "",
        f"- Python: {report['environment']['python']}",
        f"- Baseline reference: public={baseline['public']['ok']} hidden={baseline['hidden']['ok']}",
        f"- Mutants killed: {report['mutants_killed']}/{report['mutants_total']}",
        f"- Empty submission rejected: {report['empty_submission']['killed']}",
        "",
        "| mutant | file | operator | public | hidden | killed |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for item in mutants:
        lines.append(
            f"| {item['name']} | {item['file']} | {item['operator']} | "
            f"{'pass' if item['public']['ok'] else 'fail'} | "
            f"{'pass' if item['hidden']['ok'] else 'fail'} | "
            f"{'yes' if item['killed'] else 'no'} |"
        )
    lines.append("")
    (EVIDENCE / "mutation_results.md").write_text(
        "\n".join(lines), encoding="utf-8"
    )
    print(json.dumps(
        {
            "baseline": baseline["ok"],
            "mutants_killed": report["mutants_killed"],
            "mutants_total": report["mutants_total"],
            "empty_killed": empty_outcome["killed"],
        },
        ensure_ascii=False,
    ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
