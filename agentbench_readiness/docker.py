"""Opt-in execution readiness check for Harbor 0.31's Linux Docker provider."""

import json
from pathlib import PurePosixPath
import shlex
from time import monotonic
import tomllib

from harbor.environments.base import HealthcheckError
from harbor.environments.docker.docker import DockerEnvironment


ACTIONS = {
    "cwd_missing": "Create the directory in the image or select an existing environment.workdir.",
    "cwd_not_directory": "Set environment.workdir to a directory rather than this file.",
    "cwd_not_searchable": "Allow the configured agent user to enter the configured directory.",
    "execution_user_missing": "Create the named user in the image or change agent.user.",
    "exec_probe_inconclusive": "Inspect the Docker and Harbor logs for the failed launch.",
    "task_config_unavailable": "Use a local single-step task with a readable task.toml.",
    "unsupported_task": "This probe covers single-step Linux Docker tasks.",
}

READY = "abr:ready"
CWD_DIAGNOSES = {"abr:" + cause: cause for cause in ACTIONS if cause.startswith("cwd_")}


def cwd_command(cwd):
    path = shlex.quote(str(cwd))
    parent = shlex.quote(str(cwd.parent))
    return (
        f"if [ -d {path} ]; then "
        f"CDPATH= cd -- {path} 2>/dev/null || printf '%s\\n' abr:cwd_not_searchable; "
        f"elif [ -e {path} ]; then printf '%s\\n' abr:cwd_not_directory; "
        f"elif [ -d {parent} ] && [ -x {parent} ]; then printf '%s\\n' abr:cwd_missing; fi"
    )


def user_command(user):
    # Docker resolves named identities in the container rootfs passwd file.
    return (
        "if [ -r /etc/passwd ]; then "
        "while IFS=: read -r name unused; do "
        f"if [ \"$name\" = {shlex.quote(user)} ]; then exit 0; fi; "
        "done < /etc/passwd; printf '%s\\n' abr:execution_user_missing; fi"
    )


class ReadinessDocker(DockerEnvironment):
    async def run_healthcheck(self, healthcheck=None):
        # Keep task-authored healthchecks and their existing retry semantics.
        await super().run_healthcheck(healthcheck)
        if healthcheck is not None:
            return

        started = monotonic()
        cwd = self.task_env_config.workdir
        user = None
        probes = {}
        status, cause = "unknown", "task_config_unavailable"
        try:
            with (self.environment_dir.parent / "task.toml").open("rb") as file:
                task = tomllib.load(file)
        except (OSError, tomllib.TOMLDecodeError):
            pass
        else:
            user = task.get("agent", {}).get("user")
            if self.task_env_config.os.value != "linux" or task.get("steps"):
                cause = "unsupported_task"
            else:
                status, cause = await self._probe_readiness(cwd, user, probes)

        report = {
            "schema_version": 1,
            "stage": "readiness",
            "status": status,
            "cause": cause,
            "workdir": cwd,
            "agent_user": user,
            "probes": probes,
            "elapsed_sec": round(monotonic() - started, 6),
            "action": ACTIONS.get(cause),
        }
        output = self.trial_paths.trial_dir / "readiness.json"
        temporary = output.with_suffix(".tmp")
        temporary.write_text(json.dumps(report, indent=2) + "\n")
        temporary.replace(output)
        if status == "rejected":
            raise HealthcheckError(f"Execution readiness rejected ({cause}). {ACTIONS[cause]}")

    async def _probe_readiness(self, cwd, user, probes):
        # Exercise the same Docker exec cwd and user before any workload runs.
        launch = await self._diagnostic("launch", f"printf '%s\\n' {READY}", cwd, user, probes)
        if launch == READY:
            return "ready", None

        if cwd is not None and PurePosixPath(cwd).is_absolute():
            diagnosis = await self._diagnostic("directory", cwd_command(PurePosixPath(cwd)), "/", user, probes)
            if diagnosis in CWD_DIAGNOSES:
                return "rejected", CWD_DIAGNOSES[diagnosis]

        if isinstance(user, str) and user and not user.isdecimal() and ":" not in user:
            diagnosis = await self._diagnostic("identity", user_command(user), "/", None, probes)
            if diagnosis == "abr:execution_user_missing":
                return "rejected", "execution_user_missing"

        return "unknown", "exec_probe_inconclusive"

    async def _diagnostic(self, name, command, cwd, user, probes):
        try:
            result = await self.exec(command, cwd=cwd, user=user, timeout_sec=5)
        except (OSError, RuntimeError, TimeoutError) as error:
            probes[name] = {"error_type": type(error).__name__}
            return None
        probes[name] = {"return_code": result.return_code}
        return result.stdout.strip() if result.return_code == 0 and result.stdout is not None else None
