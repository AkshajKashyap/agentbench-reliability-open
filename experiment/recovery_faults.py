"""Inject startup faults into the two synthetic Harbor recovery tasks."""

from pathlib import Path

from harbor.environments.docker.docker import DockerEnvironment
from harbor.trial.errors import EnvironmentStartTimeoutError


class StartupFaultDocker(DockerEnvironment):
    transient_fault_injected = False

    async def start(self, force_build: bool):
        # The recovery experiment runs one trial at a time in a single process.
        task = Path(self.environment_dir).parent.name
        if task == "persistent-start":
            raise EnvironmentStartTimeoutError("injected persistent startup failure")
        if task == "transient-start" and not StartupFaultDocker.transient_fault_injected:
            StartupFaultDocker.transient_fault_injected = True
            raise EnvironmentStartTimeoutError("injected transient startup failure")
        await super().start(force_build)
