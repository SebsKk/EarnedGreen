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

One finding per weakness and place: findings of any rule or scanner with the same CWE on overlapping lines of one
file are one finding, high if any of them is, naming every rule (Semgrep and Bandit often report the same SQL string).

An injection finding is treated like any other new high: it goes to the policy, whatever the code around it looks
like. A hand written data flow in a CI script cannot be sound, and a false pass is an injection in production. Two ways
out of a false alarm, both read by a person:
  1. On the exact line, nosec or nosemgrep with eg-reason. This is the preferred one: it covers that line only and
     shows in the diff. The gate prints the reason, and a finding a scanner still reports there is a NOTE with it.
  2. An accepted finding in .earned-green/accepted-findings.json, which covers the rule in a whole file.
Neither clears a rule gate_policy.NEVER_ACCEPT names.

The bar: a new high finding is put to gate_policy.decide (gate-policy.json beside this file), once for each
rule that made it high. It blocks if any of those rules would block; a rule that is not high on its own never makes
a merged finding block (Semgrep's WARNING SHA1 rule, merged with Bandit B324 on one line). What the policy reports
is printed as a NOTE with the policy's reason. A finding a person accepted in .earned-green/accepted-findings.json
(rule, exact file, reason) is a NOTE with that reason, and an acceptance the change itself adds is named in the log.
A rule gate_policy.NEVER_ACCEPT names blocks whatever that file says.
A policy or accepted file that cannot be read stops the gate with exit 2: it never passes on a bar it could not read.
A copy of this file without gate_policy.py or gate-policy.json beside it keeps the strict bar of the older gate
(every new high blocks) and says so; a repository with an older sast_gate.py has no policy and stays as strict.

Suppressions: an added line with `nosec`, `nosemgrep` or `nosem`, in any case, blocks unless the same line also
carries `eg-reason: <why>` (gate-policy.json, sast:suppression), for example
    subprocess.run(cmd, shell=True)  # nosec B602  # eg-reason: cmd is a fixed literal list
Semgrep also honours a comment alone on the line above, so an added line under one blocks the same way, unless that
comment or the added line carries the reason.

A file Semgrep ran no rule on (a timeout, out of memory, over the size limit in paths.skipped) that the change touches
was not checked: the gate exits 1 with "scan failed; coverage is unverified" and names it, which the workflow shows as
SETUP, unless a finding blocks anyway. Elsewhere it stays a printed UNVERIFIED line, as do a file Semgrep only partly
parsed and a file Bandit could not parse, because their other rules ran or the file is not Python at all.

What it cannot see: a new finding on an unchanged line caused by a change elsewhere (for
example new tainted input reaching an old sink), findings of rules not in the configs, and
anything when no base commit is known (first push): then it reports and does not block.
"""
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # gate_policy.py ships beside this file
try:
    import gate_policy
except ImportError:
    gate_policy = None  # an install from before the policy: main() says so and every new high blocks

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
# The words are split in this source so that the gate, installed into a repository, does not flag its own line.
# A comment opener by its shape: #, //, /*, <!--, or -- starting a word, so a --flag in the middle of a word is not one.
SUPPRESS = re.compile(r"(#|//|/\*|<!--|(?:^|\s)--).*\b(nos" r"ec|nos" r"em(?:grep)?)\b", re.I)
# What Semgrep 1.179.0 honours on the line above a finding: the word with nothing but punctuation before it. Bandit
# has no such form.
SUPPRESS_ABOVE = re.compile(r"^[^a-z0-9]*nosem" r"(?:grep)?\b", re.I)
CODE_SUFFIXES = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
REASON = re.compile(r"eg-reason:\s*\S.{5,}", re.I)
NAMED_SEMGREP = re.compile(r"nos" r"em(?:grep)?\s*:\s*([\w.\-]+(?:\s*,\s*[\w.\-]+)*)", re.I)
NAMED_BANDIT = re.compile(r"nos" r"ec\s+(B\d{3}(?:\s*,\s*B\d{3})*)", re.I)
SEMGREP_HIGH = {"ERROR", "HIGH", "CRITICAL"}
BANDIT_CONFIDENT = {"MEDIUM", "HIGH"}
NOTE_LIMIT = 50  # NOTE lines printed per run; the rest are counted (F-139b: no finding goes unlisted)
CWE_ID = re.compile(r"CWE-\d+")
POLICY_CHECK = "sast"
# Semgrep's words for a file it ran no rule on: an error type, or a reason in paths.skipped. A file it only partly
# parsed is not here: the rules ran on the rest of it.
NO_RULE_RAN = re.compile(r"timeout|out.of.memory|\boom\b|too.big|size", re.I)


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
    rows += [f"{path} [{kind}]" for path, kind in _skipped(data).items()]
    return sorted(set(rows))


def _skipped(data: dict | None) -> dict[str, str]:
    """{path: reason} of the files paths.skipped lists as not scanned for their size or a limit. Semgrep writes that list
    only with --verbose, and a file it is named on the command line is scanned whatever its size, so this reads as
    empty on a normal run."""
    paths = (data or {}).get("paths")
    rows = paths.get("skipped") if isinstance(paths, dict) else None
    return {norm(row["path"]): str(row.get("reason")) for row in rows or []
            if isinstance(row, dict) and isinstance(row.get("path"), str) and NO_RULE_RAN.search(str(row.get("reason")))}


def semgrep_not_run(data: dict | None) -> set[str]:
    """Files no rule ran on, as opposed to a file parsed in part."""
    rows = set(_skipped(data))
    for e in (data or {}).get("errors", []):
        kind = e.get("type")
        kind = kind[0] if isinstance(kind, list) and kind else kind
        if e.get("path") and NO_RULE_RAN.search(str(kind)):
            rows.add(norm(e["path"]))
    return rows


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


def cwe_ids(cwe: str) -> set[str]:
    return set(CWE_ID.findall(cwe or ""))


def merge(findings: list[dict]) -> list[dict]:
    """One finding per weakness and place: rows of one file sharing a CWE id on overlapping line ranges become one,
    high if any is, with every tool and rule named. Rows without a CWE stay as they are."""
    out: list[dict] = []
    for f in sorted(findings, key=lambda r: (r["path"], r["start"], r["end"], r["tool"], r["rule"])):
        ids = cwe_ids(f["cwe"])
        into = next((g for g in out if ids and g["path"] == f["path"] and ids & cwe_ids(g["cwe"])
                     and f["start"] <= g["end"] and g["start"] <= f["end"]), None)
        if into is None:
            out.append({**f, "rules": [f"{f['tool']} {f['rule']}"],
                        "high_rules": [f"{f['tool']} {f['rule']}"] if f["high"] else []})
            continue
        into["start"], into["end"] = min(into["start"], f["start"]), max(into["end"], f["end"])
        if f["high"] and not into["high"]:
            into["message"] = f["message"]  # the line reads as its most severe finding
        into["high"] = into["high"] or f["high"]
        into["cwe"] = ",".join(sorted(cwe_ids(into["cwe"]) | ids))
        if f"{f['tool']} {f['rule']}" not in into["rules"]:
            into["rules"].append(f"{f['tool']} {f['rule']}")
        if f["high"] and f"{f['tool']} {f['rule']}" not in into["high_rules"]:
            into["high_rules"].append(f"{f['tool']} {f['rule']}")
    return out


def policy_rule(rule: str, policy: dict) -> str:
    """The rule as gate-policy.json names it. Semgrep puts the folders of a local rule file in front of a rule id, with
    dots, and a pack read from a file gets them too: `.earned-green.ci.hermes-x`, `tmp.x..earned-green.ci.hermes-x`,
    `vendored.generic.secrets.security.detected-y`. Dots are tidied, then the longest tail of the id that a row names
    is the rule; with no such row the tidied id stands, and an unlisted rule can only be too strict."""
    tool, _, rule_id = rule.partition(" ")
    if tool != "semgrep" or not rule_id:
        return rule
    tidy = re.sub(r"\.{2,}", ".", rule_id.replace("\\", ".").replace("/", ".")).strip(".")
    named = [key for key in policy.get("rules", {}) if key.startswith(f"{POLICY_CHECK}:semgrep ")]
    parts = tidy.split(".")
    for start in range(len(parts)):
        tail = ".".join(parts[start:])
        if any(fnmatch.fnmatchcase(f"{POLICY_CHECK}:semgrep {tail}", key) for key in named):
            return f"semgrep {tail}"
    return f"semgrep {tidy}"


def policy_block(f: dict, policy: dict | None, accepted: list[dict], line_reason: str = "") -> tuple[bool, str]:
    """(does this new high finding block, the note when it does not). Only the rules that made it high count: a rule
    that is not high alone could never block, so it cannot make a merged finding block. A reason on the finding's own
    line clears it; otherwise every rule that would block must be accepted for the finding to be a note."""
    if policy is None:
        return True, ""
    rules = f.get("high_rules") or f.get("rules") or [f"{f['tool']} {f['rule']}"]
    named = [(rule, policy_rule(rule, policy)) for rule in rules]
    blocking = [pair for pair in named
                if gate_policy.decide(policy, POLICY_CHECK, pair[1], f["path"]) == gate_policy.BLOCK]
    if not blocking:
        row = gate_policy._row(policy, POLICY_CHECK, named[0][1]) or {}  # noqa: SLF001
        place = gate_policy.path_class(f["path"])
        return False, f"new high, report only by the gate policy for {place} paths ({row.get('why', 'no reason given')})"
    if any(gate_policy.never_accepted(POLICY_CHECK, name) for _raw, name in blocking):
        return True, ""
    if line_reason:
        return False, f"new high, cleared on its own line ({line_reason})"
    reasons = [gate_policy.accepted_reason(accepted, POLICY_CHECK, name, f["path"])
               or gate_policy.accepted_reason(accepted, POLICY_CHECK, raw, f["path"]) for raw, name in blocking]
    if all(reasons):
        return False, f"new high, accepted in {gate_policy.ACCEPTED_FILE} ({reasons[0]})"
    return True, ""


def judge(findings: list[dict], added: dict[str, set[int]], text: dict[tuple[str, int], str],
          have_base: bool, root: Path | None = None, policy: dict | None = None,
          accepted: list[dict] | None = None) -> tuple[list[str], list[str]]:
    """policy None is the strict bar: every new high and every bare suppression blocks."""
    blocks, notes = [], []
    for f in merge(findings):
        lines = added.get(f["path"], set())
        new = any(n in lines for n in range(f["start"], max(f["start"], f["end"]) + 1))
        rules = "; ".join(f.get("rules") or [f"{f['tool']} {f['rule']}"])
        label = f"{f['path']}:{f['start']} [{rules}{' ' + f['cwe'] if f['cwe'] else ''}] {f['message']}"
        if f["high"] and new and have_base:
            spans = range(f["start"], max(f["start"], f["end"]) + 1)
            stops, why = policy_block(f, policy, accepted or [], next(
                filter(None, (_line_reason(text.get((f["path"], n), ""), f.get("high_rules") or f.get("rules") or [f"{f['tool']} {f['rule']}"]) for n in spans)), ""))
            if stops:
                blocks.append(label)
            else:
                notes.append((0, f"{why} {label}"))
        elif new:
            notes.append((0, "new medium " + label))
        elif f["high"]:
            notes.append((1, "existing high " + label))
        else:
            notes.append((2, "existing below high " + label))
    files: dict[str, list[str]] = {}
    for (path, line), content in sorted(text.items()):
        if not path.endswith(CODE_SUFFIXES):
            continue
        above = ""
        if not SUPPRESS.search(content) and content.strip() and (path, line - 1) not in text:
            if path not in files:
                files[path] = _lines(root or Path("."), path)
            held = files[path][line - 2] if 1 < line <= len(files[path]) else ""
            above = held if SUPPRESS_ABOVE.search(held) else ""
        if not above and not SUPPRESS.search(content):
            continue
        reason = _line_reason(content) or _line_reason(above)
        if above and not reason and REASON.search(content):
            reason = REASON.search(content).group(0).strip()  # the comment above is the suppression of this line
        if reason:
            notes.append((0, f"suppressed by a person {path}:{line} ({reason})"))
            continue
        label = f"{path}:{line} [suppression] nosec or nosemgrep added without 'eg-reason: <why>'"
        if above:
            label = f"{path}:{line} [suppression] added under a nosemgrep comment that hides it, without 'eg-reason: <why>'"
        if policy is None or gate_policy.decide(policy, POLICY_CHECK, "suppression", path) == gate_policy.BLOCK:
            blocks.append(label)
        else:
            notes.append((0, "report only by the gate policy " + label))
    return blocks, [note for _, note in sorted(notes, key=lambda row: row[0])]


def _line_reason(line: str, rules: list[str] | None = None) -> str:
    """The eg-reason of a line that holds a suppression comment, else empty: a reason alone suppresses nothing. With
    `rules` (the rules that make the finding block), a comment that names rules counts only when it names one of them,
    as the scanners read it: the whole rule id or its dotted tail."""
    found = REASON.search(line) if SUPPRESS.search(line) else None
    if not found:
        return ""
    named = NAMED_SEMGREP.findall(line) + NAMED_BANDIT.findall(line)
    names = [name.strip().lower() for group in named for name in group.split(",") if name.strip()]
    tails = [rule.lower().split()[-1] for rule in rules or []]
    if rules is not None and names and not any(name == tail or tail.endswith("." + name) for name in names for tail in tails):
        return ""
    return found.group(0).strip()


def _lines(root: Path, path: str) -> list[str]:
    try:
        return (root / path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def load_bar(root: Path, base: str, have_base: bool) -> tuple[dict | None, list[dict], list[str]]:
    """(the policy or None for the strict bar, accepted findings, lines to print). Raises gate_policy.PolicyError when
    a file exists and cannot be trusted. An acceptance the change itself adds is named: its author wrote it."""
    if gate_policy is None:
        return None, [], ["NOTE gate_policy.py is not beside sast_gate.py, so every new high blocks and accepted "
                          "findings are not read; refresh the Earned Green CI files to get the gate policy"]
    lines = []
    if not gate_policy.POLICY_FILE.is_file():
        lines.append("NOTE gate-policy.json is not beside sast_gate.py, so every new high blocks; refresh the "
                     "Earned Green CI files to get it")
    policy = gate_policy.load_policy()
    accepted = gate_policy.load_accepted(root)
    if accepted and have_base:
        shown = subprocess.run(["git", "show", f"{base}:{gate_policy.ACCEPTED_FILE}"], cwd=root, capture_output=True)
        before: list[dict] = []
        if shown.returncode == 0:
            with tempfile.TemporaryDirectory(prefix="eg-accepted-") as folder:
                copy = Path(folder) / "accepted.json"
                copy.write_bytes(shown.stdout)
                try:
                    before = gate_policy.load_accepted(root, copy)
                except gate_policy.PolicyError:
                    before = []  # the base's file was unusable, so every entry here counts as this change's
        for row in gate_policy.added_acceptances(before, accepted):
            lines.append(f"NOTE this change accepts {row['rule']} in {row['path']} ({row['reason']}), by {row['by']}")
    return policy, accepted, lines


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
    try:
        policy, accepted, bar_lines = load_bar(root, a.base, have_base)
    except getattr(gate_policy, "PolicyError", ()) as error:
        print(f"sast gate: {error}")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::error::sast gate: {error}")
        return 2
    for line in bar_lines:
        print(line)
    blocks, notes = judge(findings, added, text, have_base, root, policy, accepted)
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
    incomplete_paths.update(_skipped(semgrep))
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
    not_run = sorted(semgrep_not_run(semgrep) & set(added))
    if not_run and not blocks:  # a finding that blocks is the change's own and stays that, the UNVERIFIED lines are above
        print("sast gate: Semgrep scan failed; coverage is unverified: no rule ran on " + ", ".join(not_run))
        return 1
    return 1 if blocks else 0


if __name__ == "__main__":
    sys.exit(main())
