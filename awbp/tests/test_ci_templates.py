#!/usr/bin/env python3
"""Tests for awbp/ci_templates.py and the templates it writes (T1, T2, T3, T4, T18).

    python -B awbp/tests/test_ci_templates.py

Every check runs on copies in a temporary folder. The fixtures under
awbp/tests/fixtures/ci_templates/ hold a FastAPI app and Alembic migrations in two versions:
fixed (every check passes) and broken (one planted fault per check, marked PLANTED). Each
check must pass the fixed copy, catch the broken copy, and catch each fault put back one at a
time on a fresh copy of the fixed version (bug-backs).

Not run here, reported as SKIP: Semgrep and Bandit themselves (not installed on the machine
that wrote this), so the Hermes rule matching is checked by structure and annotations only and
the gate is fed scanner output in the documented JSON shape. The workflow is parsed and its
bash steps are syntax checked and partly executed; it is not run on GitHub.
"""
from __future__ import annotations

import concurrent.futures
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
AWBP = TESTS.parent
ROOT = AWBP.parent
TEMPLATES = AWBP / "templates"
FIX = TESTS / "fixtures" / "ci_templates"
CLI = AWBP / "ci_templates.py"
MIG = TEMPLATES / "ci" / "migration_check.py"
GATE = TEMPLATES / "ci" / "sast_gate.py"
PY = sys.executable

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
# PYTHONPATH is kept: run_all.py puts the user site folder there when it moves APPDATA.
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def run(cmd: list[str], cwd: Path | None = None, env: dict | None = None, stdin: str | None = None,
        timeout: int = 180) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, env=env or ENV, input=stdin, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=timeout)


