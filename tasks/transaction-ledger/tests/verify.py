"""Run both suites and write Harbor rewards for completed verdicts."""

import json
import os
from pathlib import Path
import subprocess
import sys
from time import monotonic
from xml.etree import ElementTree


def run_suite(suite, candidate, output):
    report = output / f"{suite}.xml"
    report.unlink(missing_ok=True)
    test_file = Path(__file__).with_name(f"test_{suite}.py").resolve()
    command = [
        sys.executable, "-m", "pytest", "-c", "/dev/null",
        "-p", "no:cacheprovider", "-p", "hypothesis.extra.pytestplugin",
        "-q", "--tb=short", f"--junitxml={report}", str(test_file),
    ]
    env = os.environ | {
        "AGENTBENCH_CANDIDATE": str(candidate),
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTEST_ADDOPTS": "",
        "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1",
        "PYTEST_PLUGINS": "",
    }
    started = monotonic()
    with (output / f"{suite}.log").open("w") as log:
        try:
            result = subprocess.run(
                command, env=env, timeout=45, stdout=log, stderr=subprocess.STDOUT
            )
        except subprocess.TimeoutExpired:
            return {"status": "infrastructure_error", "reason": "pytest timed out"}

    verdict = {
        "status": "infrastructure_error",
        "exit_code": result.returncode,
        "elapsed_sec": round(monotonic() - started, 3),
    }
    if result.returncode not in (0, 1):
        return verdict | {"reason": "pytest did not complete with a test verdict"}

    try:
        cases = ElementTree.parse(report).findall(".//testcase")
    except (OSError, ElementTree.ParseError) as error:
        return verdict | {"reason": str(error)}
    if not cases or any(
        case.find("error") is not None or case.find("skipped") is not None
        for case in cases
    ):
        return verdict | {"reason": "empty report, setup/teardown error, or skipped test"}

    failures = sum(case.find("failure") is not None for case in cases)
    if bool(failures) != bool(result.returncode):
        return verdict | {"reason": "exit code and JUnit results disagree"}
    return verdict | {
        "status": "failed" if failures else "passed",
        "tests": len(cases),
        "failures": failures,
    }


def main(candidate, output):
    output.mkdir(parents=True, exist_ok=True)
    reward_path = output / "reward.json"
    reward_path.unlink(missing_ok=True)
    results = {
        suite: run_suite(suite, candidate, output)
        for suite in ("unit", "properties")
    }
    (output / "suites.json").write_text(json.dumps(results, indent=2) + "\n")
    if any(result["status"] == "infrastructure_error" for result in results.values()):
        print("Verifier could not grade both suites. See suites.json and pytest logs.")
        return 2

    rewards = {suite: int(result["status"] == "passed") for suite, result in results.items()}
    rewards["reward"] = min(rewards.values())
    reward_path.write_text(json.dumps(rewards, indent=2) + "\n")
    print(json.dumps(rewards))
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()))
