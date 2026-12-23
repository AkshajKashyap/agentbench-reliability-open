# Preserving Harbor verifier execution evidence

## Where Harbor loses the return code

On Harbor 0.31.0 and the reviewed upstream main commit
`4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25`, the default verifier follows
this path:

1. It clears stale reward files, uploads tests when needed, constructs the
   test command with stdout and stderr redirected to `test-stdout.txt`, and
   invokes `environment.exec`. The provider returns an `ExecResult` with
   `return_code`. Docker obtains it from the Compose exec process. This is
   a backend command result. A backend or shell-redirection failure can
   return a status even when the test script body never started.
2. `Verifier.verify` awaits the test command without retaining its result.
   It then downloads logs or reads mounted files. It prefers `reward.json`
   over `reward.txt`. A missing, empty, or malformed reward raises an
   exception. A parsed reward is returned in `VerifierResult.rewards`.
   Neither path carries the command status.
3. The trial calls verification under `_verify_with_timeout`. Its deadline
   can interrupt test execution or later work such as log collection.
   Single-step trials keep the first structured exception. A later
   verifier error can therefore survive only in the trial log. Step results
   likewise have one exception slot in the reviewed version.
4. Finalization serializes `TrialResult` to `result.json`.
   `reward_valid` is computed from rewards and exception policy.
   Verification timing and stdout may be present while the return code is
   inaccessible. Job summaries aggregate rewards and exceptions from those
   trial records.

