#!/usr/bin/env python3
"""The git pre-push hook that awbp/repo_setup.py installs runs the client identifier (G3) and dependency name (G11)
checks, warn only (owner rule D6; GPT review RQ-001, finding G-001-12; release 0.7.5).

    python -B awbp/tests/test_pre_push_hook.py

No draft is substituted: the hook under test is the file repo_setup.py --apply writes into a scratch clone's
.git/hooks from this checkout's Claude/templates/pre-push (the check compares its bytes with
repo_setup.pre_push_content of that template), and git itself runs it on a real git push to a local bare remote.

  * a push that adds a listed client branch (`if client == "<listed slug>"`, the client in the clone's own
    .earned-green/client-registry.json, set to "enforcement": "block") and a package missing from its registry
    (a registry fixture, offline) goes through: the remote holds the new commit, both checks print their findings,
    the hook says the push goes on, and the local event log counts a warn for each and no block;
  * the control: a push that adds a GitHub token shape still stops (the secret scan fails closed) and the remote is
    unchanged, so the hook is seen running;
  * a check that cannot run fails open: an unreadable registry fixture (dependency name check exit 2) and a client
    identifier check that crashes (an Earned Green copy whose client_identifiers.py raises) are each reported as
    "could not run", logged, and the push goes through.

Sandboxed: every folder is a temp folder; HOME, USERPROFILE, TEMP, TMP, APPDATA, LOCALAPPDATA and the anchor folder
are private; the environment is an allowlist; EG_OFFLINE=1 and a registry fixture, so no registry is asked. Client
names are invented and assembled here.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
REPO = AWBP.parent
sys.path.insert(0, str(AWBP))
import repo_setup as R  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL", "PYTHONUSERBASE")
CLIENT = "zeta" + "corp"                     # invented, assembled here
CLIENT_NAME = "Zeta Corp Holdings"
MISSING = "reqe" + "usts"                    # a lookalike that the fixture says no registry holds
FIXTURE = {"pypi": {"requests": {"created": "2011-02-14T00:00:00Z"}, MISSING: None,
                    "httpx": {"created": "2019-01-01T00:00:00Z"}}}


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def base62(seed: str, length: int) -> str:
    """A deterministic random looking key from the base62 alphabet (as test_secret_scan.py builds its fakes)."""
    alphabet = "".join(chr(c) for c in range(48, 58)) + "".join(chr(c) for c in range(65, 91)) +         "".join(chr(c) for c in range(97, 123))
    out, block = "", seed
    while len(out) < length:
        block = hashlib.sha256(block.encode()).hexdigest()
        out += "".join(alphabet[int(block[i:i + 2], 16) % 62] for i in range(0, 64, 2))
    return out[:length]


def sandbox(root: Path) -> dict:
    env = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        env[name] = str(folder)
    env.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "GIT_CONFIG_NOSYSTEM": "1",
                "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                "GIT_COMMITTER_EMAIL": "t@example.com", "EG_OFFLINE": "1", "GIT_TERMINAL_PROMPT": "0",
                "EG_HOOK_LOG": str(root / "hook-events.jsonl")})
    tempfile.tempdir = env["TEMP"]
    return env


def run(args: list[str], cwd: Path, env: dict, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(args, cwd=str(cwd), env=env, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                          timeout=600)


def git(repo: Path, env: dict, *args: str) -> str:
    done = run(["git", *args], repo, env)
    if done.returncode != 0:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def events(env: dict) -> list[dict]:
    path = Path(env["EG_HOOK_LOG"])
    if not path.is_file():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def registry() -> str:
    return json.dumps({"enforcement": "block", "source": "fictional export for the pre-push hook test",
                       "exported": dt.date.today().isoformat(),
                       "clients": [{"id": "client-" + "0042", "name": CLIENT_NAME, "slug": CLIENT,
                                    "domains": [CLIENT + ".example"]}]}, indent=1)


def make_clone(root: Path, name: str, env: dict) -> tuple[Path, Path]:
    remote, repo = root / f"{name}-remote.git", root / name
    git(root, env, "init", "-q", "--bare", str(remote))
    repo.mkdir()
    git(repo, env, "init", "-q")
    git(repo, env, "symbolic-ref", "HEAD", "refs/heads/main")
    git(repo, env, "config", "core.autocrlf", "false")
    (repo / "app").mkdir()
    (repo / "app" / "__init__.py").write_text("", encoding="utf-8")
    (repo / "app" / "billing.py").write_text("def rate(client):\n    return 1\n", encoding="utf-8")
    (repo / "requirements.txt").write_text("requests==2.32.4\n", encoding="utf-8")
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "client-registry.json").write_text(registry(), encoding="utf-8")
    git(repo, env, "add", ".")
    git(repo, env, "commit", "-q", "-m", "base")
    git(repo, env, "remote", "add", "origin", remote.as_posix())
    return repo, remote


def setup(repo: Path, env: dict, eg: Path | None = None) -> tuple[subprocess.CompletedProcess, bytes, bytes]:
    """repo_setup.py --apply on the clone (no CI templates); returns the run, the installed hook and the hook
    repo_setup makes from this checkout's template for that Earned Green path."""
    args = [sys.executable, "-B", str(AWBP / "repo_setup.py"), "--target", str(repo), "--apply", "--no-ci"]
    if eg is not None:
        args += ["--earned-green-path", str(eg)]
    done = run(args, repo, env)
    hook = repo / ".git" / "hooks" / "pre-push"
    installed = hook.read_bytes() if hook.is_file() else b""
    expected = R.pre_push_content((REPO / R.PRE_PUSH_TEMPLATE).read_bytes(), R.norm_path(str(eg or REPO)))
    return done, installed, expected


