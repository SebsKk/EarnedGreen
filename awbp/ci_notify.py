#!/usr/bin/env python3
"""A plain Slack message to the right person when Earned Green stops a change, and one open list per repository.

    python -B awbp/ci_notify.py notify [--dry-run]     after a red run (the notify job of eg-required.yml)
    python -B awbp/ci_notify.py sweep [--dry-run]      once each weekday (eg-sweep-shared.yml)

What it reads, from the environment:
  EG_SLACK_BOT_TOKEN   no token: it says so and stops, so a repository can move its pin before the secret reaches it
  GITHUB_TOKEN         reads and writes the repository's open list issue
  EG_READ_TOKEN        reads .github/eg-people.json from Earned Green's default branch
  EG_REPOSITORY        owner/name of Earned Green (default Hermes-Intelligence/EarnedGreen)
  EG_RESULT            the eg-required job's result: success, failure or cancelled
  EG_CHECKS            NAME=state pairs the Verdict step wrote, for example INSTALL=success TESTS=failure
  EG_TESTS_LABEL       also-red-on-base, new-failure or not-compared
  EG_FINDINGS          the JSON list ci_findings.py --json wrote: check, rule, path, line
  EG_FORGED            true when GitHub saw a failed check and the job still came out green
  EG_WATCH             sweep: the workflow whose runs say what is fixed (default eg)
  EG_PEOPLE_FILE       a local people file, for tests and for Earned Green's own workflows

Who gets a message: a GitHub login listed in .github/eg-people.json with a Slack id, else, when the file names
email_domains, the Slack account of the email GitHub links to that login on the run's commits (users.lookupByEmail,
scopes users:read and users:read.email). Anyone still unknown is named in the channel's message, so nobody is dropped.

It builds every message from approved fields only: repository, branch, pull request number, commit, check, file,
line, rule, count and the run link. Log text never reaches Slack, so a secret or a client name in a log cannot spread.
What a run wrote is untrusted: it only fills those fields, each escaped, and the person is chosen from GitHub's event.

It never fails a run because of itself: a Slack or GitHub problem is a warning and exit 0. The one exit 1 is
EG_FORGED, which must leave the run red. Standard library only, no AI call.
"""
from __future__ import annotations

import argparse
import base64
import datetime as dt
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

SLACK_API = "https://slack.com/api"
GITHUB_API = os.environ.get("GITHUB_API_URL") or "https://api.github.com"
ISSUE_TITLE = "Earned Green open list"
STATE_RE = re.compile(r"<!-- eg-state:([A-Za-z0-9+/=]*) -->")
PEOPLE_PATH = ".github/eg-people.json"
RETRIES = 3
SHOWN_LOCATIONS = 3
MAX_BODY = 60_000                 # An issue body holds 65,536 characters; the oldest entries give way first.
MAX_FINDINGS = 200
MANY = 20                         # More findings than this from one check are one item with a count.
BUDGET_SECONDS = 200              # All calls of one run together, so a hung service cannot outlast the job's limit.
STALE_DAYS = 14                   # A branch nobody has pushed to red in two weeks leaves the list quietly.
REMIND_AFTER_HOURS = 20           # Once a working day: the sweep runs once a day, so this only skips a same day red.
# A person can clear a check with these. They are read from the change on purpose, so each one is shown to the team.
EXEMPTION_FILES = (".earned-green/accepted-findings.json", ".earned-green/known-failing-tests.txt", ".gitleaksignore")
CHECK_STATES = {"success", "failure", "cancelled", "skipped", "not-checked", "setup"}
# The order a person should read them in: what stopped everything else comes first.
CHECK_ORDER = ("SETUP", "INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "EGSECRETS", "INTEGRITY", "SAST", "DEPS",
               "DEPNAMES", "CLIENTIDS", "REDBASE", "MIGRATIONS", "KNOWLEDGE", "BUNDLE")

