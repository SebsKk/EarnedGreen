#!/usr/bin/env python3
"""awbp/diff_oracle.py's command line must fail clearly when its driver is missing.

Defect issue-diff-oracle-cli-driver: the CLI shells to node with
awbp/diff_oracle_driver.mjs, which does not exist in this repository. The run
wrote a corpus file next to --output and then died with a RuntimeError
traceback wrapping node's MODULE_NOT_FOUND, never saying what does work: the
library entry points derive(), derive_relational() and evaluate(), driven by
awbp/oracle_cli.py.

Pinned here, on a TEMP COPY of diff_oracle.py (so the test holds even if a
driver is later added next to the real module):
  * the CLI exits non-zero with no Python traceback;
  * the message names the missing driver and the entry points that work;
  * nothing is written (no corpus file, no output);
  * capture() raises a RuntimeError naming the driver (harness_checks catches
    RuntimeError and fails closed, so that contract is kept);
  * the library entry points still work.

    python -B tests/test_fix_diff_oracle_cli.py
"""
from __future__ import annotations

import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
SOURCE = HERE.parent / "diff_oracle.py"

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def load_copy(path: Path):
    spec = importlib.util.spec_from_file_location("diff_oracle_copy", path)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(module)
    return module


def test_cli(work: Path, script: Path) -> None:
    for name in ("before", "after", "out"):
        (work / name).mkdir()
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    done = subprocess.run([sys.executable, "-B", str(script), "--before", str(work / "before"),
                           "--after", str(work / "after"), "--output", str(work / "out" / "derived.json")],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=180)
    text = done.stdout + done.stderr
    check("CLI exits non-zero without its driver", done.returncode != 0, f"exit={done.returncode}")
    check("CLI prints no Python traceback", "Traceback" not in text, text.strip()[-200:])
    check("message names the missing driver", "diff_oracle_driver.mjs" in text, text.strip()[-200:])
    check("message names the working library entry points",
          all(word in text for word in ("derive(", "derive_relational(", "evaluate(", "oracle_cli.py")),
          text.strip()[-200:])
    written = sorted(p.name for p in (work / "out").iterdir())
    check("CLI writes nothing when it cannot run", not written, f"{written}")


def test_library(work: Path, module) -> None:
    raised = None
    try:
        module.capture(work, work / "corpus.json")
    except RuntimeError as error:
        raised = str(error)
    except Exception as error:  # noqa: BLE001 - any other type is the defect
        raised = f"WRONG TYPE {type(error).__name__}: {error}"
    check("capture() raises RuntimeError naming the missing driver",
          raised is not None and not raised.startswith("WRONG TYPE") and "diff_oracle_driver.mjs" in raised,
          str(raised)[:200])
    before = {"i": ["text:a"]}
    after = {"i": ["text:a", "text:b"]}
    derived = module.derive(before, after, [])
    check("derive() still works as a library", len(derived["admitted"]) > 0)
    outcome = module.evaluate(derived["admitted"], after)
    check("evaluate() still works as a library", outcome["green"] is True)
    check("derive_relational() still works as a library",
          len(module.derive_relational(before, after, [])["admitted"]) > 0)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    raw = tempfile.mkdtemp(prefix="eg-fix-diff-oracle-")
    try:
        work = Path(raw)
        script = work / "diff_oracle.py"
        shutil.copy2(SOURCE, script)
        test_cli(work, script)
        test_library(work, load_copy(script))
    finally:
        shutil.rmtree(raw, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
