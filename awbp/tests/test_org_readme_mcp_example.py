#!/usr/bin/env python3
"""The README's "Try the server without a host" script runs, exactly as printed.

Found by both stranger runs (Windows and WSL, 2026-09-28): the README said how to register the
server with a host, but had nothing for driving its stdio protocol directly, so both strangers
had to read MCP-PROTOCOL-NOTES.md and call tools/list to learn the argument names. The README
now carries a short script. This test takes the script from README.md itself (so the two cannot
drift), fills in this clone's path, and runs it from a folder outside the checkout: it must
exit 0, list the tools with their argument names, and print eg_status and an eg_check_plan answer.

    python -B tests/test_org_readme_mcp_example.py
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def readme_script() -> str:
    text = (REPO / "README.md").read_text(encoding="utf-8")
    at = text.find("#### Try the server without a host")
    match = re.search(r"```python\n(.*?)```", text[at:], re.S) if at >= 0 else None
    return match.group(1) if match else ""


def main() -> int:
    script = readme_script()
    check("README.md has the 'Try the server without a host' script", bool(script))
    if not script:
        return report()
    check("... with the <earned-green> placeholder the reader replaces", '"<earned-green>"' in script)
    root = Path(tempfile.mkdtemp(prefix="awbp-readme-mcp-"))
    try:
        path = root / "try_mcp.py"
        path.write_text(script.replace("<earned-green>", REPO.as_posix()), encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_MCP_ALL_TOOLS", "AWBP_MCP_ROOTS")}
        env["PYTHONIOENCODING"] = "utf-8"
        done = subprocess.run([sys.executable, "-B", str(path)], cwd=root, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env, timeout=300)
        out = done.stdout
        check("the script exits 0", done.returncode == 0, f"exit {done.returncode}: {done.stderr[-600:]}")
        check("... it prints each tool with its argument names (eg_check_plan takes plan)",
              re.search(r"^eg_check_plan \[.*'plan'.*\]$", out, re.M) is not None, out[:600])
        stated = re.search(r"outside the Earned Green checkout, the server lists (\d+) tools",
                           (REPO / "README.md").read_text(encoding="utf-8"))
        listed = len(re.findall(r"^eg_\w+ \[", out, re.M))
        check("... it lists exactly the number of tools README.md says are served outside the checkout",
              stated is not None and listed == int(stated.group(1)),
              f"README says {stated.group(1) if stated else 'nothing'}, the server listed {listed}")
        check("... eg_status answers with the runnable cli", re.search(r"^cli: .*awbp\.py", out, re.M) is not None,
              out[-1200:])
        check("... eg_check_plan answers", "plan" in out.lower() and "Traceback" not in done.stderr,
              done.stderr[-400:])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return report()


def report() -> int:
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
