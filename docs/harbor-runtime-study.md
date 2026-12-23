# Harbor runtime reliability and isolation

This study uses Harbor 0.31.0 with Docker Desktop 29.7.2 on the previously
qualified Ubuntu 24.04 WSL2 host. Docker trials use the same digest-pinned
Python 3.13.11 image, Linux `no-network` mode, a separate verifier, one
requested CPU and 512 MiB of memory. The workload is independent of the
transaction ledger. The task author and Oracle are trusted test fixtures.

## Execution outcomes

The agent-side fixture writes a gradeable output before the
program waits or is signalled. Verifier failures occur after successful
agent execution. A separate interruption probe sends `SIGINT` only to its
own Harbor CLI process after observing the in-container output.

| Probe | Recorded trial exception | Reward | Retry |
| --- | --- | --- | --- |
| Agent process receives SIGTERM after output | `NonZeroAgentExitCodeError` | Valid 1 | 0 |
| Agent keeps running past the 6 s limit after output | `AgentTimeoutError` | Valid 1 | 0 |
| Verifier exits 9 before writing a reward | `RewardFileNotFoundError` | Absent | 0 |
| Verifier runs past the 6 s limit | `VerifierTimeoutError` | Absent | 0 |
| Harbor CLI receives SIGINT after agent output | `CancelledError` | Absent | 0 |

