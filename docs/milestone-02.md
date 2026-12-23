# Milestone 02 · Verifier regression and recovery experiments

## Held-out verifier comparison

Added three conventional regression cases for the histories that only the
property suite caught in milestone 01. Both suites then caught all four
original defects. The reference passed all 17 conventional cases and the
unchanged property suite.

The next run used three fresh single-defect patches. Neither suite was tuned
against these patches. These were host runs with Python 3.13.11, pytest 9.1.1,
and Hypothesis 6.131.0, using the same verifier as the Harbor task.

| Candidate | Conventional | Properties |
| --- | --- | --- |
| Reference | Pass | Pass |
| Returns a live balance dictionary | Fail | Pass |
| Reports conflict for a malformed request with an existing ID | Pass | Fail |
| Overwrites the original request after reporting a conflict | Pass | Pass |

The snapshot test mutates a snapshot to check ownership. The property suite
only reads snapshots. A malformed request after a valid use of its ID exposed
the validation-order defect. The conflict-overwrite defect requires a follow-up
request that reveals the replacement. Neither suite caught it at the tested
budget. Together the suites caught two of three fresh defects. This sample is
too small to rank the approaches by general detection ability.

These commands were run from the repository root at the original verifier
revision. The release snapshot includes the later conflict-and-replay
regression. See the retrospective closeout below for the current run commands
and [the local verifier setup](milestone-01.md#run-the-verifier-locally).

```bash
.venv/bin/python experiment/run.py runs/milestone-02-regressions
.venv/bin/python experiment/run.py runs/milestone-02-held-out --mutants experiment/held-out
```

## Docker startup fault recovery

Two copies of the reference task used Harbor's custom environment hook to
raise `EnvironmentStartTimeoutError` before Docker startup. The transient task
raised it once in the local Harbor process. The persistent task raised it on
every attempt. Concurrency was one and the retry budget was one per task.
This exercises Harbor's retry and reward classification for an injected
exception. It does not measure a real Docker timeout or elapsed time to
detect one.

| Injected fault | Retries | Final status | Valid reward |
| --- | --- | --- | --- |
| Transient startup timeout | 1 | Oracle and both suites passed on retry | 1 |
| Persistent startup timeout | 1 | `EnvironmentStartTimeoutError` | Absent |

The job exited successfully with one valid reward and one trial exception.
Harbor attempted log collection and Compose cleanup even though the injected
failure preceded container creation. The resulting cleanup warnings appeared
alongside the original startup exception, which remained the recorded cause.

To reproduce, use the Harbor environment and Docker access from the
[README](../README.md) and use a fresh staging path and job name.

```bash
set -euo pipefail
mkdir -p runs
mkdir runs/recovery-inputs
cp -R tasks/transaction-ledger runs/recovery-inputs/transient-start
cp -R tasks/transaction-ledger runs/recovery-inputs/persistent-start
export HARBOR_TELEMETRY=off LITELLM_LOCAL_MODEL_COST_MAP=True
export PYTHONDONTWRITEBYTECODE=1 PYTHONPATH="$PWD"
.harbor-venv/bin/harbor run --path runs/recovery-inputs --agent oracle \
  --env experiment.recovery_faults:StartupFaultDocker --n-concurrent 1 \
  --max-retries 1 --retry-include EnvironmentStartTimeoutError \
  --jobs-dir jobs --job-name milestone-02-recovery
rg 'Retrying' jobs/milestone-02-recovery/job.log
```

Inspect `reward_valid`, `verifier_result`, and `exception_info` in each
trial's `result.json`, alongside retry entries in `job.log`.

## Retrospective closeout

After the held-out run above, we added a direct conflict-and-replay regression
and mixed arbitrary histories with generated histories containing a conflict
and a later exact replay. The generated histories vary the accounts, amount,
and surrounding requests. The reference still passed, and both suites now
detect the previously missed conflict-record overwrite. On the other two
patches, the results were unchanged. The combined verifier detected all three
known patches on retest. This is a retrospective result. The original
held-out result remains two of three at commit `5e986a9`.

```bash
.venv/bin/python experiment/run.py runs/abr-replay-original
.venv/bin/python experiment/run.py runs/abr-replay-retrospective --mutants experiment/held-out
```
