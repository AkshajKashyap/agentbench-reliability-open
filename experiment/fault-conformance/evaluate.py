"""Score stage and exact-cause attribution separately from reward validity."""

import argparse
from datetime import datetime
import json
from pathlib import Path
from statistics import median

from agentbench_readiness.assessment import read_assessment


CASES = Path(__file__).with_name("cases.json")


def seconds(start, end):
    return (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()


def attribution_counts(rows, field):
    expected = f"expected_{field}"
    correct = sum(row[field] == row[expected] for row in rows)
    unknown = sum(row[field] in (None, "unknown") for row in rows)
    return {"correct": correct, "incorrect": len(rows) - correct - unknown, "unknown": unknown}


def score(job_dir, labels, *, upstream, excluded):
    job = json.loads((job_dir / "result.json").read_text())
    if job["finished_at"] is None:
        raise ValueError(f"unfinished job: {job_dir}")
    rows = {}
    for path in sorted(job_dir.glob("*/result.json")):
        row = read_assessment(path.parent, upstream=upstream)
        matches = [case for case in labels if row["task"].endswith("-" + case)]
        if len(matches) != 1 or matches[0] in rows:
            raise ValueError(f"ambiguous or duplicate case for {row['task']}")
        label = labels[matches[0]]
        raw = json.loads(path.read_text())
        row["expected_stage"] = label["stage"]
        row["scored"] = label["id"] not in excluded
        row["expected_cause"] = label["cause"]
        row["detectable_before_agent"] = label["detectable"]
        row["expected_workload_entered"] = label["enters"]
        row["workload_entered"] = (path.parent / "artifacts/tmp/abr-fault-entered").is_file()
        row["expected_valid_score"] = label["score"]
        score_map = row["evaluation"]["scores"] or {}
        row["valid_score"] = score_map.get("reward") if row["evaluation"]["valid"] else None
        row["trial"] = path.parent.name
        row["pre_agent_sec"] = None
        if raw.get("agent_execution") and raw.get("environment_setup"):
            row["pre_agent_sec"] = seconds(
                raw["environment_setup"]["finished_at"], raw["agent_execution"]["started_at"]
            )
        rows[label["id"]] = row
    if set(rows) != set(labels):
        raise ValueError(f"missing cases for {job_dir}: {sorted(set(labels) - set(rows))}")

    scored = [row for row in rows.values() if row["scored"]]
    faults = [row for row in scored if row["expected_stage"] != "healthy"]
    healthy = [row for row in scored if row["expected_stage"] == "healthy"]
    durations = [row["readiness"]["elapsed_sec"] for row in scored if row["readiness"]]
    return {
        "job": job_dir.name,
        "wall_sec": seconds(job["started_at"], job["finished_at"]),
        "stage": attribution_counts(faults, "stage"),
        "cause": attribution_counts(faults, "cause"),
        "healthy_false_rejections": sum(not row["agent_dispatch_attempted"] for row in healthy),
        "healthy_cases": len(healthy),
        "invalid_outcome_mismatches": sum(
            row["evaluation"]["valid"] != (row["expected_valid_score"] is not None)
            for row in scored
        ),
        "incorrect_valid_scores": sum(
            row["evaluation"]["valid"] and row["expected_valid_score"] is not None
            and row["valid_score"] != row["expected_valid_score"] for row in scored
        ),
        "entry_marker_mismatches": sum(
            row["workload_entered"] != row["expected_workload_entered"] for row in scored
        ),
        "readiness_latency_sec": (
            {"n": len(durations), "median": median(durations), "max": max(durations)}
            if durations else None
        ),
        "cases": rows,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--split", choices=("development", "held-out", "follow-up"), required=True)
    parser.add_argument("--exclude", action="append", default=[], help="retain but do not score an invalid fixture")
    args = parser.parse_args()
    labels = {case["id"]: case for case in json.loads(CASES.read_text()) if case["split"] == args.split}
    excluded = set(args.exclude)
    if excluded - labels.keys():
        parser.error("excluded cases must be in the requested split")
    baseline = score(args.baseline, labels, upstream=True, excluded=excluded)
    candidate = score(args.candidate, labels, upstream=False, excluded=excluded)
    prevented = [
        case for case, row in candidate["cases"].items()
        if row["scored"] and labels[case]["stage"] == "readiness" and row["readiness"]
        and row["readiness"]["status"] == "rejected"
        and baseline["cases"][case]["agent_dispatch_attempted"]
        and not row["agent_dispatch_attempted"]
    ]
    print(json.dumps({"split": args.split, "excluded": sorted(excluded),
                      "baseline": baseline, "candidate": candidate,
                      "prevented_failed_dispatches": sorted(prevented)}, indent=2))


if __name__ == "__main__":
    main()
