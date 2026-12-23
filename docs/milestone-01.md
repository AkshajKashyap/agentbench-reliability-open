# Milestone 01 · Environment qualification and verifier baseline

## Environment

Observed December 22, 2026, with the checkout on the WSL Linux filesystem.

| Component | Observation |
| --- | --- |
| WSL | Ubuntu 24.04.3 LTS on x86-64, kernel `6.18.33.2-microsoft-standard-WSL2`, cgroup v2 |
| Resources | 12 visible CPUs, 15 GiB RAM, 4 GiB swap, and 769 GiB free on the checkout filesystem |
| Python | Conda Python 3.13.11 for host verification, Ubuntu Python 3.12.3 for the Harbor CLI, and Python 3.13.11 inside the evaluation image |
| Tooling | uv 0.12.9, Harbor 0.31.0, pytest 9.1.1, Hypothesis 6.131.0 |
| Docker | Client and Docker Desktop engine 29.7.2, Compose v5.3.1. The managed shell received permission denied on the daemon socket. Approved runs reached the daemon and ran Harbor trials. |
| Bubblewrap | Ubuntu package `0.9.0-1ubuntu0.3`. The filesystem and PID smoke test passed in the managed shell. With `--unshare-all`, its loopback setup returned `NETLINK_ROUTE` operation not permitted. The same full smoke test passed outside the managed shell and showed only `lo` in the network namespace. |
| Namespaces | `unshare` created a user namespace as the unprivileged user and created user, mount, PID, and network namespaces together. This checks a narrower operation than Bubblewrap's network setup. |
| Downloads | Direct PyPI DNS failed in the managed shell. Approved setup installed the public packages into project-local environments and resolved the public Python image manifest. |

