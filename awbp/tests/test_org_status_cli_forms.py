#!/usr/bin/env python3
"""eg_status gives the agent a runnable command for every shell it may use.

The P2 round made eg_paths.cli_command run unchanged in cmd, Git Bash and POSIX sh, and
added eg_paths.cli_command_powershell for Windows PowerShell and pwsh (they differ only
when the interpreter path has a space and no space-free form exists, e.g. a venv on a
drive without 8.3 names). eg_status, the one place an MCP agent learns the command, must
return both, declare both in its output schema, and the server instructions must say so.

    python -B tests/test_org_status_cli_forms.py
"""
from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))
HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import eg_paths  # noqa: E402
import knowledge  # noqa: E402
import mcp_server  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def main() -> int:
    kb = knowledge.Knowledge(HERE.parent)
    status = mcp_server.k_status(kb, {})
    check("eg_status returns `cli`", status.get("cli") == eg_paths.cli_command(), str(status.get("cli")))
    check("eg_status returns `cli_powershell`, the PowerShell form",
          status.get("cli_powershell") == eg_paths.cli_command_powershell(), str(status.get("cli_powershell")))
    schema = mcp_server.OUTPUT_SCHEMAS["eg_status"]
    properties = schema.get("properties", {}) if isinstance(schema, dict) else {}
    check("eg_status's output schema declares cli_powershell", "cli_powershell" in properties, str(list(properties)))
    check("the server instructions name cli_powershell for PowerShell", "cli_powershell" in mcp_server.INSTRUCTIONS)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
