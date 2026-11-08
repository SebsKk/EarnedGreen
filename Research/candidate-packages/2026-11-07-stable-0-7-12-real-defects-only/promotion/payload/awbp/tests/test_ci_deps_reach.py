#!/usr/bin/env python3
"""Who answers for an advisory, cases an independent review reproduced on the real step, and a stand-in for .eg.

    python -B awbp/tests/test_ci_deps_reach.py
"""
from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(AWBP / "tests"))

import yaml  # noqa: E402

from test_ci_templates import ENV, GH, _bash, _dep_repo, _shims, git, new_repo, run  # noqa: E402

PASSED, FAILED = 0, 0
SETUP = "from setuptools import setup\nsetup()\n"
SETUP_E = "from setuptools import setup\nsetup(install_requires=['e==1.0'])\n"
CALLER = "o/r/.github/workflows/eg-ci.yml@refs/pull/1/merge"


def check(name: str, condition: object, detail: object = "") -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
    else:
        FAILED += 1
        print(f"FAIL {name} {str(detail)[-700:]}", flush=True)


def steps() -> list[dict]:
    data = yaml.safe_load((AWBP / "templates" / "ci" / "eg-required.yml").read_text(encoding="utf-8"))
    return next(iter(data["jobs"].values()))["steps"]


class Deps:
    def __init__(self, tmp: Path, bash: str) -> None:
        self.tmp, self.bash = tmp, bash
        self.shim, self.path = _shims(tmp, bash)
        advisories = {"pypi": {"e==1.0": [{"id": "PYSEC-1", "aliases": [], "fix_versions": []}]}, "npm": {}}
        (self.shim / "advisories.json").write_text(json.dumps(advisories), encoding="utf-8")
        self.script = next(s for s in steps() if s.get("id") == "deps")["run"]
        self.count = 0

    def run(self, base: dict, head: dict, wd: str = ".", environment: str = "e==1.0\n"):
        self.count += 1
        (self.shim / "environment.txt").write_text(environment, encoding="utf-8")
        repo, sha = _dep_repo(self.tmp, f"d{self.count}", base, head)
        (self.tmp / "rt").mkdir(exist_ok=True)
        script = self.tmp / "deps.sh"  # a file: the step is longer than a Windows command line
        script.write_text(self.script, encoding="utf-8", newline="\n")
        return run([self.bash, *GH, str(script)], cwd=repo, env={
            **ENV, "BASE": sha, "PY": "true", "NODE": "false", "WD": wd, "CMD": "", "CALLER": CALLER,
            "PATH": self.path, "EG_SHIM_DIR": str(self.shim), "RUNNER_TEMP": ".rt"})


def test_deps(d: Deps) -> None:
    out = d.run({"backend/requirements.txt": "e==1.0\n", "scripts/requirements.txt": "x==1\n"},
                {"scripts/requirements.txt": "x==1\ne==1.0\n"}, wd="backend")
    check("a manifest outside the project folder is not this project's reach", out.returncode == 0, out.stdout)
    out = d.run({"requirements.txt": "e==1.0\n", "tools/requirements.txt": "x==1\n"},
                {"tools/requirements.txt": "x==1\ne==1.0\n"})
    check("a new manifest inside the project that pins the package is this change's", out.returncode == 1
          and "tools/requirements.txt" in out.stdout, out.stdout)
    out = d.run({"setup.py": SETUP, "constraints.txt": "e==1.0\n"}, {"setup.py": SETUP_E})
    check("a constraints file does not show the package was installed", out.returncode == 1 and "new in this change" in out.stdout, out.stdout)
    out = d.run({"setup.py": SETUP_E, "constraints.txt": "x==1\n"}, {"constraints.txt": "x==2\n"})
    check("an unchanged install_requires pin stays existing work", out.returncode == 0, out.stdout)
    project = '[project]\nname = "x"\n'
    out = d.run({"pyproject.toml": project + 'keywords = ["a", "e"]\ndependencies = ["z"]\n'},
                {"pyproject.toml": project + 'keywords = ["a", "e"]\ndependencies = ["z", "e"]\n'})
    check("a word in keywords is not a dependency at the base", out.returncode == 1 and "new in this change" in out.stdout, out.stdout)
    out = d.run({"pyproject.toml": project + 'dependencies = ["z"]\n[project.optional-dependencies]\ndocs = ["e==1.0"]\n'},
                {"pyproject.toml": project + 'dependencies = ["z", "e==1.0"]\n[project.optional-dependencies]\ndocs = []\n'})
    check("a pin moved from an extra into the install changes reach", out.returncode == 1 and "new in this change" in out.stdout, out.stdout)
    out = d.run({"pyproject.toml": project + 'dependencies = ["e==1.0"]\n'},
                {"pyproject.toml": project + 'description = "new"\ndependencies = ["e==1.0"]\n'})
    check("a dependency the base already had stays existing work", out.returncode == 0, out.stdout)
    out = d.run({"pyproject.toml": 'project = [not toml\n"e==1.0"\n'}, {"pyproject.toml": 'project = [not toml\n"e==1.0"\n# x\n'})
    check("a pyproject that does not parse is read as text, not dropped", out.returncode == 0, out.stdout)


def test_clear(bash: str, tmp: Path) -> None:
    all_steps = steps()
    names = [s.get("name", "") for s in all_steps]
    at = names.index("Clear .eg")
    check("the clear runs right before the Earned Green checkout", all_steps[at + 1].get("id") == "egcheckout")
    check("the clear runs whatever came before", all_steps[at].get("if") == "always()")
    select = names.index("Clear .eg-select")
    check("the select folder is cleared before its checkout", "for test selection" in names[select + 1])
    repo = new_repo(tmp, "stub")
    (repo / ".eg" / "awbp").mkdir(parents=True)
    (repo / ".eg" / "awbp" / "secret_scan.py").write_text("print('stub ok')\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "a stand-in")
    run([bash, *GH, "-c", all_steps[at]["run"]], cwd=repo, env=ENV)
    check("a .eg in the change is gone before any gate runs", not (repo / ".eg").exists())
    by_id = {s.get("id"): s for s in all_steps}
    out = run([bash, *GH, "-c", by_id["egsecrets"]["run"]], cwd=repo,
              env={**ENV, "EG_REPO": "org/eg", "EG_BASE": git(repo, "rev-parse", "HEAD")})
    check("so the scan does not run the stand-in", "stub ok" not in out.stdout, out.stdout)


def main() -> int:
    bash = _bash()
    if bash is None:
        print("no bash: nothing ran")
        return 1
    with tempfile.TemporaryDirectory(prefix="eg-deps-") as folder:
        tmp = Path(folder)
        test_deps(Deps(tmp, bash))
        test_clear(bash, tmp)
    print(f"{PASSED} passed, {FAILED} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
