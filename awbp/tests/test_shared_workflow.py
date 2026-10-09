#!/usr/bin/env python3
"""The shared reusable workflow Earned Green publishes for product repositories.

Earned Green serves .github/workflows/eg-required.yml so a product repository's eg-ci.yml can call it as
Hermes-Intelligence/EarnedGreen/.github/workflows/eg-required.yml@<sha> instead of keeping a copy (the
repository's Actions access is "accessible from repositories in the organization"). It must be the promoted
template awbp/templates/ci/eg-required.yml byte for byte, and it must only be callable: `on: workflow_call` and
nothing else, so it never runs on Earned Green's own pushes.

    python -B awbp/tests/test_shared_workflow.py
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.dont_write_bytecode = True

ROOT = Path(__file__).resolve().parents[2]
TEMPLATE = ROOT / "awbp" / "templates" / "ci" / "eg-required.yml"
SHARED = ROOT / ".github" / "workflows" / "eg-required.yml"
PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail) if detail and not condition else ''}")


def test_shared_copy() -> None:
    check("the shared workflow .github/workflows/eg-required.yml exists", SHARED.is_file())
    if not SHARED.is_file():
        return
    shared, template = SHARED.read_bytes(), TEMPLATE.read_bytes()
    first = next((i for i, (a, b) in enumerate(zip(shared, template)) if a != b), min(len(shared), len(template)))
    check("the shared workflow is the promoted template awbp/templates/ci/eg-required.yml, byte for byte "
          "(copy the template over it when a release changes it)", shared == template,
          f"{len(shared)} against {len(template)} bytes, first difference at byte {first}")
    try:
        import yaml
    except ImportError:
        print("SKIP: PyYAML is not installed, so the trigger of the shared workflow was not read")
        return
    data = yaml.safe_load(shared.decode("utf-8"))
    on = data.get("on", data.get(True))           # YAML 1.1 reads a bare `on` key as True
    check("the shared workflow is only callable (on: workflow_call and nothing else), so it never runs on its own",
          isinstance(on, dict) and list(on) == ["workflow_call"], on if not isinstance(on, dict) else list(on))


def main() -> int:
    test_shared_copy()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
