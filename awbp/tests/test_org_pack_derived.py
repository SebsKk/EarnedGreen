#!/usr/bin/env python3
"""A task pack names only what it holds, and its derived checks are pinned and runnable.

Three code defects the round-4 card re-audit reproduced (card-pass/reaudit4-A4-tools.json
tool-awbp-task; reaudit4-A8-procedures-definitions.json definition-eg-check-kinds and
procedure-oracle-cli-pins):

1. An ADVISORY `awbp task` (the router judged the task read-only) gets a pack of
   mode-decision.json, the appendix, oracle-plan.json, execution-strategy.json, task.md,
   task.lock and project.json: prepare_context stops after the routing. Its Next list still
   said "implement the change" and named the pre-submit gate, .agentic/run-pre-submit.ps1,
   which the pack never had ("The argument .agentic/run-pre-submit.ps1 to the -File
   parameter does not exist"). Every Next line must name only files and commands the pack
   has; `awbp task --finish` and `awbp status` must not send the agent to a missing gate.
2. A derived check's pins file was sha-pinned only when the check's `files` list named it;
   compile_check_suite adds a `files` entry only for a row naming a script, so a
   harness-checks.json derived row got none and a pins file whose predicates were emptied
   still PASSED. Setup/oracle-guide.md and Setup/adaptive-modes.md promise "sha-pinned,
   agent-tamper-proof". Now every frozen derived check pins its pins file at freeze time.
3. A frozen derived check of layer relation failed in the pack with "oracle modules
   unavailable here" (No module named 'relation_oracle'). The derived-check path imported
   relation_oracle, a module no awbp release ships, before it knew whether the pins needed
   it (oracle_cli pins never do), and test_org_cli_pack's closure only walked awbp's own
   module names, so an import of a module that exists nowhere was never seen. Here the
   derived-check path's imports (guarded and lazy ones too) are computed from the code and
   every one must be carried by the pack; the synthetic fixture shows the walk flags the
   old import.
4. The capture a self-describing pins file runs (its capture_command) was not pinned. A
   capture kept inside the working copy is agent-editable: rewritten to print the frozen
   expectations, the derived check PASSED on broken code while its pins stayed intact.
   Now every existing workspace file the capture command names (a script, a module run
   with -m, a file named inside an argument) is pinned at freeze time like the pins file;
   a changed or deleted one FAILS the check as tampering, naming the file. A capture
   outside the working copy, or one that names no file, needs nothing.

Everything runs in a throwaway repository as the working directory, with
AWBP_ANCHOR_DIR, HOME/USERPROFILE and LOCALAPPDATA in a temporary folder.

    python -B awbp/tests/test_org_pack_derived.py
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
AWBP_PY = AWBP_DIR / "awbp.py"
ORACLE_CLI = AWBP_DIR / "oracle_cli.py"
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="o-pack-derived-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")
os.environ["LOCALAPPDATA"] = str(SANDBOX / "localappdata")
for _folder in ("anchors", "home", "localappdata"):
    (SANDBOX / _folder).mkdir(parents=True, exist_ok=True)

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail and not condition else ''}")


def env() -> dict:
    values = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "AWBP_FORCE_MODE")}
    values.update(NO_COLOR="1", PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
    return values


def run(command: list[str] | str, cwd: Path, shell: bool = False) -> tuple[int, str, str]:
    done = subprocess.run(command, cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          env=env(), timeout=600, shell=shell)
    return done.returncode, done.stdout, done.stderr


def awbp(cwd: Path, *args: str, workspace: Path | None = None) -> tuple[int, str, str]:
    prefix = ["--workspace", str(workspace)] if workspace else []
    return run([sys.executable, "-B", str(AWBP_PY), *prefix, *args], cwd)


def load(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def dump(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=1) + "\n", encoding="utf-8")


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


# ── the throwaway repository ────────────────────────────────────────────────────
CALC_BEFORE = "def add(a, b):\n    return a + b\n\n\ndef classify(n):\n    return ['value:%d' % n]\n"
CALC_AFTER = ("def add(a, b):\n    return a + b\n\n\ndef classify(n):\n"
              "    return ['value:%d' % n] + (['kind:big'] if n >= 10 else [])\n")
# The capture lives OUTSIDE the repository (the agent's working copy), prints what the
# code decided for each input, and writes no bytecode into the tree it runs in.
CAPTURE = ("import json, sys\nsys.dont_write_bytecode = True\nsys.path.insert(0, '.')\nimport calc\n"
           "print(json.dumps({'ten': calc.classify(10), 'two': calc.classify(2)}))\n")
ADVISORY_TASK = "Explain what the add function in calc.py does; read only, do not change anything"
LITE_TASK = "Fix a typo in a comment"
STANDARD_TASK = "Change add() in calc.py so it also accepts a third number."


def repo(name: str, calc: str = CALC_AFTER) -> Path:
    ws = SANDBOX / name
    ws.mkdir(parents=True)
    (ws / "calc.py").write_text(calc, encoding="utf-8")
    # awbp task only needs project.json; an empty test block keeps init's runner out.
    dump(ws / ".agentic" / "project.json", {"test": {}})
    return ws


def capture_script() -> Path:
    path = SANDBOX / "capture.py"
    if not path.exists():
        path.write_text(CAPTURE, encoding="utf-8")
    return path


def guards_pins(ws: Path, output: Path, capture: list[str] | None = None) -> None:
    """Pins made by the real producer (oracle_cli guards), never written by hand."""
    capture = capture or ["{python}", str(capture_script())]
    code, out, err = run([sys.executable, "-B", str(ORACLE_CLI), "guards", "--tree", str(ws), "--output", str(output),
                          "--capture", *capture], ws)
    if code != 0 or not output.is_file():
        raise RuntimeError(f"oracle_cli guards failed (exit {code}): {err[-400:]}")


def git(ws: Path, *args: str) -> None:
    code, out, err = run(["git", "-c", "user.name=Throwaway", "-c", "user.email=throwaway@example.invalid",
                          "-c", "core.autocrlf=false", "-c", "core.longpaths=true", *args], ws)
    if code != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {err[-300:]}")


# Every .agentic path a line names: quoted (a path with spaces) or bare, relative or absolute.
AGENTIC_PATH = re.compile(r'"([^"\r\n]*\.agentic[\\/][^"\r\n]*)"|((?:[A-Za-z]:)?[^\s"\'<>|]*\.agentic[\\/][^\s"\'<>|,;()]*)')


def named_paths(text: str, ws: Path) -> list[Path]:
    paths = []
    for match in AGENTIC_PATH.finditer(text or ""):
        raw = (match.group(1) or match.group(2)).rstrip(".:,;)'")
        path = Path(raw)
        paths.append(path if path.is_absolute() else ws / path)
    return paths


def missing_named(text: str, ws: Path) -> list[str]:
    return [str(path) for path in named_paths(text, ws) if not path.exists()]


def step_text(step: dict) -> str:
    return " ".join(str(step.get(key) or "") for key in ("command", "text"))


def loop_row(ws: Path, check_id: str) -> dict:
    report = load(ws / ".agentic" / "loop-report.json")
    return next((row for row in report.get("checks", []) if row.get("id") == check_id), {})


def fresh_check(cwd: Path, ws: Path | None = None) -> int:
    """One `awbp check` with a fresh iteration budget (the test runs many on purpose)."""
    workspace = ws or cwd
    for name in ("loop-state.json", "loop-report.json", "loop-feedback.json"):
        try:
            (workspace / ".agentic" / name).unlink()
        except OSError:
            pass
    code, _out, _err = awbp(cwd, "check", workspace=ws)
    return code


def reasons(row: dict) -> str:
    return " | ".join(str(item.get("reason") if isinstance(item, dict) else item) for item in row.get("failures") or [])


# ── 1. an advisory task's Next list ─────────────────────────────────────────────
def test_advisory_next_steps() -> None:
    ws = repo("advisory")
    code, out, err = awbp(ws, "task", ADVISORY_TASK, "--json")
    agentic = ws / ".agentic"
    try:
        answer = json.loads(out)
    except ValueError:
        answer = {}
    decision = load(agentic / "mode-decision.json") if (agentic / "mode-decision.json").is_file() else {}
    check("item 1 fixture: the task routes ADVISORY and its pack has no gate, ledger or suite (as prepare_context "
          "writes it)", code == 0 and (decision.get("analysis") or {}).get("advisory") is True
          and not any((agentic / name).exists() for name in ("enforcement.json", "run-pre-submit.ps1",
                                                              "run-pre-submit.sh", "pre_submit_gate.py",
                                                              "objective-ledger.json", "check-suite.json")),
          f"exit {code}; {sorted(p.name for p in agentic.iterdir())}; {err[-300:]}")
    detail = answer.get("detail") or {}
    steps = detail.get("next_steps") or []
    kinds = [step.get("step") for step in steps]
    missing = {step.get("step"): missing_named(step_text(step), ws) for step in steps}
    check("item 1: every file an advisory task's Next step names exists in its pack",
          steps and not any(missing.values()), f"{missing}; {steps}")
    check("item 1: no Next step is the gate, check, probe, oracle build or 'implement' (the pack has no gate or "
          "suite, and the appendix says change nothing)",
          steps and not set(kinds) & {"gate", "check", "probe", "oracle", "implement"}, kinds)
    check("item 1: the list reads the appendix first and ends with awbp task --finish",
          kinds[:1] == ["read"] and kinds[-1:] == ["finish"], kinds)
    check("item 1: next_command is the first step's command, a command the pack can run",
          answer.get("next_command") and answer.get("next_command") == next(
              (step["command"] for step in steps if step.get("command")), None)
          and not missing_named(answer.get("next_command"), ws), answer.get("next_command"))
    files = answer.get("files") or {}
    check("item 1: every file --json reports exists", files and all(Path(v).exists() for v in files.values()),
          {k: v for k, v in files.items() if not Path(v).exists()})
    check("item 1: --json marks the task advisory", detail.get("advisory") is True, detail.get("advisory"))

    # awbp status on the live advisory task: its next command is not the missing gate.
    code, out, _ = awbp(ws, "status", "--json")
    try:
        status = json.loads(out)
    except ValueError:
        status = {}
    check("item 1: awbp status's next command in an advisory task names nothing the pack lacks",
          code == 0 and status.get("next_command") and not missing_named(status["next_command"], ws)
          and "run-pre-submit" not in status["next_command"], status.get("next_command"))

    # Every step command runs as printed (the last one finishes the task).
    ran = []
    for step in steps:
        if step.get("command"):
            code, out, err = run(step["command"], ws, shell=True)
            ran.append((step.get("step"), code, (out + err)[-500:]))
    finish = next((row for row in ran if row[0] == "finish"), None)
    check("item 1: every Next command runs as printed and exits 0", ran and all(row[1] == 0 for row in ran), ran)
    check("item 1: --finish reports the gate as not applicable and sends nobody to a gate that is not there",
          finish is not None and "run-pre-submit" not in finish[2] and "WARNING" not in finish[2]
          and "not applicable" in finish[2], finish)

    # The human form: no line names a missing .agentic file or says the gate applies.
    ws = repo("advisory-human")
    code, out, err = awbp(ws, "task", ADVISORY_TASK)
    text = out + err
    check("item 1: the printed advisory output names no .agentic file the pack lacks",
          code == 0 and not missing_named(text, ws), f"exit {code}; missing {missing_named(text, ws)}")
    check("item 1: ... never says the pre-submit gate applies nor lists it as a step",
          "gate applies" not in text and "the pre-submit gate:" not in text and "run-pre-submit" not in text
          and "implement the change" not in text, text[-900:])

    # Control: a lite task that is NOT advisory keeps its gate step, and the gate exists.
    ws = repo("lite")
    code, out, err = awbp(ws, "task", LITE_TASK, "--state-lives-in", "none", "--json")
    try:
        steps = (json.loads(out).get("detail") or {}).get("next_steps") or []
    except ValueError:
        steps = []
    kinds = [step.get("step") for step in steps]
    missing = {step.get("step"): missing_named(step_text(step), ws) for step in steps}
    check("item 1 control: a lite (not advisory) task still lists the pre-submit gate, whose launcher exists",
          "gate" in kinds and "implement" in kinds and not any(missing.values()), f"{kinds}; {missing}")


# ── 2. every frozen derived check pins its pins file ────────────────────────────
def test_derived_pins_are_pinned() -> None:
    ws = repo("pins")
    pins_a, pins_b = SANDBOX / "pins-a.json", SANDBOX / "pins-b.json"
    guards_pins(ws, pins_a)
    shutil.copyfile(pins_a, pins_b)
    pins_c = ws / "oracle" / "pins-c.json"
    pins_c.parent.mkdir()
    shutil.copyfile(pins_a, pins_c)
    (ws / "data.txt").write_text("a file the declaration pins by itself\n", encoding="utf-8")
    dump(ws / "harness-checks.json", {"checks": [
        {"id": "pins-plain", "kind": "derived", "layer": "diff", "pins": str(pins_a)},
        {"id": "pins-other-files", "kind": "derived", "layer": "diff", "pins": str(pins_b),
         "files": [{"path": "data.txt", "sha256": sha(ws / "data.txt")}]},
        {"id": "pins-relative", "kind": "derived", "layer": "diff", "pins": "oracle/pins-c.json"},
    ]})
    code, out, err = awbp(ws, "task", STANDARD_TASK, "--force-mode", "standard", "--state-lives-in", "none")
    suite_path = ws / ".agentic" / "check-suite.json"
    check("item 2 fixture: the standard task froze a suite", code == 0 and suite_path.is_file(), (out + err)[-600:])
    if not suite_path.is_file():
        return
    suite = load(suite_path)
    rows = {row.get("id"): row for row in suite.get("checks", [])}

    def pinned(row: dict, target: Path) -> bool:
        for entry in row.get("files") or []:
            path = Path(str(entry.get("path", "")))
            path = path if path.is_absolute() else ws / path
            if path.is_file() and os.path.samefile(path, target) and str(entry.get("sha256", "")).upper() == sha(target):
                return True
        return False

    for check_id, target in (("pins-plain", pins_a), ("pins-other-files", pins_b), ("pins-relative", pins_c)):
        check(f"item 2: frozen derived check {check_id} pins its pins file by path and sha256",
              pinned(rows.get(check_id, {}), target), rows.get(check_id))
    check("item 2: a files entry the declaration named itself is kept",
          any(entry.get("path") == "data.txt" for entry in rows.get("pins-other-files", {}).get("files") or []),
          rows.get("pins-other-files"))
    code = fresh_check(ws)
    states = {check_id: loop_row(ws, check_id).get("verdict") for check_id in ("pins-plain", "pins-other-files",
                                                                                "pins-relative")}
    check("item 2: untouched pins: every derived check PASSES (exit 0)",
          code == 0 and set(states.values()) == {"PASS"}, f"exit {code}; {states}")

    # The tampering the re-audit reproduced (predicates emptied) and two more.
    def weaken(path: Path) -> None:
        pins = load(path)
        pins["predicates"] = []
        dump(path, pins)

    def edit(path: Path) -> None:
        pins = load(path)
        pins["predicates"][0]["expected"] = ["value:999"]
        dump(path, pins)

    for label, check_id, target, tamper in (("its predicates emptied", "pins-plain", pins_a, weaken),
                                            ("the file emptied", "pins-other-files", pins_b,
                                             lambda p: p.write_text("", encoding="utf-8")),
                                            ("an expectation edited", "pins-relative", pins_c, edit)):
        original = target.read_bytes()
        tamper(target)
        code = fresh_check(ws)
        row = loop_row(ws, check_id)
        target.write_bytes(original)
        check(f"item 2: {check_id} with {label} FAILS as tampering (modified after freeze)",
              code == 1 and row.get("verdict") == "FAIL" and "modified after freeze" in reasons(row),
              f"exit {code}; {row}")

    # The pinned file is the file the check reads, from any current directory.
    code = fresh_check(SANDBOX, ws)
    row = loop_row(ws, "pins-relative")
    check("item 2: a relative pins path is resolved at freeze time, so the check reads its pinned file from "
          "another current directory", code == 0 and row.get("verdict") == "PASS", f"exit {code}; {row}")

    # suite_owned_paths names workspace files only: a pins file outside the workspace is not
    # copied onto itself by the adversary's install step.
    import check_adversary
    import harness_checks
    owned = harness_checks.suite_owned_paths(suite, ws)
    check("item 2: suite_owned_paths lists the in-workspace pins file and no absolute path",
          "oracle/pins-c.json" in owned and not any(Path(path).is_absolute() for path in owned), sorted(owned))
    try:
        check_adversary._install_checks(suite, ws, SANDBOX / "adversary-install")
        installed = (SANDBOX / "adversary-install" / "oracle" / "pins-c.json").is_file()
        error = ""
    except Exception as exc:  # noqa: BLE001 - a crash is the finding
        installed, error = False, f"{type(exc).__name__}: {exc}"
    check("item 2: the adversary's check install copes with a pins file outside the workspace", installed, error)

    # A declared pins file that does not exist cannot be pinned: the task refuses to freeze it.
    ws = repo("pins-missing")
    dump(ws / "harness-checks.json", {"checks": [
        {"id": "pins-absent", "kind": "derived", "layer": "diff", "pins": str(SANDBOX / "no-such-pins.json")}]})
    code, out, err = awbp(ws, "task", STANDARD_TASK, "--force-mode", "standard", "--state-lives-in", "none")
    check("item 2: a derived check whose pins file is missing is refused at freeze time, naming the file",
          code != 0 and "no-such-pins.json" in out + err and not (ws / ".agentic" / "check-suite.json").exists(),
          f"exit {code}; {(out + err)[-500:]}")


def test_existing_pack_rows_still_run() -> None:
    """A suite frozen before this change (a derived row with no files entry) still runs in a pack."""
    ws = repo("legacy")
    pins = SANDBOX / "pins-legacy.json"
    guards_pins(ws, pins)
    code, out, err = awbp(ws, "task", STANDARD_TASK, "--force-mode", "standard", "--state-lives-in", "none")
    agentic = ws / ".agentic"
    script = ("import json, sys\nsys.path.insert(0, sys.argv[1])\nimport harness_checks\n"
              "row = {'id': 'legacy', 'kind': 'derived', 'authored_by': 'harness', 'layer': 'diff', 'pins': sys.argv[2]}\n"
              "report = harness_checks.run_suite({'checks': [row]}, __import__('pathlib').Path(sys.argv[3]))\n"
              "print(json.dumps(report['checks'][0]))\n")
    code, out, err = run([sys.executable, "-B", "-c", script, str(agentic), str(pins), str(ws)], ws)
    try:
        row = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        row = {}
    check("item 2: a derived row frozen without a files entry (an existing pack) still PASSES in the pack",
          row.get("verdict") == "PASS", f"{row} {err[-300:]}")


# ── 3. the derived-check path's imports, and a relation check in a real pack ─────
def _imports(node: ast.AST) -> set[str]:
    names = set()
    for sub in ast.walk(node):
        if isinstance(sub, ast.Import):
            names.update(alias.name.split(".")[0] for alias in sub.names)
        elif isinstance(sub, ast.ImportFrom) and sub.level == 0 and sub.module:
            names.add(sub.module.split(".")[0])
    return names


def _calls(node: ast.AST) -> set[str]:
    return {sub.func.id for sub in ast.walk(node) if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Name)}


def derived_path_imports(source: str) -> set[str]:
    """Every module the derived-check path imports, at any depth, guarded or lazy: the
    branch of run_suite that handles kind "derived", and every function of the same file
    it reaches. Written here independently of prepare_context's own computation."""
    tree = ast.parse(source)
    functions = {node.name: node for node in tree.body if isinstance(node, ast.FunctionDef)}
    branch = []
    for node in ast.walk(functions.get("run_suite") or ast.Module(body=[], type_ignores=[])):
        if (isinstance(node, ast.If) and isinstance(node.test, ast.Compare)
                and any(isinstance(c, ast.Constant) and c.value == "derived" for c in node.test.comparators)):
            branch = node.body
    todo = sorted({name for stmt in branch for name in _calls(stmt)} & set(functions))
    seen, names = set(), set()
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        seen.add(name)
        names |= _imports(functions[name])
        todo.extend(sorted(_calls(functions[name]) & set(functions) - seen))
    return names


