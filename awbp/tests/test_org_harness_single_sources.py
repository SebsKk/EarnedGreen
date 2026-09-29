#!/usr/bin/env python3
"""One definition each: the provenance ladder, the python3 rule, the probe's file
selection, the ownership rule, and public names for what other modules call.

Org-readiness O3 item 3 (audit-maintainability.json ranks 5, 16, 18, 19):

  * the provenance ladder lives only in coverage_manifest.PROVENANCE_RANK:
    oracle_plan.RANK is that dict, VALID_PROVENANCE is its key set;
  * harness_checks.portable_command is the only python3 rule: the pre-submit gate
    and project_detect call it, and project_detect's rule (every `python3` becomes
    the running interpreter, on every platform) is kept exactly;
  * the necessity probe selects files with harness_checks.EXCLUDED_DIRS and
    SKIP_SUFFIXES, the same sets as the baseline snapshot;
  * oracle_plan and host_rules share one ownership rule (own_source, contained);
  * harness_checks functions other modules call are public, and every harness_checks
    name the task-pack modules use exists.

    python -B awbp/tests/test_org_harness_single_sources.py
"""
from __future__ import annotations

import inspect
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))
os.environ.setdefault("AWBP_ANCHOR_DIR", tempfile.mkdtemp(prefix="awbp-test-anchors-"))

import coverage_manifest  # noqa: E402
import harness_checks  # noqa: E402
import host_rules  # noqa: E402
import necessity_probe  # noqa: E402
import oracle_plan  # noqa: E402
import pre_submit_gate  # noqa: E402
import project_detect  # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:400] if detail != '' else ''}")


def under_platform(platform: str, python3: str | None, fn):
    """Run fn() with sys.platform and shutil.which('python3') as given."""
    saved_platform, saved_which = sys.platform, shutil.which
    sys.platform = platform
    shutil.which = lambda name, *a, **k: python3 if name == "python3" else saved_which(name, *a, **k)
    try:
        return fn()
    finally:
        sys.platform, shutil.which = saved_platform, saved_which


def ladder() -> None:
    check("ladder: oracle_plan.RANK IS coverage_manifest.PROVENANCE_RANK",
          getattr(oracle_plan, "RANK", None) is coverage_manifest.PROVENANCE_RANK)
    check("ladder: VALID_PROVENANCE is the ladder's key set",
          coverage_manifest.VALID_PROVENANCE == set(coverage_manifest.PROVENANCE_RANK))
    source = inspect.getsource(coverage_manifest)
    check("ladder: VALID_PROVENANCE is derived in the source, not listed a second time",
          re.search(r"^VALID_PROVENANCE = set\(PROVENANCE_RANK\)$", source, re.M) is not None)
    check("ladder: oracle_plan defines no rank table of its own",
          re.search(r"^RANK\s*=\s*\{", inspect.getsource(oracle_plan), re.M) is None)


def python3_rule() -> None:
    check("python3: harness_checks.portable_command is public, the private copy gone",
          callable(getattr(harness_checks, "portable_command", None))
          and not hasattr(harness_checks, "_portable_command"))
    gate_source = inspect.getsource(pre_submit_gate)
    check("python3: the gate keeps no rewrite of its own", "list2cmdline" not in gate_source
          and "shutil.which" not in gate_source)
    original = getattr(harness_checks, "portable_command", None)
    harness_checks.portable_command = lambda command, **_: ["SENTINEL", command]
    try:
        routed = pre_submit_gate._portable_command(["python3", "-c", "pass"])
    finally:
        if original is not None:
            harness_checks.portable_command = original
    check("python3: the gate's re-execution goes through harness_checks.portable_command",
          routed == ["SENTINEL", ["python3", "-c", "pass"]], routed)
    check("python3: project_detect calls the same function",
          getattr(project_detect, "portable_command", None) is getattr(harness_checks, "portable_command", object()))
    if original is None:
        return
    commands = [["python3", "-m", "pytest", "-q", "-rA"], ["python3", "-m", "unittest", "discover", "-s", "tests", "-v"],
                ["npm", "test", "--silent"], ["node", "--test", "a.test.js"], ["go", "test", "-v", "./..."],
                ["python3", "tool.py", "python3"], ["py", "-3"], []]

    def old_rule(command):          # project_detect's rule before this round, verbatim
        return [sys.executable if part == "python3" else part for part in command]
    for platform, python3 in (("linux", "/usr/bin/python3"), ("linux", None), ("darwin", "/usr/bin/python3"),
                              ("win32", r"C:\python3.exe")):
        same = under_platform(platform, python3, lambda: [original(c, everywhere=True) for c in commands])
        check(f"python3: project_detect's rule is exact on {platform} (python3 on PATH: {bool(python3)})",
              same == [old_rule(c) for c in commands], same)
    calls: list = []
    saved_run = project_detect.subprocess.run

    class Done:
        returncode, stdout, stderr = 0, "", ""
    project_detect.subprocess.run = lambda argv, **kw: (calls.append(argv), Done())[1]
    try:
        under_platform("linux", "/usr/bin/python3",
                       lambda: project_detect.verify_test_command(Path(tempfile.gettempdir()), ["python3", "-c", "pass"]))
    finally:
        project_detect.subprocess.run = saved_run
    check("python3: the baseline test run still uses the running interpreter on Linux",
          any(argv and argv[0] == sys.executable for argv in calls if isinstance(argv, list) and argv[:1] != ["git"]),
          calls)
    # The default (check runner) rule is unchanged: only the leading token, only where needed.
    check("python3: default rule leaves a command alone where python3 runs",
          under_platform("linux", "/usr/bin/python3", lambda: original(["python3", "x.py"])) == ["python3", "x.py"])
    check("python3: default rule pins the leading token on Windows, nothing else",
          under_platform("win32", None, lambda: original(["python3", "x.py", "python3"]))
          == [sys.executable, "x.py", "python3"])