# check: (what happened, why it matters, what to do). A check with no entry reads GENERIC, and a test fails until
# it has one. Wording follows what each step really does (workstream Phase 2).
TEMPLATES: dict[str, tuple[str, str, str]] = {
    "TESTS": ("{n} failed.", "Your change may have broken something that worked.",
              "Run the named tests on your machine and fix them."),
    "INTEGRITY": ("A test was removed, skipped or weakened.", "A failing test must not be hidden by accident.",
                  "Put it back. If it really should go, add the rule and file to .earned-green/accepted-findings.json "
                  "with your reason, and a reviewer sees it."),
    "SECRETS": ("Something that looks like a password or key is in this change.",
                "Anyone with repository access can read it, and it stays in the history.",
                "Remove it and replace the key. If it is a false match, add it to .gitleaksignore."),
    "EGSECRETS": ("Something that looks like a password or key is in this change.",
                  "Anyone with repository access can read it, and it stays in the history.",
                  "Remove it and replace the key. If it is a false match, add it to .agentic/secret-allowlist.json with your reason."),
    "SAST": ("A new serious security problem is in the lines you added.", "It could be exploited in production.",
             "Open the file and line and fix it. If it is safe, say why with an eg-reason comment on that line."),
    "DEPS": ("A package you added or changed has a known security problem.", "We would ship that problem.",
             "Move it to a fixed version."),
    "DEPNAMES": ("A package name does not exist in its registry.",
                 "It is a typo or an invented name, and an attacker can register it.", "Correct the name."),
    "CLIENTIDS": ("A client's name or id appears in this change.", "Client details must not sit in shared code.",
                  "Replace it with a neutral value."),
    "REDBASE": ("The new test also passes without your fix.", "So it does not prove the fix.",
                "Make the test fail on the old code."),
    "TYPES": ("The type check failed.", "Type errors usually point to a real slip.",
              "Run the same command on your machine."),
    "LINT": ("The style check failed.", "Style errors usually point to a real slip.",
             "Run the same command on your machine."),
    "MIGRATIONS": ("The database migration check failed.", "A broken migration can stop a deploy.",
                   "Fix the Alembic chain."),
    "INSTALL": ("Dependencies did not install, so no other check could run.", "Nothing about this change was checked.",
                "Check any requirement you changed. If you changed none, tell the CI owner."),
    "KNOWLEDGE": ("A document changed and the card that quotes it was not rechecked.",
                  "Your code is fine, but nothing new reaches the AI Space until this clears.",
                  "Re-read the section, then run knowledge ack with the card name."),
    "BUNDLE": ("The Earned Green bundle did not build or publish.", "Nothing new reaches the AI Space until it does.",
               "Open the run and see which step stopped."),
    "SETUP": ("CI could not load Earned Green.", "This is not about the change.",
              "Nothing for the author. The CI owner fixes the token or the pin."),
    "UNFINISHED": ("The run did not finish.", "Its checks say nothing about this commit.",
                   "Run it again. If it stops again, look at the run time limit."),
    "BASE": ("{n} also failed before this change.", "This change did not cause it, but the main branch is red.",
             "Whoever broke it fixes it, or lists the test in .earned-green/known-failing-tests.txt."),
    "FORGED": ("A check failed but the run still came out green.",
               "Something in the run changed its result, so this run cannot be trusted.",
               "The CI owner reads this run before anything merges."),
}
GENERIC = ("The check {check} failed.", "A required check did not pass.", "Open the run to see what it found.")


_STARTED = time.monotonic()


def warn(text: str) -> None:
    print(f"::warning::Earned Green notice: {text}")


def now() -> dt.datetime:
    return dt.datetime.now(dt.timezone.utc)


def stamp(moment: dt.datetime | None = None) -> str:
    return (moment or now()).strftime("%Y-%m-%dT%H:%M:%SZ")


def hours_since(text: str) -> float:
    try:
        then = dt.datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ").replace(tzinfo=dt.timezone.utc)
    except (TypeError, ValueError):
        return 0.0
    return (now() - then).total_seconds() / 3600


# ── the two outside services ─────────────────────────────────────────────────────────────────────────────────────

def _request(url: str, data: bytes | None, headers: dict[str, str], method: str, tries: int = RETRIES) -> tuple[int, bytes]:
    """(status, body), retrying rate limits, server errors and dropped connections. (0, b"") when all tries failed."""
    delay = 1.0
    for attempt in range(tries):
        left = _STARTED + BUDGET_SECONDS - time.monotonic()
        if left <= 0:
            return 0, b""
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data, headers, method=method), timeout=min(left, 20)) as done:
                return done.status, done.read()
        except urllib.error.HTTPError as error:
            if error.code not in (429, 500, 502, 503, 504) or attempt == tries - 1:
                return error.code, error.read()
            wait = error.headers.get("Retry-After") if error.headers else None
            delay = float(wait) if wait and wait.isdigit() else delay
        except (urllib.error.URLError, TimeoutError, OSError):
            if attempt == tries - 1:
                return 0, b""
        time.sleep(min(delay, 30))
        delay *= 2
    return 0, b""