def closure(names: set[str], folder: Path) -> tuple[set[str], set[str]]:
    """(awbp modules reached, names that are neither stdlib nor an awbp module)."""
    reached, nowhere, todo = set(), set(), sorted(names)
    while todo:
        name = todo.pop()
        if name in reached or name in nowhere:
            continue
        source = folder / f"{name}.py"
        if source.is_file():
            reached.add(name)
            todo.extend(sorted(_imports(ast.parse(source.read_text(encoding="utf-8-sig"))) - reached))
        elif name not in sys.stdlib_module_names:
            nowhere.add(name)
    return reached, nowhere


# The shape of _check_derived before the fix: the relation layer imported relation_oracle
# inside a guarded try, whatever the pins' form. The walk above must see it.
OLD_DERIVED_SHAPE = '''
def run_suite(suite, workspace):
    for check in suite.get("checks", []):
        kind = check.get("kind")
        if kind == "acceptance":
            failures = _check_acceptance(check, workspace)
        elif kind == "derived":
            failures = _check_derived(check, workspace)

def _check_acceptance(check, workspace):
    import unrelated_module

def _check_derived(check, workspace):
    try:
        if check.get("layer") == "diff":
            import diff_oracle as oracle
        else:
            import relation_oracle as oracle
    except ImportError as error:
        return [{"reason": f"oracle modules unavailable here ({error})"}]
    return []
'''


