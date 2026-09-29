#!/usr/bin/env python3
"""run_all.py's tracked-files row: an organisation clone must get what was tested.

Maintainability audit finding 1 (2026-09-28): the git index had no entry for modules the
tested code imports (knowledge.py, mcp_capabilities.py, safe_paths.py ...) or for 32 of the
41 suites, so a clone would not match the tested tree. The row requires every local module
in the import closure of awbp/*.py and the suites (lazy and import_module imports included),
every suite, run_all.py, conftest.py and awbp/tests/fixtures/ to be tracked, reads git only
with `git ls-files`, and is a SKIP (never a pass) outside a git checkout.

No real git command runs here: the checks use a fake tree and a fake `git` that answers
ls-files from a list, plus one read of the real tree's import closure (no git).

    python -B awbp/tests/test_org_tests_tracked.py
"""
from __future__ import annotations

import os
import shlex
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_all  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' | ' + detail if detail and not condition else ''}")


TREE = {
    "awbp/a.py": "import json\nimport b\n\ndef later():\n    import c\n    return c\n",
    "awbp/b.py": "from d import thing\n",
    "awbp/c.py": "X = 1\n",
    "awbp/d.py": "import importlib\nthing = importlib.import_module('e')\n",
    "awbp/e.py": "Y = 2\n",
    "awbp/unused.py": "import os\n",
    "awbp/tests/test_x.py": "import sys\nimport a\nimport _helper\n",
    "awbp/tests/_helper.py": "import f\n",
    "awbp/f.py": "\n",
    "awbp/tests/run_all.py": "import sys\n",
    "awbp/tests/fixtures/shape.json": "{}\n",
}
REQUIRED = sorted(["awbp/b.py", "awbp/c.py", "awbp/d.py", "awbp/e.py", "awbp/a.py", "awbp/f.py",
                   "awbp/tests/_helper.py", "awbp/tests/test_x.py", "awbp/tests/run_all.py",
                   "awbp/tests/fixtures/shape.json"])

FAKE_GIT = '''import os, sys
args = sys.argv[1:]
if os.environ.get("FAKE_GIT_FAIL"):
    sys.stderr.write("fatal: not a git repository\\n")
    raise SystemExit(128)
key = "FAKE_GIT_OTHERS" if "--others" in args else "FAKE_GIT_TRACKED"
names = [n for n in os.environ.get(key, "").split("|") if n]
sys.stdout.buffer.write(b"".join(n.encode("utf-8") + b"\\0" for n in names))
'''


def build(root: Path) -> None:
    for rel, body in TREE.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")


def fake_git(folder: Path) -> str:
    script = folder / "fake_git.py"
    script.write_text(FAKE_GIT, encoding="utf-8")
    if os.name == "nt":
        # cmd.exe reads a batch file in the console code page, so a non-ASCII path written
        # into it breaks; environment variables expand as Unicode, so the paths go there.
        os.environ.update(FAKE_GIT_PYTHON=sys.executable, FAKE_GIT_SCRIPT=str(script))
        launcher = folder / "git.cmd"
        launcher.write_text('@"%FAKE_GIT_PYTHON%" -B "%FAKE_GIT_SCRIPT%" %*\r\n', encoding="ascii")
    else:
        launcher = folder / "git"
        launcher.write_text(f'#!/bin/sh\nexec {shlex.quote(sys.executable)} -B {shlex.quote(str(script))} "$@"\n',
                            encoding="utf-8")
        launcher.chmod(0o755)
    return str(launcher)


def with_env(**values: str):
    class _Env:
        def __enter__(self):
            self.saved = {k: os.environ.get(k) for k in values}
            os.environ.update(values)

        def __exit__(self, *exc):
            for k, v in self.saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
    return _Env()


def test_closure(root: Path) -> None:
    required, errors = run_all.required_files(root)
    check("the closure follows top-level, lazy, from- and import_module() imports, suites, helpers and fixtures",
          required == REQUIRED and not errors, f"got {required} errors {errors}")
    check("a module nothing imports is not required", "awbp/unused.py" not in required)
    check("stdlib names are not mistaken for local modules", not any(r.endswith(("json.py", "os.py")) for r in required))


