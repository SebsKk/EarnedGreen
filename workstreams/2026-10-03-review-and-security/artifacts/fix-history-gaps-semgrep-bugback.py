#!/usr/bin/env python3
"""Bug-backs for the Hermes Semgrep SQL rules (awbp/templates/sast/hermes-semgrep.yml), rebuilt for RQ-002 G-002-06
on the RQ-001 G-001-13 mechanism.

How a catch is earned:
  1. One frozen snapshot. hermes-semgrep.yml and its test targets (hermes-semgrep.py and hermes-semgrep.*.py, the
     files semgrep --test pairs with it) are copied once into a temp folder at the start (their sha256 is printed);
     the baseline and every mutation read that copy, never the live tree, so a concurrent edit cannot change what is
     measured.
  2. A green completed baseline. `semgrep --test --json` runs on the unmutated snapshot. It must exit 0, print a
     JSON report, report no configuration or rule error, report every rule of the file, and every rule test must
     pass. Anything else stops the run: BASELINE RED or ERROR, exit 1, and no mutation is counted.
  3. A named rule test must fail. Each mutation names one rule and one annotated test case (a function of a test
     target and the index of the annotation inside it). CAUGHT means the scanner completed (exit 1 with a JSON report
     and no rule error) and that case's file and line are among the named rule's missed or unexpected lines.
     Red only on other cases (RED-ELSEWHERE), a configuration or rule error (INVALID-RULE), a scanner that did not
     complete (ERROR: any other exit status, empty or unparsable output, a timeout) and an all green run (MISSED)
     are reported apart and never counted as catches.
  4. The scanner's exit status is kept: semgrep is started directly (through `wsl -e` on Windows), never through a
     shell pipeline.
  5. An infrastructure failure control. The whole measurement is run again with a scanner that exits 127 with empty
     output (control A: baseline and mutations; control B: the real baseline, then the failing scanner for every
     mutation). Each control must make the measurement fail with zero catches; if either passes, this runner exits 1.

Needs semgrep 1.179.0 (the version CI pins). On Windows give its path inside WSL in EG_WSL_SEMGREP; elsewhere give
the semgrep executable in EG_SEMGREP (default: semgrep on PATH). EG_SCRATCH is the folder for the temp copies
(default: the system temp folder; on Windows it must be on a drive WSL mounts).

    EG_WSL_SEMGREP=/path/in/wsl/bin/semgrep python -B fix-history-gaps-semgrep-bugback.py [--json PATH] [--only ID ...]

Exit 0: baseline green, every mutation CAUGHT on its named case, and both controls failed the measurement.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[3]
SRC = ROOT / "awbp" / "templates" / "sast"
RULES, TARGET = "hermes-semgrep.yml", "hermes-semgrep.py"
TARGET_GLOB = "hermes-semgrep*.py"   # semgrep --test pairs hermes-semgrep.yml with every hermes-semgrep.<x>.py
ERR_RULE, WARN_RULE, PARAM_RULE = "hermes-sql-built-from-strings", "hermes-sql-string-from-caller", \
    "hermes-sql-built-from-parameter"
TIMEOUT = 600
ALL = -1    # a mutation count meaning every occurrence (at least one) inside the rule block
FAILING_SCANNER = [sys.executable, "-c", "import sys; sys.exit(127)"]   # exits 127, prints nothing

# Unsound sanitizers that earlier versions had or that a review showed, put back as new sanitizer entries.
UPPER_GET = """      - patterns:
          - pattern: $MAP.get(...)
          - metavariable-regex:
              metavariable: $MAP
              regex: ^_?[A-Z][A-Z0-9_]*$
"""
UPPER_ARG = """      - patterns:
          - pattern: $F(..., $ALLOW, ...)
          - metavariable-regex:
              metavariable: $ALLOW
              regex: ^_?[A-Z][A-Z0-9_]*$
"""
LITERAL_DICT_GET = """      - patterns:
          - pattern-inside: |
              $MAP = {...}
              ...
          - pattern: $MAP.get(...)
