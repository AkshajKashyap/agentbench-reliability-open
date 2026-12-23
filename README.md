# AgentBench Reliability

AgentBench Reliability measures how evaluation infrastructure fails and whether
the recorded evidence lets an engineer tell why. It uses Harbor and Docker
to isolate one fault at a time, then compares the reported lifecycle stage,
verifier result, and reward validity with the fixture's intended behavior.
The experiments use synthetic workloads and Harbor's deterministic Oracle.

## What this project demonstrates

| Contribution | Verified result |
| --- | --- |
| **Docker launch readiness and fault conformance** | An opt-in Harbor adapter checks the actual configured working directory and user before agent dispatch. Across 13 confirmed synthetic faults, correct stage attribution improved from 9 to 11, wrong stages fell from 4 to 0, and 2 remained unknown. The adapter prevented 3 failed dispatches. Healthy controls rejected were 0 of 2. [Benchmark and methods](docs/harbor-readiness.md) |
| **Verifier command evidence** | A local Harbor patch distinguished exit 9 from exit 0 when neither verifier produced a reward. Stock Harbor recorded the same missing-reward exception for both. The final four-trial shared-verifier reproduction preserved the same reward validity and exception behavior. An earlier overlay preserved rewards, validity, and primary exception types across 11 paired cases. [Patch and validation](docs/harbor-verifier-evidence.md) |
| **Container lifecycle and throughput probes** | A controlled crash, timeout, and CLI interruption showed why an artifact score and execution health need separate fields. Eight trials each at concurrency 1, 2, and 4 completed with valid passing rewards. On the tested WSL2 and Docker Desktop host, job wall time fell from 169.66 s to 65.91 s between concurrency 1 and 4. [Runtime study](docs/harbor-runtime-study.md) |

The readiness adapter, benchmark, and analysis tools are implemented in this
repository. The verifier evidence patch was validated locally and accompanies
[Harbor RFC #4996](https://github.com/harbor-framework/harbor/pull/4996),
which is awaiting maintainer review. The RFC proposes a Harbor result-schema
addition. The local patch runs as a disposable overlay of Harbor 0.31.0.

The counts describe scripted faults on one tested setup. They do not estimate
production failure rates or establish hostile-code containment. A backend
return code describes the command invocation. Script entry and cleanup require
separate evidence.

## Reproduce a readiness failure

From the repository root, use a Linux Docker daemon with Compose, Python
3.12, and uv. The first run may pull a digest-pinned image. Use fresh staging
paths and job names when repeating the example.

```bash
uv venv --python 3.12 .harbor-venv
uv pip install --python .harbor-venv/bin/python harbor==0.31.0
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True

.harbor-venv/bin/python experiment/fault-conformance/stage.py runs/readiness-demo \
  --case ok --case missing-cwd
.harbor-venv/bin/harbor run --path runs/readiness-demo --agent oracle \
  --env docker --jobs-dir jobs --job-name readiness-stock
PYTHONPATH="$PWD" .harbor-venv/bin/harbor run --path runs/readiness-demo --agent oracle \
  --env agentbench_readiness.docker:ReadinessDocker \
  --jobs-dir jobs --job-name readiness-adapter
.harbor-venv/bin/python -m agentbench_readiness jobs/readiness-adapter
```

Inspect each trial's `result.json` for the upstream exception and reward fields.
The adapter writes a separate `readiness.json` with diagnostic evidence. The
healthy control should score 1. The missing-directory case should be rejected
before agent dispatch and receive no valid reward.

- [Full readiness matrix and scoring commands](docs/harbor-readiness.md#reproduction)
- [Verifier exit comparison and reproduction](docs/harbor-verifier-evidence.md#shared-linux-reproduction)
- [Lifecycle, isolation and throughput commands](docs/harbor-runtime-study.md#reproduction)
- [Transaction ledger verifier and mutation example](docs/milestone-01.md#reproduce-the-ledger-baseline)

[Compact release results](docs/results.md) records the denominators, outcomes,
and limits of the saved experiments.

## Licensing

The patches under `upstream/` modify Harbor source and tests. They retain
Harbor's [Apache-2.0 license](upstream/LICENSE) and [attribution](upstream/NOTICE).
Original AgentBench Reliability files are licensed under [Apache-2.0](LICENSE).
