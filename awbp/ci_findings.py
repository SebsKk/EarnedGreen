#!/usr/bin/env python3
"""Inline results for the eg-required workflow: annotations on the pull request and one SARIF file per scanner.

    python -B awbp/ci_findings.py --dir <folder of scanner outputs> --sarif-dir <folder> [--base <commit>]
                                  [--semgrep semgrep.json] [--bandit bandit.json] [--annotate] [--notice-out file]

Reads what the workflow's steps left behind and changes no verdict (exit 0 unless the arguments are wrong):
  gitleaks.json           gitleaks --report-format json (the secret itself is redacted by gitleaks)
  semgrep.json, bandit.json  the scanners' JSON reports from the SAST step
  sast.log                the SAST gate's log: its BLOCK lines are already annotations
  egsecrets.log           Earned Green's secret scan: BLOCK and WARN lines with path:line
  integrity.log           test integrity: FAIL and WARN lines with path:line
  clientids.log           client identifiers: BLOCK and WARN lines (the step annotates them itself)
  depnames.log            dependency names: BLOCK and WARN lines (the step annotates them itself)

Every finding with a file goes into <sarif-dir>/<scanner>.sarif (SARIF 2.1.0). With --annotate, every finding with
a file and a line that no step annotated already is printed as ::error (blocking) or ::warning (the rest). Semgrep
and Bandit findings are annotated only on lines the change adds (they are judged on those lines). GitHub shows at
most 10 error and 10 warning annotations per step (docs: Checks API, annotations); the rest are printed in the log
as plain lines. With --notice-out, the findings that stopped the run go to that file as one line of JSON, for
ci_notify.py: only check, rule, path and line, never a message, because a message can quote the secret or the client
name it found. tests.log gives the failing tests. Missing inputs are skipped. Standard library only.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

# GitHub Actions: "limited to 10 warning annotations and 10 error annotations per step".
CAP = 10
SARIF_SCHEMA = "https://json.schemastore.org/sarif-2.1.0.json"
# Lines the Earned Green tools print for one finding: LEVEL path:line: message (WARN is padded to five letters).
# The secret scan prints "path: line N: pattern (fingerprint)"; client identifiers and dependency names print
# "path:N: message" (R-0710-06).
EG_LINE = re.compile(r"^(BLOCK|WARN) +(?!NOT CHECKED)([^\s:][^:]*?)(?::(\d+)|: line (\d+)): (.*)$")
# Test integrity: two spaces, FAIL or WARN, the rule, then path:line or path, then the message.
INTEGRITY_LINE = re.compile(r"^\s+(FAIL|WARN) ([\w.-]+): ([^\s:][^:]*?)(?::(\d+))?: (.*)$")
# The SAST gate's blocking lines (it annotates them itself).
GATE_BLOCK = re.compile(r"^BLOCK ([^\s:][^:]*):(\d+) \[(\w+) ([^\s\]]+)")
TOOLS = ("gitleaks", "semgrep", "bandit", "eg-secret-scan", "test-integrity", "client-identifiers", "dependency-names")
# The Verdict's name for each tool's check.
CHECK_OF = {"gitleaks": "SECRETS", "semgrep": "SAST", "bandit": "SAST", "eg-secret-scan": "EGSECRETS",
            "test-integrity": "INTEGRITY", "client-identifiers": "CLIENTIDS", "dependency-names": "DEPNAMES"}
NOTICE_CAP = 100


def _read(path: Path) -> str:
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def _json(path: Path | None):
    if not path:
        return None
    text = _read(path)
    try:
        return json.loads(text) if text.strip() else None
    except ValueError:
        return None


def _norm(path: str) -> str:
    path = path.replace("\\", "/")
    return path[2:] if path.startswith("./") else path


def finding(tool, level, path, line, rule, message, annotated=False):
    return {"tool": tool, "level": level, "path": _norm(path), "line": int(line) if line else 0,
            "rule": rule or tool, "message": " ".join(str(message).split()), "annotated": annotated}


def gitleaks(data) -> list[dict]:
    rows = []
    for row in data if isinstance(data, list) else []:
        if isinstance(row, dict) and row.get("File"):
            rows.append(finding("gitleaks", "error", row["File"], row.get("StartLine"), row.get("RuleID"),
                                f"gitleaks {row.get('RuleID', '')}: {row.get('Description', 'a secret')} (redacted)"))
    return rows


def semgrep(data) -> list[dict]:
    rows = []
    for row in (data or {}).get("results", []) if isinstance(data, dict) else []:
        extra = row.get("extra") or {}
        high = str(extra.get("severity", "")).upper() == "ERROR"
        rows.append(finding("semgrep", "error" if high else "warning", row.get("path", ""),
                            (row.get("start") or {}).get("line"), row.get("check_id"),
                            f"semgrep {row.get('check_id', '')}: {extra.get('message', '')}"))
    return [r for r in rows if r["path"]]


def bandit(data) -> list[dict]:
    rows = []
    for row in (data or {}).get("results", []) if isinstance(data, dict) else []:
        high = row.get("issue_severity") == "HIGH" and row.get("issue_confidence") in ("HIGH", "MEDIUM")
        rows.append(finding("bandit", "error" if high else "warning", row.get("filename", ""), row.get("line_number"),
                            row.get("test_id"), f"bandit {row.get('test_id', '')}: {row.get('issue_text', '')}"))
    return [r for r in rows if r["path"]]


def eg_lines(tool: str, text: str, annotated: bool = False) -> list[dict]:
    rows = []
    for line in text.splitlines():
        match = EG_LINE.match(line.rstrip())
        if match:
            level, path, number, scan_number, message = match.groups()
            rows.append(finding(tool, "error" if level == "BLOCK" else "warning", path, number or scan_number, tool,
                                message,
                                annotated))
    return rows


def integrity_lines(text: str) -> list[dict]:
    rows = []
    for line in text.splitlines():
        match = INTEGRITY_LINE.match(line.rstrip())
        if match:
            level, rule, path, number, message = match.groups()
            rows.append(finding("test-integrity", "error" if level == "FAIL" else "warning", path, number, rule,
                                f"test integrity {rule}: {message}"))
    return rows


def added_lines(base: str) -> dict[str, set[int]] | None:
    """The lines the change adds, per file, from git diff -U0 BASE HEAD; None when there is no base or git fails."""
    if not base:
        return None
    done = subprocess.run(["git", "diff", "-U0", "--no-color", "--no-ext-diff", base, "HEAD"], capture_output=True,
                          text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        return None
    added: dict[str, set[int]] = {}
    current = None
    for line in done.stdout.splitlines():
        if line.startswith("+++ "):
            current = line[6:] if line.startswith("+++ b/") else None
        elif line.startswith("@@") and current:
            match = re.search(r"\+(\d+)(?:,(\d+))?", line)
            if match:
                start, count = int(match.group(1)), int(match.group(2) or "1")
                added.setdefault(current, set()).update(range(start, start + count))
    return added


def collect(folder: Path, semgrep_path: Path | None, bandit_path: Path | None, base: str) -> list[dict]:
    rows = gitleaks(_json(folder / "gitleaks.json"))
    gate_blocks = {(_norm(m.group(1)), int(m.group(2)), m.group(3), m.group(4))
                   for m in map(GATE_BLOCK.match, _read(folder / "sast.log").splitlines()) if m}
    added = added_lines(base)
    for row in semgrep(_json(semgrep_path)) + bandit(_json(bandit_path)):
        on_change = added is not None and row["line"] in added.get(row["path"], set())
        # Annotated already: the gate printed it as a BLOCK annotation. Not on the change: SARIF only.
        row["annotated"] = (row["path"], row["line"], row["tool"], row["rule"]) in gate_blocks
        row["on_change"] = on_change
        rows.append(row)
    rows += eg_lines("eg-secret-scan", _read(folder / "egsecrets.log"))
    rows += integrity_lines(_read(folder / "integrity.log"))
    # These two steps print their own annotations under GitHub Actions; only the SARIF file is added here.
    rows += eg_lines("client-identifiers", _read(folder / "clientids.log"), annotated=True)
    rows += eg_lines("dependency-names", _read(folder / "depnames.log"), annotated=True)
    return rows


def failed_tests(text: str) -> list[dict]:
    """The tests pytest's short summary names. The parameters of a test are dropped: they can hold test data."""
    sys.path.insert(0, str(Path(__file__).resolve().parent / "templates" / "ci"))
    try:
        from eg_known_failures import parse_failures
    except ImportError:
        return []
    finally:
        sys.path.pop(0)
    failed, errors = parse_failures(text)
    rows = []
    for test_id in failed:
        path, _, name = test_id.partition("::")
        rows.append({"check": "TESTS", "rule": name.split("[")[0], "path": _norm(path), "line": 0})
    rows += [{"check": "TESTS", "rule": "does not load", "path": _norm(path), "line": 0} for path in errors]
    return rows


