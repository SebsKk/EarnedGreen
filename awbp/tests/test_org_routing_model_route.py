#!/usr/bin/env python3
"""resolve_capability_profile answers every model-route case that tools/model-route.ps1 answers.

The maintainability audit found model resolution implemented twice (tools/model-route.ps1
and this module), already returning different policy output; its fix is for model-route.ps1
to shell out here. That is only safe when this module answers Evals/model-routing-cases.json
the same way: the selector, `recommendation_only`, and the error wording the cases check.

    python -B awbp/tests/test_org_routing_model_route.py
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))
sys.dont_write_bytecode = True

import resolve_capability_profile as rcp  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def norm(text: str) -> str:
    return " ".join(text.split()).lower()


def main() -> int:
    cases = [c for c in json.loads((ROOT / "Evals/model-routing-cases.json").read_text(encoding="utf-8-sig"))["cases"]
             if not c.get("task")]
    check("control: the Evals file has provider cases", len(cases) >= 3, str(len(cases)))
    for case in cases:
        args = (case["provider"], case["profile"], case.get("risk", "low"), case.get("explicit_selector"))
        try:
            decision, error = rcp.resolve(*args), None
        except ValueError as exc:
            decision, error = None, str(exc)
        if case.get("expected_error"):
            check(f"{case['id']}: refused with the wording the case checks ({case['expected_error']!r})",
                  error is not None and norm(case["expected_error"]) in norm(error), str(error))
        else:
            check(f"{case['id']}: selector {case['expected_selector']!r} and recommendation_only true",
                  decision is not None and decision["selector"] == case["expected_selector"]
                  and decision.get("recommendation_only") is True, json.dumps(decision)[:200] if decision else error)
    refused = next(c for c in cases if c.get("expected_error"))
    cmd = [sys.executable, "-B", str(AWBP / "resolve_capability_profile.py"), "--provider", refused["provider"],
           "--profile", refused["profile"], "--risk", refused.get("risk", "low")]
    if refused.get("explicit_selector"):
        cmd += ["--explicit-selector", refused["explicit_selector"]]
    done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"), timeout=120)
    check("the CLI refuses with a one-line reason on stderr, not a traceback",
          done.returncode != 0 and "Traceback" not in done.stderr and norm(refused["expected_error"]) in norm(done.stderr),
          f"exit={done.returncode} {done.stderr[-200:]!r}")
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
