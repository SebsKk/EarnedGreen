#!/usr/bin/env python3
"""host_rules --discover must not offer test files as host files
(issue-awbp-host-rules-offers-test-files).

Release 0.6.6 taught oracle_plan's host detector to skip anything its test
matcher recognises, after `e2e/theme-toggle.spec.ts` was offered as a
repository's design conventions. host_rules.discover, which --discover and the
eg_host_rules MCP tool both use, matched DISCOVERY globs such as **/theme*.js
with no test filter, and on 2026-09-27 listed e2e/theme-toggle.spec.js as a
host file. A test file exercises the values; it does not state them, and rules
extracted from it describe the test.

    python -B tests/test_fix_host_rules_test_files.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import host_rules           # noqa: E402
import oracle_plan          # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def write(root: Path, rel: str, body: str) -> None:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")


TEST_FILES = ["e2e/theme-toggle.spec.js", "src/theme.test.js", "src/theme_test.js",
              "tests/tokens.spec.ts"]
HOST_FILES = ["src/theme.js", "design/tokens.json"]


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    base = Path(tempfile.mkdtemp(prefix="eg-fix-host-tests-"))
    try:
        body = "export const THEME = { primary: '#123456' };\n"
        for rel in TEST_FILES:
            write(base, rel, body)
        write(base, "src/theme.js", body)
        write(base, "design/tokens.json", '{"color": {"primary": "#123456"}}')

        hits = {p.relative_to(base).as_posix() for p in host_rules.discover(base)}
        for rel in TEST_FILES:
            # Only files oracle_plan's own matcher calls tests are in scope: the
            # fix is to apply that same exclusion, not to invent a new one.
            if oracle_plan.TEST_FILE.match(Path(rel).name):
                check(f"discover skips test file {rel}", rel not in hits, str(sorted(hits)))
        for rel in HOST_FILES:
            check(f"discover still finds host file {rel}", rel in hits, str(sorted(hits)))

        out = subprocess.run([sys.executable, "-B", str(HERE / "host_rules.py"),
                              "--repo", str(base), "--discover"],
                             capture_output=True, text=True, encoding="utf-8",
                             errors="replace", timeout=60)
        check("--discover CLI does not list the spec file",
              "theme-toggle.spec" not in out.stdout, out.stdout.strip()[:300])
        check("--discover CLI still lists the real host file",
              "theme.js" in out.stdout.replace("\\", "/"), out.stdout.strip()[:300])
    finally:
        shutil.rmtree(base, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