def notice_rows(rows: list[dict], folder: Path) -> list[dict]:
    """What stopped the run, in the approved fields only. Semgrep and Bandit count only when the gate blocked them."""
    kept = failed_tests(_read(folder / "tests.log"))
    for row in rows:
        if row["level"] == "error" and (row["tool"] not in ("semgrep", "bandit") or row["annotated"]):
            kept.append({"check": CHECK_OF[row["tool"]], "rule": row["rule"], "path": row["path"], "line": row["line"]})
    return kept[:NOTICE_CAP]


def _escape(text: str, prop: bool = False) -> str:
    text = text.replace("%", "%25").replace("\r", "%0D").replace("\n", "%0A")
    return text.replace(":", "%3A").replace(",", "%2C") if prop else text


def annotate(rows: list[dict], out=print) -> dict:
    """Print annotations for rows with a file and a line that no step annotated, at most CAP per level."""
    wanted = [r for r in rows if r["line"] > 0 and not r["annotated"] and r.get("on_change", True)]
    wanted.sort(key=lambda r: (r["level"] != "error", TOOLS.index(r["tool"]), r["path"], r["line"]))
    shown = {"error": 0, "warning": 0}
    rest = []
    for row in wanted:
        if shown[row["level"]] < CAP:
            shown[row["level"]] += 1
            out(f"::{row['level']} file={_escape(row['path'], True)},line={row['line']},"
                f"title={_escape('Earned Green ' + row['tool'], True)}::{_escape(row['message'])}")
        else:
            rest.append(row)
    if rest:
        out(f"{len(rest)} more finding(s) not annotated: GitHub shows at most {CAP} error and {CAP} warning "
            "annotations per step. Every one is in the SARIF artifact; listed here:")
        for row in rest:
            out(f"  {row['level']} {_escape(row['path'])}:{row['line']}: {_escape(row['message'])}")
    return {"annotated": shown["error"] + shown["warning"], "not_annotated": len(rest), "eligible": len(wanted)}


