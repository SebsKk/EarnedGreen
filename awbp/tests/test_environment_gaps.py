"""Checks for the environment gap rule (awbp/templates/ci/eg_environment_gaps.py) and its use by the known failures
plugin (awbp/templates/ci/eg_known_failures.py): a test file that cannot be imported only because a dependency the
project declares is not installed is not run (skipped, with the reason), never failed; every other collection error
still fails.

    python -B awbp/tests/test_environment_gaps.py

Two areas: the rule as functions (declarations, own code, the exception itself), and the plugin end to end (real
pytest runs in throwaway repositories). Missing packages have invented names; the cases about an installed package use
pluggy, which every pytest installation has. The cases R-A to R-K are the independent review's reproducers of
21 Oct 2026 (a submodule missing from an installed package, wrapped errors, malformed files, declarations outside the
project, a deleted local helper, includes outside the repository).
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
CI = AWBP / "templates" / "ci"
PY = sys.executable
PASS: list[str] = []
FAIL: list[str] = []
_DROP = {"CI", "GITHUB_ACTIONS", "EG_KNOWN_FAILURES", "EG_ENVIRONMENT_GAPS", "PYTEST_ADDOPTS"}
ENV = {k: v for k, v in os.environ.items() if k not in _DROP}
ENV.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def write(root: Path, rel: str, text: str, encoding: str = "utf-8") -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode(encoding))


class CollectError(Exception):
    """Stands in for pytest's Collector.CollectError (matched by name), which carries the import error as __cause__."""


def collect_error(module: str) -> CollectError:
    try:
        try:
            raise ModuleNotFoundError(f"No module named '{module}'", name=module)
        except ModuleNotFoundError as cause:
            raise CollectError("ImportError while importing test module") from cause
    except CollectError as exc:
        return exc


# ---------------------------------------------------------------- the rule as functions

