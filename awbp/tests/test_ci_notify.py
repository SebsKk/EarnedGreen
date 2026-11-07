#!/usr/bin/env python3
"""Tests for awbp/ci_notify.py: every row of the workstream's who gets it and when tables, with fake Slack and GitHub.

    python -B awbp/tests/test_ci_notify.py

The workflow parts run for real: the Verdict step's shell runs under bash, the HTTP layer against a local server.
Secrets and client names in these tests are fictional.
"""
from __future__ import annotations

import base64
import contextlib
import http.server
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
REPO = AWBP.parent
sys.path.insert(0, str(AWBP))
import ci_findings as F  # noqa: E402
import ci_notify as N  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail != '' and not condition else ''}")


PEOPLE = {"channel": "CEGCI", "owners": {"setup": ["kopok2", "SebsKk"], "eg": ["SebsKk"]},
          "people": {"SebsKk": {"slack": "USEB"}, "kopok2": {"slack": "UKAR"}, "albionbegaj": {"slack": "UALB"},
                     "nobody": {"slack": ""}}}


class FakeSlack(N.Slack):
    def __init__(self, fail: bool = False) -> None:
        super().__init__("x", False)
        self.fail = fail

    def _call(self, method, payload):
        self.sent.append({"method": method, **payload})
        return None if self.fail else {"ok": True, "channel": payload["channel"], "ts": str(len(self.sent))}


class FakeGitHub:
    """One repository's issues, runs and branches, in memory."""

    def __init__(self, runs=None, branches=("main",), commits=None, broken=False) -> None:
        self.repo = "Hermes-Intelligence/Sample"
        self.issue = None
        self.runs, self.branches, self.commits, self.broken = runs or {}, set(branches), commits or {}, broken

    def exists(self, path):
        return path.rsplit("/", 1)[-1] in self.branches

    def call(self, method, path, body=None):
        if self.broken:
            return None
        if path.startswith(f"/repos/{self.repo}/issues?"):
            return [self.issue] if self.issue else []
        if method == "POST" and path.endswith("/issues"):
            self.issue = {"number": 1, "title": body["title"], "body": body["body"], "state": "open", "html_url": "https://x/1"}
            return self.issue
        if method == "PATCH":
            self.issue.update(body)
            return self.issue
        if "/actions/runs?" in path:
            branch = re.search(r"branch=([^&]+)", path).group(1)
            return {"workflow_runs": self.runs.get(branch, [])}
        if "/commits?" in path:
            return self.commits.get(re.search(r"path=([^&]+)", path).group(1).replace("%2F", "/"), [])
        return {"default_branch": "main"}


def event(tmp: Path, name="pull_request", branch="feature", author="albionbegaj", actor="albionbegaj", attempt="1", trigger="",
          default="main", **env) -> None:
    payload = {"repository": {"default_branch": default}}
    if name == "pull_request":
        payload["pull_request"] = {"number": 31, "user": {"login": author}, "head": {"ref": branch, "sha": "a" * 40}}
    path = tmp / "event.json"
    path.write_text(json.dumps(payload), encoding="utf-8")
    os.environ.update({"GITHUB_EVENT_PATH": str(path), "GITHUB_EVENT_NAME": name, "GITHUB_REPOSITORY": "Hermes-Intelligence/Sample",
                       "GITHUB_REF_NAME": branch, "GITHUB_SHA": "b" * 40, "GITHUB_ACTOR": actor, "GITHUB_RUN_ATTEMPT": attempt,
                       "GITHUB_TRIGGERING_ACTOR": trigger or actor, "GITHUB_RUN_ID": "7", "EG_FORGED": env.get("forged", "false"),
                       "EG_CHECKS": env.get("checks", "INSTALL=success TESTS=failure"), "EG_RESULT": env.get("result", "failure"),
                       "EG_TESTS_LABEL": env.get("label", ""), "EG_FINDINGS": env.get("findings", "[]")})


def run(slack, github, people=None) -> int:
    with contextlib.redirect_stdout(io.StringIO()):
        return N.notify(slack, github, people or PEOPLE)


