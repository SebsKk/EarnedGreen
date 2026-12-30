#!/usr/bin/env python3
"""Bug-backs for the secret scan: the history measurement fixes E1 and E5 (2026-10-05) and the RQ-002 fixes G-002-01,
02, 03 and 07 (2026-10-06). Rebuilt for RQ-002 G-002-06 on the RQ-001 mechanism:

  1. one frozen snapshot: awbp/ (and the two PowerShell consumers the suite checks) is copied once into a temp folder
     and hashed; every run, the baseline and each mutant, starts from a copy of that snapshot, never from the live tree,
     and the snapshot's hashes are checked again at the end;
  2. a green, completed baseline: the unmutated snapshot's awbp/tests/test_secret_scan.py must exit 0 with its
     "N passed, 0 failed" summary, or nothing is measured;
  3. a named regression assertion per mutant: a mutant is CAUGHT only when the suite completes red (exit 1 and its
     summary line) and a FAIL line names the assertion that mutant must turn red. A red run without it is UNRELATED
     RED; a run that did not complete (no summary, another exit code, a timeout) is INFRA; a green run is MISSED.
     None of those counts as caught;
  4. an infrastructure failure control: the same measurement run with an interpreter that exits 127 with empty output
     must come out as INFRA and fail the measurement; if it were counted as caught the whole report fails.

Exit 0 only when the baseline is green, every mutant is CAUGHT, the control fails as it must and the snapshot is
unchanged. The real awbp/ is never written. No secret value is printed: the suite assembles its fakes at run time.

    python -B fix-history-gaps-bugback.py [--jobs N]
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import hashlib
import json
import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
AWBP = ROOT / "awbp"
EXTRA = ("workstreams/2026-10-03-review-and-security/stable-drafts/Evals/tools/check-secret-hygiene.ps1",
         "Evals/tools/check-secret-hygiene.ps1")
SUITE = "awbp/tests/test_secret_scan.py"
SUMMARY = re.compile(r"^(\d+) passed, (\d+) failed$", re.M)
# The general name rule as it was before RQ-002 G-002-03: any name containing a secret word as a substring.
OLD_SUBSTRING_RULE = (r"(?i)(?<![A-Za-z0-9_.-])[A-Za-z0-9_.-]*(?:token|secret|password|passwd|pwd|key|credential|auth)"
                      r"[A-Za-z0-9_.-]*[\"']?\s*(?::\s*[A-Za-z_][A-Za-z0-9_]*\s*)?(?:=|:|=>|:=)\s*[\"']([^\"'\s]{16,})[\"']")
OLD_PLACEHOLDER_WORDS = (r"|(?:your|my|the|some|fake|dummy|example|sample|test|placeholder|changeme|change_me|redacted|"
                         r"replace|todo|secret|password|passwd|pass|none|null|undefined|xxx|abc|foo|bar|demo|default|insert|"
                         r"enter|put)[a-z_-]*$|.*(?:example|placeholder|redacted|changeme|dummy|fake|your[_-]|xxxx|not[_-]?a"
                         r"[_-]?real|test[_-]|[_-]test|sk-test).*$")


# ── mutations ─────────────────────────────────────────────────────────────────────────

def drop_pattern(name):
    def mutate(data):
        before = len(data["secrets"])
        data["secrets"] = [s for s in data["secrets"] if s["name"] != name]
        assert len(data["secrets"]) == before - 1, name
        # a published fixture names its pattern; without the pattern the file would be refused (an INFRA run)
        data["published_fixtures"] = [f for f in data.get("published_fixtures", []) if f["pattern"] != name]
    return ("json", mutate)


def json_edit(fn):
    return ("json", fn)


def code_edit(old, new):
    return ("code", (old, new))


def pattern_row(data, name):
    row = next((s for s in data["secrets"] if s["name"] == name), None)
    assert row is not None, f"no pattern {name} in the pattern file"
    return row


def no_value_check(data):
    for s in data["secrets"]:
        s.pop("value_check", None)


def dsn_any_length(data):
    row = pattern_row(data, "database-url-password")
    assert "{4,})@" in row["pattern"]
    row["pattern"] = row["pattern"].replace("{4,})@", "+)@")


def default_any(data):
    data["personal_data"]["email_block"] = "any"


def placeholder_on(name, words=False):
    def mutate(data):
        pattern_row(data, name)["placeholder_check"] = True
        if words:
            placeholder_words_back(data)
    return ("json", mutate)


def phrase_shape_back(data):
    data["placeholder_value"] = data["placeholder_value"][:-1] + "|[a-z]+(?:[-_][a-z]+)+[0-9]{0,4}$)"


def placeholder_words_back(data):
    data["placeholder_value"] = data["placeholder_value"][:-1] + OLD_PLACEHOLDER_WORDS + ")"


def no_bearer(data):
    row = pattern_row(data, "secret-name-assignment")
    for word in ("bearer|", "Bearer|", "BEARER|"):
        assert word in row["pattern"], word
        row["pattern"] = row["pattern"].replace(word, "")


def substring_names_back(data):
    pattern_row(data, "secret-name-assignment")["pattern"] = OLD_SUBSTRING_RULE


def back_reference_broken(data):
    for s in data["secrets"]:
        if s.get("value_check"):
            assert "\\1+$" in s["value_check"]["ignore_value"]
            s["value_check"]["ignore_value"] = s["value_check"]["ignore_value"].replace("\\1+$", "\x01+$")


def drop_ignored(name):
    def mutate(data):
        before = len(data["ignored_urls"])
        data["ignored_urls"] = [row for row in data["ignored_urls"] if row["name"] != name]
        assert len(data["ignored_urls"]) == before - 1, name
    return mutate


def password_regex_no_space(data):
    row = pattern_row(data, "password-assignment")
    old = r"""([^"'\r\n]{8,})"""
    assert old in row["pattern"], "the password-assignment value group"
    row["pattern"] = row["pattern"].replace(old, r"""([^"'\s]{8,})""")


def internal_exempt_again(data):
    data["personal_data"]["allowed_email_domains"].append("*.internal")


# name: (kind, change, the assertion (a FAIL line prefix) this mutant must turn red)
MUTANTS = {
    "E1: no openai-admin-key pattern": (*drop_pattern("openai-admin-key"), "G1 fires: openai-admin-key"),
    # owner rule 2026-10-06: chat webhook URLs are ignored (there is no webhook pattern; ignored_urls blanks them)
    "owner rule: ignored_urls never applied (code)": (
        *code_edit("    for regex in patterns.ignored_urls:\n", "    for regex in ():\n"),
        "webhooks: a slack webhook URL in .env under secret names is no finding"),
    "owner rule: the Slack row of ignored_urls removed (data)": (
        *json_edit(drop_ignored("slack-webhook")), "webhooks: a slack webhook URL in .env under secret names is no finding"),
    "E1: no secret-name-assignment pattern": (*drop_pattern("secret-name-assignment"), "G1 fires: secret-name-assignment"),
    "E1: no getenv-secret-default pattern": (*drop_pattern("getenv-secret-default"), "G1 fires: getenv-secret-default"),
    "E1: value_check ignored in the data": (*json_edit(no_value_check),
                                            "G1 near miss does not fire: a pagination cursor named next_token"),
    "E1: value_passes always true in code": (*code_edit("    if check is None:\n        return True\n",
                                                        "    return True\n    if check is None:\n        return True\n"),
                                             "G1 near miss does not fire: a pagination cursor named next_token"),
    "E1: value_check rules run on machine records too": (
        *code_edit("        if (not entropy and row.value_check is not None) or row.name in skip:\n",
                   "        if row.name in skip:\n"),
        "entropy: entropy=False also leaves out the value_check name rules"),
    "clean change false alarm: DSN password of any length": (
        *json_edit(dsn_any_length), "G1 near miss does not fire: a test DSN with a three character password"),
    "E5: shipped default email_block any": (*json_edit(default_any), "E5: the shipped default is email_block listed"),
    "E5: email_blocks always blocks": (*code_edit('    if mode == "any":\n        return True\n',
                                                  '    if True:\n        return True\n'),
                                       "E5: a company domain email in a test file warns"),
    "E5: registry domains not read": (*code_edit("            config.client_domains = tuple(sorted(set(domains)))\n", ""),
                                      "E5: a client domain from the client registry blocks"),
    # RQ-002
    "G-002-01: the placeholder test back on the AWS secret key (data check)": (
        *placeholder_on("aws-secret-access-key"), "G-002-01: provider patterns never take the placeholder filter"),
    "G-002-01: the phrase shape exemption back": (
        *json_edit(phrase_shape_back), "G-002-01 GPT: a database URL whose password is a three word phrase"),
    "G-002-01: the placeholder word list back": (
        *json_edit(placeholder_words_back), "G-002-01 varied: a placeholder word password is found"),
    "G-002-01: published fixtures not read": (
        *code_edit("    if not patterns.published_fixtures:\n        return False\n",
                   "    if True:\n        return False\n"),
        "G-002-01 varied: syntax or an exact published value is not a finding: AWS's own"),
    "G-002-01: --allow writes without a reason": (
        *code_edit("    if not why:\n        print(\"--allow needs", "    if False:\n        print(\"--allow needs"),
        "--allow: refused without --reason"),
    "G-002-02: parsed contexts switched off": (
        *code_edit("full_text: str | None = None, added: \"set[int] | None\" = None, structured: bool = True,",
                   "full_text: str | None = None, added: \"set[int] | None\" = None, structured: bool = False,"),
        "G-002-02 GPT: Python parentheses over lines is found"),
    "G-002-02: no concatenation in the Python reconstruction": (
        *code_edit("    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):\n",
                   "    if False:\n"), "G-002-02 GPT: two concatenated Python literals is found"),
    "G-002-02: YAML not parsed": (
        *code_edit('"yaml": _yaml_contexts,', '"yaml": lambda text, limits: [],'),
        "G-002-02 GPT: lowercase unquoted YAML is found"),
    "G-002-02: bearer not a signal word": (*json_edit(no_bearer), "G-002-02 GPT: an unknown credential name (bearer)"),
    "G-002-02: no entropy rule on reconstructed values": (
        *code_edit("        if entropy_ok and re.fullmatch", "        if False and re.fullmatch"),
        "G-002-02 varied: a high entropy value under any name, concatenated"),
    "G-002-02: diff mode does not read the whole file": (
        *code_edit("        if parsed_format(path):\n            if new:", "        if False:\n            if new:"),
        "--diff: a value changed inside an existing construct blocks"),
    "G-002-02: coverage limits not reported": (
        *code_edit("            if coverage is not None and path:\n", "            if False:\n"),
        "G-002-02: a file that does not parse and a format without a parser are named"),
    "G-002-03: substring names back": (*json_edit(substring_names_back), "G-002-03 GPT: authored_id"),
    "G-002-03: the repeated unit back reference broken": (
        *json_edit(back_reference_broken), "G-002-03: a value of one short unit repeated is not a key"),
    "G-002-07: client domain no longer judged first": (
        *code_edit("        if client_domain(domain, config):\n            return True\n", ""),
        "G-002-07: a client domain wins over the repository's own allowed domains"),
    # RQ-002 second re-check (GPT, 2026-10-06)
    "G-002-01 recheck: a password position refuses whitespace again (parsed values)": (
        *code_edit("            if (hit is None and len(value.strip()) >= PASSWORD_MIN_LENGTH",
                   "            if (hit is None and not any(c.isspace() for c in value) and len(value.strip()) >= "
                   "PASSWORD_MIN_LENGTH"),
        "G-002-01 recheck GPT: the same db_password rebuilt from concatenation is found"),
    "G-002-01 recheck: password-assignment refuses whitespace again (one line rule)": (
        *json_edit(password_regex_no_space), "G-002-01 recheck varied: a phrase password in a format without a parser"),
    "G-002-02 recheck: JavaScript parentheses not read": (
        *code_edit('        if w == "(":\n', '        if False:\n'),
        "G-002-02 recheck GPT: JavaScript concatenation with a nested parenthesized operand is found"),
    "G-002-02 recheck: JavaScript member assignment skipped": (
        *code_edit('            if word(j) != "=":                           # obj.name = value',
                   '            if True:                           # obj.name = value'),
        "G-002-02 recheck GPT: JavaScript member assignment built by concatenation is found"),
    "G-002-02 recheck: YAML block scalars not read": (
        *code_edit("        block = _YAML_BLOCK.match(raw)\n", "        block = None\n"),
        "G-002-02 recheck GPT: a YAML literal block scalar (|) is found"),
    "G-002-02 recheck: YAML flow mappings not read": (
        *code_edit('        if body.startswith(("{", "[")):\n', "        if False:\n"),
        "G-002-02 recheck GPT: a YAML flow mapping ({a: b}) is found"),
    "G-002-02 recheck: YAML name/value pairs not joined": (
        *code_edit('            elif name == "value" and column in pending:\n', "            elif False:\n"),
        "G-002-02 recheck varied: a Kubernetes name and value pair over two entries is found"),
    "G-002-02 recheck: Python list elements not read": (
        *code_edit("        if isinstance(value_node, (ast.List, ast.Tuple, ast.Set)):\n", "        if False:\n"),
        "G-002-02 recheck varied: a Python list of tokens is found"),
    "G-002-02 recheck: TOML not parsed": (
        *code_edit('    if pure.suffix == ".toml":\n        return "toml"\n', '    if pure.suffix == ".toml":\n        return None\n'),
        "G-002-02 recheck varied: a TOML multi-line string is found"),
    "G-002-02 recheck: Dockerfile RUN not read": (
        *code_edit("(ENV|ARG|RUN)", "(ENV|ARG)"), "G-002-02 hunt: a Dockerfile RUN export is found"),
    "G-002-02 recheck: construct coverage limits dropped": (
        *code_edit("            for line, name, why in limits:\n", "            for line, name, why in []:\n"),
        "G-002-02 recheck: a Python string repeated by * is a finding or a coverage limit"),
    "G-002-07: .internal a universal exemption again": (
        *json_edit(internal_exempt_again), "G-002-07: no universal exemption for an ordinary local part or private "
                                           "suffix: server.internal"),
}


# ── the runner ───────────────────────────────────────────────────────────────────────

@dataclass
class Outcome:
    status: str             # green, red, infra
    detail: str
    fails: list[str]


def tree_hashes(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*")) if p.is_file() and "__pycache__" not in p.parts}


def make_snapshot(work: Path) -> Path:
    snap = work / "snapshot"
    shutil.copytree(AWBP, snap / "awbp", ignore=shutil.ignore_patterns("__pycache__"))
    for rel in EXTRA:
        if (ROOT / rel).is_file():
            (snap / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / rel, snap / rel)
    return snap


def run_suite(tree: Path, runner: list[str]) -> Outcome:
    try:
        done = subprocess.run([*runner, str(tree / SUITE)], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=900)
    except subprocess.TimeoutExpired:
        return Outcome("infra", "timed out after 900 s", [])
    except OSError as error:
        return Outcome("infra", f"could not start: {error}", [])
    found = SUMMARY.findall(done.stdout)
    fails = [re.sub(r" - .*", "", line[len("FAIL: "):]) for line in done.stdout.splitlines() if line.startswith("FAIL: ")]
    if not found:
        return Outcome("infra", f"exit {done.returncode} without the suite's summary line (it did not complete); "
                                f"stdout {len(done.stdout)} chars", fails)
    passed, failed = (int(n) for n in found[-1])
    if done.returncode == 0 and failed == 0 and passed > 0:
        return Outcome("green", f"{passed} passed, 0 failed", [])
    if done.returncode == 1 and failed > 0 and len(fails) == failed:
        return Outcome("red", f"{passed} passed, {failed} failed", fails)
    return Outcome("infra", f"exit {done.returncode} disagrees with its summary {passed} passed, {failed} failed", fails)


def apply(tree: Path, kind: str, change) -> None:
    if kind == "json":
        path = tree / "awbp" / "secret-patterns.json"
        before = path.read_text(encoding="utf-8")
        data = json.loads(before)
        change(data)
        after = json.dumps(data, indent=2, ensure_ascii=False) + "\n"
        assert after != json.dumps(json.loads(before), indent=2, ensure_ascii=False) + "\n", "the mutation changed nothing"
        path.write_text(after, encoding="utf-8")
    else:
        path = tree / "awbp" / "secret_scan.py"
        text = path.read_text(encoding="utf-8")
        assert text.count(change[0]) == 1, f"mutation anchor found {text.count(change[0])} times: {change[0][:60]!r}"
        path.write_text(text.replace(change[0], change[1]), encoding="utf-8")


def classify(outcome: Outcome, expected: str) -> str:
    if outcome.status == "infra":
        return "INFRA"
    if outcome.status == "green":
        return "MISSED"
    return "CAUGHT" if any(name.startswith(expected) for name in outcome.fails) else "UNRELATED RED"


def measure(snap: Path, work: Path, runner: list[str], mutants: dict, jobs: int, tag: str) -> list[tuple]:
    def one(item):
        name, (kind, change, expected) = item
        tree = work / f"{tag}-{abs(hash(name)) % 10**8}"
        shutil.copytree(snap, tree)
        try:
            apply(tree, kind, change)
            outcome = run_suite(tree, runner)
        except Exception as error:      # an anchor or row the mutation needs is gone (StopIteration too): INFRA
            outcome = Outcome("infra", f"mutation not applied: {type(error).__name__}: {error}", [])
        finally:
            shutil.rmtree(tree, ignore_errors=True)
        return name, expected, outcome, classify(outcome, expected)
    with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
        return list(pool.map(one, mutants.items()))


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    work = Path(tempfile.mkdtemp(prefix="eg-secret-bugback-"))
    python = [sys.executable, "-B"]
    try:
        snap = make_snapshot(work)
        frozen = tree_hashes(snap)
        base_tree = work / "baseline"
        shutil.copytree(snap, base_tree)
        baseline = run_suite(base_tree, python)
        shutil.rmtree(base_tree, ignore_errors=True)
        print(f"snapshot: {len(frozen)} files frozen from {AWBP}")
        print(f"baseline: {baseline.status} ({baseline.detail})")
        if baseline.status != "green":
            for line in baseline.fails[:10]:
                print(f"    baseline FAIL: {line[:160]}")
            print("MEASUREMENT FAILED: the baseline is not green, so no mutant can be judged")
            return 2
        results = measure(snap, work, python, MUTANTS, args.jobs, "m")
        for name, expected, outcome, verdict in results:
            print(f"{verdict} {name}: {outcome.detail}")
            if verdict != "CAUGHT":
                print(f"    expected red: {expected}")
                for line in outcome.fails[:3]:
                    print(f"    FAIL: {line[:160]}")
        caught = sum(1 for r in results if r[3] == "CAUGHT")
        counts = {v: sum(1 for r in results if r[3] == v) for v in ("CAUGHT", "MISSED", "UNRELATED RED", "INFRA")}
        print(f"{caught} of {len(results)} mutants caught by their named assertion; {counts}")
        # The control: a scanner process that exits 127 with empty output must not be counted as a catch.
        fake = [sys.executable, "-c", "import sys; sys.exit(127)"]
        control = measure(snap, work, fake, dict(list(MUTANTS.items())[:3]), args.jobs, "c")
        control_caught = sum(1 for r in control if r[3] == "CAUGHT")
        control_ok = control_caught == 0 and all(r[3] == "INFRA" for r in control)
        print(f"infrastructure control (exit 127, empty output, {len(control)} mutants): "
              f"{[r[3] for r in control]} -> {'fails the measurement, as it must' if control_ok else 'COUNTED AS CAUGHT'}")
        unchanged = tree_hashes(snap) == frozen
        print(f"snapshot unchanged after every run: {unchanged}")
        ok = caught == len(results) and control_ok and unchanged
        print("MEASUREMENT " + ("PASSED" if ok else "FAILED"))
        return 0 if ok else 1
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
