#!/usr/bin/env python3
"""Tests for change based test selection (awbp/test_select.py) and the known failing tests plugin under selection.

    python -B awbp/tests/test_test_select.py

Every scenario builds a small git repository in a temporary folder (a base commit, then a change commit), runs the
selector on it as the shared CI workflow does and checks what it wrote: ALL, NONE or the list of test files. Then
each rule is proved by putting its bug back into a copy of the selector outside this checkout (bug-backs): the
named scenario must turn red, so a rule that always passes cannot hide here. No network, no paid calls.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
SELECTOR = AWBP / "test_select.py"
PLUGIN = AWBP / "templates" / "ci" / "eg_known_failures.py"
PY = sys.executable

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
_DROP = {"CI", "GITHUB_ACTIONS", "EG_KNOWN_FAILURES", "EG_TEST_SELECTION", "PYTEST_ADDOPTS", "GIT_DIR",
         "GIT_WORK_TREE", "GIT_INDEX_FILE"}
ENV = {k: v for k, v in os.environ.items() if k not in _DROP}
ENV.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def run(cmd: list[str], cwd: Path, env: dict | None = None, timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env or ENV, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout, stdin=subprocess.DEVNULL)


def git(repo: Path, *args: str) -> str:
    out = run(["git", "-c", "user.name=eg-test", "-c", "user.email=eg-test@example.invalid",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=repo)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr}")
    return out.stdout.strip()


def write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def mutate(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"mutation anchor not found in {path.name}: {old[:70]!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


# ------------------------------------------------------------------ the fixture project

BASE = {
    "pytest.ini": "[pytest]\ntestpaths = tests\n",
    "README.md": "# fixture\n",
    "docs/guide.md": "guide\n",
    "app/__init__.py": "",
    "app/a.py": "def func():\n    return 1\n",
    "app/b.py": "B = 2\n",
    "app/c.py": "from app import d\n\nC = d.VALUE\n",
    "app/d.py": "VALUE = 1\n",
    "app/e.py": "from .d import VALUE\n",
    "app/pkg/__init__.py": "from .inner import thing\n",
    "app/pkg/inner.py": "thing = 1\n",
    "app/orphan.py": "X = 1\n",
    "app/loader.py": "def load(name):\n    return __import__(name)\n",
    "app/script.py": "print('hello')\n",
    "tests/test_a.py": "from app.a import func\n\n\ndef test_a():\n    assert func() == 1\n",
    "tests/test_b.py": "import app.b\n\n\ndef test_b():\n    assert app.b.B == 2\n",
    "tests/test_c.py": "from app.c import C\n\n\ndef test_c():\n    assert C == 1\n",
    "tests/test_e.py": "from app import e\n\n\ndef test_e():\n    assert e.VALUE == 1\n",
    "tests/test_pkg.py": "from app.pkg import thing\n\n\ndef test_pkg():\n    assert thing == 1\n",
    "tests/test_patch.py": ("from unittest import mock\n\n\ndef test_patch():\n"
                            "    with mock.patch(\"app.a.func\", return_value=3):\n        pass\n"),
    "tests/test_script.py": ("import subprocess, sys\nfrom pathlib import Path\n\n\ndef test_script():\n"
                             "    subprocess.run([sys.executable, str(Path('app') / 'script.py')])\n"),
    "tests/test_loader.py": "from app.loader import load\n\n\ndef test_loader():\n    assert load('os')\n",
    "tests/test_plain.py": "def test_plain():\n    assert True\n",
    "scripts/test_outside.py": "from app.a import func\n\n\ndef test_outside():\n    assert func()\n",
}
ALWAYS = {"tests/test_loader.py"}          # app.loader imports by a computed name: always selected
TOTAL_TESTS = 9                            # test files under testpaths = tests


class Result:
    def __init__(self, out: subprocess.CompletedProcess, lines: list[str]):
        self.code, self.stdout, self.stderr, self.lines = out.returncode, out.stdout, out.stderr, lines

    @property
    def verdict(self) -> str:
        if self.lines in (["ALL"], ["NONE"], ["NOTESTS"]):
            return self.lines[0]
        return "LIST"

    @property
    def files(self) -> set[str]:
        return set(self.lines) if self.verdict == "LIST" else set()

    def __repr__(self) -> str:
        return f"exit {self.code}, out {self.lines!r}, reason {self.stdout.strip()[:400]!r} {self.stderr[-400:]!r}"


def project(tmp: Path, name: str, extra: dict | None = None, drop: tuple = (), sub: str = "") -> tuple[Path, str]:
    """A git repository holding BASE (under `sub` when given) plus `extra` at the repository top, committed;
    returns (repository, base sha)."""
    repo = tmp / name
    repo.mkdir(parents=True)
    for rel, text in BASE.items():
        if rel not in drop:
            write(repo, f"{sub}/{rel}" if sub else rel, text)
    for rel, text in (extra or {}).items():
        write(repo, rel, text)
    git(repo, "init", "-q", "-b", "main")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    return repo, git(repo, "rev-parse", "HEAD")


def commit(repo: Path, changes: dict | None = None, remove: tuple = (), moves: tuple = ()) -> None:
    for old, new in moves:
        (repo / new).parent.mkdir(parents=True, exist_ok=True)
        git(repo, "mv", old, new)
    for rel in remove:
        git(repo, "rm", "-q", rel)
    for rel, text in (changes or {}).items():
        write(repo, rel, text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")


def select(selector: Path, repo: Path, base: str, *extra: str, root: Path | None = None) -> Result:
    out_file = repo.parent / f"{repo.name}.selection.txt"
    if out_file.exists():
        out_file.unlink()
    out = run([PY, "-B", str(selector), "--base", base, "--root", str(root or repo), "--out", str(out_file), *extra],
              cwd=repo.parent)
    lines = out_file.read_text(encoding="utf-8").splitlines() if out_file.is_file() else []
    return Result(out, lines)


def _one_change(tmp: Path, selector: Path, name: str, changes: dict, extra: dict | None = None,
                *args: str) -> Result:
    repo, base = project(tmp, name, extra)
    commit(repo, changes)
    return select(selector, repo, base, *args)


# ------------------------------------------------------------------ scenarios

def s_no_base(tmp, sel):
    repo, base = project(tmp, "no_base")
    commit(repo, {"app/a.py": "def func():\n    return 1  # x\n"})
    r = select(sel, repo, "")
    return r.verdict == "ALL" and r.code == 0 and "no base" in r.stdout.lower(), r


def s_base_not_commit(tmp, sel):
    repo, base = project(tmp, "bad_base")
    commit(repo, {"app/a.py": "def func():\n    return 1  # x\n"})
    r = select(sel, repo, "0" * 40)
    return r.verdict == "ALL" and r.code == 0 and "not a commit" in r.stdout, r


def s_default_branch_push(tmp, sel):
    r = _one_change(tmp, sel, "push_main", {"app/b.py": "B = 2  # x\n"}, None, "--event", "push",
                    "--default-branch-push")
    return r.verdict == "LIST" and r.files == {"tests/test_b.py"} | ALWAYS, r


def s_unknown_event(tmp, sel):
    r = _one_change(tmp, sel, "schedule", {"app/b.py": "B = 2  # x\n"}, None, "--event", "schedule")
    return r.verdict == "ALL" and "schedule" in r.stdout, r


CONFIG = "a configuration or CI file"
UNMAPPED = "cannot map"
CONFIG_CHANGES = {
    "conftest": ("tests/conftest.py", "import pytest\n", CONFIG),
    "pytest.ini": ("pytest.ini", "[pytest]\ntestpaths = tests\naddopts = -q\n", CONFIG),
    "pyproject.toml": ("pyproject.toml", "[project]\nname = 'x'\n", CONFIG),
    "setup.cfg": ("setup.cfg", "[metadata]\nname = x\n", CONFIG),
    "tox.ini": ("tox.ini", "[tox]\n", CONFIG),
    "requirements-dev.txt": ("requirements-dev.txt", "pytest\n", CONFIG),
    "uv.lock": ("uv.lock", "version = 1\n", CONFIG),
    "poetry.lock": ("poetry.lock", "# lock\n", CONFIG),
    "Pipfile.lock": ("Pipfile.lock", "{}\n", CONFIG),
    "a lockfile": ("yarn.lock", "# yarn\n", CONFIG),
    ".github": (".github/workflows/ci.yml", "on: push\n", CONFIG),
    ".earned-green": (".earned-green/known-failing-tests.txt", "# none\n", CONFIG),
    "tests __init__.py": ("tests/__init__.py", "", CONFIG),
    "test data": ("tests/data/input.json", "{}\n", UNMAPPED),
    "a markdown file under tests": ("tests/fixtures/expected.md", "x\n", UNMAPPED),
    "an image inside the package": ("app/templates/logo.svg", "<svg/>\n", UNMAPPED),
    "a package template": ("app/templates/page.html", "<p>x</p>\n", UNMAPPED),
    "an unmapped file": ("Dockerfile", "FROM python\n", UNMAPPED),
}


def _config_scenario(label):
    rel, text, words = CONFIG_CHANGES[label]

    def scenario(tmp, sel):
        r = _one_change(tmp, sel, "cfg_" + re.sub(r"\W+", "_", label),
                        {rel: text, "app/a.py": "def func():\n    return 1  # x\n"})
        return r.verdict == "ALL" and rel in r.stdout and words in r.stdout, r
    return scenario


def s_many_files(tmp, sel):
    changes = {f"app/gen/m{i}.py": f"X = {i}\n" for i in range(201)}
    changes["app/gen/__init__.py"] = ""
    r = _one_change(tmp, sel, "many", changes)
    return r.verdict == "ALL" and "202 Python files" in r.stdout and "200" in r.stdout, r


def s_node_project(tmp, sel):
    r = _one_change(tmp, sel, "node", {"app/b.py": "B = 2  # x\n"}, {"package.json": '{"name": "x"}\n'})
    return r.verdict == "ALL" and "Node" in r.stdout, r


def s_docs_only(tmp, sel):
    r = _one_change(tmp, sel, "docs", {"README.md": "# changed\n", "docs/guide.md": "more\n",
                                       "docs/diagram.txt": "x\n", "logo.png": "png\n", "CHANGES.rst": "x\n"})
    return r.verdict == "NONE" and r.code == 0 and "only documentation" in r.stdout, r


def s_direct_import(tmp, sel):
    r = _one_change(tmp, sel, "direct", {"app/b.py": "B = 2  # x\n"})
    return r.verdict == "LIST" and r.files == {"tests/test_b.py"} | ALWAYS, r


def s_transitive(tmp, sel):
    r = _one_change(tmp, sel, "transitive", {"app/d.py": "VALUE = 1  # x\n"})
    # test_c -> app.c -> (from app import d) app.d; test_e -> app.e -> (from .d import VALUE) app.d
    return r.files == {"tests/test_c.py", "tests/test_e.py"} | ALWAYS, r


def s_reexport(tmp, sel):
    r = _one_change(tmp, sel, "reexport", {"app/pkg/inner.py": "thing = 1  # x\n"})
    return r.files == {"tests/test_pkg.py"} | ALWAYS, r


def s_string_targets(tmp, sel):
    r = _one_change(tmp, sel, "strings", {"app/a.py": "def func():\n    return 1  # x\n",
                                          "app/script.py": "print('hi')\n"})
    return r.files == {"tests/test_a.py", "tests/test_patch.py", "tests/test_script.py"} | ALWAYS, r


def s_testpaths(tmp, sel):
    r = _one_change(tmp, sel, "testpaths", {"app/a.py": "def func():\n    return 1  # x\n"})
    return r.verdict == "LIST" and "scripts/test_outside.py" not in r.files and "tests/test_a.py" in r.files, r


def s_changed_test_only(tmp, sel):
    r = _one_change(tmp, sel, "test_only", {"tests/test_plain.py": "def test_plain():\n    assert 1\n"})
    return r.files == {"tests/test_plain.py"} | ALWAYS, r


def s_reason_counts(tmp, sel):
    r = _one_change(tmp, sel, "reason", {"app/b.py": "B = 2  # x\n"})
    return r.verdict == "LIST" and f"2 of {TOTAL_TESTS} test files" in r.stdout, r


def s_code_string(tmp, sel):
    extra = {"tests/test_child.py": ("import subprocess, sys\nCODE = \"\"\"\n    from app import orphan as o\n"
                                     "    print(o.X)\n\"\"\"\n\n\ndef test_child():\n"
                                     "    subprocess.run([sys.executable, '-c', CODE])\n")}
    repo, base = project(tmp, "code_string", extra)
    commit(repo, {"app/orphan.py": "X = 1  # x\n"})
    r = select(sel, repo, base)
    return r.files == {"tests/test_child.py"} | ALWAYS, r


def s_dynamic_test(tmp, sel):
    extra = {"tests/test_dyn.py": ("import importlib\nNAME = 'app.' + 'b'\n\n\ndef test_dyn():\n"
                                   "    importlib.import_module(NAME)\n")}
    repo, base = project(tmp, "dyn_test", extra)
    commit(repo, {"app/a.py": "def func():\n    return 1  # x\n"})
    r = select(sel, repo, base)
    return "tests/test_dyn.py" in r.files and "tests/test_b.py" not in r.files, r


def s_dynamic_module(tmp, sel):
    r = _one_change(tmp, sel, "dyn_mod", {"app/a.py": "def func():\n    return 1  # x\n"})
    return "tests/test_loader.py" in r.files, r


def s_static_import_module(tmp, sel):
    extra = {"tests/test_named.py": ("import importlib\n\n\ndef test_named():\n"
                                     "    importlib.import_module('app.orphan')\n")}
    repo, base = project(tmp, "named", extra)
    commit(repo, {"app/orphan.py": "X = 1  # x\n"})
    r = select(sel, repo, base)
    return r.files == {"tests/test_named.py"} | ALWAYS, r


def s_deleted_module(tmp, sel):
    repo, base = project(tmp, "deleted")
    commit(repo, remove=("app/b.py",))
    r = select(sel, repo, base)
    return r.files == {"tests/test_b.py"} | ALWAYS, r


def s_renamed_module(tmp, sel):
    repo, base = project(tmp, "renamed")
    commit(repo, moves=(("app/a.py", "app/a_new.py"),))
    r = select(sel, repo, base)
    return "tests/test_a.py" in r.files and "tests/test_patch.py" in r.files, r


def s_renamed_test(tmp, sel):
    repo, base = project(tmp, "renamed_test")
    commit(repo, moves=(("tests/test_b.py", "tests/test_b_moved.py"),))
    r = select(sel, repo, base)
    return r.files == {"tests/test_b_moved.py"} | ALWAYS, r


def s_unimported_module(tmp, sel):
    r = _one_change(tmp, sel, "orphan", {"app/orphan.py": "X = 1  # x\n"})
    return r.verdict == "ALL" and "no test" in r.stdout, r


def s_deleted_test_only(tmp, sel):
    repo, base = project(tmp, "deleted_test")
    commit(repo, remove=("tests/test_plain.py",))
    r = select(sel, repo, base)
    return r.verdict == "ALL", r


def s_conftest_import(tmp, sel):
    extra = {"tests/sub/conftest.py": "import app.d\n", "tests/sub/test_sub.py": "def test_sub():\n    pass\n"}
    repo, base = project(tmp, "conftest_import", extra)
    commit(repo, {"app/d.py": "VALUE = 1  # x\n"})
    r = select(sel, repo, base)
    # tests/sub/conftest.py applies to tests/sub only
    return r.files == {"tests/sub/test_sub.py", "tests/test_c.py", "tests/test_e.py"} | ALWAYS, r


def s_everything_selected(tmp, sel):
    repo, base = project(tmp, "everything", {"tests/conftest.py": "import app.b\n"})
    commit(repo, {"app/b.py": "B = 2  # x\n"})
    r = select(sel, repo, base)
    return r.verdict == "ALL" and f"every one of the {TOTAL_TESTS} test files" in r.stdout, r


def s_config_above_project_dir(tmp, sel):
    repo, base = project(tmp, "config_above", {"pytest.ini": "[pytest]\ntestpaths = backend/tests\n"},
                         drop=("pytest.ini",), sub="backend")
    commit(repo, {"backend/app/b.py": "B = 2  # x\n"})
    r = select(sel, repo, base, root=repo / "backend")
    return r.verdict == "ALL" and "above the project dir" in r.stdout, r


def s_src_layout(tmp, sel):
    extra = {"src/lib/__init__.py": "", "src/lib/core.py": "from lib import helpers\n",
             "src/lib/helpers.py": "H = 1\n", "tests/test_lib.py": "import lib.core\n\n\ndef test_lib():\n    pass\n"}
    repo, base = project(tmp, "src_layout", extra)
    commit(repo, {"src/lib/helpers.py": "H = 1  # x\n"})
    r = select(sel, repo, base)
    return r.files == {"tests/test_lib.py"} | ALWAYS, r


def s_project_dir(tmp, sel):
    repo, base = project(tmp, "monorepo", {"frontend/app.js": "x\n", "README.md": "top\n"}, sub="backend")
    commit(repo, {"backend/app/b.py": "B = 2  # x\n", "README.md": "top changed\n"})
    r = select(sel, repo, base, root=repo / "backend")
    return r.files == {"tests/test_b.py"} | ALWAYS, r


def s_project_dir_outside(tmp, sel):
    repo, base = project(tmp, "monorepo_out", {"frontend/app.js": "x\n"}, sub="backend")
    commit(repo, {"backend/app/b.py": "B = 2  # x\n", "frontend/app.js": "y\n"})
    r = select(sel, repo, base, root=repo / "backend")
    return r.verdict == "ALL" and "frontend/app.js" in r.stdout, r


def s_doctest_modules(tmp, sel):
    repo, base = project(tmp, "doctest", {"pytest.ini": "[pytest]\ntestpaths = tests\naddopts = --doctest-modules\n"})
    commit(repo, {"app/b.py": "B = 2  # x\n"})
    r = select(sel, repo, base)
    return r.verdict == "ALL" and "doctest" in r.stdout, r


def s_syntax_error_test(tmp, sel):
    repo, base = project(tmp, "syntax", {"tests/test_broken.py": "def test_x(:\n    pass\n"})
    commit(repo, {"app/b.py": "B = 2  # x\n"})
    r = select(sel, repo, base)
    return "tests/test_broken.py" in r.files, r


def s_internal_error(tmp, sel):
    repo, base = project(tmp, "internal")
    commit(repo, {"app/b.py": "B = 2  # x\n"})
    out_dir = tmp / "out_is_a_folder"
    out_dir.mkdir()
    out = run([PY, "-B", str(sel), "--base", base, "--root", str(repo), "--out", str(out_dir)], cwd=tmp)
    return out.returncode == 3 and "internal error" in (out.stdout + out.stderr).lower(), out.stdout + out.stderr


def s_docs_conf_py(tmp, sel):
    r = _one_change(tmp, sel, "docs_conf", {"docs/conf.py": "project = 'x'\n"})
    return r.verdict == "ALL", r


def s_docs_code_outside(tmp, sel):
    repo, base = project(tmp, "docs_out", {"docs/conf.py": "x = 1\n"}, sub="backend")
    commit(repo, {"docs/conf.py": "x = 2\n"})
    r = select(sel, repo, base, root=repo / "backend")
    return r.verdict == "ALL", r


def s_nested_markdown(tmp, sel):
    # A prompt or template the code reads by name: nothing below the top of the folder counts as docs (R-0710-03).
    r = _one_change(tmp, sel, "nested_md", {"prompts/system.md": "be brief\n"})
    return r.verdict == "ALL", r


def s_rename_code_to_docs(tmp, sel):
    # A rename lists both sides: the module that is gone is not documentation (R-0710-01).
    repo, base = project(tmp, "rename_docs")
    commit(repo, moves=(("app/b.py", "docs/b.md"),))
    first = select(sel, repo, base)
    repo2, base2 = project(tmp, "rename_md")
    commit(repo2, moves=(("app/orphan.py", "app/orphan.md"),))
    second = select(sel, repo2, base2)
    return first.verdict != "NONE" and second.verdict == "ALL", (first, second)


def s_node_docs_only(tmp, sel):
    # The docs only decision holds for a Node project too (the workflow's fast path reads it).
    r = _one_change(tmp, sel, "node_docs", {"README.md": "# node\n"}, {"package.json": '{"name": "x"}\n'})
    return r.verdict == "NONE", r


def s_empty_change(tmp, sel):
    repo, base = project(tmp, "empty")
    git(repo, "commit", "-q", "--allow-empty", "-m", "nothing")
    r = select(sel, repo, base)
    return r.verdict == "ALL" and "no file" in r.stdout, r


# ------------------------------------------------------------------ the read map (awbp/eg_read_map.py)

MAP_EXTRA = {
    "app/reader.py": "from pathlib import Path\n\nTEXT = (Path(__file__).parent / 'prompts' / 'p.txt').read_text()\n",
    "app/prompts/p.txt": "hello\n",
    "app/langs/en.json": "{}\n",
    "app/langs_loader.py": "import os\n\n\ndef names():\n    return os.listdir('app/langs')\n",
    "app/unread.py": "X = 1\n",
    "app/orphan_data.txt": "x\n",
    "ddl/x.sql": "select 1;\n",
    "tests/data/input.json": "{}\n",
    "tests/test_reader.py": "from app.reader import TEXT\n\n\ndef test_reader():\n    assert TEXT\n",
    "tests/test_langs.py": "from app.langs_loader import names\n\n\ndef test_langs():\n    assert names()\n",
}
MAP_READERS = {"app/prompts/p.txt": ["app/reader.py"], "tests/data/input.json": ["tests/test_plain.py"],
               "app/orphan_data.txt": ["app/unread.py"]}
MAP_LISTERS = {"app/langs": ["app/langs_loader.py"]}


def _map(repo: Path, commit_sha: str, readers=None, listers=None, spawners=None, schema=1, complete=True,
         shared_spawn=False, imports=None, import_lines=None) -> str:
    path = repo.parent / f"{repo.name}.read-map.json"
    path.write_text(json.dumps({"schema": schema, "commit": commit_sha, "complete": complete,
                                "readers": MAP_READERS if readers is None else readers,
                                "listers": MAP_LISTERS if listers is None else listers,
                                "spawners": spawners or [], "shared_spawn": shared_spawn,
                                "imports": imports or {}, "import_lines": import_lines or {}}),
                    encoding="utf-8", newline="\n")
    return str(path)


# 0.7.12.3: a loader that imports by a computed name with importlib.import_module, and the module it loads.
DYN_EXTRA = {
    "app/plugins_loader.py": ("import importlib\n\n\ndef load(name):\n"
                              "    return importlib.import_module(f'app.{name}')\n"),
    "app/plug1.py": "P = 1\n",
    "tests/test_plugins_loader.py": ("from app.plugins_loader import load\n\n\ndef test_load():\n"
                                     "    assert load('plug1').P == 1\n"),
}
DYN_IMPORTS = {"app/plugins_loader.py": ["app/plug1.py"], "app/loader.py": ["app/orphan.py"]}   # loader uses __import__: stays dynamic


DYN_LINES = {"app/plugins_loader.py": [5], "app/loader.py": [2]}   # the lines whose import calls ran


def _dyn(tmp, sel, name, changes, with_map=True, window=None, lines=None):
    repo, base0 = project(tmp, name, {**MAP_EXTRA, **DYN_EXTRA})
    base = base0
    if window:
        commit(repo, window)
        base = git(repo, "rev-parse", "HEAD")
    commit(repo, changes)
    extra = ("--read-map", _map(repo, base0, imports=DYN_IMPORTS,
                                import_lines=DYN_LINES if lines is None else lines)) if with_map else ()
    return select(sel, repo, base, *extra)


def s_dyn_site_not_run(tmp, sel):
    r = _dyn(tmp, sel, "dyn_site", {"app/b.py": "B = 3\n"}, lines={"app/plugins_loader.py": [99]})
    return r.verdict == "LIST" and "tests/test_plugins_loader.py" in r.files, r


def s_dyn_new_module(tmp, sel):
    r = _dyn(tmp, sel, "dyn_new", {"app/b.py": "B = 3\n", "app/plug2.py": "P = 2\n",
                                   "tests/test_plug2.py": "from app.plug2 import P\n\n\ndef test_p():\n    assert P\n"})
    return r.verdict == "LIST" and "tests/test_plugins_loader.py" in r.files, r


def s_dyn_followed(tmp, sel):
    r = _dyn(tmp, sel, "dyn_followed", {"app/b.py": "B = 3\n"})
    return (r.verdict == "LIST" and "tests/test_plugins_loader.py" not in r.files and ALWAYS <= r.files
            and "followed through the read map" in r.stdout), r


def s_dyn_without_map(tmp, sel):
    r = _dyn(tmp, sel, "dyn_nomap", {"app/b.py": "B = 3\n"}, with_map=False)
    return r.verdict == "LIST" and "tests/test_plugins_loader.py" in r.files, r


def s_dyn_target_changed(tmp, sel):
    r = _dyn(tmp, sel, "dyn_target", {"app/plug1.py": "P = 2\n"})
    return r.verdict == "LIST" and "tests/test_plugins_loader.py" in r.files, r


def s_dyn_loader_changed_since(tmp, sel):
    r = _dyn(tmp, sel, "dyn_window", {"app/b.py": "B = 3\n"},
             window={"app/plugins_loader.py": DYN_EXTRA["app/plugins_loader.py"] + "# edited\n"})
    return r.verdict == "LIST" and "tests/test_plugins_loader.py" in r.files, r


def s_map_incomplete(tmp, sel):
    r = _map_change(tmp, sel, "map_incomplete", {"ddl/x.sql": "select 2;\n"}, complete=False)
    return r.verdict == "ALL" and "not from a complete full run" in r.stdout, r


def s_map_shared_spawn(tmp, sel):
    r = _map_change(tmp, sel, "map_shared_spawn", {"ddl/x.sql": "select 2;\n"}, shared_spawn=True)
    return r.verdict == "ALL" and "child process the read map cannot see into" in r.stdout, r


def _map_change(tmp, sel, name, changes, **kw):
    repo, base = project(tmp, name, MAP_EXTRA)
    commit(repo, changes)
    return select(sel, repo, base, "--read-map", _map(repo, base, **kw))


def s_map_module_reader(tmp, sel):
    r = _map_change(tmp, sel, "map_module", {"app/prompts/p.txt": "changed\n"})
    return r.verdict == "LIST" and r.files == {"tests/test_reader.py"} | ALWAYS and "read map" in r.stdout, r


def s_map_test_reader(tmp, sel):
    r = _map_change(tmp, sel, "map_test", {"tests/data/input.json": "[]\n"})
    return r.files == {"tests/test_plain.py"} | ALWAYS, r


def s_map_lister(tmp, sel):
    r = _map_change(tmp, sel, "map_lister", {"app/langs/en.json": "[]\n"})
    return r.files == {"tests/test_langs.py"} | ALWAYS, r


def s_map_spawner(tmp, sel):
    r = _map_change(tmp, sel, "map_spawner", {"app/prompts/p.txt": "changed\n"}, spawners=["tests/test_script.py"])
    return r.files == {"tests/test_reader.py", "tests/test_script.py"} | ALWAYS, r


def s_map_unread(tmp, sel):
    r = _map_change(tmp, sel, "map_unread", {"ddl/x.sql": "select 2;\n"})
    return r.verdict == "NOTESTS" and r.code == 0 and "no test reads" in r.stdout, r


def s_map_unknown_file(tmp, sel):
    r = _map_change(tmp, sel, "map_new_file", {"ddl/new.sql": "select 3;\n"})
    return r.verdict == "ALL" and "does not know" in r.stdout, r


def s_map_not_ancestor(tmp, sel):
    repo, base = project(tmp, "map_stale", MAP_EXTRA)
    git(repo, "checkout", "-q", "-b", "side")
    commit(repo, {"app/b.py": "B = 2  # side\n"})
    side = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    commit(repo, {"app/prompts/p.txt": "changed\n"})
    r = select(sel, repo, base, "--read-map", _map(repo, side))
    return r.verdict == "ALL" and "not an ancestor" in r.stdout, r


def s_map_bad_schema(tmp, sel):
    r = _map_change(tmp, sel, "map_schema", {"app/prompts/p.txt": "changed\n"}, schema=2)
    return r.verdict == "ALL" and "schema" in r.stdout, r


def s_map_window(tmp, sel):
    repo, base0 = project(tmp, "map_window", MAP_EXTRA)
    commit(repo, {"app/b.py": "B = len(open('app/prompts/p.txt').read())\n"})
    base = git(repo, "rev-parse", "HEAD")
    commit(repo, {"app/prompts/p.txt": "changed\n"})
    r = select(sel, repo, base, "--read-map", _map(repo, base0, readers={}))
    return r.files == {"tests/test_b.py"} | ALWAYS, r


def s_map_reader_unimported(tmp, sel):
    r = _map_change(tmp, sel, "map_unimported", {"app/orphan_data.txt": "y\n"})
    return r.verdict == "ALL" and "no test imports" in r.stdout, r


def s_map_with_python(tmp, sel):
    r = _map_change(tmp, sel, "map_python", {"app/prompts/p.txt": "changed\n", "app/b.py": "B = 2  # x\n"})
    return r.files == {"tests/test_reader.py", "tests/test_b.py"} | ALWAYS, r


def s_no_map_unmapped(tmp, sel):
    repo, base = project(tmp, "no_map", MAP_EXTRA)
    commit(repo, {"app/prompts/p.txt": "changed\n"})
    r = select(sel, repo, base)
    return r.verdict == "ALL" and "cannot map" in r.stdout, r


SCENARIOS = {
    "no base: ALL": s_no_base,
    "base not a commit: ALL": s_base_not_commit,
    "push to the default branch selects against its before commit": s_default_branch_push,
    "an event other than push or pull request: ALL": s_unknown_event,
    "more than 200 changed source files: ALL": s_many_files,
    "a Node project: ALL": s_node_project,
    "docs only: NONE": s_docs_only,
    "docs/conf.py: ALL": s_docs_conf_py,
    "docs/conf.py outside the project dir: ALL": s_docs_code_outside,
    "a markdown file below the top of the folder: ALL": s_nested_markdown,
    "a module renamed into docs or to .md: never NONE": s_rename_code_to_docs,
    "a Node project with docs only: NONE": s_node_docs_only,
    "an empty change: ALL": s_empty_change,
    "a changed module selects the tests importing it": s_direct_import,
    "transitive and relative imports are followed": s_transitive,
    "a package __init__ re export is followed": s_reexport,
    "patch strings and script file names count as imports": s_string_targets,
    "testpaths is honoured": s_testpaths,
    "a changed test file selects itself": s_changed_test_only,
    "the reason gives selected of total": s_reason_counts,
    "imports in code held in a string count": s_code_string,
    "a dynamic import in a test always selects it": s_dynamic_test,
    "a dynamic import in a module on the path always selects the test": s_dynamic_module,
    "import_module with a constant name is an import": s_static_import_module,
    "a deleted module selects the tests importing it": s_deleted_module,
    "a renamed module selects the tests importing the old name": s_renamed_module,
    "a renamed test file selects the new path": s_renamed_test,
    "a changed module imported by no test: ALL": s_unimported_module,
    "only a deleted test file: ALL": s_deleted_test_only,
    "a conftest import reaches every test under it": s_conftest_import,
    "every test file selected: ALL": s_everything_selected,
    "testpaths in a configuration above the project dir: ALL": s_config_above_project_dir,
    "src layout": s_src_layout,
    "project dir: paths relative to it, top level docs ignored": s_project_dir,
    "project dir: a change outside it: ALL": s_project_dir_outside,
    "doctest modules: ALL": s_doctest_modules,
    "a test that does not parse is selected": s_syntax_error_test,
    "internal error: exit 3": s_internal_error,
    "read map: a module reading the file selects its importers": s_map_module_reader,
    "read map: a test reading the file is selected": s_map_test_reader,
    "read map: a listed folder maps its files": s_map_lister,
    "read map: tests starting child processes are added": s_map_spawner,
    "read map: a file no test reads selects no test": s_map_unread,
    "read map: a file the map does not know: ALL": s_map_unknown_file,
    "read map: a map that is not an ancestor is ignored": s_map_not_ancestor,
    "read map: an unknown schema is ignored": s_map_bad_schema,
    "read map: a map not marked complete (an early red full run) is ignored": s_map_incomplete,
    "read map: an import_module loader's recorded imports are followed, its tests no longer always run": s_dyn_followed,
    "read map: without a map the import_module loader's tests always run": s_dyn_without_map,
    "read map: a module the loader imported dynamically selects the loader's tests": s_dyn_target_changed,
    "read map: a loader changed since the map stays dynamic": s_dyn_loader_changed_since,
    "read map: a loader with an import_module call the full run never reached stays dynamic": s_dyn_site_not_run,
    "read map: a new module beside what a loader loads keeps the loader dynamic": s_dyn_new_module,
    "read map: a child process a fixture starts makes a data change ALL": s_map_shared_spawn,
    "read map: a Python file changed since the map that names the file reads it": s_map_window,
    "read map: a reader no test imports: ALL": s_map_reader_unimported,
    "read map: Python and data changes together": s_map_with_python,
    "no read map: a data file is still ALL": s_no_map_unmapped,
}
for _label in CONFIG_CHANGES:
    SCENARIOS[f"change to {_label}: ALL"] = _config_scenario(_label)


def run_scenarios(tmp: Path, selector: Path, names=None) -> dict[str, tuple[bool, str]]:
    res = {}
    for name, fn in SCENARIOS.items():
        if names is not None and name not in names:
            continue
        area = tmp / re.sub(r"\W+", "_", name)[:60]
        area.mkdir(parents=True)
        try:
            held, detail = fn(area, selector)
        except Exception as exc:                      # a crash is a failure, not a silent stop
            held, detail = False, repr(exc)
        res[name] = (bool(held), str(detail))
    return res


# Each rule with its bug put back: (label, scenario that must turn red, anchor, replacement).
BUGBACKS = [
    ("no base accepted", "no base: ALL", 'if not base:\n', 'if False:\n'),
    ("base never verified", "base not a commit: ALL", '    if not _is_commit(top, base):',
     '    if False and not _is_commit(top, base):'),
    ("default branch push runs everything", "push to the default branch selects against its before commit",
     '    if not root.is_dir():', '    if default_branch_push:\n        raise Unsure("default branch")\n    if not root.is_dir():'),
    ("any event accepted", "an event other than push or pull request: ALL", '    if event and event not in EVENTS:',
     '    if False:'),
    ("no file limit", "more than 200 changed source files: ALL", "MAX_CHANGED = 200", "MAX_CHANGED = 10**9"),
    ("Node projects selected", "a Node project: ALL", '    if node:\n        raise Unsure(', '    if False:\n        raise Unsure('),
    ("docs run everything", "docs only: NONE", '    if not relevant:', '    if False:'),
    ("conftest not config", "change to conftest: ALL", '"conftest.py", ', ''),
    ("lockfiles not config", "change to a lockfile: ALL", 'name.endswith(".lock")', 'False'),
    ("pyproject not config", "change to pyproject.toml: ALL", '"pyproject.toml", ', ''),
    (".github ignored", "change to .github: ALL", '".github", ', ''),
    ("tests __init__ is code", "change to tests __init__.py: ALL", '        if name == "__init__.py" and _in_tests(',
     '        if False and _in_tests('),
    ("nested docs are docs", "a markdown file below the top of the folder: ALL",
     '    return len(parts) == 1 and suffix in DOC_SUFFIXES', '    return suffix in DOC_SUFFIXES'),
    ("package images are docs", "change to an image inside the package: ALL",
     '    return len(parts) == 1 and suffix in DOC_SUFFIXES', '    return suffix in DOC_SUFFIXES'),
    ("any file under docs is docs", "docs/conf.py outside the project dir: ALL",
     '        return suffix in DOCS_DIR_SUFFIXES', '        return True'),
    ("renames keep only the new path", "a module renamed into docs or to .md: never NONE",
     '        for i, rel_top in enumerate(paths):', '        for i, rel_top in list(enumerate(paths))[-1:]:'),
    ("Node projects never docs only", "a Node project with docs only: NONE",
     '    node = (root / "package.json").is_file()\n',
     '    node = (root / "package.json").is_file()\n    if node:\n        raise Unsure("Node")\n'),
    ("an empty change is docs only", "an empty change: ALL", '    if not changes:', '    if False:'),
    ("unmapped files are skipped", "change to an unmapped file: ALL", '    return "unmapped"', '    return "doc"'),
    ("no transitive closure", "transitive and relative imports are followed",
     '            stack.append(parent)', '            pass'),
    ("relative imports dropped", "transitive and relative imports are followed",
     '                files += _relative_targets(rel, node.level, node.module, members)', '                pass'),
    ("from x import submodule dropped", "transitive and relative imports are followed",
     '            names.append(f"{base}.{alias.name}" if base else alias.name)', '            pass'),
    ("string targets dropped", "patch strings and script file names count as imports",
     '    for text in strings:', '    for text in ():'),
    ("code strings ignored", "imports in code held in a string count",
     '                names += code_imports(node.value)', '                pass'),
    ("dynamic imports trusted", "a dynamic import in a test always selects it", '                dynamic = True',
     '                dynamic = False'),
    ("dynamic modules not propagated", "a dynamic import in a module on the path always selects the test",
     '    always = _reach(graph, tainted)', '    always = set(tainted)'),
    ("deleted files not mapped", "a deleted module selects the tests importing it",
     '        index_add(index, gone)', '        pass'),
    ("renames keep only the new name", "a renamed module selects the tests importing the old name",
     '        if parts:\n', '        if parts and count == 1:\n'),
    ("zero selection allowed", "a changed module imported by no test: ALL", '    if python_changed and not mapped:',
     '    if False:'),
    ("conftest not on the path", "a conftest import reaches every test under it",
     '        edges |= conftests', '        pass'),
    ("outside the project dir ignored", "project dir: a change outside it: ALL",
     '            return "outside"', '            return "doc"'),
    ("testpaths ignored", "testpaths is honoured", '    if cfg.testpaths and not any(', '    if False and not any('),
    ("doctest modules ignored", "doctest modules: ALL", '    if cfg.doctest:', '    if False:'),
    ("everything selected listed", "every test file selected: ALL", '    if len(selected) == len(tests):',
     '    if False:'),
    ("configuration above ignored", "testpaths in a configuration above the project dir: ALL",
     '    cfg = read_config(root, top)', '    cfg = read_config(root)'),
    ("unparsable tests skipped", "a test that does not parse is selected", '        return set(), set(), set(), True',
     '        return set(), set(), set(), False'),
    ("internal error swallowed", "internal error: exit 3", '        return 3', '        return 0'),
    ("map ancestry unchecked", "read map: a map that is not an ancestor is ignored",
     '    if _git(top, "merge-base", "--is-ancestor"', '    if False and _git(top, "merge-base", "--is-ancestor"'),
    ("files new since the map trusted", "read map: a file the map does not know: ALL",
     '                if _git(top, "cat-file", "-e"', '                if False and _git(top, "cat-file", "-e"'),
    ("listed folders dropped", "read map: a listed folder maps its files",
     '        found |= rmap.listers.get(folder, set())', '        pass'),
    ("spawners dropped", "read map: tests starting child processes are added",
     ' | (rmap.spawners & test_set)', ''),
    ("window ignored", "read map: a Python file changed since the map that names the file reads it",
     '        if any(name in text for text in texts):', '        if False:'),
    ("reading modules not followed", "read map: a module reading the file selects its importers",
     '        module_hit = {rel for rel in _reach(graph, data_modules) if rel in test_set}',
     '        module_hit = set(data_modules) & test_set'),
    ("reading tests dropped", "read map: a test reading the file is selected", ' | (data_tests & test_set)', ''),
    ("unread files run the docs fast path", "read map: a file no test reads selects no test",
     '        return "NOTESTS", [],', '        return "NONE", [],'),
    ("schema unchecked", "read map: an unknown schema is ignored", 'data.get("schema") != 1', 'False'),
    ("unimported reader trusted", "read map: a reader no test imports: ALL",
     '        if data_modules and not module_hit:', '        if False:'),
    ("data ignored beside Python", "read map: Python and data changes together",
     '    if data_changed:\n        module_hit', '    if False:\n        module_hit'),
]


def test_selector(tmp: Path) -> None:
    for name, (held, detail) in run_scenarios(tmp / "shipped", SELECTOR).items():
        check(f"selector: {name}", held, detail)

    def one(case):
        label, scenario, old, new = case
        area = tmp / ("bb_" + re.sub(r"\W+", "_", label))
        area.mkdir()
        copy = area / "test_select.py"
        shutil.copy2(SELECTOR, copy)
        try:
            mutate(copy, old, new)
        except AssertionError as exc:
            return label, scenario, {scenario: (True, str(exc))}
        return label, scenario, run_scenarios(area / "run", copy, {scenario})

    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        for label, scenario, res in pool.map(one, BUGBACKS):
            held, detail = res.get(scenario, (True, "scenario not found"))
            check(f"selector bug-back caught: {label} turns '{scenario}' red", not held, detail)
    check("every scenario named by a bug-back exists", all(s in SCENARIOS for _, s, _, _ in BUGBACKS),
          [s for _, s, _, _ in BUGBACKS if s not in SCENARIOS])


# ------------------------------------------------------------------ known failing tests plugin under selection

SUITE = '''def test_ok():
    assert True


def test_old():
    assert 1 == 2, "fails on master"
'''
OLD = "tests/test_suite.py::test_old"
LIST = ".earned-green/known-failing-tests.txt"


def _line(test_id: str) -> str:
    return f"{test_id} | F-901 | Owner | fails on master since the refactor\n"


def _suite(tmp: Path, name: str, plugin: Path) -> Path:
    repo = tmp / name
    write(repo, "tests/test_suite.py", SUITE)
    write(repo, "tests/test_other.py", "def test_other():\n    assert True\n")
    write(repo, "pytest.ini", "[pytest]\n")
    (repo / ".earned-green" / "ci").mkdir(parents=True)
    shutil.copy2(plugin, repo / ".earned-green" / "ci" / "eg_known_failures.py")
    shutil.copy2(AWBP / "eg_test_selection.py", repo / ".earned-green" / "ci" / "eg_test_selection.py")
    git(repo, "init", "-q")
    return repo


def _plug(repo: Path, *args: str, **env: str) -> subprocess.CompletedProcess:
    pythonpath = os.pathsep.join(p for p in (str(repo / ".earned-green" / "ci"), ENV.get("PYTHONPATH", "")) if p)
    return run([PY, "-B", "-m", "pytest", "-q", "-rA", "-p", "no:cacheprovider", "-p", "eg_known_failures", *args],
               cwd=repo, env={**ENV, "PYTHONPATH": pythonpath, **env})


def plugin_scenarios(tmp: Path, plugin: Path) -> dict[str, tuple[bool, str]]:
    """The known failing tests plugin under the workflow's selection: the selection plugin deselects after the whole
    collection, so the listed ids are still judged against every collected test (R-0710-07)."""
    res = {}

    def tail(out):
        return out.stdout[-1500:] + out.stderr[-500:]

    def selected(repo, files):
        chosen = repo.parent / f"{repo.name}.chosen.txt"
        chosen.write_text("".join(str((repo / f).resolve()) + "\n" for f in files), encoding="utf-8")
        return {"EG_TEST_SELECTION": "1", "EG_TEST_SELECTION_FILE": str(chosen),
                "PYTEST_ADDOPTS": "-p eg_test_selection"}

    repo = _suite(tmp, "sel", plugin)
    write(repo, LIST, _line(OLD) + _line("tests/test_suite.py::test_gone") + _line("tests/test_removed.py::test_x"))
    out = _plug(repo)
    res["without selection: listed ids that do not exist still fail"] = (
        out.returncode == 1 and "test_gone does not exist" in out.stdout and "no such file" in out.stdout, tail(out))
    out = _plug(repo, **selected(repo, ["tests/test_other.py"]))
    res["under selection: listed ids that do not exist still fail"] = (
        out.returncode == 1 and "test_gone does not exist" in out.stdout and "no such file" in out.stdout, tail(out))
    clean = _suite(tmp, "clean", plugin)
    write(clean, LIST, _line(OLD))
    out = _plug(clean, **selected(clean, ["tests/test_other.py"]))
    res["under selection: a listed failure in a deselected file is neither run nor missing"] = (
        out.returncode == 0 and "1 passed" in out.stdout and "does not exist" not in out.stdout, tail(out))
    out = _plug(clean, **selected(clean, ["tests/test_suite.py"]))
    res["under selection: a collected listed failure is still expected"] = (
        out.returncode == 0 and "1 xfailed" in out.stdout, tail(out))
    fixed = _suite(tmp, "fixed", plugin)
    write(fixed, LIST, _line(OLD))
    mutate(fixed / "tests" / "test_suite.py", 'assert 1 == 2, "fails on master"', "assert True")
    out = _plug(fixed, **selected(fixed, ["tests/test_suite.py"]))
    res["under selection: a collected listed test that passes still fails"] = (
        out.returncode == 1 and "fixed: remove it" in out.stdout, tail(out))
    return res


PLUGIN_BUGBACKS = [
    ("missing ids skipped under selection", "under selection: listed ids that do not exist still fail",
     '    for test_id, entry in state["entries"].items():\n        if test_id in state["collected"]:',
     '    for test_id, entry in (state["entries"].items() if os.environ.get("EG_TEST_SELECTION") != "1" else ()):\n'
     '        if test_id in state["collected"]:'),
]


def test_plugin(tmp: Path) -> None:
    probe = run([PY, "-B", "-c", "import pytest"], cwd=TESTS)
    if probe.returncode != 0:
        SKIPS.append("pytest is not importable here: the known failing tests plugin scenarios were not run")
        return
    for name, (held, detail) in plugin_scenarios(tmp / "shipped", PLUGIN).items():
        check(f"known failures: {name}", held, detail)
    for label, scenario, old, new in PLUGIN_BUGBACKS:
        area = tmp / ("bb_" + re.sub(r"\W+", "_", label))
        area.mkdir()
        copy = area / "eg_known_failures.py"
        shutil.copy2(PLUGIN, copy)
        mutate(copy, old, new)
        res = plugin_scenarios(area, copy)
        check(f"known failures bug-back caught: {label} turns '{scenario}' red", not res[scenario][0],
              res[scenario][1])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if shutil.which("git") is None:
        print("SKIP: git is not on PATH: the selector scenarios need git")
        print("1 passed, 0 failed")
        return 0
    with tempfile.TemporaryDirectory(prefix="eg-test-select-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for name, fn in (("selector", test_selector), ("plugin", test_plugin)):
            folder = tmp / name
            folder.mkdir()
            try:
                fn(folder)
            except Exception as exc:
                check(f"{name} area ran without crashing", False, repr(exc))
    for row in FAIL:
        print("FAIL " + row)
    for reason in SKIPS:
        print("SKIP: " + reason)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
