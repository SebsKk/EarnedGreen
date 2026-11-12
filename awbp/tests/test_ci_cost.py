"""Release 0.7.12.1, CI cost: what a run of the shared workflow checks, run for real.

The workflow's own step scripts (awbp/templates/ci/eg-required.yml) run under bash against a local stand in for the
GitHub artifacts API: a merged pull request is not tested twice, a scheduled run on an unchanged commit does nothing
again, a hand started run always runs every test, a direct push selects, any API trouble checks everything, the newest
read map comes only from the default branch, and the Verdict passes an already checked run only with its skipped
seven and nothing else. Run with: python -B awbp/tests/test_ci_cost.py
"""
from __future__ import annotations

import http.server
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
CI = AWBP / "templates" / "ci"
WORKFLOW = CI / "eg-required.yml"
SHARED = AWBP.parent / ".github" / "workflows" / "eg-required.yml"
sys.path.insert(0, str(HERE))
from test_tests_also_red_on_base import ENV, GH, bash, git, make_repo  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
REF = "0123456789abcdef0123456789abcdef01234567"
SEVEN = ("INSTALL", "TESTS", "TYPES", "LINT", "DEPS", "SAST", "MIGRATIONS")
NAMES = ("INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "DEPS", "SAST", "MIGRATIONS", "EGSECRETS", "INTEGRITY",
         "REDBASE", "CLIENTIDS", "DEPNAMES")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(name if condition else f"{name}: {str(detail)[:900]}")


class Api:
    """The artifacts API: artifacts[name] is a list of artifact dicts; zips[path] serves an archive; down=True is a 500."""

    def __init__(self) -> None:
        self.artifacts: dict[str, list[dict]] = {}
        self.zips: dict[str, bytes] = {}
        self.down = False
        self.seen: list[str] = []
        api = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                api.seen.append(self.path)
                auth = self.headers.get("Authorization", "")
                # Like GitHub: an archive URL answers with a redirect to signed blob storage, and the storage refuses
                # any request that still carries a token (the bug found on the first real download).
                if self.path.startswith("/blob/"):
                    zipped = api.zips.get(self.path[len("/blob"):])
                    self.send_response(401 if auth or zipped is None else 200)
                    self.end_headers()
                    if not auth and zipped is not None:
                        self.wfile.write(zipped)
                    return
                if api.down or auth != "Bearer fake-token":
                    self.send_response(500 if api.down else 401)
                    self.end_headers()
                    return
                if self.path in api.zips:
                    self.send_response(302)
                    self.send_header("Location", api.url + "/blob" + self.path)
                    self.end_headers()
                    return
                if False:
                    body = b""
                else:
                    from urllib.parse import parse_qs, urlparse
                    query = parse_qs(urlparse(self.path).query)
                    name = (query.get("name") or [""])[0]
                    items = api.artifacts.get(name, [])
                    body = json.dumps({"total_count": len(items), "artifacts": items}).encode()
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                return

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def add(self, name: str, run: int, branch: str = "main", expired: bool = False, zipped: bytes | None = None,
            head_repo: int = 1) -> None:
        item = {"name": name, "expired": expired, "workflow_run": {"id": run, "head_branch": branch, "repository_id": 1,
                                                                   "head_repository_id": head_repo}}
        if zipped is not None:
            path = f"/zips/{name}-{run}.zip"
            self.zips[path] = zipped
            item["archive_download_url"] = self.url + path
        self.artifacts.setdefault(name, []).append(item)


