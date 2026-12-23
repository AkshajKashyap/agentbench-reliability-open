"""Compare both verifiers against the reference and each single-defect patch."""

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
TASK = ROOT / "tasks" / "transaction-ledger"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="new directory for the run and raw logs")
    parser.add_argument(
        "--mutants", type=Path, default=ROOT / "experiment" / "mutants",
        help="directory of patches to apply independently to the reference",
    )
    args = parser.parse_args()
    patches = sorted(args.mutants.resolve().glob("*.patch"))
    if not patches:
        parser.error(f"no patches found in {args.mutants}")
    output = args.output.resolve()
    output.mkdir(parents=True)

    candidates = [("reference", None)] + [(file.stem, file) for file in patches]
    summary = {}
    for name, patch in candidates:
        case = output / name
        case.mkdir()
        candidate = case / "ledger.py"
        shutil.copyfile(TASK / "solution" / "ledger.py", candidate)
        if patch is not None:
            subprocess.run(["patch", "--batch", "--fuzz=0", str(candidate), str(patch)], check=True)
        result = subprocess.run(
            [sys.executable, str(TASK / "tests" / "verify.py"), str(candidate), str(case)]
        )
        if result.returncode:
            sys.exit(f"Cannot grade {name}. Inspect {case}.")
        summary[name] = json.loads((case / "reward.json").read_text())

    (output / "comparison.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(f"{'Candidate':<25} {'Unit':>6} {'Properties':>10}")
    for name, rewards in summary.items():
        unit = "pass" if rewards["unit"] else "fail"
        properties = "pass" if rewards["properties"] else "fail"
        print(f"{name:<25} {unit:>6} {properties:>10}")
    if summary["reference"]["reward"] != 1:
        sys.exit("The reference must pass both suites.")


if __name__ == "__main__":
    main()