def test_rule(tmp: Path) -> None:
    sys.path.insert(0, str(CI))
    import eg_environment_gaps as g

    check("R1 the import error inside pytest's CollectError names its module",
          g.missing_module(collect_error("zzfake_alpha.sub")) == "zzfake_alpha.sub")
    try:
        try:
            raise ModuleNotFoundError("No module named 'zzfake_alpha'", name="zzfake_alpha")
        except ModuleNotFoundError as inner:
            raise RuntimeError("wrapped: ModuleNotFoundError: No module named 'zzfake_alpha'") from inner
    except RuntimeError as wrapped:
        check("R2 a wrapped or re-raised error is not a missing module, whatever its message says",
              g.missing_module(wrapped) is None)
    try:
        try:
            raise ValueError("first")
        except ValueError:
            raise ModuleNotFoundError("No module named 'zzfake_alpha'", name="zzfake_alpha")
    except ModuleNotFoundError as chained:
        check("R3 a ModuleNotFoundError raised while handling another error is not a plain gap",
              g.missing_module(chained) is None)
    check("R4 an ImportError (cannot import name) is not a missing module",
          g.missing_module(ImportError("cannot import name 'gone' from 'app'", name="app")) is None)
    check("R5 no exception, or a nameless ModuleNotFoundError", g.missing_module(None) is None
          and g.missing_module(ModuleNotFoundError("x")) is None)
    check("R6 PEP 503 normalisation", g.normalise("Zz_Fake.Pkg") == g.normalise("zz-fake-pkg") == "zz-fake-pkg")

    repo = tmp / "declared"
    write(repo, "requirements.txt", "# comment\nZzfake-Req==1.0  # trailing\n-r requirements/extra.txt\n"
                                    "-r deps/base-list.txt\n--requirement=deps/eq-form.txt\n-c constraints.txt\n"
                                    "zzfake_extras[one,two]>=2 ; python_version>'3'\n"
                                    "zzfake-url @ https://example.invalid/zzfake-url.tar.gz\n--index-url https://x\n"
                                    "git+https://example.invalid/repo.git\n-e .\n-r ../outside.txt\n"
                                    "zzfake-old-python ; python_version < '3'\nzzfake-extra-only ; extra == 'x'\n"
                                    "zzfake-hashed==1.0 --hash=sha256:00\nzzfake bad (spec\n")
    write(repo, "requirements/extra.txt", "zzfake-included\n")
    write(repo, "deps/base-list.txt", "zzfake-only-by-include\n")
    write(repo, "deps/eq-form.txt", "zzfake-eq-include\n")
    write(repo, "constraints.txt", "zzfake-constrained<3\n")
    write(repo, "reqs/common.txt", "zzfake-reqs-dir==2\n")
    write(repo, "requirements/prod.in", "zzfake-pip-tools\n")
    write(tmp, "outside.txt", "zzfake-outside\n")
    write(repo, "pyproject.toml", '[project]\nname = "x"\ndependencies = ["zzfake-project>=1"]\n'
                                  '[project.optional-dependencies]\ndev = ["zzfake-optional"]\n'
                                  '[dependency-groups]\ntest = ["zzfake-group"]\n'
                                  '[tool.poetry.dependencies]\npython = "^3.11"\nzzfake-poetry = "*"\n'
                                  '[tool.poetry.group.lint.dependencies]\nzzfake-poetry-group = "*"\n')
    write(repo, "setup.cfg", "[options]\ninstall_requires =\n    zzfake-setupcfg>=1\n"
                             "[options.extras_require]\nall =\n    zzfake-setupcfg-extra\n")
    write(repo, "Pipfile", '[packages]\nzzfake-pipfile = "*"\n[dev-packages]\nzzfake-pipfile-dev = "*"\n')
    write(repo, "environment.yml", "name: x\ndependencies:\n  - python=3.11\n  - zzfake-conda=1.2\n  - pip\n"
                                   "  - pip:\n    - zzfake-envpip==3\nchannels:\n  - zzfake-not-a-dep\n")
    write(repo, "docs/requirements.txt", "zzfake-docs-only\n")                  # R-B: not the project's
    write(repo, "tools/scraper/requirements.txt", "zzfake-subproject\n")         # R-C: a nested sub-project
    write(repo, "tests/fixtures/other/pyproject.toml", '[project]\ndependencies = ["zzfake-fixture"]\n')
    declared = g.declared_distributions(repo)
    expected = {"zzfake-req", "zzfake-included", "zzfake-only-by-include", "zzfake-eq-include",
                "zzfake-extras", "zzfake-url", "zzfake-reqs-dir", "zzfake-pip-tools", "zzfake-project",
                "zzfake-optional", "zzfake-group", "zzfake-poetry", "zzfake-poetry-group", "zzfake-setupcfg",
                "zzfake-setupcfg-extra", "zzfake-pipfile", "zzfake-pipfile-dev", "zzfake-conda", "zzfake-envpip"}
    check("R7 every dependency file format of the project is read", expected <= set(declared),
          sorted(expected - set(declared)))
    check("R8 python, tool flags, URLs, editable paths and other sections are no dependency",
          not ({"python", "pip", "zzfake-not-a-dep", "git", "e"} & set(declared)), sorted(declared))
    check("R9 R-B R-C documentation, nested sub-projects and fixtures are not the project's declarations",
          not ({"zzfake-docs-only", "zzfake-subproject", "zzfake-fixture"} & set(declared)), sorted(declared))
    check("R10 R-K an include outside the repository is not followed", "zzfake-outside" not in declared)
    check("R25 GPT-008 constraints (-c, constraints.txt) only limit versions: no declaration",
          "zzfake-constrained" not in declared, sorted(declared))
    check("R26 GPT-008 a requirement whose marker is false here, or names an extra, is no declaration",
          not ({"zzfake-old-python", "zzfake-extra-only"} & set(declared)), sorted(declared))
    check("R27 pip's per requirement options are dropped; a malformed requirement is not counted",
          "zzfake-hashed" in declared and "zzfake" not in declared, sorted(declared))
    check("R11 the declaring file is named", declared.get("zzfake-only-by-include", ("", ""))[1] == "deps/base-list.txt"
          and declared.get("zzfake-req", ("", ""))[0] == "Zzfake-Req", declared.get("zzfake-only-by-include"))

    broken = tmp / "broken"
    write(broken, "setup.cfg", "[options]\ninstall_requires =\n    zzfake-latin\n# caf\xe9\n", encoding="latin-1")
    write(broken, "pyproject.toml", 'project = "not a table"\ndependency-groups = ["x"]\n[tool]\npoetry = 3\n')
    write(broken, "Pipfile", "[packages\n")
    write(broken, "requirements.txt", "zzfake-ok\n")
    try:
        found = g.declared_distributions(broken)
        check("R12 R-K malformed and mis-encoded files never break reading; good ones still count",
              "zzfake-ok" in found, sorted(found))
    except Exception as exc:  # noqa: BLE001 - the check is that nothing escapes
        check("R12 R-K malformed and mis-encoded files never break reading; good ones still count", False, repr(exc))
    original = g._read_pipfile

    def explode(*_args):
        raise RuntimeError("a reader defect")
    g._read_pipfile = explode
    try:
        found = g.declared_distributions(broken)
        check("R24 a reader that raises (any defect) loses only its own file", "zzfake-ok" in found, sorted(found))
    except Exception as exc:  # noqa: BLE001 - the check is that nothing escapes
        check("R24 a reader that raises (any defect) loses only its own file", False, repr(exc))
    finally:
        g._read_pipfile = original

    own = tmp / "own"
    write(own, "app/__init__.py", "")
    write(own, "src/lib_pkg/__init__.py", "")
    write(own, "tool.py", "")
    write(own, "tests/zzhelpers.py", "")
    names = g.own_names(own, (), own / "tests")
    check("R13 own code: root and src/ packages and modules, and modules next to the test",
          {"app", "lib_pkg", "tool", "zzhelpers"} <= names, sorted(names))

    decl = {"zzfake-alpha": ("ZzFake-Alpha", "requirements.txt"), "beautifulsoup4": ("beautifulsoup4", "r.txt"),
            "app": ("app", "r.txt"), "pluggy": ("pluggy", "r.txt"), "zzhelpers": ("zzhelpers", "r.txt")}
    gap = g.classify(collect_error("zzfake_alpha.sub"), own, decl, {"app"})
    check("R14 a declared dependency that is not installed is a gap, by its top level name",
          gap is not None and gap.distribution == "ZzFake-Alpha" and gap.source == "requirements.txt"
          and "not run: needs ZzFake-Alpha" in gap.reason(), gap)
    check("R15 an undeclared missing module is a failure",
          g.classify(collect_error("zzfake_omega"), own, decl, set()) is None)
    check("R16 the project's own code is a failure even when a distribution has its name",
          g.classify(collect_error("app.removed"), own, decl, {"app"}) is None)
    check("R17 R-C a local module next to the test is own code",
          g.classify(collect_error("zzhelpers"), own, decl, {"zzhelpers"}) is None)
    check("R18 no guess across names: bs4 is not beautifulsoup4",
          g.classify(collect_error("bs4"), own, decl, set()) is None)
    check("R19 R-A a missing submodule of an installed package is a failure (pluggy is installed)",
          g.classify(collect_error("pluggy._removed_api"), own, decl, set()) is None)
    check("R22 a missing submodule of an importable module is a failure even when its name is declared and no such "
          "distribution is installed (json is the standard library)",
          g.classify(collect_error("json._removed"), own, {"json": ("json", "r.txt")}, set()) is None)
    check("R23 a declared distribution that is installed is never a gap, even when the module name is not importable "
          "(Pluggy: pluggy is installed)", g.classify(collect_error("Pluggy"), own, decl, set()) is None)
    near = {"zzfake-alpha-extra": ("zzfake-alpha-extra", "r.txt"), "zz": ("zz", "r.txt")}
    check("R20 a name is matched whole, never as part of another declared name",
          g.classify(collect_error("zzfake_alpha"), own, near, set()) is None)
    check("R21 a missing module says how to resolve it, and an installed package's missing submodule says so",
          "declare it" in (g.unresolved_hint(collect_error("zzfake_omega")) or "")
          and "although pluggy is installed" in (g.unresolved_hint(collect_error("pluggy._gone")) or "")
          and g.unresolved_hint(ImportError("x")) is None)