def readmap_zip(commit: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("eg-readmap.json", json.dumps({"schema": 1, "commit": commit, "complete": True, "parts": 1,
                                                        "readers": {}, "listers": {}, "spawners": [],
                                                        "shared_spawn": False}))
    return buffer.getvalue()


def main_steps():
    import yaml
    job = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"]["eg-required"]
    return job, {s.get("id"): s for s in job["steps"] if s.get("id")}, job["steps"]


def structure() -> None:
    import yaml
    data = yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))
    job = data["jobs"]["eg-required"]
    check("the shared workflow and its template stay byte for byte equal", SHARED.read_bytes() == WORKFLOW.read_bytes())
    check("the eg-required job may read workflow artifacts and nothing more",
          job.get("permissions") == {"contents": "read", "actions": "read"}, job.get("permissions"))
    check("the notify job's permissions did not grow",
          data["jobs"]["notify"].get("permissions") == {"contents": "read", "issues": "write"})
    inputs = data["on"]["workflow_call"]["inputs"] if "on" in data else data[True]["workflow_call"]["inputs"]
    check("test selection is on by default", inputs["test-selection"]["default"] is True)
    names = [s.get("name") for s in job["steps"]]
    ids = [s.get("id") for s in job["steps"]]
    text = WORKFLOW.read_text(encoding="utf-8")
    check("no step skips on docs only any more: every gate reads skip (docs only or already checked)",
          "docs_only != 'true'" not in text and text.count("steps.select.outputs.skip != 'true'") == 9)
    check("the green record is written only after a passing Verdict, and uploaded after that",
          ids.index("verdict") < ids.index("record") and names.index("Upload the green record") == ids.index("record") + 1)
    rec = job["steps"][ids.index("record")]
    up = job["steps"][ids.index("record") + 1]
    check("the record needs a passing Verdict and a name from the selection step",
          "steps.verdict.outcome == 'success'" in rec["if"] and "steps.select.outputs.record != ''" in rec["if"]
          and up["with"]["name"] == "${{ steps.select.outputs.record }}", (rec["if"], up["with"]))
    check("the read map is made only on a capturing (full) run whose tests passed, and marked complete",
          job["steps"][ids.index("readmap")]["if"]
          == "always() && steps.select.outputs.capture == 'true' && steps.tests.outcome == 'success'"
          and "--complete" in job["steps"][ids.index("readmap")]["run"])
    gated = ("install", "tests", "types", "lint", "secrets", "deps", "sast", "migrations", "egsecrets", "integrity",
             "redbase", "clientids", "depnames")
    check("the green record also needs GitHub's own record that no check step failed (a forged Verdict records nothing)",
          all(f"steps.{sid}.outcome != 'failure'" in rec["if"] for sid in gated), rec["if"])
    check("the selection step reads the token only from github.token, never a secret",
          job["steps"][ids.index("select")]["env"]["GH_TOKEN"] == "${{ github.token }}")
    check("the selection step copies the read map plugin to the runner temp folder with the selector",
          "eg_read_map.py" in job["steps"][ids.index("select")]["run"])