def commit(repo: Path, env: dict, message: str, files: dict[str, str]) -> str:
    for rel, text in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        git(repo, env, "add", rel)
    git(repo, env, "commit", "-q", "-m", message)
    return git(repo, env, "rev-parse", "HEAD")


def push(repo: Path, env: dict, *refs: str) -> subprocess.CompletedProcess:
    return run(["git", "push", "origin", *refs], repo, env)


def remote_head(remote: Path, env: dict, ref: str) -> str:
    done = run(["git", "--git-dir", str(remote), "rev-parse", "--verify", "-q", ref], remote, env)
    return done.stdout.strip()


def test_installed_hook_warns(root: Path, env: dict) -> None:
    fixture = root / "registry-fixture.json"
    fixture.write_text(json.dumps(FIXTURE), encoding="utf-8")
    env = dict(env, EG_DEPENDENCY_REGISTRY_FIXTURE=str(fixture))
    repo, remote = make_clone(root, "app", env)
    done, installed, expected = setup(repo, env)
    check("repo_setup --apply exits 0 and installs a pre-push hook", done.returncode == 0 and bool(installed),
          done.stdout[-400:] + done.stderr[-400:])
    check("the installed hook is repo_setup's own: this checkout's Claude/templates/pre-push with this checkout's path",
          installed == expected, installed[:200])
    text = installed.decode("utf-8", errors="replace")
    check("the installed hook runs the client identifier and dependency name checks",
          "client_identifiers" in text and "dependency_names" in text, text[:300])

    first = push(repo, env, "main")
    check("the first push (no base yet) goes through", first.returncode == 0 and remote_head(remote, env, "main")
          == git(repo, env, "rev-parse", "HEAD"), first.stderr[-600:])
    git(repo, env, "remote", "set-head", "origin", "main")

    head = commit(repo, env, "special case a client, add a package", {
        "app/billing.py": f'def rate(client):\n    if client == "{CLIENT}":\n        return 2\n    return 1\n',
        "requirements.txt": f"requests==2.32.4\n{MISSING}==1.0\n"})
    before = len(events(env))
    second = push(repo, env, "main")
    out = second.stdout + second.stderr
    new = events(env)[before:]
    check("a listed client branch and a missing package: the push goes through (exit 0, the remote holds the commit)",
          second.returncode == 0 and remote_head(remote, env, "main") == head, out[-1500:])
    check("the client identifier check ran on the push and printed the client branch",
          "app/billing.py:2: client-branch" in out and "client_identifiers flagged" in out, out[-1500:])
    check("a registry set to enforcement block does not stop the push (the hook runs it with --mode warn)",
          "BLOCK app/billing.py" not in out and "enforcement warn" in out, out[-1500:])
    check("the dependency name check ran on the push and printed the missing package",
          f"package {MISSING}: missing" in out and "dependency_names flagged" in out, out[-1500:])
    check("the hook says the push goes on", out.count("The push goes on") >= 2, out[-1500:])
    rules = {(e.get("decision"), e.get("rule")) for e in new}
    check("the local event log counts a warn for each check and no block",
          ("warn", "client-identifiers") in rules and ("warn", "dependency-names") in rules
          and not any(e.get("decision") == "block" for e in new), new)

    git(repo, env, "checkout", "-q", "-b", "leak")
    token = "gh" + "p_" + base62("pre-push hook test", 36)
    leak = commit(repo, env, "add a token", {"app/settings.py": f'TOKEN = "{token}"\n'})
    blocked = push(repo, env, "leak")
    check("control: a token shape in the change still stops the push and the remote does not get it",
          blocked.returncode != 0 and remote_head(remote, env, "leak") != leak
          and "secret scan found something" in blocked.stderr, blocked.stderr[-800:])

    git(repo, env, "checkout", "-q", "main")
    head = commit(repo, env, "add another package", {"requirements.txt": f"requests==2.32.4\n{MISSING}==1.0\nhttpx\n"})
    broken = dict(env, EG_DEPENDENCY_REGISTRY_FIXTURE=str(root / "no-such-fixture.json"))
    before = len(events(broken))
    failed = push(repo, broken, "main")
    out = failed.stdout + failed.stderr
    new = events(broken)[before:]
    check("a dependency name check that cannot run (exit 2) fails open: reported, logged, the push goes through",
          failed.returncode == 0 and remote_head(remote, env, "main") == head
          and "dependency_names could not run (exit 2)" in out
          and any(e.get("rule") == "dependency-names-error" and e.get("decision") == "warn" for e in new), out[-1200:])