def probe_selection(root: Path) -> None:
    check("selection: the probe keeps no exclusion set of its own", not hasattr(necessity_probe, "_EXCLUDED_DIRS"))
    check("selection: the probe's changed_files is harness_checks.changed_files",
          necessity_probe.changed_files is getattr(harness_checks, "changed_files", None))
    base, ws = root / "base", root / "ws"
    for folder in (base, ws):
        folder.mkdir(parents=True)
        (folder / "a.py").write_text("x = 1\n", encoding="utf-8")
    (ws / "notes.txt").write_text("new\n", encoding="utf-8")
    (ws / "vendorx").mkdir()
    (ws / "vendorx" / "lib.py").write_text("y = 2\n", encoding="utf-8")
    before = sorted(necessity_probe.changed_files(base, ws))
    saved_suffixes = getattr(harness_checks, "SKIP_SUFFIXES", None)
    saved_dirs = getattr(harness_checks, "EXCLUDED_DIRS", None)
    harness_checks.SKIP_SUFFIXES = set(saved_suffixes or ()) | {".txt"}
    harness_checks.EXCLUDED_DIRS = set(saved_dirs or ()) | {"vendorx"}
    try:
        after = sorted(necessity_probe.changed_files(base, ws))
    finally:
        if saved_suffixes is None:
            del harness_checks.SKIP_SUFFIXES
        else:
            harness_checks.SKIP_SUFFIXES = saved_suffixes
        if saved_dirs is None:
            del harness_checks.EXCLUDED_DIRS
        else:
            harness_checks.EXCLUDED_DIRS = saved_dirs
    check("selection: the probe follows harness_checks.SKIP_SUFFIXES and EXCLUDED_DIRS",
          before == ["notes.txt", "vendorx/lib.py"] and after == [], {"before": before, "after": after})


def ownership(root: Path) -> None:
    check("ownership: host_rules uses oracle_plan's rule (own_source, contained)",
          getattr(host_rules, "own_source", None) is getattr(oracle_plan, "own_source", object())
          and getattr(host_rules, "contained", None) is getattr(oracle_plan, "contained", object())
          and not hasattr(host_rules, "_own") and not hasattr(host_rules, "EXCLUDED_PARTS"))
    repo = root / "repo"
    for rel in ("tokens.json", ".agentic/baseline-workspace/tokens.json", "third_party/lib/tokens.json",
                "tests/fixtures/tokens.json"):
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('{"color": {"brand": "#112233"}}', encoding="utf-8")
    oracle_plan._NESTED_CACHE.clear()
    found = sorted(path.relative_to(repo).as_posix() for path in host_rules.discover(repo))
    check("ownership: host discovery skips the harness snapshot, vendored code and fixtures, as oracle_plan does",
          found == ["tokens.json"], found)


def public_names() -> None:
    for name in ("portable_command", "run", "is_secret_file", "workspace_files", "EXCLUDED_DIRS", "SKIP_SUFFIXES"):
        check(f"public: harness_checks.{name} exists", hasattr(harness_checks, name))
    for name in ("_portable_command", "_run", "_is_secret_file", "_workspace_files", "_EXCLUDED_DIRS"):
        check(f"public: harness_checks.{name} is gone (no module needs the old name)", not hasattr(harness_checks, name))
    offenders = []
    for path in sorted(HERE.glob("*.py")):
        text = path.read_text(encoding="utf-8")
        for match in re.finditer(r"harness_checks\.(_[a-z]\w*)", text):
            offenders.append(f"{path.name}: harness_checks.{match.group(1)}")
    check("public: no awbp module reaches into harness_checks' private names", not offenders, offenders)
    # The task pack copies these beside harness_checks; every name they use must exist.
    missing = []
    for module in ("pre_submit_gate.py", "verification_loop.py"):
        text = (HERE / module).read_text(encoding="utf-8")
        for name in sorted(set(re.findall(r"harness_checks\.(?!py\b)(\w+)", text))):
            if not hasattr(harness_checks, name):
                missing.append(f"{module}: {name}")
    check("public: every harness_checks name the pack modules use exists", not missing, missing)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-org-single-"))
    try:
        for step in (ladder, python3_rule, public_names):
            try:
                step()
            except Exception as error:  # noqa: BLE001  a crash is a failed check, not a crashed file
                check(f"{step.__name__}: ran", False, f"{type(error).__name__}: {error}")
        for step in (probe_selection, ownership):
            try:
                step(root / step.__name__)
            except Exception as error:  # noqa: BLE001
                check(f"{step.__name__}: ran", False, f"{type(error).__name__}: {error}")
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