# ---------------------------------------------------------------- the plugin end to end

def _repo(tmp: Path, with_rule: bool = True) -> Path:
    repo = tmp
    (repo / ".git").mkdir(parents=True)
    ci = repo / ".earned-green" / "ci"
    ci.mkdir(parents=True)
    (ci / "eg_known_failures.py").write_bytes((CI / "eg_known_failures.py").read_bytes())
    if with_rule:
        (ci / "eg_environment_gaps.py").write_bytes((CI / "eg_environment_gaps.py").read_bytes())
    write(repo, "requirements.txt", "zzfake-declared==1.0\npluggy>=1\n")
    write(repo, "app/__init__.py", "def present():\n    return 1\n")
    write(repo, "app/uses_declared.py", "import zzfake_declared\n")
    write(repo, "tests/test_declared.py", "from app import uses_declared\n\ndef test_a():\n    assert True\n")
    write(repo, "tests/test_ok.py", "def test_ok():\n    assert True\n")
    return repo


def _pytest(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    # Keep any PYTHONPATH the runner set (run_all's sandbox hides the user site and passes it there).
    path = [str(repo / ".earned-green" / "ci"), str(repo), *filter(None, [ENV.get("PYTHONPATH", "")])]
    full = dict(ENV, PYTHONPATH=os.pathsep.join(path), **env)
    return subprocess.run([PY, "-B", "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "-p", "eg_known_failures",
                           *args], cwd=repo, env=full, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=180, stdin=subprocess.DEVNULL)


def test_plugin(tmp: Path) -> None:
    repo = _repo(tmp / "gap")
    out = _pytest(repo, "--junitxml=report.xml")
    text = out.stdout + out.stderr
    check("P1 a declared dependency missing here: the file is not run, the rest runs, the run passes",
          out.returncode == 0 and "1 passed" in text and "1 skipped" in text, text[-1500:])
    check("P2 the summary names the file, the dependency and the declaring file",
          "tests/test_declared.py" in text and "not run: needs zzfake-declared (declared in requirements.txt)" in text,
          text[-1500:])
    junit = (repo / "report.xml").read_text(encoding="utf-8") if (repo / "report.xml").exists() else ""
    check("P3 junit records it as skipped, not as an error", 'errors="0"' in junit and "not run: needs" in junit,
          junit[:800])

    failing = (
        ("undeclared", "import zzfake_undeclared\n", "an undeclared missing module"),
        ("own", "from app import removed_function\n", "the project's own code no longer importable"),
        ("ownmodule", "import app.removed_module\n", "a removed module of the project"),
        ("syntax", "def broken(:\n", "a syntax error"),
        ("raises", "raise RuntimeError('import time failure')\n", "an exception at import"),
        ("submodule", "from pluggy._removed_api import thing\n", "R-A a submodule missing from an installed package"),
        ("wrapped", "class Abort(Exception):\n    pass\ntry:\n    import zzfake_declared\nexcept ImportError as e:\n"
                    "    raise Abort('config is wrong') from e\n", "R-H an import error wrapped in another exception"),
        ("quoting", "try:\n    import zzfake_declared\nexcept ImportError as e:\n"
                    "    raise RuntimeError(f'loader broke ({type(e).__name__}: {e})')\n",
         "R-H2 an error whose message quotes the missing module"),
        ("helper", "import zzhelpers_gone\n", "R-C a deleted local helper declared only by a sub-project"),
    )
    for name, body, why in failing:
        case = _repo(tmp / name)
        if name == "helper":
            write(case, "tools/scraper/requirements.txt", "zzhelpers-gone\n")
        write(case, f"tests/test_{name}.py", body + "\ndef test_x():\n    assert True\n")
        result = _pytest(case)
        check(f"P4 {why} still fails the run", result.returncode not in (0, 5),
              (result.stdout + result.stderr)[-800:])
    hint = _repo(tmp / "hint")
    write(hint, "tests/test_hint.py", "import zzfake_undeclared\n")
    hint_out = _pytest(hint)
    check("P5 an undeclared missing module says how to resolve it",
          "zzfake_undeclared is missing" in hint_out.stdout + hint_out.stderr, hint_out.stdout[-800:])

    off = _pytest(_repo(tmp / "off"), EG_ENVIRONMENT_GAPS="off")
    check("P6 EG_ENVIRONMENT_GAPS=off keeps the collection error", off.returncode != 0, (off.stdout + off.stderr)[-600:])
    bare = _pytest(_repo(tmp / "bare", with_rule=False))
    check("P7 without eg_environment_gaps.py the plugin behaves as before", bare.returncode != 0,
          (bare.stdout + bare.stderr)[-600:])

    listed = _repo(tmp / "listed")
    write(listed, "tests/test_known.py", "def test_known():\n    assert False\n")
    write(listed, ".earned-green/known-failing-tests.txt",
          "tests/test_known.py::test_known | F-1 | Owner | fails on master\n")
    both = _pytest(listed)
    check("P8 known failing tests work as before next to a gap",
          both.returncode == 0 and "1 xfailed" in both.stdout and "1 skipped" in both.stdout, both.stdout[-800:])

    malformed = _repo(tmp / "malformed")
    # (a latin-1 setup.cfg at the root stops pytest itself before any plugin runs; R12 covers our reader with one)
    write(malformed, "pyproject.toml", 'project = "not a table"\ndependency-groups = ["x"]\n')
    write(malformed, "Pipfile", "[packages\n")
    write(malformed, "environment.yml", "dependencies: 7\n")
    clean = _pytest(malformed)
    check("P9 R-K malformed and mis-encoded dependency files never crash a run, and the gap still works",
          clean.returncode == 0 and "INTERNALERROR" not in clean.stdout + clean.stderr and "1 skipped" in clean.stdout,
          (clean.stdout + clean.stderr)[-800:])


# ---------------------------------------------------------------- coverage lost against the base (real git history)

def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], capture_output=True,
                          text=True, check=True, stdin=subprocess.DEVNULL).stdout.strip()


