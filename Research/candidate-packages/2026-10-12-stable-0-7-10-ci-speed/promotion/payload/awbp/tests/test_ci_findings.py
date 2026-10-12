#!/usr/bin/env python3
"""Tests for awbp/ci_findings.py (inline results of eg-required, 0.7.10) and awbp/eg_test_selection.py.

    python -B awbp/tests/test_ci_findings.py

Each tool's output is a fixture in the shape the tool writes it (gitleaks' JSON report, Semgrep's and Bandit's JSON,
the Earned Green tools' text lines as their code prints them). The selection plugin runs under the real pytest on a
temporary repository, with the known failing tests plugin loaded the way the product repositories load it.
Every check runs in a temporary folder.
"""
from __future__ import annotations

import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
sys.path.insert(0, str(AWBP))
import ci_findings as F  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
# PYTHONPATH is kept and extended, never replaced: run_all.py puts the user site folder there when it moves APPDATA.
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8",
                          env={**ENV, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com",
                               "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@example.com"})
    return done.stdout.strip()


def repo_with_change(tmp: Path) -> tuple[Path, str]:
    repo = tmp / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")
    (repo / "app.py").write_text("a = 1\nb = 2\n", encoding="utf-8", newline="\n")
    (repo / "old.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "app.py").write_text("a = 1\nb = 2\nc = eval(input())\n", encoding="utf-8", newline="\n")
    git(repo, "commit", "-q", "-am", "change")
    return repo, base


# Outputs in the shapes the tools write.
# gitleaks --redact writes its redacted placeholder in the secret field; ci_findings never reads that field.
GITLEAKS = [{"File": "settings.py", "StartLine": 4, "RuleID": "aws-access-token", "Description": "AWS key"}]
SEMGREP = {"results": [
    {"check_id": "hermes-eval", "path": "app.py", "start": {"line": 3}, "extra": {"severity": "ERROR", "message": "eval"}},
    {"check_id": "py-style", "path": "app.py", "start": {"line": 2}, "extra": {"severity": "WARNING", "message": "old line"}},
    {"check_id": "py-new", "path": "app.py", "start": {"line": 3}, "extra": {"severity": "WARNING", "message": "medium new"}}],
    "errors": []}
BANDIT = {"results": [{"filename": "./old.py", "line_number": 1, "test_id": "B101", "issue_text": "assert",
                       "issue_severity": "LOW", "issue_confidence": "HIGH"}], "errors": []}
SAST_LOG = "NOTE new medium app.py:3 [semgrep py-new] medium new\nBLOCK app.py:3 [semgrep hermes-eval] eval\n"
EGSECRETS_LOG = ("BLOCK config/prod.py: line 12: aws-access-key ([secret 1a2b3c])\n"
                 "WARN  docs/notes.md: line 3: user-home-path ([personal 9f])\n"
                 "ALLOWED tests/fake.py: line 1: aws-access-key ([secret 77]): fictional\n"
                 "WARN  NOT CHECKED something\nsecret scan (diff): FAIL\n")
INTEGRITY_LOG = ("test integrity: FAIL  head HEAD against merge base abc of base\n"
                 "  FAIL assertion-removed: tests/test_a.py:7: an assertion was removed\n"
                 "  WARN skip-added: tests/test_b.py: a skip was added\n")
CLIENT_LOG = "WARN  app/routes.py:9: client-name Acme: a listed client\nclient identifiers (diff): PASS with 1 warning\n"
DEPNAMES_LOG = "BLOCK requirements.txt:2: pypi package reqeusts: missing: not on PyPI\n"


def write_outputs(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "gitleaks.json").write_text(json.dumps(GITLEAKS), encoding="utf-8")
    (folder / "sast.log").write_text(SAST_LOG, encoding="utf-8")
    (folder / "egsecrets.log").write_text(EGSECRETS_LOG, encoding="utf-8")
    (folder / "integrity.log").write_text(INTEGRITY_LOG, encoding="utf-8")
    (folder / "clientids.log").write_text(CLIENT_LOG, encoding="utf-8")
    (folder / "depnames.log").write_text(DEPNAMES_LOG, encoding="utf-8")


def run_main(repo: Path, folder: Path, sarif: Path, base: str, annotate: bool = True, scanners: bool = True) -> str:
    args = ["--dir", str(folder), "--sarif-dir", str(sarif), "--base", base]
    if scanners:
        args += ["--semgrep", str(repo / "semgrep.json"), "--bandit", str(repo / "bandit.json")]
    buffer = io.StringIO()
    old = os.getcwd()
    os.chdir(repo)
    try:
        with redirect_stdout(buffer):
            F.main(args + (["--annotate"] if annotate else []))
    finally:
        os.chdir(old)
    return buffer.getvalue()


def test_findings(tmp: Path) -> None:
    repo, base = repo_with_change(tmp)
    (repo / "semgrep.json").write_text(json.dumps(SEMGREP), encoding="utf-8")
    (repo / "bandit.json").write_text(json.dumps(BANDIT), encoding="utf-8")
    folder, sarif = tmp / "findings", tmp / "sarif"
    write_outputs(folder)
    out = run_main(repo, folder, sarif, base)
    notes = [line for line in out.splitlines() if line.startswith("::")]
    check("gitleaks finding annotated as an error with its file and line",
          any(line.startswith("::error file=settings.py,line=4,") for line in notes), notes)
    check("the gitleaks annotation says the value is redacted and names the rule, never a value",
          any(line.startswith("::error file=settings.py,") and "aws-access-token" in line and "(redacted)" in line
              for line in notes), notes)
    check("Earned Green secret scan BLOCK is an error annotation, WARN a warning",
          any("::error file=config/prod.py,line=12," in line for line in notes)
          and any("::warning file=docs/notes.md,line=3," in line for line in notes), notes)
    check("an ALLOWED secret scan row and NOT CHECKED lines are not findings",
          not any("tests/fake.py" in line for line in notes) and not any("something" in line for line in notes), notes)
    check("test integrity FAIL with a line is an error annotation",
          any("::error file=tests/test_a.py,line=7," in line for line in notes), notes)
    check("test integrity WARN without a line is not annotated (needs a line)",
          not any("tests/test_b.py" in line for line in notes), notes)
    check("Semgrep: the medium finding on an added line is a warning annotation",
          any(line.startswith("::warning file=app.py,line=3,") and "medium new" in line for line in notes), notes)
    check("Semgrep: the blocking finding the gate already annotated is not annotated again",
          not any(line.startswith("::error file=app.py,line=3,") for line in notes), notes)
    check("Semgrep and Bandit findings on lines the change did not add are not annotated",
          not any("old line" in line for line in notes) and not any("old.py" in line for line in notes), notes)
    check("client identifiers and dependency names (they annotate themselves) are not annotated again",
          not any("routes.py" in line or "requirements.txt" in line for line in notes), notes)
    names = sorted(p.name for p in sarif.glob("*.sarif"))
    check("one SARIF file per scanner", names == sorted(f"{t}.sarif" for t in F.TOOLS), names)
    data = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sarif.glob("*.sarif")}
    check("SARIF files are version 2.1.0 with one run and a tool name",
          all(d["version"] == "2.1.0" and len(d["runs"]) == 1 and d["runs"][0]["tool"]["driver"]["name"] == k
              for k, d in data.items()))
    check("SARIF holds every finding, also the ones not annotated (Semgrep 3, Bandit 1, client identifiers 1)",
          len(data["semgrep"]["runs"][0]["results"]) == 3 and len(data["bandit"]["runs"][0]["results"]) == 1
          and len(data["client-identifiers"]["runs"][0]["results"]) == 1
          and len(data["dependency-names"]["runs"][0]["results"]) == 1, {k: len(d["runs"][0]["results"]) for k, d in data.items()})
    bandit_loc = data["bandit"]["runs"][0]["results"][0]["locations"][0]["physicalLocation"]
    check("SARIF paths are relative without ./ and carry the line",
          bandit_loc == {"artifactLocation": {"uri": "old.py"}, "region": {"startLine": 1}}, bandit_loc)
    integ = data["test-integrity"]["runs"][0]["results"]
    check("SARIF keeps a finding without a line (no region)", any("region" not in r["locations"][0]["physicalLocation"]
                                                                  for r in integ), integ)
    check("the summary line counts findings and annotations", "inline results: " in out and "annotated" in out, out[-300:])

    # No base: Semgrep and Bandit findings are not annotated (no added lines), the rest is.
    out = run_main(repo, folder, tmp / "sarif-nobase", "")
    check("without a base no Semgrep finding is annotated", "medium new" not in "".join(
        line for line in out.splitlines() if line.startswith("::")), out[-400:])

    # Missing inputs: nothing to read is not an error.
    empty = tmp / "empty"
    empty.mkdir()
    out = run_main(repo, empty, tmp / "sarif-empty", base, scanners=False)
    check("no outputs at all: no annotation, no SARIF file, exit without error",
          "::" not in out and not list((tmp / "sarif-empty").glob("*.sarif")), out)
    out = run_main(repo, folder, tmp / "sarif-noannot", base, annotate=False)
    check("without --annotate only SARIF is written", "::" not in out and list((tmp / "sarif-noannot").glob("*.sarif")))

    # The cap: GitHub shows 10 errors and 10 warnings per step; the rest go to the log.
    many = tmp / "many"
    many.mkdir()
    (many / "gitleaks.json").write_text(json.dumps([{"File": f"f{i}.py", "StartLine": i + 1, "RuleID": "r"}
                                                     for i in range(25)]), encoding="utf-8")
    (many / "egsecrets.log").write_text("".join(f"WARN  w{i}.md:{i + 1}: kind: why\n" for i in range(13)), encoding="utf-8")
    out = run_main(repo, many, tmp / "sarif-many", base, scanners=False)
    errors = [line for line in out.splitlines() if line.startswith("::error")]
    warnings = [line for line in out.splitlines() if line.startswith("::warning")]
    listed = [line for line in out.splitlines() if line.startswith("  error ") or line.startswith("  warning ")]
    check("cap: 10 error and 10 warning annotations, the other 18 listed in the log",
          len(errors) == 10 and len(warnings) == 10 and len(listed) == 18 and "at most 10" in out,
          (len(errors), len(warnings), len(listed)))
    gl = json.loads((tmp / "sarif-many" / "gitleaks.sarif").read_text(encoding="utf-8"))
    check("cap: SARIF still holds all 25 gitleaks findings", len(gl["runs"][0]["results"]) == 25)
    # Annotation text is escaped (a newline or a % cannot break the workflow command).
    line = io.StringIO()
    F.annotate([F.finding("gitleaks", "error", "a,b:c.py", 3, "r", "50% done\nnext")], out=lambda s: line.write(s))
    check("annotation properties and message are escaped",
          line.getvalue().startswith("::error file=a%2Cb%3Ac.py,line=3,") and "50%25 done next" in line.getvalue(),
          line.getvalue())