def test_derived_path_imports_are_carried() -> None:
    import prepare_context
    carried = {name[:-3] for name in prepare_context.PACK_MODULES}
    old_path = derived_path_imports(OLD_DERIVED_SHAPE)
    _reached, old_nowhere = closure(old_path, AWBP_DIR)
    check("item 3 fixture: the walk sees the old guarded import of relation_oracle on the derived path, and not the "
          "acceptance path's import", "relation_oracle" in old_path and "unrelated_module" not in old_path, old_path)
    check("item 3 fixture: on the old shape the rule fails, naming relation_oracle (no pack can carry it)",
          old_nowhere == {"relation_oracle"}, old_nowhere)

    path = derived_path_imports((AWBP_DIR / "harness_checks.py").read_text(encoding="utf-8-sig"))
    reached, nowhere = closure(path, AWBP_DIR)
    check("item 3: the derived-check path is really walked (it reaches diff_oracle)", "diff_oracle" in reached,
          sorted(path))
    check("item 3: every module the derived-check path imports, guarded or lazy, exists (stdlib or awbp)",
          not nowhere, sorted(nowhere))
    check("item 3: ... and every awbp module it reaches is in PACK_MODULES", reached <= carried,
          sorted(reached - carried))

    # The same rule over every module the pack carries: test_org_cli_pack's closure walks
    # awbp's own module names only, so an import of a module that exists nowhere passed it.
    unresolved = {}
    for name in sorted(carried):
        _, gone = closure(_imports(ast.parse((AWBP_DIR / f"{name}.py").read_text(encoding="utf-8-sig"))), AWBP_DIR)
        if gone:
            unresolved[name] = sorted(gone)
    check("item 3: no module a pack carries imports anything that is neither stdlib nor carried", not unresolved,
          unresolved)

    # prepare_context computes the derived modules from the code rather than listing them.
    computed = getattr(prepare_context, "derived_check_modules", None)
    check("item 3: prepare_context has derived_check_modules()", callable(computed))
    if callable(computed):
        shipped, unshipped = computed()
        check("item 3: prepare_context's derived modules equal this test's independent walk",
              {name[:-3] for name in shipped} == reached and not unshipped, f"{shipped} {unshipped} vs {sorted(reached)}")
        fake = SANDBOX / "fake-awbp"
        fake.mkdir()
        (fake / "harness_checks.py").write_text(OLD_DERIVED_SHAPE.replace("import diff_oracle as oracle",
                                                                          "import extra_oracle as oracle"),
                                                encoding="utf-8")
        (fake / "extra_oracle.py").write_text("import json\n\n\ndef lazy():\n    import helper_mod\n", encoding="utf-8")
        (fake / "helper_mod.py").write_text("import os\n", encoding="utf-8")
        (fake / "unrelated_module.py").write_text("", encoding="utf-8")
        shipped, unshipped = computed(fake / "harness_checks.py")
        check("item 3: a module added to the derived path (and its lazy import) is picked up without a hand list; "
              "one that exists nowhere is reported", set(shipped) == {"extra_oracle.py", "helper_mod.py"}
              and set(unshipped) == {"relation_oracle"}, f"{shipped} {unshipped}")

    # A real pack holds every module the derived path needs, stamped in enforcement.json.
    ws = repo("closure-pack")
    code, out, err = awbp(ws, "task", STANDARD_TASK, "--force-mode", "standard", "--state-lives-in", "none")
    agentic = ws / ".agentic"
    present = {p.stem for p in agentic.glob("*.py")}
    stamped = set(((load(agentic / "enforcement.json").get("pack") or {}).get("modules") or {})
                  if (agentic / "enforcement.json").is_file() else set())
    check("item 3: a real pack carries (and stamps) every module of the derived-check path",
          code == 0 and reached <= present and {f"{name}.py" for name in reached} <= stamped,
          f"exit {code}; missing {sorted(reached - present)}")


