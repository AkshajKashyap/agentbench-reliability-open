# Harbor execution readiness and fault attribution

## What the workdir failure establishes

The measured release is Harbor 0.31.0, the latest release returned by GitHub
when checked on December 22, 2026. Its Docker provider waits for Compose,
then attempts the optional prebuilt `environment/` upload and creates
writable runtime paths. The upload can create the working directory, but the
upload path is skipped when there is no directory to upload. The writable-path
initialization calls `ensure_dirs` without checking its returned exit code.
Subsequent commands are dispatched with the configured Docker exec working
directory. Oracle reports a nonzero exec result as `NonZeroAgentExitCodeError`.
Thus the recorded exception can describe the caller that got the error
even when Docker never started the workload.
[Docker provider at v0.31.0](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/environments/docker/docker.py),
[base environment at v0.31.0](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/environments/base.py),
[Oracle at v0.31.0](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/agents/oracle.py)

The public issue and PR search found the same failure in open
[PR #4029](https://github.com/harbor-framework/harbor/pull/4029). It proposes
creating the configured directory before setup and traces the symptom to
the shift away from automatic host mounts in
[PR #3760](https://github.com/harbor-framework/harbor/pull/3760).
The proposal was open and the released code still reproduced the failure.
The reviewed main-branch startup sequence did not contain that proposed
repair. This study ran the release rather than a main-branch build.
Harbor's configuration docs describe `workdir` as the directory used
for commands. They do not specify that every provider creates it.
[Docker provider on main](https://github.com/harbor-framework/harbor/blob/main/src/harbor/environments/docker/docker.py),
[Task configuration](https://docs.harborframework.com/tasks/configuration)

The exact absent-directory case belongs in the upstream fix. A separate
development fixture used a nonexistent configured user and reproduced the
same misleading Oracle label while using a valid working directory. An
invalid image and an invalid image entrypoint both stopped before agent
dispatch with a broad `RuntimeError`, with their distinct causes in Docker's
diagnostics. The related [Tensorlake issue #3579](https://github.com/harbor-framework/harbor/issues/3579)
describes a different user/permission prerequisite. It is context rather
than evidence about Docker. Open [PR #3958](https://github.com/harbor-framework/harbor/pull/3958)
proposes preparing environments before a job and is aimed at build readiness.
The released behavior and the separate identity failure justify a small
runtime launch check and fault benchmark. They do not justify replacing
Harbor's scheduling, retry, or grading.

Native `[environment.healthcheck]` with `command = "true"` caught the missing
working directory and let the healthy control pass. Its probe runs before
Harbor scopes the configured agent user, so it did not catch the invalid
agent user, which still reached Oracle and failed. Harbor already provides
the phase and plumbing for readiness. The missing piece here is a reusable
probe of the **actual configured launch** and a structured explanation when
that launch is blocked.
[Native healthcheck implementation](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/environments/base.py),
[trial phase ordering](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/trial/trial.py)

## Benchmark design and scoring

The original 16 [fixture labels](../experiment/fault-conformance/cases.json)
were committed before the adapter and remain separate from task files. The
development split has nine faults and one healthy control. The held-out
split has five faults and a healthy control that deliberately earns a valid
zero. All tasks use disposable Linux Docker containers, a pinned Python image
or an image built from that base, a separate verifier, no runtime egress,
and Harbor's default retry budget of zero. The native healthcheck comparison
uses the healthy control and two development configuration faults.

- **Configuration and launch prerequisites** cover missing and invalid
  working-directory paths, permissions, user identity, an invalid image
  reference, a missing container entrypoint, and a solution script with a
  missing interpreter. Here `detectable` means the fixture has a specific
  check available before dispatch, including Docker startup diagnostics or
  an Oracle-specific static script check. It does not mean this adapter
  implements every possible check.
- **Runtime faults** cover a missing workload command after script entry,
  signal termination, an agent deadline, verifier exit and timeout, and
  missing or malformed reward output. Agent dispatch is measured from the
  trial's timing record. A declared marker written in the first script
  statement separately establishes fixture entry for this benchmark.
- **Stage attribution** compares the labelled origin with a projection of
  Harbor's typed exception and timing fields. For example, upstream reports
  a missing reward file in both the verifier-exit and missing-reward cases.
  An incorrect stage here means the projected reported stage differs from
  the labelled origin. It does not mean Harbor claimed an incorrect root
  cause. The proposed projection marks that origin unknown. Exact-cause
  accuracy is scored separately. Unknown and incorrect each count as a
  distinct outcome.
- **Reward accounting** compares validity and numerical score independently.
  The completed artifact intentionally earns a valid 1 even if the agent
  later receives a signal or runs past its deadline. That is the specified
  artifact objective and Harbor's default policy. A configuration failure
  has no valid score, and a completed evaluation can validly score zero.
  [Harbor error classification](https://docs.harborframework.com/jobs/error-classification)

## Integration

`agentbench_readiness.docker:ReadinessDocker` is an opt-in Harbor environment
class. It delegates startup, mounts, resources, task healthchecks, artifacts
and cleanup to Harbor. After native healthchecks and before agent setup, it
runs one bounded, read-only Docker exec using the configured cwd and agent
identity. Successful launch emits a fixed marker. After a failed launch,
fixed diagnostic commands at `/` check path type and traversal with the
agent identity, or check the container passwd file for a simple named user.
They emit enumerated outcomes. The adapter does not extract root cause by
matching diagnostic prose.

A confirmed defect raises Harbor's native `HealthcheckError` and writes an
atomic host-side `readiness.json` with the probe status, cause, action, exit
status and elapsed time. An inconclusive probe reports unknown and allows
Harbor to proceed. The read-only assessment command combines that report
with the recorded exception, phase timings and score validity. It references
original evidence files without modifying them. Installed-agent environment
changes, app dependencies, separate verifier readiness, multiple-step tasks,
and changed conditions after the probe are outside the validated scope.

The verifier currently awaits the test command and checks the reward files
without preserving its return code as structured trial evidence. The same
missing reward status can follow either an unsuccessful verifier or a
successful verifier that omitted its reward. The adapter leaves those
origins unknown. Untyped errors after environment setup began and before any
subsequent phase are assigned to the coarse startup bucket. That timing
cannot distinguish setup from every possible later pre-agent action.
Untyped startup errors retain an unknown exact cause. This is a small
Docker integration and a diagnostic projection.
[Custom environment extension](https://docs.harborframework.com/sandboxes/custom-sandboxes),
[verifier at v0.31.0](https://github.com/harbor-framework/harbor/blob/v0.31.0/src/harbor/verifier/verifier.py)

## Comparative results

| Split and variant | Correct / incorrect / unknown stage | Correct / incorrect / unknown cause | Healthy false rejections | Failed dispatches prevented |
| --- | ---: | ---: | ---: | ---: |
| Development, baseline | 6 / 3 / 0 | 2 / 0 / 7 | 0 of 1 | — |
| Development, adapter | 8 / 0 / 1 | 4 / 0 / 5 | 0 of 1 | 2 |
| Held-out, baseline | 3 / 1 / 0 | 1 / 0 / 3 | 0 of 1 | — |
| Held-out, frozen adapter | 3 / 0 / 1 | 2 / 0 / 2 | 0 of 1 | 1 |

Across the 13 confirmed faults, stage accuracy went from 9/13 (69%) to
11/13 (85%). Incorrect stage attribution went from 4/13 to 0/13 and
explicitly unknown stages went from 0/13 to 2/13. Exact cause accuracy went
from 3/13 to 6/13, with unknown causes retained for the other seven.
Both arms preserved all valid numerical scores and withheld scores for the
same confirmed ungradeable cases. Both healthy controls passed their
expected checks, including valid zero. These small scripted samples measure
conformance against fixtures rather than rates in production.

The reserved `denied-cwd` fixture expected Docker exec as UID 65534 to fail
when launching in `/root`. Both arms actually entered the workload and
earned a valid 1. The original label and full comparison are retained.
`--exclude denied-cwd` keeps the row visible and excludes it from the
denominator because it did not realize the intended fault. The unfiltered
stage counts were **3 / 2 / 0** upstream and **3 / 1 / 1** with the adapter,
with one labelled validity mismatch in each arm. No adapter code changed
after the held-out run. An exact Docker exec probe avoided the false
rejection that a standalone shell permission check could have introduced.

| Fixture | Labelled phase | Baseline exception | Dispatch baseline → adapter / workload entered | Valid reward in both | Diagnostic evidence or adapter conclusion |
| --- | --- | --- | --- | --- | --- |
| `ok` | Healthy | — | Yes → yes / yes | 1 | Entry and output markers |
| `valid-zero` | Healthy | — | Yes → yes / yes | 0 | Entry marker and explicit zero |
| `missing-cwd` | Readiness | `NonZeroAgentExitCodeError` | Yes → no / no | — | Docker chdir detail in trial log and confirmed missing path |
| `file-cwd` | Readiness | `NonZeroAgentExitCodeError` | Yes → no / no | — | Failed launch and confirmed non-directory |
| `denied-cwd` | Intended readiness fault, excluded | — | Yes → yes / yes | 1 | Exact launch passed despite the assumed permission fault |
| `invalid-user` | Readiness | `NonZeroAgentExitCodeError` | Yes → no / no | — | Oracle exit code 1 upstream, missing named user in probe |
| `invalid-image` | Startup | `RuntimeError` | No → no / no | — | Invalid image reference in Compose diagnostic |
| `startup-entrypoint` | Startup | `RuntimeError` | No → no / no | — | Docker runtime reports missing container entrypoint |
| `missing-command` | Agent | `NonZeroAgentExitCodeError` | Yes → yes / yes | — | Oracle output and exit 127 after marker |
| `invalid-interpreter` | Agent | `NonZeroAgentExitCodeError` | Yes → yes / no | — | Oracle output and exit 127 before marker |
| `agent-crash` | Agent | `NonZeroAgentExitCodeError` | Yes → yes / yes | 1 | Oracle exit 143 and collected output |
| `agent-timeout` | Agent | `AgentTimeoutError` | Yes → yes / yes | 1 | Agent phase deadline and collected output |
| `verifier-exit` | Verification | `RewardFileNotFoundError` | Yes → yes / yes | — | Fixture exits 9. Trial evidence leaves origin ambiguous. |
| `verifier-timeout` | Verification | `VerifierTimeoutError` | Yes → yes / yes | — | Verifier phase deadline |
| `missing-reward` | Reward | `RewardFileNotFoundError` | Yes → yes / yes | — | Fixture exits 0. Trial evidence leaves origin ambiguous. |
| `malformed-reward` | Reward | `VerifierOutputParseError` | Yes → yes / yes | — | Malformed reward JSON retained in verifier artifacts |

After revealing the held-out results, a separate `denied-command` follow-up
created a non-executable file inside the workload, then attempted to run it.
Both arms entered the workload, recorded `NonZeroAgentExitCodeError` with
exit 126 and granted no valid reward. Oracle's log recorded permission denied.
The adapter reported the agent phase and an unknown exact cause. This
genuine runtime permission failure is reported separately from held-out
accuracy. A name-filtered Docker inventory after the jobs found no matching
containers, networks or volumes.

Of the 13 scored adapter trials with a readiness report, median latency was
0.421 s across eight development probes and 0.356 s across five held-out probes.
The maxima were 0.947 s and 0.733 s. Separate healthy pairs showed an
additional 0.374 s and 0.201 s between environment-ready and agent dispatch.
These measurements include local Docker exec overhead on this host.
Whole-job development wall time was 91.70 s upstream and 67.60 s with the
adapter, and held-out time was 55.84 s and 54.94 s. Early rejection removes
agent and verifier work and the jobs ran once in a fixed order, so these
wall times do not isolate the check's cost or establish a job-level speedup.

The next useful extension is a structured verifier command outcome in Harbor.
Capturing that status would discriminate a failing verifier from a successful
one with no reward, which this sample demonstrates at identical existing
exception types. For Docker, keep the probe an opt-in conformance tool while
the upstream workdir repair is open. Test it on a second platform before
generalizing its readiness contract. No scope expansion to runtime command
discovery, host fault injection, or automatic remediation is supported by the
current data.

## Reproduction

Use Harbor 0.31.0 and Docker from the [README](../README.md). Choose fresh
staging and job names when rerunning. At most four trials run simultaneously.

```bash
set -euo pipefail
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True
export PYTHONPATH="$PWD" PYTHONDONTWRITEBYTECODE=1
bench=experiment/fault-conformance
harbor=.harbor-venv/bin/harbor
python3 "$bench/stage.py" runs/abr-faults-dev --split development
python3 "$bench/stage.py" runs/abr-faults-hold --split held-out
python3 "$bench/stage.py" runs/abr-fault-native-control --native-healthcheck \
  --case ok --case missing-cwd --case invalid-user
for split in dev hold; do
  "$harbor" run --path "runs/abr-faults-$split" --agent oracle --env docker \
    --n-concurrent 4 --jobs-dir jobs --job-name "abr-fault-baseline-$split"
  "$harbor" run --path "runs/abr-faults-$split" --agent oracle \
    --env agentbench_readiness.docker:ReadinessDocker --n-concurrent 4 \
    --jobs-dir jobs --job-name "abr-fault-candidate-$split"
done
"$harbor" run --path runs/abr-fault-native-control --agent oracle --env docker \
  --n-concurrent 2 --jobs-dir jobs --job-name abr-fault-native
python3 "$bench/evaluate.py" jobs/abr-fault-baseline-dev jobs/abr-fault-candidate-dev \
  --split development > runs/abr-fault-development.json
python3 "$bench/evaluate.py" jobs/abr-fault-baseline-hold jobs/abr-fault-candidate-hold \
  --split held-out > runs/abr-fault-held-out.json
python3 "$bench/evaluate.py" jobs/abr-fault-baseline-hold jobs/abr-fault-candidate-hold \
  --split held-out --exclude denied-cwd > runs/abr-fault-held-out-scored.json
python3 "$bench/stage.py" runs/abr-faults-follow --split follow-up
"$harbor" run --path runs/abr-faults-follow --agent oracle --env docker \
  --n-concurrent 1 --jobs-dir jobs --job-name abr-fault-baseline-follow
"$harbor" run --path runs/abr-faults-follow --agent oracle \
  --env agentbench_readiness.docker:ReadinessDocker --n-concurrent 1 \
  --jobs-dir jobs --job-name abr-fault-candidate-follow
python3 "$bench/evaluate.py" jobs/abr-fault-baseline-follow jobs/abr-fault-candidate-follow \
  --split follow-up > runs/abr-fault-follow-up.json
python3 -m agentbench_readiness jobs/abr-fault-candidate-hold
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q tests/test_readiness_assessment.py
docker ps -a --filter name=abr-faults --filter name=abr-fault-native --format '{{.Names}}'
docker network ls --filter name=abr-faults --filter name=abr-fault-native --format '{{.Name}}'
docker volume ls --filter name=abr-faults --filter name=abr-fault-native --format '{{.Name}}'
```
