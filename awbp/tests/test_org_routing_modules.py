#!/usr/bin/env python3
"""awbp/modules/ holds only copies something reads, none has drifted from Core, and no reader points at a gone copy.

awbp/modules/{objective-integrity,reliability-contract,verification-loop}.md were
copies of Core/knowledge-modules that no code read; a pending release rewrites the
Core copies of two of them, which would have left stale duplicates looking live.
risk-discovery.md was the one copy read (awbp/prepare_context.py copied it into the
pack) until prepare_context read Core/knowledge-modules/risk-discovery.md directly.

    python -B awbp/tests/test_org_routing_modules.py
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
ROOT = AWBP.parent
PASS, FAIL = [], []
# A reader names a copy as a path under awbp's 'modules' folder, e.g. HERE / "modules" / "x.md".
READ = re.compile(r"""HERE\s*/\s*["']modules["']\s*/\s*["']([\w.-]+\.md)["']|awbp[/\\]modules[/\\]([\w.-]+\.md)""")


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def code_files() -> list[Path]:
    files = list(AWBP.glob("*.py"))
    for folder in ("tools", "Evals", "Setup"):
        files += [p for p in (ROOT / folder).rglob("*") if p.suffix in (".py", ".ps1", ".sh") and "reports" not in p.parts]
    return files


def main() -> int:
    copies = sorted((AWBP / "modules").glob("*.md")) if (AWBP / "modules").is_dir() else []
    sources = {p: p.read_text(encoding="utf-8", errors="replace") for p in code_files()}
    wanted: dict[str, list[str]] = {}
    for path, text in sources.items():
        for match in READ.finditer(text):
            wanted.setdefault(match.group(1) or match.group(2), []).append(str(path.relative_to(ROOT)))
    for copy in copies:
        check(f"awbp/modules/{copy.name} has a reader", copy.name in wanted)
        core = ROOT / "Core" / "knowledge-modules" / copy.name
        check(f"awbp/modules/{copy.name} is identical to Core/knowledge-modules/{copy.name}",
              core.is_file() and core.read_bytes() == copy.read_bytes())
    missing = {name: readers for name, readers in wanted.items() if not (AWBP / "modules" / name).is_file()}
    check("no code reads a copy under awbp/modules/ that is not there", not missing, str(missing))
    unread = [c.name for c in copies if c.name not in wanted]
    check(f"awbp/modules/ holds only copies something reads ({len(copies)} held)", not unread, str(unread))
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
