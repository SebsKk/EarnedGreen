#!/usr/bin/env python3
"""P2 M7: prepare_context.prepare and awbp.cmd_task stay split into named steps.

The maintainability audit found both too long to review (241 and 220 lines), and the
next round grew them (269 and 245). They were split along their own comment headers
into one function per step, with no behaviour change: a differential over 34 task
preparations (every mode, forced modes, spec-first, declared and undeclared strategy,
archive, refusal, --task-file, --json) gave identical stdout, --json objects and
.agentic trees before and after (the P2 log names the harness). This test keeps them
from growing back and checks the steps are still separate functions.

    python -B awbp/tests/test_org_cli2_function_size.py
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

AWBP_DIR = Path(__file__).resolve().parents[1]
LIMIT = 80
STEPS = {
    "prepare_context.py": ("prepare", ["_route_within_scope", "_evidence_record", "_write_continuity",
                                       "_write_protected_inputs", "_copy_context_modules", "_copy_pack_modules",
                                       "_freeze_check_suite", "_write_spec", "_enforcement_record",
                                       "_prompt_appendix"]),
    "awbp.py": ("cmd_task", ["_task_declaration", "_claim_and_archive", "_write_task_file", "_apply_recorded_facts",
                             "_run_prepare", "_say_skipped_snapshot", "_ask_where_state_lives", "_task_oracle_plan",
                             "_record_task_strategy", "_say_prepared"]),
}

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail) if detail and not condition else ''}")


def main() -> int:
    for file_name, (entry, steps) in STEPS.items():
        tree = ast.parse((AWBP_DIR / file_name).read_text(encoding="utf-8"))
        functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
        node = functions.get(entry)
        size = node.end_lineno - node.lineno + 1 if node else None
        check(f"{file_name}: {entry} is at most {LIMIT} lines", size is not None and size <= LIMIT, f"{size} lines")
        missing = [name for name in steps if name not in functions]
        check(f"{file_name}: {entry}'s steps are named functions", not missing, missing)
        called = {sub.func.id for sub in ast.walk(node) if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)} \
            if node else set()
        uncalled = [name for name in steps if name not in called and not any(
            name in {c.func.id for c in ast.walk(functions[other]) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
            for other in steps if other in functions)]
        check(f"{file_name}: {entry} (or one of its steps) calls every step", not uncalled, uncalled)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.dont_write_bytecode = True
    raise SystemExit(main())