def _history(tmp: Path, base_files: dict[str, str], head_files: dict[str, str | None]) -> tuple[Path, str]:
    """A repository with a base commit and a head commit on top; None in head_files deletes the file."""
    repo = _repo(tmp)
    (repo / ".git").rmdir()
    write(repo, "tests/test_prev.py", "def test_prev():\n    assert True\n")
    for rel, text in base_files.items():
        write(repo, rel, text)
    _git(repo, "init", "-q")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "base")
    base = _git(repo, "rev-parse", "HEAD")
    for rel, text in head_files.items():
        if text is None:
            _git(repo, "rm", "-q", rel)
        else:
            write(repo, rel, text)
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "head")
    return repo, base


def test_lost(tmp: Path) -> None:
    regress = "import zzfake_declared\n\ndef test_prev():\n    assert False\n"

    repo, base = _history(tmp / "l1", {}, {"tests/test_prev.py": regress})
    out = _pytest(repo, EG_BASE=base)
    text = out.stdout + out.stderr
    check("L1 GPT-008 a file that ran on the base and is not run now fails the run, by its path",
          out.returncode != 0 and "tests/test_prev.py: coverage lost" in text and "on the base" in text, text[-1200:])

    repo, base = _history(tmp / "l2", {}, {"tests/test_new.py": "import zzfake_declared\n"})
    out = _pytest(repo, EG_BASE=base)
    check("L2 a not run file the change adds lost nothing: the run passes", out.returncode == 0
          and "coverage lost" not in out.stdout, (out.stdout + out.stderr)[-1200:])

    repo, base = _history(tmp / "l3", {}, {"tests/test_ok.py": "def test_ok():\n    assert 1\n"})
    out = _pytest(repo, EG_BASE=base)
    check("L3 a file that was not run on the base either (test_declared.py) lost nothing", out.returncode == 0
          and "1 skipped" in out.stdout, (out.stdout + out.stderr)[-1200:])

    # A rename git recognises (a delete and an unrelated add is the test integrity check's: a removed test, G2).
    long_test = "".join(f"def test_prev_{n}():\n    assert {n} == {n}\n\n" for n in range(12))
    repo, base = _history(tmp / "l4", {"tests/test_prev.py": long_test},
                          {"tests/test_prev.py": None, "tests/test_moved.py": "import zzfake_declared\n" + long_test})
    out = _pytest(repo, EG_BASE=base)
    check("L4 a rename does not hide a lost file", out.returncode != 0
          and "tests/test_moved.py: coverage lost" in out.stdout, (out.stdout + out.stderr)[-1200:])

    repo, base = _history(tmp / "l5", {}, {"tests/test_prev.py": regress})
    out = _pytest(repo)
    check("L5 without a base (a local run) not run files are reported, not compared",
          out.returncode == 0 and "not compared with a base commit" in out.stdout, (out.stdout + out.stderr)[-1200:])

    repo, base = _history(tmp / "l6", {"pytest.ini": "[pytest]\naddopts = --zz-no-such-option\n"},
                          {"pytest.ini": "[pytest]\n", "tests/test_prev.py": regress})
    out = _pytest(repo, EG_BASE=base)
    check("L6 a base that cannot be checked counts as lost, with the reason", out.returncode != 0
          and "could not be compared" in out.stdout, (out.stdout + out.stderr)[-1200:])

    repo, base = _history(tmp / "l7", {}, {"tests/test_prev.py": regress})
    event = tmp / "l7-event.json"
    event.write_text('{"before": "%s"}' % base, encoding="utf-8")
    out = _pytest(repo, GITHUB_EVENT_NAME="push", GITHUB_EVENT_PATH=str(event))
    check("L7 under GitHub Actions the base comes from the event (a push's before)", out.returncode != 0
          and "tests/test_prev.py: coverage lost" in out.stdout, (out.stdout + out.stderr)[-1200:])
    # Its only test is check_c: collected only under the head's -o python_functions (a named file ignores
    # python_files, so that option would prove nothing).
    repo, base = _history(tmp / "l9", {"tests/test_custom.py": "def check_c():\n    assert True\n"},
                          {"tests/test_custom.py": "import zzfake_declared\n\ndef check_c():\n    assert True\n"})
    out = _pytest(repo, "-o", "python_functions=check_* test_*", EG_BASE=base)
    check("L9 the base is collected with the head run's own options (python_functions given on the command line)",
          out.returncode != 0 and "tests/test_custom.py: coverage lost" in out.stdout, (out.stdout + out.stderr)[-1200:])
    # GPT-009: a base that was given but is not in the clone is never treated as no base.
    repo, base = _history(tmp / "l10", {}, {"tests/test_prev.py": regress})
    out = _pytest(repo, EG_BASE="1" * 40)
    check("L10 GPT-009 a given base that is not in the clone fails, it is never 'no base'", out.returncode != 0
          and "is not a commit in this clone" in out.stdout, (out.stdout + out.stderr)[-1200:])
    event = tmp / "l10-event.json"
    event.write_text("{not json", encoding="utf-8")
    out = _pytest(repo, GITHUB_EVENT_NAME="push", GITHUB_EVENT_PATH=str(event))
    check("L10b an unreadable GitHub event file fails the same way", out.returncode != 0
          and "could not be compared" in out.stdout, (out.stdout + out.stderr)[-1200:])

    # GPT-009: a base whose collection stops early leaves files out of its report: they are not proven, so lost.
    stop = ("import pytest\n\ndef pytest_collectreport(report):\n    if 'test_declared' in report.nodeid:\n"
            "        pytest.exit('base collection interrupted', returncode=2)\n")
    repo, base = _history(tmp / "l11", {"conftest.py": stop}, {"conftest.py": "", "tests/test_prev.py": regress})
    out = _pytest(repo, EG_BASE=base)
    check("L11 GPT-009 a file the base collection did not reach counts as lost", out.returncode != 0
          and "did not reach it" in out.stdout, (out.stdout + out.stderr)[-1200:])

    # GPT-009: the base is written from raw objects, so the repository's checkout filters never run.
    repo, base = _history(tmp / "l12", {".gitattributes": "*.py filter=probe\n"}, {"tests/test_prev.py": regress})
    marker = tmp / "l12-smudge-ran.txt"
    script = tmp / "l12-smudge.py"
    script.write_text("import sys, pathlib\npathlib.Path(sys.argv[1]).write_text('ran')\n"
                      "sys.stdout.buffer.write(sys.stdin.buffer.read())\n", encoding="utf-8")
    _git(repo, "config", "filter.probe.smudge", f'"{PY}" "{script.as_posix()}" "{marker.as_posix()}"')
    _git(repo, "config", "filter.probe.clean", "cat")
    out = _pytest(repo, EG_BASE=base)
    check("L12 GPT-009 no checkout filter of the repository runs during the base check", not marker.exists()
          and "tests/test_prev.py: coverage lost" in out.stdout, (out.stdout + out.stderr)[-1200:])

    # GPT-009: a base collection that imports the head's code (an editable install) proves nothing about the base.
    leak = "import os, sys\nsys.path.insert(0, os.environ.get('EG_GAPS_HEAD', '.'))\nimport app\n"
    repo, base = _history(tmp / "l13", {"tests/conftest.py": leak}, {"tests/test_prev.py": regress})
    out = _pytest(repo, EG_BASE=base)
    check("L13 GPT-009 a base collection that imported head code is unchecked, so lost", out.returncode != 0
          and "imported code from the head checkout" in out.stdout, (out.stdout + out.stderr)[-1200:])

    status = _git(repo, "status", "--porcelain")
    worktrees = _git(repo, "worktree", "list")
    check("L8 the base check leaves the repository untouched (index, worktrees)",
          status == "" and len(worktrees.splitlines()) == 1, status + worktrees)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-gaps-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for name, fn in (("rule", test_rule), ("plugin", test_plugin), ("lost", test_lost)):
            folder = tmp / name
            folder.mkdir()
            try:
                fn(folder)
            except Exception as exc:  # a crash in one area is a failure, not a silent stop
                check(f"{name} area ran without crashing", False, repr(exc))
    for row in FAIL:
        print("FAIL " + row)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