def test_crashing_check_fails_open(root: Path, env: dict) -> None:
    """An Earned Green copy whose client_identifiers.py crashes: the hook (still repo_setup's, from this checkout's
    template, with the copy's path written in) reports it and lets the push through."""
    eg = root / "eg-copy"
    # Copy only the public runtime files this hook executes. Never copy sealed review calibration sets.
    (eg / "awbp").mkdir(parents=True)
    for name in ("secret_scan.py", "secret-patterns.json", "test_integrity.py", "harness_checks.py",
                 "safe_git.py", "dependency_names.py", "popular-packages.json"):
        shutil.copy2(AWBP / name, eg / "awbp" / name)
    (eg / "awbp" / "client_identifiers.py").write_text('raise RuntimeError("planted failure for the hook test")\n',
                                                       encoding="utf-8")
    repo, remote = make_clone(root, "crash", env)
    done, installed, expected = setup(repo, env, eg)
    check("repo_setup --apply with another Earned Green path installs the same template with that path",
          done.returncode == 0 and installed == expected and R.norm_path(str(eg)) in installed.decode("utf-8"),
          done.stdout[-300:] + done.stderr[-300:])
    push(repo, env, "main")
    head = commit(repo, env, "a change", {"app/billing.py": "def rate(client):\n    return 3\n"})
    before = len(events(env))
    crashed = push(repo, env, "main")
    out = crashed.stdout + crashed.stderr
    new = events(env)[before:]
    check("a client identifier check that crashes fails open: reported, logged, the push goes through",
          crashed.returncode == 0 and remote_head(remote, env, "main") == head
          and "client_identifiers could not run" in out
          and any(e.get("rule") == "client-identifiers-error" and e.get("decision") == "warn" for e in new),
          out[-1200:])


