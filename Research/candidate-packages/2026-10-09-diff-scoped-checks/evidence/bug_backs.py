"""Bug backs for the 0.7.8 candidate, on a scratch copy only: put each fix back out, run the tests, record which
named checks turn red, then restore the payload file. Never touches the Earned Green working tree.

    python -B bug_backs.py <scratch copy with the payload installed> <scratch folder>

The scratch folder receives bugbacks.json; run_subset.py (beside this file) is copied there first."""
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

COPY = Path(sys.argv[1]).resolve()
HERE = Path(sys.argv[2]).resolve()
PKG = Path(__file__).resolve().parents[1]
PAYLOAD = PKG / "promotion" / "payload"
ORIG = PKG.parents[2]          # the Earned Green tree before promotion: the 0.7.7 files
shutil.copyfile(Path(__file__).with_name("run_subset.py"), HERE / "run_subset.py")
WF = "awbp/templates/ci/eg-required.yml"


def restore():
    for rel in (WF, "awbp/red_on_base.py", "awbp/tests/test_ci_templates.py", "awbp/tests/test_red_on_base.py"):
        shutil.copyfile(PAYLOAD / rel, COPY / rel)


def run_ci_subset():
    done = subprocess.run([sys.executable, "-B", str(HERE / "run_subset.py"), "awbp/tests", "test_diff_scoped"],
                          cwd=COPY, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          stdin=subprocess.DEVNULL, timeout=1800)
    return done.stdout


def run_rob():
    done = subprocess.run([sys.executable, "-B", "awbp/tests/test_red_on_base.py"], cwd=COPY, capture_output=True,
                          text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, timeout=1800)
    return done.stdout


def mutate_text(rel, old, new):
    path = COPY / rel
    text = path.read_text(encoding="utf-8")
    assert text.count(old) == 1, (rel, old[:80])
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def old_step(step_id):
    import yaml
    old = yaml.safe_load((ORIG / WF).read_text(encoding="utf-8"))
    return {s.get("id"): s for s in old["jobs"]["eg-required"]["steps"]}[step_id]["run"]


def new_step(step_id):
    import yaml
    new = yaml.safe_load((PAYLOAD / WF).read_text(encoding="utf-8"))
    return {s.get("id"): s for s in new["jobs"]["eg-required"]["steps"]}[step_id]["run"]


def indent(block):
    return "\n".join(("          " + line) if line else "" for line in block.rstrip("\n").split("\n")) + "\n"


def summarise(out):
    fails = [line[5:].split(" - ")[0] for line in out.splitlines() if line.startswith("FAIL")]
    tail = [line for line in out.splitlines() if re.search(r"\d+ passed", line)]
    return {"failed_checks": fails, "summary": tail[-1] if tail else out[-300:]}