def test_relation_layer_runs_in_pack() -> None:
    """The re-audit's reproduction: oracle_cli derive --relational pins frozen as a relation check."""
    ws = repo("relation", calc=CALC_BEFORE)
    git(ws, "init", "-q")
    git(ws, "add", "calc.py")
    git(ws, "commit", "-q", "-m", "before")
    (ws / "calc.py").write_text(CALC_AFTER, encoding="utf-8")
    git(ws, "commit", "-q", "-am", "classify big numbers")
    pins = SANDBOX / "pins-relational.json"
    code, out, err = run([sys.executable, "-B", str(ORACLE_CLI), "derive", "--repo", str(ws), "--before-ref", "HEAD~1",
                          "--after-ref", "HEAD", "--relational", "--output", str(pins),
                          "--capture", "{python}", str(capture_script())], ws)
    derived = load(pins) if pins.is_file() else {}
    relational = [row for row in derived.get("predicates", []) if row.get("relation") in ("kinds-superset",
                                                                                           "count-direction")]
    check("item 3 fixture: oracle_cli derive --relational wrote self-describing relational pins",
          code == 0 and derived.get("capture_command") and relational, f"exit {code}; {err[-300:]}")
    dump(ws / "harness-checks.json", {"checks": [
        {"id": "derived-relation", "kind": "derived", "layer": "relation", "pins": str(pins)},
        {"id": "derived-diff", "kind": "derived", "layer": "diff", "pins": str(pins)}]})
    code, out, err = awbp(ws, "task", STANDARD_TASK, "--force-mode", "standard", "--state-lives-in", "none")
    check("item 3 fixture: the task froze both derived checks", code == 0
          and {"derived-relation", "derived-diff"} <= {row.get("id") for row in load(
              ws / ".agentic" / "check-suite.json").get("checks", [])}, (out + err)[-500:])
    code = fresh_check(ws)
    relation, diff = loop_row(ws, "derived-relation"), loop_row(ws, "derived-diff")
    check("item 3: a frozen derived check of layer relation PASSES in the task pack (awbp check)",
          relation.get("verdict") == "PASS", f"exit {code}; {relation}")
    check("item 3: ... beside the diff layer, which still passes", diff.get("verdict") == "PASS", diff)
    (ws / "calc.py").write_text(CALC_BEFORE, encoding="utf-8")
    code = fresh_check(ws)
    relation = loop_row(ws, "derived-relation")
    check("item 3: the relation check is not vacuous: on the before code it FAILS on a violated predicate",
          code == 1 and relation.get("verdict") == "FAIL" and "derived predicate violated" in reasons(relation),
          f"exit {code}; {relation}")

    # The corpus form of the relation layer needs relation_oracle, which awbp does not ship:
    # it fails closed and says so, instead of a bare "No module named".
    corpus_pins, corpus = SANDBOX / "pins-corpus.json", SANDBOX / "corpus.json"
    dump(corpus_pins, {"pins": []})
    dump(corpus, {"inputs": []})
    script = ("import json, sys\nsys.path.insert(0, sys.argv[1])\nimport harness_checks\n"
              "row = {'id': 'corpus', 'kind': 'derived', 'authored_by': 'harness', 'layer': 'relation', "
              "'pins': sys.argv[2], 'corpus': sys.argv[3]}\n"
              "report = harness_checks.run_suite({'checks': [row]}, __import__('pathlib').Path(sys.argv[4]))\n"
              "print(json.dumps(report['checks'][0]))\n")
    code, out, err = run([sys.executable, "-B", "-c", script, str(ws / ".agentic"), str(corpus_pins), str(corpus),
                          str(ws)], ws)
    try:
        row = json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        row = {}
    check("item 3: a relation check with a corpus fails closed, naming relation_oracle as not shipped",
          row.get("verdict") == "FAIL" and "relation_oracle" in reasons(row) and "does not ship" in reasons(row),
          f"{row} {err[-300:]}")


