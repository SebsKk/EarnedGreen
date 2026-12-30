#!/usr/bin/env python3
"""One finding per weakness and place in the T3 SAST gate (awbp/templates/ci/sast_gate.py), owner ruling 2026-10-12:
findings of any rule or scanner with the same CWE on overlapping lines of one file are one finding (high if any is,
every rule named). A medium finding on an added line stays a note.

    python -B awbp/tests/test_sast_provenance.py

Each case is a small repository with a base commit and a change; the gate is fed findings in the documented Semgrep
JSON shape on the changed line, as CI does. The proof that once cleared injection findings is gone; what replaced it
is in test_sast_policy.py.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
GATE = TESTS.parent / "templates" / "ci" / "sast_gate.py"
PY = sys.executable
PASS: list[str] = []
FAIL: list[str] = []
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
ENV.pop("GITHUB_ACTIONS", None)


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=180)


def git(repo: Path, *args: str) -> str:
    out = run(["git", "-c", "user.name=eg-test", "-c", "user.email=eg-test@example.invalid", "-c",
               "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=repo)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr}")
    return out.stdout.strip()


MARK = "FLAGGED"  # the comment that marks the flagged line, in any language


def case(tmp: Path, name: str, files: dict[str, str], cwe: str = "CWE-89: SQL Injection", severity: str = "ERROR",
         flagged: str | None = None, extra: list[dict] | None = None):
    """A repository whose change adds `files`; the finding sits on the line marked # FLAGGED (in `flagged`, or the
    first file holding the mark). Returns the gate's output."""
    repo = tmp / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "change")
    rel = flagged or next(r for r, t in files.items() if MARK in t)
    line = next(i for i, t in enumerate(files[rel].splitlines(), 1) if MARK in t)
    results = [{"check_id": "fictional.injection", "path": rel, "start": {"line": line}, "end": {"line": line},
                "extra": {"severity": severity, "message": "string handed to an interpreter",
                          "metadata": {"cwe": [cwe]}}}] + (extra or [])
    (tmp / f"{name}.json").write_text(json.dumps({"results": results, "errors": []}), encoding="utf-8")
    return run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / f"{name}.json")], cwd=repo)


def blocks(out) -> bool:
    return out.returncode == 1 and "BLOCK " in out.stdout


def test_medium(tmp: Path) -> None:
    files = {"app/db.py": "import hashlib\n\n\ndef h(t):\n    return hashlib.md5(t)  # FLAGGED\n"}
    out = case(tmp, "s3", files, severity="WARNING")
    check("a medium finding stays a plain new medium note", out.returncode == 0 and "new medium" in out.stdout, out.stdout)


def test_merge(tmp: Path) -> None:
    files = {"app/db.py": "import hashlib\n\n\ndef h(t):\n    return hashlib.md5(t)  # FLAGGED\n"}
    line = 5

    def row(rule, sev, cwe, start=line, end=line):
        return {"check_id": rule, "path": "app/db.py", "start": {"line": start}, "end": {"line": end},
                "extra": {"severity": sev, "message": f"msg {rule}", "metadata": {"cwe": [cwe]}}}

    out = case(tmp, "m1", files, cwe="CWE-327: weak hash", severity="WARNING",
               extra=[row("second.rule", "ERROR", "CWE-327: weak hash")])
    block_lines = [ln for ln in out.stdout.splitlines() if ln.startswith("BLOCK ")]
    check("two rules, one weakness, one line: one BLOCK naming both, high wins, message of the high one",
          len(block_lines) == 1 and "fictional.injection" in block_lines[0] and "second.rule" in block_lines[0]
          and "msg second.rule" in block_lines[0] and "NOTE new medium" not in out.stdout, out.stdout)
    out = case(tmp, "m2", files, cwe="CWE-327: weak hash", extra=[row("other.rule", "ERROR", "CWE-79: XSS")])
    check("two weaknesses on one line stay two findings", out.stdout.count("BLOCK ") == 2, out.stdout)
    out = case(tmp, "m3", files, cwe="CWE-327: weak hash",
               extra=[row("range.rule", "ERROR", "CWE-327", start=line - 1, end=line)])
    check("overlapping line ranges of one weakness merge", out.stdout.count("BLOCK ") == 1, out.stdout)
    out = case(tmp, "m4", files, cwe="CWE-327: weak hash",
               extra=[row("far.rule", "ERROR", "CWE-327", start=1, end=2)])
    check("the same weakness on separate lines stays separate", out.stdout.count("BLOCK ") + out.stdout.count(
        "NOTE ") >= 2 and "far.rule" in out.stdout and "fictional.injection" in out.stdout, out.stdout)
    nocwe = {"check_id": "no.cwe", "path": "app/db.py", "start": {"line": line}, "end": {"line": line},
             "extra": {"severity": "ERROR", "message": "m"}}
    out = case(tmp, "m5", files, cwe="CWE-327: weak hash", extra=[nocwe])
    check("a finding without a CWE is never merged", out.stdout.count("BLOCK ") == 2, out.stdout)
    out = case(tmp, "m6", files, cwe="CWE-327: weak hash", extra=[row("second.rule", "ERROR", "CWE-327: weak hash")])
    check("the summary still counts every scanner finding", "2 finding(s)" in out.stdout, out.stdout)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-sast-prov-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for name, fn in (("medium", test_medium), ("merge", test_merge)):
            area = tmp / name
            area.mkdir()
            try:
                fn(area)
            except Exception as exc:  # a crash in one area is a failure, not a silent stop
                check(f"{name} area ran without crashing", False, repr(exc))
    for row in FAIL:
        print("FAIL " + row)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