def test_rows(root: Path, bin_dir: Path) -> None:
    git = fake_git(bin_dir)
    if any((folder / ".git").exists() for folder in root.parents):
        print("SKIP: a folder above the temporary tree is a git checkout, so the outside-a-checkout case "
              "could not be checked here")
    else:
        row = run_all.tracked_row(root, git=git)
        check("outside a git checkout the row is SKIP with a reason, never PASS",
              row["status"] == "SKIP" and "not a git checkout" in row["reason"], str(row))

    (root / ".git").mkdir()
    with with_env(FAKE_GIT_TRACKED="|".join(REQUIRED + ["awbp/unused.py"]), FAKE_GIT_OTHERS=""):
        row = run_all.tracked_row(root, git=git)
    check("everything required tracked: PASS", row["status"] == "PASS" and row["untracked"] == [], str(row))

    tracked = [p for p in REQUIRED if p not in ("awbp/c.py", "awbp/tests/test_x.py")]
    with with_env(FAKE_GIT_TRACKED="|".join(tracked), FAKE_GIT_OTHERS="awbp/c.py|awbp/tests/test_x.py|Knowledge/"):
        row = run_all.tracked_row(root, git=git)
    check("a lazily imported module and a suite left untracked: FAIL naming both",
          row["status"] == "FAIL" and row["untracked"] == ["awbp/c.py", "awbp/tests/test_x.py"], str(row))
    check("the FAIL reason counts what is missing", "2 of 10 required files" in row.get("reason", ""), row.get("reason", ""))
    check("everything git reports untracked is listed for the owner's commit",
          row.get("untracked_all") == ["awbp/c.py", "awbp/tests/test_x.py", "Knowledge/"], str(row.get("untracked_all")))

    if os.name == "nt":
        with with_env(FAKE_GIT_TRACKED="|".join(p.upper() for p in REQUIRED), FAKE_GIT_OTHERS=""):
            row = run_all.tracked_row(root, git=git)
        check("on Windows the comparison ignores case, as the file system does", row["status"] == "PASS", str(row))

    with with_env(FAKE_GIT_FAIL="1"):
        row = run_all.tracked_row(root, git=git)
    check("git ls-files failing is a CRASH, not a pass", row["status"] == "CRASH" and "not a git repository" in row["reason"],
          str(row))

    saved = run_all.shutil.which
    run_all.shutil.which = lambda name: None
    try:
        row = run_all.tracked_row(root)
    finally:
        run_all.shutil.which = saved
    check("no git on PATH is a SKIP with a reason", row["status"] == "SKIP" and "git is not on PATH" in row["reason"], str(row))

    (root / "awbp" / "broken.py").write_text("def (:\n", encoding="utf-8")
    with with_env(FAKE_GIT_TRACKED="|".join(REQUIRED), FAKE_GIT_OTHERS=""):
        row = run_all.tracked_row(root, git=git)
    check("a file whose imports cannot be read makes the row CRASH, not pass",
          row["status"] == "CRASH" and "broken.py" in row["reason"], str(row))


def test_real_tree() -> None:
    required, errors = run_all.required_files(run_all.ROOT)
    check("the real tree's imports can all be read", not errors, str(errors[:3]))
    for rel in ("awbp/safe_paths.py", "awbp/mcp_capabilities.py", "awbp/knowledge.py", "awbp/tests/run_all.py",
                "awbp/tests/conftest.py", "awbp/tests/test_org_tests_tracked.py"):
        check(f"the real closure requires {rel}", rel in required or not (run_all.ROOT / rel).is_file())


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    raw = tempfile.mkdtemp(prefix="eg-org-tracked-")
    try:
        root = Path(raw) / "checkout"
        build(root)
        bin_dir = Path(raw) / "bin"
        bin_dir.mkdir()
        test_closure(root)
        test_rows(root, bin_dir)
    finally:
        shutil.rmtree(raw, ignore_errors=True)
    test_real_tree()

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
