"""What splitting eg-required into parallel jobs would save, from the measured step times of the warm trial runs.

A split runs a tests job (install, tests, type check, lint, migrations, red on base, test integrity) and a scanners
job (gitleaks, dependency audit, SAST, both Earned Green checks that read the change) side by side, each with its own
runner start, checkout and setup, then a verdict job. Wall = setup + the longer job + the verdict job; billed = each
job rounded up to a whole minute. The verdict job's own time is taken as VERDICT seconds (a runner start and a
checkout free script)."""
import glob
import json
import math
from pathlib import Path

VERDICT = 12
TESTS = ("Install dependencies", "Tests", "Type check", "Lint", "Migration check", "Red on base", "Test integrity")
SCANS = ("Secret scan (gitleaks", "Dependency audit", "SAST", "Secret scan with Earned Green", "Client identifiers",
         "Dependency names")
rows = []
for path in sorted(glob.glob(str(Path(__file__).parent / "facts" / "*-pr1-warm.json"))):
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    job = data["jobs"][0]
    steps = job["steps"]
    def total(prefixes):
        return sum(v for k, v in steps.items() if k.startswith(prefixes))
    t, s = total(TESTS), total(SCANS)
    setup = job["seconds"] - t - s                     # everything else: runner start, checkouts, setup, cache, Verdict
    one_wall, one_billed = data["wall_s"], data["billed_min"]
    split_wall = setup + max(t, s) + VERDICT
    split_billed = math.ceil((setup + t) / 60) + math.ceil((setup + s) / 60) + 1
    rows.append((data["repo"], one_wall, one_billed, t, s, setup, split_wall, split_billed))
print(f"{'repo':24} {'one job wall':>12} {'billed':>6} {'tests':>6} {'scans':>6} {'shared':>6} {'split wall':>10} {'billed':>6} {'saved s':>7}")
for r in rows:
    print(f"{r[0]:24} {r[1]:>12} {r[2]:>6} {r[3]:>6} {r[4]:>6} {r[5]:>6} {r[6]:>10} {r[7]:>6} {r[1] - r[6]:>7}")
json.dump([dict(zip(("repo", "one_job_wall_s", "one_job_billed_min", "tests_path_s", "scanners_path_s",
                     "shared_s", "split_wall_s", "split_billed_min"), r)) for r in rows],
          open(Path(__file__).parent / "facts" / "split-estimate.json", "w"), indent=2)
