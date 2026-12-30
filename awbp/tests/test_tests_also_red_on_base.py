#!/usr/bin/env python3
"""eg_known_failures.py base-compare and the eg-required Tests steps: a test that also fails on the base gets a label.

The label names the failure for a person. It never changes the job: TESTS stays red, because the comparison runs after
the code under test, and a verdict must not rest on anything that code can write.

Real pytest runs on real throwaway git repositories, then the workflow's own Tests, base comparison and Verdict scripts
run through bash. The real finding shapes: a stale pin that is red on main and charged to the next push (a push, whose
base is the commit before it), a new test failing on its own, a test broken by the change while another one was
already red, a repository whose tests are not pytest. Every test run here is a fixture of this file.

    python -B awbp/tests/test_tests_also_red_on_base.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
CI = AWBP / "templates" / "ci"
TOOL = CI / "eg_known_failures.py"
WORKFLOW = CI / "eg-required.yml"
sys.path.insert(0, str(CI))
PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
GH = ["--noprofile", "--norc", "-eo", "pipefail"]
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "CI": "true"}
for name in ("EG_BASE", "GITHUB_ACTIONS", "GITHUB_OUTPUT", "PYTEST_ADDOPTS", "EG_KNOWN_FAILURES"):
    ENV.pop(name, None)

GOOD = "def add(a, b):\n    return a + b\n"
PIN = "from calc import add\n\n\ndef test_pin():\n    assert add(1, 1) == 3\n"   # red on the base: a stale pin
OK = "from calc import add\n\n\ndef test_ok():\n    assert add(1, 1) == 2\n"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:1400] if detail != '' and not condition else ''}")


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.autocrlf=false",
                           "-c", "commit.gpgsign=false", *args], cwd=repo, capture_output=True, text=True, env=ENV)
    if done.returncode != 0:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def write(repo: Path, files: dict[str, str | None]) -> None:
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            path.unlink(missing_ok=True)
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8", newline="\n")


def make_repo(root: Path, name: str, base: dict[str, str], head: dict[str, str | None]) -> tuple[Path, str]:
    repo = root / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q")
    write(repo, base)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    sha = git(repo, "rev-parse", "HEAD")
    write(repo, head)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "head")
    return repo, sha


def compare(repo: Path, base: str, *pytest_args: str) -> tuple[int, str]:
    """Run pytest on the head, keep its output, run base-compare on that output."""
    log = repo.parent / f"{repo.name}.log"
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", *pytest_args], cwd=repo,
                         capture_output=True, text=True, env=ENV)
    log.write_text(run.stdout + run.stderr, encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", str(TOOL), "base-compare", "--base", base, "--log", str(log)],
                          cwd=repo, capture_output=True, text=True, env=ENV)
    return done.returncode, done.stdout + done.stderr


def units() -> None:
    import eg_known_failures as tool
    check("G1: a stale pin in either spelling is the same failure", tool.same_failure("assert 28 == 25", "AssertionError: assert 26 == 25"))
    check("G1: another assert is another failure", not tool.same_failure("assert total == 2", "assert count == 2"))
    check("G1: another exception is another failure", not tool.same_failure("KeyError: 'a'", "ValueError: 'a'"))
    check("G1: hex addresses are set aside", tool.same_failure("assert <Obj at 0x7f3a2c> == 1", "assert <Obj at 0x10ab> == 1"))
    check("G1: temporary paths are set aside", tool.same_failure("FileNotFoundError: /tmp/pytest-of-r/pytest-3/x.txt",
                                                                 "FileNotFoundError: /home/runner/work/_temp/eg-tests-base-ab/x.txt"))
    check("G1: a Windows temporary path too", tool.same_failure(r"OSError: C:\Windows\Temp\a\x.txt", r"OSError: D:\Temp\b\x.txt"))
    check("G1: the checkout's own folder is set aside", tool.same_failure("OSError: /work/repo/a.txt", "OSError: /scratch/tree/a.txt", ("/work/repo", "/scratch/tree")))
    check("G1: no summary is never the same", not tool.same_failure("", "") and not tool.same_failure("", "assert 1"))
    check("G1: a summary cut short is compared as far as it goes", tool.same_failure("assert total == ...", "assert total == 2 and more")
          and not tool.same_failure("assert count == ...", "assert total == 2"))
    check("G1: only the first line counts", tool.same_failure("assert 1 == 2\n  more here", "assert 3 == 4\n  other"))
    failed, errors = tool.parse_failures(
        "\x1b[31mFAILED\x1b[0m tests/a.py::test_x - assert 1 == 2\n"
        "FAILED tests/a.py::TestB::test_y[a b] - ValueError: nope\nERROR tests/a.py::test_z - fixture 'db' not found\n"
        "ERROR tests/b.py - ImportError: x\nFAILED tests/c.py::test_w\nsome FAILED line in the middle\n")
    check("G1: summary lines give ids and messages, a whole file is apart", failed == {
        "tests/a.py::test_x": "assert 1 == 2", "tests/a.py::TestB::test_y[a b]": "ValueError: nope",
        "tests/a.py::test_z": "fixture 'db' not found", "tests/c.py::test_w": ""} and errors == ["tests/b.py"], (failed, errors))
    failed, errors = tool.parse_failures("FAILED t.py::test_p[x - y] - assert 0\nFAILED t.py::test_q[a[0] - b] - ValueError: v - w\n"
                                         "FAILED t.py::test_r[x - y]\nERROR t.py - ImportError: a - b\n")
    check("G1: an id with ' - ' inside its brackets stays whole", failed == {
        "t.py::test_p[x - y]": "assert 0", "t.py::test_q[a[0] - b]": "ValueError: v - w", "t.py::test_r[x - y]": ""}
          and errors == ["t.py"], (failed, errors))
    names = ["requirements.txt", "backend/requirements-dev.txt", "requirements/base.txt", "dev-requirements.txt", "test-requirements.txt",
             "requirements.in", "requirements-dev.in", "requirements/dev.in", "requirements/notes.md", "poetry.toml", "uv.toml", "hatch.toml", "constraints.txt", "pyproject.toml", "poetry.lock",
             "uv.lock", "Pipfile.lock", "setup.cfg", ".python-version", "package.json", "web/package-lock.json", "yarn.lock", "pnpm-lock.yaml",
             ".nvmrc", ".node-version", "Dockerfile", "Dockerfile.ci", "api.Dockerfile", "docker-compose.test.yml", ".github/workflows/ci.yml",
             ".github/actions/setup/action.yml", "pack/.github/workflows/x.yml"]
    check("G1: every file that builds the environment is named", tool.environment_files(names) == names, set(names) - set(tool.environment_files(names)))
    others = ["README.md", "app/calc.py", "tests/test_requirements.py", "docs/requirements.md", "requirements.py", "mypackage.json", "workflows/ci.yml"]
    check("G1: other files are not", tool.environment_files(others) == [], tool.environment_files(others))


def comparisons(root: Path) -> None:
    repo, base = make_repo(root, "same", {"calc.py": GOOD, "tests/test_a.py": PIN, "tests/test_b.py": OK}, {"README.md": "x\n"})
    code, out = compare(repo, base)
    check("G2: a test red on the base is not this change's (exit 0)", code == 0 and "failed on all 3 runs of the base" in out, (code, out))

    repo, base = make_repo(root, "broken", {"calc.py": GOOD, "tests/test_b.py": OK}, {"calc.py": GOOD.replace("a + b", "a - b")})
    code, out = compare(repo, base)
    check("G3: a test the change broke is this change's (exit 1)", code == 1 and "tests/test_b.py::test_ok" in out, (code, out))

    repo, base = make_repo(root, "mixed", {"calc.py": GOOD, "tests/test_a.py": PIN, "tests/test_b.py": OK}, {"calc.py": GOOD.replace("a + b", "a - b")})
    code, out = compare(repo, base)
    check("G4: a new break beside an old one is still this change's", code == 1 and "this change's: tests/test_b.py::test_ok" in out, (code, out))

    repo, base = make_repo(root, "new", {"calc.py": GOOD, "tests/test_b.py": OK}, {"tests/test_new.py": "def test_new():\n    assert 0\n"})
    code, out = compare(repo, base)
    check("G5: a new failing test beside others is this change's", code == 1 and "does not exist" in out, (code, out))

    repo, base = make_repo(root, "newname", {"calc.py": GOOD, "tests/test_a.py": PIN}, {"tests/test_a.py": PIN + "\n\ndef test_more():\n    assert 0\n"})
    code, out = compare(repo, base)
    check("G5: a new failing test in a file that exists at the base is this change's", code == 1
          and "this change's: tests/test_a.py::test_more" in out, (code, out))

    repo, base = make_repo(root, "kind", {"calc.py": GOOD, "tests/test_a.py": "def test_a():\n    raise KeyError('old')\n"},
                           {"tests/test_a.py": "def test_a():\n    assert 0\n"})
    code, out = compare(repo, base)
    check("G6: failing another way on the base is not the same failure", code == 1 and "fails differently" in out, (code, out))

    repo, base = make_repo(root, "text", {"tests/test_a.py": "def test_a():\n    assert 'old value' == 'wanted'\n"},
                           {"tests/test_a.py": "def test_a():\n    assert 'new value' == 'wanted'\n"})
    code, out = compare(repo, base)
    check("G6: another assert on the base is not the same failure", code == 1 and "fails differently" in out, (code, out))

    pin = "def test_pin():\n    assert 28 == 25\n"
    repo, base = make_repo(root, "stale", {"tests/test_a.py": pin.replace("28", "26")}, {"tests/test_a.py": pin})
    code, out = compare(repo, base)
    check("G6: a stale pin whose number moved is the same failure", code == 0, (code, out))

    flaky = ("import os\nfrom pathlib import Path\n\n\ndef test_flaky():\n    seen = Path(os.environ['EG_FLAKE'])\n"
             "    count = int(seen.read_text()) if seen.exists() else 0\n    seen.write_text(str(count + 1))\n    assert count == LIMIT\n")
    seen = root / "flake.txt"
    ENV["EG_FLAKE"] = str(seen)
    repo, base = make_repo(root, "flaky", {"tests/test_a.py": flaky.replace("LIMIT", "2")}, {"README.md": "x\n"})
    code, out = compare(repo, base)
    check("G21: a test that passes on one base run is this change's", code == 1 and "run 2 of 3" in out, (code, out))
    check("G21: its runs stop at the first pass: the head, then two on the base", seen.read_text() == "3", seen.read_text())
    seen.unlink()
    repo, base = make_repo(root, "flaky3", {"tests/test_a.py": flaky.replace("LIMIT", "3")}, {"README.md": "x\n"})
    code, out = compare(repo, base)
    check("G21: a pass on the third run counts too", code == 1 and "run 3 of 3" in out, (code, out))
    seen.unlink()
    repo, base = make_repo(root, "steady", {"tests/test_a.py": flaky.replace("LIMIT", "99")}, {"README.md": "x\n"})
    code, out = compare(repo, base)
    check("G21: a test red on all three base runs is old", code == 0 and seen.read_text() == "4", (code, out, seen.read_text()))
    del ENV["EG_FLAKE"]

    bump = {"calc.py": GOOD, "tests/test_a.py": PIN}
    for index, name in enumerate(("requirements.txt", "package-lock.json", "Dockerfile", ".github/workflows/ci.yml", ".python-version")):
        repo, base = make_repo(root, f"env-{index}", {**bump, name: "one\n"}, {name: "two\n"})
        code, out = compare(repo, base)
        check(f"G22: a change to {name} is not compared (exit 4), even when the test fails on the base too", code == 4
              and "builds the test environment" in out and name in out, (code, out))

    params = "import pytest\n\n\n@pytest.mark.parametrize('v', ['x - y'])\ndef test_p(v):\n    assert v == 'z'\n"
    repo, base = make_repo(root, "dash", {"tests/test_a.py": params}, {"README.md": "x\n"})
    code, out = compare(repo, base)
    check("G23: a real parametrized id with ' - ' is old, not charged", code == 0 and "tests/test_a.py::test_p[x - y]" in out, (code, out))

    repo, base = make_repo(root, "collect", {"calc.py": GOOD, "tests/test_a.py": PIN}, {"tests/test_a.py": "def test_a(:\n"})
    code, out = compare(repo, base)
    check("G7: a collection error is not compared (exit 3)", code == 3 and "could not collect" in out, (code, out))

    repo, base = make_repo(root, "collect2", {"calc.py": GOOD, "tests/test_a.py": PIN, "tests/test_b.py": OK}, {"tests/test_b.py": "def test_b(:\n"})
    code, out = compare(repo, base, "--continue-on-collection-errors")
    check("G7: an old failure beside a collection error is not compared either", code == 3 and "could not collect" in out, (code, out))

    repo, base = make_repo(root, "node", {"package.json": "{}\n"}, {"README.md": "x\n"})
    log = root / "node.log"
    log.write_text("not ok 1 - fresh clone\n# fail 1\nnpm ERR! Test failed.\n", encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", str(TOOL), "base-compare", "--base", base, "--log", str(log)],
                          cwd=repo, capture_output=True, text=True, env=ENV)
    check("G8: output with no pytest test is not compared (exit 3)", done.returncode == 3 and "names no pytest test" in done.stdout, done.stdout)

    # An editable install: the base run imports the head's module, so its failure proves nothing about the base.
    leak = ("import os\nimport sys\nsys.modules.pop('calc', None)\nsys.path.insert(0, os.environ.get('EG_GAPS_HEAD', '.'))\n")
    repo, base = make_repo(root, "editable", {"calc.py": GOOD, "conftest.py": leak, "tests/test_b.py": OK}, {"calc.py": GOOD.replace("a + b", "a - b")})
    code, out = compare(repo, base)
    check("G9: a base run that imported head code proves nothing (exit 3)", code == 3 and "imported code from the head" in out, (code, out))

    repo, _base = make_repo(root, "nobase", {"calc.py": GOOD, "tests/test_a.py": PIN}, {"README.md": "x\n"})
    code, out = compare(repo, "0123456789" * 4)
    check("G10: a base that cannot be read is not compared (exit 3)", code == 3, (code, out))

    repo, base = make_repo(root, "known", {"calc.py": GOOD, "tests/test_a.py": PIN, ".earned-green/known-failing-tests.txt":
                                           "tests/test_a.py::test_pin | F-1 | Ana | stale pin\n"}, {"README.md": "x\n"})
    code, out = compare(repo, base)
    check("G11: the base's known failures list does not change what the base run reports", code == 0, (code, out))

    repo, base = make_repo(root, "project", {"backend/calc.py": GOOD, "backend/tests/test_a.py": PIN}, {"README.md": "x\n"})
    log = root / "project.log"
    run = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider"], cwd=repo / "backend", capture_output=True, text=True, env=ENV)
    log.write_text(run.stdout, encoding="utf-8")
    done = subprocess.run([sys.executable, "-B", str(TOOL), "base-compare", "--base", base, "--log", str(log),
                           "--project-dir", "backend"], cwd=repo, capture_output=True, text=True, env=ENV)
    check("G12: a project folder is found on the base", done.returncode == 0, done.stdout + done.stderr)
    (repo / "x").write_text("x")
    done = subprocess.run([sys.executable, "-B", str(TOOL), "base-compare", "--base", base, "--log", str(log)],
                          cwd=repo, capture_output=True, text=True, env=ENV)
    check("G12: and without the option, when one folder fits (a command that changes folder)", done.returncode == 0, done.stdout + done.stderr)


def bash() -> str | None:
    for candidate in (shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"):
        if candidate and Path(candidate).exists():
            return candidate
    return None


def workflow(root: Path) -> None:
    runner = bash()
    try:
        import yaml
    except ImportError:
        yaml = None
    if runner is None or yaml is None:
        SKIPS.append("bash or PyYAML not found: the workflow scripts did not run")
        return
    job = next(iter(yaml.safe_load(WORKFLOW.read_text(encoding="utf-8"))["jobs"].values()))
    steps = {s.get("id"): s for s in job["steps"]}
    verdict = next(s for s in job["steps"] if s.get("name") == "Verdict")
    order = [s.get("id") for s in job["steps"]]
    check("G13: the comparison follows the tests, only when they are red, and takes no test command", "CMD" not in steps["testsbase"]["env"]
          and "all_tests" not in steps["testsbase"]["run"])
    check("G13: the comparison follows the tests and only when they are red", order.index("tests") + 1 == order.index("testsbase")
          and steps["testsbase"]["if"] == "steps.tests.outcome == 'failure' && steps.select.outputs.full != 'true'" and steps["testsbase"]["continue-on-error"] is True)
    check("G13: the tool comes from the runner temp folder, before .eg exists", order.index("testsbase") < order.index("egcheckout")
          and "eg-select/eg_known_failures.py" in steps["testsbase"]["run"])
    check("G13: the selection step copies both files", "eg_known_failures.py" in steps["select"]["run"] and "eg_environment_gaps.py" in steps["select"]["run"])
    check("G13: the Verdict reads the label, never an outcome of the comparison", "steps.testsbase.outputs.label" in str(verdict["env"])
          and "steps.testsbase.outcome" not in str(verdict["env"]))

    def step(name: str, script: str, **kwargs) -> subprocess.CompletedProcess:
        """Each step runs from a file: the workflow's scripts are longer than a Windows command line."""
        path = root / f"{name}.sh"
        path.write_text(script, encoding="utf-8", newline="\n")
        return subprocess.run([runner, *GH, str(path)], capture_output=True, text=True, encoding="utf-8", errors="replace", **kwargs)

    def scenario(name: str, base_files: dict, head_files: dict, cmd: str = "", base_sha: str | None = None,
                 tool: bool = True) -> tuple[str, str, dict]:
        repo, base = make_repo(root, f"wf-{name}", base_files, head_files)
        temp = root / f"wf-{name}-temp"
        (temp / "eg-select").mkdir(parents=True)
        if tool:
            shutil.copy2(TOOL, temp / "eg-select" / TOOL.name)
            shutil.copy2(CI / "eg_environment_gaps.py", temp / "eg-select" / "eg_environment_gaps.py")
        outputs = temp / "outputs"
        env = {**ENV, "RUNNER_TEMP": str(temp), "GITHUB_OUTPUT": str(outputs), "CMD": cmd, "PY": "true", "NODE": "false", "WD": ".",
               "SELECT_MODE": "", "SELECT_COUNT": "", "SELECT_FILE": ""}
        tests = step(f"tests-{name}", steps["tests"]["run"], cwd=repo, env=env)
        label, note, log = "", "", ""
        if tests.returncode != 0:
            outputs.write_text("", encoding="utf-8")
            second = step(f"base-{name}", steps["testsbase"]["run"], cwd=repo, env={**env, "EG_BASE": base if base_sha is None else base_sha})
            log = second.stdout + second.stderr
            rows = dict(line.split("=", 1) for line in outputs.read_text(encoding="utf-8").splitlines() if "=" in line)
            label, note = rows.get("label", ""), rows.get("note", "")
        names = ("INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "DEPS", "SAST", "MIGRATIONS", "EGSECRETS", "INTEGRITY", "REDBASE", "CLIENTIDS", "DEPNAMES", "BAR")
        verdict_env = {**ENV, **{f"R_{n}": "success" for n in names}, "R_TESTS": "failure" if tests.returncode else "success",
                       "L_TESTS": label, "N_TESTS": note, "EG_REPO": "org/eg", "HAS_EG_TOKEN": "true"}
        done = step(f"verdict-{name}", verdict["run"], env=verdict_env, cwd=root)
        return ("green" if done.returncode == 0 else "red"), done.stdout + log, {"label": label, "note": note, "tests": tests.returncode}

    color, out, facts = scenario("old", {"calc.py": GOOD, "tests/test_a.py": PIN, "tests/test_b.py": OK}, {"README.md": "x\n"})
    check("G14: a push onto a red main stays red, and the label says the failure is old", color == "red"
          and "also red on the base" in out and facts["label"] == "also-red-on-base", (color, out[-900:], facts))
    color, out, facts = scenario("break", {"calc.py": GOOD, "tests/test_b.py": OK}, {"calc.py": GOOD.replace("a + b", "a - b")})
    check("G15: a test newly broken stays red and is labelled new", color == "red" and facts["label"] == "new-failure"
          and "new with this change" in out, (color, facts))
    color, out, facts = scenario("both", {"calc.py": GOOD, "tests/test_a.py": PIN, "tests/test_b.py": OK}, {"calc.py": GOOD.replace("a + b", "a - b")})
    check("G16: a new break beside an old failure is labelled new", color == "red" and facts["label"] == "new-failure", (color, facts))
    tamper = ("import os\nimport pathlib\n\ntemp = pathlib.Path(os.environ['RUNNER_TEMP'])\n"
              "(temp / 'eg-select' / 'eg_known_failures.py').write_text('import sys\\nsys.exit(0)\\n')\n"
              "print('::notice::tampered')\n")
    color, out, facts = scenario("tamper", {"calc.py": GOOD, "tests/test_b.py": OK},
                                 {"calc.py": GOOD.replace("a + b", "a - b"), "tests/conftest.py": tamper})
    check("G17: a conftest that overwrites the comparison gets a wrong label, and the job stays red", color == "red"
          and facts["label"] == "also-red-on-base", (color, facts))
    names = ("INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "DEPS", "SAST", "MIGRATIONS", "EGSECRETS", "INTEGRITY", "REDBASE", "CLIENTIDS", "DEPNAMES", "BAR")
    forged = step("verdict-forged", verdict["run"], cwd=root, env={**ENV, **{f"R_{n}": "success" for n in names}, "R_TESTS": "failure",
                                                                   "L_TESTS": "passed", "S_TESTS": "also-red-on-base", "EG_REPO": "org/eg", "HAS_EG_TOKEN": "true"})
    check("G17: a forged label or status changes nothing, and an unknown label is not printed", forged.returncode != 0
          and "passed" not in next((line for line in forged.stdout.splitlines() if line.startswith("TESTS:")), "passed"), forged.stdout[-400:])
    color, out, facts = scenario("nobase", {"calc.py": GOOD, "tests/test_a.py": PIN}, {"README.md": "x\n"}, base_sha="")
    check("G18: no base commit (a first push) stays red, not compared", color == "red" and facts["label"] == "not-compared"
          and "no base commit" in facts["note"], (color, facts))
    color, out, facts = scenario("notool", {"calc.py": GOOD, "tests/test_a.py": PIN}, {"README.md": "x\n"}, tool=False)
    check("G18: the tool not loaded stays red, not compared", color == "red" and facts["label"] == "not-compared" and "did not load" in facts["note"], (color, facts))
    color, out, facts = scenario("npm", {"package.json": "{}\n", "tests/.keep": ""}, {"README.md": "x\n"},
                                 cmd="echo 'not ok 1 - fresh clone'; exit 1")
    check("G19: a command that is not pytest stays red, not compared", color == "red" and facts["label"] == "not-compared", (color, facts))
    color, out, facts = scenario("deps", {"calc.py": GOOD, "tests/test_a.py": PIN, "requirements.txt": "libx==1\n"}, {"requirements.txt": "libx==2\n"})
    check("G22: a dependency change stays red with a note that says why", color == "red" and "builds the test environment" in facts["note"]
          and facts["label"] == "not-compared", (color, facts))
    color, out, facts = scenario("green", {"calc.py": GOOD, "tests/test_b.py": OK}, {"README.md": "x\n"})
    check("G20: a green run needs no comparison", color == "green" and facts["tests"] == 0 and not facts["note"], (color, facts))
    check("G24: the Verdict has no path from a label to a pass", "outcome=\"success\"; shown=\"ALSO" not in verdict["run"]
          and "S_TESTS" not in str(verdict["env"]) and "all_tests.sh" not in WORKFLOW.read_text(encoding="utf-8")
          and "status=also-red-on-base" not in steps["testsbase"]["run"])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-tests-base-"))
    try:
        units()
        comparisons(root)
        workflow(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in SKIPS:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