"""
MAP_ANCHOR = "      # A name counts as Python's built-in"          # the shared sanitizers, first rule
MAP_ANCHOR_OTHERS = "      # Built-ins, imported types and placeholder helpers"   # the same list in the other two
# The pattern rule shipped before the history measurement (HEAD on 2026-10-05), kept here so the run is frozen.
OLD_PATTERN_RULE = """  - id: hermes-sql-built-from-strings
    languages: [python]
    severity: ERROR
    message: >-
      SQL built with an f-string, % or + reaches $DB.$EXEC(). Pass values as bound
      parameters ($1 for asyncpg, :name for SQLAlchemy text()).
    metadata: {cwe: "CWE-89", owasp: "A03:2021, A05:2025", category: security}
    patterns:
      - pattern-either:
          - pattern: $DB.$EXEC(f"...", ...)
          - pattern: $DB.$EXEC("..." % $X, ...)
          - pattern: $DB.$EXEC("..." + $X, ...)
          - pattern: $DB.$EXEC($X + "...", ...)
          - pattern: $DB.$EXEC("...".format(...), ...)
          - patterns:
              - pattern-inside: |
                  $Q = f"..."
                  ...
              - pattern: $DB.$EXEC($Q, ...)
      - metavariable-regex:
          metavariable: $EXEC
          regex: ^(execute|executemany|executescript|fetch|fetchrow|fetchval|exec_driver_sql|raw)$