[Default verifier](https://github.com/harbor-framework/harbor/blob/4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25/src/harbor/verifier/verifier.py) ·
[Docker backend](https://github.com/harbor-framework/harbor/blob/4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25/src/harbor/environments/docker/docker.py) ·
[Trial execution](https://github.com/harbor-framework/harbor/blob/4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25/src/harbor/trial/trial.py) ·
[Result schema](https://github.com/harbor-framework/harbor/blob/4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25/src/harbor/models/trial/result.py)

GitHub reported v0.31.0 as the latest release at the time of review.
Searches for verifier exit codes, `VerifierResult`, and missing reward errors
found related work. Open PR #4810 addresses secondary verifier exceptions
and reward validity after agent errors. Open PR #848 proposes failing
earlier in verification. Issue #4313 concerns a task's generated reward
logic. The checked main source still drops the exec return value. Neither
an existing merged capture nor an open patch specifically preserving that
value was found in the search.
[PR #4810](https://github.com/harbor-framework/harbor/pull/4810) ·
[PR #848](https://github.com/harbor-framework/harbor/pull/848) ·
[Issue #4313](https://github.com/harbor-framework/harbor/issues/4313)

## Integration and compatibility

A custom `BaseVerifier` can see the result of commands it issues. It then
owns the test upload, invocation, log recovery, and reward protocol. The
default verifier exposes no callback for the test invocation's return
value. The structured trial hooks observe the assembled result after the
discard, and a custom verifier's return value also disappears when it
raises. A task-authored wrapper can write a status file for an individual
task, with visibility depending on transfer and timeout behavior. That
option cannot add the missing evidence to native results for existing
tasks. The patch captures the result at the original invocation.
[Custom verifiers](https://docs.harborframework.com/jobs/custom-verifiers) ·
[Verifier factory](https://github.com/harbor-framework/harbor/blob/4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25/src/harbor/verifier/factory.py)

`Verifier` records one observation on the verifier instance. The trial
copies it in a `finally` block into optional `verifier_execution` on the
trial or the relevant step. Regrade uses the same path. A returned call
records the backend's actual code. Cancellation or an exception from exec
records its type with a null code. When setup fails before that call, no
execution observation is emitted. A verifier phase timeout can coexist
with a returned code if the deadline elapsed after the exec call. A
recorded cancellation describes the await, and cannot establish whether
the underlying process stopped. The field is separate from
`verifier_result`, so it is available when reward parsing raises and
leaves that result absent.

The code leaves reward parsing, exception types, policy, retries, existing
log artifacts, and aggregation unchanged. Older result files and custom
verifiers with no observation retain the previous shape. No output text
or inferred status is embedded. The local assessment adds a separate
`verification` view. It can classify a missing reward after a return code
of 0 as a reward artifact issue and a missing reward after a nonzero
return as a verifier invocation failure. This does not establish why the
command failed or prove that a reward file was never written inside the
container. Agent exceptions keep their original attribution.

## Retrospective comparison

Eleven paired cases used the same fixtures and Docker configuration with
stock Harbor and a temporary source overlay of the patch. The earlier fault
conformance jobs and their held-out denominator remain intact. This run
uses known fixtures plus explicit compatibility controls. It is a
retrospective check, with no new held-out claim.

| Case | Structured primary exception in both runs | Patched command evidence | Valid reward in both runs |
| --- | --- | --- | ---: |
| Healthy separate verifier | — | Returned 0 | 1 |
| Healthy shared verifier | — | Returned 0 | 1 |
| Healthy valid zero | — | Returned 0 | 0 |
| Verifier exits before writing reward | `RewardFileNotFoundError` | Returned 9 | Absent |
| Verifier returns without a reward | `RewardFileNotFoundError` | Returned 0 | Absent |
| Verifier writes malformed reward | `VerifierOutputParseError` | Returned 0 | Absent |
| Verifier execution times out | `VerifierTimeoutError` | Interrupted, no code | Absent |
| Verifier writes valid reward, then exits nonzero | — | Returned 9 | 1 |
| Verifier container entrypoint fails before exec | `RuntimeError` | No observation | Absent |
| Agent crashes after writing its output | `NonZeroAgentExitCodeError` | Verifier returned 0 | 1 |
| Agent command missing and verifier check also fails | `NonZeroAgentExitCodeError` | Verifier returned 1 | Absent |

Stock Harbor had no verifier code in all 11 cases. The paired comparison
found no differences in reward values, validity, primary exception types,
task checksums, phase dispatch, verifier mode, or stored agent return codes.
The last row demonstrates a second information boundary. The agent's
original failure remains the primary exception and its exit code is stored
separately under `agent/`. The patch exposes the later nonzero verifier
command without changing exception precedence or grading. PR #4810 is the
related upstream policy change. Capturing every secondary exception or
adding viewer filters is outside this patch.

The local regrade check reran the exit-9 verifier using stock-job artifacts.
It recorded code 9 and an invalid reward without rerunning the agent.
The five targeted upstream test modules passed 205 tests. The local
projection passed 12 tests. The broader upstream regrade unit run did not
finish and was stopped. The Docker regrade check covers the failure path
through the actual CLI. Replaying the prior held-out evaluation with the
updated projection reproduced its original stage counts and exclusions.

## Architecture and upstream submission

The [runtime patch](../upstream/harbor-verifier-execution.patch) and
[upstream tests](../upstream/harbor-verifier-execution-tests.patch) apply to
the reviewed main commit. The runtime patch also applies cleanly to the
installed v0.31.0 package. The experiment uses a disposable copy of the
package on `PYTHONPATH`. No installed package is edited and no permanent
fork is required. The local projection continues to operate on unpatched
and historical results, returning unknown when the evidence is absent.

This is suitable for a standalone upstream contribution. The core issue
can be reproduced with two small test scripts that both produce no reward,
one exiting 0 and one exiting 9. The proposal adds one optional observation
and leaves reward behavior untouched. It should mention the scope overlap
with PR #4810 around trial serialization and keep any conflict resolution
separate from policy. No upstream issue or PR was submitted. Native
serialization and regrade are in scope. Viewer changes, force-killed jobs,
remote upload, and provider-specific return-code semantics beyond the
tested backend are outside the measured scope.

## Reproduce

Use the project Harbor 0.31.0 environment from the [README](../README.md)
and a WSL shell with Docker access. Run from the repository root with
fresh input, overlay, and job names.

```bash
set -euo pipefail
repo=$PWD
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True PYTHONDONTWRITEBYTECODE=1
python3 experiment/fault-conformance/stage.py runs/abr-verifier-inputs \
  --case ok --case ok-shared --case valid-zero --case verifier-exit \
  --case missing-reward --case malformed-reward --case verifier-timeout \
  --case verifier-exit-after-reward --case verifier-bootstrap-error \
  --case agent-crash --case missing-command
harbor=.harbor-venv/bin/harbor
env -u PYTHONPATH "$harbor" run --path runs/abr-verifier-inputs --agent oracle \
  --env docker --n-concurrent 4 --jobs-dir jobs --job-name abr-verifier-stock
harbor_pkg=$(env -u PYTHONPATH .harbor-venv/bin/python -c \
  'from pathlib import Path; import harbor; assert harbor.__version__ == "0.31.0"; print(Path(harbor.__file__).parent)')
mkdir -p runs/abr-verifier-overlay/src
cp -R "$harbor_pkg" runs/abr-verifier-overlay/src/harbor
patch --batch --fuzz=0 -d runs/abr-verifier-overlay -p1 < upstream/harbor-verifier-execution.patch
overlay="$repo/runs/abr-verifier-overlay/src"
PYTHONPATH="$overlay" "$harbor" run --path runs/abr-verifier-inputs --agent oracle \
  --env docker --n-concurrent 4 --jobs-dir jobs --job-name abr-verifier-patched
PYTHONPATH="$repo" python3 experiment/verifier-evidence/compare.py \
  jobs/abr-verifier-stock jobs/abr-verifier-patched > runs/abr-verifier-comparison.json
PYTHONPATH="$repo" python3 -m agentbench_readiness jobs/abr-verifier-patched
failed=runs/abr-verifier-inputs/abr-verifier-inputs-verifier-exit
env -u PYTHONPATH "$harbor" run --path "$failed" --agent oracle \
  --env docker --n-concurrent 1 --jobs-dir jobs --job-name abr-verifier-regrade-source
PYTHONPATH="$overlay" "$harbor" job regrade jobs/abr-verifier-regrade-source \
  --task-path "$failed" --env docker --n-concurrent 1 --jobs-dir jobs --job-name abr-verifier-regrade
PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 .venv/bin/python -m pytest -q tests/test_readiness_assessment.py
```

To run the targeted upstream tests on a clean checkout of the reviewed
main commit, use the Harbor environment for dependencies and install the
test runner in a disposable directory.

```bash
set -euo pipefail
repo=$PWD
source_dir=$(mktemp -d /tmp/abr-verifier-source.XXXXXXXX)
git -C "$source_dir" init -q
git -C "$source_dir" fetch --depth 1 https://github.com/harbor-framework/harbor.git \
  4d8e77730d434efd7bc1d6fb2a8a70b87bc86e25
git -C "$source_dir" checkout --detach FETCH_HEAD
git -C "$source_dir" apply "$repo/upstream/harbor-verifier-execution.patch" \
  "$repo/upstream/harbor-verifier-execution-tests.patch"
uv pip install --python .harbor-venv/bin/python --target runs/abr-verifier-pytest \
  pytest==9.1.1 pytest-asyncio==1.3.0
cd "$source_dir"
export PYTHONPATH="$source_dir/src:$repo/runs/abr-verifier-pytest"
export PYTEST_DISABLE_PLUGIN_AUTOLOAD=1 PYTHONDONTWRITEBYTECODE=1 LITELLM_LOCAL_MODEL_COST_MAP=True
"$repo/.harbor-venv/bin/python" -m pytest -p pytest_asyncio.plugin -q \
  tests/unit/test_verifier.py tests/unit/test_verifier_factory.py \
  tests/unit/trial/test_deadline.py tests/unit/test_single_step_trial.py \
  tests/unit/test_multi_step_run_step.py
```

## Shared Linux reproduction

Prerequisites are Linux Docker with Compose, a shell with registry access,
Python 3.12+, and uv 0.13.5 or newer for Harbor source setup. Start in this
project. The fixture has an explicit shared verifier, a Linux agent image,
and host `tests/test.sh` files. Harbor uploads the tests at verification time.

```bash
set -euo pipefail
dataset=$(mktemp -d)
jobs_dir=$(mktemp -d)
template=$(mktemp -d)
mkdir -p "$template"/{environment,solution,tests}
cat > "$template/task.toml" <<'TOML'
schema_version = "1.4"
[environment]
os = "linux"
network_mode = "no-network"
[verifier]
environment_mode = "shared"
TOML
printf 'Run a no-op Oracle.\n' > "$template/instruction.md"
cat > "$template/environment/Dockerfile" <<'DOCKERFILE'
FROM python:3.13.11-slim-bookworm@sha256:20080e807bfc404f8450b185cf0fc95d553462673598549613735f70a5b4d5d0
WORKDIR /app
DOCKERFILE
printf '#!/bin/bash\nexit 0\n' > "$template/solution/solve.sh"
printf '#!/bin/bash\nexit 0\n' > "$template/tests/test.sh"
chmod +x "$template/solution/solve.sh" "$template/tests/test.sh"
cp -R "$template" "$dataset/exits-zero"
cp -R "$template" "$dataset/exits-nine"
printf '#!/bin/bash\nexit 9\n' > "$dataset/exits-nine/tests/test.sh"
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True
uvx --python 3.12 --from harbor==0.31.0 harbor run --path "$dataset" \
  --agent oracle --env docker --jobs-dir "$jobs_dir" --job-name stock
```

In the same shell, apply the runtime patch to a clean Harbor checkout. Set
`harbor_src` to its absolute path and `patch_file` to the absolute path of
`upstream/harbor-verifier-execution.patch` in this project.

```bash
git -C "$harbor_src" apply "$patch_file"
(cd "$harbor_src" && uv sync --locked && uv run --locked harbor run \
  --path "$dataset" --agent oracle --env docker --jobs-dir "$jobs_dir" --job-name patched)
python3 - "$jobs_dir" <<'PYTHON'
import json
import sys
from pathlib import Path

for job in ("stock", "patched"):
    for path in sorted((Path(sys.argv[1]) / job).glob("*/result.json")):
        trial = json.loads(path.read_text())
        print(job, trial["task_name"], trial["exception_info"]["exception_type"],
              trial["reward_valid"], trial.get("verifier_execution"))
PYTHON
```

Expected files are `$jobs_dir/<job>/<trial>/result.json`. Both stock trials
have a missing-reward exception and no command observation. Both patched
trials keep the same exception and invalid reward and show their respective
backend return codes, 0 and 9.
