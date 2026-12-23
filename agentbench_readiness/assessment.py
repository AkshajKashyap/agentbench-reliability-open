"""Project structured Harbor results while leaving the original evidence intact."""

import json


TYPED_STAGES = {
    "AgentTimeoutError": ("agent", "agent_timeout"),
    "NonZeroAgentExitCodeError": ("agent", None),
    "AgentSetupTimeoutError": ("agent_setup", None),
    "EnvironmentStartTimeoutError": ("startup", None),
    "SandboxBuildFailedError": ("startup", None),
    "HealthcheckError": ("readiness", None),
    "VerifierTimeoutError": ("verification", "verifier_timeout"),
    "AddTestsDirError": ("verification", None),
    "DownloadVerifierDirError": ("verification", None),
    "VerifierOutputParseError": ("reward", "reward_malformed"),
    "RewardFileEmptyError": ("reward", "reward_empty"),
    "CancelledError": ("cancelled", None),
}

REWARD_ERRORS = {
    "RewardFileNotFoundError": "missing",
    "RewardFileEmptyError": "empty",
    "VerifierOutputParseError": "malformed",
}


def verifier_return_code(execution):
    code = execution.get("return_code")
    return code if execution.get("state") == "returned" and type(code) is int else None


def verification_assessment(trial):
    execution = trial.get("verifier_execution") or {}
    kind = (trial.get("exception_info") or {}).get("exception_type")
    code = verifier_return_code(execution)
    if kind == "VerifierTimeoutError":
        status = "timed_out"
    elif execution.get("state") == "interrupted" or (
        kind == "CancelledError" and trial.get("verifier")
    ):
        status = "interrupted"
    elif execution.get("state") == "error":
        status = "execution_error"
    elif code is not None:
        status = "completed" if code == 0 else "execution_nonzero"
    else:
        status = "unavailable" if trial.get("verifier") else "not_observed"

    reward = REWARD_ERRORS.get(kind)
    if reward is None:
        scores = (trial.get("verifier_result") or {}).get("rewards")
        reward = "available" if scores else "unknown"
    return {
        "command_status": status,
        "backend_return_code": code,
        "execution_error_type": execution.get("error_type"),
        "reward_artifact": reward,
    }


def attribution(trial, readiness=None, *, upstream=False):
    exception = trial.get("exception_info") or {}
    kind = exception.get("exception_type")
    if readiness and readiness["status"] == "rejected" and kind == "HealthcheckError":
        return "readiness", readiness["cause"]
    if kind is None and trial.get("reward_valid") and trial.get("finished_at"):
        return "healthy", "none"
    if kind == "RewardFileNotFoundError":
        if upstream:
            return "reward", None
        code = verifier_return_code(trial.get("verifier_execution") or {})
        if code is None:
            return "unknown", None
        return ("reward", "reward_missing") if code == 0 else ("verification", "verifier_nonzero")
    if kind == "RuntimeError" and trial.get("environment_setup") and not any(
        trial.get(phase) for phase in ("agent_setup", "agent_execution", "verifier")
    ):
        return "startup", None
    return TYPED_STAGES.get(kind, ("unknown", None))


def read_assessment(path, *, upstream=False):
    trial = json.loads((path / "result.json").read_text())
    readiness_path = path / "readiness.json"
    readiness = json.loads(readiness_path.read_text()) if readiness_path.is_file() else None
    stage, cause = attribution(trial, readiness, upstream=upstream)
    exception = trial.get("exception_info") or {}
    return {
        "task": trial["task_name"],
        "stage": stage,
        "cause": cause,
        "upstream_exception": exception.get("exception_type"),
        "agent_dispatch_attempted": bool(trial.get("agent_execution")),
        "verifier_started": bool(trial.get("verifier")),
        "verification": verification_assessment(trial),
        "evaluation": {
            "valid": trial["reward_valid"],
            "scores": (trial.get("verifier_result") or {}).get("rewards"),
        },
        "readiness": readiness,
        "evidence": {
            key: key for key in ("result.json", "trial.log", "exception.txt", "agent/exit-code.txt",
                                 "agent/oracle.txt", "verifier/test-stdout.txt", "artifacts/manifest.json",
                                 "readiness.json")
            if (path / key).is_file()
        },
    }
