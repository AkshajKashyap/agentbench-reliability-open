import os
import runpy
from functools import cache

import pytest


@pytest.fixture(scope="session")
def new_ledger():
    @cache
    def load_ledger():
        return runpy.run_path(os.environ["AGENTBENCH_CANDIDATE"])["Ledger"]

    # Load the candidate during the test call so import failures are verdicts.
    def create():
        return load_ledger()()

    return create
