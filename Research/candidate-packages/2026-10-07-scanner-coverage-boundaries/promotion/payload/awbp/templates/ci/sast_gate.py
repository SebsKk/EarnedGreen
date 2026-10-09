#!/usr/bin/env python3
"""T3: block only on NEW high findings, that is high findings on lines the change added.

Shipped by Earned Green (awbp/templates/ci); copied to .earned-green/ci/ in a product
repository and run by the eg-required workflow after Semgrep and Bandit. Standard library only.

    python -B sast_gate.py --base <ref> [--semgrep semgrep.json] [--bandit bandit.json]

High means: Semgrep severity ERROR (or HIGH, CRITICAL in newer output); Bandit severity HIGH
with confidence MEDIUM or HIGH. Every other finding is printed as a NOTE line, never blocking:
new findings below high first, then existing high, then existing below high, at most NOTE_LIMIT
lines with a count of the rest (the scanner JSON lists every one). Why: at least 76 percent of warnings in vulnerable
functions were irrelevant (ISSTA 2024), so the gate looks at what the change wrote.

Suppressions: an added line with `nosec` or `nosemgrep` blocks unless the same line also
carries `eg-reason: <why>`, for example
    subprocess.run(cmd, shell=True)  # nosec B602  # eg-reason: cmd is a fixed literal list

What it cannot see: a new finding on an unchanged line caused by a change elsewhere (for
example new tainted input reaching an old sink), findings of rules not in the configs, and
anything when no base commit is known (first push): then it reports and does not block.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
# The words are split in this source so that the gate, installed into a repository, does not flag its own line.
SUPPRESS = re.compile(r"(#|//).*\b(nos" r"ec|nosem" r"grep)\b", re.I)
CODE_SUFFIXES = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
REASON = re.compile(r"eg-reason:\s*\S.{5,}", re.I)
SEMGREP_HIGH = {"ERROR", "HIGH", "CRITICAL"}
BANDIT_CONFIDENT = {"MEDIUM", "HIGH"}
NOTE_LIMIT = 50  # NOTE lines printed per run; the rest are counted (F-139b: no finding goes unlisted)


def norm(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def added_lines(root: Path, base: str) -> tuple[dict[str, set[int]], dict[tuple[str, int], str]]:
    out = subprocess.run(["git", "diff", "--unified=0", "--no-color", "--no-ext-diff", base, "HEAD"],
                         cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise SystemExit(f"sast gate: git diff against {base!r} failed: {out.stderr.strip()}")
    return parse_diff(out.stdout)


def parse_diff(diff: str) -> tuple[dict[str, set[int]], dict[tuple[str, int], str]]:
    lines: dict[str, set[int]] = {}
    text: dict[tuple[str, int], str] = {}
    current, next_line = None, 0
    for row in diff.splitlines():
        if row.startswith("+++ "):
            target = row[4:].strip()
            current = None if target == "/dev/null" else norm(target[2:] if target.startswith("b/") else target)
            continue
        m = HUNK.match(row)
        if m:
            next_line = int(m.group(1))
            continue
        if current and row.startswith("+") and not row.startswith("+++"):
            lines.setdefault(current, set()).add(next_line)
            text[(current, next_line)] = row[1:]
            next_line += 1
    return lines, text


def load(path: str | None, tool: str) -> dict | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"sast gate: {tool} output {path} is missing; the scanner did not run")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"sast gate: {tool} output {path} is not JSON: {exc}")



def semgrep_report_errors(data: object, scanner_exit: int | None) -> list[str]:
    """Reject an unusable report or a failed scan, while preserving per file coverage warnings."""
    if not isinstance(data, dict) or any(not isinstance(data.get(k), list) for k in ("results", "errors")):
        return ["Semgrep report must contain results and errors arrays"]
    if any(not isinstance(row, dict) for k in ("results", "errors") for row in data[k]):
        return ["Semgrep report contains a malformed result or error entry"]
    for row in data["results"]:
        extra, start, end = row.get("extra"), row.get("start"), row.get("end")
        if (not all(isinstance(row.get(k), str) and row[k].strip() for k in ("check_id", "path"))
                or not isinstance(extra, dict) or not isinstance(extra.get("severity"), str)
                or extra["severity"] not in
                {"INFO", "WARNING", "ERROR", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
                or not all(isinstance(pos, dict) and type(pos.get("line")) is int and pos["line"] > 0
                           for pos in (start, end)) or end["line"] < start["line"]):
            return ["Semgrep report contains a malformed result location or severity"]
        meta = extra.get("metadata")
        if meta is not None and not isinstance(meta, dict):
            return ["Semgrep report contains malformed result metadata"]
        cwe = (meta or {}).get("cwe")
        if cwe is not None and not isinstance(cwe, str) and not (
                isinstance(cwe, list) and all(isinstance(item, str) for item in cwe)):
            return ["Semgrep report contains malformed result CWE metadata"]
    errors = []
    for row in data["errors"]:
        path = row.get("path")
        if not isinstance(path, str) or not path.strip():
            errors.append("Semgrep reported a global scanner error")
    # Exit 3 can accompany errors in scanned files. Other failures cannot prove a completed scan.
    if scanner_exit not in (None, 0) and (scanner_exit != 3 or not data["errors"]):
        errors.append(f"Semgrep scanner exit {scanner_exit}")
    return errors


def semgrep_findings(data: dict | None) -> list[dict]:
    rows = []
    for r in (data or {}).get("results", []):
        extra = r.get("extra", {})
        meta = extra.get("metadata") or {}
        cwe = meta.get("cwe")
        rows.append({"tool": "semgrep", "rule": r.get("check_id", "?"), "path": norm(r.get("path", "")),
                     "start": int(r.get("start", {}).get("line", 0)), "end": int(r.get("end", {}).get("line", 0)),
                     "high": str(extra.get("severity", "")).upper() in SEMGREP_HIGH,
                     "cwe": cwe if isinstance(cwe, str) else ",".join(cwe or []),
                     "message": " ".join(str(extra.get("message", "")).split())[:200]})
    return rows


def semgrep_unverified(data: dict | None) -> list[str]:
    """Files Semgrep did not finish (a timeout or another per file error): their rules did not run, so a missing
    finding there proves nothing. Reported as unverified, never counted as clean."""
    rows = []
    for e in (data or {}).get("errors", []):
        kind = e.get("type")
        kind = kind[0] if isinstance(kind, list) and kind else kind
        path = e.get("path") or ""
        if path:
            rows.append(f"{norm(path)} [{kind or 'error'}]")
    return sorted(set(rows))


def bandit_report_errors(data: object, scanner_exit: int | None) -> list[str]:
    """Validate the pinned scanner report before treating it as completed coverage."""
    if not isinstance(data, dict) or any(not isinstance(data.get(k), list) for k in ("results", "errors")):
        return ["Bandit report must contain results and errors arrays"]
    if any(not isinstance(row, dict) for k in ("results", "errors") for row in data[k]):
        return ["Bandit report contains a malformed result or error entry"]
    for row in data["results"]:
        line, rng = row.get("line_number"), row.get("line_range")
        if (not isinstance(row.get("filename"), str) or not row["filename"].strip()
                or not isinstance(row.get("test_id"), str) or not row["test_id"].strip()
                or type(line) is not int or line <= 0
                or row.get("issue_severity") not in ("LOW", "MEDIUM", "HIGH", "UNDEFINED")
                or row.get("issue_confidence") not in ("LOW", "MEDIUM", "HIGH", "UNDEFINED")
                or not isinstance(row.get("issue_text"), str)
                or (rng is not None and (not isinstance(rng, list)
                    or any(type(n) is not int or n <= 0 for n in rng)))):
            return ["Bandit report contains a malformed result location or severity"]
        cwe = row.get("issue_cwe")
        if cwe is not None and (not isinstance(cwe, dict)
                or (cwe.get("id") is not None and type(cwe["id"]) is not int)):
            return ["Bandit report contains malformed result CWE metadata"]
    errors = []
    for row in data["errors"]:
        if not isinstance(row.get("filename"), str) or not row["filename"].strip():
            errors.append("Bandit reported a global scanner error")
    if scanner_exit not in (None, 0, 1):
        errors.append(f"Bandit scanner exit {scanner_exit}")
    if scanner_exit == 1 and not data["results"]:
        errors.append("Bandit finding exit without findings")
    return errors


def bandit_findings(data: dict | None) -> list[dict]:
    rows = []
    for r in (data or {}).get("results", []):
        rng = r.get("line_range") or [r.get("line_number", 0)]
        cwe = (r.get("issue_cwe") or {}).get("id")
        rows.append({"tool": "bandit", "rule": r.get("test_id", "?"), "path": norm(r.get("filename", "")),
                     "start": int(min(rng)), "end": int(max(rng)),
                     "high": r.get("issue_severity") == "HIGH" and r.get("issue_confidence") in BANDIT_CONFIDENT,
                     "cwe": f"CWE-{cwe}" if cwe else "", "message": str(r.get("issue_text", ""))[:200]})
    return rows


def judge(findings: list[dict], added: dict[str, set[int]], text: dict[tuple[str, int], str],
          have_base: bool) -> tuple[list[str], list[str]]:
    blocks, notes = [], []
    for f in findings:
        lines = added.get(f["path"], set())
        new = any(n in lines for n in range(f["start"], max(f["start"], f["end"]) + 1))
        label = f"{f['path']}:{f['start']} [{f['tool']} {f['rule']}{' ' + f['cwe'] if f['cwe'] else ''}] {f['message']}"
        if f["high"] and new and have_base:
            blocks.append(label)
        elif new:
            notes.append((0, "new medium " + label))
        elif f["high"]:
            notes.append((1, "existing high " + label))
        else:
            notes.append((2, "existing below high " + label))
    for (path, line), content in sorted(text.items()):
        if path.endswith(CODE_SUFFIXES) and SUPPRESS.search(content) and not REASON.search(content):
            blocks.append(f"{path}:{line} [suppression] nosec or nosemgrep added without 'eg-reason: <why>'")
    return blocks, [note for _, note in sorted(notes, key=lambda row: row[0])]


def annotate(level: str, label: str) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        loc, _, msg = label.partition(" ")
        path, _, line = loc.rpartition(":")
        print(f"::{level} file={path},line={line}::{msg}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Block on new high SAST findings only.")
    ap.add_argument("--root", default=".")
    ap.add_argument("--base", default="", help="base commit; empty means report only")
    ap.add_argument("--semgrep", help="semgrep --json output file")
    ap.add_argument("--bandit", help="bandit -f json output file")
    ap.add_argument("--semgrep-exit", type=int, help="Semgrep process exit code")
    ap.add_argument("--bandit-exit", type=int, help="Bandit process exit code")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    semgrep = load(a.semgrep, "semgrep")
    scanner_errors = semgrep_report_errors(semgrep, a.semgrep_exit) if a.semgrep else []
    if a.semgrep_exit is not None and not a.semgrep:
        scanner_errors.append("Semgrep scanner exit supplied without a report")
    if scanner_errors:
        for error in scanner_errors:
            print("UNVERIFIED " + error)
        print("sast gate: Semgrep scan failed; coverage is unverified")
        return 1
    bandit = load(a.bandit, "bandit")
    bandit_errors = bandit_report_errors(bandit, a.bandit_exit) if a.bandit else []
    if a.bandit_exit is not None and not a.bandit:
        bandit_errors.append("Bandit scanner exit supplied without a report")
    if bandit_errors:
        for error in bandit_errors:
            print("UNVERIFIED " + error)
        print("sast gate: Bandit scan failed; coverage is unverified")
        return 1
    findings = semgrep_findings(semgrep) + bandit_findings(bandit)
    have_base = bool(a.base.strip()) and set(a.base.strip()) != {"0"}
    added, text = added_lines(root, a.base) if have_base else ({}, {})
    blocks, notes = judge(findings, added, text, have_base)
    unverified = semgrep_unverified(semgrep)
    for u in unverified:
        print("UNVERIFIED " + u + ": Semgrep did not finish this file, so its rules were not applied")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::warning::sast gate: Semgrep did not finish {u}; that file is unverified")
    bandit_incomplete = sorted({norm(e["filename"]) for e in (bandit or {}).get("errors", [])})
    for path in bandit_incomplete:
        print(f"UNVERIFIED {path} [bandit]: Bandit did not finish this file, so its rules were not applied")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::warning::sast gate: Bandit did not finish {path}; that file is unverified")
    incomplete_paths = {norm(e["path"]) for e in (semgrep or {}).get("errors", []) if e.get("path")}
    incomplete_paths.update(bandit_incomplete)
    for n in notes[:NOTE_LIMIT]:
        print("NOTE " + n)
    if len(notes) > NOTE_LIMIT:
        print(f"NOTE and {len(notes) - NOTE_LIMIT} more finding(s) below blocking; the scanner JSON lists every one")
    for b in blocks:
        print("BLOCK " + b)
        annotate("error", b)
    if not have_base:
        print("sast gate: no base commit, so nothing counts as new; reporting only")
    print(f"sast gate: {len(findings)} finding(s), {len(blocks)} blocking (new high or bare suppression), "
          f"{len(notes)} reported only, {len(incomplete_paths)} file(s) unverified")
    return 1 if blocks else 0


if __name__ == "__main__":
    sys.exit(main())
