#!/usr/bin/env python3
"""The T3 SAST gate asks gate_policy for its bar (awbp/templates/ci/sast_gate.py, gate_policy.py, gate-policy.json).

    python -B awbp/tests/test_sast_policy.py

Each case installs the three files as a repository has them, in .earned-green/ci/, and feeds the gate one change with
findings in the documented Semgrep and Bandit JSON shapes. Rule ids and paths are the real ones of the 88 failed runs
reviewed on 6 Nov 2026 (workstream eg-ci-slack-notifications), so a row of the policy that does not really match a real
id shows here. An injection finding gets no proof: it goes to the policy like any other new high. Also: a repository with a copy from before the policy, and a copy with a file missing, keep working and
stay strict; a file that cannot be read stops the gate.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
CI = TESTS.parent / "templates" / "ci"
PY = sys.executable
PASS: list[str] = []
FAIL: list[str] = []
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
ENV.pop("GITHUB_ACTIONS", None)

SHA1 = "python.lang.security.insecure-hash-algorithms.insecure-hash-algorithm-sha1"
TELEGRAM = "generic.secrets.security.detected-telegram-bot-api-key.detected-telegram-bot-api-key"
OUTBOUND = "earned-green.ci.hermes-outbound-request-to-caller-url"
PROD, TEST = "app/service.py", "tests/agent/test_service.py"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=120)


def git(repo: Path, *args: str) -> str:
    out = run(["git", "-c", "user.name=eg-test", "-c", "user.email=eg-test@example.invalid", "-c",
               "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=repo)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr}")
    return out.stdout.strip()


def semgrep(rule: str, path: str, severity: str = "ERROR", cwe: str = "", line: int = 1) -> dict:
    meta = {"cwe": [cwe]} if cwe else {}
    return {"check_id": rule, "path": path, "start": {"line": line}, "end": {"line": line},
            "extra": {"severity": severity, "message": "fictional finding", "metadata": meta}}


def bandit(rule: str, path: str, cwe: int = 327, line: int = 1) -> dict:
    return {"test_id": rule, "filename": path, "line_number": line, "line_range": [line], "issue_severity": "HIGH",
            "issue_confidence": "HIGH", "issue_text": "fictional finding", "issue_cwe": {"id": cwe}}


class Repo:
    """A repository whose change adds line 1 of PROD and of TEST; the gate files are copied in as setup writes them."""

    count = 0

    def __init__(self, tmp: Path, files: tuple[str, ...] = ("sast_gate.py", "gate_policy.py", "gate-policy.json"),
                 base_files: dict[str, str] | None = None, head_files: dict[str, str] | None = None,
                 lines: dict[str, str] | None = None):
        Repo.count += 1
        self.dir = tmp / f"r{Repo.count}"
        self.dir.mkdir()
        self.ci = self.dir / ".earned-green" / "ci"
        self.ci.mkdir(parents=True)
        for name in files:
            shutil.copy2(CI / name, self.ci / name)
        git(self.dir, "init", "-q", "-b", "main")
        self.write({"README.md": "base\n", **(base_files or {})})
        git(self.dir, "add", ".")
        git(self.dir, "commit", "-q", "-m", "base")
        self.base = git(self.dir, "rev-parse", "HEAD")
        self.write({PROD: "x = 1\n", TEST: "y = 1\n", **(lines or {}), **(head_files or {})})
        git(self.dir, "add", ".")
        git(self.dir, "commit", "-q", "-m", "change")

    def write(self, files: dict[str, str]) -> None:
        for rel, text in files.items():
            target = self.dir / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", newline="\n")

    def gate(self, semgrep_rows=(), bandit_rows=(), errors=(), paths=None, bandit_errors=()):
        report = self.dir.parent / f"{self.dir.name}-semgrep.json"
        report2 = self.dir.parent / f"{self.dir.name}-bandit.json"
        data = {"results": list(semgrep_rows), "errors": list(errors)}
        report.write_text(json.dumps({**data, **({"paths": paths} if paths else {})}), encoding="utf-8")
        report2.write_text(json.dumps({"results": list(bandit_rows), "errors": list(bandit_errors)}), encoding="utf-8")
        return run([PY, "-B", str(self.ci / "sast_gate.py"), "--base", self.base, "--semgrep", str(report),
                    "--bandit", str(report2)], cwd=self.dir)


def accepted(*rows: tuple[str, str, str]) -> str:
    return json.dumps({"entries": [{"check": "sast", "rule": rule, "path": path, "reason": reason, "by": "a reviewer",
                                    "date": "2026-11-06"} for rule, path, reason in rows]})


def blocks(out) -> bool:
    return out.returncode == 1 and "BLOCK " in out.stdout


def test_weak_hash(tmp: Path) -> None:
    repo = Repo(tmp)
    out = repo.gate([], [bandit("B324", PROD)])
    check("B324 alone on a new production line is reported, not blocked", out.returncode == 0 and "BLOCK" not in out.stdout,
          out.stdout)
    check("the note says why, with the policy's reason and that the finding stands",
          "report only by the gate policy for production paths (0 real of 6; a weak hash is a defect only on sensitive "
          "data, which this rule cannot see)" in out.stdout and "[bandit B324" in out.stdout, out.stdout)
    # The real shape of all 6 firings: Bandit's HIGH merged on one line with Semgrep's WARNING rule on the same CWE.
    out = repo.gate([semgrep(SHA1, PROD, "WARNING", "CWE-327: Use of a Broken or Risky Cryptographic Algorithm")],
                    [bandit("B324", PROD)])
    check("B324 merged with Semgrep's SHA1 warning, the real shape: reported, both rules named",
          out.returncode == 0 and f"bandit B324; semgrep {SHA1}" in out.stdout and "report only" in out.stdout, out.stdout)
    out = repo.gate([semgrep(SHA1, PROD, "ERROR", "CWE-327: x")], [bandit("B324", PROD)])
    check("if that Semgrep rule were high it is listed, not reported, so the merged finding blocks", blocks(out), out.stdout)


def test_rule_rows_really_match(tmp: Path) -> None:
    """The rule ids of the real findings, then the same ids as Semgrep writes them for a rule file elsewhere."""
    table = [
        (TELEGRAM, PROD, True, "provider key format, production"),
        (TELEGRAM, TEST, True, "provider key format, test path: blocks everywhere"),
        ("generic.secrets.security.detected-slack-webhook.detected-slack-webhook", TEST, True, "another provider rule"),
        (f".earned-green.ci.{TELEGRAM}", TEST, True, "the pack read from a dotted folder"),
        (f"home.runner.work.repo.repo..earned-green.ci.{TELEGRAM}", TEST, True, "an absolute config path"),
        (f"vendored/rules.{TELEGRAM}", TEST, True, "a slash left in the prefix"),
        (OUTBOUND, TEST, False, "a Hermes rule in a test path (R8, 0 real of 4)"),
        (OUTBOUND, PROD, True, "the same rule in production"),
        (f".{OUTBOUND}", TEST, False, "with its leading dot"),
        ("earned-green.ci.hermes-yaml-unsafe-load", "tests/security/conftest.py", False, "a conftest is a test path"),
        ("earned-green.ci.hermes-sqlalchemy-text-from-strings", "tests/unit/worker/test_live_calls.py", False, "test path"),
        ("earned-green.repo-sql-to-query-helper", PROD, True, "the repository's own rule, production"),
        ("yaml.github-actions.security.secrets-inherit.secrets-inherit", ".github/workflows/eg-ci.yml", True,
         "secrets-inherit, kept"),
        ("python.lang.security.use-defused-xml-parse.use-defused-xml-parse", "tools/ci_durations.py", True, "repo tool, kept"),
        ("a.rule.nobody.listed", TEST, False, "unlisted rule in a test path, by sast:*"),
    ]
    for rule, path, want, label in table:
        repo = Repo(tmp, lines={path: "z = 1\n"})
        out = repo.gate([semgrep(rule, path)])
        check(f"{label}: {rule} in {path} {'blocks' if want else 'is reported'}",
              blocks(out) if want else (out.returncode == 0 and "report only by the gate policy" in out.stdout), out.stdout)
    sys.path.insert(0, str(CI))
    import gate_policy
    sys.path.insert(0, str(CI))
    import sast_gate
    policy = gate_policy.load_policy()
    for raw, want in ((f".earned-green.ci.{TELEGRAM}", f"semgrep {TELEGRAM}"),
                      (f"a.b..{TELEGRAM}", f"semgrep {TELEGRAM}"),
                      (TELEGRAM, f"semgrep {TELEGRAM}"),
                      (f".{OUTBOUND}", f"semgrep {OUTBOUND}"),
                      (f"tmp..x.{OUTBOUND}", f"semgrep tmp.x.{OUTBOUND}")):
        check(f"policy_rule({raw})", sast_gate.policy_rule(f"semgrep {raw}", policy) == want,
              sast_gate.policy_rule(f"semgrep {raw}", policy))
    check("policy_rule leaves a Bandit id alone", sast_gate.policy_rule("bandit B324", policy) == "bandit B324")


def test_nothing_is_lost(tmp: Path) -> None:
    repo = Repo(tmp)
    out = repo.gate([semgrep(OUTBOUND, TEST)])
    check("a reported finding keeps file, line and rule in the output", f"{TEST}:1 [semgrep {OUTBOUND}]" in out.stdout, out.stdout)
    out = repo.gate([semgrep(OUTBOUND, "tests/old.py")])
    check("a high finding on an unchanged line stays an existing high note", "existing high tests/old.py" in out.stdout, out.stdout)


def test_suppression(tmp: Path) -> None:
    word = "no" + "sec"
    repo = Repo(tmp, lines={PROD: f"x = 1  # {word} B602\n", TEST: f"y = 1  # {word}\n"})
    out = repo.gate()
    check("a bare suppression blocks, production and test path", blocks(out) and out.stdout.count("[suppression]") == 2,
          out.stdout)
    repo = Repo(tmp, lines={PROD: f"x = 1  # {word} B602  # eg-reason: the command is a fixed literal list\n"})
    out = repo.gate()
    check("a suppression with eg-reason passes", out.returncode == 0 and "[suppression]" not in out.stdout, out.stdout)


def test_accepted(tmp: Path) -> None:
    file = ".earned-green/accepted-findings.json"
    reason = "reads a fixed internal address"
    head = {file: accepted((f"semgrep {OUTBOUND}", PROD, reason))}
    repo = Repo(tmp, head_files=head)
    out = repo.gate([semgrep(OUTBOUND, PROD)])
    check("an accepted finding is a note with its reason, not a block", out.returncode == 0 and "BLOCK" not in out.stdout
          and f"accepted in {file} ({reason})" in out.stdout, out.stdout)
    check("an acceptance the change itself adds is named", f"this change accepts semgrep {OUTBOUND} in {PROD}" in out.stdout,
          out.stdout)
    repo = Repo(tmp, base_files=head)
    out = repo.gate([semgrep(OUTBOUND, PROD)])
    check("one already on the base is not named as this change's", out.returncode == 0
          and "this change accepts" not in out.stdout, out.stdout)
    repo = Repo(tmp, head_files=head, lines={"app/other.py": "z = 1\n"})
    out = repo.gate([semgrep(OUTBOUND, "app/other.py")])
    check("an acceptance covers its exact file only", blocks(out), out.stdout)
    repo = Repo(tmp, head_files={file: accepted((f"semgrep .{OUTBOUND}", PROD, reason))})
    out = repo.gate([semgrep(f".{OUTBOUND}", PROD)])
    check("an entry copied from a prefixed id in the log matches too", out.returncode == 0, out.stdout)
    cwe = "CWE-89: SQL Injection"
    both = [semgrep("earned-green.ci.hermes-sql-built-from-parameter", PROD, "ERROR", cwe), bandit("B608", PROD, 89)]
    repo = Repo(tmp, head_files={file: accepted(("bandit B608", PROD, reason))})
    out = repo.gate(both[:1], both[1:])
    check("a merged finding with one of its two blocking rules accepted still blocks", blocks(out), out.stdout)
    repo = Repo(tmp, head_files={file: accepted(("bandit B608", PROD, reason),
                                                ("semgrep earned-green.ci.hermes-sql-built-from-parameter", PROD, reason))})
    out = repo.gate(both[:1], both[1:])
    check("with both accepted it is a note", out.returncode == 0 and "accepted in" in out.stdout, out.stdout)
    repo = Repo(tmp, head_files={file: accepted(("suppression", PROD, reason))}, lines={PROD: "x = 1  # no" "sec\n"})
    out = repo.gate()
    check("an acceptance of a bare suppression is unusable: exit 2", out.returncode == 2 and "can never be accepted" in out.stdout,
          (out.returncode, out.stdout))
    repo = Repo(tmp, head_files={file: accepted((f"semgrep {TELEGRAM}", PROD, reason))})
    out = repo.gate([semgrep(TELEGRAM, PROD)])
    check("an acceptance of a provider key format is unusable: exit 2", out.returncode == 2 and "can never be accepted" in out.stdout,
          (out.returncode, out.stdout))
    repo = Repo(tmp, head_files={file: accepted((f"semgrep vendored.{TELEGRAM}", PROD, reason))})
    out = repo.gate([semgrep(f"vendored.{TELEGRAM}", PROD)])
    check("written with a folder in front it gets past the file, and the gate still blocks", blocks(out), out.stdout)


def test_copies(tmp: Path) -> None:
    high = [semgrep(OUTBOUND, TEST)]
    weak = [bandit("B324", PROD)]
    repo = Repo(tmp, files=("sast_gate.py",))
    out = repo.gate(high)
    check("gate_policy.py missing beside a new gate: no crash, a test path finding blocks, and it says so", blocks(out)
          and "gate_policy.py is not beside sast_gate.py" in out.stdout, (out.returncode, out.stdout, out.stderr[-300:]))
    out = repo.gate([], weak)
    check("gate_policy.py missing: B324 blocks, the strict bar", blocks(out), out.stdout)
    repo = Repo(tmp, files=("sast_gate.py", "gate_policy.py"))
    out = repo.gate([], weak)
    check("gate-policy.json missing: every new high blocks, and it says so", blocks(out)
          and "gate-policy.json is not beside sast_gate.py" in out.stdout, out.stdout)
    repo = Repo(tmp)
    (repo.ci / "gate-policy.json").write_text("{not json", encoding="utf-8")
    out = repo.gate(high)
    check("a malformed policy stops the gate with exit 2, never a pass", out.returncode == 2 and "unreadable" in out.stdout,
          (out.returncode, out.stdout))
    repo = Repo(tmp, head_files={".earned-green/accepted-findings.json": "{not json"})
    out = repo.gate(high)
    check("a malformed accepted file stops the gate with exit 2", out.returncode == 2, (out.returncode, out.stdout))
    # An old copy: what repositories hold today. It reads no policy, so it blocks as it did.
    old = subprocess.run(["git", "show", "b8d9959:awbp/templates/ci/sast_gate.py"], cwd=TESTS, capture_output=True)
    if old.returncode != 0:
        check("the old gate is in git history", False, old.stderr[:300])
        return
    repo = Repo(tmp, files=())
    (repo.ci / "sast_gate.py").write_bytes(old.stdout)
    out = repo.gate(high, weak)
    check("an old sast_gate.py beside no policy stays as strict: both findings block", out.returncode == 1
          and out.stdout.count("BLOCK ") == 2, out.stdout)
    repo = Repo(tmp, files=("gate_policy.py", "gate-policy.json"))
    (repo.ci / "sast_gate.py").write_bytes(old.stdout)
    out = repo.gate(high, weak)
    check("an old sast_gate.py beside new policy files ignores them and stays strict", out.stdout.count("BLOCK ") == 2,
          out.stdout)


def test_catalogue() -> None:
    sys.path.insert(0, str(TESTS.parent))
    import ci_templates
    t3 = {item.dest: item for item in ci_templates.catalogue() if item.template == "T3"}
    check("T3 ships the policy module and its data beside the gate", {".earned-green/ci/gate_policy.py",
          ".earned-green/ci/gate-policy.json", ".earned-green/ci/sast_gate.py"} <= set(t3), sorted(t3))
    check("every T3 source exists", all(item.source.is_file() for item in t3.values()))


# A new injection high in production blocks, whatever the code looks like. These five shapes (the third review,
# 6 Nov 2026) each passed a hand written proof end to end through real Bandit and Semgrep: the row is Bandit's for
# each. The proof is gone, so none of them can pass again.
FIVE = {
    "a parameter reassigned": ("app.py", 5, "import os, sys\n\n\ndef run(cmd):\n    cmd = sys.argv[1]\n    os.system(cmd)\n\n\n"
                               "def main():\n    run('ls')\n", 6),
    "a closure hiding a constant": ("app.py", 7, "import os, sys\n\nCMD = 'ls'\n\n\ndef outer(CMD):\n    def inner():\n"
                                    "        os.system(CMD)\n    inner()\n\n\ndef main():\n    outer(sys.argv[1])\n", 8),
    "a list filled by a helper": ("app.py", 9, "import os, sys\n\n\ndef fill(parts, extra):\n    parts.append(extra)\n\n\n"
                                  "def main():\n    parts = ['ls']\n    fill(parts, sys.argv[1])\n    os.system(' '.join(parts))\n", 11),
    "a module name rebound from another file": ("app.py", 6, "import os, sys\n\nCMD = 'ls'\n\n\ndef run():\n    os.system(CMD)\n", 7),
    "a sink in an if test": ("app.py", 6, "import os, sys\n\n\ndef main():\n    if os.system(f'ls {sys.argv[1]}'):\n        pass\n", 5),
}


def test_injection(tmp: Path) -> None:
    for label, (path, _old, text, line) in FIVE.items():
        extra = {"cli.py": "import sys, app\napp.CMD = sys.argv[1]\napp.run()\n"} if "another file" in label else {}
        repo = Repo(tmp, head_files={path: text, **extra})
        out = repo.gate([], [bandit("B605", path, 78, line)])
        check(f"a new injection high in production blocks: {label}", blocks(out) and f"BLOCK {path}:{line} [bandit B605" in out.stdout,
              out.stdout)
    sink = "import os\n\n\ndef run(cmd):\n    os.system(cmd)"
    reason = "eg-reason: cmd is a fixed literal list here"
    word = "no" "sec"
    # The scanner honours the comment, so no row reaches the gate: the reason must still show.
    repo = Repo(tmp, head_files={"app.py": f"{sink}  # {word} B605  # {reason}\n"})
    out = repo.gate()
    check("a reason on the line passes and is shown", out.returncode == 0 and f"suppressed by a person app.py:5 ({reason})" in out.stdout,
          out.stdout)
    out = repo.gate([], [bandit("B605", "app.py", 78, 5)])
    check("a finding a scanner still reports there is a note with the reason", out.returncode == 0
          and f"cleared on its own line ({reason})" in out.stdout and "BLOCK" not in out.stdout, out.stdout)
    repo = Repo(tmp, head_files={"app.py": f"{sink}  # {word} B605\n"})
    out = repo.gate([], [bandit("B605", "app.py", 78, 5)])
    check("the same line without the reason blocks twice", blocks(out) and out.stdout.count("BLOCK ") == 2, out.stdout)
    repo = Repo(tmp, head_files={"app.py": f"{sink}  # {reason}\n"})
    out = repo.gate([], [bandit("B605", "app.py", 78, 5)])
    check("a reason with no suppression clears nothing", blocks(out), out.stdout)
    key = "TOKEN = 'x'"
    repo = Repo(tmp, head_files={"app.py": f"{key}  # {word}  # {reason}\n"})
    out = repo.gate([semgrep(TELEGRAM, "app.py")])
    check("a reason never clears a rule that blocks everywhere", blocks(out), out.stdout)
    repo = Repo(tmp, head_files={"app.py": f"{sink}  # {word} B605  # {reason}\n", "b.py": "x = 1\n"})
    out = repo.gate([], [bandit("B605", "b.py", 78, 1)])
    check("a reason covers its own line only", blocks(out), out.stdout)


def test_line_above(tmp: Path) -> None:
    word = "no" "semgrep"
    reason = "eg-reason: a fixed literal, read by a person"
    base = {"app.py": f"# {word}\nx = 1\n"}
    repo = Repo(tmp, base_files=base, head_files={"app.py": f"# {word}\neval(s)\nx = 1\n"})
    out = repo.gate()
    check("an added line under an unchanged comment Semgrep honours blocks as a bare suppression", blocks(out)
          and "app.py:2 [suppression]" in out.stdout, out.stdout)
    repo = Repo(tmp, base_files={"app.py": f"# {word}  # {reason}\nx = 1\n"},
                head_files={"app.py": f"# {word}  # {reason}\neval(s)\nx = 1\n"})
    out = repo.gate()
    check("with the reason on that comment it passes and is shown", out.returncode == 0 and f"app.py:2 ({reason})" in out.stdout,
          out.stdout)
    repo = Repo(tmp, base_files=base, head_files={"app.py": f"# {word}\neval(s)  # {reason}\nx = 1\n"})
    out = repo.gate()
    check("with the reason on the added line it passes too", out.returncode == 0, out.stdout)
    for label, above, added in (("code before the comment, which Semgrep does not honour", f"z = 1  # {word}", "eval(s)"),
                                ("nosec above, which no scanner honours there", "# no" "sec", "eval(s)"),
                                ("a blank line added", f"# {word}", "")):
        repo = Repo(tmp, base_files={"app.py": f"{above}\nx = 1\n"}, head_files={"app.py": f"{above}\n{added}\nx = 1\n"})
        out = repo.gate()
        check(f"not hidden: {label}", out.returncode == 0 and "[suppression]" not in out.stdout, out.stdout)
    repo = Repo(tmp, base_files={"app.py": f"# {word}\nx = 1\n"}, head_files={"app.py": f"# {word}\nx = 2\n", "b.py": "y = 1\n"})
    out = repo.gate()
    check("a changed line under the comment is an added line too", blocks(out), out.stdout)


def test_not_checked(tmp: Path) -> None:
    """A file no rule ran on that the change touches is not a clean file. Other scanner notes stay notes: 32 of the 88
    saved runs have them (PartialParsing on workflow, tsx and html files; Bandit on templates that are not Python)."""
    wording = "scan failed; coverage is unverified"

    def sem(kind, path=PROD):
        return {"type": kind, "path": path, "message": "fictional"}

    repo = Repo(tmp)
    for label, kind in (("a timeout", ["Timeout", "rule"]), ("a plain timeout", "Timeout"), ("out of memory", "Out of memory")):
        out = repo.gate(errors=[sem(kind)])
        check(f"{label} on a touched file: red, the wording the workflow reads, the file named", out.returncode == 1
              and f"{wording}: no rule ran on {PROD}" in out.stdout and "UNVERIFIED " + PROD in out.stdout, out.stdout)
    out = repo.gate(paths={"scanned": [], "skipped": [{"path": PROD, "reason": "too_big"}]})
    check("over the size limit in paths.skipped on a touched file: red", out.returncode == 1 and wording in out.stdout
          and f"UNVERIFIED {PROD} [too_big]" in out.stdout, out.stdout)
    for label, kwargs in (("a timeout on a file the change does not touch", {"errors": [sem(["Timeout", "rule"], "app/old.py")]}),
                          ("over the limit on an untouched file", {"paths": {"skipped": [{"path": "app/old.py", "reason": "too_big"}]}}),
                          ("PartialParsing on a touched file", {"errors": [sem(["PartialParsing", "x"])]}),
                          ("another syntax error on a touched file", {"errors": [sem("Other syntax error")]}),
                          ("a file .semgrepignore skipped", {"paths": {"skipped": [{"path": PROD, "reason": "semgrepignore_patterns_match"}]}}),
                          ("Bandit could not parse a touched file", {"bandit_errors": [{"filename": PROD, "reason": "syntax error"}]})):
        out = repo.gate(**kwargs)
        check(f"stays a printed note, the step passes: {label}", out.returncode == 0 and wording not in out.stdout, out.stdout)
    out = repo.gate([semgrep(OUTBOUND, PROD)], errors=[sem(["Timeout", "rule"], TEST)])
    check("a real block beside a timeout stays the change's: no scan failed wording, so no SETUP", blocks(out)
          and wording not in out.stdout and "UNVERIFIED " + TEST in out.stdout, out.stdout)


def test_review_policy() -> None:
    """Accepted findings on a row that blocks everywhere, in process (the review's E5)."""
    sys.path.insert(0, str(CI))
    import gate_policy
    import sast_gate
    policy = gate_policy.load_policy()
    aws = "generic.secrets.security.detected-aws-access-key-id"
    for label, rule in (("the rule itself", aws), ("with a folder in front", f"vendored.ci.{aws}")):
        finding = {"tool": "semgrep", "rule": rule, "path": PROD, "rules": [f"semgrep {rule}"],
                   "high_rules": [f"semgrep {rule}"]}
        row = {"check": "sast", "rule": f"semgrep {rule}", "path": PROD, "reason": "a fixture", "by": "a", "date": "d"}
        check(f"policy_block keeps a provider key format blocked whatever is accepted: {label}",
              sast_gate.policy_block(finding, policy, [row]) == (True, ""), sast_gate.policy_block(finding, policy, [row]))


COMMENTS = {
    "app/a.py": ("x = eval(s)  # nosec", True),
    "app/b.py": ("x = eval(s)  # nosemgrep", True),
    "app/c.js": ("eval(s) // nosemgrep", True),
    "app/d.js": ("eval(s) /* nosemgrep */", True),
    "app/e.js": ("eval(s) /* nosemgrep: javascript.lang.security.audit.eval */", True),
    "app/f.ts": ("/* nosemgrep */ eval(s)", True),
    "app/g.js": ("eval(s) /* nosec */", True),
    "app/h.py": ("x = eval(s)  # nosec: B307", True),
    "app/i.ts": ("-- nosemgrep", True),
    "app/j.js": ("eval(s) -- nosemgrep", True),
    "app/k.jsx": ("<!-- nosemgrep --> <b/>", True),
    "app/l.js": ("/*\u00a0NOSEMGREP */", True),
    "app/s.py": ("x = eval(s)  # nosem", True),
    "app/t.py": ("x = eval(s)  # NOSEM: a.rule", True),
    "app/u.js": ("eval(s) // nosem", True),
    "app/v.py": ("x = eval(s)  # nosemantics of this", False),
    "app/m.py": ("x = eval(s)  # noqa: S307", False),
    "app/n.py": ('x = "plain text about nosec with no comment"', False),
    "app/o.py": ('x = "tool--nosemgrep"', False),
    "app/p.js": ("eval(s) /* nosemgrep */ // eg-reason: the text is a fixed literal", False),
    "app/w.py": ("x = eval(s)  # nosem  # eg-reason: the text is a fixed literal", False),
}


def test_review_suppression() -> None:
    sys.path.insert(0, str(CI))
    import gate_policy
    import sast_gate
    lines = {(path, 1): text for path, (text, _want) in COMMENTS.items()}
    found, _notes = sast_gate.judge([], {}, lines, True, None, gate_policy.load_policy(), [])
    seen = {row.split(":")[0] for row in found}
    for path, (text, want) in COMMENTS.items():
        check(f"{text!r} {'blocks' if want else 'passes'}", (path in seen) is want, sorted(seen))


def test_named_suppression(_area: Path) -> None:
    sys.path.insert(0, str(CI))
    import sast_gate as sast

    rule = ["semgrep python.lang.security.dangerous-system-call"]
    hash_no = "# " + "nos" + "em" + "grep"
    hash_ns = "# " + "nos" + "ec"
    reason = "  # eg-reason: the command is fixed in this file"
    check("a named comment for another rule clears nothing", sast._line_reason("os.system(c)  " + hash_no + ": some-other-rule" + reason, rule) == "")
    check("a named comment for this rule clears", sast._line_reason("os.system(c)  " + hash_no + ": dangerous-system-call" + reason, rule) != "")
    check("part of a rule name clears nothing", sast._line_reason("os.system(c)  " + hash_no + ": python" + reason, rule) == ""
          and sast._line_reason("os.system(c)  " + hash_no + ": a" + reason, rule) == "")
    check("the whole rule id clears", sast._line_reason("os.system(c)  " + hash_no + ": python.lang.security.dangerous-system-call" + reason, rule) != "")
    shared = {"path": "a.py", "start": 1, "end": 1, "cwe": "CWE-95", "message": "m"}
    both = [{**shared, "tool": "semgrep", "rule": "x.exec-detected", "high": True}, {**shared, "tool": "bandit", "rule": "B102", "high": False}]
    blocks, _notes = sast.judge(both, {"a.py": {1}}, {("a.py", 1): "exec(x)  " + hash_ns + " B102" + reason}, True, Path("."), {"default": "block", "rules": {}})
    check("a comment naming a rule that does not block clears nothing", bool(blocks), blocks)
    check("a bare comment clears", sast._line_reason("os.system(c)  " + hash_no + reason, rule) != "")
    check("a bandit code for another test clears nothing", sast._line_reason("x  " + hash_ns + " B101" + reason, ["bandit B602"]) == "")
    check("a bandit code for this test clears", sast._line_reason("x  " + hash_ns + " B602, B101" + reason, ["bandit B602"]) != "")
    check("a plain bandit comment clears", sast._line_reason("x  " + hash_ns + reason, ["bandit B602"]) != "")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-sast-policy-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for fn in (test_weak_hash, test_rule_rows_really_match, test_nothing_is_lost, test_suppression, test_accepted,
                   test_copies, test_injection, test_line_above, test_not_checked, test_named_suppression):
            area = tmp / fn.__name__
            area.mkdir()
            try:
                fn(area)
            except Exception as exc:          # a crash in one area is a failure, not a silent stop
                check(f"{fn.__name__} ran without crashing", False, repr(exc))
    test_catalogue()
    test_review_policy()
    test_review_suppression()
    for row in FAIL:
        print("FAIL " + row)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
