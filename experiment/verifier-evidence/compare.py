"""Check that the verifier execution patch changes evidence, not grading."""

import argparse
import json
from pathlib import Path

from agentbench_readiness.assessment import read_assessment


# The fixture or its unchanged verifier shell determines these expectations.
EXPECTED = {
    "ok": ("returned", 0, 1),
    "ok-shared": ("returned", 0, 1),
    "valid-zero": ("returned", 0, 0),
    "verifier-exit": ("returned", 9, None),
    "missing-reward": ("returned", 0, None),
    "malformed-reward": ("returned", 0, None),
    "verifier-timeout": ("interrupted", None, None),
    "verifier-exit-after-reward": ("returned", 9, 1),
    "verifier-bootstrap-error": (None, None, None),
    "agent-crash": ("returned", 0, 1),
    "missing-command": ("returned", 1, None),
}


def read_job(path):
    job = json.loads((path / "result.json").read_text())
    if not job["finished_at"] or job["stats"]["n_retries"] != 0:
        raise ValueError(f"expected a finished job without retries: {path}")
    trials = {}
    for result in sorted(path.glob("*/result.json")):
        trial = json.loads(result.read_text())
        matches = [case for case in EXPECTED if trial["task_name"].endswith("-" + case)]
        if len(matches) != 1 or matches[0] in trials:
            raise ValueError(f"unexpected or duplicate case: {result}")
        trials[matches[0]] = (trial, result.parent)
    if trials.keys() != EXPECTED.keys():
        raise ValueError(f"missing cases in {path}: {EXPECTED.keys() - trials.keys()}")
    return trials


def observed_policy(trial, path):
    agent_status = path / "agent" / "exit-code.txt"
    return {
        "task_checksum": trial["task_checksum"],
        "agent_dispatched": bool(trial["agent_execution"]),
        "agent_return_code": int(agent_status.read_text()) if agent_status.is_file() else None,
        "verifier_started": bool(trial["verifier"]),
        "verifier_mode": trial["verifier_environment_mode"],
        "primary_exception": (trial["exception_info"] or {}).get("exception_type"),
        "reward_valid": trial["reward_valid"],
        "rewards": (trial["verifier_result"] or {}).get("rewards"),
    }


def compare(baseline, patched):
    before = read_job(baseline)
    after = read_job(patched)
    rows = {}
    for case, (expected_state, expected_code, expected_score) in EXPECTED.items():
        stock, stock_path = before[case]
        trial, path = after[case]
        policy = observed_policy(trial, path)
        if policy != observed_policy(stock, stock_path):
            raise ValueError(f"grading or dispatch changed for {case}: {policy}")
        valid_score = (policy["rewards"] or {}).get("reward") if policy["reward_valid"] else None
        execution = trial.get("verifier_execution") or {}
        if stock.get("verifier_execution") is not None:
            raise ValueError(f"stock run already contains verifier execution evidence for {case}")
        actual = (execution.get("state"), execution.get("return_code"), valid_score)
        if actual != (expected_state, expected_code, expected_score):
            raise ValueError(f"unexpected execution or reward tuple for {case}: {actual}")
        assessment = read_assessment(path)
        rows[case] = {
            "stock_trial": stock_path.name,
            "patched_trial": path.name,
            "unchanged": policy,
            "verifier_execution": execution or None,
            "stock_attribution": read_assessment(stock_path)["stage"],
            "patched_attribution": assessment["stage"],
            "patched_verification": assessment["verification"],
        }
    return rows


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("patched", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(args.baseline, args.patched), indent=2))
