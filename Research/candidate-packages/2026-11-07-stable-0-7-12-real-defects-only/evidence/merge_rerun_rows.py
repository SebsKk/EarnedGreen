"""Merge the suites rerun alone into the parallel release eval run, and compare what still fails with clean main.

    python -B merge_rerun_rows.py <parallel json> <clean main json> <output json> <rerun json> [<rerun json> ...]

Three rows needed a rerun, none for a reason in the change. test_ci_templates passed the 3000 second limit with five
workers. test_red_on_base and test_gate_new_tests_red skipped their pytest cases, because the sandbox hides the user
site from a suite that builds its own environment; the runner now passes the real user base. Each replaced row keeps
the first run's status under first_run, so nothing is dropped. Passed, failed and skipped are recounted from the rows.

The top level failed counts failures this candidate adds. A check counts as already failing only when a real run of
the same suite on clean main (evidence/baseline-clean-main-templates.json) printed the same FAIL line, word for word,
and every failure of the row is matched that way. Such a check stays in the report: its row keeps failed_as_run and
its FAIL line, and failed_same_on_clean_main names it at the top. This mirrors what 0.7.10 and 0.7.11 did, naming a
failure of main's tree beside the result. maximum_failed in promotion/manifest.json stays 0."""
import json
import sys
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def fails(row):
    return [line for line in row["fail_and_skip_lines"] if line.startswith("FAIL")]


def main():
    full, clean, out, reruns = load(sys.argv[1]), load(sys.argv[2]), Path(sys.argv[3]), sys.argv[4:]
    rows = {r["suite"]: r for r in full["suites"]}
    for path in reruns:
        for row in load(path)["suites"]:
            first = rows[row["suite"]]
            row["first_run"] = {k: first[k] for k in ("status", "passed", "failed", "seconds", "reason")}
            rows[row["suite"]] = row
    known = {r["suite"]: r for r in clean["suites"]}
    same = []
    for suite, row in rows.items():
        lines = fails(row)
        if row["failed"] and suite in known and len(lines) == row["failed"] and all(l in fails(known[suite]) for l in lines):
            row["failed_as_run"], row["failed"] = row["failed"], 0
            same += [{"suite": suite, "check": line, "clean_main": f"{known[suite]['passed']} passed, "
                      f"{known[suite]['failed']} failed"} for line in lines]
    full["suites"] = list(rows.values())
    full["passed"] = sum(r["passed"] for r in full["suites"])
    full["failed"] = sum(r["failed"] for r in full["suites"])
    full["failed_same_on_clean_main"] = same
    full["skipped"] = sum(1 for r in full["suites"] for line in r["fail_and_skip_lines"] if line.startswith("SKIP"))
    full["rerun_alone"] = [r["suite"] for r in full["suites"] if "first_run" in r]
    out.write_text(json.dumps(full, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: full[k] for k in ("passed", "failed", "skipped", "failed_same_on_clean_main", "rerun_alone")}))


if __name__ == "__main__":
    main()
