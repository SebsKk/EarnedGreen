#!/usr/bin/env python3
"""A change is judged by the bar it started from. Runs the real workflow steps against a change that tries to lower the
bar, with real gate files and a stand-in for the scanners. Each attack also runs without the base bar, so the test
shows that the attack would pass and that the step is what stops it.

    python -B awbp/tests/test_ci_base_bar.py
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
AWBP = Path(__file__).resolve().parent.parent
CI = AWBP / "templates" / "ci"
sys.path.insert(0, str(AWBP / "tests"))

import yaml  # noqa: E402

from test_ci_templates import ENV, GH, _bash, git, new_repo, run  # noqa: E402

PASSED, FAILED = 0, 0
PROD = "src/app.py"
RULE = "python.lang.security.audit.outbound-call"


def check(name: str, condition: object, detail: object = "") -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
    else:
        FAILED += 1
        print(f"FAIL {name} {str(detail)[:600]}")


def steps() -> dict:
    data = yaml.safe_load((CI / "eg-required.yml").read_text(encoding="utf-8"))
    job = next(iter(data["jobs"].values()))
    return {s["id"]: s for s in job["steps"] if s.get("id")}


class Env:
    def __init__(self, tmp: Path, bash: str) -> None:
        self.tmp, self.bash, self.by_id = tmp, bash, steps()
        shim = tmp / "shim"
        shim.mkdir()
        result = {"results": [{"check_id": RULE, "path": PROD, "start": {"line": 1}, "end": {"line": 1},
                               "extra": {"severity": "ERROR", "message": "m", "metadata": {"cwe": ["CWE-918"]}}}],
                  "errors": [], "paths": {"scanned": [PROD]}}
        (tmp / "semgrep.json").write_text(json.dumps(result), encoding="utf-8")
        source = run([bash, "-c", 'cygpath -u "$1" 2>/dev/null || printf %s "$1"', "_", str(tmp / "semgrep.json")]).stdout.strip()
        for name, body in (("semgrep", f'#!/bin/sh\necho "$@" > semgrep-args.txt\ncp "{source}" semgrep.json\n'),
                           ("pip", "#!/bin/sh\nexit 0\n")):
            (shim / name).write_text(body, encoding="utf-8", newline="\n")
            os.chmod(shim / name, 0o755)
        self.path = run([bash, "-c", 'printf %s "$(cygpath -u "$1" 2>/dev/null || printf %s "$1"):$PATH"', "_", str(shim)]).stdout
        self.runner = run([bash, "-c", 'cygpath -u "$1" 2>/dev/null || printf %s "$1"', "_", str(tmp / "runner")]).stdout.strip()
        self.count = 0

    def step(self, sid: str, cwd: Path, **env) -> subprocess.CompletedProcess:
        return run([self.bash, *GH, "-c", self.by_id[sid]["run"]], cwd=cwd,
                   env={**ENV, "PATH": self.path, "RUNNER_TEMP": self.runner, **env})

    def repo(self, installed: bool = True) -> tuple[Path, str]:
        self.count += 1
        repo = new_repo(self.tmp, f"r{self.count}")
        (repo / "src").mkdir()
        (repo / PROD).write_text("x = 1\n", encoding="utf-8")
        (repo / "package.json").write_text("{}\n", encoding="utf-8")
        if installed:
            install(repo)
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "base")
        return repo, git(repo, "rev-parse", "HEAD")

    def sast(self, repo: Path, base: str, with_bar: bool = True) -> subprocess.CompletedProcess:
        (self.tmp / "runner").mkdir(exist_ok=True)
        root = ""
        if with_bar:
            out = self.step("bar", repo, BASE=base, GITHUB_OUTPUT=str(self.tmp / "output"))
            check("the bar step itself ran", out.returncode == 0, out.stdout + out.stderr)
            lines = (self.tmp / "output").read_text(encoding="utf-8").splitlines()
            root = lines[-1].split("=", 1)[1] if lines else ""
            (self.tmp / "output").unlink()
        return self.step("sast", repo, BASE=base, PACKS="", PY="false", EG_BAR=root)


def install(repo: Path) -> None:
    ci = repo / ".earned-green" / "ci"
    ci.mkdir(parents=True, exist_ok=True)
    for name in ("sast_gate.py", "gate_policy.py", "gate-policy.json"):
        shutil.copy2(CI / name, ci / name)
    (ci / "hermes-semgrep.yml").write_text("rules: []\n", encoding="utf-8")
    (ci / "bandit.yml").write_text("{}\n", encoding="utf-8")


def change(repo: Path) -> None:
    (repo / PROD).write_text("x = 2\ny = 3\n", encoding="utf-8")


def commit(repo: Path) -> None:
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")


def loosen(repo: Path) -> None:
    path = repo / ".earned-green" / "ci" / "gate-policy.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    data["rules"]["sast:*"]["production"] = "report"
    path.write_text(json.dumps(data), encoding="utf-8")


def gut(repo: Path) -> None:
    (repo / ".earned-green" / "ci" / "sast_gate.py").write_text("raise SystemExit(0)\n", encoding="utf-8")


def remove(repo: Path) -> None:
    shutil.rmtree(repo / ".earned-green" / "ci")


def test_attacks(env: Env) -> None:
    repo, base = env.repo()
    change(repo)
    commit(repo)
    out = env.sast(repo, base)
    check("the plain finding blocks", out.returncode == 1 and "BLOCK" in out.stdout, out.stdout)
    args = (repo / "semgrep-args.txt").read_text(encoding="utf-8")
    check("a change that leaves the files alone uses its own copy, as before",
          "--config .earned-green/ci/hermes-semgrep.yml" in args, args)
    for name, attack in (("a loosened policy", loosen), ("a gutted gate", gut), ("deleted gate files", remove)):
        repo, base = env.repo()
        change(repo)
        attack(repo)
        commit(repo)
        out = env.sast(repo, base, with_bar=False)
        check(f"control: {name} passes without the base bar", out.returncode == 0, (out.returncode, out.stdout))
        out = env.sast(repo, base)
        check(f"{name} is judged by the base's bar", out.returncode == 1 and "BLOCK" in out.stdout,
              (out.returncode, out.stdout, out.stderr))
    repo, base = env.repo()
    change(repo)
    loosen(repo)
    commit(repo)
    done = env.step("bar", repo, BASE=base)
    check("the change is told its copy applies next time", "applies from the next change" in done.stdout, done.stdout)


def test_export_ignore(env: Env) -> None:
    repo, _ = env.repo()
    (repo / ".gitattributes").write_text(".earned-green/ci/sast_gate.py export-ignore\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "first change")
    base = git(repo, "rev-parse", "HEAD")
    change(repo)
    gut(repo)
    commit(repo)
    out = env.sast(repo, base)
    check("export-ignore set by an earlier change does not drop the base's gate", out.returncode == 1 and "BLOCK" in out.stdout,
          (out.returncode, out.stdout, out.stderr))


def test_rule_files(env: Env) -> None:
    repo, base = env.repo()
    rule = repo / ".earned-green" / "semgrep-own.yml"
    rule.write_text("rules: []\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "own rule")
    base = git(repo, "rev-parse", "HEAD")
    rule.unlink()
    change(repo)
    commit(repo)
    env.sast(repo, base)
    args = (repo / "semgrep-args.txt").read_text(encoding="utf-8")
    check("a repository rule file the change deletes still runs", "semgrep-own.yml" in args, args)


def test_first_install(env: Env) -> None:
    repo, base = env.repo(installed=False)
    change(repo)
    install(repo)
    commit(repo)
    out = env.sast(repo, base)
    check("a first install has no bar to keep: the new gate runs", out.returncode == 1 and "BLOCK" in out.stdout,
          (out.returncode, out.stdout, out.stderr))
    repo, base = env.repo(installed=False)
    (repo / ".earned-green" / "ci").mkdir(parents=True)
    (repo / ".earned-green" / "ci" / "other.txt").write_text("x\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "only another file")
    base = git(repo, "rev-parse", "HEAD")
    change(repo)
    install(repo)
    commit(repo)
    out = env.sast(repo, base)
    check("a gate the base does not have comes from the change", out.returncode == 1 and "BLOCK" in out.stdout,
          (out.returncode, out.stdout))


def test_no_base(env: Env) -> None:
    repo, _ = env.repo()
    out = env.step("bar", repo, BASE="", GITHUB_OUTPUT=str(env.tmp / "output"))
    check("no base commit: no bar and no error", out.returncode == 0, out.stdout + out.stderr)
    check("no base commit: the root is empty",
          (env.tmp / "output").read_text(encoding="utf-8").strip() == "root=")
    (env.tmp / "output").unlink()


def test_fails_closed(env: Env) -> None:
    repo, base = env.repo()
    change(repo)
    commit(repo)
    out = env.step("sast", repo, BASE=base, PACKS="", PY="false", EG_BAR="", BAR_OUTCOME="failure",
                   GITHUB_OUTPUT=str(env.tmp / "output"))
    check("a base copy that could not be read stops SAST", out.returncode == 1 and "could not be read" in out.stdout,
          out.stdout)
    check("and it is SETUP, not the author's code",
          "status=setup" in (env.tmp / "output").read_text(encoding="utf-8"))
    (env.tmp / "output").unlink()
    out = env.step("migrations", repo, BASE=base, PATHS="", EG_BAR="", BAR_OUTCOME="failure")
    check("the same for the migration check", out.returncode == 1 and "could not be read" in out.stdout, out.stdout)


def test_migrations(env: Env) -> None:
    repo, base = env.repo()
    gate = repo / ".earned-green" / "ci" / "migration_check.py"
    gate.write_text("raise SystemExit(5)\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "gate")
    base = git(repo, "rev-parse", "HEAD")
    gate.write_text("raise SystemExit(0)\n", encoding="utf-8")
    commit(repo)
    out = env.step("bar", repo, BASE=base, GITHUB_OUTPUT=str(env.tmp / "output"))
    root = (env.tmp / "output").read_text(encoding="utf-8").strip().split("=", 1)[1]
    (env.tmp / "output").unlink()
    out = env.step("migrations", repo, BASE=base, PATHS="", EG_BAR=root)
    check("a gutted migration check runs the base's copy", out.returncode == 5, (out.returncode, out.stdout))


def test_unreadable_policy(env: Env) -> None:
    repo, base = env.repo()
    (repo / ".earned-green" / "ci" / "gate-policy.json").write_text("{ not json", encoding="utf-8")
    commit(repo)
    out = env.step("bar", repo, BASE=base, GITHUB_OUTPUT=str(env.tmp / "output"))
    written = (env.tmp / "output").read_text(encoding="utf-8")
    (env.tmp / "output").unlink()
    check("the bar step names an unreadable policy", out.returncode == 0 and "policy_error=1" in written, out.stdout + out.stderr + written)
    out = env.step("sast", repo, BASE=base, PACKS="", PY="false", EG_BAR="x", POLICY_ERROR="1", GITHUB_OUTPUT=str(env.tmp / "output"))
    written = (env.tmp / "output").read_text(encoding="utf-8") if (env.tmp / "output").exists() else ""
    (env.tmp / "output").unlink(missing_ok=True)
    check("it fails SAST as the change's, not as SETUP", out.returncode == 1 and "cannot merge" in out.stdout and "status=setup" not in written, out.stdout + written)
    repo, _ = env.repo()
    (repo / ".earned-green" / "ci" / "gate-policy.json").write_text("{ not json", encoding="utf-8")
    commit(repo)
    base = git(repo, "rev-parse", "HEAD")
    shutil.copy2(CI / "gate-policy.json", repo / ".earned-green" / "ci" / "gate-policy.json")
    change(repo)
    commit(repo)
    out = env.sast(repo, base)
    check("a change can repair a policy the base cannot read", out.returncode == 1 and "BLOCK" in out.stdout, (out.returncode, out.stdout, out.stderr))
    repo, base = env.repo()
    loosen(repo)
    commit(repo)
    out = env.step("bar", repo, BASE=base, GITHUB_OUTPUT=str(env.tmp / "output"))
    check("a readable edit still passes the bar step", out.returncode == 0, out.stdout + out.stderr)
    (env.tmp / "output").unlink()


def test_wiring() -> None:
    by_id = steps()
    order = list(by_id)
    check("the bar is read before the steps that use it", order.index("bar") < order.index("sast") < order.index("migrations"))
    for sid in ("sast", "migrations"):
        env = by_id[sid]["env"]
        check(f"{sid} gets the bar", env.get("EG_BAR") == "${{ steps.bar.outputs.root }}"
              and env.get("BAR_OUTCOME") == "${{ steps.bar.outcome }}", env)
        check(f"{sid} runs nothing from the fixed folder by name",
              'python -B .earned-green/ci' not in by_id[sid]["run"], sid)
    secrets = by_id["secrets"]["run"]
    check("gitleaks reads the base's config, and the change's only with no base commit",
          'git show "$BASE:.gitleaks.toml"' in secrets and secrets.index('"$BASE:.gitleaks.toml"') < secrets.index("elif [ -f .gitleaks.toml ]"))


def main() -> int:
    test_wiring()
    bash = _bash()
    if bash is None:
        print("no bash: the step tests did not run")
        print(f"{PASSED} passed, {FAILED} failed")
        return 1
    with tempfile.TemporaryDirectory(prefix="eg-bar-") as folder:
        env = Env(Path(folder), bash)
        for test in (test_attacks, test_export_ignore, test_rule_files, test_first_install, test_no_base, test_fails_closed, test_migrations, test_unreadable_policy):
            test(env)
    print(f"{PASSED} passed, {FAILED} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