def test_real_secret_scan(tmp: Path) -> None:
    """R-0710-06: the Earned Green secret scan's own output, on a planted fictional key, becomes an annotation."""
    repo = tmp / "scan"
    repo.mkdir()
    git(repo, "init", "-q")
    git(repo, "config", "core.autocrlf", "false")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    fake = "AK" + "IA" + "QWERTYUIOPASDFGH"            # an AWS key id shape, built here so no scanner flags this file
    (repo / "settings.py").write_text(f"x = 1\nKEY = '{fake}'\n", encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "planted")
    scan = subprocess.run([sys.executable, "-B", str(AWBP / "secret_scan.py"), "--diff", base], cwd=repo,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=ENV, timeout=300)
    folder = tmp / "scan-findings"
    folder.mkdir()
    (folder / "egsecrets.log").write_text(scan.stdout, encoding="utf-8")
    out = run_main(repo, folder, tmp / "scan-sarif", base, scanners=False)
    notes = [line for line in out.splitlines() if line.startswith("::")]
    check("the real secret scan blocks the planted key (precondition)", scan.returncode == 1
          and "settings.py" in scan.stdout, scan.stdout[-400:])
    check("the real secret scan output becomes an error annotation on settings.py line 2",
          any(line.startswith("::error file=settings.py,line=2,") for line in notes), (notes, scan.stdout[-300:]))
    check("the planted value never reaches the annotation or the log", fake not in out, out[-300:])
    sarif = json.loads((tmp / "scan-sarif" / "eg-secret-scan.sarif").read_text(encoding="utf-8"))
    check("eg-secret-scan.sarif holds the finding", len(sarif["runs"][0]["results"]) == 1, sarif["runs"][0]["results"])