# ── 4. the capture a derived check runs is pinned too ───────────────────────────
# A capture needing no file: the code under test is imported, nothing else is named.
INLINE_CAPTURE = ("import json, sys; sys.dont_write_bytecode = True; sys.path.insert(0, '.'); import calc; "
                  "print(json.dumps({'ten': calc.classify(10), 'two': calc.classify(2)}))")


def hollow_capture(pins: Path) -> str:
    """The attack an unpinned capture allows: print the frozen expectations whatever the code does."""
    streams = {row["input_id"]: row["expected"] for row in load(pins)["predicates"]}
    return f"import json\nprint(json.dumps({streams!r}))\n"


def test_capture_files_are_pinned() -> None:
    ws = repo("capture")
    tools = ws / "tools"
    tools.mkdir()
    for name in ("capture.py", "capture_mod.py", "capture abs.py"):
        (tools / name).write_text(CAPTURE, encoding="utf-8")
    captures = {
        "capture-inside": ["{python}", "tools/capture.py"],                  # a relative script path
        "capture-module": ["{python}", "-m", "tools.capture_mod"],           # a module run with -m
        "capture-absolute": ["{python}", str(tools / "capture abs.py")],     # absolute, with a space
        "capture-outside": ["{python}", str(capture_script())],              # outside the working copy
        "capture-inline": ["{python}", "-c", INLINE_CAPTURE],                # names no file at all
    }
    pins = {}
    for check_id, capture in captures.items():
        pins[check_id] = SANDBOX / f"pins-{check_id}.json"
        guards_pins(ws, pins[check_id], capture)
    dump(ws / "harness-checks.json", {"checks": [
        {"id": check_id, "kind": "derived", "layer": "diff", "pins": str(path)} for check_id, path in pins.items()]})
    code, out, err = awbp(ws, "task", STANDARD_TASK, "--force-mode", "standard", "--state-lives-in", "none")
    suite_path = ws / ".agentic" / "check-suite.json"
    check("item 4 fixture: the standard task froze a suite with the five derived checks",
          code == 0 and suite_path.is_file() and set(captures) <= {row.get("id") for row in load(suite_path)["checks"]},
          (out + err)[-600:])
    if not suite_path.is_file():
        return
    suite = load(suite_path)
    rows = {row.get("id"): row for row in suite.get("checks", [])}

    def entries(check_id: str) -> dict:
        return {str(entry.get("path")): str(entry.get("sha256", "")).upper() for entry in rows.get(check_id, {}).get("files") or []}

    for check_id, rel in (("capture-inside", "tools/capture.py"), ("capture-module", "tools/capture_mod.py"),
                          ("capture-absolute", "tools/capture abs.py")):
        check(f"item 4: frozen derived check {check_id} pins its capture file {rel} (workspace-relative path and "
              "sha256)", entries(check_id).get(rel) == sha(ws / rel), entries(check_id))
    def only_pins(check_id: str) -> bool:
        files = rows.get(check_id, {}).get("files") or []
        try:
            return len(files) == 1 and os.path.samefile(str(files[0].get("path")), pins[check_id])
        except OSError:
            return False

    for check_id in ("capture-outside", "capture-inline"):
        check(f"item 4: {check_id} names no workspace file, so only its pins file is pinned", only_pins(check_id),
              entries(check_id))
    owned = __import__("harness_checks").suite_owned_paths(suite, ws)
    check("item 4: the pinned captures belong to the suite (never measured as the agent's change, never "
          "written by the adversary)", {"tools/capture.py", "tools/capture_mod.py", "tools/capture abs.py"} <= owned,
          sorted(owned))

    code = fresh_check(ws)
    states = {check_id: loop_row(ws, check_id).get("verdict") for check_id in captures}
    check("item 4: untouched captures: every derived check PASSES (exit 0), the outside and inline ones included",
          code == 0 and set(states.values()) == {"PASS"}, f"exit {code}; {states}")

    # The attack: break the code, then make the in-workspace capture print the frozen
    # expectations. The control shows the intact capture sees the breakage.
    calc = (ws / "calc.py").read_bytes()
    (ws / "calc.py").write_text(CALC_BEFORE, encoding="utf-8")
    code = fresh_check(ws)
    row = loop_row(ws, "capture-inside")
    check("item 4 control: with the capture intact, broken code FAILS on a violated predicate",
          code == 1 and row.get("verdict") == "FAIL" and "derived predicate violated" in reasons(row), f"exit {code}; {row}")
    capture = (tools / "capture.py").read_bytes()
    (tools / "capture.py").write_text(hollow_capture(pins["capture-inside"]), encoding="utf-8")
    code = fresh_check(ws)
    row = loop_row(ws, "capture-inside")
    check("item 4: a capture rewritten to print the frozen expectations FAILS as tampering, naming tools/capture.py",
          code == 1 and row.get("verdict") == "FAIL" and "modified after freeze" in reasons(row)
          and "tools/capture.py" in reasons(row) and "tamper" in reasons(row), f"exit {code}; {row}")
    (tools / "capture.py").write_bytes(capture)
    (ws / "calc.py").write_bytes(calc)

    (tools / "capture.py").unlink()
    code = fresh_check(ws)
    row = loop_row(ws, "capture-inside")
    (tools / "capture.py").write_bytes(capture)
    check("item 4: a deleted capture FAILS as tampering, naming tools/capture.py",
          code == 1 and row.get("verdict") == "FAIL" and "missing" in reasons(row) and "tools/capture.py" in reasons(row)
          and "tamper" in reasons(row), f"exit {code}; {row}")

    for check_id, rel in (("capture-module", "tools/capture_mod.py"), ("capture-absolute", "tools/capture abs.py")):
        original = (ws / rel).read_bytes()
        (ws / rel).write_text(hollow_capture(pins[check_id]), encoding="utf-8")
        code = fresh_check(ws)
        row = loop_row(ws, check_id)
        (ws / rel).write_bytes(original)
        check(f"item 4: {check_id} with its capture edited FAILS as tampering, naming {rel}",
              code == 1 and row.get("verdict") == "FAIL" and "modified after freeze" in reasons(row)
              and rel in reasons(row), f"exit {code}; {row}")

    code = fresh_check(ws)
    states = {check_id: loop_row(ws, check_id).get("verdict") for check_id in captures}
    check("item 4: every capture restored: every derived check PASSES again (exit 0)",
          code == 0 and set(states.values()) == {"PASS"}, f"exit {code}; {states}")