MUTATIONS = [
    ("B1 red_on_base without NOT CHECKED (0.7.7 red_on_base.py)", "rob",
     lambda: shutil.copyfile(ORIG / "awbp/red_on_base.py", COPY / "awbp/red_on_base.py")),
    ("B2 dependency audit fails on every advisory in the head (no comparison with the base)", "ci",
     lambda: mutate_text(WF, "new = [row for row in head_rows if row not in unchecked\n"
                             "                     and not any(same(row, old) for old in base_rows)]",
                         "new = [row for row in head_rows if row not in unchecked]")),
    ("B3 requirements: the base is not audited, the head's result reused as the base's (R-078-01)", "ci",
     lambda: mutate_text(WF, "rows, error = audit_python(need_base(), b_mode, b_reqs, head=False)",
                         "rows, error = head_rows, None")),
    ("B4 a base that could not be audited passes silently (no NOT CHECKED status)", "ci",
     lambda: mutate_text(WF, '                      handle.write("status=not-checked\\n")\n',
                         '                      pass\n')),
    ("B5 aliases ignored: only the advisory id compared", "ci",
     lambda: mutate_text(WF, 'return a["package"] == b["package"] and bool(({a["id"]} | set(a["aliases"])) & ({b["id"]} | set(b["aliases"])))',
                         'return a["package"] == b["package"] and a["id"] == b["id"]')),
    ("B6 Node: a new advisory below high blocks too", "ci",
     lambda: mutate_text(WF, '"blocking": str(via.get("severity") or "").lower() in ("high", "critical")})',
                         '"blocking": True})')),
    ("B7 Semgrep scans the whole tree again (the 0.7.7 SAST step)", "ci",
     lambda: mutate_text(WF, indent(new_step("sast")), indent(old_step("sast")))),
    ("B8 red on base step without the exit 3 handling (the 0.7.7 step)", "ci",
     lambda: mutate_text(WF, indent(new_step("redbase")), indent(old_step("redbase")))),
    ("B9 Verdict ignores the status (NOT CHECKED shown as success)", "ci",
     lambda: mutate_text(WF, 'if [ "$outcome" = "success" ] && [ "$status" = "not-checked" ]; then',
                         'if false; then')),
    ("B10 pip-audit rows not deduplicated (one advisory listed per requirement file)", "ci",
     lambda: mutate_text(WF, "                      if key in seen:\n                          continue",
                         "                      if False:\n                          continue")),
    ("B11 environment: a package named on an added line of an install input is not judged new (R-078-03)", "ci",
     lambda: mutate_text(WF, 'new = [row for row in head_rows if row["package"] in named]', "new = []")),
    ("B12 environment: the caller workflow (eg-ci.yml, where the install command lives) is not an input (R-078-05)",
     "ci", lambda: mutate_text(WF, "queue = set(), list(seeds) + ([CALLER] if CALLER in files else [])",
                               "queue = set(), list(seeds)")),
    ("B13 environment: inputs not followed through -r, -c, -e, file: (only the files the command names)", "ci",
     lambda: mutate_text(WF, "queue += [f for f in resolve(ref, [folder, wd or \".\", \".\"]) if f not in inputs]",
                         "queue += []")),
    ("B14 uv: the head's lock exported with --frozen again, a stale lock exported silently (R-078-02)", "ci",
     lambda: mutate_text(WF, '"--locked" if head else "--frozen"', '"--frozen"')),
    ("B15 uv: a failed export not checked (R-078-05)", "ci",
     lambda: mutate_text(WF, "if done.returncode != 0 or not export.is_file():", "if False:")),
    ("B16 environment: an install command that names no file passes as unchanged", "ci",
     lambda: mutate_text(WF, "              if opaque:\n", "              if False:\n")),
    ("B17 environment: a changed input whose advisories are not named passes as already in the base", "ci",
     lambda: mutate_text(WF, "              if touched:\n                  return [], (",
                         "              if False:\n                  return [], (")),
    ("B18 the requirements alternative removed: requirements*.txt never chosen (R-078-05)", "ci",
     lambda: mutate_text(WF, '              if reqs:\n                  return "requirements", reqs',
                         '              if False:\n                  return "requirements", reqs')),
]


def main():
    results = []
    restore()
    base_ci = summarise(run_ci_subset())
    base_rob = summarise(run_rob())
    results.append({"mutation": "none (payload as built)", "ci": base_ci, "red_on_base": base_rob})
    for name, kind, apply in MUTATIONS:
        restore()
        apply()
        out = summarise(run_ci_subset() if kind == "ci" else run_rob())
        results.append({"mutation": name, "suite": "test_ci_templates diff-scoped area" if kind == "ci"
                        else "test_red_on_base", **out, "turned_red": bool(out["failed_checks"])})
        print(name, "->", len(out["failed_checks"]), "red", flush=True)
    restore()
    (HERE / "bugbacks.json").write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(json.dumps({"baseline_ci": base_ci["summary"], "baseline_rob": base_rob["summary"],
                      "all_red": all(r.get("turned_red") for r in results[1:])}))


if __name__ == "__main__":
    main()
