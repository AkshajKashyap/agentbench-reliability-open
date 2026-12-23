"""Create disposable Harbor tasks for the runtime experiments."""

import argparse
import json
from pathlib import Path
import shutil


HERE = Path(__file__).resolve().parent
IMAGE = "python:3.13.11-slim-bookworm@sha256:20080e807bfc404f8450b185cf0fc95d553462673598549613735f70a5b4d5d0"


def stage_task(path, mode):
    path.mkdir()
    (path / "instruction.md").write_text("Produce the synthetic workload's completion record.\n")
    case = {"name": path.name, "mode": mode}
    # The same prebuilt image and network policy apply to all variants.
    (path / "task.toml").write_text(
        f"""schema_version = "1.4"
artifacts = ["/tmp/abr-output.json"]

[environment]
docker_image = "{IMAGE}"
workdir = "/"
network_mode = "no-network"
cpus = 1
memory_mb = 512

[agent]
timeout_sec = {6 if mode == "agent-timeout" else 90}.0

[solution.env]
ABR_AGENT_CANARY = "declared-agent-only"

[verifier]
environment_mode = "separate"
timeout_sec = {6 if mode == "verifier-timeout" else 90}.0
"""
    )
    for directory, filename in (("solution", "solve.sh"), ("tests", "test.sh")):
        target = path / directory
        target.mkdir()
        shutil.copyfile(HERE / ("produce.py" if directory == "solution" else "verify.py"), target / "probe.py")
        (target / "case.json").write_text(json.dumps(case) + "\n")
        entrypoint = target / filename
        entrypoint.write_text(
            '#!/bin/bash\nset -eu\ncd "$(dirname "$0")"\nexec python3 probe.py\n'
        )
        entrypoint.chmod(0o755)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("lifecycle", "interrupt", "performance"))
    parser.add_argument("output", type=Path)
    parser.add_argument("--count", type=int, default=8, help="performance trials")
    args = parser.parse_args()
    if args.mode == "performance" and args.count < 1:
        parser.error("--count must be positive for performance trials")
    args.output.mkdir(parents=True)
    if args.mode == "performance":
        cases = [(f"perf-{index:02}", "performance") for index in range(args.count)]
    elif args.mode == "interrupt":
        cases = [("interrupt", "interrupt")]
    else:
        cases = [
            ("isolation-a", "isolation"),
            ("isolation-b", "isolation"),
            ("agent-timeout", "agent-timeout"),
            ("agent-crash", "crash"),
            ("verifier-timeout", "verifier-timeout"),
            ("verifier-exit", "verifier-exit"),
        ]
    for name, mode in cases:
        stage_task(args.output / f"{args.output.name}-{name}", mode)


if __name__ == "__main__":
    main()