class GitHub:
    def __init__(self, token: str, repo: str) -> None:
        self.token, self.repo = token, repo

    def exists(self, path: str) -> bool | None:
        """Whether GitHub has this path; None when it did not answer."""
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                   "User-Agent": "earned-green-notify"}
        status, _raw = _request(f"{GITHUB_API}{path}", None, headers, "GET")
        return True if status == 200 else False if status == 404 else None

    def call(self, method: str, path: str, body: Any = None, tries: int = RETRIES) -> Any:
        """The decoded answer, or None with a warning. Never raises."""
        url = path if path.startswith("http") else f"{GITHUB_API}{path}"
        headers = {"Authorization": f"Bearer {self.token}", "Accept": "application/vnd.github+json",
                   "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "earned-green-notify"}
        data = None
        if body is not None:
            data, headers["Content-Type"] = json.dumps(body).encode(), "application/json"
        status, raw = _request(url, data, headers, method, tries)
        if not 200 <= status < 300:
            warn(f"GitHub {method} {path.split('?')[0]} answered {status or 'nothing'}")
            return None
        try:
            return json.loads(raw) if raw else {}
        except ValueError:
            return None


class Slack:
    def __init__(self, token: str, dry_run: bool = False) -> None:
        self.token, self.dry_run = token, dry_run
        self.sent: list[dict[str, Any]] = []

    def _call(self, method: str, payload: dict[str, Any], form: bool = False) -> dict[str, Any] | None:
        """form: the read methods (users.lookupByEmail) take a form body, not JSON."""
        if self.dry_run:
            self.sent.append({"method": method, **payload})
            if form:
                print(f"[dry run] {method}: not looked up\n")
                return None
            print(f"[dry run] {method} to {payload.get('channel')}:\n{payload.get('text')}\n")
            return {"ok": True, "channel": payload.get("channel"), "ts": f"dry-{len(self.sent)}"}
        if form:
            body = urllib.parse.urlencode(payload).encode()
            headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/x-www-form-urlencoded"}
        else:
            body = json.dumps(payload).encode()
            headers = {"Authorization": f"Bearer {self.token}", "Content-Type": "application/json; charset=utf-8"}
        status, raw = _request(f"{SLACK_API}/{method}", body, headers, "POST", 1 if form else RETRIES)
        try:
            answer = json.loads(raw) if raw else {}
        except ValueError:
            answer = {}
        if status != 200 or not answer.get("ok"):
            if answer.get("error") != "users_not_found":     # Someone without a Slack account is not a fault.
                warn(f"Slack {method} failed: {answer.get('error') or status or 'no answer'}")
            return None
        return answer

    def lookup(self, email: str) -> str:
        """The Slack id of this email, or "" when Slack has nobody active with it or could not answer."""
        answer = self._call("users.lookupByEmail", {"email": email}, form=True)
        user = (answer or {}).get("user") or {}
        if user.get("deleted") or user.get("is_bot") or user.get("is_restricted") or user.get("is_ultra_restricted"):
            return ""
        return str(user.get("id") or "")

    def post(self, channel: str, text: str, thread: str = "") -> tuple[str, str] | None:
        payload: dict[str, Any] = {"channel": channel, "text": text, "unfurl_links": False, "unfurl_media": False}
        if thread:
            payload["thread_ts"] = thread
        answer = self._call("chat.postMessage", payload)
        return (str(answer.get("channel") or channel), str(answer.get("ts") or "")) if answer else None

    def edit(self, channel: str, ts: str, text: str) -> bool:
        return bool(self._call("chat.update", {"channel": channel, "ts": ts, "text": text}))


# ── what a run left behind ───────────────────────────────────────────────────────────────────────────────────────

def plain(text: Any, limit: int = 120) -> str:
    """One field of a message: Slack's three control characters escaped, so a branch named <!channel> pings nobody."""
    value = " ".join(str(text if text is not None else "").split())[:limit]
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def code(text: Any, limit: int = 120) -> str:
    return "`" + plain(text, limit).replace("`", "'") + "`" if str(text or "") else ""


def parse_checks(text: str) -> dict[str, str]:
    """NAME=state pairs. Anything else in the value is dropped: this text came from a job that ran the change's code."""
    found = {}
    for word in (text or "").split():
        name, _, state = word.partition("=")
        if re.fullmatch(r"[A-Z][A-Z0-9_]{1,20}", name) and state in CHECK_STATES:
            found[name] = state
    return found


def parse_findings(text: str) -> list[dict[str, Any]]:
    """The approved fields of each finding, nothing else that may be in the JSON."""
    try:
        rows = json.loads(text or "[]")
    except ValueError:
        return []
    kept = []
    for row in rows[:MAX_FINDINGS] if isinstance(rows, list) else []:
        if isinstance(row, dict) and isinstance(row.get("check"), str):
            line = row.get("line")
            kept.append({"check": str(row["check"])[:20], "rule": str(row.get("rule") or "")[:120],
                         "path": str(row.get("path") or "")[:200],
                         "line": line if isinstance(line, int) and not isinstance(line, bool) and line > 0 else 0})
    return kept


def red_checks(checks: dict[str, str]) -> list[str]:
    red = [name for name, state in checks.items() if state in ("failure", "cancelled") and name != "SETUP"]
    return sorted(red, key=lambda n: (CHECK_ORDER.index(n) if n in CHECK_ORDER else len(CHECK_ORDER), n))


def classify(result: str, checks: dict[str, str], label: str, forged: bool) -> tuple[str, list[str]]:
    """(kind, the checks to report). A kind says whose problem it is: change, base, setup, unfinished or forged."""
    if forged:
        return "forged", ["FORGED"]
    if result == "cancelled":                        # Its later steps never ran, so they say nothing about the change.
        return "unfinished", ["UNFINISHED"]
    red = red_checks(checks)
    setup = any(state == "setup" for state in checks.values())
    if "INSTALL" in red:                             # Lead with the first cause: the rest could not run.
        return "change", ["INSTALL"]
    if red == ["TESTS"] and label == "also-red-on-base" and not setup:
        return "base", ["BASE"]
    if red:
        return "change", red + (["SETUP"] if setup else [])
    return ("setup", ["SETUP"]) if setup else ("unfinished", ["UNFINISHED"])


def fingerprint(check: str, rule: str, path: str, branch: str = "") -> str:
    """A finding's name across runs. The line is left out, because it moves when someone edits above it."""
    return hashlib.sha256("\0".join((check, rule, path, branch)).encode()).hexdigest()[:16]


def findings_for(kind: str, shown: list[str], rows: list[dict[str, Any]], branch: str) -> list[dict[str, Any]]:
    """One row per finding of the checks being reported. A check with no located finding gets one row, tied to its
    branch: without a file nothing says two runs on two branches failed for the same reason."""
    wanted = {"BASE": "TESTS"}
    out = []
    for name in shown:
        mine = [dict(r, check=name) for r in rows if r["check"] == wanted.get(name, name)]
        if len(mine) > MANY:
            out.append({"check": name, "rule": name, "path": "", "line": 0, "only_branch": branch, "count": len(mine)})
        elif mine:
            out += mine
        else:                                        # One cause behind every branch: a setup problem is one finding.
            out.append({"check": name, "rule": name, "path": "", "line": 0, "only_branch": "" if name == "SETUP" else branch})
    return out


# ── who gets it ──────────────────────────────────────────────────────────────────────────────────────────────────

def load_event() -> dict[str, Any]:
    try:
        return json.loads(Path(os.environ.get("GITHUB_EVENT_PATH", "")).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def run_context(event: dict[str, Any]) -> dict[str, Any]:
    name = os.environ.get("GITHUB_EVENT_NAME", "")
    pull = event.get("pull_request") or {}
    repo_info = event.get("repository") or {}
    branch = (pull.get("head") or {}).get("ref") or os.environ.get("GITHUB_HEAD_REF") or os.environ.get("GITHUB_REF_NAME", "")
    default = repo_info.get("default_branch") or ""
    return {"event": name, "repo": os.environ.get("GITHUB_REPOSITORY", ""), "branch": branch, "pr": pull.get("number") or 0,
            "sha": (pull.get("head") or {}).get("sha") or os.environ.get("GITHUB_SHA", ""), "default_branch": default,
            "base_sha": (pull.get("base") or {}).get("sha") or "",
            "on_default": not pull and name in ("push", "workflow_dispatch", "schedule") and branch == default,
            "author": (pull.get("user") or {}).get("login") or "", "actor": os.environ.get("GITHUB_ACTOR", ""),
            "trigger": os.environ.get("GITHUB_TRIGGERING_ACTOR", ""), "attempt": os.environ.get("GITHUB_RUN_ATTEMPT", "1"),
            "run_url": f"{os.environ.get('GITHUB_SERVER_URL', 'https://github.com')}/{os.environ.get('GITHUB_REPOSITORY', '')}"
                       f"/actions/runs/{os.environ.get('GITHUB_RUN_ID', '')}"}


def wanted_of(ctx: dict[str, Any], kind: str) -> list[str]:
    """The logins a change's message is for. Setup, forged and base messages are nobody's change."""
    if kind in ("setup", "forged", "base"):
        return []
    # The nightly full run (0.7.12.1) is nobody's change: whoever last edited the schedule is GitHub's actor for it.
    # It is on the default branch, so the channel hears it.
    if ctx["event"] == "schedule":
        return []
    if ctx["attempt"] != "1" or ctx["event"] == "workflow_dispatch":
        wanted = [ctx["trigger"] or ctx["actor"]]
    elif ctx["event"] == "pull_request":
        wanted = [ctx["author"], ctx["actor"]]
    else:
        wanted = [ctx["actor"]]
    return list(dict.fromkeys(login for login in wanted if login))


def _emails_of(commits: list[Any], found: dict[str, list[str]]) -> None:
    for commit in commits:
        for role in ("author", "committer"):
            login = ((commit or {}).get(role) or {}).get("login") if isinstance(commit, dict) else None
            email = (((commit or {}).get("commit") or {}).get(role) or {}).get("email") if isinstance(commit, dict) else None
            if isinstance(login, str) and isinstance(email, str) and login and "@" in email:
                email = email.strip().lower()
                if email not in found.setdefault(login, []):
                    found[login].append(email)


def commit_emails(github: Any, ctx: dict[str, Any], logins: list[str], domains: set[str]) -> dict[str, list[str]]:
    """login -> the emails on the run's commits. GitHub fills a commit's login from the emails on that account, so
    this rests on GitHub's link, not on what git config says. The head commit first; for a pull request whose head
    gives everyone a company email, its own commits through compare, which contents: read allows."""
    found: dict[str, list[str]] = {}
    quote = lambda value: urllib.parse.quote(str(value or ""), safe="")  # noqa: E731
    if ctx.get("sha"):
        head = github.call("GET", f"/repos/{github.repo}/commits/{quote(ctx['sha'])}", tries=1)
        _emails_of([head] if isinstance(head, dict) else [], found)
    company = lambda login: any(e.rpartition("@")[2] in domains for e in found.get(login, []))  # noqa: E731
    if ctx.get("pr") and ctx.get("base_sha") and ctx.get("sha") and not all(map(company, logins)):
        answer = github.call("GET", f"/repos/{github.repo}/compare/{quote(ctx['base_sha'])}...{quote(ctx['sha'])}?per_page=100", tries=1)
        commits = (answer or {}).get("commits") if isinstance(answer, dict) else None
        _emails_of(list(reversed(commits)) if isinstance(commits, list) else [], found)
    return found


def find_people(ctx: dict[str, Any], kind: str, people: dict[str, Any], github: Any, slack: Slack) -> dict[str, Any]:
    """A copy of the people file plus the Slack ids found by email for the logins this message is for and the file
    does not reach. Only emails in the file's email_domains are looked up; no domains, no lookups."""
    domains = {str(d).lower().lstrip("@") for d in people.get("email_domains") or [] if d}
    known = people.get("people") or {}
    unknown = [login for login in wanted_of(ctx, kind) if not (known.get(login) or {}).get("slack")]
    if not domains or not unknown:
        return people
    emails = commit_emails(github, ctx, unknown, domains)
    found = dict(known)
    for login in unknown:
        mine = [email for email in emails.get(login, []) if email.rpartition("@")[2] in domains]
        slack_id = slack.lookup(mine[0]) if mine else ""
        if slack_id:
            found[login] = {"name": (known.get(login) or {}).get("name") or login, "slack": slack_id, "found_by": "email"}
    return {**people, "people": found}


def people_of(ctx: dict[str, Any], kind: str, people: dict[str, Any]) -> tuple[list[str], bool, list[str]]:
    """(logins to message directly, whether the channel hears it, logins nobody can be matched to)."""
    owners = people.get("owners") or {}
    known = people.get("people") or {}
    reachable = lambda logins: [login for login in logins if (known.get(login) or {}).get("slack")]  # noqa: E731
    if kind in ("setup", "forged"):
        return reachable(owners.get("setup") or []), True, []
    if kind == "base":
        return [], True, []                          # Not the author's. The channel, once; the open list stops repeats.
    wanted = wanted_of(ctx, kind)
    reach = reachable(wanted)
    missing = [login for login in wanted if login not in reach]
    if ctx.get("eg_owned"):                          # The bundle: the pusher and whoever looks after Earned Green.
        reach = list(dict.fromkeys(reach + reachable(owners.get("eg") or [])))
    return reach, ctx["on_default"] or bool(missing) or not reach, missing


def load_people(eg_repo: str) -> dict[str, Any]:
    """The people file on Earned Green's default branch, so a new colleague needs no pin moved in any repository.
    The file next to this script is the fallback; nobody at all means everything goes to no one, with a warning."""
    local = os.environ.get("EG_PEOPLE_FILE")
    if not local:
        token = os.environ.get("EG_READ_TOKEN") or ""
        if token:
            answer = GitHub(token, eg_repo).call("GET", f"/repos/{eg_repo}/contents/{PEOPLE_PATH}")
            try:
                return json.loads(base64.b64decode((answer or {}).get("content") or ""))
            except ValueError:
                warn("the people file on Earned Green's default branch could not be read, using the pinned copy")
    path = Path(local) if local else Path(__file__).resolve().parents[1] / PEOPLE_PATH
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        warn("no people file could be read, so nobody can be reached")
        return {}


# ── the message ──────────────────────────────────────────────────────────────────────────────────────────────────

def plural(number: int, word: str) -> str:
    return f"{number} {word}{'' if number == 1 else 's'}"


def template(name: str, rows: list[dict[str, Any]]) -> tuple[str, str, str]:
    what, why, todo = TEMPLATES.get(name) or GENERIC
    # A test command that is not pytest names no tests, so there is no count then.
    count = sum(int(r.get("count") or 1) for r in rows if r.get("path") or r.get("count"))
    return what.format(n=plural(count, "test") if count else "Some tests", check=name), why, todo


def location(row: dict[str, Any]) -> str:
    if not row.get("path"):
        return ""
    where = f"{row['path']}:{row['line']}" if row.get("line") else row["path"]
    rule = row.get("rule") or ""
    return code(where, 160) + (f" ({plain(rule, 80)})" if rule and rule != row.get("check") else "")


def headline(kind: str, ctx: dict[str, Any], names: list[str]) -> str:
    repo = plain(ctx["repo"].split("/")[-1])
    if kind == "setup":
        return f"*Earned Green could not run in {repo}*"
    if kind == "unfinished":
        return f"*An Earned Green run did not finish in {repo}*"
    if kind == "forged":
        return f"*A run in {repo} needs a person to read it*"
    if kind == "base":
        return f"*A test is failing in {repo}, and not because of the latest change*"
    if names[:1] == ["KNOWLEDGE"] or names[:1] == ["BUNDLE"]:
        return f"*The Earned Green bundle is stopped in {repo}*"
    if ctx.get("event") == "schedule":
        return f"*The nightly full test run found a problem in {repo}*"
    return f"*Earned Green stopped your change in {repo}*"


def build_message(kind: str, ctx: dict[str, Any], rows: list[dict[str, Any]], missing: list[str] | None = None,
                  runs: int = 1, newest: tuple[str, str] | None = None, by_email: bool = False) -> str:
    """Only the first check gets the full text; the rest get one line. Nobody reads a wall."""
    names = list(dict.fromkeys(r["check"] for r in rows))
    first = [r for r in rows if r["check"] == names[0]]
    what, why, todo = template(names[0], first)
    where = f"Branch {code(ctx['branch'])}" + (f", pull request {int(ctx['pr'])}" if ctx.get("pr") else "")
    lines = [headline(kind, ctx, names), where, "", f"*What happened:* {what}"]
    located = [text for text in map(location, first) if text]
    lines += [f"• {text}" for text in located[:SHOWN_LOCATIONS]]
    if len(located) > SHOWN_LOCATIONS:
        lines.append(f"and {len(located) - SHOWN_LOCATIONS} more")
    lines += [f"*Why it matters:* {why}", f"*What to do:* {todo}"]
    if names[1:]:
        lines += ["", "Also failed: " + ", ".join(plain(n, 20) for n in names[1:])]
    for login in missing or []:
        lines.append(f"Add {code(login, 60)} to .github/eg-people.json"
                     + (", or commit with a company email," if by_email and not login.endswith("[bot]") else "")
                     + " so this reaches them directly.")
    if runs > 1:
        sha, url = newest or (ctx.get("sha", ""), ctx["run_url"])
        lines += ["", f"Seen on {runs} runs. Newest commit {code(str(sha)[:8])}, <{url}|newest run>."]
    lines += ["", f"<{ctx['run_url']}|View the run>"]
    return "\n".join(lines)


# ── the open list: one issue per repository ──────────────────────────────────────────────────────────────────────

def read_state(issue: dict[str, Any] | None) -> dict[str, Any]:
    found = STATE_RE.search((issue or {}).get("body") or "")
    empty: dict[str, Any] = {"v": 1, "entries": {}, "messages": {}}
    if not found:
        return empty
    try:
        state = json.loads(base64.b64decode(found.group(1)))
    except ValueError:
        warn("the open list's saved state could not be read, so it starts again")
        return empty
    if not (isinstance(state, dict) and isinstance(state.get("entries"), dict)):
        return empty
    state.setdefault("messages", {})
    return state


def render_issue(state: dict[str, Any]) -> str:
    """The list a person reads, and below it the same data for the next run. Base64 keeps the state out of the
    Markdown, so a path holding --> cannot end the comment."""
    rows = sorted(state["entries"].values(), key=lambda e: e.get("first_seen", ""))
    lines = ["Written by Earned Green. An item leaves when a later run is green. Edit nothing here: fix the finding or "
             "record it in .earned-green/accepted-findings.json.", "",
             "| Check | Where | Branch | Who | Since | Runs |", "|---|---|---|---|---|---|"]
    for row in rows:
        where = f"{row.get('path')}:{row.get('line')}" if row.get("line") else row.get("path") or row.get("rule") or ""
        cells = [row.get("check"), where, ", ".join(row.get("branches") or {}), row.get("owner"),
                 str(row.get("first_seen", ""))[:10], row.get("runs")]
        lines.append("| " + " | ".join(plain(cell, 100).replace("|", "/") for cell in cells) + " |")
    if not rows:
        lines.append("| | nothing open | | | | |")
    body = base64.b64encode(json.dumps(state, separators=(",", ":")).encode()).decode()
    return "\n".join(lines) + f"\n\n<!-- eg-state:{body} -->\n"


class OpenList:
    def __init__(self, github: GitHub, dry_run: bool = False) -> None:
        self.github, self.dry_run = github, dry_run
        self.issue: dict[str, Any] | None = None
        self.loaded = False

    def load(self) -> dict[str, Any]:
        answer = self.github.call("GET", f"/repos/{self.github.repo}/issues?state=all&per_page=100&creator=github-actions%5Bbot%5D")
        self.loaded = answer is not None
        for row in answer or []:
            if row.get("title") == ISSUE_TITLE and not row.get("pull_request"):
                self.issue = row
                break
        return read_state(self.issue)

    def save(self, state: dict[str, Any], keep_others: bool = False) -> None:
        """keep_others: a red run adds to the list, so what another run wrote since the load stays. Two runs at the
        same moment can still both send a first message; that one duplicate is accepted, a lost finding is not."""
        if self.dry_run:
            return
        if not self.loaded:                          # Writing now would replace a list we could not read.
            warn("the open list was not read, so it is not written")
            return
        if keep_others:
            latest = OpenList(self.github)
            newer = latest.load()
            if latest.loaded:
                self.issue = latest.issue or self.issue
                for key, value in newer["entries"].items():
                    state["entries"].setdefault(key, value)
                for key, value in newer["messages"].items():
                    state["messages"].setdefault(key, value)
        oldest = sorted(state["entries"], key=lambda k: state["entries"][k].get("last_seen", ""))
        while len(render_issue(state)) > MAX_BODY and oldest:
            del state["entries"][oldest.pop(0)]
        used = {f"{ref[0]}|{ref[1]}" for entry in state["entries"].values() for ref in entry.get("slack") or []}
        state["messages"] = {key: value for key, value in state["messages"].items() if key in used}
        wanted = "open" if state["entries"] else "closed"
        if self.issue:
            self.github.call("PATCH", f"/repos/{self.github.repo}/issues/{self.issue['number']}",
                             {"body": render_issue(state), "state": wanted})
        elif state["entries"]:
            self.github.call("POST", f"/repos/{self.github.repo}/issues", {"title": ISSUE_TITLE, "body": render_issue(state)})


# ── the two jobs ─────────────────────────────────────────────────────────────────────────────────────────────────

def _context_of(entry: dict[str, Any], repo: str, branch: str, sha: str, run_url: str) -> dict[str, Any]:
    return {"repo": repo, "branch": branch, "pr": entry.get("pr") or 0, "sha": sha, "run_url": run_url}


def shadow_line(who: str) -> str:
    return f"_Shadow run: this would have gone to {plain(who, 200)}._\n\n"


def _send(slack: Slack, people: dict[str, Any], logins: list[str], channel: bool, text: str) -> list[list[str]]:
    """Shadow mode (the file's shadow login) sends everything to one person, marked with who would have got it."""
    known = people.get("people") or {}
    targets = [(known[login]["slack"], login) for login in logins]
    if channel and people.get("channel"):
        targets.append((people["channel"], "the channel"))
    shadow = people.get("shadow")
    if shadow:
        who = ", ".join(name for _, name in targets) or "nobody"
        text = shadow_line(who) + text
        targets = [((known.get(shadow) or {}).get("slack") or people.get("channel") or "", shadow)]
    refs = []
    for target, _name in targets:
        if not target:
            warn("a message had nowhere to go")
            continue
        done = slack.post(target, text)
        if done:
            refs.append([done[0], done[1]])
    return refs


def notify(slack: Slack, github: GitHub, people: dict[str, Any]) -> int:
    ctx = run_context(load_event())
    forged = os.environ.get("EG_FORGED") == "true"
    checks = parse_checks(os.environ.get("EG_CHECKS", ""))
    result = os.environ.get("EG_RESULT", "failure")
    kind, shown = classify(result, checks, os.environ.get("EG_TESTS_LABEL", ""), forged)
    rows = findings_for(kind, shown, parse_findings(os.environ.get("EG_FINDINGS", "")), ctx["branch"])
    ctx["eg_owned"] = bool({"KNOWLEDGE", "BUNDLE"} & set(shown))
    try:
        people = find_people(ctx, kind, people, github, slack)
    except Exception as error:  # noqa: BLE001 - the lookup is extra; the message goes out without it.
        warn(f"the lookup by email stopped: {type(error).__name__}")
    by_email = bool(people.get("email_domains"))
    logins, channel, missing = people_of(ctx, kind, people)

    board = OpenList(github, slack.dry_run)
    state = board.load()
    entries = state["entries"]
    fresh, seen = [], []
    for row in rows:
        key = fingerprint(row["check"], row["rule"], row["path"], row.get("only_branch", ""))
        entry = entries.get(key)
        if entry:
            entry["runs"] = int(entry.get("runs") or 0) + 1
            entry["line"], entry["last_seen"] = row["line"], stamp()
            if row.get("count"):
                entry["count"] = row["count"]
            entry.setdefault("branches", {})[ctx["branch"]] = ctx["sha"]
            # Nothing reached anyone last time, so this is still news.
            (seen if entry.get("slack") else fresh).append(entry)
        else:
            entry = {"check": row["check"], "rule": row["rule"], "path": row["path"], "line": row["line"], "kind": kind,
                     "count": row.get("count", 0),
                     "branches": {ctx["branch"]: ctx["sha"]}, "pr": ctx["pr"], "on_default": ctx["on_default"],
                     "owner": (logins or missing or [""])[0], "first_seen": stamp(), "last_seen": stamp(), "runs": 1,
                     "owner_slack": ((people.get("people") or {}).get((logins or [""])[0]) or {}).get("slack") or "",
                     "slack": [], "first_sha": ctx["sha"]}
            entries[key] = entry
            fresh.append(entry)

    if fresh:
        text = build_message(kind, ctx, fresh, missing, by_email=by_email)
        refs = _send(slack, people, logins, channel, text)
        shadow = ""
        if people.get("shadow"):
            shadow = shadow_line(", ".join(logins + (["the channel"] if channel else [])) or "nobody")
        for entry in fresh:
            entry["slack"] = refs
        for ref in refs:
            state["messages"][f"{ref[0]}|{ref[1]}"] = {
                "kind": kind, "repo": ctx["repo"], "branch": ctx["branch"], "pr": ctx["pr"], "sha": ctx["sha"],
                "run_url": ctx["run_url"], "missing": missing, "shadow": shadow, "by_email": by_email}
    # Seen before: the message keeps what it said to its own reader, whichever branch this run is on, and learns the
    # run count and newest commit. An edit does not ping anyone.
    for ref in sorted({(ref[0], ref[1]) for entry in seen for ref in entry.get("slack") or []}):
        original = state["messages"].get(f"{ref[0]}|{ref[1]}")
        group = [e for e in entries.values() if [ref[0], ref[1]] in (e.get("slack") or [])]
        if original:
            text = build_message(original["kind"], original, group, original.get("missing"),
                                 runs=max(int(e.get("runs") or 1) for e in group), newest=(ctx["sha"], ctx["run_url"]),
                                 by_email=bool(original.get("by_email")))
            slack.edit(ref[0], ref[1], str(original.get("shadow") or "") + text)
    board.save(state, keep_others=True)
    print(f"notice: {kind}, {len(fresh)} new, {len(seen)} seen before, to {', '.join(logins) or 'no person'}"
          f"{' and the channel' if channel else ''}")
    return 1 if forged else 0


def newest_run(github: GitHub, branch: str, watch: str) -> dict[str, Any] | None:
    """The newest finished run of the watched workflow on a branch. None decides nothing: GitHub did not answer, or
    only cancelled runs are there."""
    answer = github.call("GET", f"/repos/{github.repo}/actions/runs?branch={urllib.parse.quote(branch, safe='')}&per_page=30")
    done = [r for r in (answer or {}).get("workflow_runs") or []
            if r.get("name") == watch and r.get("status") == "completed" and r.get("conclusion") != "cancelled"]
    return done[0] if done else None


def sweep(slack: Slack, github: GitHub, people: dict[str, Any]) -> int:
    event = load_event()
    repo = os.environ.get("GITHUB_REPOSITORY", "")
    watch = os.environ.get("EG_WATCH", "eg")
    server = os.environ.get("GITHUB_SERVER_URL", "https://github.com")
    info = github.call("GET", f"/repos/{repo}") or {}
    default = (event.get("repository") or {}).get("default_branch") or info.get("default_branch") or "main"
    board = OpenList(github, slack.dry_run)
    state = board.load()
    entries = state["entries"]
    run_cache: dict[str, dict[str, Any] | None] = {}
    known = people.get("people") or {}
    lines: list[str] = []
    fixed = reminded = 0

    def run_of(branch: str) -> dict[str, Any] | None:
        if branch not in run_cache:
            run_cache[branch] = newest_run(github, branch, watch)
        return run_cache[branch]

    for key, entry in list(entries.items()):
        branches = entry.get("branches") or {}
        for branch in list(branches):
            run = run_of(branch)
            if run and run.get("conclusion") == "success":
                entry["fixed_by"] = run.get("head_sha", "")
                del branches[branch]
            elif branch != default and (github.exists(f"/repos/{repo}/branches/{urllib.parse.quote(branch, safe='')}") is False
                                        or hours_since(str(entry.get("last_seen"))) > STALE_DAYS * 24):
                del branches[branch]                     # Merged and deleted, or abandoned: nothing waits on it.
        if not branches:
            sha = str(entry.get("fixed_by") or "")[:8]
            for ref in entry.get("slack") or []:
                slack.post(ref[0], f"Fixed by commit {code(sha)}." if sha else "This is closed: its branch is gone.", ref[1])
            del entries[key]
            fixed += 1
            continue
        where = f"{entry.get('path')}" if entry.get("path") else entry.get("rule")
        line = f"{plain(entry.get('check'), 20)} {code(where, 100)}, {plain(entry.get('owner') or 'nobody yet', 40)}"
        if default in branches and hours_since(str(entry.get("first_seen"))) >= REMIND_AFTER_HOURS:
            reminded += 1
            line += ", main is still red"
            # Someone found by email is not in the file, so the entry keeps the id it was sent to.
            person = (known.get(entry.get("owner")) or {}).get("slack") or entry.get("owner_slack")
            if person and not people.get("shadow"):
                slack.post(person, f"{plain(repo.split('/')[-1])} main is still red: {line}\n<{server}/{repo}/actions|View the runs>")
        lines.append(line)

    # A branch that stays red with no new push sends no message on its own, so the sweep looks at main itself.
    run = run_of(default)
    if run and run.get("conclusion") != "success" and not any(default in (e.get("branches") or {}) for e in entries.values()):
        lines.append(f"{code(default)} is red and nobody was told, commit {code(str(run.get('head_sha'))[:8])}")
        reminded += 1

    # Exemptions are read from the change, so a person must be able to see each new one.
    since = state.get("last_sweep") or stamp(now() - dt.timedelta(hours=26 if now().weekday() != 0 else 74))
    state["last_sweep"] = stamp()
    for path in EXEMPTION_FILES:
        answer = github.call("GET", f"/repos/{repo}/commits?path={urllib.parse.quote(path, safe='')}&since={since}&per_page=10")
        for commit in answer or []:
            who = (commit.get("author") or {}).get("login") or "someone"
            lines.append(f"Exemption changed in {code(path)} by {plain(who, 40)}, commit {code(str(commit.get('sha'))[:8])}")

    if lines and people.get("channel"):
        shown = lines[:12] + ([f"and {len(lines) - 12} more"] if len(lines) > 12 else [])
        issue = f"\n<{board.issue['html_url']}|Open list>" if board.issue and board.issue.get("html_url") else ""
        slack.post(people["channel"], f"*{plain(repo.split('/')[-1])}: {plural(len(lines), 'open item')}*\n"
                   + "\n".join(f"• {text}" for text in shown) + issue)
    board.save(state)
    print(f"sweep: {fixed} fixed, {len(entries)} open, {reminded} main reminders")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("mode", choices=("notify", "sweep"))
    parser.add_argument("--dry-run", action="store_true", help="print each message and write nothing")
    args = parser.parse_args(argv)
    forged = os.environ.get("EG_FORGED") == "true"
    token = os.environ.get("EG_SLACK_BOT_TOKEN") or ""
    if not token and not args.dry_run:
        print("::notice::Earned Green notice: EG_SLACK_BOT_TOKEN is not set here, so nothing was sent.")
        return 1 if forged else 0
    eg_repo = os.environ.get("EG_REPOSITORY") or "Hermes-Intelligence/EarnedGreen"
    github = GitHub(os.environ.get("GITHUB_TOKEN") or "", os.environ.get("GITHUB_REPOSITORY", ""))
    slack = Slack(token, args.dry_run)
    try:
        people = load_people(eg_repo)
        return (notify if args.mode == "notify" else sweep)(slack, github, people)
    except Exception as error:  # noqa: BLE001 - a notice must never turn a run red or hide the run's own result.
        warn(f"the notice stopped: {type(error).__name__}")
        return 1 if forged else 0


if __name__ == "__main__":
    sys.exit(main())
