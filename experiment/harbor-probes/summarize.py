"""Summarize Harbor probe results without copying raw logs into Git."""

import argparse
from datetime import datetime
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
from statistics import median


def read(path):
    return json.loads(path.read_text())


def duration(timing):
    return (
        datetime.fromisoformat(timing["finished_at"])
        - datetime.fromisoformat(timing["started_at"])
    ).total_seconds()


def summarize(path):
    job = read(path / "result.json")
    config = read(path / "config.json")
    trial_rows = []
    intervals = []
    workloads = []
    timings = {phase: [] for phase in ("environment_setup", "agent_execution", "verifier")}
    for result in sorted(path.glob("*/result.json")):
        trial = read(result)
        artifact = result.parent / "artifacts" / "tmp" / "abr-output.json"
        checks = result.parent / "verifier" / "checks.json"
        artifact_matches = None
        if artifact.exists() and checks.exists():
            artifact_matches = sha256(artifact.read_bytes()).hexdigest() == read(checks)["artifact_sha256"]
        if artifact.exists():
            record = read(artifact)
            intervals.append((record["started_ns"], record["finished_ns"]))
            if record["workload"] is not None:
                workloads.append(record["workload"])
        exception = trial["exception_info"]
        trial_rows.append({
            "task": trial["task_name"],
            "exception": exception["exception_type"] if exception else None,
            "reward_valid": trial["reward_valid"],
            "rewards": (trial["verifier_result"] or {}).get("rewards"),
            "artifact_matches": artifact_matches,
        })
        for phase, values in timings.items():
            span = trial[phase]
            if span and span["started_at"] and span["finished_at"]:
                values.append(duration(span))

    valid = sum(row["reward_valid"] for row in trial_rows)
    wall = duration(job) if job["finished_at"] else None
    overlaps = [
        max(0, min(first[1], second[1]) - max(first[0], second[0]))
        for first, second in combinations(intervals, 2)
    ]
    summary = {
        "job": path.name,
        "trials_planned": job["n_total_trials"],
        "trials_recorded": len(trial_rows),
        "concurrency": config["n_concurrent_trials"],
        "wall_sec": round(wall, 3) if wall is not None else None,
        "valid_rewards": valid,
        "exceptions": sum(row["exception"] is not None for row in trial_rows),
        "cancelled": job["stats"]["n_cancelled_trials"],
        "retries": job["stats"]["n_retries"],
        "valid_trials_per_min": round(60 * valid / wall, 3) if wall else None,
        "overlapping_agent_pairs": sum(overlap > 0 for overlap in overlaps),
        "max_agent_overlap_sec": round(max(overlaps, default=0) / 1e9, 3),
        "phase_median_sec": {
            phase: round(median(values), 3) for phase, values in timings.items() if values
        },
        "trials": trial_rows,
    }
    if workloads:
        summary["workload"] = {
            "median_cpu_sec": round(median(row["cpu_sec"] for row in workloads), 3),
            "median_wall_sec": round(median(row["wall_sec"] for row in workloads), 3),
            "max_process_rss_kib": max(row["peak_rss_kib"] for row in workloads),
        }
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("jobs", type=Path, nargs="+")
    args = parser.parse_args()
    print(json.dumps([summarize(path) for path in args.jobs], indent=2))
