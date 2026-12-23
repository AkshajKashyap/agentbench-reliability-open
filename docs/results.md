# Release results

These summaries use existing local runs. They retain fixture outcomes and
aggregate measurements. Raw logs, machine paths, and job identifiers are
excluded. The detailed studies contain commands to reproduce each experiment
with Harbor 0.31.0 and Linux Docker.

## Implemented Docker launch readiness

The benchmark staged the same synthetic tasks for stock Harbor and for stock
Harbor with the opt-in readiness adapter. A fixture label defined the expected
failure stage independently of the reported exception. The counts are
correct, incorrect, and unknown classifications for each split.

| Split | Confirmed faults | Stock stage C / I / U | Adapter stage C / I / U | Stock exact cause C / I / U | Adapter exact cause C / I / U | Failed dispatches prevented |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Development | 9 | 6 / 3 / 0 | 8 / 0 / 1 | 2 / 0 / 7 | 4 / 0 / 5 | 2 |
| Held-out | 4 | 3 / 1 / 0 | 3 / 0 / 1 | 1 / 0 / 3 | 2 / 0 / 2 | 1 |

The adapter rejected neither of the two healthy controls. Both variants
agreed on reward validity and numerical scores for the confirmed cases.
The disallowed-directory fixture did not fail in either variant and was
excluded from held-out scoring. Its observation and rationale remain in the
study. Median probe time was 0.421 s for eight scored development probes and
0.356 s for five scored held-out probes. This is a conformance comparison
against chosen fixtures on one host. [Method and commands](harbor-readiness.md#reproduction)

## Locally validated verifier evidence patch

The final shared-verifier reproduction ran two fixtures, each on stock
Harbor 0.31.0 and on the final runtime overlay. All four runs had
`RewardFileNotFoundError`, no verifier result, and an invalid reward.

| Fixture | Stock result | Final overlay result |
| --- | --- | --- |
| Verifier exits 0 without writing a reward | Command evidence absent | Backend return code 0 |
| Verifier exits 9 without writing a reward | Command evidence absent | Backend return code 9 |

An earlier overlay preserved reward values, validity, and primary
exception types across 11 paired Docker cases. The final patch review
passed 16 focused upstream unit tests, including three finalized-result
regressions. The backend code describes the invocation. Script entry and
process teardown require separate evidence. This patch ran locally.
[Harbor RFC #4996](https://github.com/harbor-framework/harbor/pull/4996)
proposes the schema change and is awaiting maintainer review.
[Final reproduction](harbor-verifier-evidence.md#shared-linux-reproduction)

## Lifecycle and throughput

A warm-image sweep ran eight trials per concurrency setting on one WSL2
and Docker Desktop host, in fixed order 4, 2, 1. Throughput divides valid
rewards by elapsed Harbor job time.

| Concurrency | Valid passing trials | Exceptions | Wall time (s) | Valid trials/min |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 8 / 8 | 0 | 169.66 | 2.83 |
| 2 | 8 / 8 | 0 | 106.76 | 4.50 |
| 4 | 8 / 8 | 0 | 65.91 | 7.28 |

An agent timeout and signal termination after output each received a valid
reward in the controlled artifact-grading task. Verifier timeout, verifier
exit before a reward, and graceful CLI interruption each withheld a valid
reward. The cancellation was visible at trial level while the job's finish
timestamp remained absent. The throughput figures come from one job per
setting and do not establish host contention or performance on another
backend. Benign isolation canaries check the tested boundaries.
[Method, lifecycle outcomes, and commands](harbor-runtime-study.md#reproduction)

The ledger is a starter workload for exercising verification. On the original
four seeded defects, the initial unit suite detected one and the initial
Hypothesis suite detected four. In a separate held-out set, the combined
suite caught two of three fresh defects before the conflict-and-replay
regression was added. The later three-of-three result is a retrospective
retest. [Original run](milestone-01.md#results) · [Held-out and retrospective runs](milestone-02.md#held-out-verifier-comparison)
