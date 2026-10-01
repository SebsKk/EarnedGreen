#!/usr/bin/env python3
"""Every message in the harness says what to do next, runnably.

Org-readiness O3 item 5 (audit-agent-access.json findings on the symbol sweep,
the oracle plan, eg_host_rules and eg_coverage_manifest):

  * a symbol-sweep failure names its remedy: record the consumer under
    consumer_inspections in .agentic/evidence.json, with the awbp evidence command that does it;
  * the oracle plan's diff-derived row gives the full oracle_cli derive command
    (this interpreter, -B, the absolute path) and the guide Setup/oracle-guide.md;
  * host_rules' "no host files" line gives a runnable oracle_plan command and the
    MCP tool name eg_oracle_plan;
  * coverage_manifest refuses bad input with a ManifestError (a ValueError) that
    says what to fix and lists the allowed provenance values, short and path-free.

    python -B awbp/tests/test_org_harness_messages.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

import coverage_manifest  # noqa: E402
import harness_checks  # noqa: E402
import oracle_plan  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:500] if detail != '' else ''}")


def symbol_sweep(root: Path) -> None:
    base, ws = root / "base", root / "ws"
    for folder in (base, ws):
        folder.mkdir(parents=True)
        (folder / "use.py").write_text("from mod import value\nprint(value())\n", encoding="utf-8")
    (base / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (ws / "mod.py").write_text("def value():\n    return 2\n", encoding="utf-8")
    record = {"inventory": {p.name: harness_checks.sha256_bytes(p) for p in base.iterdir()}, "snapshot": "complete"}
    report = harness_checks.run_suite({"checks": [{"id": "symbol-sweep", "kind": "symbol-sweep"}]}, ws,
                                      evidence={}, baseline_record=record, baseline_dir=base)
    reasons = [f.get("reason", "") for row in report["checks"] for f in row["failures"]]
    text = " ".join(reasons)
    check("sweep: the failure still names the consumer file", "use.py" in text, reasons)
    check("sweep: the failure names the remedy and where it goes",
          "consumer_inspections" in text and ".agentic/evidence.json" in text, reasons)
    check("sweep: the failure gives the command that records this file (E1: never a hand edit)",
          'evidence inspected "use.py" --note' in text, reasons)
    report = harness_checks.run_suite({"checks": [{"id": "symbol-sweep", "kind": "symbol-sweep"}]}, ws,
                                      evidence={"consumer_inspections": [{"path": "use.py", "note": "still prints"}]},
                                      baseline_record=record, baseline_dir=base)
    check("sweep: following the remedy clears the failure", report["green"], report["checks"])


def oracle_plan_derive(root: Path) -> None:
    repo = root / "repo"
    repo.mkdir(parents=True)
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    real = oracle_plan.safe_git.capture

    def fake(_repo, *args, **_kw):
        return "abc123 fix the rounding bug\ndef456 add a feature\n" if args[:1] == ("log",) else ""
    oracle_plan.safe_git.capture = fake
    try:
        oracle_plan._NESTED_CACHE.clear()
        rows = {row["source"]: row for row in oracle_plan.detect(repo)}
        rendered = oracle_plan.render(oracle_plan.plan(repo))
    finally:
        oracle_plan.safe_git.capture = real
    how = str((rows.get("diff-derived") or {}).get("how"))
    cli = HERE / "oracle_cli.py"
    guide = HERE.parent / "Setup" / "oracle-guide.md"
    # P2 N3: eg_paths prints the interpreter in a form every shell runs (forward slashes,
    # an 8.3 short path or a bare python on PATH), so its runnable form is what appears.
    import eg_paths
    check("oracle plan: the diff-derived row gives the running interpreter and oracle_cli's absolute path",
          (sys.executable in how or eg_paths.join_command([sys.executable]) in how) and str(cli) in how
          and " derive " in how, how)
    check("oracle plan: the command carries the repo and the refs to fill in",
          f"--repo {repo}" in how.replace('"', "") and "--before-ref" in how and "--after-ref" in how, how)
    check("oracle plan: it points at the guide by its absolute path", str(guide) in how, how)
    check("oracle plan: the capture placeholder is \"{python}\" in double quotes, with a note why "
          "(Windows PowerShell rewrites a bare {python})", '--capture "{python}"' in how and "double quotes" in how, how)
    check("oracle plan: the rendered plan prints that command", str(cli) in rendered, rendered[-600:])


def host_rules_cli(root: Path) -> None:
    empty = root / "empty"
    empty.mkdir(parents=True)
    completed = subprocess.run([sys.executable, "-B", str(HERE / "host_rules.py"), "--repo", str(empty), "--discover"],
                               capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = completed.stdout
    check("host_rules: no host files says so and exits 1", completed.returncode == 1 and "no host files" in out, out)
    check("host_rules: and gives a runnable oracle_plan command and the MCP name eg_oracle_plan",
          str(HERE / "oracle_plan.py") in out and "eg_oracle_plan" in out, out)


def raises(dimensions, checks) -> tuple[str, str]:
    try:
        coverage_manifest.build(dimensions, checks)
    except Exception as error:  # noqa: BLE001  the type is part of what is checked
        return type(error).__name__, str(error)
    return "", ""


def coverage_errors() -> None:
    error_type = getattr(coverage_manifest, "ManifestError", None)
    check("coverage: ManifestError exists and is a ValueError",
          isinstance(error_type, type) and issubclass(error_type, ValueError))
    allowed = sorted(coverage_manifest.PROVENANCE_RANK)
    kind, text = raises([{"id": "d1", "statement": "s"}], [{"id": "c1", "covers": ["d1"], "provenance": "vibes"}])
    check("coverage: an unknown provenance names it and lists every allowed value",
          kind == "ManifestError" and "vibes" in text and all(name in text for name in allowed), text)
    kind, text = raises([{"id": "d1", "statement": "a"}, {"id": "d1", "statement": "b"}], [])
    check("coverage: a duplicate id names the id and says what to do",
          kind == "ManifestError" and "d1" in text and "its own id" in text, text)
    kind, text = raises([{"statement": "no id here"}], [])
    check("coverage: a dimension without an id is a ManifestError saying so, not a KeyError",
          kind == "ManifestError" and "has no id" in text, (kind, text))
    kind, text = raises([{"id": "d1"}], [{"covers": ["d1"], "provenance": "authored"}])
    check("coverage: a check without an id says what a check needs",
          kind == "ManifestError" and "provenance" in text and "covers" in text, text)
    kind, text = raises([{"id": "d1"}], [{"id": "c1", "covers": "d1", "provenance": "authored"}])
    check("coverage: covers given as a string is refused, not split into characters",
          kind == "ManifestError" and "list of dimension ids" in text, (kind, text))
    kind, text = raises([{"id": "d1"}], [{"id": "c1", "covers": None, "provenance": "authored"}])
    check("coverage: covers null means covers nothing (no crash)", kind == "", (kind, text))
    long_id = "x" * 300
    kind, text = raises([{"id": "d1"}], [{"id": long_id, "covers": ["d1"], "provenance": "nope"}])
    check("coverage: messages stay short (a caller's long id is cut)", 0 < len(text) < 400, len(text))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-org-messages-"))
    try:
        for step in (symbol_sweep, oracle_plan_derive, host_rules_cli):
            try:
                step(root / step.__name__)
            except Exception as error:  # noqa: BLE001  a crash is a failed check, not a crashed file
                check(f"{step.__name__}: ran", False, f"{type(error).__name__}: {error}")
        try:
            coverage_errors()
        except Exception as error:  # noqa: BLE001
            check("coverage_errors: ran", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