def sweep(slack, github, people=None) -> int:
    with contextlib.redirect_stdout(io.StringIO()):
        return N.sweep(slack, github, people or PEOPLE)


TEST_FINDING = json.dumps([{"check": "TESTS", "rule": "test_a", "path": "tests/test_a.py", "line": 0}])
SECRET_FINDING = json.dumps([{"check": "EGSECRETS", "rule": "eg-secret-scan", "path": "app/x.py", "line": 4}])


def test_who(tmp: Path) -> None:
    event(tmp, findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a pull request reaches its author", [m["channel"] for m in slack.sent] == ["UALB"], slack.sent)

    event(tmp, actor="kopok2", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("someone else's push reaches the pusher too", {m["channel"] for m in slack.sent} == {"UALB", "UKAR"}, slack.sent)

    event(tmp, name="push", branch="main", actor="kopok2", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a push to main reaches the pusher and the channel", {m["channel"] for m in slack.sent} == {"UKAR", "CEGCI"}, slack.sent)

    event(tmp, name="push", branch="feature", actor="kopok2", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a push to another branch stays with the pusher", {m["channel"] for m in slack.sent} == {"UKAR"}, slack.sent)

    event(tmp, attempt="2", trigger="SebsKk", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a re-run reaches who started it", [m["channel"] for m in slack.sent] == ["USEB"], slack.sent)

    event(tmp, name="workflow_dispatch", branch="main", actor="SebsKk", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a manual run reaches who started it", "USEB" in {m["channel"] for m in slack.sent}, slack.sent)

    event(tmp, name="merge_group", branch="gh-readonly-queue/main/pr-1", actor="albionbegaj", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a merge queue run reaches who queued it", [m["channel"] for m in slack.sent] == ["UALB"], slack.sent)

    event(tmp, author="dependabot[bot]", actor="dependabot[bot]", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a bot goes to the channel, naming the login", [m["channel"] for m in slack.sent] == ["CEGCI"]
          and "dependabot[bot]" in slack.sent[0]["text"], slack.sent)

    event(tmp, author="stranger", actor="stranger", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("an unknown login is never dropped", [m["channel"] for m in slack.sent] == ["CEGCI"]
          and ".github/eg-people.json" in slack.sent[0]["text"], slack.sent)

    event(tmp, checks="INSTALL=success EGSECRETS=setup INTEGRITY=setup")
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a setup problem reaches the channel and the CI owners, not the author",
          {m["channel"] for m in slack.sent} == {"CEGCI", "UKAR", "USEB"} and "not about the change" in slack.sent[0]["text"], slack.sent)

    event(tmp, name="push", branch="main", actor="albionbegaj", checks="KNOWLEDGE=failure")
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a bundle failure reaches the pusher and the Earned Green owner", {"UALB", "USEB"} <= {m["channel"] for m in slack.sent}, slack.sent)


def test_when(tmp: Path) -> None:
    event(tmp, findings=TEST_FINDING)
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github)
    run(slack, github)
    check("the same finding again edits the message and pings nobody",
          [m["method"] for m in slack.sent] == ["chat.postMessage", "chat.update"] and "Seen on 2 runs" in slack.sent[1]["text"], slack.sent)
    event(tmp, branch="other", findings=TEST_FINDING)
    run(slack, github)
    check("the same finding on another branch is still one message", [m["method"] for m in slack.sent].count("chat.postMessage") == 1, slack.sent)
    event(tmp, findings=SECRET_FINDING, checks="EGSECRETS=failure")
    run(slack, github)
    check("a different finding on the same branch is a new message", [m["method"] for m in slack.sent].count("chat.postMessage") == 2, slack.sent)

    event(tmp, branch="one")
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github)
    event(tmp, branch="two")
    run(slack, github)
    check("with no file to go on, two branches are two findings", [m["method"] for m in slack.sent].count("chat.postMessage") == 2, slack.sent)

    event(tmp, name="push", branch="main", actor="albionbegaj", checks="TESTS=failure", label="also-red-on-base", findings=TEST_FINDING)
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github)
    check("a test also red on the base goes to the channel, not the author", [m["channel"] for m in slack.sent] == ["CEGCI"]
          and "did not cause it" in slack.sent[0]["text"], slack.sent)
    event(tmp, label="also-red-on-base", checks="TESTS=failure", findings=TEST_FINDING)
    run(slack, github)
    check("a later run hitting that red base sends nothing new", [m["method"] for m in slack.sent].count("chat.postMessage") == 1, slack.sent)

    event(tmp, checks="INSTALL=failure TESTS=failure TYPES=failure", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    text = slack.sent[0]["text"]
    check("a failed install leads and the checks it stopped are not listed", "did not install" in text and "TYPES" not in text, text)

    event(tmp, result="cancelled", name="push", branch="main", actor="SebsKk",
          checks="INSTALL=success TESTS=failure TYPES=failure LINT=failure SECRETS=failure DEPS=failure")
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("a cancelled run on main says it did not finish, as its real Verdict writes it",
          "did not finish" in slack.sent[0]["text"] and "stopped your change" not in slack.sent[0]["text"], slack.sent)

    event(tmp, branch="a", checks="INSTALL=success EGSECRETS=setup")
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github)
    event(tmp, branch="b", checks="INSTALL=success EGSECRETS=setup")
    run(slack, github)
    check("one setup problem on two branches is one message", [m["method"] for m in slack.sent].count("chat.postMessage") == 3
          and all(m["method"] == "chat.update" for m in slack.sent[3:]), [m["method"] for m in slack.sent])

    event(tmp, branch="one", findings=json.dumps(json.loads(TEST_FINDING) + json.loads(SECRET_FINDING)), checks="TESTS=failure EGSECRETS=failure")
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github)
    event(tmp, branch="two", findings=TEST_FINDING)
    run(slack, github)
    edited = slack.sent[-1]
    check("an edit keeps the rest of the message and its own branch", edited["method"] == "chat.update" and "one" in edited["text"]
          and "`two`" not in edited["text"] and "EGSECRETS" in edited["text"] and "newest run" in edited["text"], edited)

    event(tmp, findings=TEST_FINDING)
    slack, github = FakeSlack(fail=True), FakeGitHub()
    run(slack, github)
    slack.fail = False
    slack.sent.clear()
    run(slack, github)
    check("a message that reached nobody is sent on the next run", [m["method"] for m in slack.sent] == ["chat.postMessage"], slack.sent)

    shadow = {**PEOPLE, "shadow": "SebsKk"}
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github, shadow)
    run(slack, github, shadow)
    check("an edit keeps the shadow line", slack.sent[-1]["method"] == "chat.update" and "Shadow run" in slack.sent[-1]["text"], slack.sent)

    big = json.dumps([{"check": "TESTS", "rule": f"test_{i}", "path": f"tests/test_{i}.py", "line": 0} for i in range(90)])
    event(tmp, findings=big)
    slack, github = FakeSlack(), FakeGitHub()
    run(slack, github)
    run(slack, github)
    check("ninety failing tests are one item with a count", "90 tests failed" in slack.sent[0]["text"]
          and len(N.read_state(github.issue)["entries"]) == 1 and [m["method"] for m in slack.sent] == ["chat.postMessage", "chat.update"], slack.sent)
    state = {"v": 1, "messages": {}, "entries": {str(i): {"check": "TESTS", "rule": f"test_{i}", "path": f"tests/test_{i}.py", "line": 0,
             "branches": {"feature": "a" * 40, "other": "b" * 40}, "pr": 3, "first_seen": stamp, "last_seen": f"2026-01-01T00:{i % 60:02d}:00Z",
             "owner": "kopok2", "runs": 2, "slack": [["D1", "1"]], "kind": "change", "first_sha": "c" * 40} for i in range(400) for stamp in ["2026-01-01T00:00:00Z"]}}
    github = FakeGitHub()
    board = N.OpenList(github)
    board.load()
    board.save(state)
    check("the list always fits in an issue", len(github.issue["body"]) <= 65536, len(github.issue["body"]))

    event(tmp, branch="one", findings=TEST_FINDING)
    slack, github = FakeSlack(), FakeGitHub()
    board = N.OpenList(github)
    mine = board.load()
    run(FakeSlack(), github)
    mine["entries"]["other"] = {"check": "LINT", "rule": "LINT", "path": "", "line": 0, "last_seen": "2026-01-01T00:00:00Z"}
    board.save(mine, keep_others=True)
    check("two runs at once do not lose each other's findings", len(N.read_state(github.issue)["entries"]) == 2, github.issue["body"])

    many = json.dumps([{"check": "TESTS", "rule": f"test_{i}", "path": f"tests/test_{i}.py", "line": 0} for i in range(7)])
    event(tmp, findings=many)
    slack = FakeSlack()
    run(slack, FakeGitHub())
    check("at most three locations, then a count", "and 4 more" in slack.sent[0]["text"] and "7 tests failed" in slack.sent[0]["text"], slack.sent[0]["text"])

    event(tmp, findings=TEST_FINDING)
    os.environ["EG_FORGED"] = "true"
    slack = FakeSlack()
    code = run(slack, FakeGitHub())
    check("a forged green goes to the owners and leaves the run red", code == 1 and {"CEGCI", "UKAR", "USEB"} == {m["channel"] for m in slack.sent}, (code, slack.sent))


def test_safety(tmp: Path) -> None:
    row = {"check": "EGSECRETS", "rule": "eg-secret-scan", "path": "app/x.py", "line": 4, "message": "AKIAFAKEFAKEFAKE1234 for Acme Holdings", "text": "hunter2"}
    event(tmp, branch="<!channel>", findings=json.dumps([row]), checks="EGSECRETS=failure")
    slack = FakeSlack()
    run(slack, FakeGitHub())
    text = slack.sent[0]["text"]
    check("no message field of a finding reaches Slack", "AKIAFAKE" not in text and "Acme" not in text and "hunter2" not in text, text)
    check("a branch name cannot ping the channel", "<!channel>" not in text and "&lt;!channel&gt;" in text, text)
    check("Slack control characters in a path are escaped", N.location({"path": "a<b>&.py", "line": 1, "check": "X"}) == "`a&lt;b&gt;&amp;.py:1`")
    check("a check word that is not a NAME=state pair is dropped",
          N.parse_checks("TESTS=failure evil=1 X=<!channel> SAST=success") == {"TESTS": "failure", "SAST": "success"})
    check("findings that are not a list are ignored", N.parse_findings("{") == [] and N.parse_findings('{"a":1}') == [])
    event(tmp, findings=TEST_FINDING)
    code = run(FakeSlack(fail=True), FakeGitHub())
    check("a Slack failure leaves the job at success", code == 0, code)
    github = FakeGitHub(broken=True)
    code = run(FakeSlack(), github)
    check("a GitHub failure leaves the job at success and writes nothing", code == 0 and github.issue is None, code)
    github = FakeGitHub()
    real = github.call
    github.call = lambda method, path, body=None: None if method == "GET" else real(method, path, body)
    code = run(FakeSlack(), github)
    check("a list that could not be read is not overwritten", code == 0 and github.issue is None, github.issue)
    for name in ("EG_SLACK_BOT_TOKEN",):
        os.environ.pop(name, None)
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = N.main(["notify"])
    check("with no token it says so and does nothing", code == 0 and "not set" in out.getvalue(), out.getvalue())
    os.environ["EG_FORGED"] = "true"
    with contextlib.redirect_stdout(io.StringIO()):
        code = N.main(["notify"])
    check("a forged green stays red with no token", code == 1, code)
    os.environ["EG_FORGED"] = "false"

    shadow = {**PEOPLE, "shadow": "SebsKk"}
    event(tmp, name="push", branch="main", actor="kopok2", findings=TEST_FINDING)
    slack = FakeSlack()
    run(slack, FakeGitHub(), shadow)
    check("shadow mode sends to one person, naming who would have had it", [m["channel"] for m in slack.sent] == ["USEB"]
          and "kopok2" in slack.sent[0]["text"] and "the channel" in slack.sent[0]["text"], slack.sent)


def test_open_list(tmp: Path) -> None:
    event(tmp, findings=TEST_FINDING)
    slack, github = FakeSlack(), FakeGitHub(branches=("main", "feature"))
    run(slack, github)
    check("one issue holds the finding", github.issue and "tests/test_a.py" in github.issue["body"], github.issue)
    state = N.read_state(github.issue)
    check("the state reads back", len(state["entries"]) == 1, state)
    bad = {"entries": {"a": {"check": "X", "path": "--> <script>|", "rule": "r", "first_seen": "x"}}, "v": 1, "messages": {}}
    body = N.render_issue(bad)
    check("a hostile path cannot break the list or end the state", "-->  " not in body.split("<!--")[0] and N.read_state({"body": body}) == bad, body)
    check("a garbled state starts again", N.read_state({"body": "<!-- eg-state:@@ -->"})["entries"] == {} and N.read_state({"body": "<!-- eg-state:AAAA -->"})["entries"] == {})

    run_red = {"name": "eg", "status": "completed", "conclusion": "failure", "head_sha": "c" * 40}
    github.runs = {"feature": [run_red]}
    slack = FakeSlack()
    sweep(slack, github)
    check("still red: one line in the channel, the item stays", [m["channel"] for m in slack.sent] == ["CEGCI"]
          and "tests/test_a.py" not in "" and len(N.read_state(github.issue)["entries"]) == 1, slack.sent)

    github.runs = {"feature": [{"name": "eg", "status": "completed", "conclusion": "cancelled"}]}
    slack = FakeSlack()
    sweep(slack, github)
    check("only a cancelled run decides nothing", len(N.read_state(github.issue)["entries"]) == 1)

    github.broken = True
    sweep(FakeSlack(), github)
    github.broken = False
    check("a GitHub failure closes nothing", len(N.read_state(github.issue)["entries"]) == 1)

    github.runs = {"feature": [{"name": "eg", "status": "completed", "conclusion": "success", "head_sha": "d" * 40}, run_red]}
    slack = FakeSlack()
    sweep(slack, github)
    replies = [m for m in slack.sent if m.get("thread_ts")]
    check("fixed: a reply in the thread and the item leaves", replies and "dddddddd" in replies[0]["text"]
          and N.read_state(github.issue)["entries"] == {} and github.issue["state"] == "closed", slack.sent)

    event(tmp, findings=TEST_FINDING)
    run(FakeSlack(), github)
    check("a new red reopens the one issue", github.issue["state"] == "open" and github.issue["number"] == 1)
    github.runs = {"feature": [run_red]}
    github.branches = {"main"}
    slack = FakeSlack()
    sweep(slack, github)
    check("a merged and deleted branch leaves the list", N.read_state(github.issue)["entries"] == {}, github.issue["body"])

    event(tmp, name="push", branch="main", actor="kopok2", findings=TEST_FINDING)
    github = FakeGitHub(runs={"main": [run_red]})
    run(FakeSlack(), github)
    state = N.read_state(github.issue)
    for entry in state["entries"].values():
        entry["first_seen"] = "2026-01-01T00:00:00Z"
    github.issue["body"] = N.render_issue(state)
    slack = FakeSlack()
    sweep(slack, github)
    check("main red after a working day reminds the person and the channel", {m["channel"] for m in slack.sent} == {"UKAR", "CEGCI"}, slack.sent)

    github = FakeGitHub(runs={"main": [run_red]})
    slack = FakeSlack()
    sweep(slack, github)
    check("a red main nobody was told about still reaches the channel", "nobody was told" in slack.sent[0]["text"], slack.sent)

    github = FakeGitHub(runs={"main": [{"name": "eg", "status": "completed", "conclusion": "cancelled"},
                                       {"name": "eg", "status": "completed", "conclusion": "success"}]})
    slack = FakeSlack()
    sweep(slack, github)
    check("a cancelled run does not hide the last real result", slack.sent == [], slack.sent)

    github = FakeGitHub(commits={".earned-green/accepted-findings.json": [{"sha": "e" * 40, "author": {"login": "kopok2"}}]})
    slack = FakeSlack()
    sweep(slack, github)
    check("a new exemption is shown to the team", "Exemption changed" in slack.sent[0]["text"] and "kopok2" in slack.sent[0]["text"], slack.sent)

    github = FakeGitHub(runs={"feature": [run_red]}, branches=("main", "feature"))
    event(tmp, findings=TEST_FINDING)
    run(FakeSlack(), github)
    calls = []
    real = github.call
    github.call = lambda method, path, body=None: (calls.append(path), real(method, path, body))[1]
    sweep(FakeSlack(), github)
    sweep(FakeSlack(), github)
    since = [re.search(r"since=([^&]+)", p).group(1) for p in calls if "/commits?" in p]
    check("the sweep reads exemptions from where it stopped", len(set(since)) == 2, since)

    github = FakeGitHub()
    slack = FakeSlack()
    sweep(slack, github)
    check("nothing open sends nothing", slack.sent == [], slack.sent)


def test_templates() -> None:
    text = (REPO / ".github/workflows/eg-required.yml").read_text(encoding="utf-8")
    names = re.search(r"for name in ([A-Z ]+); do", text).group(1).split()
    check("every check in the Verdict has a template", not [n for n in names if n not in N.TEMPLATES], names)
    check("every check in the Verdict has a place in the order", not [n for n in names if n not in N.CHECK_ORDER])
    words = " ".join(" ".join(row) for row in N.TEMPLATES.values())
    check("templates use no dashes", not re.search(r"[–—]| - ", words), words[:200])
    check("no template sends a person to the retired label", "test-change-approved" not in words)
    check("an unknown check still reads as something", "NEWCHECK" in N.template("NEWCHECK", [])[0])
    event_ctx = {"repo": "o/r", "branch": "b", "pr": 0, "sha": "abc", "run_url": "https://x"}
    message = N.build_message("change", event_ctx, [{"check": "TYPES", "rule": "TYPES", "path": "", "line": 0}])
    check("a message with no location still reads", "type check failed" in message and "View the run" in message, message)


def test_findings_for_notice(tmp: Path) -> None:
    folder = tmp / "logs"
    folder.mkdir(exist_ok=True)
    (folder / "tests.log").write_text(
        "FAILED tests/test_a.py::TestX::test_one[postgres://u:hunter2@h] - AssertionError: AKIAFAKEFAKEFAKE1234\n"
        "ERROR tests/test_b.py\n", encoding="utf-8")
    (folder / "integrity.log").write_text("  FAIL test-removed: tests/test_c.py:12: removed test_old\n", encoding="utf-8")
    (folder / "egsecrets.log").write_text("BLOCK app/x.py: line 3: pattern aws (abc)\n", encoding="utf-8")
    (folder / "clientids.log").write_text("BLOCK app/y.py:9: Acme Holdings\n", encoding="utf-8")
    (folder / "sast.log").write_text("BLOCK app/z.py:5 [bandit B602 message\n", encoding="utf-8")
    bandit = tmp / "bandit.json"
    bandit.write_text(json.dumps({"results": [
        {"filename": "app/z.py", "line_number": 5, "test_id": "B602", "issue_severity": "HIGH", "issue_confidence": "HIGH", "issue_text": "t"},
        {"filename": "app/old.py", "line_number": 1, "test_id": "B602", "issue_severity": "HIGH", "issue_confidence": "HIGH", "issue_text": "t"}]}), encoding="utf-8")
    out = tmp / "notice.json"
    with contextlib.redirect_stdout(io.StringIO()):
        F.main(["--dir", str(folder), "--sarif-dir", str(tmp / "s"), "--bandit", str(bandit), "--notice-out", str(out)])
    raw = out.read_text(encoding="utf-8")
    rows = json.loads(raw)
    check("the notice file is one line", raw.count("\n") == 1, raw)
    check("a failing test keeps its file and name", {"check": "TESTS", "rule": "TestX::test_one", "path": "tests/test_a.py", "line": 0} in rows, rows)
    check("test parameters and messages stay out", "hunter2" not in raw and "AKIA" not in raw and "Acme" not in raw, raw)
    check("a file that does not load is named", any(r["path"] == "tests/test_b.py" for r in rows), rows)
    check("integrity keeps rule and line", {"check": "INTEGRITY", "rule": "test-removed", "path": "tests/test_c.py", "line": 12} in rows, rows)
    check("the gate's block is there, the scanner's other high is not",
          any(r["path"] == "app/z.py" for r in rows) and not any(r["path"] == "app/old.py" for r in rows), rows)
    check("the notice file loads in the notifier", len(N.parse_findings(raw)) == len(rows))


def test_workflow() -> None:
    import yaml
    data = yaml.safe_load((REPO / ".github/workflows/eg-required.yml").read_text(encoding="utf-8"))
    job = data["jobs"]["notify"]
    condition = job["if"]
    check("notify waits for the checks", job["needs"] == "eg-required")
    check("notify starts only on a red run", "needs.eg-required.result == 'failure'" in condition and "result != " not in condition and "forged" in condition, condition)
    check("a forged green is caught even without the notifier", condition.index("forged") < condition.index("inputs.earned-green-repository"), condition)
    check("notify never checks out the repository itself when no Earned Green is named", job["steps"][0].get("if") == "inputs.earned-green-repository != ''", job["steps"][0])
    check("a pull request cancelled by a newer push sends nothing", "github.event_name != 'pull_request'" in condition, condition)
    uses = [s.get("uses", "") for s in job["steps"] if s.get("uses")]
    with_ = job["steps"][0].get("with") or {}
    check("notify checks out Earned Green only, without the repository's code", len(uses) == 1 and with_.get("repository") and with_.get("persist-credentials") is False, with_)
    check("notify holds the least it needs", job["permissions"] == {"contents": "read", "issues": "write"}, job["permissions"])
    main = data["jobs"]["eg-required"]
    check("the Slack token stays out of the job that runs the tests", "EG_SLACK_BOT_TOKEN" not in json.dumps(main), "")
    forged = main["outputs"]["forged"]
    verdict = next(s for s in main["steps"] if s.get("id") == "verdict")
    ids = [k[2:].lower() for k in verdict["env"] if k.startswith("R_") and k != "R_EGCHECKOUT"]
    check("every check the Verdict reads is in the forged test", all(f"steps.{i}.outcome == 'failure'" in forged for i in ids), ids)
    caller = yaml.safe_load((AWBP / "templates/ci/eg-ci.yml").read_text(encoding="utf-8"))["jobs"]["eg"]
    check("the caller grants what notify asks, or the workflow cannot start", caller["permissions"].get("issues") == "write", caller["permissions"])
    check("the caller passes the Slack secret", "EG_SLACK_BOT_TOKEN" in caller["secrets"])
    sweep_shared = yaml.safe_load((REPO / ".github/workflows/eg-sweep-shared.yml").read_text(encoding="utf-8"))["jobs"]["sweep"]
    sweep_caller = yaml.safe_load((AWBP / "templates/ci/eg-sweep.yml").read_text(encoding="utf-8"))["jobs"]["sweep"]
    check("the sweep's caller grants what the sweep asks", sweep_caller["permissions"] == sweep_shared["permissions"], sweep_caller["permissions"])
    bundle = yaml.safe_load((REPO / ".github/workflows/earned-green-bundle.yml").read_text(encoding="utf-8"))["jobs"]
    check("the bundle tells someone when it stops", bundle["notify"]["if"] == "failure()" and bundle["notify"]["permissions"].get("issues") == "write")


def test_verdict_shell(tmp: Path) -> None:
    import yaml
    data = yaml.safe_load((REPO / ".github/workflows/eg-required.yml").read_text(encoding="utf-8"))
    step = next(s for s in data["jobs"]["eg-required"]["steps"] if s.get("id") == "verdict")
    bash = shutil.which("bash")
    if not bash:
        check("bash is here to run the Verdict", False)
        return
    script = tmp / "verdict.sh"
    script.write_text(step["run"], encoding="utf-8", newline="\n")
    names = "INSTALL TESTS TYPES LINT SECRETS DEPS SAST MIGRATIONS EGSECRETS INTEGRITY REDBASE CLIENTIDS DEPNAMES".split()
    env = {**os.environ, "EG_REPO": "o/n", "GITHUB_OUTPUT": (tmp / "out.txt").as_posix(), "GITHUB_STEP_SUMMARY": ""}
    env.update({f"R_{n}": "success" for n in names})
    env.update({"R_TESTS": "failure", "S_INTEGRITY": "setup", "R_INTEGRITY": "failure"})
    done = subprocess.run([bash, script.as_posix()], env=env, capture_output=True, text=True)
    written = (tmp / "out.txt").read_text(encoding="utf-8")
    parsed = N.parse_checks(written.split("checks=", 1)[1])
    check("the real Verdict shell writes what the notifier reads",
          done.returncode == 1 and parsed["TESTS"] == "failure" and parsed["INTEGRITY"] == "setup" and parsed["SAST"] == "success" and len(parsed) == 13,
          (done.returncode, written, done.stderr))
    check("the real Verdict's setup state classifies as a change with setup behind it",
          N.classify("failure", parsed, "", False) == ("change", ["TESTS", "SETUP"]), N.classify("failure", parsed, "", False))


def test_http(tmp: Path) -> None:
    calls: list[int] = []

    class Handler(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            calls.append(1)
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(503 if len(calls) < 3 else 200)
            self.send_header("Retry-After", "0")
            self.end_headers()
            self.wfile.write(json.dumps({"ok": True, "channel": "D1", "ts": "9"}).encode() if len(calls) >= 3 else b"")

        def log_message(self, *args):
            return

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    old = N.SLACK_API
    N.SLACK_API = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        answer = N.Slack("xoxb-fictional").post("U1", "hi")
    finally:
        N.SLACK_API = old
        server.shutdown()
    check("Slack is retried, then the real answer is read", answer == ("D1", "9") and len(calls) == 3, (answer, calls))


def test_setup_template(tmp: Path) -> None:
    import ci_templates as T
    item = next(i for i in T.catalogue() if i.dest == T.SWEEP_DEST)
    text = T.render(item, "", shared="f" * 40).decode()
    check("setup pins both commit lines of the sweep", text.count("f" * 40) == 2 and "EG_COMMIT" not in text, text)
    target = tmp / "repo"
    target.mkdir()
    check("a repository with its own copy gets no sweep", not [r for r in T.plan(target, "tests/security", {"T1"}) if r[0].dest == T.SWEEP_DEST])
    check("a repository on the shared workflow gets the sweep", [r for r in T.plan(target, "tests/security", {"T1"}, shared="f" * 40) if r[0].dest == T.SWEEP_DEST])
    people = json.loads((REPO / ".github/eg-people.json").read_text(encoding="utf-8"))
    check("the people file has its owners and five people", len(people["people"]) == 5 and people["owners"]["setup"], people)


def main() -> int:
    saved = dict(os.environ)
    tmp = Path(tempfile.mkdtemp(prefix="eg-notify-"))
    try:
        for test in (test_who, test_when, test_safety, test_open_list, test_findings_for_notice, test_verdict_shell, test_http, test_setup_template):
            test(tmp)
        test_templates()
        test_workflow()
    finally:
        os.environ.clear()
        os.environ.update(saved)
        shutil.rmtree(tmp, ignore_errors=True)
    for line in FAIL:
        print("FAIL", line)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
