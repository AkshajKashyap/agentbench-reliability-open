"""Interrupt our local Harbor process once its Oracle has produced output."""

import argparse
from datetime import UTC, datetime
import json
from pathlib import Path
import signal
import subprocess
import sys
import time


def containers(prefix, *, main_only=False):
    command = ["docker", "ps", "--all", "--filter", f"name={prefix}", "--format", "{{.Names}}"]
    if main_only:
        command.extend(("--filter", "label=com.docker.compose.service=main"))
    return subprocess.check_output(command, text=True, timeout=10).splitlines()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("task", type=Path)
    parser.add_argument("job", help="unused name under jobs/")
    parser.add_argument("output", type=Path, help="new directory for the interrupt observations")
    args = parser.parse_args()
    if (Path("jobs") / args.job).exists() or containers(args.task.name):
        parser.error("use a fresh job name and task staging prefix")
    args.output.mkdir(parents=True)

    command = [
        str(Path(sys.executable).with_name("harbor")), "run", "--path", str(args.task),
        "--agent", "oracle", "--env", "docker", "--jobs-dir", "jobs", "--job-name", args.job,
    ]
    with (args.output / "harbor.log").open("w") as log:
        process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
        try:
            until = time.monotonic() + 90
            while time.monotonic() < until and process.poll() is None:
                active = containers(args.task.name, main_only=True)
                if len(active) == 1 and subprocess.run(
                    ["docker", "exec", active[0], "test", "-s", "/tmp/abr-output.json"],
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10,
                ).returncode == 0:
                    break
                time.sleep(0.5)
            else:
                raise RuntimeError("Oracle did not reach the controlled interrupt point")

            sent_at = datetime.now(UTC).isoformat()
            process.send_signal(signal.SIGINT)
            exit_code = process.wait(timeout=45)
        finally:
            if process.poll() is None:
                process.terminate()
                process.wait(timeout=15)

    started_cleanup = time.monotonic()
    remaining = containers(args.task.name)
    while remaining and time.monotonic() - started_cleanup < 15:
        time.sleep(0.5)
        remaining = containers(args.task.name)
    result = {
        "signal": "SIGINT",
        "sent_at_utc": sent_at,
        "agent_output_observed": True,
        "exit_code": exit_code,
        "remaining_containers": remaining,
    }
    (args.output / "interrupt.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
