#!/usr/bin/env python3
"""Org readiness O1, items 6 and 8: the task pack's integrity, and where prepare_context reads from.

Item 6 (maintainability finding 6). `awbp check` and the gate run the module copies
frozen into .agentic when the task started; `awbp probe` runs the live awbp. The
copied modules were listed by hand in two places (prepare_context's copy calls and
awbp.py's LEGACY_TASK_STATE), each copy's lazy imports had to be copied by hand, and
nothing recorded which awbp wrote the pack. Now:
  * one PACK_MODULES in prepare_context is used for copying and read by awbp.py;
  * each copied module's import closure is inside PACK_MODULES;
  * enforcement.json carries `pack`: the manifest release and each copy's sha256;
  * `awbp check` and `awbp probe` warn in plain words when the live awbp differs
    from the pack, or a copy differs from its stamp.

Item 8. prepare_context adopts eg_paths.find_root (no own root finder, no
"AgenticWorkBestPractices root not found"), copies risk-discovery.md from
Core/knowledge-modules/, and reads the mode policy through adaptive_router.policy_path
(the file the router itself routed with), not a local-first awbp/modes.json.

    python -B awbp/tests/test_org_cli_pack.py
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
ROOT = AWBP_DIR.parent
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o1-pack-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


OPTIONAL_GUARDS = {"ImportError", "ModuleNotFoundError", "Exception", "BaseException"}


def _guarded(handler_types: list[ast.ExceptHandler]) -> bool:
    for handler in handler_types:
        if handler.type is None:
            return True
        names = handler.type.elts if isinstance(handler.type, ast.Tuple) else [handler.type]
        if any(isinstance(n, ast.Name) and n.id in OPTIONAL_GUARDS for n in names):
            return True
    return False


def local_imports(module: str) -> tuple[set[str], set[str]]:
    """(required, optional) awbp modules a module imports, at any depth of its code
    (lazy imports included). An import inside a `try` whose handler catches
    ImportError (or a parent of it) has a fallback, so it is optional."""
    local = {path.stem for path in AWBP_DIR.glob("*.py")}
    tree = ast.parse((AWBP_DIR / f"{module}.py").read_text(encoding="utf-8-sig"))
    required, optional = set(), set()

    def visit(node: ast.AST, guarded: bool) -> None:
        if isinstance(node, ast.Try):
            inner = guarded or _guarded(node.handlers)
            for child in node.body:
                visit(child, inner)
            for child in [*node.handlers, *node.orelse, *node.finalbody]:
                visit(child, guarded)
            return
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            names = [node.module.split(".")[0]]
        for name in names:
            if name in local and name != module:
                (optional if guarded else required).add(name)
        for child in ast.iter_child_nodes(node):
            visit(child, guarded)

    visit(tree, False)
    return required, optional - required


def closure(modules: set[str]) -> tuple[set[str], set[str]]:
    """(required closure, optional imports seen on the way)."""
    seen, optional, todo = set(), set(), list(modules)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        required, extra = local_imports(name)
        optional |= extra
        todo.extend(required - seen)
    return seen, optional - seen


def workspace(name: str, task: str) -> Path:
    ws = SANDBOX / name
    (ws / "tests").mkdir(parents=True)
    (ws / "tests" / "test_a.py").write_text("import unittest\n\nclass T(unittest.TestCase):\n"
                                            "    def test_a(self):\n        self.assertTrue(True)\n", encoding="utf-8")
    (ws / "mod.py").write_text("# a comment with a tpyo\ndef value():\n    return 1\n", encoding="utf-8")
    (ws / ".agentic").mkdir()
    (ws / ".agentic" / "task.md").write_text(task, encoding="utf-8")
    return ws


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().lower()


def test_one_list_and_closure() -> None:
    import prepare_context
    import awbp as cli
    modules = getattr(prepare_context, "PACK_MODULES", None)
    check("item 6: prepare_context.PACK_MODULES exists", isinstance(modules, tuple) and modules, modules)
    names = {name if isinstance(name, str) else name[0] for name in (modules or ())}
    check("item 6: every PACK_MODULES entry is an awbp module that exists",
          names and all((AWBP_DIR / name).is_file() for name in names), sorted(names))
    check("item 6: awbp.py reads the pack's modules from PACK_MODULES",
          set(getattr(cli, "pack_module_names", lambda: set())()) == names)
    lists = []
    for node in ast.walk(ast.parse(AWBP_PY.read_text(encoding="utf-8"))):
        if isinstance(node, (ast.Set, ast.List, ast.Tuple)):
            held = {e.value for e in node.elts if isinstance(e, ast.Constant) and e.value in names}
            if len(held) >= 2:
                lists.append(sorted(held))
    check("item 6: awbp.py keeps no second, hand-kept list of the pack's module files", not lists, lists)
    source = (AWBP_DIR / "prepare_context.py").read_text(encoding="utf-8")
    copies = [line.strip() for line in source.splitlines() if "shutil.copyfile(HERE" in line]
    check("item 6: prepare_context copies awbp modules only from PACK_MODULES (one copy call)",
          len(copies) == 1, copies)
    stems = {name[:-3] for name in names}
    required, optional = closure(stems)
    # Guarded imports count too: the gate imports harness_checks inside a try, and a
    # lite pack without it re-ran `python3 ...` evidence as written (exit 9009).
    missing = (required | optional) - stems
    check("item 6: each copied module's import closure, guarded imports included, is inside PACK_MODULES",
          not missing, sorted(missing))
    check("fixture: the closure is really walked (pre_submit_gate reaches harness_checks and objective_compiler)",
          {"harness_checks", "objective_compiler"} <= required | optional, sorted(required | optional))


def test_every_pack_holds_its_closure() -> None:
    """In a REAL pack of each kind, every module present can import what it imports."""
    import prepare_context
    for label, task, forced in (("lite", "Fix a typo in a comment", None),
                                ("standard", "Change value() in mod.py so it returns 2.", "standard")):
        ws = workspace(f"closure-{label}", task)
        result = prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode=forced)
        present = {path.stem for path in (ws / ".agentic").glob("*.py")}
        required, optional = closure(present)
        missing = (required | optional) - present
        check(f"item 6: a {label} pack ({result.get('mode')}) holds the import closure of every module it carries, "
              f"guarded imports included", result.get("mode") == label and not missing,
              f"mode {result.get('mode')}, missing {sorted(missing)}")
        check(f"item 6: a {label} pack carries harness_checks (the gate calls it in every pack)",
              "harness_checks" in present, sorted(present))


def test_stamp_and_skew() -> None:
    import prepare_context
    ws = workspace("stamp", "Change value() in mod.py so it returns 2.")
    prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode="standard")
    agentic = ws / ".agentic"
    enforcement = json.loads((agentic / "enforcement.json").read_text(encoding="utf-8"))
    stamp = enforcement.get("pack") or {}
    manifest = json.loads((ROOT / "Runtime" / "stable" / "manifest.json").read_text(encoding="utf-8-sig"))
    check("item 6: enforcement.json stamps the manifest release", stamp.get("release") == manifest["release"], stamp)
    stamped = stamp.get("modules") or {}
    copied = {path.name for path in agentic.glob("*.py")}
    check("item 6: the stamp names exactly the copied modules", set(stamped) == copied and copied, sorted(copied))
    check("item 6: each stamped sha256 is the copy's", all(stamped.get(n, "").lower() == sha(agentic / n)
                                                          for n in copied))

    def run(*args: str) -> str:
        env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE")}
        env["NO_COLOR"] = "1"
        done = subprocess.run([sys.executable, "-B", str(AWBP_PY), "--workspace", str(ws), *args], cwd=SANDBOX,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", env=env, timeout=600)
        return done.stdout + done.stderr

    clean = run("check")
    check("item 6: a fresh pack gives no skew warning", "NOTE - this task's pack" not in clean
          and "WARNING - the pack" not in clean, clean[-400:])
    # The pack's copy edited after the task started (its stamp says otherwise).
    copy = agentic / "harness_checks.py"
    copy.write_text(copy.read_text(encoding="utf-8") + "\n# edited inside the pack\n", encoding="utf-8")
    for sub in ("check", "probe"):
        out = run(sub)
        check(f"item 6: awbp {sub} warns in plain words that the pack's copy was edited",
              "harness_checks.py" in out and "differs from the one written when the task started" in out, out[-600:])
    # The live awbp differs from the pack (the copy and its stamp agree, the live file does not).
    stamp["modules"]["harness_checks.py"] = sha(copy)
    stamp["release"] = "0.0.1-older"
    enforcement["pack"] = stamp
    (agentic / "enforcement.json").write_text(json.dumps(enforcement), encoding="utf-8")
    for sub in ("check", "probe"):
        out = run(sub)
        check(f"item 6: awbp {sub} says the live awbp differs from the pack (release and module)",
              "0.0.1-older" in out and "harness_checks.py" in out and "live" in out
              and "differs from the one written" not in out, out[-600:])


def test_prepare_context_sources() -> None:
    import eg_paths
    import prepare_context
    import adaptive_router
    source = (AWBP_DIR / "prepare_context.py").read_text(encoding="utf-8")
    check("item 8: prepare_context has no root finder of its own and no old project name",
          "def repo_root" not in source and "AgenticWorkBestPractices" not in source)
    check("item 8: prepare_context.REPO is eg_paths.find_root()", prepare_context.REPO == eg_paths.find_root())

    # risk-discovery.md is copied from Core/knowledge-modules (spec-first packs only).
    ws = workspace("spec", "Build the export feature the way the rest of the app does it.")
    sources: list[str] = []
    real_copy, real_route = prepare_context.shutil.copyfile, prepare_context.route

    def spying_copy(src, dst, *a, **k):
        sources.append(str(Path(src).resolve()))
        return real_copy(src, dst, *a, **k)

    def with_spec(*a, **k):
        decision = real_route(*a, **k)
        if "spec-synthesis" not in decision["capabilities"]:
            decision["capabilities"] = [*decision["capabilities"], "spec-synthesis"]
        return decision

    prepare_context.shutil.copyfile, prepare_context.route = spying_copy, with_spec
    try:
        prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [], forced_mode="standard")
    finally:
        prepare_context.shutil.copyfile, prepare_context.route = real_copy, real_route
    risk = [s for s in sources if s.endswith("risk-discovery.md")]
    expected = str((ROOT / "Core" / "knowledge-modules" / "risk-discovery.md").resolve())
    check("item 8: risk-discovery.md is copied from Core/knowledge-modules", risk == [expected], risk)

    # The lite boundary comes from the policy the router routed with.
    modes = json.loads((ROOT / "Runtime" / "adaptive-modes.json").read_text(encoding="utf-8-sig"))
    for mode in modes["modes"]:
        if mode["id"] == "lite":
            mode["trivial_boundary"] = {**mode.get("trivial_boundary", {}), "max_requirements": 0}
    patched_file = SANDBOX / "modes-boundary-0.json"
    patched_file.write_text(json.dumps(modes), encoding="utf-8")
    real_policy = adaptive_router.policy_path

    def policy(local_name, stable_name, *a, **k):
        return patched_file if local_name == "modes.json" else real_policy(local_name, stable_name, *a, **k)

    ws = workspace("policy", "Fix a typo in a comment")
    adaptive_router.policy_path = policy
    try:
        result = prepare_context.prepare(ws / ".agentic" / "task.md", ws, ws / ".agentic", [])
    finally:
        adaptive_router.policy_path = real_policy
    check("item 8: prepare_context's lite boundary comes from adaptive_router.policy_path (a zero boundary "
          "escalates a lite task)", result.get("mode") == "standard", result.get("mode"))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_one_list_and_closure, test_every_pack_holds_its_closure, test_stamp_and_skew,
                     test_prepare_context_sources):
            try:
                test()
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed ({time.time() - started:.0f} s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