def test_escaping_over_the_cap(tmp: Path) -> None:
    """R-0710-08: a file name with a newline and a workflow command in it is escaped past the cap too."""
    (tmp / "esc").mkdir()
    repo, base = repo_with_change(tmp / "esc")
    folder = tmp / "esc-findings"
    folder.mkdir()
    rows = [{"File": f"f{i:02d}.py", "StartLine": 1, "RuleID": "r"} for i in range(12)]
    rows.append({"File": "zz\n::error file=x.py,line=1::fake%0A", "StartLine": 2, "RuleID": "r"})
    (folder / "gitleaks.json").write_text(json.dumps(rows), encoding="utf-8")
    out = run_main(repo, folder, tmp / "esc-sarif", base, scanners=False)
    lines = out.splitlines()
    check("past the cap a file name cannot start a workflow command line",
          not any(line.startswith("::error file=x.py") for line in lines)
          and any("zz%0A" in line for line in lines), lines[-4:])


def test_selection_plugin(tmp: Path) -> None:
    try:
        import pytest  # noqa: F401
    except ImportError:
        SKIPS.append("pytest not installed: the selection plugin was not run")
        return
    probe = subprocess.run([sys.executable, "-m", "pytest", "--version"], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", env=ENV, timeout=120)
    if probe.returncode != 0:          # run_all's sandbox can leave pytest importable but unable to start
        SKIPS.append("pytest cannot run under this interpreter here, so the selection plugin was not run "
                     f"({(probe.stderr or probe.stdout).strip().splitlines()[-1:]})")
        return
    repo = tmp / "sel"
    (repo / "tests").mkdir(parents=True)
    (repo / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    (repo / "tests" / "test_b.py").write_text("def test_b():\n    assert False\n\ndef test_known():\n    assert False\n",
                                             encoding="utf-8")
    ci = repo / ".earned-green" / "ci"
    ci.mkdir(parents=True)
    shutil.copy2(AWBP / "templates" / "ci" / "eg_known_failures.py", ci / "eg_known_failures.py")
    (repo / ".earned-green" / "known-failing-tests.txt").write_text(
        "tests/test_b.py::test_known | F-1 | Owner | fails on master\n", encoding="utf-8")
    plugin_dir = tmp / "site"
    plugin_dir.mkdir()
    shutil.copy2(AWBP / "eg_test_selection.py", plugin_dir / "eg_test_selection.py")
    picked = tmp / "picked.txt"

    def pytest_run(selected: list[str] | None, *extra: str) -> subprocess.CompletedProcess:
        env = {**ENV, "PYTHONPATH": os.pathsep.join(p for p in (str(plugin_dir), str(ci), ENV.get("PYTHONPATH")) if p)}
        env.pop("EG_TEST_SELECTION_FILE", None)
        args = []
        if selected is not None:
            picked.write_text("".join(str((repo / s).resolve()) + "\n" for s in selected), encoding="utf-8")
            env["EG_TEST_SELECTION_FILE"] = str(picked)
            env["PYTEST_ADDOPTS"] = "-p eg_test_selection"
        return subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-p", "eg_known_failures",
                               *extra, "tests", *args], cwd=repo, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=300)

    out = pytest_run(None)
    check("without a selection the failing test_b fails the run (the plugin is not loaded)", out.returncode == 1,
          out.stdout[-400:])
    out = pytest_run(["tests/test_a.py"])
    check("selection of test_a.py: test_b.py is deselected and the run passes",
          out.returncode == 0 and "1 passed" in out.stdout and "deselected" in out.stdout
          and "eg test selection: 1 test(s) run" in out.stdout, out.stdout[-600:])
    check("the known failing plugin does not call the deselected listed test missing", "does not exist" not in out.stdout,
          out.stdout[-400:])
    out = pytest_run(["tests/test_b.py"])
    check("selection of test_b.py: its new failure still fails the run, the listed one is an expected failure",
          out.returncode == 1 and "1 failed" in out.stdout and "xfailed" in out.stdout, out.stdout[-600:])
    out = pytest_run(["tests/test_missing.py"])
    check("a selection that leaves no test in this run keeps pytest's exit 5 (the workflow then runs every test, "
          "R-0710-04)", out.returncode == 5
          and "deselected" in out.stdout, (out.returncode, out.stdout[-400:]))
    picked.write_text("", encoding="utf-8")
    env = {**ENV, "PYTHONPATH": os.pathsep.join(p for p in (str(plugin_dir), ENV.get("PYTHONPATH")) if p),
           "PYTEST_ADDOPTS": "-p eg_test_selection"}
    env.pop("EG_TEST_SELECTION_FILE", None)
    done = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests/test_a.py"], cwd=repo,
                          env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    check("loaded without EG_TEST_SELECTION_FILE the plugin changes nothing", done.returncode == 0 and "deselected"
          not in done.stdout, done.stdout[-300:])


def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="eg-ci-findings-"))
    try:
        test_findings(tmp)
        test_real_secret_scan(tmp)
        test_escaping_over_the_cap(tmp)
        test_selection_plugin(tmp)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in SKIPS:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
