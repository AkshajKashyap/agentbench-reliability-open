import json
import os
from pathlib import Path
import resource
import signal
import time


case = json.loads(Path("case.json").read_text())
started_ns = time.time_ns()
scratch = Path("/tmp/abr-agent-canary")
with scratch.open("x") as canary:
    canary.write(case["name"])

if case["mode"] == "performance":
    start = time.monotonic()
    cpu = time.process_time()
    checksum = sum((index * index) % 97 for index in range(12_000_000))
    workload = {
        "checksum": checksum,
        "wall_sec": time.monotonic() - start,
        "cpu_sec": time.process_time() - cpu,
        "peak_rss_kib": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,
    }
else:
    workload = None
if case["mode"] == "isolation":
    time.sleep(3)

result = {
    **case,
    "started_ns": started_ns,
    "finished_ns": time.time_ns(),
    "kept_own_scratch": scratch.read_text() == case["name"],
    "agent_env_ok": os.getenv("ABR_AGENT_CANARY") == "declared-agent-only",
    "host_env_absent": "ABR_HOST_CANARY" not in os.environ,
    "host_file_absent": not Path("/tmp/abr-lifecycle-host-canary").exists(),
    "workload": workload,
}
output = Path("/tmp/abr-output.json")
temporary = output.with_suffix(".tmp")
temporary.write_text(json.dumps(result) + "\n")
temporary.replace(output)

if case["mode"] == "crash":
    os.kill(os.getpid(), signal.SIGTERM)
if case["mode"] in ("agent-timeout", "interrupt"):
    time.sleep(60)
