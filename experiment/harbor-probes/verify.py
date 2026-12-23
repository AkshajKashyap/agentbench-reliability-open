from hashlib import sha256
import json
import os
from pathlib import Path
import time


case = json.loads(Path("case.json").read_text())
if case["mode"] == "verifier-exit":
    raise SystemExit(9)
if case["mode"] == "verifier-timeout":
    time.sleep(60)

artifact = Path("/tmp/abr-output.json")
payload = artifact.read_bytes()
record = json.loads(payload)
checks = {
    "identity": record["name"] == case["name"] and record["mode"] == case["mode"],
    "agent_scratch_owned": record["kept_own_scratch"],
    "agent_env_declared": record["agent_env_ok"],
    "agent_host_env_absent": record["host_env_absent"],
    "agent_host_file_absent": record["host_file_absent"],
    "verifier_agent_scratch_absent": not Path("/tmp/abr-agent-canary").exists(),
    "verifier_agent_env_absent": "ABR_AGENT_CANARY" not in os.environ,
    "verifier_host_env_absent": "ABR_HOST_CANARY" not in os.environ,
    "verifier_host_file_absent": not Path("/tmp/abr-lifecycle-host-canary").exists(),
}
if case["mode"] == "performance":
    cycles, remainder = divmod(12_000_000, 97)
    squares = [(index * index) % 97 for index in range(97)]
    checks["checksum"] = record["workload"]["checksum"] == cycles * sum(squares) + sum(squares[:remainder])

logs = Path("/logs/verifier")
logs.joinpath("checks.json").write_text(
    json.dumps({"artifact_sha256": sha256(payload).hexdigest(), "checks": checks}, indent=2) + "\n"
)
logs.joinpath("reward.txt").write_text(f"{int(all(checks.values()))}\n")
