"""Stage disposable single-fault tasks. Labels stay outside the sandboxes."""

import argparse
import json
from pathlib import Path


CASES = Path(__file__).with_name("cases.json")
IMAGE = "python:3.13.11-slim-bookworm@sha256:20080e807bfc404f8450b185cf0fc95d553462673598549613735f70a5b4d5d0"
ENTERED = "/tmp/abr-fault-entered"
OUTPUT = "/tmp/abr-fault-output"


def script(folder, name, contents):
    folder.mkdir()
    entry = folder / name
    entry.write_text(contents)
    entry.chmod(0o755)


def stage_task(task, fault, native=False):
    task.mkdir()
    (task / "instruction.md").write_text("Produce the synthetic workload output.\n")
    cwd = {"missing-cwd": "/abr-directory-does-not-exist", "file-cwd": "/etc/passwd",
           "denied-cwd": "/root"}.get(fault, "/")
    user = {"invalid-user": "abr-no-such-user", "denied-cwd": "65534"}.get(fault)
    image = "invalid image reference" if fault == "invalid-image" else IMAGE
    toml = [
        'schema_version = "1.4"',
        f'artifacts = ["{ENTERED}", "{OUTPUT}"]',
        "",
        "[environment]",
        f'workdir = "{cwd}"',
        'network_mode = "no-network"',
        "cpus = 1",
        "memory_mb = 512",
    ]
    if fault == "startup-entrypoint":
        environment = task / "environment"
        environment.mkdir()
        (environment / "Dockerfile").write_text(
            f'FROM {IMAGE}\nENTRYPOINT ["/abr-missing-container-entrypoint"]\n'
        )
    else:
        toml.append(f'docker_image = "{image}"')
    if native:
        toml.extend(("", "[environment.healthcheck]", 'command = "true"', "timeout_sec = 5.0", "retries = 1"))
    toml.extend(("", "[agent]", f'timeout_sec = {3 if fault == "agent-timeout" else 60}.0'))
    if user is not None:
        toml.append(f'user = "{user}"')
    mode = "shared" if fault == "ok-shared" else "separate"
    toml.extend(("", "[verifier]", f'environment_mode = "{mode}"',
                 f'timeout_sec = {3 if fault == "verifier-timeout" else 60}.0'))
    (task / "task.toml").write_text("\n".join(toml) + "\n")

    interpreter = "/abr-missing-interpreter" if fault == "invalid-interpreter" else "/bin/bash"
    agent = f"#!{interpreter}\nset -eu\nprintf entered > {ENTERED}\n"
    if fault == "missing-command":
        agent += "exec /abr-missing-workload-command\n"
    elif fault == "denied-command":
        agent += """umask 077
printf '#!/bin/sh\\nexit 0\\n' > /tmp/abr-nonexecutable
exec /tmp/abr-nonexecutable
"""
    else:
        agent += f"printf complete > {OUTPUT}\n"
        agent += {"agent-crash": 'kill -TERM "$$"\n', "agent-timeout": "sleep 30\n"}.get(fault, "")
    script(task / "solution", "solve.sh", agent)

    verifier = f"#!/bin/bash\nset -eu\ntest \"$(cat {OUTPUT})\" = complete\n"
    verifier += {
        "valid-zero": "echo 0 > /logs/verifier/reward.txt\n",
        "verifier-exit": "exit 9\n",
        "verifier-exit-after-reward": "echo 1 > /logs/verifier/reward.txt\nexit 9\n",
        "verifier-timeout": "sleep 30\n",
        "missing-reward": "exit 0\n",
        "malformed-reward": "echo invalid > /logs/verifier/reward.json\n",
    }.get(fault, "echo 1 > /logs/verifier/reward.txt\n")
    script(task / "tests", "test.sh", verifier)
    if fault == "verifier-bootstrap-error":
        (task / "tests" / "Dockerfile").write_text(
            f'FROM {IMAGE}\nENTRYPOINT ["/abr-missing-verifier-entrypoint"]\n'
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--split", choices=("development", "held-out", "follow-up", "verifier-evidence"))
    cases = json.loads(CASES.read_text())
    parser.add_argument("--case", choices=[case["id"] for case in cases], action="append")
    parser.add_argument("--native-healthcheck", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True)
    for case in cases:
        if (args.split is None or args.split == case["split"]) and (
            args.case is None or case["id"] in args.case
        ):
            stage_task(args.output / f"{args.output.name}-{case['id']}", case["id"], args.native_healthcheck)


if __name__ == "__main__":
    main()