def test_inventory_events(root: Path, env: dict) -> None:
    fixture = root / "inventory-package-fixture.json"
    fixture.write_text(json.dumps(FIXTURE), encoding="utf-8")
    now = dt.datetime.now(dt.timezone.utc)
    response = {"exported": now.isoformat(), "clients": [{"name": CLIENT_NAME, "short_forms": [CLIENT]}],
                "sources_answered": ["fictional:master"], "sources_failed": []}
    cache = {"schema_version": 1, "source": "https://inventory.example/v0/space/clients",
             "read_at": now.isoformat(), "response": response}
    partial = json.loads(json.dumps(cache))
    partial["response"]["sources_failed"] = [{"source": "fictional:secondary", "reason": "unavailable"}]
    stale = json.loads(json.dumps(cache))
    stale["response"]["exported"] = (now - dt.timedelta(days=3)).isoformat()
    scenarios = (
        ("invalid-registry-json", "{", None, "NOT CHECKED"),
        ("wrong-clients-type", json.dumps({"clients": 42}), None, "NOT CHECKED"),
        ("missing-inventory", json.dumps({"enforcement": "warn"}), None, "NOT CHECKED"),
        ("malformed-cache", json.dumps({"enforcement": "warn"}), "{", "NOT CHECKED"),
        ("stale-inventory", json.dumps({"enforcement": "warn"}), json.dumps(stale), "NOT CHECKED"),
        ("partial-inventory", json.dumps({"enforcement": "warn"}), json.dumps(partial), "INCOMPLETE"),
        ("complete-inventory", json.dumps({"enforcement": "warn"}), json.dumps(cache), "PASS"),
        ("complete-bad-json-policy", "{", json.dumps(cache), "PASS"),
        ("complete-bad-allow-policy", json.dumps({"allow": 42}), json.dumps(cache), "PASS"),
        ("complete-bad-exclude-policy", json.dumps({"exclude_paths": 42}), json.dumps(cache), "PASS"),
    )
    for label, policy, cache_text, expected_state in scenarios:
        cached = root / (label + "-cache.json")
        if cache_text is not None:
            cached.write_text(cache_text, encoding="utf-8")
        local_env = dict(env, EG_DEPENDENCY_REGISTRY_FIXTURE=str(fixture), EG_CLIENT_INVENTORY_CACHE=str(cached))
        clone, remote = make_clone(root, label, local_env)
        git(clone, local_env, "add", ".")
        setup_result, installed, expected = setup(clone, local_env)
        if setup_result.returncode or installed != expected:
            raise RuntimeError("fixture hook setup failed: " + label)
        initial = push(clone, local_env, "main")
        if initial.returncode:
            raise RuntimeError("fixture initial push failed: " + label)
        head = commit(clone, local_env, label, {
            ".earned-green/client-registry.json": policy,
            "app/billing.py": "def rate(client):\n    return 3\n"})
        before = len(events(local_env))
        result = push(clone, local_env, "main")
        output = result.stdout + result.stderr
        new = events(local_env)[before:]
        client_events = [e for e in new if e.get("rule", "").startswith("client-identifiers")]
        check(label + ": real push succeeds and reports its actual coverage state",
              result.returncode == 0 and remote_head(remote, local_env, "main") == head
              and (": " + expected_state + " (enforcement warn)") in output,
              output[-1000:])
        diagnostic_events = [e for e in client_events if e.get("rule") == "client-identifiers-diagnostics"]
        inventory_events = [e for e in client_events if e.get("rule") == "client-identifiers-inventory-unverified"]
        if label.startswith("complete-bad-"):
            check(label + ": diagnostic warning is logged without policy or client values",
                  len(diagnostic_events) == 1 and diagnostic_events[0].get("decision") == "warn"
                  and diagnostic_events[0].get("reason", "").startswith("diagnostic warnings ")
                  and CLIENT not in json.dumps(diagnostic_events), diagnostic_events)
            check(label + ": complete inventory has no false inventory warning", not inventory_events, inventory_events)
        elif expected_state == "PASS":
            check(label + ": no false client warning event", not client_events, client_events)
        else:
            check(label + ": exactly one inventory warning event with no secret or client data",
                  len(inventory_events) == 1 and inventory_events[0].get("decision") == "warn"
                  and inventory_events[0].get("rule") == "client-identifiers-inventory-unverified"
                  and inventory_events[0].get("reason", "").startswith("inventory ")
                  and CLIENT not in json.dumps(client_events), client_events)


def main() -> int:
    if not shutil.which("git"):
        print("SKIP: git is not on PATH, so no clone can be pushed")
        print("0 passed, 0 failed")
        return 0
    root = Path(tempfile.mkdtemp(prefix="eg-pre-push-"))
    try:
        env = sandbox(root)
        for test in (test_installed_hook_warns, test_crashing_check_fails_open, test_inventory_events):
            try:
                test(root, env)
            except Exception as error:  # noqa: BLE001  (a crash in one test is a failure, not a lost run)
                FAIL.append(f"{test.__name__} crashed: {type(error).__name__}: {error}"[:900])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for name in PASS:
        print(f"  PASS  {name}")
    for name in FAIL:
        print(f"  FAIL  {name}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
