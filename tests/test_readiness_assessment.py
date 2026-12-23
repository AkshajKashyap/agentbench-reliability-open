import pytest

from agentbench_readiness.assessment import attribution, verification_assessment


def test_primary_error_and_native_score_are_independent():
    trial = {
        "exception_info": {"exception_type": "AgentTimeoutError"},
        "reward_valid": True,
        "verifier_result": {"rewards": {"reward": 1}},
    }
    assert attribution(trial) == ("agent", "agent_timeout")
    assert trial["verifier_result"]["rewards"] == {"reward": 1}


def test_missing_reward_does_not_establish_failure_origin():
    trial = {"exception_info": {"exception_type": "RewardFileNotFoundError"}}
    assert attribution(trial, upstream=True) == ("reward", None)
    assert attribution(trial) == ("unknown", None)


def test_readiness_evidence_is_bound_to_the_healthcheck_exception():
    report = {"status": "rejected", "cause": "cwd_missing"}
    assert attribution({"exception_info": {"exception_type": "HealthcheckError"}}, report) == (
        "readiness", "cwd_missing"
    )
    assert attribution({"exception_info": {"exception_type": "AgentTimeoutError"}}, report) == (
        "agent", "agent_timeout"
    )


def test_valid_zero_is_a_healthy_evaluation():
    trial = {"finished_at": "completed", "reward_valid": True, "verifier_result": {"rewards": {"reward": 0}}}
    assert attribution(trial) == ("healthy", "none")


@pytest.mark.parametrize(
    ("code", "stage", "cause", "status"),
    [(0, "reward", "reward_missing", "completed"),
     (9, "verification", "verifier_nonzero", "execution_nonzero")],
)
def test_verifier_exit_evidence_disambiguates_a_missing_reward(code, stage, cause, status):
    trial = {
        "exception_info": {"exception_type": "RewardFileNotFoundError"},
        "verifier_execution": {"state": "returned", "return_code": code},
    }
    assert attribution(trial) == (stage, cause)
    assert attribution(trial, upstream=True) == ("reward", None)
    assert verification_assessment(trial) == {
        "command_status": status,
        "backend_return_code": code,
        "execution_error_type": None,
        "reward_artifact": "missing",
    }


def test_nonzero_command_status_can_accompany_a_valid_reward():
    trial = {
        "verifier_execution": {"state": "returned", "return_code": 9},
        "verifier_result": {"rewards": {"reward": 0}},
        "reward_valid": True,
        "finished_at": "completed",
    }
    assert verification_assessment(trial)["command_status"] == "execution_nonzero"
    assert verification_assessment(trial)["reward_artifact"] == "available"
    assert attribution(trial) == ("healthy", "none")


@pytest.mark.parametrize(
    ("kind", "execution", "status", "code"),
    [("VerifierTimeoutError", {"state": "interrupted"}, "timed_out", None),
     ("VerifierTimeoutError", {"state": "returned", "return_code": 0}, "timed_out", 0),
     ("CancelledError", {"state": "interrupted"}, "interrupted", None),
     ("RuntimeError", {"state": "error", "error_type": "ConnectionError"}, "execution_error", None),
     ("RuntimeError", None, "unavailable", None)],
)
def test_verifier_assessment_preserves_status_when_no_exit_is_observed(kind, execution, status, code):
    result = verification_assessment({
        "verifier": {"started_at": "verifier setup"},
        "exception_info": {"exception_type": kind},
        "verifier_execution": execution,
    })
    assert result["command_status"] == status
    assert result["backend_return_code"] == code
