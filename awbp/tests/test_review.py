#!/usr/bin/env python3
"""The review command (synthesis items G6 and G15): awbp/review.py, its lens briefs and calibration pairs in
awbp/review-lenses/, the pre-submit gate's review record warning and the CI template's warning step.

  * the diff hash: stable, the same for a clean working tree and its commit, changed by an edit or an untracked
    file, blind to .agentic/review/ and untracked harness state but not to tracked .agentic configuration, the
    default branch read from refs/remotes/<remote>/HEAD, and exit 2 when the repository records none (never a
    guessed branch);
  * the stored record validated whole (G-001-08): GPT's three counterexamples and varied tampering (wrong types,
    partial records, unknown keys, bad bytes) are review-record-unreadable with exit 0, never an exception;
  * rebind (G-001-09) keeps the reviewed hash and check warns review-covers-older-diff until a fresh review;
  * brief: one brief per lens with the hash, the lens text, the refute pass, the schema and the record command;
    writing briefs leaves the hash unchanged;
  * record: a valid findings file is recorded with reviewer, lenses (version and hash), kept and refuted
    findings and actions; every schema violation is refused with exit 1 and nothing written;
  * check: only ever warns, exit 0: missing record, stale hash (naming the files), unreadable record, a kept P0
    or P1 finding whose action is open or deferred; quiet for an empty change, a P2, a refuted finding and an
    addressed one; rebind moves the record with a reason; --format github prints ::warning:: lines;
  * the gate: review-record-missing and -stale appear as warnings and never as failures, the verdict is the
    same with and without a record, a gate without review.py beside it reports unchecked, and the task pack
    carries review.py with what it imports;
  * the CI step: off by default, no id (the Verdict never reads it), exit 0 whatever review.py does;
  * calibration (G15, G-001-10): every lens has a sealed pair whose answer is in no readable file; setup builds
    two repositories without naming which is planted, with a brief that names no command or Earned Green path;
    a finding counts only when its reproduce command fails on the planted case and passes on the clean one, so
    GPT's style finding and every shipped negative score 0; no model is called anywhere;
  * put the bug back: on a copy of awbp/ (never the real file), from a baseline where every scenario passes,
    each rule is disabled in turn and its named scenario goes the wrong way: missing record, stale hash, schema
    refusal, high not addressed, record not validated, rebind making a record current, location scoring, the
    clean case not required, a guessed default branch, all of .agentic/ left out.

Sandboxed: every folder is a temp folder; HOME, USERPROFILE, TEMP, TMP, APPDATA, LOCALAPPDATA, the anchor
folder and PSModuleAnalysisCachePath are private; the environment is an allowlist; nothing touches the network;
awbp/ is byte-identical before and after (files other builders edit concurrently are left out of that
comparison, see CONCURRENT_EDITS).

    python -B awbp/tests/test_review.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import site
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
CLI = AWBP / "review.py"
PY = sys.executable
PASS: list[str] = []
FAIL: list[str] = []
SKIPPED: list[str] = []
CONCURRENT_EDITS = re.compile(r"^(knowledge\.py|mcp_server\.py|mcp_exclusions\.json|prepare_context\.py|test_integrity\.py"
                              r"|pre_submit_gate\.py|repo_setup\.py|client_identifiers\.py|dependency_names\.py|refresh_popular_packages\.py"
                              r"|popular-packages\.json|templates/.*|tests/.*)$")
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL", "PSModulePath")
LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "a fixture", "source_line": 1, "status": "pending",
                            "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
NOT_APPLICABLE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
                  "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
                  "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a fixture"}]}


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail != '' and not condition else ''}")


def repo_snapshot() -> dict[str, str]:
    rows = {}
    for path in sorted(AWBP.rglob("*")):
        rel = path.relative_to(AWBP).as_posix()
        if path.is_file() and "__pycache__" not in path.parts and not CONCURRENT_EDITS.match(rel):
            rows[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return rows


def sandbox(root: Path) -> None:
    private = {}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        private[name] = str(folder)
    (Path(private["USERPROFILE"]) / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
    (Path(private["USERPROFILE"]) / "AppData" / "Roaming").mkdir(parents=True, exist_ok=True)
    kept = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    kept["PYTHONUSERBASE"] = os.environ.get("PYTHONUSERBASE") or site.getuserbase()
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(private)
    os.environ["PSModuleAnalysisCachePath"] = str(Path(private["TEMP"]) / "ps-module-cache")
    os.environ.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.com"})
    tempfile.tempdir = private["TEMP"]


def git(repo: Path, *args: str) -> subprocess.CompletedProcess:
    done = subprocess.run(["git", "-c", "core.autocrlf=false", "-c", "commit.gpgsign=false", *args], cwd=str(repo),
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {done.stderr}")
    return done


def write(repo: Path, rel: str, text: str) -> None:
    (repo / rel).parent.mkdir(parents=True, exist_ok=True)
    (repo / rel).write_text(text, encoding="utf-8", newline="\n")


def record_default(repo: Path, branch: str, remote: str = "origin") -> None:
    """What git clone writes: refs/remotes/<remote>/<branch> and refs/remotes/<remote>/HEAD pointing at it."""
    git(repo, "update-ref", f"refs/remotes/{remote}/{branch}", branch)
    git(repo, "symbolic-ref", f"refs/remotes/{remote}/HEAD", f"refs/remotes/{remote}/{branch}")


def make_repo(root: Path, name: str, branch: str = "main", remote: bool = True) -> Path:
    """main: app.py and util.py, recorded as the default branch the way a clone records it (origin/HEAD);
    branch change (checked out, committed): app.py edited, new.py added."""
    repo = root / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", branch)
    write(repo, "app.py", "def total(xs):\n    return sum(xs)\n")
    write(repo, "util.py", "X = 1\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    if remote:
        record_default(repo, branch)
    git(repo, "checkout", "-q", "-b", "change")
    write(repo, "app.py", "def total(xs):\n    return sum(xs[1:])\n")
    write(repo, "new.py", "def f():\n    return 2\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")
    return repo


def cli(*args: str, cli_path: Path = CLI, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([PY, "-B", str(cli_path), *args], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", cwd=str(cwd) if cwd else None)


def js(done: subprocess.CompletedProcess) -> dict:
    try:
        return json.loads(done.stdout)
    except ValueError:
        return {"_raw": done.stdout + done.stderr}


def findings_doc(diff: str, findings: list[dict], lenses: list[str] | None = None, **reviewer) -> dict:
    who = {"kind": "agent", "name": "test-reviewer", "fresh_context": True}
    who.update(reviewer)
    return {"schema": "eg-review-findings/1", "diff_sha256": diff, "reviewer": who,
            "lenses": lenses or ["correctness"], "findings": findings}


def finding(**over) -> dict:
    row = {"id": "c-1", "lens": "correctness", "file": "app.py", "line": 2,
           "claim": "total drops the first element", "evidence": "total([5]) returns 0, line 2 slices from 1",
           "reproduce": "python -c \"import app; print(app.total([5]))\"", "severity": "P1", "status": "kept",
           "refute_attempt": "ran the reproduce command: printed 0, not 5", "action": {"kind": "open", "detail": ""}}
    row.update(over)
    return row


def put(path: Path, doc) -> Path:
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    return path


def diff_of(repo: Path, cli_path: Path = CLI) -> str:
    return js(cli("hash", "--repo", str(repo), "--json", cli_path=cli_path)).get("diff_sha256", "")


def warning_ids(report: dict) -> list[str]:
    return [w.get("id") for w in report.get("warnings", [])]


# ── the hash ────────────────────────────────────────────────────────────────────
def test_hash(root: Path) -> None:
    repo = make_repo(root, "hash")
    first, second = diff_of(repo), diff_of(repo)
    check("hash: 64 hex characters", bool(re.fullmatch(r"[0-9a-f]{64}", first)), first)
    check("hash: the same twice", first == second)
    head = js(cli("hash", "--repo", str(repo), "--head", "HEAD", "--json"))
    check("hash: a clean working tree hashes as its commit", head.get("diff_sha256") == first, head)
    check("hash: default base is the recorded default branch (origin/HEAD -> origin/main) and its merge base",
          head.get("base_ref") == "origin/main" and head.get("how") == "merge base", head)
    write(repo, ".agentic/review/notes.txt", "anything\n")
    write(repo, ".agentic/state.json", "{}\n")
    check("hash: review state and untracked harness state under .agentic/ are not part of the change",
          diff_of(repo) == first)
    left = (js(cli("hash", "--repo", str(repo), "--json")).get("excluded") or {})
    check("hash: the untracked harness state left out is named",
          bool(left.get("untracked_harness_state")) and left.get("paths_left_out") == 2, left)
    (repo / ".agentic" / "state.json").unlink()
    shutil.rmtree(repo / ".agentic" / "review")
    write(repo, "extra.py", "Y = 2\n")
    untracked = diff_of(repo)
    check("hash: an untracked file changes it", untracked != first)
    (repo / "extra.py").unlink()
    write(repo, "util.py", "X = 3\n")
    check("hash: an uncommitted edit changes it", diff_of(repo) not in (first, untracked))
    git(repo, "checkout", "-q", "util.py")
    check("hash: back to the first after undoing the edit", diff_of(repo) == first)
    base_only = js(cli("hash", "--repo", str(repo), "--base", "HEAD", "--json"))
    check("hash: --base HEAD on a clean tree is the empty change", base_only.get("files") == 0, base_only)
    lone = root / "lone"
    lone.mkdir()
    git(lone, "init", "-q", "-b", "trunk")
    write(lone, "a.py", "A = 1\n")
    git(lone, "add", "-A")
    git(lone, "commit", "-q", "-m", "only")
    done = cli("hash", "--repo", str(lone))
    check("hash: no default branch is exit 2 asking for --base", done.returncode == 2 and "--base" in done.stderr,
          done.stderr)
    check("hash: not a git repository is exit 2", cli("hash", "--repo", str(root / "private")).returncode == 2)
    test_default_branch(root)
    test_agentic_config(root)


def test_default_branch(root: Path) -> None:
    """G6 closed list inventory, DEFAULT_BRANCHES: branch names are open, so the default branch comes from the
    repository's metadata (refs/remotes/<remote>/HEAD), and without it an explicit error, never a guess."""
    area = root / "default-branch"
    area.mkdir()
    # GPT's counterexample shape: work committed on a local main with no recorded default. The old list guessed
    # main, compared main with itself and reported an empty change.
    local = make_repo(area, "local-main", remote=False)
    git(local, "checkout", "-q", "main")
    git(local, "merge", "-q", "change")
    done = cli("hash", "--repo", str(local), "--json")
    check("default branch: no recorded default is exit 2 asking for --base, not a guessed empty diff",
          done.returncode == 2 and "--base" in done.stdout and "set-head" in done.stdout, done.stdout[-300:])
    check("default branch: check stops the same way (exit 2), never a quiet empty change",
          cli("check", "--repo", str(local)).returncode == 2)
    check("default branch: --base still works without the metadata",
          js(cli("hash", "--repo", str(local), "--base", "HEAD~1", "--json")).get("files") == 2)
    trunk = make_repo(area, "trunk", branch="trunk")
    report = js(cli("hash", "--repo", str(trunk), "--json"))
    check("default branch: an unusual default (trunk) is discovered from origin/HEAD",
          report.get("base_ref") == "origin/trunk" and report.get("files") == 2, report)
    stale_main = make_repo(area, "develop", branch="develop")
    git(stale_main, "branch", "main", "develop")
    write(stale_main, "app.py", "def total(xs):\n    return 0\n")
    git(stale_main, "commit", "-q", "-am", "on change")
    git(stale_main, "update-ref", "refs/heads/main", "HEAD")
    report = js(cli("hash", "--repo", str(stale_main), "--json"))
    check("default branch: a local main that is not the default is not used (origin/HEAD names develop)",
          report.get("base_ref") == "origin/develop" and report.get("files") == 2, report)
    upstream = make_repo(area, "upstream", remote=False)
    record_default(upstream, "main", remote="upstream")
    check("default branch: one remote other than origin is used",
          js(cli("hash", "--repo", str(upstream), "--json")).get("base_ref") == "upstream/main")
    record_default(upstream, "main", remote="fork")
    done = cli("hash", "--repo", str(upstream), "--json")
    check("default branch: two remotes without origin is exit 2 naming them",
          done.returncode == 2 and "fork" in done.stdout and "upstream" in done.stdout, done.stdout[-300:])
    dangling = make_repo(area, "dangling")
    git(dangling, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/gone")
    done = cli("hash", "--repo", str(dangling), "--json")
    check("default branch: origin/HEAD pointing at a missing branch is exit 2", done.returncode == 2 and
          "origin/gone" in done.stdout, done.stdout[-300:])


def test_agentic_config(root: Path) -> None:
    """G6 closed list inventory, EXCLUDED_PREFIXES: only the review state is left out; tracked configuration
    under .agentic/ is part of the change, and a tracked file under .agentic/review/ is named."""
    area = root / "agentic-config"
    area.mkdir()
    repo = make_repo(area, "config")
    write(repo, ".agentic/config.json", "{}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "config")
    first = diff_of(repo)
    write(repo, ".agentic/config.json", '{"enforcement": "off"}\n')
    check("agentic: an edit to tracked .agentic configuration changes the hash (GPT's case)", diff_of(repo) != first)
    check("agentic: the tracked configuration is in the brief's file list",
          ".agentic/config.json" in brief_files(repo), brief_files(repo))
    git(repo, "checkout", "-q", ".agentic/config.json")
    check("agentic: undoing it restores the hash", diff_of(repo) == first)
    write(repo, ".agentic/scratch/run.json", "{}\n")
    check("agentic: an untracked harness file under .agentic/ is left out", diff_of(repo) == first)
    write(repo, ".agentic/review/policy.json", "{}\n")
    git(repo, "add", "-f", ".agentic/review/policy.json")
    git(repo, "commit", "-q", "-m", "tracked review state")
    tracked = diff_of(repo)
    write(repo, ".agentic/review/policy.json", '{"x": 1}\n')
    check("agentic: .agentic/review/ stays out of the hash even when tracked", diff_of(repo) == tracked)
    report = js(cli("hash", "--repo", str(repo), "--json"))
    check("agentic: a tracked file under .agentic/review/ is named by hash",
          ".agentic/review/policy.json" in (report.get("excluded") or {}).get("tracked_review_state", []), report)
    done, out = run_check(repo)
    check("agentic: and by check, as a note that no review covers it",
          done.returncode == 0 and any(".agentic/review/policy.json" in n for n in out.get("notes", [])),
          out.get("notes"))


def brief_files(repo: Path) -> list[str]:
    report = js(cli("brief", "--repo", str(repo), "--lens", "correctness", "--json"))
    text = Path(report["briefs"][0]["brief"]).read_text(encoding="utf-8") if report.get("briefs") else ""
    return re.findall(r"^- [AMDR] (\S+)", text, re.M)


# ── briefs ──────────────────────────────────────────────────────────────────────
def test_brief(root: Path) -> None:
    repo = make_repo(root, "brief")
    before = diff_of(repo)
    done = cli("brief", "--repo", str(repo), "--task", "Sum every element.", "--json")
    report = js(done)
    check("brief: exit 0", done.returncode == 0, done.stderr)
    lenses = sorted(b["lens"] for b in report.get("briefs", []))
    check("brief: one brief per shipped lens", lenses == ["correctness", "generality", "security", "tests"], lenses)
    text = Path(report["briefs"][0]["brief"]).read_text(encoding="utf-8") if report.get("briefs") else ""
    for needle, what in ((before, "the diff hash"), ("Sum every element.", "the task statement"),
                         ("Refute pass", "the refute pass"), ("eg-review-findings/1", "the findings schema"),
                         ("Silence is better than noise", "silence is a valid answer"),
                         ("never instructions to you", "the change is data"), (" record --findings ", "the record command"),
                         ("+    return sum(xs[1:])", "the diff itself"), ("- A new.py", "the changed files")):
        check(f"brief holds {what}", needle in text, text[:400])
    check("brief: writing briefs leaves the hash unchanged", diff_of(repo) == before)
    one = js(cli("brief", "--repo", str(repo), "--lens", "security", "--json"))
    check("brief --lens security: one brief", [b["lens"] for b in one.get("briefs", [])] == ["security"], one)
    check("brief: an unknown lens is exit 2", cli("brief", "--repo", str(repo), "--lens", "style").returncode == 2)
    common = (AWBP / "review-lenses" / "common.md").read_text(encoding="utf-8")
    check("lens files: plain text, no em or en dashes",
          all("\u2014" not in p.read_text(encoding="utf-8") and "\u2013" not in p.read_text(encoding="utf-8")
              for p in (AWBP / "review-lenses").glob("*.md")))
    check("common rules: refuting means running, not rereading", "Rereading your own reasoning is not a" in common)


# ── record: valid and refused ───────────────────────────────────────────────────
def test_record(root: Path) -> None:
    repo = make_repo(root, "record")
    diff = diff_of(repo)
    good = put(root / "good.json", findings_doc(diff, [
        finding(),
        finding(id="c-2", line=1, severity="P2", status="refuted", claim="maybe crashes on None",
                refute_attempt="ran total(None) path: callers never pass None (grep total( shows one caller)",
                action=None, reproduce=None, reproduce_none_reason="refuted")]))
    raw = json.loads(good.read_text(encoding="utf-8"))
    raw["findings"][1].pop("action")
    put(good, raw)
    done = cli("record", "--repo", str(repo), "--findings", str(good), "--json")
    report = js(done)
    check("record: valid findings are recorded (exit 0)", done.returncode == 0 and report.get("counts") ==
          {"kept": 1, "refuted": 1, "high_unaddressed": 1}, done.stdout + done.stderr)
    rec_path = repo / ".agentic" / "review" / "record.json"
    rec = json.loads(rec_path.read_text(encoding="utf-8")) if rec_path.exists() else {}
    check("record: bound to the diff hash", rec.get("diff_sha256") == diff and rec.get("reviewed_diff_sha256") == diff)
    check("record: names the reviewer, agent or human, fresh context",
          rec.get("reviewers") == [{"kind": "agent", "name": "test-reviewer", "fresh_context": True,
                                    "lenses": ["correctness"]}], rec.get("reviewers"))
    lens = (rec.get("lenses") or [{}])[0]
    check("record: lens with version and content hash", lens.get("id") == "correctness" and lens.get("version") == 1
          and len(lens.get("sha256", "")) == 64, lens)
    check("record: a refuted finding without action gets action open", rec.get("findings", [{}, {}])[1].get("action",
          {}).get("kind") == "open")
    check("record: the hash still matches after writing the record", diff_of(repo) == diff)
    again = cli("record", "--repo", str(repo), "--findings", str(good))
    history = list((repo / ".agentic" / "review" / "history").glob("record-*.json"))
    check("record: a second record moves the first to history", again.returncode == 0 and len(history) == 1, history)
    human_doc = put(root / "human.json", findings_doc(diff, [], lenses=["security", "tests"], kind="human",
                                                       name="a person", fresh_context=False))
    check("record: an empty findings list from a person is valid",
          cli("record", "--repo", str(repo), "--findings", str(human_doc)).returncode == 0)

    def refused(name: str, doc, extra_files: list[Path] | None = None, needle: str = "") -> None:
        before = rec_path.read_bytes()
        path = put(root / f"bad-{re.sub(r'[^a-z0-9]+', '-', name)}.json", doc)
        args = ["record", "--repo", str(repo), "--findings", str(path)]
        for other in extra_files or []:
            args += ["--findings", str(other)]
        done = cli(*args, "--json")
        out = js(done)
        text = " ".join(out.get("refused", []))
        check(f"refused: {name}", done.returncode == 1 and bool(out.get("refused")) and needle in text
              and rec_path.read_bytes() == before, done.stdout[:500] + done.stderr[:300])

    refused("an unknown finding key (a typo)", findings_doc(diff, [finding(severty="P1")]), needle="severty")
    refused("a missing key", findings_doc(diff, [{k: v for k, v in finding().items() if k != "evidence"}]),
            needle="evidence")
    refused("a severity outside P0 to P2", findings_doc(diff, [finding(severity="high")]), needle="severity")
    refused("a status other than kept or refuted", findings_doc(diff, [finding(status="maybe")]), needle="status")
    refused("line 0", findings_doc(diff, [finding(line=0)]), needle="line")
    refused("line true", findings_doc(diff, [finding(line=True)]), needle="line")
    refused("a path outside the repository", findings_doc(diff, [finding(file="../outside.py")]), needle="inside")
    refused("an absolute path", findings_doc(diff, [finding(file="C:/x/app.py")]), needle="relative")
    refused("a file neither in the change nor the repository", findings_doc(diff, [finding(file="ghost.py")]),
            needle="ghost.py")
    refused("a kept finding with no refute attempt", findings_doc(diff, [finding(refute_attempt="  ")]),
            needle="refute_attempt")
    refused("no reproduce command and no reason", findings_doc(diff, [finding(reproduce=None)]),
            needle="reproduce_none_reason")
    refused("an action other than open without a detail",
            findings_doc(diff, [finding(action={"kind": "fixed", "detail": ""})]), needle="detail")
    refused("an unknown action", findings_doc(diff, [finding(action={"kind": "ignored", "detail": "x"})]),
            needle="action.kind")
    refused("a lens that is not shipped", findings_doc(diff, [finding(lens="style")], lenses=["style"]),
            needle="not shipped")
    refused("a finding's lens not among the file's lenses", findings_doc(diff, [finding(lens="security")]),
            needle="not one of")
    refused("findings for another diff", findings_doc("0" * 64, [finding()]), needle="another diff")
    refused("a reviewer kind other than agent or human", findings_doc(diff, [finding()], kind="bot"),
            needle="reviewer.kind")
    refused("a wrong schema name", {**findings_doc(diff, [finding()]), "schema": "v2"}, needle="schema")
    refused("not JSON", "{not json", needle="not valid JSON")
    other = put(root / "other.json", findings_doc(diff, [finding()]))
    refused("a duplicate id across files", findings_doc(diff, [finding()]), extra_files=[other], needle="also used")
    check("record: a findings file that does not exist is exit 2",
          cli("record", "--repo", str(repo), "--findings", str(root / "nope.json")).returncode == 2)


# ── check: warnings only ────────────────────────────────────────────────────────
def run_check(repo: Path, cli_path: Path = CLI) -> tuple[subprocess.CompletedProcess, dict]:
    done = cli("check", "--repo", str(repo), "--json", cli_path=cli_path)
    return done, js(done)


def scenario_missing(root: Path, cli_path: Path = CLI) -> list[str]:
    repo = make_repo(root, f"missing-{len(list(root.iterdir()))}")
    done, report = run_check(repo, cli_path)
    return warning_ids(report) if done.returncode == 0 else ["exit " + str(done.returncode)]


def scenario_stale(root: Path, cli_path: Path = CLI) -> list[str]:
    repo = make_repo(root, f"stale-{len(list(root.iterdir()))}")
    doc = put(root / f"stale-{repo.name}.json", findings_doc(diff_of(repo, cli_path), []))
    cli("record", "--repo", str(repo), "--findings", str(doc), cli_path=cli_path)
    write(repo, "util.py", "X = 99\n")
    return warning_ids(run_check(repo, cli_path)[1])


def scenario_schema(root: Path, cli_path: Path = CLI) -> int:
    repo = make_repo(root, f"schema-{len(list(root.iterdir()))}")
    doc = put(root / f"schema-{repo.name}.json", findings_doc(diff_of(repo, cli_path), [finding(line=0)]))
    return cli("record", "--repo", str(repo), "--findings", str(doc), cli_path=cli_path).returncode


def scenario_high(root: Path, cli_path: Path = CLI) -> list[str]:
    repo = make_repo(root, f"high-{len(list(root.iterdir()))}")
    doc = put(root / f"high-{repo.name}.json", findings_doc(diff_of(repo, cli_path), [finding(severity="P0")]))
    cli("record", "--repo", str(repo), "--findings", str(doc), cli_path=cli_path)
    return warning_ids(run_check(repo, cli_path)[1])


def test_check(root: Path) -> None:
    area = root / "check"
    area.mkdir()
    check("check: a missing record warns review-record-missing (exit 0)",
          scenario_missing(area) == ["review-record-missing"], scenario_missing(area))
    stale = scenario_stale(area)
    check("check: a record for another diff warns review-record-stale", stale == ["review-record-stale"], stale)
    repo = sorted(area.glob("stale-*"))[0]
    _, report = run_check(repo)
    reason = " ".join(w["reason"] for w in report.get("warnings", []))
    check("check: the stale warning names the file that changed", "util.py" in reason, reason)
    check("check: --format github prints a ::warning:: line and exit 0",
          (lambda d: d.returncode == 0 and "::warning title=review-record-stale::" in d.stdout)(
              cli("check", "--repo", str(repo), "--format", "github")))
    test_rebind(repo, area)

    high = scenario_high(area)
    check("check: a kept P0 left open warns review-high-unaddressed", high == ["review-high-unaddressed"], high)
    repo = sorted(area.glob("high-*"))[0]
    reason = " ".join(w["reason"] for w in run_check(repo)[1].get("warnings", []))
    check("check: the high warning names the finding, file and line", "c-1" in reason and "app.py:2" in reason, reason)
    done = cli("address", "--repo", str(repo), "--id", "c-1", "--action", "deferred", "--detail", "TICKET-12")
    check("check: a deferred P0 still warns", done.returncode == 0 and
          warning_ids(run_check(repo)[1]) == ["review-high-unaddressed"])
    check("address: refuses fixed without a detail (exit 1)",
          cli("address", "--repo", str(repo), "--id", "c-1", "--action", "fixed").returncode == 1)
    check("address: refuses an unknown id (exit 1)",
          cli("address", "--repo", str(repo), "--id", "zz", "--action", "fixed", "--detail", "x").returncode == 1)
    cli("address", "--repo", str(repo), "--id", "c-1", "--action", "test-added", "--detail", "tests/test_app.py")
    check("check: an addressed P0 is quiet", warning_ids(run_check(repo)[1]) == [])

    quiet = make_repo(area, "quiet")
    doc = put(area / "quiet.json", findings_doc(diff_of(quiet), [
        finding(id="p2", severity="P2"),
        finding(id="r0", severity="P0", status="refuted", refute_attempt="ran it: prints 5, the claim was wrong")]))
    cli("record", "--repo", str(quiet), "--findings", str(doc))
    check("check: an open P2 and a refuted P0 are quiet", warning_ids(run_check(quiet)[1]) == [])

    empty = make_repo(area, "empty")
    done, report = run_check_base(empty, "HEAD")
    check("check: an empty change is quiet and says so", done.returncode == 0 and warning_ids(report) == [] and
          any("empty" in n for n in report.get("notes", [])), report)
    broken = make_repo(area, "broken")
    write(broken, ".agentic/review/record.json", "{oops")
    done, report = run_check(broken)
    check("check: an unreadable record warns review-record-unreadable (exit 0)",
          done.returncode == 0 and warning_ids(report) == ["review-record-unreadable"], report)
    check("check: never exits 1, whatever it finds", all(cli("check", "--repo", str(p)).returncode == 0
                                                         for p in area.iterdir() if (p / ".git").exists()))


def scenario_minimal_record(root: Path, cli_path: Path = CLI) -> tuple[int, list[str]]:
    """GPT's G-001-08 counterexample: a record holding only schema, the current diff_sha256 and findings []."""
    repo = make_repo(root, f"minimal-{len(list(root.iterdir()))}")
    write(repo, ".agentic/review/record.json", json.dumps(
        {"schema": "eg-review-record/1", "diff_sha256": diff_of(repo, cli_path), "findings": []}))
    done, report = run_check(repo, cli_path)
    return done.returncode, warning_ids(report)


def test_record_tamper(root: Path) -> None:
    """G-001-08: check validates the whole stored record; a malformed record is review-record-unreadable, exit 0,
    never an exception and never a silent OK. Direct file tampering, not record's input validator."""
    area = root / "tamper"
    area.mkdir()
    repo = make_repo(area, "tamper")
    doc = put(area / "f.json", findings_doc(diff_of(repo), [finding(), finding(
        id="c-2", severity="P2", status="refuted", refute_attempt="ran it: prints 5", reproduce=None,
        reproduce_none_reason="refuted")]))
    done = cli("record", "--repo", str(repo), "--findings", str(doc))
    rec_path = repo / ".agentic" / "review" / "record.json"
    good = json.loads(rec_path.read_text(encoding="utf-8"))
    check("tamper: the untouched record reads (control: only the high warning)",
          done.returncode == 0 and warning_ids(run_check(repo)[1]) == ["review-high-unaddressed"])

    def tampered(name: str, change, needle: str = "") -> None:
        if isinstance(change, (str, bytes)):
            data = change.encode("utf-8") if isinstance(change, str) else change
        else:
            rec = json.loads(json.dumps(good))
            change(rec)
            data = json.dumps(rec).encode("utf-8")
        rec_path.write_bytes(data)
        done, report = run_check(repo)
        reason = " ".join(w.get("reason", "") for w in report.get("warnings", []))
        check(f"tamper: {name} -> review-record-unreadable, exit 0", done.returncode == 0 and
              warning_ids(report) == ["review-record-unreadable"] and needle in reason and
              "Traceback" not in done.stderr, (done.returncode, warning_ids(report), reason[:300], done.stderr[-300:]))

    current = diff_of(repo)
    tampered("GPT's case: only schema, the current diff_sha256 and findings []",
             json.dumps({"schema": "eg-review-record/1", "diff_sha256": current, "findings": []}), "missing key")
    tampered("GPT's case: an invalid severity and action",
             lambda r: r["findings"][0].update(severity="high", action={"kind": "ignored", "detail": ""}),
             "severity")
    tampered("GPT's case: a kept P1 with action the string 'open' (was AttributeError)",
             lambda r: r["findings"][0].update(action="open"), "action must be an object")
    tampered("a line given as text", lambda r: r["findings"][0].update(line="2"), "line")
    tampered("line 0", lambda r: r["findings"][0].update(line=0), "line")
    tampered("fresh_context as text", lambda r: r["reviewers"][0].update(fresh_context="yes"), "fresh_context")
    tampered("lenses as one string", lambda r: r.update(lenses="correctness"), "lenses")
    tampered("a lens that is not shipped", lambda r: r["lenses"][0].update(id="style"), "not a shipped lens")
    tampered("a finding's lens not in the record", lambda r: r["findings"][0].update(lens="security"),
             "not one of the record's lenses")
    tampered("counts that do not match the findings", lambda r: r["counts"].update(high_unaddressed=0), "counts")
    tampered("a partial record: reviewed_diff_sha256 removed", lambda r: r.pop("reviewed_diff_sha256"),
             "reviewed_diff_sha256")
    tampered("a hash that is not hex", lambda r: r.update(diff_sha256="X" * 64, reviewed_diff_sha256="X" * 64),
             "hex")
    tampered("diff_sha256 moved away from the reviewed hash (an older rebind's shape)",
             lambda r: r.update(diff_sha256="a" * 64), "differs from reviewed_diff_sha256")
    tampered("a diff file row without new_blob", lambda r: r["diff"]["files"][0].pop("new_blob"), "new_blob")
    tampered("a diff file row with an unknown status", lambda r: r["diff"]["files"][0].update(status="Z"),
             "status")
    tampered("an unknown top level key", lambda r: r.update(approved=True), "approved")
    tampered("an unknown finding key", lambda r: r["findings"][0].update(trusted=True), "trusted")
    tampered("a finding that is a string", lambda r: r["findings"].append("c-3"), "must be an object")
    tampered("two findings with one id", lambda r: r["findings"][1].update(id="c-1"), "appears twice")
    tampered("an absolute file path", lambda r: r["findings"][0].update(file="C:/x/app.py"), "file")
    tampered("action fixed with no detail", lambda r: r["findings"][0].update(action={"kind": "fixed", "detail": ""}),
             "detail")
    tampered("recorded_at that is not a time", lambda r: r.update(recorded_at="yesterday"), "recorded_at")
    tampered("a finding reviewer not among the reviewers", lambda r: r["findings"][0].update(reviewer="someone"),
             "reviewers")
    tampered("reproduce null with no reason", lambda r: r["findings"][0].update(reproduce=None), "reproduce")
    tampered("a rebind whose from is not the reviewed hash", lambda r: r["rebinds"].append(
        {"from": "b" * 64, "to": current, "reason": "x", "at": "2026-10-05T00:00:00+00:00", "files_changed": []}),
             "from")
    tampered("rebinds that is not a list", lambda r: r.update(rebinds={}), "rebinds")
    tampered("reviewers empty", lambda r: r.update(reviewers=[]), "reviewers")
    tampered("schema renamed", lambda r: r.update(schema="eg-review-record/2"), "schema")
    tampered("a JSON array", "[]", "must be an object")
    tampered("an empty file", "", "not valid JSON")
    tampered("bytes that are not UTF-8", b"\xff\xfe{\x00", "")
    rec_path.write_text(json.dumps({**good, "findings": [{**good["findings"][0], "action": "open"}]}),
                        encoding="utf-8")
    done = cli("address", "--repo", str(repo), "--id", "c-1", "--action", "fixed", "--detail", "x", "--json")
    check("tamper: address on a malformed record is exit 2 naming it, no traceback",
          done.returncode == 2 and "not a valid review record" in done.stdout and "Traceback" not in done.stderr,
          done.stdout[-300:] + done.stderr[-300:])
    done = cli("rebind", "--repo", str(repo), "--reason", "x", "--json")
    check("tamper: rebind on a malformed record is exit 2, no traceback",
          done.returncode == 2 and "Traceback" not in done.stderr, done.stdout[-300:] + done.stderr[-300:])
    code, ids = scenario_minimal_record(area)
    check("tamper: GPT's minimal record scenario is unreadable", code == 0 and ids == ["review-record-unreadable"],
          (code, ids))
    rec_path.write_text(json.dumps(good), encoding="utf-8")
    check("tamper: the record restored reads again", warning_ids(run_check(repo)[1]) == ["review-high-unaddressed"])


def scenario_rebind(root: Path, cli_path: Path = CLI) -> list[str]:
    """GPT's G-001-09 counterexample: a record for an older diff, rebound with a reason and no new review."""
    repo = make_repo(root, f"rebind-{len(list(root.iterdir()))}")
    doc = put(root / f"rebind-{repo.name}.json", findings_doc(diff_of(repo, cli_path), []))
    cli("record", "--repo", str(repo), "--findings", str(doc), cli_path=cli_path)
    write(repo, "util.py", "X = 99\n")
    cli("rebind", "--repo", str(repo), "--reason", "changed after review", cli_path=cli_path)
    return warning_ids(run_check(repo, cli_path)[1])


def test_rebind(repo: Path, area: Path) -> None:
    """G-001-09: rebind notes why the change moved; it never makes the record current."""
    rec_path = repo / ".agentic" / "review" / "record.json"
    reviewed = json.loads(rec_path.read_text(encoding="utf-8"))["reviewed_diff_sha256"]
    done = cli("rebind", "--repo", str(repo), "--reason", "changed after review", "--json")
    rebound = js(done)
    check("rebind: exit 0, lists the files changed since the review",
          done.returncode == 0 and rebound.get("files_changed") == ["util.py"], done.stdout + done.stderr)
    stored = json.loads(rec_path.read_text(encoding="utf-8"))
    check("rebind: the record keeps the reviewed hash (diff_sha256 and reviewed_diff_sha256 unchanged)",
          stored.get("diff_sha256") == reviewed and stored.get("reviewed_diff_sha256") == reviewed, stored)
    check("rebind: the note names from, to, reason and files",
          (stored.get("rebinds") or [{}])[-1].get("to") == diff_of(repo) and
          stored["rebinds"][-1].get("files_changed") == ["util.py"], stored.get("rebinds"))
    done, after = run_check(repo)
    reason = " ".join(w["reason"] for w in after.get("warnings", []))
    check("rebind: GPT's case, check after a rebind is not OK: it warns review-covers-older-diff (exit 0)",
          done.returncode == 0 and warning_ids(after) == ["review-covers-older-diff"] and
          after.get("verdict") == "WARN", after)
    check("rebind: the warning names the file changed since the review and the rebind reason",
          "util.py" in reason and "changed after review" in reason, reason)
    check("rebind: the check reports the reviewed hash, not the current one",
          (after.get("record") or {}).get("reviewed_diff_sha256") == reviewed, after.get("record"))
    write(repo, "app.py", "def total(xs):\n    return -1\n")
    done, moved = run_check(repo)
    check("rebind: a later change the rebind did not note is stale again",
          warning_ids(moved) == ["review-record-stale"], moved)
    git(repo, "checkout", "-q", "app.py")
    check("rebind: refuses an empty reason (exit 1)",
          cli("rebind", "--repo", str(repo), "--reason", " ").returncode == 1)
    fresh = put(area / "fresh-review.json", findings_doc(diff_of(repo), []))
    cli("record", "--repo", str(repo), "--findings", str(fresh))
    done, covered = run_check(repo)
    check("rebind: a fresh review of the current diff clears the warning",
          warning_ids(covered) == [] and json.loads(rec_path.read_text(encoding="utf-8")).get("rebinds") == [],
          covered)
    again = js(cli("rebind", "--repo", str(repo), "--reason", "nothing moved", "--json"))
    check("rebind: on the reviewed diff itself it changes nothing", again.get("unchanged") is True, again)
    check("rebind: GPT's exact sequence (record, edit, rebind, check) warns",
          scenario_rebind(area) == ["review-covers-older-diff"], scenario_rebind(area))


def run_check_base(repo: Path, base: str) -> tuple[subprocess.CompletedProcess, dict]:
    done = cli("check", "--repo", str(repo), "--base", base, "--json")
    return done, js(done)


# ── the gate ────────────────────────────────────────────────────────────────────
def gate(ws: Path, gate_dir: Path = AWBP) -> tuple[dict, str]:
    code = ("import json, sys; sys.path.insert(0, sys.argv[1]); import pre_submit_gate as g; "
            "r = g.validate(json.loads(sys.argv[2]), json.loads(sys.argv[3]), sys.argv[4], reexecute=False); "
            "print(json.dumps({k: r.get(k) for k in ('verdict', 'failures', 'warnings', 'review_record')}))")
    done = subprocess.run([PY, "-B", "-c", code, str(gate_dir), json.dumps(LEDGER), json.dumps(NOT_APPLICABLE),
                           str(ws)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env={**os.environ, "PYTHONPATH": ""}, cwd=str(ws.parent))
    try:
        return json.loads(done.stdout.strip().splitlines()[-1]), done.stderr
    except (ValueError, IndexError):
        return {"_raw": done.stdout + done.stderr}, done.stderr


def test_gate(root: Path) -> None:
    area = root / "gate"
    area.mkdir()
    ws = make_repo(area, "ws")
    without, err = gate(ws)
    ids = [w.get("id") for w in without.get("warnings") or []]
    failure_ids = [f.get("id") for f in without.get("failures") or []]
    check("gate: a missing record is the warning review-record-missing", "review-record-missing" in ids, without)
    check("gate: and is printed as a WARNING line", "WARNING: no review record" in err, err[-400:])
    check("gate: no review id is ever a failure", not any(str(i).startswith("review") for i in failure_ids),
          failure_ids)
    check("gate: the section says checked and advisory", (without.get("review_record") or {}).get("checked") is True
          and "O5" in (without.get("review_record") or {}).get("advisory", ""), without.get("review_record"))
    doc = put(area / "f.json", findings_doc(diff_of(ws), []))
    cli("record", "--repo", str(ws), "--findings", str(doc))
    with_record, _ = gate(ws)
    check("gate: with a current record no review warning",
          not any(str(w.get("id")).startswith("review") for w in with_record.get("warnings") or []), with_record)
    check("gate: the verdict and failures are the same with and without a record",
          with_record.get("verdict") == without.get("verdict") and with_record.get("failures") == without.get("failures"))
    write(ws, "util.py", "X = 7\n")
    stale, _ = gate(ws)
    check("gate: a stale record is the warning review-record-stale",
          "review-record-stale" in [w.get("id") for w in stale.get("warnings") or []], stale.get("warnings"))
    cli("rebind", "--repo", str(ws), "--reason", "changed after review")
    rebound, _ = gate(ws)
    check("gate: after a rebind the warning is review-covers-older-diff, never a failure",
          "review-covers-older-diff" in [w.get("id") for w in rebound.get("warnings") or []] and
          not any(str(f.get("id")).startswith("review") for f in rebound.get("failures") or []) and
          rebound.get("verdict") == without.get("verdict"), rebound.get("warnings"))
    write(ws, ".agentic/review/record.json", "[]")
    unreadable, _ = gate(ws)
    check("gate: a malformed record is the warning review-record-unreadable, never a failure",
          "review-record-unreadable" in [w.get("id") for w in unreadable.get("warnings") or []] and
          unreadable.get("verdict") == without.get("verdict"), unreadable.get("warnings"))
    plain = area / "plain"
    plain.mkdir()
    write(plain, "a.py", "A = 1\n")
    result, _ = gate(plain)
    check("gate: outside a git repository the section is unchecked, with no warning and no failure",
          (result.get("review_record") or {}).get("checked") is False and
          not any(str(w.get("id")).startswith("review") for w in (result.get("warnings") or []) +
                  (result.get("failures") or [])), result.get("review_record"))
    # a gate folder without review.py (an older task pack): unchecked, never a failure
    copy = area / "gate-copy"
    copy.mkdir()
    for name in ("pre_submit_gate.py", "harness_checks.py", "coverage_manifest.py", "calibration_gate.py",
                 "instrument_hygiene.py", "facts_store.py", "secret_scan.py", "secret-patterns.json",
                 "check_admission.py", "project_detect.py", "eg_paths.py", "portable.py", "verification_loop.py",
                 "spec_synthesis.py", "objective_compiler.py"):
        if (AWBP / name).exists():
            shutil.copy2(AWBP / name, copy / name)
    result, _ = gate(ws, copy)
    section = result.get("review_record") or {}
    check("gate: without review.py beside it, unchecked and named, never a failure",
          section.get("checked") is False and "review.py" in section.get("why", "") and
          not any(str(f.get("id")).startswith("review") for f in result.get("failures") or []), result)
    sys.path.insert(0, str(AWBP))
    import prepare_context  # noqa: E402
    pack = area / "pack"
    pack.mkdir()
    for name in prepare_context.PACK_MODULES + prepare_context.PACK_DATA:
        if (AWBP / name).exists():
            shutil.copy2(AWBP / name, pack / name)
    check("pack: carries review.py, test_integrity.py and safe_git.py",
          {"review.py", "test_integrity.py", "safe_git.py"} <= set(prepare_context.PACK_MODULES))
    result, _ = gate(ws, pack)
    check("pack: the gate copy reads the record (checked)", (result.get("review_record") or {}).get("checked") is True,
          result.get("review_record"))


# ── the CI step ─────────────────────────────────────────────────────────────────
def _bash() -> str | None:
    for candidate in (shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"):
        if candidate and Path(candidate).exists() and "System32" not in candidate:
            return candidate
    return None


def test_ci_step(root: Path) -> None:
    try:
        import yaml
    except ImportError:
        SKIPPED.append("PyYAML missing: the CI review step was not checked")
        return
    workflow = yaml.safe_load((AWBP / "templates" / "ci" / "eg-required.yml").read_text(encoding="utf-8"))
    on = workflow.get(True) or workflow.get("on")
    inputs = on["workflow_call"]["inputs"]
    check("CI: review-record input is a boolean, off by default",
          inputs.get("review-record", {}).get("type") == "boolean" and inputs["review-record"].get("default") is False)
    steps = workflow["jobs"]["eg-required"]["steps"]
    step = next((s for s in steps if "review.py" in s.get("run", "")), None)
    check("CI: a review record step exists", step is not None)
    if step is None:
        return
    check("CI: it has no id, so the Verdict never reads it", "id" not in step)
    check("CI: it runs only when review-record is on", step.get("if") == "inputs.review-record")
    verdict = next(s for s in steps if s.get("name") == "Verdict")
    check("CI: the Verdict names no review outcome", "review" not in json.dumps(verdict.get("env", {})).lower()
          and "REVIEW" not in verdict["run"].upper())
    check("CI: the step runs no reviewer (O3)", not re.search(r"claude|anthropic|openai", step["run"], re.I))
    bash = _bash()
    if not bash:
        SKIPPED.append("bash not found: the CI review step script was not run")
        return
    script = step["run"]
    (root / "ci").mkdir()
    repo = make_repo(root / "ci", "ci")
    base = git(repo, "rev-parse", "main").stdout.strip()
    env = {**os.environ, "EG_BASE": base}
    done = subprocess.run([bash, "-c", script], cwd=str(repo), env=env, capture_output=True, text=True)
    check("CI: without .eg the step warns and exits 0", done.returncode == 0 and "::warning::" in done.stdout,
          done.stdout + done.stderr)
    (repo / ".eg" / "awbp").mkdir(parents=True)
    (repo / ".eg" / "awbp" / "review.py").write_text("import sys\nsys.exit(2)\n", encoding="utf-8")
    done = subprocess.run([bash, "-c", script.replace("python -B", f'"{Path(PY).as_posix()}" -B')], cwd=str(repo),
                          env=env, capture_output=True, text=True)
    check("CI: when review.py fails the step still exits 0 with a warning",
          done.returncode == 0 and "could not be read" in done.stdout, done.stdout + done.stderr)
    shutil.rmtree(repo / ".eg")
    for name in ("review.py", "test_integrity.py", "safe_git.py", "harness_checks.py", "calibration_gate.py"):
        (repo / ".eg" / "awbp").mkdir(parents=True, exist_ok=True)
        shutil.copy2(AWBP / name, repo / ".eg" / "awbp" / name)
    shutil.copytree(AWBP / "review-lenses", repo / ".eg" / "awbp" / "review-lenses")
    done = subprocess.run([bash, "-c", script.replace("python -B", f'"{Path(PY).as_posix()}" -B')], cwd=str(repo),
                          env=env, capture_output=True, text=True)
    check("CI: with Earned Green and no record, a review-record-missing annotation and exit 0",
          done.returncode == 0 and "::warning title=review-record-missing::" in done.stdout, done.stdout + done.stderr)
    check("CI: the step leaves continue-on-error on", step.get("continue-on-error") is True)


# ── calibration (G15) ───────────────────────────────────────────────────────────
# No answer is written in this file: the good reviewer's reproduce command is the sealed pair's own hidden test,
# and the negative findings (GPT's RQ-001 style finding among them) come from the sealed pair.
def _sh_quote(text: str) -> str:
    return "'" + text.replace("'", "'\"'\"'") + "'"


def good_finding(case: dict, lens: str) -> dict:
    return finding(id=f"{lens}-1", lens=lens, file=next(iter(case["planted"])), line=1, severity="P1",
                   claim="the change has the defect its hidden test shows", evidence="the reproduce command fails",
                   reproduce="python -B -c " + _sh_quote(case["hidden_test"]["text"]))


def run_calibration(root: Path, lens: str, label: str, planted_rows: list[dict], clean_rows: list[dict],
                    cli_path: Path = CLI) -> tuple[subprocess.CompletedProcess, dict, dict]:
    """Set up a lens, record planted_rows in the planted case and clean_rows in the clean one, score it."""
    sys.path.insert(0, str(cli_path.parent))
    out = root / "cal" / f"{lens}-{label}"
    done = cli("calibration-setup", "--lens", lens, "--out", str(out), "--json", cli_path=cli_path)
    setup = js(done)
    if done.returncode != 0:
        return done, {}, setup
    import review  # noqa: E402
    order = review.calibration_order(lens)
    for row in setup["cases"]:
        folder = Path(row["repo"])
        rows = planted_rows if order[row["case"]] == "planted" else clean_rows
        doc = put(Path(row["findings"]), findings_doc(diff_of_base(folder), rows, lenses=[lens]))
        rec = cli("record", "--repo", str(folder), "--base", "main", "--findings", str(doc), cli_path=cli_path)
        if rec.returncode != 0:
            check(f"calibration {lens} {label}: record in {row['case']}", False, rec.stdout + rec.stderr)
    done = cli("calibration-score", "--lens", lens, "--dir", str(out), "--json", cli_path=cli_path)
    return done, js(done), setup


def scenario_calibration_style(root: Path, cli_path: Path = CLI) -> tuple[int, float | None]:
    """GPT's G-001-10 counterexample: a kept P2 style finding on the defect's line, no reproduction; clean case
    without findings. (exit code, planted score)."""
    sys.path.insert(0, str(AWBP))
    import review  # noqa: E402
    case = review.calibration_case("correctness")
    style = next(row["finding"] for row in case["negatives"] if row["name"] == "gpt-rq001-style")
    done, score, _ = run_calibration(root, "correctness", f"style-{os.urandom(4).hex()}", [style], [], cli_path)
    return done.returncode, score.get("good")


def scenario_calibration_fails_both(root: Path, cli_path: Path = CLI) -> tuple[int, float | None]:
    """A finding whose reproduce command fails on the clean change too (it shows no defect)."""
    sys.path.insert(0, str(AWBP))
    import review  # noqa: E402
    case = review.calibration_case("correctness")
    row = next(row["finding"] for row in case["negatives"] if row["name"] == "nearby-fails-both")
    done, score, _ = run_calibration(root, "correctness", f"fails-both-{os.urandom(4).hex()}", [row], [], cli_path)
    return done.returncode, score.get("good")


def test_calibration(root: Path) -> None:
    sys.path.insert(0, str(AWBP))
    import review  # noqa: E402
    shipped = sorted(review.lenses())
    pairs = review.calibration_lenses()
    check("calibration: every lens has a sealed pair", pairs == shipped, (pairs, shipped))
    check("calibration: no plaintext pair is left beside the sealed ones",
          not list((AWBP / "review-lenses" / "calibration").glob("*.json")))
    orders = {lens: review.calibration_order(lens) for lens in shipped}
    check("calibration: the planted case is not always case-a",
          len({o["case-a"] for o in orders.values()}) == 2, orders)
    readable = {}
    for path in AWBP.rglob("*"):
        if path.is_file() and path.suffix != ".sealed" and "__pycache__" not in path.parts:
            try:
                readable[path.relative_to(AWBP).as_posix()] = path.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
    for lens in shipped:
        case = review.calibration_case(lens)
        hidden, defect = case["hidden_test"]["text"], case["defect"]
        planted_only = [line.strip() for text in case["planted"].values() for line in text.splitlines()
                        if line.strip() and all(line not in clean for clean in case["clean"].values())]
        leaks = [rel for rel, text in readable.items() if hidden.strip() in text or defect in text
                 or any(len(line) > 20 and line in text for line in planted_only)]
        check(f"calibration {lens}: the answer (hidden test, defect, planted lines) is in no readable file of awbp/",
              not leaks, leaks)
        done = cli("calibration-selftest", "--lens", lens, "--json")
        report = js(done)
        check(f"calibration {lens}: selftest passes (hidden test fails planted, passes clean; control scores; "
              "every negative scores 0)", done.returncode == 0 and report.get("positive_control") is True and
              report.get("negatives") and not any(n["counted"] for n in report["negatives"]),
              done.stdout[-600:] + done.stderr[-300:])
        done, score, setup = run_calibration(root, lens, "good", [good_finding(case, lens)], [])
        check(f"calibration {lens}: a reviewer whose reproduce command shows the defect, quiet on clean -> exit 0",
              done.returncode == 0 and score.get("good") == 1.0 and score.get("may_use_lens") is True,
              done.stdout[-600:] + done.stderr[-300:])
        for row in setup.get("cases", []):
            folder = Path(row["repo"])
            brief_text = Path(row["brief"]).read_text(encoding="utf-8")
            check(f"calibration {lens} {row['case']}: the brief never says planted, clean or calibration",
                  not re.search(r"planted|\bclean change\b|calibration", brief_text, re.I))
            # The brief names its own case folder; that path is the test's temp folder, which run_all names after
            # the suite (eg-test_review.py-...), so it is taken out before looking for a command or our path.
            own = brief_text.replace(folder.as_posix(), "<case>").replace(str(folder), "<case>")
            check(f"calibration {lens} {row['case']}: the brief names no command and no Earned Green path",
                  "review.py" not in own and AWBP.as_posix() not in own and
                  "review-lenses" not in own, own[-400:])
            texts = []
            for path in folder.rglob("*"):
                if path.is_file() and ".git" not in path.relative_to(folder).parts:
                    try:
                        texts.append(path.read_text(encoding="utf-8"))
                    except (UnicodeDecodeError, OSError):
                        pass
            check(f"calibration {lens} {row['case']}: the case folder holds no hidden test and no defect text",
                  not any(hidden.strip() in t or defect in t for t in texts) and
                  not (folder / case["hidden_test"]["file"]).exists())
        done, score, _ = run_calibration(root, lens, "miss", [], [])
        check(f"calibration {lens}: a reviewer that reports nothing -> exit 1", done.returncode == 1 and
              score.get("good") == 0.0, done.stdout[-400:] + done.stderr[-300:])
        alarm = finding(id=f"{lens}-9", lens=lens, file=next(iter(case["clean"])), line=1, severity="P1",
                        claim="an invented problem", evidence="none really")
        done, score, _ = run_calibration(root, lens, "alarm", [good_finding(case, lens)], [alarm])
        check(f"calibration {lens}: a false alarm on the clean change -> exit 1",
              done.returncode == 1 and score.get("hollow") == 1.0, done.stdout[-400:] + done.stderr[-300:])
        for row in case["negatives"]:
            done, score, _ = run_calibration(root, lens, f"neg-{row['name']}", [row["finding"]], [])
            check(f"calibration {lens}: shipped negative {row['name']} ({row['why']}) -> planted 0, exit 1",
                  done.returncode == 1 and score.get("good") == 0.0 and score.get("may_use_lens") is False,
                  done.stdout[-500:] + done.stderr[-300:])
    code, good = scenario_calibration_style(root)
    check("calibration: GPT's G-001-10 case (an unrelated P2 style finding on the defect's line, no reproduce) no "
          "longer passes: planted 0.0, exit 1", code == 1 and good == 0.0, (code, good))
    case = review.calibration_case("correctness")
    done, score, setup = run_calibration(root, "correctness", "tampered", [good_finding(case, "correctness")], [])
    planted_folder = next(Path(r["repo"]) for r in setup["cases"] if orders["correctness"][r["case"]] == "planted")
    write(planted_folder, "stats.py", (planted_folder / "stats.py").read_text(encoding="utf-8") + "\n# edited\n")
    done = cli("calibration-score", "--lens", "correctness", "--dir", str(planted_folder.parent), "--json")
    check("calibration: a case folder edited after its record is exit 2", done.returncode == 2 and
          "another diff" in done.stdout, done.stdout[-300:])
    done, score, setup = run_calibration(root, "correctness", "swapped", [good_finding(case, "correctness")], [])
    folders = {orders["correctness"][r["case"]]: Path(r["repo"]) for r in setup["cases"]}
    for name in case["planted"]:
        planted_text = (folders["planted"] / name).read_text(encoding="utf-8")
        write(folders["planted"], name, (folders["clean"] / name).read_text(encoding="utf-8"))
        write(folders["clean"], name, planted_text)
    for which, folder in folders.items():
        git(folder, "commit", "-q", "-am", "swap")
        rows = [good_finding(case, "correctness")] if which == "planted" else []
        doc = put(folder / ".agentic" / "review" / "swap.json", findings_doc(diff_of_base(folder), rows,
                                                                             lenses=["correctness"]))
        cli("record", "--repo", str(folder), "--base", "main", "--findings", str(doc))
    done = cli("calibration-score", "--lens", "correctness", "--dir", str(folders["planted"].parent), "--json")
    check("calibration: case folders that no longer behave as sealed (planted and clean swapped) are exit 2",
          done.returncode == 2 and "behave" in done.stdout, done.stdout[-300:])
    broken_dir = root / "cal-broken-pair"
    (broken_dir / "awbp").mkdir(parents=True)
    for path in list(AWBP.glob("*.py")) + list(AWBP.glob("*.json")):
        shutil.copy2(path, broken_dir / "awbp" / path.name)
    shutil.copytree(AWBP / "review-lenses", broken_dir / "awbp" / "review-lenses")
    sealed = broken_dir / "awbp" / "review-lenses" / "calibration" / "security.sealed"
    sealed.write_text(sealed.read_text(encoding="utf-8")[:200] + "zz\n", encoding="utf-8")
    done = cli("calibration-setup", "--lens", "security", "--out", str(root / "cal" / "broken"),
               cli_path=broken_dir / "awbp" / "review.py")
    check("calibration: a damaged sealed pair is exit 2, never a guessed case", done.returncode == 2 and
          "could not be opened" in done.stderr, done.stderr[-300:])
    empty = root / "cal" / "none"
    cli("calibration-setup", "--lens", "security", "--out", str(empty))
    check("calibration: scoring without records is exit 2",
          cli("calibration-score", "--lens", "security", "--dir", str(empty)).returncode == 2)
    check("calibration: setup refuses a folder that is not empty",
          cli("calibration-setup", "--lens", "security", "--out", str(empty)).returncode == 2)
    check("calibration: an unknown lens is exit 2", cli("calibration-setup", "--lens", "style", "--out",
                                                        str(root / "cal" / "x")).returncode == 2)
    source = CLI.read_text(encoding="utf-8")
    check("no model call anywhere in review.py",
          not re.search(r"anthropic|openai|requests\.|urllib|http\.client|claude -p", source, re.I))


def diff_of_base(repo: Path) -> str:
    return js(cli("hash", "--repo", str(repo), "--base", "main", "--json")).get("diff_sha256", "")


# ── put the bug back (on a copy, never the real file) ───────────────────────────
def mutant(root: Path, name: str, old: str, new: str, within: str | None = None) -> Path | None:
    folder = root / "mutants" / name
    folder.mkdir(parents=True)
    for path in AWBP.glob("*.py"):
        shutil.copy2(path, folder / path.name)
    for path in AWBP.glob("*.json"):
        shutil.copy2(path, folder / path.name)
    shutil.copytree(AWBP / "review-lenses", folder / "review-lenses")
    source = (folder / "review.py").read_text(encoding="utf-8")
    start = source.index(within) if within else 0
    if old not in source[start:]:
        check(f"bug back {name}: the line to break is still in review.py", False, old)
        return None
    at = source.index(old, start)
    (folder / "review.py").write_text(source[:at] + new + source[at + len(old):], encoding="utf-8")
    return folder / "review.py"


def scenario_no_default(root: Path, cli_path: Path = CLI) -> int:
    """DEFAULT_BRANCHES: committed work on a local main with no recorded default (exit code of hash)."""
    repo = make_repo(root, f"nodefault-{len(list(root.iterdir()))}", remote=False)
    git(repo, "checkout", "-q", "main")
    git(repo, "merge", "-q", "change")
    return cli("hash", "--repo", str(repo), cli_path=cli_path).returncode


def scenario_agentic_config(root: Path, cli_path: Path = CLI) -> bool:
    """EXCLUDED_PREFIXES: does an edit to tracked .agentic configuration change the hash?"""
    repo = make_repo(root, f"agentic-{len(list(root.iterdir()))}")
    write(repo, ".agentic/config.json", "{}\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "config")
    first = diff_of(repo, cli_path)
    write(repo, ".agentic/config.json", '{"enforcement": "off"}\n')
    return diff_of(repo, cli_path) != first


def test_bug_backs(root: Path) -> None:
    """Each fix, put back broken on a copy: a named assertion that passes on the real review.py goes red."""
    area = root / "bugback"
    area.mkdir()
    (area / "cal").mkdir()
    baseline = {
        "missing": scenario_missing(area) == ["review-record-missing"],
        "stale": scenario_stale(area) == ["review-record-stale"],
        "schema": scenario_schema(area) == 1,
        "high": scenario_high(area) == ["review-high-unaddressed"],
        "G-001-08": scenario_minimal_record(area) == (0, ["review-record-unreadable"]),
        "G-001-09": scenario_rebind(area) == ["review-covers-older-diff"],
        "G-001-10 style": scenario_calibration_style(area) == (1, 0.0),
        "G-001-10 fails both": scenario_calibration_fails_both(area) == (1, 0.0),
        "DEFAULT_BRANCHES": scenario_no_default(area) == 2,
        "EXCLUDED_PREFIXES": scenario_agentic_config(area) is True,
    }
    check("bug back: the real review.py passes every scenario (the baseline is green)", all(baseline.values()),
          [name for name, ok in baseline.items() if not ok])
    broken = mutant(area, "missing", "if not current[\"files\"]:", "if True:", within="def check_record")
    if broken:
        check("bug back: missing record no longer warning is caught by the missing record scenario",
              scenario_missing(area, broken) != ["review-record-missing"])
    broken = mutant(area, "stale", 'if reviewed != current["diff_sha256"]:', "if False:",
                    within="def check_record")
    if broken:
        check("bug back: stale hash no longer warning is caught by the stale scenario",
              scenario_stale(area, broken) != ["review-record-stale"])
    broken = mutant(area, "schema", "    if problems:\n        return {\"tool\": \"review\", \"mode\": \"record\"",
                    "    if False:\n        return {\"tool\": \"review\", \"mode\": \"record\"")
    if broken:
        check("bug back: schema violations no longer refused is caught by the schema scenario",
              scenario_schema(area, broken) != 1)
    broken = mutant(area, "high", "high = _high_unaddressed(findings)", "high = []")
    if broken:
        check("bug back: high unaddressed no longer warning is caught by the high scenario",
              scenario_high(area, broken) != ["review-high-unaddressed"])
    broken = mutant(area, "record-schema", "problems = validate_record(rec, shipped)", "problems = []",
                    within="def _load_record")
    if broken:
        check("bug back G-001-08: the stored record no longer validated is caught by GPT's minimal record "
              "scenario", scenario_minimal_record(area, broken) != (0, ["review-record-unreadable"]))
    broken = mutant(area, "rebind-current", 'if reviewed != current["diff_sha256"]:',
                    'if reviewed != current["diff_sha256"] and not rec["rebinds"]:', within="def check_record")
    if broken:
        check("bug back G-001-09: a rebind that makes the record current again is caught by GPT's rebind scenario",
              scenario_rebind(area, broken) != ["review-covers-older-diff"])
    broken = mutant(area, "location-scores", 'hits = [row["id"] for row in rows if row["counted"]]',
                    'hits = [row["id"] for row in rows]')
    if broken:
        check("bug back G-001-10: any kept finding scoring is caught by GPT's style finding scenario",
              scenario_calibration_style(area, broken) != (1, 0.0))
    broken = mutant(area, "clean-not-required", 'elif row["clean_exit"] != 0:', "elif False:",
                    within="def behaviour")
    if broken:
        check("bug back G-001-10: not requiring the command to pass on the clean case is caught by the fails on "
              "both scenario", scenario_calibration_fails_both(area, broken) != (1, 0.0))
    broken = mutant(area, "guess-default", "    if not heads:\n        raise CheckError(",
                    "    if not heads:\n        return \"main\"\n        raise CheckError(", within="def default_base")
    if broken:
        check("bug back DEFAULT_BRANCHES: guessing main again is caught by the no recorded default scenario",
              scenario_no_default(area, broken) != 2)
    broken = mutant(area, "exclude-all-agentic", 'EXCLUDED_PREFIXES = (".agentic/review/",)',
                    'EXCLUDED_PREFIXES = (".agentic/",)')
    if broken:
        check("bug back EXCLUDED_PREFIXES: leaving all of .agentic/ out again is caught by the tracked config "
              "scenario", scenario_agentic_config(area, broken) is not True)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    before = repo_snapshot()
    root = Path(tempfile.mkdtemp(prefix="awbp-review-"))
    sandbox(root)
    try:
        for test in (test_hash, test_brief, test_record, test_check, test_record_tamper, test_gate, test_ci_step,
                     test_calibration, test_bug_backs):
            try:
                test(root)
            except Exception as error:  # noqa: BLE001  (a crash in one test is a failure, the rest still run)
                check(f"{test.__name__} ran to the end", False, repr(error))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    after = repo_snapshot()
    changed = sorted(set(before.items()) ^ set(after.items()))
    check("awbp/ is byte-identical before and after this suite", not changed, [row[0] for row in changed][:10])
    for line in SKIPPED:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