def select_scenarios(root: Path, runner: str) -> None:
    job, steps, _ = main_steps()
    select = steps["select"]["run"]
    api = Api()
    selector = AWBP / "test_select.py"
    plugin_names = ("test_select.py", "eg_test_selection.py", "eg_read_map.py", "eg_ci_artifacts.py")

    def run(name: str, event: str, ref_name: str = "main", head: dict | None = None, enabled: str = "true",
            eg_ref: str = REF, prepare=None) -> tuple[dict, str, Path]:
        repo, base = make_repo(root, f"sel-{name}", {"calc.py": "def f():\n    return 1\n",
                                                     "tests/test_calc.py": "from calc import f\n\ndef test_f():\n    assert f() == 1\n",
                                                     "tests/test_other.py": "def test_o():\n    assert True\n",
                                                     "data/notes.dat": "old\n"},
                               head if head is not None else {"calc.py": "def f():\n    return 1  # changed\n"})
        sel = repo / ".eg-select" / "awbp"
        sel.mkdir(parents=True)
        for plugin in plugin_names:
            if (AWBP / plugin).exists():
                shutil.copy2(AWBP / plugin, sel / plugin)
        temp = root / f"sel-{name}-temp"
        temp.mkdir()
        outputs = temp / "outputs"
        outputs.write_text("", encoding="utf-8")
        tree = git(repo, "rev-parse", "HEAD^{tree}")
        base_tree = git(repo, "rev-parse", f"{base}^{{tree}}")
        sha = git(repo, "rev-parse", "HEAD")
        if prepare:
            prepare(tree, base_tree, sha, base)
        env = {**ENV, "PATH": os.path.dirname(sys.executable) + os.pathsep + ENV.get("PATH", ""),
               "RUNNER_TEMP": str(temp), "GITHUB_OUTPUT": str(outputs), "ENABLED": enabled, "FAST_PATH": "true",
               "EVENT": event, "BASE": base, "WD": ".", "TREE": tree, "BASE_TREE": base_tree, "SHA": sha,
               "REF_NAME": ref_name, "DEFAULT_BRANCH": "main", "EG_REF": eg_ref, "REPO": "o/r", "API": api.url,
               "GH_TOKEN": "fake-token"}
        script = root / f"select-{name}.sh"
        script.write_text(select, encoding="utf-8", newline="\n")
        done = subprocess.run([runner, *GH, str(script)], cwd=repo, env=env, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        rows = {}
        for line in outputs.read_text(encoding="utf-8").splitlines():
            if "=" in line:
                key, value = line.split("=", 1)
                rows[key] = value
        rows["_exit"] = str(done.returncode)
        rows["_tree"], rows["_base_tree"], rows["_sha"] = tree, base_tree, sha
        return rows, done.stdout + done.stderr, temp

    short = REF[:12]
    rows, log, _ = run("pr", "pull_request")
    check("a pull request records its green code by tree, base tree and Earned Green ref, and does not skip",
          rows.get("record") == f"eg-pass-{rows['_tree']}-{rows['_base_tree']}-{short}" and rows.get("skip") == "false"
          and rows.get("capture") == "false" and rows.get("_exit") == "0", (rows, log[-600:]))
    check("a pull request selects tests", rows.get("mode") in ("files", "none"), (rows, log[-900:]))

    # The push that merges the same code: identical tree and base tree. Build its record name first, then add it.
    probe, _, _ = run("push-probe", "push")
    api.add(f"eg-pass-{probe['_tree']}-{probe['_base_tree']}-{short}", 4242)
    rows, log, _ = run("push-probe-again", "push")       # same files, same trees: make_repo is deterministic in content
    same = rows["_tree"] == probe["_tree"] and rows["_base_tree"] == probe["_base_tree"]
    check("(the scenario builds identical trees twice)", same, (rows["_tree"], probe["_tree"]))
    check("a push to the default branch whose code already passed skips the checks and names the run",
          rows.get("mode") == "skip" and rows.get("skip") == "true" and "4242" in rows.get("skip_note", "")
          and rows.get("record") == "", (rows, log[-600:]))

    fork, _, _ = run("push-fork-probe", "push", head={"calc.py": "def f():\n    return 1  # fork\n"})
    api.add(f"eg-pass-{fork['_tree']}-{fork['_base_tree']}-{short}", 5151, head_repo=99)
    rows, log, _ = run("push-fork", "push", head={"calc.py": "def f():\n    return 1  # fork\n"})
    check("a green record uploaded by a fork's pull request run never skips a push",
          rows["_tree"] == fork["_tree"] and rows.get("mode") != "skip", rows)

    rows, log, _ = run("push-other-ref", "push", eg_ref="fedcba9876543210fedcba9876543210fedcba98")
    check("the same code checked with another Earned Green ref is checked again", rows.get("mode") != "skip", rows)

    rows, log, _ = run("push-branch", "push", ref_name="feature")
    check("a push to another branch never skips on a record", rows.get("mode") != "skip", rows)

    rows, log, _ = run("push-new", "push", head={"calc.py": "def f():\n    return 1  # new\n"})
    check("a direct push with new code selects instead of running everything, and records itself",
          rows.get("mode") in ("files", "none") and rows.get("record", "").startswith("eg-pass-"), (rows, log[-900:]))

    api.add(f"eg-pass-x-{probe['_base_tree']}-{short}", 1, expired=True)
    api.down = True
    rows, log, _ = run("push-api-down", "push")
    api.down = False
    check("when the API fails, a push checks everything again instead of skipping", rows.get("mode") != "skip", rows)

    rows, log, _ = run("schedule", "schedule")
    check("a scheduled run with no full record runs every test, captures the read map and records eg-full",
          rows.get("mode") == "all" and rows.get("capture") == "true" and rows.get("full") == "true"
          and rows.get("record") == f"eg-full-{rows['_sha']}-{short}" and rows.get("skip") == "false", (rows, log[-600:]))
    rows, log, _ = run("schedule-again", "schedule", prepare=lambda tree, base_tree, sha, base: api.add(f"eg-full-{sha}-{short}", 777))
    check("a scheduled run on a commit that already passed in full does nothing again",
          rows.get("mode") == "skip" and "777" in rows.get("skip_note", "") and rows.get("capture") == "false"
          and rows.get("record") == "", rows)
    rows, log, _ = run("dispatch", "workflow_dispatch", prepare=lambda tree, base_tree, sha, base: api.add(f"eg-full-{sha}-{short}", 778))
    check("a run started by hand always runs every test, even on a commit that already passed in full",
          rows.get("mode") == "all" and rows.get("capture") == "true", rows)

    rows, log, _ = run("docs", "push", head={"README.md": "docs\n"})
    check("a documentation only push takes the docs only fast path", rows.get("docs_only") == "true"
          and rows.get("skip") == "true", (rows, log[-600:]))

    rows, log, _ = run("data-unread", "pull_request", head={"data/notes.dat": "new\n"})
    check("(without a read map an unknown data file still runs every test)", rows.get("mode") == "all", (rows, log[-500:]))

    rows, log, _ = run("off", "pull_request", enabled="false")
    check("with test-selection off a pull request runs every test", rows.get("mode") == "all", rows)

    api.add("eg-readmap", 11, branch="feature", zipped=readmap_zip("0" * 40))
    rows, log, temp = run("map-branch", "pull_request")
    check("a read map from another branch is never used", "read map: none on the default branch" in log
          and not (temp / "eg-select" / "readmap" / "eg-readmap.json").exists(), log[-900:])
    api.artifacts["eg-readmap"].insert(0, {"name": "eg-readmap", "expired": False,
                                           "workflow_run": {"id": 12, "head_branch": "main", "repository_id": 1,
                                                            "head_repository_id": 1},
                                           "archive_download_url": api.url + "/zips/m.zip"})
    api.zips["/zips/m.zip"] = readmap_zip("0" * 40)
    rows, log, temp = run("map-main", "pull_request")
    check("the newest read map from the default branch is downloaded and handed to the selector",
          "read map: from run 12" in log and (temp / "eg-select" / "readmap" / "eg-readmap.json").exists(), log[-900:])
    def fresh_map(tree, base_tree, sha, base):
        api.zips["/zips/m.zip"] = readmap_zip(base)
    rows, log, temp = run("map-notests", "pull_request", head={"data/notes.dat": "new\n"}, prepare=fresh_map)
    check("a data file the read map says no test reads skips the tests only (not the docs only path)",
          rows.get("mode") == "none" and rows.get("docs_only") == "false" and rows.get("skip") == "false"
          and rows.get("record", "").startswith("eg-pass-"), (rows, log[-900:]))
    api.zips["/zips/m.zip"] = b"not a zip"
    rows, log, temp = run("map-broken", "pull_request")
    check("a broken read map is ignored with a reason and the run goes on", "could not be read" in log
          and rows.get("_exit") == "0" and rows.get("mode") in ("files", "none", "all"), log[-900:])
    api.server.shutdown()


def verdict_scenarios(root: Path, runner: str) -> None:
    _, steps, _ = main_steps()
    script = root / "verdict.sh"
    script.write_text(steps["verdict"]["run"], encoding="utf-8", newline="\n")

    def verdict(**overrides) -> tuple[int, str]:
        env = {**ENV, **{f"R_{n}": "success" for n in NAMES}, "EG_REPO": "org/eg", "HAS_EG_TOKEN": "true", **overrides}
        done = subprocess.run([runner, *GH, str(script)], env=env, cwd=root, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        return done.returncode, done.stdout + done.stderr

    seven_skipped = {f"R_{n}": "skipped" for n in SEVEN}
    code, out = verdict(**seven_skipped, SKIP="true", SKIP_NOTE="already checked green with the same code (run 4242)")
    check("an already checked run passes, each of the seven shown SKIPPED with the run that passed",
          code == 0 and out.count("SKIPPED (already checked green with the same code (run 4242))") == 7, out[-900:])
    code, out = verdict(**seven_skipped, SKIP="true", DOCS_ONLY="true")
    check("a docs only run still says docs only", code == 0 and "docs only change" in out, out[-600:])
    code, out = verdict(**seven_skipped)
    check("seven skipped checks without the skip decision fail", code != 0, out[-600:])
    code, out = verdict(**seven_skipped, SKIP="true", SKIP_NOTE="x", R_SECRETS="failure")
    check("an already checked run still fails on a check it did run", code != 0, out[-600:])
    code, out = verdict(**{**seven_skipped, "R_EGSECRETS": "skipped"}, SKIP="true", SKIP_NOTE="x")
    check("skip covers only the seven: another skipped check fails", code != 0, out[-600:])


def full_run_base(root: Path, runner: str) -> None:
    """0.7.12.2: a full run's base is its own commit, so the diff aware scans judge nothing new and a commit's
    existing findings (a secret already on main) do not turn every night red; R2 does not run for a full run."""
    _, steps, _ = main_steps()
    script = root / "ctx.sh"
    script.write_text(steps["ctx"]["run"], encoding="utf-8", newline="\n")
    repo, base = make_repo(root, "ctx-full", {"a.py": "A = 1\n"}, {"a.py": "A = 2\n"})
    head = git(repo, "rev-parse", "HEAD")
    for event, before, want in (("schedule", "", head), ("workflow_dispatch", "", head), ("push", base, base)):
        out = root / f"ctx-{event}.out"
        out.write_text("", encoding="utf-8")
        env = {**ENV, "GITHUB_OUTPUT": str(out), "EVENT": event, "PUSH_BEFORE": before, "PR_BASE": "", "PR_HEAD": "",
               "MG_BASE": "", "WD_IN": "."}
        done = subprocess.run([runner, *GH, str(script)], env=env, cwd=repo, capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        rows = dict(line.split("=", 1) for line in out.read_text(encoding="utf-8").splitlines() if "=" in line)
        check(f"a {event} run's base is {'its own commit' if want == head else 'the before commit'}",
              done.returncode == 0 and rows.get("base") == want, (rows, done.stderr[-300:]))
    check("the base comparison (R2) never runs on a full run",
          "steps.select.outputs.full != 'true'" in steps["testsbase"]["if"], steps["testsbase"]["if"])


def tests_step_capture(root: Path, runner: str) -> None:
    _, steps, _ = main_steps()
    temp = root / "cap-temp"
    (temp / "eg-select").mkdir(parents=True)
    shutil.copy2(AWBP / "eg_read_map.py", temp / "eg-select" / "eg_read_map.py") if (AWBP / "eg_read_map.py").exists() else None
    repo = root / "cap-repo"
    repo.mkdir()
    out = root / "cap-env.txt"
    env = {**ENV, "PATH": os.path.dirname(sys.executable) + os.pathsep + ENV.get("PATH", ""), "RUNNER_TEMP": str(temp),
           "GITHUB_OUTPUT": str(temp / "o"), "CMD": f"env > '{out.as_posix()}'", "PY": "true", "NODE": "false", "WD": ".",
           "SELECT_MODE": "all", "SELECT_COUNT": "0", "SELECT_FILE": "", "CAPTURE": "true"}
    script = root / "tests.sh"
    script.write_text(steps["tests"]["run"], encoding="utf-8", newline="\n")
    done = subprocess.run([runner, *GH, str(script)], env=env, cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
    seen = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
    check("a capturing run loads the read map plugin into pytest and names the output folder and the root",
          done.returncode == 0 and "-p eg_read_map" in seen and "EG_READ_MAP_DIR=" in seen and "EG_READ_MAP_ROOT=" in seen,
          (done.stdout[-400:], done.stderr[-400:], seen[-400:]))
    env["CAPTURE"] = "false"
    out.unlink(missing_ok=True)
    subprocess.run([runner, *GH, str(script)], env=env, cwd=repo, capture_output=True, text=True, encoding="utf-8",
                   errors="replace")
    seen = out.read_text(encoding="utf-8", errors="replace") if out.exists() else ""
    check("a run that does not capture never loads the plugin", "eg_read_map" not in seen, seen[-300:])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    runner = bash()
    try:
        import yaml  # noqa: F401
    except ImportError:
        runner = None
    if runner is None:
        print("SKIP: bash or PyYAML not found: the workflow scripts did not run")
        return 0
    root = Path(tempfile.mkdtemp(prefix="awbp-ci-cost-"))
    try:
        structure()
        select_scenarios(root, runner)
        verdict_scenarios(root, runner)
        full_run_base(root, runner)
        tests_step_capture(root, runner)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