"""

# (id, rule block to change or None for the whole file, old, new, count,
#  named case: (function in a test target, index of the annotation inside it, rule that must turn red), what)
# count is how many times old must occur in that block, or ALL. "@NOT_INSIDE:<text>@" removes every
# pattern-not-inside of the block whose pattern contains <text>. S4, S5, S7 and S17 tested the literal dict sanitizer
# that the RQ-002 re-check (G-002-04) removed; S4 and S5 now put unsound versions of it back. There is no S28:
# removing only the 'whole function' region of a local def int turned nothing red (Semgrep itself resolves a call
# to a local function bound later in the same function), so that region has no case of its own.
MUTATIONS = [
    ("S1", ERR_RULE, MAP_ANCHOR, UPPER_GET + MAP_ANCHOR, 1,
     ("sql_uppercase_mapping_of_caller_data", 1, ERR_RULE),
     "an UPPER_CASE mapping's .get() sanitizes again (G-002-04, GPT's REQUEST_NAMES case)"),
    ("S2", ERR_RULE, MAP_ANCHOR, UPPER_ARG + MAP_ANCHOR, 1,
     ("sql_helper_ignoring_its_allow_list", 0, ERR_RULE),
     "a call handed an UPPER_CASE argument sanitizes again (G-002-04, GPT's passthrough case)"),
    ("S3", PARAM_RULE, MAP_ANCHOR_OTHERS, UPPER_ARG + MAP_ANCHOR_OTHERS, 1,
     ("sql_helper_given_allow_list", 0, PARAM_RULE),
     "the parameter rule trusts a helper handed an UPPER_CASE allow list again"),
    ("S4", ERR_RULE, MAP_ANCHOR, LITERAL_DICT_GET + MAP_ANCHOR, 1,
     ("sql_dict_item_assigned_caller_data", 0, ERR_RULE),
     "MAP.get() on a dict literal sanitizes again (re-check case 1: an entry assigned the route parameter)"),
    ("S5", PARAM_RULE, "    pattern-sources:\n", "    options:\n      taint_assume_safe_indexes: true\n    pattern-sources:\n", 1,
     ("sql_sort_from_fixed_map", 0, PARAM_RULE),
     "MAP[key] drops the key's taint again (taint_assume_safe_indexes)"),
    ("S6", ERR_RULE, "      - pattern: $L.update($X)\n        from: $X\n        to: $L\n", "", 1,
     ("sql_literal_dict_updated_with_caller_data", 0, ERR_RULE),
     "dict.update() no longer carries caller data into the dict"),
    ("S8", ERR_RULE, r"(\$\{len\([A-Za-z_][A-Za-z0-9_.]*\)(\s*[+-]\s*[0-9]+)?\}", r"(\$\{[^}]*\}", 1,
     ("sql_helper_returning_its_argument", 0, ERR_RULE),
     "a helper returning f\"${value}\" counts as a placeholder helper again"),
    ("S9", ERR_RULE, "@TWO_RETURNS@", "", 1,
     ("sql_helper_returning_its_argument", 1, ERR_RULE),
     "a placeholder helper with a second return (its argument) is trusted"),
    ("S10", ERR_RULE, "@DRIVER_METHODS@", "regex: ^.*$", 1,
     ("safe_log", 0, ERR_RULE),
     "any method call counts as a driver: a log line blocks again (G-002-05, GPT's safe_log case)"),
    ("S11", WARN_RULE, "          - pattern-not-inside: $DB.fetch(...)\n", "", 1,
     ("sql_cases", 0, WARN_RULE),
     "the WARNING rule also reports SQL handed straight to a driver"),
    ("S12", ERR_RULE, "@$APP.$VERB(...)\n", "@$APP.$VERB(..., never_matches=1)\n", ALL,
     ("sql_cases", 0, ERR_RULE),
     "route parameters are not caller values"),
    ("S13", WARN_RULE, "regex: (?s)(^[rRbBuUfF]", "regex: (?s)(.|^[rRbBuUfF]", 1,
     ("not_sql_text", 0, WARN_RULE),
     "the sink is any formatted string, not a SQL looking one"),
    ("S14", ERR_RULE, "def $FN(..., $P: int, ...):", "def $FN(..., $P: int_never, ...):", ALL,
     ("sql_typed_numbers", 0, ERR_RULE),
     "a parameter typed int is caller text"),
    ("S15", ERR_RULE, "      - pattern: $L.append($X)\n        from: $X\n        to: $L\n", "", 1,
     ("sql_value_after_fixed_start", 0, ERR_RULE),
     "a list of SQL fragments loses the taint appended to it"),
    ("S16", ERR_RULE, "@TUPLE_BLOCK@", "", 1,
     ("sql_bind_helper", 0, ERR_RULE),
     "a tuple target given a literal is tainted by its neighbour"),
    ("S18", ERR_RULE, "@WHOLE_RULE@", OLD_PATTERN_RULE, 1,
     ("sql_module_constant", 0, ERR_RULE),
     "the old pattern rule (any formatted string handed to a driver method) is back"),
    # G-002-04 re-check: taint kept through item assignment, aliases, element mutation and helpers.
    ("S19", ERR_RULE, "      - pattern: $L.append($X)\n        from: $X\n        to: $L\n", "", 1,
     ("sql_dict_list_element_changed", 0, ERR_RULE),
     "an element list of a dict loses the taint appended to it (re-check case 3)"),
    ("S20", ERR_RULE, "@ALIAS_SOURCE@", "", 1,
     ("sql_dict_changed_through_alias", 0, ERR_RULE),
     "a dict changed through an alias keeps no taint (re-check case 2)"),
    ("S21", ERR_RULE, "@HELPER_FORM@", "", 1,
     ("sql_dict_filled_by_helper", 0, ERR_RULE),
     "a dict handed to a helper before the caller value is not read as changed"),
    ("S22", ERR_RULE, "      - pattern: $FN(..., $X, ..., $L, ...)\n        from: $X\n        to: $L\n", "", 1,
     ("sql_dict_filled_by_helper", 1, ERR_RULE),
     "a dict handed to a call after the caller value takes no taint (the call propagator is gone)"),
    ("S23", ERR_RULE, "@ALIAS_FORM:$A = $D[$K]@", "", 1,
     ("sql_dict_element_changed_through_alias", 0, ERR_RULE),
     "an element taken out of a dict and changed does not change the dict"),
    ("S24", ERR_RULE, "regex: ^(get|setdefault|values)$", "regex: ^(get|setdefault)$", ALL,
     ("sql_dict_element_changed_through_alias", 1, ERR_RULE),
     "an element changed in a loop over D.values() does not change the dict"),
    ("S25", ERR_RULE, "regex: ^(get|setdefault)$\n", "regex: ^(never)$\n", 1,
     ("sql_dict_element_changed_through_alias", 2, ERR_RULE),
     "D.setdefault(k, []).append(v) does not change the dict"),
    ("S26", ERR_RULE, "      - pattern: $L.setdefault($K, $X)\n        from: $X\n        to: $L\n", "", 1,
     ("sql_dict_setdefault_after_use", 0, ERR_RULE),
     "a setdefault later in the loop no longer carries the caller value into the dict"),
    # G-002-04 re-check: a sanitizer name counts only while it is the built-in or the imported object.
    ("S27", ERR_RULE, "@NOT_INSIDE:def int(...):@", "", ALL,
     ("sql_local_function_named_int", 0, ERR_RULE),
     "a local function named int is the built-in again (re-check case 4)"),
    ("S29", ERR_RULE, "@NOT_INSIDE:from $M import int@", "", ALL,
     ("sql_imported_int", 0, ERR_RULE),
     "int imported from another module is the built-in again"),
    ("S30", ERR_RULE, "@NOT_INSIDE:<... UUID ...> = $V@", "", ALL,
     ("sql_uuid_reassigned", 0, ERR_RULE),
     "UUID assigned again after its import from uuid is trusted (Semgrep's import resolution alone)"),
    ("S31", ERR_RULE, "@NOT_INSIDE:def $F(..., float, ...):@", "", 1,
     ("sql_float_as_parameter", 0, ERR_RULE),
     "a parameter named float is the built-in"),
    ("S32", ERR_RULE, "@NOT_INSIDE:from $M import *@", "", ALL,
     ("sql_after_star_import", 0, ERR_RULE),
     "a star import cannot bring int"),
    ("S33", ERR_RULE, "@NOT_INSIDE:def len(...):@", "", ALL,
     ("sql_placeholder_helper_with_rebound_len", 0, ERR_RULE),
     "${len(params)} is trusted although len is a function defined below"),
    ("S34", ERR_RULE, "@NOT_INSIDE:<... $BIND ...> = $V@", "", 1,
     ("sql_placeholder_helper_rebound", 1, ERR_RULE),
     "a placeholder helper's name bound again to a passthrough is still trusted"),
    ("S35", ERR_RULE, "def $FN(..., $P: int, ...):", "def $FN(..., $P: $ANYTYPE, ...):", ALL,
     ("sql_typed_as_text", 0, ERR_RULE),
     "any annotation (str) sanitizes like int"),
    ("S36", ERR_RULE, "      - pattern: $L.update(..., $KW=$X, ...)\n        from: $X\n        to: $L\n", "", 1,
     ("sql_dict_updated_by_keyword", 0, ERR_RULE),
     "dict.update(key=value) no longer carries caller data into the dict"),
]


def wsl_path(path: Path) -> str:
    text = str(path.resolve()).replace("\\", "/")
    return "/mnt/" + text[0].lower() + text[2:] if text[1:2] == ":" else text


def real_scanner() -> tuple[list[str], bool]:
    """(argv prefix, whether paths go through WSL)."""
    if os.name == "nt":
        wsl = os.environ.get("EG_WSL_SEMGREP")
        if not wsl:
            raise SystemExit("set EG_WSL_SEMGREP to semgrep's path inside WSL")
        return ["wsl", "-e", wsl], True
    return [os.environ.get("EG_SEMGREP") or shutil.which("semgrep") or "semgrep"], False


def blocks(text: str) -> dict[str, tuple[int, int]]:
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^  - id: ([\w-]+)\n", text, re.M)]
    return {rid: (at, starts[i + 1][0] if i + 1 < len(starts) else len(text)) for i, (at, rid) in enumerate(starts)}


def list_items(rule: str, key: str) -> list[str]:
    """Every '- <key>: |' item of the rule block with its indented pattern lines, as exact text."""
    return [m.group(0) for m in re.finditer(rf"^( +)- {re.escape(key)}: \|\n(?:\1   [^\n]*\n|\n)+", rule, re.M)]


def resolve(rule: str, old: str) -> list[str] | str:
    """The exact text a placeholder mutation removes, read from the frozen rule block (a list: every such item)."""
    if old == "@TWO_RETURNS@":
        hits = [t for t in list_items(rule, "pattern-not-inside") if "def $BIND(...):" in t and "$R2" in t]
        return hits or "@missing@"
    if old == "@DRIVER_METHODS@":
        m = re.search(r"regex: \^\(execute\|[a-z_|]+\)\$", rule)
        return m.group(0) if m else "@missing@"
    if old == "@TUPLE_BLOCK@":
        a, b = rule.find("      # Tuple unpacking"), rule.find(MAP_ANCHOR)
        return rule[a:b] if 0 <= a < b else "@missing@"
    if old == "@ALIAS_SOURCE@":
        a, b = rule.find("      # Semgrep follows no alias"), rule.find("    pattern-propagators:\n")
        return rule[a:b] if 0 <= a < b else "@missing@"
    if old == "@HELPER_FORM@":
        at = rule.find("$F(..., $D, ..., $X, ...)")
        a = rule.rfind("- patterns:\n", 0, at)
        a = rule.rfind("\n", 0, a) + 1
        m = re.compile(r"regex: [^\n]*\n").search(rule, at)
        return rule[a:m.end()] if at >= 0 and a > 0 and m else "@missing@"
    m = re.fullmatch(r"@(NOT_INSIDE|NOT_INSIDE_FN|ALIAS_FORM):(.+)@", old)
    if m:
        kind, needle = m.groups()
        if kind == "ALIAS_FORM":
            return [t for t in list_items(rule, "pattern-inside") if needle in t] or "@missing@"
        hits = [t for t in list_items(rule, "pattern-not-inside") if needle in t]
        if kind == "NOT_INSIDE_FN":   # only the region 'the whole function that holds the binding'
            hits = [t for t in hits if t.split("\n")[1].strip() == "def $F(...):" and "<... " not in t]
        return hits or "@missing@"
    if old == "@WHOLE_RULE@":
        return rule
    return old


def mutate(rules_text: str, rule_id: str | None, old: str, new: str, count: int) -> str | None:
    if rule_id is None:
        return rules_text.replace(old, new) if rules_text.count(old) == count else None
    span = blocks(rules_text).get(rule_id)
    if not span:
        return None
    head, rule, tail = rules_text[:span[0]], rules_text[span[0]:span[1]], rules_text[span[1]:]
    found = resolve(rule, old)
    if isinstance(found, list):   # remove every listed item; count is how many items there must be
        if (len(found) < 1) if count == ALL else (len(found) != count):
            return None
        for item in found:
            rule = rule.replace(item, new, 1)
        return head + rule + tail
    if (rule.count(found) < 1) if count == ALL else (rule.count(found) != count):
        return None
    return head + rule.replace(found, new) + tail


def case_line(targets: dict[str, str], function: str, index: int) -> tuple[str, int] | None:
    """(test file, 1-based line) an annotation (# ruleid:, # ok:, # todook:) inside a function points at."""
    for name, target_text in sorted(targets.items()):
        lines = target_text.splitlines()
        start = next((i for i, l in enumerate(lines) if re.match(rf"(async )?def {re.escape(function)}\(", l)), None)
        if start is None:
            continue
        seen = -1
        for i in range(start + 1, len(lines)):
            if lines[i] and not lines[i][0].isspace() and not lines[i].startswith("#"):
                break
            if re.match(r"\s*#\s*(ruleid|ok|todook):", lines[i]):
                seen += 1
                if seen == index:
                    return name, i + 2
        return None
    return None


def run_scanner(prefix: list[str], via_wsl: bool, folder: Path) -> dict:
    argv = prefix + ["--test", "--json", "--metrics", "off", "--disable-version-check",
                     wsl_path(folder) if via_wsl else str(folder)]
    try:
        done = subprocess.run(argv, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return {"returncode": None, "stdout": "", "stderr": f"timed out after {TIMEOUT}s"}
    except OSError as error:
        return {"returncode": None, "stdout": "", "stderr": f"could not start {argv[0]}: {error}"}
    return {"returncode": done.returncode, "stdout": done.stdout.decode("utf-8", "replace"),
            "stderr": done.stderr.decode("utf-8", "replace")[-600:]}


def judge(res: dict, rule_ids: list[str], line: int | None = None, rule: str | None = None) -> dict:
    """Classify one completed or failed scanner run. Without a named case this is the baseline judgement."""
    out = {"returncode": res["returncode"], "failing": {}}
    if res["returncode"] not in (0, 1) or not res["stdout"].strip():
        return {**out, "status": "ERROR", "detail": f"exit {res['returncode']}, "
                f"{len(res['stdout'])} bytes of output; {res['stderr'].strip()[-200:]}"}
    try:
        doc = json.loads(res["stdout"])
        checks = {}
        for per_config in doc["results"].values():
            checks.update(per_config["checks"])
    except (ValueError, KeyError, AttributeError, TypeError) as error:
        return {**out, "status": "ERROR", "detail": f"no semgrep --test JSON report ({error})"}
    rule_errors = [rid for rid, c in checks.items() if c.get("errors")]
    if doc.get("config_with_errors") or rule_errors:
        return {**out, "status": "INVALID-RULE", "detail": f"configuration errors {doc.get('config_with_errors')}, "
                f"rule errors {rule_errors}"}
    if sorted(checks) != sorted(rule_ids):
        return {**out, "status": "INVALID-RULE", "detail": f"rules reported {sorted(checks)} differ from the file's "
                f"{sorted(rule_ids)}"}
    for rid, c in checks.items():
        wrong = set()
        for path, m in c.get("matches", {}).items():
            name = Path(path).name
            wrong |= {f"{name}:{n}" for n in set(m.get("expected_lines", [])) ^ set(m.get("reported_lines", []))}
        if wrong or not c.get("passed"):
            out["failing"][rid] = sorted(wrong)
    if bool(out["failing"]) != (res["returncode"] == 1):
        return {**out, "status": "ERROR", "detail": f"exit {res['returncode']} does not agree with the report"}
    if rule is None:
        return {**out, "status": "GREEN" if not out["failing"] else "RED", "detail": f"{len(checks)} rules"}
    if line in out["failing"].get(rule, []):
        return {**out, "status": "CAUGHT", "detail": f"{rule} {line}"}
    if out["failing"]:
        return {**out, "status": "RED-ELSEWHERE", "detail": json.dumps(out["failing"])}
    return {**out, "status": "MISSED", "detail": "every rule test passed"}


def measure(snapshot: Path, work: Path, chosen: list[tuple], baseline_scanner: tuple[list[str], bool],
            mutation_scanner: tuple[list[str], bool], baseline: dict | None = None) -> dict:
    rules_text = (snapshot / RULES).read_text(encoding="utf-8")
    targets = {p.name: p.read_text(encoding="utf-8") for p in sorted(snapshot.glob(TARGET_GLOB))}
    rule_ids = list(blocks(rules_text))
    if baseline is None:
        baseline = judge(run_scanner(*baseline_scanner, snapshot), rule_ids)
    report = {"baseline": baseline, "mutations": []}
    if baseline["status"] != "GREEN":
        report["verdict"] = "FAIL"
        return report

    def one(m: tuple) -> dict:
        ident, rule_id, old, new, count, (function, index, rule), what = m
        row = {"id": ident, "what": what, "named": f"{rule} at {function} annotation {index}"}
        text = mutate(rules_text, rule_id, old, new, count)
        case = case_line(targets, function, index)
        if text is None or case is None:
            return {**row, "status": "BAD-MUTATION", "detail": "the text to change or the named case is not in the "
                    "snapshot"}
        line = f"{case[0]}:{case[1]}"
        folder = work / ident
        folder.mkdir(parents=True)
        for name in targets:
            shutil.copyfile(snapshot / name, folder / name)
        (folder / RULES).write_text(text, encoding="utf-8", newline="\n")
        verdict = judge(run_scanner(*mutation_scanner, folder), rule_ids, line, rule)
        return {**row, "line": line, **verdict}

    with ThreadPoolExecutor(max_workers=4) as pool:
        report["mutations"] = list(pool.map(one, chosen))
    ok = report["mutations"] and all(r["status"] == "CAUGHT" for r in report["mutations"])
    report["verdict"] = "PASS" if ok else "FAIL"
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--json")
    parser.add_argument("--only", nargs="*")
    args = parser.parse_args()
    chosen = [m for m in MUTATIONS if not args.only or m[0] in args.only]
    scanner = real_scanner()
    failing = (FAILING_SCANNER, False)
    scratch = Path(os.environ.get("EG_SCRATCH") or tempfile.gettempdir())
    root = Path(tempfile.mkdtemp(prefix="eg-sql-bugback-", dir=str(scratch)))
    try:
        snapshot = root / "snapshot"
        snapshot.mkdir()
        names = [RULES] + sorted(p.name for p in SRC.glob(TARGET_GLOB))
        if TARGET not in names:
            raise SystemExit(f"{TARGET} is missing from {SRC}")
        for name in names:
            shutil.copyfile(SRC / name, snapshot / name)
        sums = {name: hashlib.sha256((snapshot / name).read_bytes()).hexdigest() for name in names}
        real = measure(snapshot, root / "real", chosen, scanner, scanner)
        control_a = measure(snapshot, root / "control-a", chosen, failing, failing)
        control_b = measure(snapshot, root / "control-b", chosen, scanner, failing, baseline=real["baseline"]) \
            if real["baseline"]["status"] == "GREEN" else {"verdict": "NOT RUN", "baseline": real["baseline"],
                                                           "mutations": []}
    finally:
        shutil.rmtree(root, ignore_errors=True)

    print("snapshot: " + ", ".join(f"{n} {s[:16]}" for n, s in sums.items()))
    b = real["baseline"]
    print(f"{'BASELINE ' + b['status']:16} exit {b['returncode']}: {b['detail']}")
    if b["status"] != "GREEN":
        print("baseline is not green and completed: no mutation is run or counted")
    for r in real["mutations"]:
        print(f"{r['status']:16} {r['id']:4} {r['what']}")
        print(f"{'':16}      named: {r['named']} (line {r.get('line')}); {r.get('detail', '')[:200]}")
    controls_ok = True
    for name, c in (("A (scanner exits 127 for baseline and mutations)", control_a),
                    ("B (real baseline, scanner exits 127 for every mutation)", control_b)):
        caught = sum(r["status"] == "CAUGHT" for r in c["mutations"])
        errors = sum(r["status"] == "ERROR" for r in c["mutations"])
        if c["verdict"] == "NOT RUN":
            print(f"control {name}: not run (the real baseline is not green, so the run fails anyway)")
            continue
        failed_as_it_must = c["verdict"] == "FAIL" and caught == 0
        controls_ok &= failed_as_it_must
        print(f"control {name}: measurement {c['verdict']}, baseline {c['baseline']['status']}, {caught} caught, "
              f"{errors} infrastructure errors -> {'OK, the measurement failed' if failed_as_it_must else 'BROKEN: a failing scanner passed'}")
    counts = {}
    for r in real["mutations"]:
        counts[r["status"]] = counts.get(r["status"], 0) + 1
    print(f"baseline: {b['status'].lower()}; mutations: {counts.get('CAUGHT', 0)} of {len(real['mutations'])} caught on "
          f"their named case; not caught: " + (", ".join(f"{k} {v}" for k, v in counts.items() if k != "CAUGHT") or "none")
          + f"; controls: {'both failed the measurement' if controls_ok else 'BROKEN'}")
    if args.json:
        Path(args.json).write_text(json.dumps({"snapshot": sums, "real": real, "control_a": control_a,
                                               "control_b": control_b}, indent=2), encoding="utf-8")
    return 0 if real["verdict"] == "PASS" and controls_ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