The six-trial lifecycle job included two passing controls and allowed one
retry. Harbor used none. The SIGTERM probe recorded exit code 143. The
agent timeout span was 6.003 s, and the verifier timeout's full phase span
was 16.502 s for a 6 s verifier execution limit. Harbor's documented default
policy allows grading after a
nonzero agent exit or agent timeout. Both valid scores above are correct for
an artifact-quality objective. A report that treats valid reward as evidence
of clean execution misclassifies both. In a crash-only rerun, Harbor's
`has_valid_reward: false` override preserved the raw score of 1 and
excluded it from valid grading. That configuration covers strict clean
execution policies without a replacement grader. The verifier
exit was classified by the absent reward, and its actual status was known
from the fixture. The installed verifier awaits the test command and checks
reward files without recording that command's exit status in the verdict.
[Harbor error classification](https://docs.harborframework.com/jobs/error-classification),
[verifier source](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/verifier/verifier.py)

The interrupted CLI exited 130. The trial had a final cancellation record
and no valid reward, and no matching containers remained after CLI exit.
The job JSON counted one cancellation but kept `finished_at` unset. A
consumer needs the cancellation counters and trial record to distinguish
this state from a running job. This was a graceful signal to the CLI.
Abrupt host or daemon loss and forced process termination remain unmeasured.
After the lifecycle, interruption, throughput and strict-policy jobs, a
Docker name-filtered inventory found no matching containers, networks or
volumes. The check does not cover Docker image caches, host files, or
resources that lack the probe prefix.

The first lifecycle batch exposed a classification problem before the
intended faults ran. Its prebuilt Python image lacked the configured
`/app` working directory. Each of six trials reported a nonzero Oracle
exit, although Docker had failed to start the exec process with that working
directory. The detailed log also showed verifier initialization failing
for the same reason while Harbor kept the first structured exception.
Selecting the image's existing `/` working directory fixed the setup. This
was a task configuration error at the execution boundary. The installed
Docker provider conditionally uploads `environment/` on prebuilt tasks
and the trial records the first exception. The fixture had no
`environment/` directory.
[Docker environment source](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/environments/docker/docker.py),
[trial source](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/trial/trial.py)

## Threat model and boundaries

Assume the operator, Docker daemon, Harbor process, task definitions,
verifier code and pinned base image are trusted. Evaluated code and its
artifacts are untrusted. Assets include host files and credentials, peers'
state, verifier code and assertions, output provenance, and trial capacity.
The desired boundaries prevent one candidate from inheriting another
candidate's mutable state or seeing host data, and keep the candidate's
runtime from becoming the trusted source of the verdict. Candidate resource
exhaustion and operator mistakes remain relevant even with trusted test
authors.

Harbor documents that a separate verifier starts in a fresh environment and
receives declared artifacts at their original paths. Harbor also documents
artifact sanitization and a legacy automatically collected directory.
Shared verification runs in the agent environment. The ledger verifier
imports candidate Python directly into its test process, so separate
containers protect the verifier from prior agent state, while that import
still shares a process and its authority with the assertions. This study
uses data-only artifacts for its canaries.
[Harbor verifier](https://docs.harborframework.com/tasks/verifier),
[Harbor artifacts](https://docs.harborframework.com/tasks/artifacts)

The Docker fixture opened a fixed scratch path exclusively and checked its
per-task contents. It checked only a synthetic file in the host's `/tmp`
and a synthetic host environment variable. Neither was visible in the
agent or verifier. The explicitly passed agent environment value reached
the agent and was absent from the verifier. The undeclared agent scratch
file was also absent in the verifier. For every graded probe artifact, the
verifier-reported SHA-256 matched Harbor's host-collected bytes. The checksum
comparison checks transfer of these benign inputs. It cannot authenticate
candidate claims or establish the behavior of artifact sanitization for
arbitrary inputs.

The concurrency-four throughput run had nine overlapping agent pairs.
The longest overlap was 2.14 seconds. All eight agents successfully created
the same scratch path in their own trial and recovered their unique contents.
All eight separate verifiers saw the matching artifact and no agent scratch
file. This provides evidence for filesystem separation under overlap.
It leaves CPU, memory, and storage contention as separate questions.

The approved Bubblewrap probe hid the synthetic host file with a new
`/tmp` and a minimal filesystem view. By default its process inherited the
synthetic host environment variable. Adding `--clearenv` removed it. This
would be useful for a deliberately designed local worker sandbox. It would
duplicate the tested container boundaries in this job, and it would not
remove the trust problem of importing candidate code into the verifier
process. Nested Bubblewrap, malicious inputs, network policy enforcement,
kernel escapes and shared-resource side channels were outside the measured
scope. Runtime `no-network` was configured as documented. Image pulls
required access to the public registry.
[Bubblewrap upstream](https://github.com/containers/bubblewrap),
[Harbor network policies](https://docs.harborframework.com/tasks/network-policies)

## Throughput and resource use

Each job ran the same eight independent Oracle trials. Each trial executed
12 million integer arithmetic iterations and checked the result in a
separate container. The image was already local. The measured jobs ran
serially in the order 4, 2, 1, without concurrent study jobs. Throughput is
valid rewards divided by elapsed Harbor job time. Environment setup spans
Harbor's agent environment phase. The verifier phase includes separate
container startup and transfer as well as the check. Python peak RSS
measures only the workload process. The study did not sample host-wide
utilization, Docker sidecar memory, or cgroup throttling counters.

| Concurrency | Job wall (s) | Valid trials/min | Speedup | Agent environment median (s) | Agent execution median (s) | Verifier phase median (s) | Workload median CPU / wall (s) | Max workload RSS (MiB) |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 1 | 169.66 | 2.83 | 1.00× | 4.65 | 1.39 | 10.26 | 0.76 / 0.76 | 13.62 |
| 2 | 106.76 | 4.50 | 1.59× | 5.67 | 2.23 | 12.35 | 1.28 / 1.28 | 13.53 |
| 4 | 65.91 | 7.28 | 2.57× | 6.77 | 3.66 | 14.29 | 2.06 / 2.06 | 13.61 |

All 24 trials produced valid passing rewards with no exceptions or retries.
No probe containers remained after the sweep. Concurrency four gave the
best tested throughput despite longer per-trial phases.

The measured setup and verifier phases both took longer than the useful
arithmetic. This suggests a lifecycle-dominated workload. At concurrency
four the workload itself also took more process CPU seconds than at
concurrency two. CPU frequency changes, interference, and other time-varying
host conditions are hypotheses. The fixed order, one run per level, and
phase timings alone cannot distinguish them or predict the best setting for
larger workloads.

## Opportunities for an original contribution

| Priority | Problem and evidence | Existing coverage and remaining gap | Beneficiaries and experimental test | Estimated complexity |
| --- | --- | --- | --- | --- |
| 1 | A sandbox that starts can still be unusable. Six prebuilt-image trials reported an Oracle failure when Docker could not enter the configured workdir. In the detailed logs the verifier initialization also failed. | Harbor has typed startup and verifier errors, configurable policies, and useful logs. The required execution prerequisites were deferred and the first recorded exception masked the later stage in the structured record. | Harness maintainers and benchmark authors would benefit from a provider-aware readiness contract and a fault-conformance suite. Check a short list of prerequisites before dispatch, then preserve stage, cause, and independent cleanup status. Compare classification against fixture ground truth for a small matrix of missing cwd, missing executable, absent output, partial startup, and cancellation. Measure correct attribution, false infrastructure alarms, and cost per clean trial. Start with Docker and port the tests before abstracting. | Medium for a Docker preflight and conformance suite. High for consistent behavior across runners and providers. |
| 2 | A valid score coexists with an execution exception, and the gracefully cancelled job had no job finish timestamp. | Harbor exposes separate reward and exception fields. Error-policy overrides address strict grading, and native resume handles reruns. A consumer still needs a consistent terminal-outcome contract if it merges runs, regrades or parses interrupted jobs. | Evaluation consumers could use a small projection and reconciliation tool that preserves artifact score, lifecycle outcome, and job closure independently. Replay the observed jobs and out-of-order or incomplete result fixtures. Compare against a baseline that reports only reward and finish time. Validate that final records preserve recoverable scores and never silently turn incomplete evaluation into a correctness failure. | Low for a local reporting prototype. Medium to preserve provenance across retries, regrades and multiple artifact stores. |
| 3 | Job timings bracket the phases but blend verifier startup, transfer, and checking into one span. That limits bottleneck attribution for short workloads. | Built-in trial timings and concurrency controls suffice for the preliminary throughput comparison. No measurements yet justify a new scheduler or persistent sandboxes. | Platform operators could reuse a phase-level trace collector for warm and cold Docker runs. First split Compose startup, artifact transfer, verifier execution and cleanup, then repeat the sweep in mixed order. Compare the added trace's overhead and attribution accuracy against known stage delays. | Low to medium for instrumentation. Higher for backend lifecycle changes, which are premature. |

Close out a replacement for Harbor's retry engine, artifact transport, or
default scheduler for this milestone. The tested purpose is covered by
Harbor, and the recovery results do not support reimplementing it. Defer a
Bubblewrap integration and stronger isolation architecture until a planned
workload needs a verified boundary the current container setup cannot
provide. The leading next test is a small, independently labelled readiness
fault matrix. It can establish whether the missing-workdir finding is an
isolated upstream fix or part of a recurring classification problem.

## Reproduction

Use the Harbor 0.31.0 setup in the [README](../README.md). Run in a WSL
shell with Docker access. The following paths and job names must be fresh.

```bash
set -euo pipefail
mkdir -p runs
probe=experiment/harbor-probes
python3 "$probe/stage.py" lifecycle runs/abr-life-good
python3 "$probe/stage.py" interrupt runs/abr-signal
python3 "$probe/stage.py" performance runs/abr-throughput
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True ABR_HOST_CANARY=synthetic-host-only
(set -o noclobber; printf 'synthetic\n' > /tmp/abr-lifecycle-host-canary)
trap 'rm -f -- /tmp/abr-lifecycle-host-canary' EXIT
image='python:3.13.11-slim-bookworm@sha256:20080e807bfc404f8450b185cf0fc95d553462673598549613735f70a5b4d5d0'
docker image inspect "$image" >/dev/null 2>&1 || docker pull "$image"
harbor=.harbor-venv/bin/harbor
"$harbor" run --path runs/abr-life-good --agent oracle --env docker \
  --n-concurrent 3 --max-retries 1 --jobs-dir jobs --job-name abr-lifecycle-good
.harbor-venv/bin/python "$probe/interrupt.py" runs/abr-signal/abr-signal-interrupt \
  abr-interrupted runs/abr-interrupt-observation
for concurrency in 4 2 1; do
  "$harbor" run --path runs/abr-throughput --agent oracle --env docker \
    --n-concurrent "$concurrency" --jobs-dir jobs --job-name "abr-throughput-c$concurrency"
done
python3 "$probe/summarize.py" jobs/abr-lifecycle-good jobs/abr-interrupted \
  jobs/abr-throughput-c{1,2,4}
```

The strict crash-only run uses the following Harbor job config, passed
with `--config`. It retains the verifier's measured score and changes
whether that score is valid for grading or aggregation.

```bash
cat > runs/abr-strict-policy.yaml <<'EOF'
override_error_policy:
  NonZeroAgentExitCodeError:
    has_valid_reward: false
EOF
.harbor-venv/bin/harbor run --config runs/abr-strict-policy.yaml \
  --path runs/abr-life-good/abr-life-good-agent-crash --agent oracle --env docker \
  --jobs-dir jobs --job-name abr-strict-policy
docker ps -a --filter name=abr- --format '{{.Names}}'
docker network ls --filter name=abr- --format '{{.Name}}'
docker volume ls --filter name=abr- --format '{{.Name}}'
```

To reproduce the working-directory fault, stage a fresh lifecycle dataset and
change `workdir = "/"` to `workdir = "/app"` in one task's `task.toml`.
Run that task with the Oracle. Compare `exception_info` in the trial result
with the working-directory failure in its `trial.log`.

For the Bubblewrap check, use a shell that supports its network namespace
setup. The synthetic file exists in the host `/tmp` only.

```bash
set -euo pipefail
export ABR_BWRAP_CANARY=synthetic
bwrap_probe=$(mktemp /tmp/abr-bwrap-canary.XXXXXXXX)
trap 'rm -f -- "$bwrap_probe"' EXIT
bwrap_flags=(--unshare-all --die-with-parent --ro-bind /usr /usr
  --symlink usr/bin /bin --symlink usr/lib /lib --symlink usr/lib64 /lib64
  --proc /proc --dev /dev --tmpfs /tmp)
bwrap "${bwrap_flags[@]}" /bin/sh -ec \
  'test "$ABR_BWRAP_CANARY" = synthetic; test ! -e "$1"; test ! -e /home; test -w /tmp' sh "$bwrap_probe"
bwrap "${bwrap_flags[@]}" --clearenv /bin/sh -ec \
  'test -z "${ABR_BWRAP_CANARY+x}"; test ! -e "$1"; test ! -e /home; test -w /tmp' sh "$bwrap_probe"
```