Docker documents its WSL 2 backend and integration with individual Linux
distributions. The daemon results above come from the WSL Linux shell.
[Docker Desktop WSL 2 documentation](https://docs.docker.com/desktop/features/wsl/)

Qualification commands from the WSL Linux shell follow. The Docker server
query and full Bubblewrap smoke test require the access described above.

```bash
uname -a
cat /etc/os-release
nproc
free -h
df -h .
stat -fc %T /sys/fs/cgroup
python3 --version
/usr/bin/python3 --version
uv --version
docker context show
docker version
docker compose version
docker info --format 'server={{.ServerVersion}} os={{.OperatingSystem}} arch={{.Architecture}} cpus={{.NCPU}} memory={{.MemTotal}}'
bwrap --version
dpkg-query -W bubblewrap
unshare --user --map-root-user --mount --pid --net --fork sh -c \
  'for ns in user mnt pid net; do readlink /proc/self/ns/$ns; done'
bwrap --unshare-all --die-with-parent --ro-bind /usr /usr \
  --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --proc /proc --dev /dev --tmpfs /tmp /bin/sh -ec \
  'test ! -e /home; test -w /tmp; for ns in user mnt pid net; do readlink /proc/self/ns/$ns; done; cat /proc/net/dev'
```

For the managed-shell Bubblewrap filesystem probe, replace `--unshare-all`
with `--unshare-user --unshare-pid --unshare-ipc --unshare-uts` and inspect the
user, mount, and PID namespaces.

## Harbor capabilities and architecture

| Capability | Upstream support and use here |
| --- | --- |
| Isolation | Harbor delegates execution and file transfer to its environments. The Docker provider builds from the task Dockerfile. A separate verifier starts from a fresh copy of the same environment definition and receives declared artifacts. This task requests Harbor's runtime `no-network` policy. [Environments](https://docs.harborframework.com/tasks/environment), [verifier](https://docs.harborframework.com/tasks/verifier), [network policies](https://docs.harborframework.com/tasks/network-policies) |
| Verification | Harbor deploys `tests/` after the agent phase, runs `tests/test.sh`, and collects numeric rewards and logs. The Oracle copies the reference into the task as its solution. The same Python verifier grades each trusted local candidate. [Task format](https://docs.harborframework.com/tasks/overview), [Harbor source and release](https://github.com/harbor-framework/harbor/releases/tag/v0.31.0) |
| Scheduling | Jobs expand tasks, agents, and attempts into trials. Harbor manages parallelism, timeouts, and resource requests. The mutant job requests two concurrent trials. [Core concepts](https://docs.harborframework.com/core-concepts), [job configuration](https://docs.harborframework.com/jobs/configs) |
| Artifacts | Harbor collects the declared `/app/ledger.py`, records a manifest, and stages the file into the separate verifier. After verification it collects the pytest logs, reports, and rewards. [Artifact collection](https://docs.harborframework.com/jobs/artifact-collection), [result viewer](https://docs.harborframework.com/results/view-job-results) |
| Recovery | Harbor has per-exception retry and grading policies, configurable backoff, and a local `harbor job resume` command that can filter failed trials by exception type. The CLI comes from the installed 0.31.0 source. Automatic retries default to zero. Missing verifier rewards and build failures have distinct exception policies. [Error classification](https://docs.harborframework.com/jobs/error-classification), [job configuration](https://docs.harborframework.com/jobs/configs) |

The experiment code stages candidates and compares verifier verdicts. Harbor
owns scheduling, container lifecycle, file transfer, and result storage.
Bubblewrap is a separate namespace and filesystem primitive. Its upstream
project ties the isolation boundary to caller-supplied arguments. The smoke
tests qualify the primitive for follow-up work. This milestone uses trusted
synthetic code, including code loaded in the verifier Python process.
[Bubblewrap source and documentation](https://github.com/containers/bubblewrap)

The conventional suite has 14 cases covering basic transfer, exact balance,
overdraft, immediate replay, conflict, validation, and state ownership. The
property suite generates transaction sequences of up to 25 requests with a
budget of 300 examples. A history model computes expected status and balances
after each request. The reference maintains balances and a transaction index
incrementally, while the model recomputes balances from accepted transfers.
The generated ID pool is intentionally small to exercise collisions.
Deterministic settings and a disabled example database make the run repeatable
for a fixed verifier and pinned Python and Hypothesis versions.
[Hypothesis settings](https://hypothesis.readthedocs.io/en/latest/reference/api.html#hypothesis.settings),
[Hypothesis source](https://github.com/HypothesisWorks/hypothesis)

The verifier pairs pytest exit status with JUnit results. A completed assertion
or candidate exception during a test call can yield a zero score. Collection
errors, missing reports, or other failures that prevent a complete verdict
leave the reward file absent. `reward` is one only when both suites pass.
[pytest exit codes](https://docs.pytest.org/en/stable/reference/exit-codes.html),
[pytest source](https://github.com/pytest-dev/pytest)

## Results

The host and Docker verdicts matched for every candidate. Harbor transferred
the ledger source to the separate verifier and collected the results for both
suites.

| Candidate | Deliberate defect | Unit | Properties |
| --- | --- | --- | --- |
| Reference | — | Pass | Pass |
| `forget_declined_id` | Drops the record of an insufficient-funds request | Pass | Fail |
| `keep_only_latest_id` | Forgets earlier IDs after another transaction | Pass | Fail |
| `reject_exact_balance` | Requires strictly more funds than the amount | Fail | Fail |
| `scope_ids_to_source` | Lets different source accounts use the same ID independently | Pass | Fail |

The unit suite detected one of four defects, and the property suite detected
all four. For example, Hypothesis found that sending a new valid amount after
an insufficient-funds request with the same ID returns `applied` in the
defective candidate where the specification requires `conflict`.

Harbor recorded the reference as a valid reward of 1 in
`jobs/baseline-oracle/`. In `jobs/mutant-matrix/`, it recorded four valid
rewards of 0 and one exception. The injected syntax error in the unit
verifier produced pytest exit code 2 during collection. The verifier
withheld the reward, and Harbor recorded `RewardFileNotFoundError` with
`reward_valid: false`. The comparison job exited successfully, so its
process exit code alone does not distinguish the five trial outcomes.
The host evidence is in `runs/local-initial/`.

## Limits and next experiment

Four seeded variants of one service provide an initial sensitivity check.
The conventional suite represents one fixed baseline and can cover the missed
histories with explicit regression cases. The sample supports no estimate of
performance on agent-generated code or production reliability. Candidate
hangs are currently grouped with incomplete verdicts. Retry behavior and
resource contention remain unmeasured. Harbor's top-level package is pinned,
and future installations may resolve different Harbor transitive dependencies.

Next, add explicit regressions for the discovered histories and evaluate both
suites on a fresh held-out mutation set. Measure infrastructure reliability
separately by injecting one transient and one persistent fault, then comparing
trial exceptions, reward validity, and recovery at fixed concurrency.

## Reproduce the ledger baseline

### Run the verifier locally

Use Python 3.13.11, `uv`, and GNU `patch` from the repository root. Use a fresh
output path for each run. Package installation requires PyPI access.

```bash
python3 -m venv .venv
uv pip install --python .venv/bin/python -r tasks/transaction-ledger/environment/requirements.txt
.venv/bin/python experiment/run.py runs/local-initial
```

The comparison applies each patch independently to the reference. Each
candidate directory contains its source, JUnit XML, pytest output, suite
statuses, and rewards. The root `comparison.json` records the full matrix.

### Run Harbor on Docker

Use a shell with access to a Linux Docker daemon and the Compose plugin.
The first build can download the digest-pinned base image and Python packages.
The task config uses separate verifier and agent containers and requests
Harbor's `no-network` mode at runtime. Use fresh job names for subsequent runs.

```bash
uv venv --python 3.12 .harbor-venv
uv pip install --python .harbor-venv/bin/python harbor==0.31.0
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True
.harbor-venv/bin/harbor run --path tasks/transaction-ledger --agent oracle \
  --env docker --jobs-dir jobs --job-name baseline-oracle
```

To repeat the containerized comparison, first produce `runs/local-initial`
with the host commands above. Stage the mutant solutions and a deliberately
broken verifier in a fresh directory, then run them as a Harbor dataset.

```bash
set -euo pipefail
mkdir runs/harbor-inputs
for bench_patch in experiment/mutants/*.patch; do
  bench_name=$(basename "$bench_patch" .patch)
  cp -R tasks/transaction-ledger "runs/harbor-inputs/$bench_name"
  cp "runs/local-initial/$bench_name/ledger.py" "runs/harbor-inputs/$bench_name/solution/ledger.py"
done
cp -R tasks/transaction-ledger runs/harbor-inputs/verifier_collection_error
printf 'def (\n' > runs/harbor-inputs/verifier_collection_error/tests/test_unit.py
.harbor-venv/bin/harbor run --path runs/harbor-inputs --agent oracle \
  --env docker --n-concurrent 2 --jobs-dir jobs --job-name mutant-matrix
```

Inspect each `jobs/<job>/<trial>/result.json` for `reward_valid`,
`verifier_result`, and `exception_info`. The job can complete with trial
exceptions. The `verifier/` directory contains suite logs and XML reports.
The `artifacts/` directory includes the collected ledger source and the
artifact manifest.