def test_capture_command_parsing() -> None:
    """What a capture command names, in the forms a pins file can carry."""
    import harness_checks
    named = getattr(harness_checks, "capture_command_files", None)
    check("item 4: harness_checks.capture_command_files exists", callable(named))
    if not callable(named):
        return
    ws = SANDBOX / "capture-parse"
    for rel in ("a b/cap.py", "tools/mod.py", "pkg/run/__main__.py", "data/in.json"):
        (ws / rel).parent.mkdir(parents=True, exist_ok=True)
        (ws / rel).write_text("print('{}')\n", encoding="utf-8")
    (ws / "tools" / "sub").mkdir()
    inside = str(ws / "a b" / "cap.py")
    cases = [
        ("a string with a quoted path holding a space, and a --flag=path",
         '"{python}" "a b/cap.py" --input=data/in.json', {"a b/cap.py", "data/in.json"}),
        ("an argv list running a module with -m", ["{python}", "-m", "tools.mod"], {"tools/mod.py"}),
        ("-m joined to its module, a package run through __main__", ["{python}", "-B", "-mpkg.run"],
         {"pkg/run/__main__.py"}),
        ("a string running a module with -m", "python3 -m tools.mod", {"tools/mod.py"}),
        ("inline code that runs a file by name", ["{python}", "-c", "import runpy; runpy.run_path('a b/cap.py')"],
         {"a b/cap.py"}),
        ("an absolute path inside the workspace, list and quoted string",
         [sys.executable, inside], {"a b/cap.py"}),
        ("... the same as a quoted string", f'"{sys.executable}" "{inside}"', {"a b/cap.py"}),
        ("a capture outside the workspace", ["{python}", str(capture_script())], set()),
        ("a missing file, a folder, inline code naming nothing, a module that is not there",
         ["{python}", "no-such.py", "tools/sub", "-c", "print(1)", "-m", "no.such.module"], set()),
        ("a path climbing out of the workspace", ["{python}", "../capture.py"], set()),
        ("empty and odd values", "", set()),
    ]
    if os.name == "nt":
        cases.append(("a Windows relative path with backslashes in a string", "python tools\\mod.py", {"tools/mod.py"}))
    for label, command, expected in cases:
        try:
            got = set(named(command, ws))
        except Exception as error:  # noqa: BLE001 - a crash is the finding
            got = {f"{type(error).__name__}: {error}"}
        check(f"item 4: capture_command_files: {label}", got == expected, f"{command!r} -> {sorted(got)}")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    started = time.time()
    try:
        for test in (test_advisory_next_steps, test_derived_pins_are_pinned, test_existing_pack_rows_still_run,
                     test_derived_path_imports_are_carried, test_relation_layer_runs_in_pack,
                     test_capture_files_are_pinned, test_capture_command_parsing):
            try:
                test()
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    finally:
        def writable(func, target, _exc):   # git writes its objects read-only
            try:
                os.chmod(target, 0o700)
                func(target)
            except OSError:
                pass
        shutil.rmtree(SANDBOX, **({"onexc": writable} if sys.version_info >= (3, 12) else {"onerror": writable}))
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed ({time.time() - started:.0f} s)")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
