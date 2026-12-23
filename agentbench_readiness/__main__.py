"""Read a Harbor job's result files and emit structured trial assessments."""

import argparse
import json
from pathlib import Path

from agentbench_readiness.assessment import read_assessment


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("job", type=Path)
args = parser.parse_args()
paths = sorted(args.job.glob("*/result.json"))
if not paths:
    parser.error("no trial result.json files found")
print(json.dumps([read_assessment(path.parent) for path in paths], indent=2))
