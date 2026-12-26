#!/usr/bin/env python3
"""Tests for the read map plugin (awbp/eg_read_map.py) and its use by the selector (awbp/test_select.py).

    python -B awbp/tests/test_eg_read_map.py

A small project in a temporary git repository runs under real pytest with the plugin loaded the way the shared
workflow loads it (PYTEST_ADDOPTS="-p eg_read_map", EG_READ_MAP_DIR). The per process files are merged with the
plugin's merge command, then the selector reads that map for a change to a data file. Each recording rule is then
proved by putting its bug back into a copy of the plugin (bug-backs): the named check must turn red. No network.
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
PLUGIN = AWBP / "eg_read_map.py"
SELECTOR = AWBP / "test_select.py"
PY = sys.executable
PASS: list[str] = []
FAIL: list[str] = []
_DROP = {"CI", "GITHUB_ACTIONS", "PYTEST_ADDOPTS", "EG_READ_MAP_DIR", "EG_READ_MAP_ROOT", "PYTHONPATH", "GIT_DIR",
         "GIT_WORK_TREE", "GIT_INDEX_FILE", "EG_TEST_SELECTION", "EG_KNOWN_FAILURES"}
ENV = {k: v for k, v in os.environ.items() if k not in _DROP}
ENV.update(PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")


def import_path(*folders: Path) -> str:
    """PYTHONPATH for a child: `folders`, then the one this suite runs with. run_all.py passes the per-user site
    folder that way (its sandbox moves APPDATA), and pytest may import a package installed only there."""
    inherited = [p for p in os.environ.get("PYTHONPATH", "").split(os.pathsep) if p]
    return os.pathsep.join([str(f) for f in folders] + inherited)

PROJECT = {
    "pytest.ini": "[pytest]\ntestpaths = tests\n",
    "app/__init__.py": "",
    "app/q.py": "from pathlib import Path\n\nSQL = (Path(__file__).parent / 'q.sql').read_text(encoding='utf-8')\n",
    "app/q.sql": "select 1;\n",
    "app/lister.py": ("import os\nfrom pathlib import Path\n\n\ndef names():\n"
                      "    return sorted(os.listdir(Path(__file__).parent / 'langs'))\n"),
    "app/langs/en.json": "{}\n",
    "app/other.py": "X = 1\n",
    "tests/test_q.py": "from app.q import SQL\n\n\ndef test_q():\n    assert SQL.startswith('select')\n",
    "tests/test_q_again.py": "from app.q import SQL\n\n\ndef test_q_again():\n    assert SQL\n",
    "tests/test_fix.py": ("import json\nfrom pathlib import Path\n\n\ndef test_fix(tmp_path):\n"
                          "    data = json.loads((Path(__file__).parent / 'data' / 'f.json').read_text())\n"
                          "    (Path(__file__).parent / 'data' / 'written.txt').write_text('x')\n"
                          "    assert data == {}\n"),
    "tests/data/f.json": "{}\n",
    "tests/test_lister.py": "from app.lister import names\n\n\ndef test_lister():\n    assert names() == ['en.json']\n",
    "tests/test_spawn.py": ("import subprocess, sys\n\n\ndef test_spawn():\n"
                            "    subprocess.run([sys.executable, '-c', 'pass'], check=True)\n"),
    "tests/test_other.py": "from app.other import X\n\n\ndef test_other():\n    assert X == 1\n",
    "tests/data/d.db": "",
    # 0.7.12.3: a loader importing by a computed name; app.other is already imported (cached) when it runs.
    "app/dyn.py": "import importlib\n\n\ndef load(name):\n    return importlib.import_module('app.' + name)\n",
    "tests/test_zdyn.py": ("import app.other\nfrom app.dyn import load\n\n\ndef test_zdyn():\n"
                           "    assert load('other').X == 1\n"),
    "tests/test_sqlite.py": ("import sqlite3\nfrom pathlib import Path\n\n\ndef test_sqlite():\n"
                             "    con = sqlite3.connect(str(Path(__file__).parent / 'data' / 'd.db'))\n"
                             "    assert con.execute('select 1').fetchone() == (1,)\n    con.close()\n"),
    "tests/test_source.py": ("from pathlib import Path\n\n\ndef test_source():\n"
                             "    assert 'X' in (Path(__file__).parents[1] / 'app' / 'other.py').read_text()\n"),
}


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if not condition else ''}")


def run(cmd: list[str], cwd: Path, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env or ENV, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=300, stdin=subprocess.DEVNULL)


def git(repo: Path, *args: str) -> str:
    out = run(["git", "-c", "user.name=eg-test", "-c", "user.email=eg-test@example.invalid",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], repo)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr}")
    return out.stdout.strip()


def write(repo: Path, rel: str, text: str) -> None:
    path = repo / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def record(tmp: Path, plugin: Path, name: str, extra: dict | None = None) -> tuple[Path, str, dict, subprocess.CompletedProcess]:
    """(repository, commit, merged map, pytest result) for one full run with `plugin` loaded."""
    repo = tmp / name
    for rel, text in {**PROJECT, **(extra or {})}.items():
        write(repo, rel, text)
    git(repo, "init", "-q", "-b", "main")
    (repo / ".gitignore").write_text("tests/data/written.txt\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    sha = git(repo, "rev-parse", "HEAD")
    out_dir = tmp / f"{name}-parts"
    env = dict(ENV, PYTHONPATH=import_path(plugin.parent), PYTEST_ADDOPTS=f"-p {plugin.stem}", EG_READ_MAP_DIR=str(out_dir),
               EG_READ_MAP_ROOT=str(repo))
    result = run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"], repo, env)
    merged = tmp / f"{name}-map.json"
    run([PY, "-B", str(plugin), "merge", "--dir", str(out_dir), "--commit", sha, "--complete", "--out", str(merged)], tmp)
    data = json.loads(merged.read_text(encoding="utf-8")) if merged.is_file() else {}
    return repo, sha, data, result


def recorded(data: dict) -> dict[str, bool]:
    readers, listers, spawners = data.get("readers", {}), data.get("listers", {}), data.get("spawners", [])
    return {
        "an import time read counts for the module": readers.get("app/q.sql") == ["app/q.py"],
        "a test's own read counts for the test": readers.get("tests/data/f.json") == ["tests/test_fix.py"],
        "a write is not a read": "tests/data/written.txt" not in readers,
        "a listed folder names its lister": listers.get("app/langs") == ["app/lister.py"],
        "a test starting a child process is a spawner": spawners == ["tests/test_spawn.py"],
        "Python files are never data": not any(k.endswith(".py") for k in readers),
        "the import system's own listings are not data": "app" not in listers and "tests" not in listers,
        "a sqlite database a test connects to counts for the test": readers.get("tests/data/d.db") == ["tests/test_sqlite.py"],
        "a child process started inside a test is not shared": data.get("shared_spawn") is False,
        "a run that wrote parts and passed is complete": data.get("complete") is True and data.get("parts", 0) >= 1,
        "an importlib.import_module call is recorded for its caller, a cached module too":
            (data.get("imports") or {}).get("app/dyn.py") == ["app/other.py"],
        "the line of each import_module call that ran is recorded":
            (data.get("import_lines") or {}).get("app/dyn.py") == [5],
    }


def test_plugin(tmp: Path) -> None:
    repo, sha, data, result = record(tmp, PLUGIN, "shipped")
    check("the project's tests pass under the plugin", result.returncode == 0, result.stdout[-600:] + result.stderr[-600:])
    check("the merged map has schema 1 and the commit", data.get("schema") == 1 and data.get("commit") == sha, data)
    for label, held in recorded(data).items():
        check(f"read map: {label}", held, data)

    # End to end: the selector reads that map for a change to the SQL file.
    map_file = tmp / "shipped-map.json"
    write(repo, "app/q.sql", "select 2;\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")
    out = tmp / "selection.txt"
    sel = run([PY, "-B", str(SELECTOR), "--base", sha, "--root", str(repo), "--out", str(out), "--read-map",
               str(map_file)], tmp)
    picked = out.read_text(encoding="utf-8").split() if out.is_file() else []
    check("selector with the recorded map: the SQL change selects its importers and the spawner only",
          set(picked) == {"tests/test_q.py", "tests/test_q_again.py", "tests/test_spawn.py"}, (picked, sel.stdout))

    # Without EG_READ_MAP_DIR the plugin records nothing and writes nothing.
    quiet = tmp / "quiet"
    for rel, text in PROJECT.items():
        write(quiet, rel, text)
    env = dict(ENV, PYTHONPATH=import_path(PLUGIN.parent), PYTEST_ADDOPTS=f"-p {PLUGIN.stem}")
    r = run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"], quiet, env)
    check("without EG_READ_MAP_DIR the plugin is inert", r.returncode == 0 and not list(tmp.glob("quiet-parts*")),
          r.stdout[-400:])

    empty = tmp / "empty-map.json"
    run([PY, "-B", str(PLUGIN), "merge", "--dir", str(tmp / "missing"), "--commit", "a" * 40, "--out", str(empty)], tmp)
    e = json.loads(empty.read_text(encoding="utf-8")) if empty.is_file() else {}
    check("merge of no files writes an empty map that is never complete", e == {
        "schema": 1, "commit": "a" * 40, "complete": False, "parts": 0, "readers": {}, "listers": {}, "spawners": [],
        "shared_spawn": False, "imports": {}, "import_lines": {}}, e)
    asked = tmp / "asked-map.json"
    done = run([PY, "-B", str(PLUGIN), "merge", "--dir", str(tmp / "missing"), "--commit", "a" * 40, "--complete",
                "--out", str(asked)], tmp)
    a = json.loads(asked.read_text(encoding="utf-8")) if asked.is_file() else {}
    check("asked to mark complete with no part (a run that died early): not complete, and it says so",
          a.get("complete") is False and "not marked complete" in done.stdout, (a, done.stdout))

    # A session fixture that starts a child process: every later test may use it, so the map says shared.
    _, _, shared, res = record(tmp, PLUGIN, "shared", {"tests/conftest.py": (
        "import subprocess, sys\nimport pytest\n\n\n@pytest.fixture(scope='session', autouse=True)\n"
        "def server():\n    subprocess.run([sys.executable, '-c', 'pass'], check=True)\n    yield\n")})
    check("a child process a session fixture starts marks the map shared", res.returncode == 0
          and shared.get("shared_spawn") is True, (shared.get("shared_spawn"), res.stdout[-400:]))

    # A plugin outside the project (as pytest-xdist starts its workers) starting a process is not the project's.
    outside = tmp / "outside-plugins"
    outside.mkdir(exist_ok=True)
    (outside / "eg_fake_xdist.py").write_text(
        "import subprocess, sys\n\n\ndef pytest_sessionstart(session):\n"
        "    subprocess.run([sys.executable, '-c', 'pass'], check=True)\n", encoding="utf-8", newline="\n")
    repo = tmp / "xdistlike"
    for rel, text in PROJECT.items():
        write(repo, rel, text)
    git(repo, "init", "-q", "-b", "main")
    parts = tmp / "xdistlike-parts"
    env = dict(ENV, PYTHONPATH=import_path(PLUGIN.parent, outside),
               PYTEST_ADDOPTS=f"-p {PLUGIN.stem} -p eg_fake_xdist", EG_READ_MAP_DIR=str(parts), EG_READ_MAP_ROOT=str(repo))
    res = run([PY, "-m", "pytest", "-q", "-p", "no:cacheprovider"], repo, env)
    merged = tmp / "xdistlike-map.json"
    run([PY, "-B", str(PLUGIN), "merge", "--dir", str(parts), "--commit", "b" * 40, "--complete", "--out", str(merged)], tmp)
    x = json.loads(merged.read_text(encoding="utf-8")) if merged.is_file() else {}
    check("a process a plugin outside the project starts (like xdist workers) does not mark the map shared",
          res.returncode == 0 and x.get("shared_spawn") is False and x.get("complete") is True,
          (x.get("shared_spawn"), res.stdout[-400:]))


# Each recording rule with its bug put back: (label, recorded() key that must turn red, anchor, replacement).
BUGBACKS = [
    ("writes counted as reads", "a write is not a read", '        return "r" in mode', '        return True'),
    ("reads charged to the running test", "an import time read counts for the module",
     '        frame = sys._getframe(2)\n', '        if STATE.current:\n            return STATE.current\n'
     '        frame = sys._getframe(2)\n'),
    ("folder listings dropped", "a listed folder names its lister", 'LIST_EVENTS = {"os.listdir", "os.scandir"}',
     'LIST_EVENTS = set()'),
    ("child processes dropped", "a test starting a child process is a spawner",
     'SPAWN_EVENTS = {"subprocess.Popen", "os.system", "os.exec", "os.posix_spawn", "os.spawn"}', 'SPAWN_EVENTS = set()'),
    ("test reads dropped", "a test's own read counts for the test",
     '                found = self.rel(filename) or None',
     '                found = None if "/tests/" in filename.replace(os.sep, "/") else (self.rel(filename) or None)'),
    ("Python files kept as data", "Python files are never data",
     'if not path or path.endswith((".py", ".pyc"))', 'if not path'),
    ("import system charged to the importer", "the import system's own listings are not data",
     'if name.startswith("<frozen importlib"):', 'if False:'),
]


def test_bugbacks(tmp: Path) -> None:
    for label, key, old, new in BUGBACKS:
        area = tmp / ("bb_" + "".join(c if c.isalnum() else "_" for c in label))
        area.mkdir()
        copy = area / "eg_read_map.py"
        text = PLUGIN.read_text(encoding="utf-8")
        if old not in text:
            check(f"read map bug-back anchor exists: {label}", False, old)
            continue
        copy.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")
        _repo, _sha, data, _result = record(area, copy, "run")
        check(f"read map bug-back caught: {label} turns '{key}' red", not recorded(data)[key], data)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    if shutil.which("git") is None:
        print("SKIP: git is not on PATH")
        print("1 passed, 0 failed")
        return 0
    with tempfile.TemporaryDirectory(prefix="eg-read-map-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for name, fn in (("plugin", test_plugin), ("bugbacks", test_bugbacks)):
            folder = tmp / name
            folder.mkdir()
            try:
                fn(folder)
            except Exception as exc:
                check(f"{name} area ran without crashing", False, repr(exc))
    for row in FAIL:
        print("FAIL " + row)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