def sarif(tool: str, rows: list[dict]) -> dict:
    results = []
    for row in rows:
        location = {"artifactLocation": {"uri": row["path"]}}
        if row["line"] > 0:
            location["region"] = {"startLine": row["line"]}
        results.append({"ruleId": row["rule"], "level": row["level"], "message": {"text": row["message"]},
                        "locations": [{"physicalLocation": location}]})
    rules = sorted({row["rule"] for row in rows})
    return {"$schema": SARIF_SCHEMA, "version": "2.1.0",
            "runs": [{"tool": {"driver": {"name": tool, "informationUri": "https://github.com/Hermes-Intelligence/EarnedGreen",
                                          "rules": [{"id": rule} for rule in rules]}},
                      "results": results}]}


def write_sarif(rows: list[dict], folder: Path, present: set[str]) -> list[str]:
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for tool in TOOLS:
        mine = [r for r in rows if r["tool"] == tool]
        if not mine and tool not in present:
            continue
        path = folder / f"{tool}.sarif"
        path.write_text(json.dumps(sarif(tool, mine), indent=2) + "\n", encoding="utf-8", newline="\n")
        written.append(path.name)
    return written


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--dir", required=True, help="the folder holding the steps' outputs")
    parser.add_argument("--sarif-dir", required=True, help="where to write one SARIF file per scanner")
    parser.add_argument("--base", default="", help="the base commit (Semgrep and Bandit annotate added lines only)")
    parser.add_argument("--semgrep", help="Semgrep's JSON report")
    parser.add_argument("--bandit", help="Bandit's JSON report")
    parser.add_argument("--annotate", action="store_true", help="print GitHub annotations")
    parser.add_argument("--notice-out", help="write the findings that stopped the run here, for ci_notify.py")
    args = parser.parse_args(argv)
    folder = Path(args.dir)
    semgrep_path = Path(args.semgrep) if args.semgrep else None
    bandit_path = Path(args.bandit) if args.bandit else None
    rows = collect(folder, semgrep_path, bandit_path, args.base.strip())
    present = {tool for tool, name in (("gitleaks", "gitleaks.json"), ("eg-secret-scan", "egsecrets.log"),
                                       ("test-integrity", "integrity.log"), ("client-identifiers", "clientids.log"),
                                       ("dependency-names", "depnames.log")) if (folder / name).is_file()}
    present.update(t for t, p in (("semgrep", semgrep_path), ("bandit", bandit_path)) if p and p.is_file())
    counts = annotate(rows) if args.annotate else {"annotated": 0, "not_annotated": 0, "eligible": 0}
    written = write_sarif(rows, Path(args.sarif_dir), present)
    if args.notice_out:
        Path(args.notice_out).write_text(json.dumps(notice_rows(rows, folder), separators=(",", ":")) + "\n",
                                         encoding="utf-8", newline="\n")
    by_tool = ", ".join(f"{t} {sum(1 for r in rows if r['tool'] == t)}" for t in TOOLS if t in present) or "none"
    print(f"inline results: {len(rows)} finding(s) with a file ({by_tool}); {counts['annotated']} annotated, "
          f"{counts['not_annotated']} over the cap (in the log above); SARIF files: {', '.join(written) or 'none'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