def git(repo: Path, *args: str) -> str:
    out = run(["git", "-c", "user.name=eg-test", "-c", "user.email=eg-test@example.invalid",
               "-c", "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=repo)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr}")
    return out.stdout.strip()


def new_repo(base: Path, name: str) -> Path:
    repo = base / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    return repo


def mutate(path: Path, old: str, new: str) -> None:
    text = path.read_text(encoding="utf-8")
    assert old in text, f"mutation anchor not found in {path.name}: {old[:60]!r}"
    path.write_text(text.replace(old, new, 1), encoding="utf-8", newline="\n")


# ------------------------------------------------------------------ installer

def test_installer(tmp: Path) -> None:
    out = run([PY, "-B", str(CLI), "--list"])
    check("installer --list exits 0", out.returncode == 0, out.stderr)
    for tid in ("T1", "T2", "T3", "T4", "T18"):
        check(f"installer --list names {tid}", re.search(rf"^{tid}\b|^T2,T4", out.stdout, re.M) is not None, out.stdout)

    check("installer without --target exits 2", run([PY, "-B", str(CLI)]).returncode == 2)
    check("installer with a missing target exits 2", run([PY, "-B", str(CLI), "--target", str(tmp / "nope")]).returncode == 2)
    check("installer refuses Earned Green itself", run([PY, "-B", str(CLI), "--target", str(ROOT)]).returncode == 2)
    empty = tmp / "empty"
    empty.mkdir()
    check("installer refuses a --tests-dir outside the target",
          run([PY, "-B", str(CLI), "--target", str(empty), "--tests-dir", "../x"]).returncode == 2)
    check("installer refuses an unknown --only id",
          run([PY, "-B", str(CLI), "--target", str(empty), "--only", "T99"]).returncode == 2)

    out = run([PY, "-B", str(CLI), "--target", str(empty), "--what-if"])
    check("what-if exits 0", out.returncode == 0, out.stderr)
    check("what-if writes nothing", not any(empty.iterdir()), list(empty.rglob("*")))
    check("what-if lists 10 files", out.stdout.count("would write") == 10, out.stdout)

    target = tmp / "target"
    target.mkdir()
    out = run([PY, "-B", str(CLI), "--target", str(target)])
    written = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    expected = sorted([".github/workflows/eg-required.yml", ".github/workflows/eg-ci.yml",
                       ".earned-green/ci/hermes-semgrep.yml", ".earned-green/ci/bandit.yml",
                       ".earned-green/ci/sast_gate.py", ".earned-green/ci/migration_check.py",
                       "tests/security/test_route_auth_inventory.py", "tests/security/test_cross_tenant.py",
                       "tests/security/eg_route_inventory.py", "tests/security/eg_security_config.py"])
    check("install writes the 10 expected files", written == expected, written)
    check("installed workflow is byte identical to the template",
          (target / ".github/workflows/eg-required.yml").read_bytes() == (TEMPLATES / "ci/eg-required.yml").read_bytes())

    cfg = target / "tests/security/eg_security_config.py"
    cfg.write_text("# the repository's own edits\n", encoding="utf-8")
    out = run([PY, "-B", str(CLI), "--target", str(target)])
    check("rerun keeps an edited file", cfg.read_text(encoding="utf-8") == "# the repository's own edits\n")
    check("rerun reports the edited file as kept", re.search(r"^kept\s+tests/security/eg_security_config.py", out.stdout, re.M)
          is not None, out.stdout)
    check("rerun writes nothing", "0 written" in out.stdout, out.stdout)

    only = tmp / "only"
    only.mkdir()
    run([PY, "-B", str(CLI), "--target", str(only), "--only", "T18"])
    files = [p.relative_to(only).as_posix() for p in only.rglob("*") if p.is_file()]
    check("--only T18 writes only the migration check", files == [".earned-green/ci/migration_check.py"], files)

    custom = tmp / "custom"
    custom.mkdir()
    run([PY, "-B", str(CLI), "--target", str(custom), "--only", "T2", "--tests-dir", "backend/tests/sec"])
    check("--tests-dir places the pytest templates", (custom / "backend/tests/sec/test_route_auth_inventory.py").is_file()
          and (custom / "backend/tests/sec/eg_security_config.py").is_file())
    check("--only T2 leaves T4 out", not (custom / "backend/tests/sec/test_cross_tenant.py").exists())

    check("installed caller is byte identical to the template at the root",
          (target / ".github/workflows/eg-ci.yml").read_bytes() == (TEMPLATES / "ci/eg-ci.yml").read_bytes())
    mono = tmp / "mono"
    (mono / "backend").mkdir(parents=True)
    out = run([PY, "-B", str(CLI), "--target", str(mono), "--project-dir", "backend"])
    caller = (mono / ".github/workflows/eg-ci.yml").read_text(encoding="utf-8") if out.returncode == 0 else ""
    check("--project-dir backend: the security tests go to backend/tests/security",
          out.returncode == 0 and (mono / "backend/tests/security/test_cross_tenant.py").is_file()
          and not (mono / "tests").exists(), out.stdout + out.stderr)
    check("--project-dir backend: eg-ci.yml passes working-directory backend",
          '      working-directory: "backend"\n' in caller, caller[-400:])
    out = run([PY, "-B", str(CLI), "--target", str(mono), "--project-dir", "backend"])
    check("--project-dir rerun reports the filled in caller as same", re.search(r"^same\s+\.github/workflows/eg-ci.yml", out.stdout, re.M)
          is not None, out.stdout)
    for bad in ("missing", "../x", 'a"b'):
        check(f"installer refuses --project-dir {bad}", run([PY, "-B", str(CLI), "--target", str(mono), "--project-dir", bad]).returncode == 2)


# ------------------------------------------------------------------ T1 workflow

def _bash() -> str | None:
    for candidate in (shutil.which("bash"), r"C:\Program Files\Git\bin\bash.exe"):
        if candidate and Path(candidate).exists() and "System32" not in candidate:
            return candidate
    return None


def test_workflow(tmp: Path) -> None:
    try:
        import yaml
    except ImportError:
        SKIPS.append("PyYAML missing: workflow structure not checked")
        return
    reusable_text = (TEMPLATES / "ci/eg-required.yml").read_text(encoding="utf-8")
    caller_text = (TEMPLATES / "ci/eg-ci.yml").read_text(encoding="utf-8")
    reusable = yaml.safe_load(reusable_text)
    caller = yaml.safe_load(caller_text)
    check("eg-required.yml parses", isinstance(reusable, dict))
    check("eg-ci.yml parses", isinstance(caller, dict))
    on_r = reusable.get(True) or reusable.get("on")       # PyYAML reads the key on as True
    on_c = caller.get(True) or caller.get("on")
    check("eg-required is a reusable workflow", isinstance(on_r, dict) and "workflow_call" in on_r, on_r)
    check("caller runs on pull_request, push and merge_group",
          isinstance(on_c, dict) and {"pull_request", "push", "merge_group"} <= set(on_c), on_c)
    check("caller has no path filters", not re.search(r"^\s*(paths|paths-ignore):", caller_text, re.M))
    jobs = reusable.get("jobs", {})
    check("one job named eg-required", list(jobs) == ["eg-required"], list(jobs))
    job = jobs.get("eg-required", {})
    check("workflow token is read only", reusable.get("permissions") == {"contents": "read"}, reusable.get("permissions"))
    check("job token is read only", job.get("permissions") == {"contents": "read"}, job.get("permissions"))
    check("caller token is read only", caller.get("permissions") == {"contents": "read"}
          and caller["jobs"]["eg"].get("permissions") == {"contents": "read"})
    check("job has a timeout", "timeout-minutes" in job)
    conc = caller.get("concurrency", {})
    check("caller has a concurrency group per ref", "github.ref" in str(conc.get("group", "")), conc)
    check("caller calls the local reusable workflow", caller["jobs"]["eg"].get("uses") == "./.github/workflows/eg-required.yml")
    steps = job.get("steps", [])
    uses = [s["uses"] for s in steps if "uses" in s]
    check("every action is pinned to a full commit SHA", uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+@[0-9a-f]{40}", u) for u in uses), uses)
    run_blocks = [s.get("run", "") for s in steps]
    check("no workflow expression is pasted into a script", not any("${{" in r for r in run_blocks),
          [r[:80] for r in run_blocks if "${{" in r])
    check("gitleaks is pinned by version and sha256", "v=8.30.1" in reusable_text and "sha256sum -c" in reusable_text)
    check("gitleaks names the file and line of a finding, secret redacted", reusable_text.count("--redact --verbose") == 2)
    gl_step = next((s for s in steps if s.get("id") == "secrets"), {})
    gl_cfg = ""
    gl_bash = _bash()
    if gl_bash and gl_step:
        script = gl_step["run"].split("# --verbose prints")[0].replace("/tmp/eg-gitleaks.toml", "eg-gitleaks.toml")
        script = "\n".join(line for line in script.splitlines()
                           if not line.strip().startswith(("curl ", "echo \"${sum}", "tar ")))
        gl_dir = tmp / "gitleaks-config"
        gl_dir.mkdir(exist_ok=True)
        done = subprocess.run([gl_bash], input=script, cwd=gl_dir, capture_output=True, text=True)
        cfg_file = gl_dir / "eg-gitleaks.toml"
        gl_cfg = cfg_file.read_text(encoding="utf-8") if cfg_file.exists() else done.stderr
    try:
        import tomllib
        parsed = tomllib.loads(gl_cfg)
        allow = parsed["allowlists"][0]["paths"][0]
        ok = (parsed["extend"] == {"useDefault": True} and re.search(allow, ".earned-green/setup-manifest.json")
              and not re.search(allow, "app/setup-manifest.json") and not re.search(allow, ".earned-green/setup-manifestXjson"))
    except Exception as exc:                     # a missing bash or a bad config is a failure, not a pass
        ok, gl_cfg = False, f"{gl_cfg}\n{exc!r}"
    check("gitleaks config keeps the default rules and allowlists only the setup manifest", bool(ok), gl_cfg)
    check("scanners are pinned by version", all(x in reusable_text for x in ('"semgrep==', '"bandit==', '"pip-audit==')))
    code_lines = "\n".join(line for line in reusable_text.splitlines() if not line.lstrip().startswith("#"))
    check("no AI review step (O3)", not re.search(r"claude|anthropic|openai|ai[- ]review", code_lines, re.I))
    names = " ".join(s.get("name", "") for s in steps).lower()
    for part in ("tests", "type check", "lint", "secret scan", "dependency audit", "sast", "migration",
                 "test integrity", "red on base"):
        check(f"workflow has a step for {part}", part in names, names)
    checks = [s for s in steps if s.get("id") not in (None, "ctx", "egcheckout")]
    verdict = next((s for s in steps if s.get("name") == "Verdict"), {})
    check("verdict step runs always", verdict.get("if") == "always()")
    for s in checks:
        check(f"check step {s['id']} records its outcome instead of stopping", s.get("continue-on-error") is True)
        check(f"verdict reads the outcome of {s['id']}",
              f"steps.{s['id']}.outcome" in json.dumps(verdict.get("env", {})), verdict.get("env"))

    bash = _bash()
    if not bash:
        SKIPS.append("bash not found: workflow scripts not syntax checked or executed")
        return
    for s in steps:
        if "run" in s:
            out = run([bash, "-n"], stdin=s["run"])
            check(f"bash syntax of step '{s.get('name')}'", out.returncode == 0, out.stderr)

    script = verdict["run"]
    ids = [s["id"].upper() for s in checks]
    keys = {"install": "INSTALL", "tests": "TESTS", "types": "TYPES", "lint": "LINT", "secrets": "SECRETS",
            "deps": "DEPS", "sast": "SAST", "migrations": "MIGRATIONS", "egsecrets": "EGSECRETS",
            "integrity": "INTEGRITY", "redbase": "REDBASE"}
    check("verdict covers exactly the check steps", sorted(keys[s["id"]] for s in checks) == sorted(keys.values()), ids)
    base_env = {**ENV, **{f"R_{v}": "success" for v in keys.values()}}
    check("verdict passes when every check succeeded", run([bash, "-c", script], env=base_env).returncode == 0)
    for outcome in ("failure", "cancelled", "skipped", ""):
        out = run([bash, "-c", script], env={**base_env, "R_SAST": outcome})
        check(f"verdict fails when one check is {outcome or 'missing'}", out.returncode == 1, out.stdout)
    _optional_steps(tmp, bash, steps, script, base_env)

    ctx = next(s for s in steps if s.get("id") == "ctx")["run"]
    repo = new_repo(tmp, "wfrepo")
    (repo / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    outfile = tmp / "gh_output.txt"
    for event, var, value, want_base in (("pull_request", "PR_BASE", base, base),
                                         ("push", "PUSH_BEFORE", "0" * 40, ""),
                                         ("pull_request", "PR_BASE", "f" * 40, "")):
        outfile.write_text("", encoding="utf-8")
        env = {**ENV, "EVENT": event, "PR_BASE": "", "PUSH_BEFORE": "", "MG_BASE": "", var: value,
               "GITHUB_OUTPUT": str(outfile)}
        out = run([bash, "-c", ctx], cwd=repo, env=env)
        got = dict(line.split("=", 1) for line in outfile.read_text(encoding="utf-8").splitlines() if "=" in line)
        check(f"context step on {event} with base {value[:6]} gives base {want_base[:6] or 'none'}",
              out.returncode == 0 and got.get("base") == want_base, (out.stderr, got))
        check(f"context step detects python and not node ({event})", got.get("python") == "true" and got.get("node") == "false", got)
    _monorepo_steps(tmp, bash, steps, reusable, caller)


def _monorepo_steps(tmp: Path, bash: str, steps: list, reusable: dict, caller: dict) -> None:
    """working-directory (ci-first-run-prep finding 9): stack detection, the dependency audit and red on base use
    the project folder; the default "." keeps every existing caller as it was."""
    import yaml
    sys.path.insert(0, str(AWBP))
    import ci_templates
    inputs = (reusable.get(True) or reusable.get("on"))["workflow_call"]["inputs"]
    check("eg-required declares working-directory, default the root", inputs.get("working-directory", {}).get("default") == ".",
          inputs.get("working-directory"))
    item = next(i for i in ci_templates.catalogue() if i.source.name == "eg-ci.yml")
    check("the caller rendered for the root is the template byte for byte", ci_templates.render(item, "") == item.source.read_bytes()
          and ci_templates.render(item, ".") == item.source.read_bytes())
    filled = yaml.safe_load(ci_templates.render(item, "backend").decode("utf-8"))
    given = filled["jobs"]["eg"]["with"]
    check("the caller rendered for backend passes working-directory backend", given.get("working-directory") == "backend", given)
    check("every input the rendered caller passes is declared by eg-required", set(given) <= set(inputs),
          sorted(set(given) - set(inputs)))
    check("the template caller passes no working-directory (existing callers unchanged)",
          "working-directory" not in (caller["jobs"]["eg"].get("with") or {}))
    for bad in ('a"b', "../x", "/abs"):
        try:
            ci_templates.render(item, bad)
            check(False, f"render refuses the project folder {bad!r}")
        except ValueError:
            check(True, f"render refuses the project folder {bad!r}")

    by_id = {s.get("id"): s for s in steps}
    mono = new_repo(tmp, "mono")
    (mono / "package.json").write_text("{}\n", encoding="utf-8")
    (mono / "backend").mkdir()
    (mono / "backend" / "requirements.txt").write_text("fastapi\n", encoding="utf-8")
    git(mono, "add", ".")
    git(mono, "commit", "-q", "-m", "base")
    outfile = tmp / "gh_output_mono.txt"

    def ctx(wd: str | None) -> tuple[int, dict, str]:
        outfile.write_text("", encoding="utf-8")
        env = {**ENV, "EVENT": "workflow_dispatch", "PR_BASE": "", "PUSH_BEFORE": "", "MG_BASE": "",
               "GITHUB_OUTPUT": str(outfile)}
        if wd is not None:
            env["WD_IN"] = wd
        out = run([bash, "-c", by_id["ctx"]["run"]], cwd=mono, env=env)
        got = dict(line.split("=", 1) for line in outfile.read_text(encoding="utf-8").splitlines() if "=" in line)
        return out.returncode, got, out.stdout + out.stderr

    code, got, text = ctx(".")
    check("monorepo, working-directory .: the root decides as before (node, not python)",
          code == 0 and got.get("python") == "false" and got.get("node") == "true" and got.get("wd") == ".", (got, text))
    code, got, text = ctx(None)
    check("monorepo, working-directory unset: the root decides as before", code == 0 and got.get("wd") == "."
          and got.get("python") == "false", (got, text))
    code, got, text = ctx("backend/")
    check("monorepo, working-directory backend: python from backend/, Node still set up for the root package.json",
          code == 0 and got.get("python") == "true" and got.get("node") == "false" and got.get("node_any") == "true"
          and got.get("wd") == "backend", (got, text))
    for bad in ("../elsewhere", "/etc", "missing"):
        code, got, text = ctx(bad)
        check(f"working-directory {bad} fails the context step", code == 1 and "working-directory" in text, (code, text[-300:]))
    check("Set up Node follows node_any", next(s for s in steps if s.get("name") == "Set up Node").get("if")
          == "steps.ctx.outputs.node_any == 'true'")

    shim = tmp / "shim_mono"
    shim.mkdir()
    (shim / "python").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
    (shim / "pip-audit").write_text('#!/bin/sh\necho "pip-audit-ran in $(basename "$PWD") with $*"\n', encoding="utf-8",
                                    newline="\n")
    for name in ("python", "pip-audit"):
        os.chmod(shim / name, 0o755)
    path = str(shim) + os.pathsep + os.environ.get("PATH", "")
    if os.name == "nt":
        path = run([bash, "-c", 'printf %s "$(cygpath -u "$1"):$PATH"', "_", str(shim)]).stdout
    out = run([bash, "-c", by_id["deps"]["run"]], cwd=mono, env={**ENV, "PY": "true", "NODE": "false", "WD": "backend",
                                                                  "PATH": path})
    check("the dependency audit runs pip-audit in backend/ on its requirements", out.returncode == 0
          and "pip-audit-ran in backend with --progress-spinner off -r requirements.txt" in out.stdout,
          (out.returncode, out.stdout[-300:], out.stderr[-300:]))
    out = run([bash, "-c", by_id["deps"]["run"]], cwd=mono, env={**ENV, "PY": "false", "NODE": "true", "WD": ".",
                                                                  "PATH": path})
    check("working-directory .: the audit looks at the root as before (no lock file: a notice)",
          out.returncode == 0 and "Dependency audit skipped" in out.stdout, out.stdout[-300:])

    red = by_id["redbase"]
    (mono / ".eg" / "awbp").mkdir(parents=True)
    (mono / ".eg" / "awbp" / "red_on_base.py").write_text("import sys\nprint('ROB-ARGS', sys.argv[1:])\n", encoding="utf-8")
    default = inputs["red-on-base-command"]["default"]
    base = git(mono, "rev-parse", "HEAD")
    for wd, wanted in (("backend", "'--project-dir', 'backend'"), (".", None)):
        out = run([bash, "-c", red["run"]], cwd=mono, env={**ENV, "CMD": default, "EG_REPO": "org/EarnedGreen",
                                                            "EG_BASE": base, "EG_LABELS": "", "EG_TITLE": "t", "WD": wd})
        ok = out.returncode == 0 and "ROB-ARGS" in out.stdout and (
            wanted in out.stdout if wanted else "--project-dir" not in out.stdout)
        check(f"red on base with working-directory {wd} {'passes' if wanted else 'does not pass'} --project-dir", ok,
              (out.stdout[-300:], out.stderr[-300:]))


def _optional_steps(tmp: Path, bash: str, steps: list, verdict: str, base_env: dict) -> None:
    """SAST (T3) and the migration check (T18) skip with a notice when their files are absent and fail when present
    and failing; Earned Green's own secret scan runs only when the Earned Green checkout is in .eg."""
    by_id = {s.get("id"): s for s in steps}
    order = [s.get("id") for s in steps]
    check("the Earned Green secret scan step comes after the Earned Green checkout",
          "egsecrets" in order and order.index("egsecrets") > order.index("egcheckout"), order)
    eg = by_id.get("egsecrets", {})
    check("the Earned Green secret scan has no if (it decides by the checkout, as test integrity does)",
          eg and "if" not in eg and "if" not in by_id["integrity"])
    check("the Earned Green secret scan runs secret_scan.py --diff from .eg",
          "python -B .eg/awbp/secret_scan.py --diff \"$EG_BASE\"" in eg.get("run", ""))
    check("gitleaks is kept as a second scanner", "gitleaks" in by_id.get("secrets", {}).get("run", ""))

    def step(sid: str, cwd: Path, **env) -> subprocess.CompletedProcess:
        return run([bash, "-c", by_id[sid]["run"]], cwd=cwd, env={**ENV, **env})

    # A repository Earned Green set up without Python and without Alembic: no .earned-green/ci at all.
    plain = new_repo(tmp, "plain")
    (plain / "package.json").write_text("{}\n", encoding="utf-8")
    git(plain, "add", ".")
    git(plain, "commit", "-q", "-m", "base")
    base = git(plain, "rev-parse", "HEAD")
    out = step("sast", plain, BASE=base, PACKS="p/python", PY="false")
    check("SAST without the T3 files skips with a notice (exit 0)", out.returncode == 0 and "::notice::SAST skipped" in out.stdout,
          (out.returncode, out.stdout[-300:], out.stderr[-300:]))
    out = step("migrations", plain, BASE=base, PATHS="")
    check("the migration check without T18 skips with a notice (exit 0)",
          out.returncode == 0 and "::notice::Migration check skipped" in out.stdout and "T18" in out.stdout, (out.stdout, out.stderr))
    out = step("migrations", plain, BASE=base, PATHS="migrations/versions")
    check("the migration check without T18 but with migrations-paths set fails", out.returncode == 1, out.stdout)
    out = run([bash, "-c", verdict], env=base_env)
    check("a check that skipped with a notice (outcome success) does not fail the verdict", out.returncode == 0, out.stdout)

    ci = plain / ".earned-green" / "ci"
    ci.mkdir(parents=True)
    (ci / "sast_gate.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    out = step("sast", plain, BASE=base, PACKS="p/python", PY="false")
    check("SAST with only some T3 files fails (a broken install)", out.returncode == 1 and "incomplete" in out.stdout, out.stdout)
    (ci / "hermes-semgrep.yml").write_text("rules: []\n", encoding="utf-8")
    (ci / "bandit.yml").write_text("{}\n", encoding="utf-8")
    shim = tmp / "shim"
    shim.mkdir()
    (shim / "python").write_text("#!/bin/sh\necho shim-ran >&2\nexit 3\n", encoding="utf-8", newline="\n")
    os.chmod(shim / "python", 0o755)
    path = str(shim) + os.pathsep + os.environ.get("PATH", "")
    if os.name == "nt":
        path = run([bash, "-c", 'printf %s "$(cygpath -u "$1"):$PATH"', "_", str(shim)]).stdout
    out = step("sast", plain, BASE=base, PACKS="p/python", PY="false", PATH=path)
    check("SAST with the T3 files present runs, and a failure there fails the step",
          out.returncode == 3 and "shim-ran" in out.stderr and "skipped" not in out.stdout, (out.returncode, out.stdout[-300:]))
    (ci / "migration_check.py").write_text("import sys\nprint('migration-check-ran', sys.argv[1:])\nraise SystemExit(1)\n",
                                           encoding="utf-8")
    out = step("migrations", plain, BASE=base, PATHS="")
    check("the migration check with T18 present runs, and its failure fails the step",
          out.returncode == 1 and "migration-check-ran" in out.stdout, (out.stdout, out.stderr))
    (ci / "migration_check.py").write_text("print('migration-check-ran')\n", encoding="utf-8")
    out = step("migrations", plain, BASE=base, PATHS="")
    check("the migration check with T18 present and passing passes", out.returncode == 0 and "migration-check-ran" in out.stdout)

    # Earned Green's own secret scan: only when .eg holds the checkout.
    repo = new_repo(tmp, "egscan")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    out = step("egsecrets", repo, EG_REPO="", EG_BASE=base)
    check("without the Earned Green checkout and none configured, the secret scan skips with a notice",
          out.returncode == 0 and "::notice::Earned Green secret scan skipped" in out.stdout, (out.stdout, out.stderr))
    out = step("egsecrets", repo, EG_REPO="org/EarnedGreen", EG_BASE=base)
    check("Earned Green configured but not checked out: the secret scan fails", out.returncode == 1 and "not checked out" in out.stdout)
    (repo / ".eg" / "awbp").mkdir(parents=True)
    for name in ("secret_scan.py", "secret-patterns.json"):
        shutil.copy2(AWBP / name, repo / ".eg" / "awbp" / name)
    (repo / ".gitignore").write_text(".eg/\n", encoding="utf-8")
    (repo / "app.py").write_text("x = 2\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "clean change")
    out = step("egsecrets", repo, EG_REPO="org/EarnedGreen", EG_BASE=base)
    check("with the checkout in .eg the shared list scans the diff and a clean diff passes", out.returncode == 0
          and "skipped" not in out.stdout, (out.returncode, out.stdout[-300:], out.stderr[-300:]))
    fake = "AK" + "IA" + "QWERTYUIOPASDFGH"                 # an AWS key id shape, built here so no scanner flags this file
    (repo / "settings.py").write_text(f"KEY = '{fake}'\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "planted")
    out = step("egsecrets", repo, EG_REPO="org/EarnedGreen", EG_BASE=base)
    check("with the checkout in .eg a planted secret in the diff fails the step", out.returncode == 1
          and fake not in out.stdout + out.stderr, (out.returncode, out.stdout[-300:]))
    out = step("egsecrets", repo, EG_REPO="org/EarnedGreen", EG_BASE="")
    check("with the checkout but no base commit the Earned Green scan skips with a notice",
          out.returncode == 0 and "no base commit" in out.stdout)


# ------------------------------------------------------------------ T2 and T4

def _have_fastapi() -> tuple[str | None, str]:
    code = ("import importlib.util as u, sys; miss=[m for m in ('fastapi','httpx','pytest','pydantic') "
            "if u.find_spec(m) is None]; print(','.join(miss) or __import__('fastapi').__version__); sys.exit(1 if miss else 0)")
    probe = run([PY, "-B", "-c", code])
    return (probe.stdout.strip(), "") if probe.returncode == 0 else (None, probe.stdout.strip() or probe.stderr.strip()[-200:])


def _app_copy(tmp: Path, version: str, name: str) -> Path:
    dest = tmp / name
    shutil.copytree(FIX / f"fastapi_{version}", dest)
    out = run([PY, "-B", str(CLI), "--target", str(dest), "--only", "T2,T4"])
    if out.returncode != 0:
        raise RuntimeError(out.stderr)
    return dest


def _failed_by_tests(out: subprocess.CompletedProcess) -> bool:
    """Red because tests failed, not because pytest crashed or collected nothing."""
    return out.returncode == 1 and re.search(r"\b\d+ failed\b", out.stdout) is not None


def _pytest(repo: Path) -> subprocess.CompletedProcess:
    return run([PY, "-B", "-m", "pytest", "-q", "-vv", "--tb=short", "-p", "no:cacheprovider", "tests/security"], cwd=repo)


APP = "app/main.py"
BUGBACKS_APP = [
    ("router auth removed", [(APP, 'admin = APIRouter(dependencies=[Depends(require_role("ADMIN"))])', "admin = APIRouter()")],
     ["routes without auth:", "GET /admin/export"]),
    ("auth removed in a mounted app", [(APP, "async def client_report(report_id: int, user: dict = Depends(get_current_user)):",
                                        "async def client_report(report_id: int):"),
                                       (APP, 'return {"id": report_id, "org": user["org"]}', 'return {"id": report_id}')],
     ["routes without auth:", "GET /clients/acme/reports/{report_id}"]),
    ("untyped body", [(APP, "async def import_notes(body: ImportIn,", "async def import_notes(body: dict,"),
                      (APP, "len(body.titles)", "len(body)")],
     ["POST /notes/import: body parameter 'body' is untyped"]),
    ("raw Request on a write route", [(APP, "from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException",
                                       "from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException, Request"),
                                      (APP, "async def create_note(body: NoteIn,", "async def create_note(request: Request, body: NoteIn,")],
     ["POST /notes: endpoint takes the raw Request"]),
    ("public route renamed, list goes stale", [(APP, '@app.get("/health")', '@app.get("/healthz")')],
     ["PUBLIC_ROUTES('GET', '/health'): no such route any more", "GET /healthz"]),
    ("tenant leak on read", [(APP, "    note = _owned(note_id, user)\n    return note", "    note = NOTES[note_id]\n    return note")],
     ["cross tenant leak on note", "GET /notes/{note_id} as tenant B -> 200"]),
    ("tenant leak on write", [(APP, '    note = _owned(note_id, user)\n    note["title"]', '    note = NOTES[note_id]\n    note["title"]')],
     ["cross tenant leak on note", "PUT /notes/{note_id} as tenant B -> 200"]),
    ("forged tenant in the body honoured", [(APP, "class NoteIn(BaseModel):\n    title: str",
                                             "class NoteIn(BaseModel):\n    title: str\n    organization_id: str | None = None"),
                                            (APP, '"org": user["org"]}', '"org": body.organization_id or user["org"]}')],
     ["A sent tenant B's id in the body and B can now read it"]),
    ("new id route without a cross tenant case", [(APP, "\n\n@admin.get(\"/admin/export\")",
                                                   '\n\n@app.delete("/notes/{note_id}")\nasync def delete_note(note_id: int, '
                                                   'user: dict = Depends(get_current_user)):\n    NOTES.pop(note_id, None)\n'
                                                   '    return {}\n\n\n@admin.get("/admin/export")')],
     ["id routes with no cross tenant case", "DELETE /notes/{note_id}"]),
]


def test_fastapi_templates(tmp: Path) -> None:
    version, missing = _have_fastapi()
    if not version:
        SKIPS.append(f"not importable here ({missing}): T2 and T4 not run against the fixture app "
                     "(a sandbox that moves APPDATA hides packages installed in the user site)")
        return
    fixed = _app_copy(tmp, "fixed", "app_fixed")
    out = _pytest(fixed)
    check(f"T2 and T4 pass the fixed app (FastAPI {version})", out.returncode == 0, out.stdout[-1500:] + out.stderr[-800:])
    m = re.search(r"(\d+) passed", out.stdout)
    check("T2 and T4 ran at least 9 tests on the fixed app", m is not None and int(m.group(1)) >= 9, out.stdout[-300:])
    check("the forge test ran on the fixed app (not skipped)", "skipped" not in out.stdout, out.stdout[-300:])

    broken = _app_copy(tmp, "broken", "app_broken")
    out = _pytest(broken)
    check("T2 and T4 fail the broken app by failing tests", _failed_by_tests(out), out.stdout[-800:] + out.stderr[-800:])
    for needle in ("GET /admin/export", "POST /notes/import: body parameter 'body' is untyped",
                   "cross tenant leak on note", "GET /notes/{note_id} as tenant B -> 200"):
        check(f"broken app: the planted fault is named ({needle})", needle in out.stdout, out.stdout[-2500:])

    def one(case):
        label, edits, needles = case
        copy = _app_copy(tmp, "fixed", "bb_" + re.sub(r"\W+", "_", label))
        for rel, old, new in edits:
            mutate(copy / rel, old, new)
        return label, needles, _pytest(copy)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for label, needles, out in pool.map(one, BUGBACKS_APP):
            check(f"bug-back caught: {label}", _failed_by_tests(out), out.stdout[-1500:] + out.stderr[-800:])
            for needle in needles:
                check(f"bug-back {label}: names '{needle}'", needle in out.stdout, out.stdout[-2500:])

    # No forge case (ci-first-run-prep finding 10): no skip. It fails until the config states why, then passes.
    cfg_rel = "tests/security/eg_security_config.py"
    forge_line = '        "forge": lambda c, h, b: _create(c, h, {"organization_id": b}),\n'
    reason = '\nFORGE_NOT_APPLICABLE = "every create takes the tenant from the token; no body field names one"\n'

    def forge_case(name: str, drop_forge: bool, add_reason: bool) -> subprocess.CompletedProcess:
        copy = _app_copy(tmp, "fixed", name)
        if drop_forge:
            mutate(copy / cfg_rel, forge_line, "")
        if add_reason:
            with open(copy / cfg_rel, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(reason)
        return _pytest(copy)

    out = forge_case("forge_none_unstated", True, False)
    check("no forge case and no reason: T4 fails, naming FORGE_NOT_APPLICABLE", _failed_by_tests(out)
          and "test_forge_cases_or_a_stated_reason FAILED" in out.stdout and "FORGE_NOT_APPLICABLE" in out.stdout,
          out.stdout[-1500:])
    check("no forge case and no reason: nothing is skipped", "skipped" not in out.stdout, out.stdout[-300:])
    out = forge_case("forge_none_stated", True, True)
    check("no forge case with a stated reason: T4 passes and nothing is skipped",
          out.returncode == 0 and "skipped" not in out.stdout and "test_forged_tenant_in_body_is_ignored" not in out.stdout,
          out.stdout[-1500:])
    out = forge_case("forge_and_reason", False, True)
    check("a forge case and a reason contradict: T4 fails", _failed_by_tests(out)
          and "FORGE_NOT_APPLICABLE is set but RESOURCES has forge cases" in out.stdout, out.stdout[-1500:])

    # The config file shipped as a template must stay importable and say what to fill in.
    tmpl = _app_copy(tmp, "fixed", "template_defaults")
    (tmpl / "tests/security/eg_security_config.py").write_bytes((TEMPLATES / "security/eg_security_config.py").read_bytes())
    out = _pytest(tmpl)
    check("an untouched config fails loudly on T4 (asks for make_client)", _failed_by_tests(out)
          and "eg_security_config.make_client" in out.stdout, out.stdout[-1200:])


# ------------------------------------------------------------------ T18

MIG_FIXED = FIX / "alembic_fixed/migrations/versions/0002_add_status.py"
UP_ANCHOR = '    op.create_index("ix_notes_org", "notes", ["org"], postgresql_concurrently=True)\n'
DOWN_BODY = ('    op.drop_index("ix_notes_org", table_name="notes")\n'
             '    op.alter_column("notes", "title", existing_type=sa.String(500), type_=sa.String(200))\n'
             '    op.drop_column("notes", "status")\n')
BUGBACKS_MIG = [
    ("drop_table", [(UP_ANCHOR, UP_ANCHOR + '    op.drop_table("old_notes")\n')], "drop_table", 1),
    ("drop_column in a batch", [(UP_ANCHOR, UP_ANCHOR + '    with op.batch_alter_table("notes") as batch_op:\n'
                                 '        batch_op.drop_column("legacy_flag")\n')], "drop_column", 1),
    ("string narrowed", [('existing_type=sa.String(200), type_=sa.String(500))\n    op.create',
                          'existing_type=sa.String(200), type_=sa.String(100))\n    op.create')], "type_narrowing", 1),
    ("type change without existing_type", [('op.alter_column("notes", "title", existing_type=sa.String(200), type_=sa.String(500))\n    op.create',
                                            'op.alter_column("notes", "title", type_=sa.String(500))\n    op.create')], "type_narrowing", 1),
    ("integer narrowed", [(UP_ANCHOR, UP_ANCHOR + '    op.alter_column("notes", "id", existing_type=sa.BigInteger(), type_=sa.Integer())\n')],
     "type_narrowing", 1),
    ("text to varchar", [(UP_ANCHOR, UP_ANCHOR + '    op.alter_column("notes", "body", existing_type=sa.Text(), type_=sa.String(255))\n')],
     "type_narrowing", 1),
    ("add NOT NULL column without default", [(', server_default="open"', "")], "not_null_without_default", 1),
    ("set NOT NULL without default", [(UP_ANCHOR, UP_ANCHOR + '    op.alter_column("notes", "legacy_flag", existing_type=sa.Boolean(), nullable=False)\n')],
     "not_null_without_default", 1),
    ("empty downgrade", [(DOWN_BODY, "    pass\n")], "missing_downgrade", 1),
    ("downgrade raises", [(DOWN_BODY, "    raise NotImplementedError()\n")], "missing_downgrade", 1),
    ("no downgrade at all", [("\n\ndef downgrade():\n" + DOWN_BODY, "\n")], "missing_downgrade", 1),
    ("raw SQL drop column", [(UP_ANCHOR, UP_ANCHOR + '    op.execute("ALTER TABLE notes DROP COLUMN legacy_flag")\n')],
     "raw_sql_destructive", 1),
    ("raw SQL delete without where", [(UP_ANCHOR, UP_ANCHOR + '    op.execute(sa.text("DELETE FROM notes"))\n')],
     "raw_sql_destructive", 1),
    ("drop inside a helper upgrade calls", [("def upgrade():\n", 'def _cleanup():\n    op.drop_table("old_notes")\n\n\ndef upgrade():\n    _cleanup()\n')],
     "drop_table", 1),
    ("drop acknowledged with a plan", [(UP_ANCHOR, UP_ANCHOR + '    op.drop_column("notes", "legacy_flag")\n'
                                        '# eg-allow: drop_column -- expand in 0001, readers removed in PR 12, contract now\n')],
     "ACK", 0),
    ("acknowledgement without a real plan", [(UP_ANCHOR, UP_ANCHOR + '    op.drop_column("notes", "legacy_flag")\n# eg-allow: drop_column -- ok\n')],
     "allow_without_plan", 1),
    ("index without concurrently only warns", [("postgresql_concurrently=True", "unique=False")], "index_lock", 0),
    ("widening varchar to text passes", [(UP_ANCHOR, UP_ANCHOR + '    op.alter_column("notes", "org", existing_type=sa.String(64), type_=sa.Text())\n')],
     "0 blocking", 0),
    ("delete with where passes", [(UP_ANCHOR, UP_ANCHOR + '    op.execute("DELETE FROM notes WHERE org = \'gone\'")\n')], "0 blocking", 0),
    ("runtime SQL only warns", [(UP_ANCHOR, UP_ANCHOR + '    op.execute(f"UPDATE notes SET org = {1}")\n')], "sql_unreadable", 0),
]


def test_migrations(tmp: Path) -> None:
    out = run([PY, "-B", str(MIG), "--files", str(MIG_FIXED)])
    check("T18 passes the fixed migration", out.returncode == 0 and "0 blocking" in out.stdout, out.stdout)
    broken = FIX / "alembic_broken/migrations/versions/0002_add_status.py"
    out = run([PY, "-B", str(MIG), "--files", str(broken)])
    check("T18 fails the broken migration", out.returncode == 1, out.stdout)
    check("T18 names the planted drop_column", "drop_column('notes', 'legacy_flag')" in out.stdout, out.stdout)
    check("T18 says what it cannot see", "not checked:" in out.stdout)
    check("drop_column in downgrade() does not fire", "drop_column('notes', 'status')" not in out.stdout, out.stdout)

    for label, edits, needle, code in BUGBACKS_MIG:
        copy = tmp / "mig" / re.sub(r"\W+", "_", label) / "0002_add_status.py"
        copy.parent.mkdir(parents=True)
        shutil.copy(MIG_FIXED, copy)
        for old, new in edits:
            mutate(copy, old, new)
        out = run([PY, "-B", str(MIG), "--files", str(copy)])
        check(f"T18 bug-back {label}: exit {code}", out.returncode == code, out.stdout)
        check(f"T18 bug-back {label}: reports {needle}", needle in out.stdout, out.stdout)

    out = run([PY, "-B", str(MIG), "--files", str(MIG_FIXED), "--json"])
    try:
        data = json.loads(out.stdout)
        check("T18 --json gives checked and findings", data["checked"] and data["findings"] == [], data)
    except (json.JSONDecodeError, KeyError) as exc:
        check("T18 --json gives checked and findings", False, exc)

    # git mode: only migrations added since the base are checked; discovery finds versions/.
    repo = new_repo(tmp, "migrepo")
    shutil.copytree(FIX / "alembic_fixed/migrations", repo / "migrations",
                    ignore=shutil.ignore_patterns("0002_*"))
    (repo / "migrations/versions/0001_base.py").write_text(
        (repo / "migrations/versions/0001_base.py").read_text(encoding="utf-8") + '\n\ndef _unused():\n    op.drop_table("x")\n',
        encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    out = run([PY, "-B", str(MIG), "--base", base], cwd=repo)
    check("git mode with no new migration passes", out.returncode == 0 and "0 new migration" in out.stdout, out.stdout)
    shutil.copy(broken, repo / "migrations/versions/0002_add_status.py")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "add 0002")
    out = run([PY, "-B", str(MIG), "--base", base], cwd=repo)
    check("git mode catches the new destructive migration", out.returncode == 1 and "0002_add_status.py" in out.stdout, out.stdout)
    check("git mode leaves the old migration alone", "0001_base.py" not in out.stdout, out.stdout)
    mutate(repo / "migrations/versions/0002_add_status.py", '    op.drop_column("notes", "legacy_flag")', "    pass")
    mutate(repo / "migrations/versions/0001_base.py", '"title", sa.String(200)', '"title", sa.String(300)')
    git(repo, "commit", "-q", "-am", "fix 0002, edit 0001")
    out = run([PY, "-B", str(MIG), "--base", base], cwd=repo)
    check("git mode passes the fixed migration", out.returncode == 0, out.stdout)
    check("git mode warns on an edited existing migration", "WARN migrations/versions/0001_base.py" in out.stdout
          and "edited_migration" in out.stdout, out.stdout)
    out = run([PY, "-B", str(MIG)], cwd=repo)
    check("without --base or --files it refuses (exit 2)", out.returncode == 2, out.stdout)
    bare = tmp / "bare"
    bare.mkdir()
    out = run([PY, "-B", str(MIG), "--base", base], cwd=bare)
    check("no Alembic folder: nothing to check, exit 0", out.returncode == 0 and "nothing to check" in out.stdout, out.stdout)


# ------------------------------------------------------------------ T3

def test_sast(tmp: Path) -> None:
    try:
        import yaml
    except ImportError:
        SKIPS.append("PyYAML missing: rule files not checked")
        return
    rules_text = (TEMPLATES / "sast/hermes-semgrep.yml").read_text(encoding="utf-8")
    rules = yaml.safe_load(rules_text)["rules"]
    ids = [r["id"] for r in rules]
    check("Semgrep rule ids are unique", len(ids) == len(set(ids)), ids)
    for r in rules:
        has_logic = any(k in r for k in ("pattern", "patterns", "pattern-either", "pattern-regex")) or (
            r.get("mode") == "taint" and "pattern-sources" in r and "pattern-sinks" in r)
        check(f"rule {r['id']} is well formed", r.get("languages") and r.get("severity") in ("ERROR", "WARNING")
              and r.get("message") and has_logic and re.fullmatch(r"CWE-\d+", str(r.get("metadata", {}).get("cwe", ""))), r)
    stack = {"sql": "CWE-89", "subprocess": "CWE-78", "requests": "CWE-918", "yaml": "CWE-502", "pickle": "pickle",
             "jwt": "CWE-347", "log": "CWE-532"}
    for topic, needle in stack.items():
        check(f"rules cover {topic}", needle in rules_text)
    target = (TEMPLATES / "sast/hermes-semgrep.py").read_text(encoding="utf-8")
    annotated = re.findall(r"#\s*(ruleid|ok):\s*([\w-]+)", target)
    named = {rid for _, rid in annotated}
    check("every annotation names a real rule", named <= set(ids), named - set(ids))
    for rid in ids:
        check(f"rule {rid} has a ruleid test case", ("ruleid", rid) in annotated)
    bandit = yaml.safe_load((TEMPLATES / "sast/bandit.yml").read_text(encoding="utf-8"))
    check("bandit.yml parses with exclude_dirs and skips", isinstance(bandit.get("exclude_dirs"), list)
          and all(re.fullmatch(r"B\d{3}", s) for s in bandit.get("skips", [])), bandit)

    if shutil.which("semgrep"):
        out = run(["semgrep", "--test", "--metrics", "off", str(TEMPLATES / "sast")], timeout=600)
        check("semgrep --test passes the Hermes rule annotations", out.returncode == 0, out.stdout[-2000:] + out.stderr[-500:])
    else:
        SKIPS.append("semgrep not installed: Hermes rule matching unverified (run semgrep --test in awbp/templates/sast)")
    if not shutil.which("bandit"):
        SKIPS.append("bandit not installed: bandit.yml not loaded by bandit itself")

    # The gate, on a real git diff, fed findings in the documented Semgrep and Bandit JSON shape.
    repo = new_repo(tmp, "sastrepo")
    app = repo / "app" / "svc.py"
    app.parent.mkdir()
    app.write_text("import yaml\n\n\ndef old(stream):\n    return yaml.load(stream)\n", encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    app.write_text("import yaml\n\n\ndef old(stream):\n    return yaml.load(stream)\n\n\ndef new(stream):\n"
                   "    return yaml.safe_load(stream)\n", encoding="utf-8", newline="\n")
    git(repo, "commit", "-q", "-am", "fixed change")

    def sem(line, sev="ERROR", rule="hermes-yaml-unsafe-load"):
        return {"check_id": rule, "path": "app/svc.py", "start": {"line": line}, "end": {"line": line},
                "extra": {"severity": sev, "message": "m", "metadata": {"cwe": ["CWE-502: x"]}}}

    def ban(line, sev="HIGH", conf="HIGH"):
        return {"filename": "./app/svc.py", "line_number": line, "line_range": [line], "issue_severity": sev,
                "issue_confidence": conf, "test_id": "B506", "issue_text": "t", "issue_cwe": {"id": 20}}

    def gate(sem_rows, ban_rows, base_ref=base):
        (tmp / "s.json").write_text(json.dumps({"results": sem_rows, "errors": []}), encoding="utf-8")
        (tmp / "b.json").write_text(json.dumps({"results": ban_rows}), encoding="utf-8")
        return run([PY, "-B", str(GATE), "--base", base_ref, "--semgrep", str(tmp / "s.json"),
                    "--bandit", str(tmp / "b.json")], cwd=repo)

    out = gate([sem(5)], [ban(5)])
    check("gate passes the fixed change: high findings only on untouched lines", out.returncode == 0, out.stdout)
    check("gate reports untouched high findings as existing", out.stdout.count("existing high") == 2, out.stdout)

    app.write_text(app.read_text(encoding="utf-8") + "\n\ndef planted(stream):\n    return yaml.load(stream)\n",
                   encoding="utf-8", newline="\n")
    git(repo, "commit", "-q", "-am", "planted")
    out = gate([sem(5), sem(13)], [])
    check("bug-back: a new high Semgrep finding blocks", out.returncode == 1 and "BLOCK app/svc.py:13 [semgrep" in out.stdout, out.stdout)
    out = gate([], [ban(13)])
    check("bug-back: a new high Bandit finding blocks", out.returncode == 1 and "BLOCK app/svc.py:13 [bandit B506 CWE-20]" in out.stdout,
          out.stdout)
    out = gate([sem(13, "WARNING")], [ban(13, "HIGH", "LOW"), ban(13, "MEDIUM", "HIGH")])
    check("a new medium finding or a low confidence high is reported, not blocking", out.returncode == 0
          and out.stdout.count("new medium") == 3, out.stdout)
    out = gate([sem(13)], [], base_ref="")
    check("no base commit: report only, never block", out.returncode == 0 and "reporting only" in out.stdout, out.stdout)
    out = run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / "missing.json")], cwd=repo)
    check("missing scanner output fails the gate", out.returncode != 0 and "did not run" in (out.stdout + out.stderr),
          out.stdout + out.stderr)

    app.write_text(app.read_text(encoding="utf-8") + "\n\nX = eval('1')  # nosec\n", encoding="utf-8", newline="\n")
    git(repo, "commit", "-q", "-am", "bare suppression")
    out = gate([], [])
    check("bug-back: a bare nosec on an added line blocks", out.returncode == 1 and "[suppression]" in out.stdout, out.stdout)
    mutate(app, "# nosec\n", "# nosec B307  # eg-reason: literal arithmetic, no input\n")
    git(repo, "commit", "-q", "-am", "reasoned suppression")
    out = gate([], [])
    check("a nosec with eg-reason passes", out.returncode == 0, out.stdout)

    # The gate installed into a repository is itself an added file: its own source must not block.
    ci = repo / ".earned-green" / "ci"
    ci.mkdir(parents=True, exist_ok=True)
    (ci / "sast_gate.py").write_text(GATE.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "install the gate")
    out = gate([], [])
    check("the installed gate does not flag its own source", out.returncode == 0 and "[suppression]" not in out.stdout,
          out.stdout)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-ci-templates-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for name, fn in (("installer", test_installer), ("workflow", test_workflow), ("fastapi", test_fastapi_templates),
                         ("migrations", test_migrations), ("sast", test_sast)):
            area = tmp / name
            area.mkdir()
            try:
                fn(area)
            except Exception as exc:          # a crash in one area is a failure, not a silent stop
                check(f"{name} area ran without crashing", False, repr(exc))
    for row in FAIL:
        print("FAIL " + row)
    for reason in SKIPS:
        print("SKIP: " + reason)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
