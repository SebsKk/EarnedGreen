#!/usr/bin/env python3
"""Tests for awbp/ci_templates.py and the templates it writes (T1, T2, T3, T4, T18).

    python -B awbp/tests/test_ci_templates.py

Every check runs on copies in a temporary folder. The fixtures under
awbp/tests/fixtures/ci_templates/ hold a FastAPI app and Alembic migrations in two versions:
fixed (every check passes) and broken (one planted fault per check, marked PLANTED). Each
check must pass the fixed copy, catch the broken copy, and catch each fault put back one at a
time on a fresh copy of the fixed version (bug-backs).

Not run here, reported as SKIP: Semgrep and Bandit themselves (not installed on the machine
that wrote this), so the Earned Green rule matching is checked by structure and annotations only and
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
HELPER_RULE = AWBP / "sql_helper_rule.py"
PY = sys.executable

PASS: list[str] = []
FAIL: list[str] = []
SKIPS: list[str] = []
# GitHub runs a shell: bash step as bash --noprofile --norc -eo pipefail {0}: -e is on before the step's first line,
# and a set -uo pipefail inside the step does not turn it off. Every step script here runs the same way (0.7.9).
GH = ["--noprofile", "--norc", "-eo", "pipefail"]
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
    check("what-if lists 12 files", out.stdout.count("would write") == 12, out.stdout)

    target = tmp / "target"
    target.mkdir()
    out = run([PY, "-B", str(CLI), "--target", str(target)])
    written = sorted(p.relative_to(target).as_posix() for p in target.rglob("*") if p.is_file())
    expected = sorted([".github/workflows/eg-required.yml", ".github/workflows/eg-ci.yml",
                       ".earned-green/ci/eg-semgrep.yml", ".earned-green/ci/bandit.yml",
                       ".earned-green/ci/sast_gate.py", ".earned-green/ci/gate_policy.py",
                       ".earned-green/ci/gate-policy.json", ".earned-green/ci/migration_check.py",
                       "tests/security/test_route_auth_inventory.py", "tests/security/test_cross_tenant.py",
                       "tests/security/eg_route_inventory.py", "tests/security/eg_security_config.py"])
    check("install writes the 12 expected files", written == expected, written)
    check("installed workflow is byte identical to the template",
          (target / ".github/workflows/eg-required.yml").read_bytes() == (TEMPLATES / "ci/eg-required.yml").read_bytes())

    cfg = target / "tests/security/eg_security_config.py"
    cfg.write_text("# the repository's own edits\n", encoding="utf-8")
    out = run([PY, "-B", str(CLI), "--target", str(target)])
    check("rerun keeps an edited file", cfg.read_text(encoding="utf-8") == "# the repository's own edits\n")
    check("rerun reports the edited file as kept", re.search(r"^kept\s+tests/security/eg_security_config.py", out.stdout, re.M)
          is not None, out.stdout)
    check("rerun writes nothing", "0 written" in out.stdout, out.stdout)
    own = target / ".earned-green" / "semgrep-sql-helpers.yml"
    own.write_text("# the repository's own rules\nrules: []\n", encoding="utf-8")
    out = run([PY, "-B", str(CLI), "--target", str(target)])
    check("rerun leaves the repository's .earned-green/semgrep-*.yml alone",
          own.read_text(encoding="utf-8") == "# the repository's own rules\nrules: []\n"
          and "semgrep-sql-helpers" not in out.stdout, out.stdout)
    py = tmp / "setup-own-rules"
    py.mkdir()
    git(py, "init", "-q", "-b", "main")
    (py / "pyproject.toml").write_text("[project]\nname = 'x'\nversion = '0'\n", encoding="utf-8")
    (py / ".earned-green").mkdir()
    mine = py / ".earned-green" / "semgrep-sql-helpers.yml"
    mine.write_text("# mine\nrules: []\n", encoding="utf-8")
    plan = run([PY, "-B", str(AWBP / "repo_setup.py"), "--target", str(py), "--plan-json", "--no-hooks"])
    try:
        planned = [row.get("path", "") for row in json.loads(plan.stdout).get("files", [])]
    except ValueError:
        planned = ["<unparsed>"]
    check("repo_setup plans T3 for a Python repository and never plans a .earned-green/semgrep-*.yml",
          ".earned-green/ci/eg-semgrep.yml" in planned
          and not [x for x in planned if x.startswith(".earned-green/semgrep-")], (plan.returncode, planned[:12]))
    run([PY, "-B", str(AWBP / "repo_setup.py"), "--target", str(py), "--apply", "--no-hooks"])
    run([PY, "-B", str(AWBP / "repo_setup.py"), "--target", str(py), "--apply", "--no-hooks"])
    check("repo_setup --apply, twice, leaves the repository's semgrep-sql-helpers.yml byte identical",
          mine.read_text(encoding="utf-8") == "# mine\nrules: []\n" and (py / ".earned-green/ci/eg-semgrep.yml").is_file())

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

def test_crlf_checkout(tmp: Path) -> None:
    """R-078-06: a Windows checkout with core.autocrlf (text=auto) has eg-ci.yml with CRLF line ends. The installer
    fills it in and keeps its line ends, and a written file that differs only in line ends is the same file."""
    sys.path.insert(0, str(AWBP))
    import ci_templates
    item = next(i for i in ci_templates.catalogue() if i.source.name == "eg-ci.yml")
    crlf_source = tmp / "eg-ci.yml"
    crlf_source.write_bytes(item.source.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    crlf_item = ci_templates.Item(item.template, crlf_source, item.dest, item.what)
    try:
        out, error = ci_templates.render(crlf_item, "backend", "20"), ""
    except ValueError as exc:
        out, error = b"", repr(exc)
    lf = out.replace(b"\r\n", b"\n")
    check("a CRLF eg-ci.yml is filled in (working-directory and node-version), no error", not error
          and b'      working-directory: "backend"\n' in lf and b'      node-version: "20"\n' in lf, error)
    check("and keeps its CRLF line ends", out.count(b"\n") == out.count(b"\r\n") > 0, out[:200])
    check("a CRLF eg-ci.yml renders like the LF one, line ends aside",
          lf == ci_templates.render(item, "backend", "20").replace(b"\r\n", b"\n"))
    target = tmp / "crlf-target"
    target.mkdir()
    run([PY, "-B", str(CLI), "--target", str(target)])
    for path in target.rglob("*"):
        if path.is_file():
            path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    out2 = run([PY, "-B", str(CLI), "--target", str(target)])
    check("files that differ only in line ends (a CRLF checkout) are the same, not kept as edited",
          out2.returncode == 0 and "kept" not in out2.stdout and out2.stdout.count("same ") == 12,
          (out2.returncode, out2.stdout[-600:], out2.stderr[-300:]))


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
    check("the job named eg-required, plus only the notify job, which runs no code of the repository",
          list(jobs) == ["eg-required", "notify"], list(jobs))
    job = jobs.get("eg-required", {})
    check("workflow token is read only", reusable.get("permissions") == {"contents": "read"}, reusable.get("permissions"))
    check("job token reads only: the code and, since 0.7.12.1, the repository's workflow artifacts (green records, read map)",
          job.get("permissions") == {"contents": "read", "actions": "read"}, job.get("permissions"))
    check("caller token is read only, but for the open list the notify job keeps and the artifacts the job reads",
          caller.get("permissions") == {"contents": "read"}
          and caller["jobs"]["eg"].get("permissions") == {"contents": "read", "issues": "write", "actions": "read"})
    check("caller runs every test on weekday nights (0.7.12.1)", "schedule" in on_c and on_c["schedule"]
          and on_c["schedule"][0].get("cron") == "23 2 * * 1-5", on_c.get("schedule"))
    check("job has a timeout", "timeout-minutes" in job)
    # F-119: the caller passes exactly the secrets eg-required declares, never every repository secret.
    sys.path.insert(0, str(AWBP))
    import ci_templates
    item = next(i for i in ci_templates.catalogue() if i.source.name == "eg-ci.yml")
    declared = set((on_r.get("workflow_call") or {}).get("secrets") or {})
    wanted = {name: "${{ secrets.%s }}" % name for name in ("ORG_GITHUB_READ_TOKEN", "EG_AGENT_HUB_TOKEN", "EG_SLACK_BOT_TOKEN")}
    check("eg-required declares exactly the secrets the caller passes", declared == set(wanted), sorted(declared))
    for label, project in (("root", ""), ("backend", "backend")):
        text = ci_templates.render(item, project).decode("utf-8")
        passed = yaml.safe_load(text)["jobs"]["eg"].get("secrets")
        check(f"the caller rendered for {label} has no secrets: inherit",
              not re.search(r"^\s*secrets\s*:\s*inherit\b", text, re.M) and passed != "inherit", passed)
        check(f"the caller rendered for {label} passes exactly the three declared secrets",
              passed == wanted, passed)
    # F-138: the setup fills in node-version; the filled caller parses and passes an input eg-required declares.
    declared_inputs = (on_r.get("workflow_call") or {}).get("inputs") or {}
    for version in ("v20.11.1", ">=18 <21", "lts/iron"):
        given = yaml.safe_load(ci_templates.render(item, "backend", version).decode("utf-8"))["jobs"]["eg"]["with"]
        check(f"the caller rendered with node-version {version} passes it as a declared input",
              given.get("node-version") == version and "node-version" in declared_inputs
              and given.get("working-directory") == "backend", given)
    conc = caller.get("concurrency", {})
    check("caller has a concurrency group per ref", "github.ref" in str(conc.get("group", "")), conc)
    check("caller calls the local reusable workflow", caller["jobs"]["eg"].get("uses") == "./.github/workflows/eg-required.yml")
    steps = job.get("steps", [])
    uses = [s["uses"] for s in steps if "uses" in s]
    check("every action is pinned to a full commit SHA", uses and all(re.fullmatch(r"[\w.-]+/[\w.-]+(/[\w.-]+)?@[0-9a-f]{40}", u) for u in uses), uses)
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
        done = subprocess.run([gl_bash], input=script, cwd=gl_dir, capture_output=True, text=True, env={**os.environ, "BASE": ""})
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
    check("gitleaks config keeps the default rules and its first allowlist is only the setup manifest", bool(ok), gl_cfg)
    try:
        others = parsed["allowlists"][1:]
        ok = len(others) == 2 and all(row["targetRules"] == ["generic-api-key"] for row in others)
    except Exception as exc:
        ok, others = False, repr(exc)
    check("every other gitleaks allowlist acts on generic-api-key alone, so provider rules still fire", ok, others)
    check("scanners are pinned by version", all(x in reusable_text for x in ('"semgrep==', '"bandit==', '"pip-audit==')))
    code_lines = "\n".join(line for line in reusable_text.splitlines() if not line.lstrip().startswith("#"))
    check("no AI review step (O3)", not re.search(r"claude|anthropic|openai|ai[- ]review", code_lines, re.I))
    names = " ".join(s.get("name", "") for s in steps).lower()
    for part in ("tests", "type check", "lint", "secret scan", "dependency audit", "sast", "migration",
                 "test integrity", "red on base", "client identifiers", "dependency names"):
        check(f"workflow has a step for {part}", part in names, names)
    # readmap and record keep bookkeeping for later runs (0.7.12.1): neither is a check, and neither can fail a run.
    checks = [s for s in steps if s.get("id") not in (None, "ctx", "egcheckout", "egselect", "depcache", "select",
                                                      "testsbase", "bar", "notice", "verdict", "readmap", "record")]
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
            "integrity": "INTEGRITY", "redbase": "REDBASE", "clientids": "CLIENTIDS", "depnames": "DEPNAMES"}
    check("verdict covers exactly the check steps", sorted(keys[s["id"]] for s in checks) == sorted(keys.values()), ids)
    base_env = {**ENV, **{f"R_{v}": "success" for v in keys.values()}}
    check("verdict passes when every check succeeded", run([bash, *GH, "-c", script], env=base_env).returncode == 0)
    for outcome in ("failure", "cancelled", "skipped", ""):
        out = run([bash, *GH, "-c", script], env={**base_env, "R_SAST": outcome})
        check(f"verdict fails when one check is {outcome or 'missing'}", out.returncode == 1, out.stdout)
    _optional_steps(tmp, bash, steps, script, base_env)
    _client_and_dependency_steps(tmp, bash, steps, script, base_env)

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
        out = run([bash, *GH, "-c", ctx], cwd=repo, env=env)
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
        out = run([bash, *GH, "-c", by_id["ctx"]["run"]], cwd=mono, env=env)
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

    # The 0.7.8 audit step runs pip-audit from its inline Python and reads the JSON report: the stand ins of
    # test_diff_scoped answer, and the calls log says where pip-audit ran and with what.
    shim, path = _shims(tmp / "mono-shims", bash)
    out = run([bash, *GH, _script(tmp, "deps", by_id["deps"]["run"])], cwd=mono, env={**ENV, "PY": "true", "NODE": "false", "WD": "backend",
                                                                  "PATH": path, "EG_SHIM_DIR": str(shim), "BASE": ""})
    audits = _calls(shim, "pip-audit")
    check("the dependency audit runs pip-audit in backend/ on its requirements", out.returncode == 0
          and len(audits) == 1 and audits[0]["cwd"] == "backend" and audits[0]["args"][-2:] == ["-r", "requirements.txt"],
          (out.returncode, audits, out.stdout[-300:], out.stderr[-300:]))
    out = run([bash, *GH, _script(tmp, "deps", by_id["deps"]["run"])], cwd=mono, env={**ENV, "PY": "false", "NODE": "true", "WD": ".",
                                                                  "PATH": path, "EG_SHIM_DIR": str(shim), "BASE": ""})
    check("working-directory .: the audit looks at the root as before (no lock file: a notice)",
          out.returncode == 0 and "Dependency audit skipped" in out.stdout, out.stdout[-300:])

    red = by_id["redbase"]
    (mono / ".eg" / "awbp").mkdir(parents=True)
    (mono / ".eg" / "awbp" / "red_on_base.py").write_text("import sys\nprint('ROB-ARGS', sys.argv[1:])\n", encoding="utf-8")
    default = inputs["red-on-base-command"]["default"]
    base = git(mono, "rev-parse", "HEAD")
    for wd, wanted in (("backend", "'--project-dir', 'backend'"), (".", None)):
        out = run([bash, *GH, "-c", red["run"]], cwd=mono, env={**ENV, "CMD": default, "EG_REPO": "org/EarnedGreen",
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
        return run([bash, *GH, "-c", by_id[sid]["run"]], cwd=cwd, env={**ENV, **env})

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
    out = run([bash, *GH, "-c", verdict], env=base_env)
    check("a check that skipped with a notice (outcome success) does not fail the verdict", out.returncode == 0, out.stdout)

    ci = plain / ".earned-green" / "ci"
    ci.mkdir(parents=True)
    (ci / "sast_gate.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    out = step("sast", plain, BASE=base, PACKS="p/python", PY="false")
    check("SAST with only some T3 files fails (a broken install)", out.returncode == 1 and "incomplete" in out.stdout, out.stdout)
    (ci / "eg-semgrep.yml").write_text("rules: []\n", encoding="utf-8")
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
    # The repository's own rule files (.earned-green/semgrep-*.yml, G-002-05) go to semgrep next to the Earned Green file.
    shim2 = tmp / "shim-sast"
    shim2.mkdir()
    (shim2 / "python").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
    (shim2 / "semgrep").write_text('#!/bin/sh\necho "$@" > semgrep-args.txt\necho \'{"results": []}\' > semgrep.json\n',
                                   encoding="utf-8", newline="\n")
    for name in ("python", "semgrep"):
        os.chmod(shim2 / name, 0o755)
    path2 = str(shim2) + os.pathsep + os.environ.get("PATH", "")
    if os.name == "nt":
        path2 = run([bash, "-c", 'printf %s "$(cygpath -u "$1"):$PATH"', "_", str(shim2)]).stdout
    (plain / ".earned-green" / "semgrep-sql-helpers.yml").write_text("rules: []\n", encoding="utf-8")
    (plain / ".earned-green" / "notes.yml").write_text("rules: []\n", encoding="utf-8")
    # No base here: since 0.7.8 Semgrep scans only the files a change touches, and this repository has no change
    # after its base. Without a base it scans the whole tree, so Semgrep runs (its targets: test_diff_scoped).
    out = step("sast", plain, BASE="", PACKS="p/python", PY="false", PATH=path2)
    args = (plain / "semgrep-args.txt").read_text(encoding="utf-8") if (plain / "semgrep-args.txt").is_file() else ""
    check("SAST loads the repository's .earned-green/semgrep-*.yml with the Earned Green rules and the packs",
          out.returncode == 0 and "--config .earned-green/ci/eg-semgrep.yml" in args and "--config p/python" in args
          and "--config .earned-green/semgrep-sql-helpers.yml" in args, (out.returncode, args, out.stdout[-300:]))
    check("SAST loads only semgrep-*.yml from .earned-green, not every yml there", "notes.yml" not in args, args)
    (plain / ".earned-green" / "semgrep-sql-helpers.yml").unlink()
    (plain / "semgrep-args.txt").unlink()
    out = step("sast", plain, BASE="", PACKS="p/python", PY="false", PATH=path2)
    args = (plain / "semgrep-args.txt").read_text(encoding="utf-8") if (plain / "semgrep-args.txt").is_file() else ""
    check("SAST without a repository rule file runs with the Earned Green rules and the packs only (no stray glob)",
          out.returncode == 0 and "semgrep-*" not in args and args.count("--config") == 2, (out.returncode, args))
    # G-002-08: execute the shipped workflow with a failed scanner and the actual gate.
    (ci / "sast_gate.py").write_text(GATE.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    python_path = PY.replace("\\", "/")
    (shim2 / "python").write_text(
        f'#!/bin/sh\nif [ "$1" = "-m" ]; then exit 0; fi\nexec "{python_path}" "$@"\n',
        encoding="utf-8", newline="\n")
    for scanner_exit, expected in ((7, 1), (2, 1), (0, 0)):
        (shim2 / "semgrep").write_text(
            "#!/bin/sh\nprintf '%s\\n' '{\"results\": [], \"errors\": []}' > semgrep.json\n"
            f'exit {scanner_exit}\n', encoding="utf-8", newline="\n")
        out = step("sast", plain, BASE="", PACKS="p/python", PY="false", PATH=path2)
        check(f"G-002-08: actual workflow scanner exit {scanner_exit} gives gate exit {expected}",
              out.returncode == expected and (scanner_exit == 0 or "scanner exit" in out.stdout),
              (out.returncode, out.stdout[-400:], out.stderr[-300:]))
        outputs = tmp / f"sast-output-{scanner_exit}.txt"
        step("sast", plain, BASE="", PACKS="p/python", PY="false", PATH=path2, GITHUB_OUTPUT=str(outputs))
        check(f"a scanner that failed is SETUP, not a finding (scanner exit {scanner_exit})",
              (_outputs(outputs).get("status") == "setup") is (scanner_exit != 0), _outputs(outputs))
    (shim2 / "python").write_text("#!/bin/sh\nexit 0\n", encoding="utf-8", newline="\n")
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
    check("Earned Green configured but not loaded: the secret scan does not run and raises no error of its own",
          out.returncode == 0 and "did not load" in out.stdout and "::error" not in out.stdout, out.stdout)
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


def _client_and_dependency_steps(tmp: Path, bash: str, steps: list, verdict: str, base_env: dict) -> None:
    """G3 and G11 in the workflow: both run from the .eg checkout on the change; client identifiers warn by default
    and fail in block mode; dependency names fail on a missing package and only warn when the registry could not be
    asked; the Verdict prints each one's summary line. No registry is asked here: the command is given a fixture."""
    by_id = {s.get("id"): s for s in steps}
    order = [s.get("id") for s in steps]
    check("the G3 and G11 steps come after the Earned Green checkout",
          "clientids" in order and "depnames" in order and order.index("clientids") > order.index("egcheckout")
          and order.index("depnames") > order.index("egcheckout"), order)
    check("the G3 step runs client_identifiers.py --diff from .eg with the mode input",
          "client_identifiers.py --diff" in (TEMPLATES / "ci" / "eg-required.yml").read_text(encoding="utf-8")
          and "EG_CLIENT_MODE" in by_id["clientids"].get("env", {}))
    verdict_env = json.dumps(next(s for s in steps if s.get("name") == "Verdict").get("env", {}))
    check("the Verdict reads the G3 and G11 summary lines",
          "steps.clientids.outputs.note" in verdict_env and "steps.depnames.outputs.note" in verdict_env)

    def step(sid: str, cwd: Path, **env) -> subprocess.CompletedProcess:
        return run([bash, *GH, "-c", by_id[sid]["run"]], cwd=cwd, env={**ENV, **env})

    repo = new_repo(tmp, "g3g11")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    (repo / "requirements.txt").write_text("requests==2.32.3\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    for sid, word in (("clientids", "Client identifier check skipped"), ("depnames", "Dependency name check skipped")):
        out = step(sid, repo, EG_REPO="", EG_BASE=base, CMD="exit 9", EG_CLIENT_MODE="")
        check(f"{sid}: without the Earned Green checkout and none configured it skips with a notice",
              out.returncode == 0 and f"::notice::{word}" in out.stdout, (out.returncode, out.stdout[-300:]))
        out = step(sid, repo, EG_REPO="org/EarnedGreen", EG_BASE=base, CMD="exit 9", EG_CLIENT_MODE="")
        check(f"{sid}: configured but not loaded: not run, no error of its own (the Verdict gives one SETUP line)",
              out.returncode == 0 and "did not load" in out.stdout and "::error" not in out.stdout, out.stdout)
    # RQ-001 G-001-11: a caller pinned to an older Earned Green release (a checkout in .eg without the new module)
    # gets NOT CHECKED, a warning, not a failure; a caller who opted into block mode still fails.
    (repo / ".eg" / "awbp").mkdir(parents=True)
    shutil.copy2(AWBP / "secret_scan.py", repo / ".eg" / "awbp" / "secret_scan.py")
    old_out = tmp / "g3g11-old-release-output.txt"
    for sid, module in (("clientids", "client_identifiers.py"), ("depnames", "dependency_names.py")):
        old_out.write_text("", encoding="utf-8")
        out = step(sid, repo, EG_REPO="org/EarnedGreen", EG_BASE=base, CMD="exit 9", EG_CLIENT_MODE="",
                   GITHUB_OUTPUT=str(old_out))
        note = old_out.read_text(encoding="utf-8")
        check(f"G-001-11 {sid}: an older pinned release without {module} is NOT CHECKED, a warning, and passes",
              out.returncode == 0 and "::warning::" in out.stdout and "NOT CHECKED" in out.stdout and module in out.stdout
              and "NOT CHECKED" in note, (out.returncode, out.stdout[-400:], note))
    out = step("clientids", repo, EG_REPO="org/EarnedGreen", EG_BASE=base, CMD="exit 9", EG_CLIENT_MODE="block")
    check("G-001-11 clientids: client-identifiers-mode block with an older release that lacks the check fails",
          out.returncode == 1 and "::error::" in out.stdout and "client_identifiers.py" in out.stdout,
          (out.returncode, out.stdout[-400:]))
    shutil.rmtree(repo / ".eg")
    (repo / ".eg" / "awbp").mkdir(parents=True)
    for name in ("secret_scan.py", "secret-patterns.json", "client_identifiers.py", "dependency_names.py",
                 "popular-packages.json"):
        shutil.copy2(AWBP / name, repo / ".eg" / "awbp" / name)
    (repo / ".gitignore").write_text(".eg/\nfx.json\n", encoding="utf-8")
    client = "zeta" + "corp"
    # The client inventory comes from the Agent Hub, not the repository: the repository's registry holds only its
    # enforcement and allow entries; the inventory is a fresh dated cache read offline (no network here), in a
    # private home folder so no real Agent Hub sign in on this machine is read.
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "client-registry.json").write_text(json.dumps({"enforcement": "warn", "allow": [],
                                                                             "exclude_paths": []}), encoding="utf-8")
    (repo / "app.py").write_text(f"x = 1\nif tenant == '{client}':\n    x = 2\n", encoding="utf-8")
    home = tmp / "g3-home"
    home.mkdir()
    cache = tmp / "g3-inventory.json"
    import datetime as _dt
    exported = _dt.datetime.now(_dt.timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    cache.write_text(json.dumps({"schema_version": 1, "source": "https://ai.example.test/v0/space/clients",
                                 "read_at": exported, "response": {
                                     "exported": exported, "sources_answered": ["fabrikam:ops.clients"],
                                     "sources_failed": [], "master_source": "fabrikam:ops.clients",
                                     "clients": [{"name": "Zeta Corp", "source": "fabrikam:ops.clients", "id": "1",
                                                  "short_forms": ["zeta corp", "zeta-corp", "zeta_corp", client]}]}}),
                     encoding="utf-8")
    inv_env = {"HOME": str(home), "USERPROFILE": str(home), "EG_CLIENT_INVENTORY_CACHE": str(cache),
               "AGENT_HUB_API_URL": "https://ai.example.test", "EG_AGENT_HUB_TOKEN": "", "AGENT_HUB_URL": "",
               "EG_OFFLINE": "1"}
    (repo / "requirements.txt").write_text("requests==2.32.3\nreqeusts==1.0\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "planted")
    clientcmd = by_id["clientids"]["env"]["CMD"]
    out = step("clientids", repo, EG_REPO="org/EarnedGreen", EG_BASE=base, EG_CLIENT_MODE="", **inv_env,
               CMD='python -B .eg/awbp/client_identifiers.py --diff "$EG_BASE" ${EG_CLIENT_MODE:+--mode "$EG_CLIENT_MODE"}')
    check("G3 in CI: a listed client in the change warns and passes by default (D6)",
          out.returncode == 0 and "WARN  app.py:2: client-branch" in out.stdout and "PASS (enforcement warn)" in out.stdout,
          (out.returncode, out.stdout[-500:], out.stderr[-300:]))
    out = step("clientids", repo, EG_REPO="org/EarnedGreen", EG_BASE=base, EG_CLIENT_MODE="block", **inv_env,
               CMD='python -B .eg/awbp/client_identifiers.py --diff "$EG_BASE" ${EG_CLIENT_MODE:+--mode "$EG_CLIENT_MODE"}')
    check("G3 in CI: client-identifiers-mode block fails the step on the same change",
          out.returncode == 1 and "BLOCK app.py:2" in out.stdout, (out.returncode, out.stdout[-500:]))
    no_token = {**inv_env, "EG_CLIENT_INVENTORY_CACHE": str(tmp / "g3-no-cache.json"), "EG_OFFLINE": "",
                "GITHUB_ACTIONS": "true"}
    nt_out = tmp / "g3-no-token-output.txt"
    nt_out.write_text("", encoding="utf-8")
    out = step("clientids", repo, EG_REPO="org/EarnedGreen", EG_BASE=base, EG_CLIENT_MODE="", **no_token,
               GITHUB_OUTPUT=str(nt_out),
               CMD='python -B .eg/awbp/client_identifiers.py --diff "$EG_BASE" ${EG_CLIENT_MODE:+--mode "$EG_CLIENT_MODE"}')
    note = nt_out.read_text(encoding="utf-8")
    check("G3 in CI without the EG_AGENT_HUB_TOKEN secret: a ::notice:: naming the secret, the step passes, and the "
          "summary says NOT CHECKED (never PASS)", out.returncode == 0
          and "::notice::Client identifiers: client inventory NOT CHECKED" in out.stdout and "EG_AGENT_HUB_TOKEN" in out.stdout
          and ": NOT CHECKED (enforcement warn)" in note and ": PASS" not in note, (out.returncode, out.stdout[-600:], note))
    check("G3 in CI: the step passes the EG_AGENT_HUB_TOKEN secret and the agent-hub-api-url input to the check",
          by_id["clientids"]["env"].get("EG_AGENT_HUB_TOKEN") == "${{ secrets.EG_AGENT_HUB_TOKEN }}"
          and by_id["clientids"]["env"].get("AGENT_HUB_API_URL") == "${{ inputs.agent-hub-api-url }}",
          by_id["clientids"]["env"])
    check("G3 in CI: the input's default command is the one tested", "${{ inputs.client-identifiers-command }}" == clientcmd)
    fixture = repo / "fx.json"
    fixture.write_text(json.dumps({"pypi": {"requests": {"created": "2011-02-14T00:00:00Z"}, "reqeusts": None}}),
                       encoding="utf-8")
    cmd = 'python -B .eg/awbp/dependency_names.py --diff "$EG_BASE" --registry-fixture fx.json'
    out = step("depnames", repo, EG_REPO="org/EarnedGreen", EG_BASE=base, CMD=cmd)
    check("G11 in CI: a new package missing from PyPI fails the step and is named",
          out.returncode == 1 and "BLOCK requirements.txt:2: pypi package reqeusts: missing" in out.stdout,
          (out.returncode, out.stdout[-500:], out.stderr[-300:]))
    out = step("depnames", repo, EG_REPO="org/EarnedGreen", EG_BASE=base,
               CMD='python -B .eg/awbp/dependency_names.py --diff "$EG_BASE" --offline')
    check("G11 in CI: offline is NOT CHECKED, a warning that passes the step (never a block, never a pass)",
          out.returncode == 0 and "NOT CHECKED" in out.stdout and ": PASS" not in out.stdout, out.stdout[-400:])
    out_file = tmp / "g3g11-github-output.txt"
    out_file.write_text("", encoding="utf-8")
    step("depnames", repo, EG_REPO="org/EarnedGreen", EG_BASE=base, GITHUB_OUTPUT=str(out_file),
         CMD='python -B .eg/awbp/dependency_names.py --diff "$EG_BASE" --offline')
    note = out_file.read_text(encoding="utf-8")
    check("G11 in CI: the summary line goes to the step output for the Verdict",
          note.startswith("note=dependency names (diff):") and "NOT CHECKED" in note, note)
    env = {**base_env, "N_DEPNAMES": note.strip()[len("note="):]}
    out = run([bash, *GH, "-c", verdict], env=env)
    check("the Verdict prints a passing check's warnings summary", out.returncode == 0
          and "DEPNAMES: success (dependency names (diff):" in out.stdout, out.stdout[-400:])
    out = run([bash, *GH, "-c", verdict], env={**base_env, "R_CLIENTIDS": "failure"})
    check("the Verdict fails when the G3 step failed (block mode)", out.returncode == 1)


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


# Public route markers (owner decision 2026-10-06): a public route says so next to itself with public_route(reason)
# (awbp/templates/security/public_route.py, written into the app package by repo_setup); the inventory reads the
# markers from the app. The fixture app keeps the old PUBLIC_ROUTES list (a repository set up before markers).
CFG_REL = "tests/security/eg_security_config.py"
LEGACY_LIST = ('PUBLIC_ROUTES = {\n    ("GET", "/health"): "load balancer probe, returns no data",\n'
               '    ("POST", "/login"): "issues the token, so it cannot require one",\n}\n')
MARKED_EDITS = [
    (APP, "from pydantic import BaseModel\n", "from pydantic import BaseModel\n\nfrom app.public_route import public_route\n"),
    (APP, '@app.get("/health")', '@app.get("/health", dependencies=[public_route("load balancer probe, returns no data")])'),
    (APP, '@app.post("/login")', '@app.post("/login", dependencies=[public_route("issues the token, so it cannot require one")])'),
    (CFG_REL, LEGACY_LIST, "DEPRECATED_PUBLIC_LIST_FAILS = True\n"),
]
BLANK_MARKER_ROUTE = ('\n\nasync def _blank_marker() -> None:\n    return None\n\n\n'
                      '_blank_marker.__public_route__ = "   "\n\n\n'
                      '@app.get("/status", dependencies=[Depends(_blank_marker)])\nasync def status():\n    return {}\n')
BUGBACKS_MARKERS = [
    ("public marker removed", [(APP, '@app.get("/health", dependencies=[public_route("load balancer probe, returns no data")])',
                                '@app.get("/health")')],
     ["routes without auth:", "GET /health", "no public route marker"]),
    ("new route without a marker or auth", [(APP, "\n\n@admin.get(\"/admin/export\")",
                                             '\n\n@app.get("/debug/dump")\nasync def dump():\n    return list(NOTES.values())'
                                             '\n\n\n@admin.get("/admin/export")')],
     ["routes without auth:", "GET /debug/dump", "no public route marker"]),
    ("public marker with an empty reason", [(APP, '\n\n# A client app mounted', BLANK_MARKER_ROUTE + '\n\n# A client app mounted')],
     ["GET /status", "public route marker with an empty reason"]),
    ("redundant marker on an authenticated route", [(APP, '@app.post("/notes")',
                                                     '@app.post("/notes", dependencies=[public_route("not needed here")])')],
     ["redundant public markers:", "POST /notes", "remove the marker"]),
]


def _marked_copy(tmp: Path, name: str) -> Path:
    copy = _app_copy(tmp, "fixed", name)
    shutil.copy2(TEMPLATES / "security" / "public_route.py", copy / "app" / "public_route.py")
    for rel, old, new in MARKED_EDITS:
        mutate(copy / rel, old, new)
    return copy


def test_public_route_markers(tmp: Path) -> None:
    version, missing = _have_fastapi()
    if not version:
        SKIPS.append(f"not importable here ({missing}): the public route markers were not run against the fixture app")
        return
    marked = _marked_copy(tmp, "marked")
    out = _pytest(marked)
    check("markers: the fixture app with public_route markers and no PUBLIC_ROUTES list passes T2 and T4",
          out.returncode == 0 and "PUBLIC_ROUTES in eg_security_config.py is deprecated" not in out.stdout
          and "DeprecationWarning" not in out.stdout, out.stdout[-1500:] + out.stderr[-600:])
    check("markers: the redundant marker and deprecated list tests ran",
          "test_public_markers_are_not_redundant PASSED" in out.stdout
          and "test_deprecated_public_list PASSED" in out.stdout, out.stdout[-1500:])

    legacy = _app_copy(tmp, "fixed", "legacy_list")
    out = _pytest(legacy)
    check("markers: a repository set up before markers keeps its PUBLIC_ROUTES list: it passes, with a deprecation "
          "warning naming the routes", out.returncode == 0 and "PUBLIC_ROUTES in eg_security_config.py is deprecated"
          in out.stdout and "GET /health" in out.stdout, out.stdout[-1500:])
    with open(legacy / CFG_REL, "a", encoding="utf-8", newline="\n") as handle:
        handle.write("\nDEPRECATED_PUBLIC_LIST_FAILS = True\n")
    out = _pytest(legacy)
    check("markers: with DEPRECATED_PUBLIC_LIST_FAILS set, the same list fails T2 (test_deprecated_public_list)",
          _failed_by_tests(out) and "test_deprecated_public_list FAILED" in out.stdout, out.stdout[-1500:])

    def one(case):
        label, edits, needles = case
        copy = _marked_copy(tmp, "mk_" + re.sub(r"\W+", "_", label))
        for rel, old, new in edits:
            mutate(copy / rel, old, new)
        return label, needles, _pytest(copy)

    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for label, needles, out in pool.map(one, BUGBACKS_MARKERS):
            check(f"markers bug-back caught: {label}", _failed_by_tests(out), out.stdout[-1500:] + out.stderr[-600:])
            for needle in needles:
                check(f"markers bug-back {label}: names '{needle}'", needle in out.stdout, out.stdout[-2500:])

    empty = _marked_copy(tmp, "mk_empty_reason_helper")
    mutate(empty / APP, 'public_route("issues the token, so it cannot require one")', 'public_route("")')
    out = _pytest(empty)
    check("markers: the helper refuses an empty reason when the app is imported (T2 cannot pass)",
          out.returncode != 0 and "public_route needs the reason" in out.stdout + out.stderr,
          out.stdout[-1200:] + out.stderr[-600:])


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

HELPER_TARGET = """from fastapi import FastAPI

app = FastAPI()


@app.get("/items")
def items(name: str, db):
    # ruleid: repo-sql-to-query-helper
    return read_multiple_records(f"SELECT * FROM items WHERE name = '{name}'", ())


@app.get("/method")
async def by_method(name: str, repo):
    # ruleid: repo-sql-to-query-helper
    return await repo.read_multiple_records(query="SELECT * FROM items WHERE name = '%s'" % name)


@app.get("/bound")
def bound(name: str):
    # ok: repo-sql-to-query-helper
    return read_multiple_records("SELECT * FROM items WHERE name = %s", (name,))


@app.get("/other")
def other(name: str):
    # ok: repo-sql-to-query-helper
    return log_line(f"SELECT * FROM items WHERE name = '{name}'")


@app.get("/count")
def count(limit: int):
    # ok: repo-sql-to-query-helper
    return read_multiple_records(f"SELECT * FROM items LIMIT {limit}", ())
"""


def _helper_rule(tmp: Path, yaml, rules: list) -> None:
    """awbp/sql_helper_rule.py writes the repository's own rule: the shipped ERROR rule's sources, propagators and
    sanitizers, the declared helpers as sinks (G-002-05)."""
    repo = tmp / "helper-repo"
    repo.mkdir()
    out = run([PY, "-B", str(HELPER_RULE), "--root", str(repo), "--helper", "read_multiple_records"])
    target = repo / ".earned-green" / "semgrep-sql-helpers.yml"
    check("sql_helper_rule writes .earned-green/semgrep-sql-helpers.yml", out.returncode == 0 and target.is_file(),
          out.stdout + out.stderr)
    if not target.is_file():
        return
    made = yaml.safe_load(target.read_text(encoding="utf-8"))["rules"]
    shipped = next(r for r in rules if r["id"] == "eg-sql-built-from-strings")
    rule = made[0] if made else {}
    check("the helper rule is one ERROR taint rule named repo-sql-to-query-helper",
          len(made) == 1 and rule.get("id") == "repo-sql-to-query-helper" and rule.get("severity") == "ERROR"
          and rule.get("mode") == "taint" and rule.get("metadata", {}).get("cwe") == "CWE-89", rule.get("id"))
    check("the helper rule copies the shipped rule's sources, propagators, sanitizers and options unchanged",
          all(rule.get(k) == shipped.get(k) for k in ("pattern-sources", "pattern-propagators", "pattern-sanitizers",
                                                         "options", "languages")))
    sink_text = json.dumps(rule.get("pattern-sinks"))
    check("the helper rule's only sinks are the declared helper (call and method, first argument or query keyword)",
          "^(read_multiple_records)$" in sink_text and "$H($Q, ...)" in sink_text and "$O.$H($Q, ...)" in sink_text
          and "^(query|sql|statement)$" in sink_text and "execute" not in sink_text, sink_text[:400])
    check("the helper rule names the source rule's hash and how to regenerate it",
          "sha256 of that rule's text" in target.read_text(encoding="utf-8")
          and "--helper read_multiple_records" in target.read_text(encoding="utf-8"))
    out = run([PY, "-B", str(HELPER_RULE), "--root", str(repo), "--helper", "read_multiple_records", "--helper", "run_sql"])
    check("several helpers go into one sink regex", "^(read_multiple_records|run_sql)$" in target.read_text(encoding="utf-8"))
    for bad in (["--helper", "read(x)"], ["--helper", "a|b"], [], ["--helper", "ok", "--keyword", "q)"],
                ["--helper", "ok", "--out", "rules/semgrep-x.yml"], ["--helper", "ok", "--out", ".earned-green/ci/x.yml"]):
        before = target.read_bytes()
        out = run([PY, "-B", str(HELPER_RULE), "--root", str(repo), *bad])
        check(f"sql_helper_rule refuses {bad} (exit 2) and writes nothing", out.returncode == 2
              and target.read_bytes() == before, out.stdout + out.stderr)
    drifted = tmp / "drifted-semgrep.yml"
    drifted.write_text((TEMPLATES / "sast/eg-semgrep.yml").read_text(encoding="utf-8").replace(
        "  - id: eg-sql-built-from-strings\n", "  - id: renamed-rule\n"), encoding="utf-8")
    out = run([PY, "-B", str(HELPER_RULE), "--root", str(repo), "--helper", "x", "--source", str(drifted), "--print"])
    check("sql_helper_rule fails loudly (exit 2) when the shipped rule it copies from is gone",
          out.returncode == 2 and "no rule eg-sql-built-from-strings" in out.stderr, out.stderr)
    if shutil.which("semgrep"):
        folder = tmp / "helper-semgrep-test"
        folder.mkdir()
        shutil.copyfile(target, folder / "semgrep-sql-helpers.yml")
        (folder / "semgrep-sql-helpers.py").write_text(HELPER_TARGET, encoding="utf-8")
        out = run(["semgrep", "--test", "--metrics", "off", str(folder)], timeout=600)
        check("semgrep --test passes the generated helper rule (ERROR at the helper, quiet when bound, elsewhere or "
              "an int)", out.returncode == 0, out.stdout[-2000:] + out.stderr[-500:])
    else:
        SKIPS.append("semgrep not installed: the generated helper rule (sql_helper_rule.py) is checked for shape only; "
                     "its matching is unverified until semgrep --test runs on it")


def test_sast(tmp: Path) -> None:
    try:
        import yaml
    except ImportError:
        SKIPS.append("PyYAML missing: rule files not checked")
        return
    rules_text = (TEMPLATES / "sast/eg-semgrep.yml").read_text(encoding="utf-8")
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
    target = (TEMPLATES / "sast/eg-semgrep.py").read_text(encoding="utf-8")
    annotated = re.findall(r"#\s*(ruleid|ok):\s*([\w-]+)", target)
    named = {rid for _, rid in annotated}
    check("every annotation names a real rule", named <= set(ids), named - set(ids))
    for rid in ids:
        check(f"rule {rid} has a ruleid test case", ("ruleid", rid) in annotated)
    bandit = yaml.safe_load((TEMPLATES / "sast/bandit.yml").read_text(encoding="utf-8"))
    check("bandit.yml parses with exclude_dirs and skips", isinstance(bandit.get("exclude_dirs"), list)
          and all(re.fullmatch(r"B\d{3}", s) for s in bandit.get("skips", [])), bandit)

    _helper_rule(tmp, yaml, rules)

    if shutil.which("semgrep"):
        out = run(["semgrep", "--test", "--metrics", "off", str(TEMPLATES / "sast")], timeout=600)
        check("semgrep --test passes the Earned Green rule annotations", out.returncode == 0, out.stdout[-2000:] + out.stderr[-500:])
    else:
        SKIPS.append("semgrep not installed: Earned Green rule matching unverified (run semgrep --test in awbp/templates/sast)")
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

    # cwe: the gate counts findings of one weakness (CWE) on the same lines once (owner ruling 2026-10-12), so a
    # fixture that means several weaknesses on one line gives each its own CWE.
    def sem(line, sev="ERROR", rule="eg-yaml-unsafe-load", cwe="CWE-502: x"):
        return {"check_id": rule, "path": "app/svc.py", "start": {"line": line}, "end": {"line": line},
                "extra": {"severity": sev, "message": "m", "metadata": {"cwe": [cwe]}}}

    def ban(line, sev="HIGH", conf="HIGH", cwe=20):
        return {"filename": "./app/svc.py", "line_number": line, "line_range": [line], "issue_severity": sev,
                "issue_confidence": conf, "test_id": "B506", "issue_text": "t", "issue_cwe": {"id": cwe}}

    def gate(sem_rows, ban_rows, base_ref=base):
        (tmp / "s.json").write_text(json.dumps({"results": sem_rows, "errors": []}), encoding="utf-8")
        (tmp / "b.json").write_text(json.dumps({"results": ban_rows, "errors": []}), encoding="utf-8")
        return run([PY, "-B", str(GATE), "--base", base_ref, "--semgrep", str(tmp / "s.json"),
                    "--bandit", str(tmp / "b.json")], cwd=repo)

    nullable = sem(5)
    nullable["extra"]["metadata"] = None
    out = gate([nullable], [])
    check("G-002-08 reviewer: null optional metadata preserves a valid finding", out.returncode == 0 and "existing high" in out.stdout, out.stdout)
    for why, extra in (("list severity", {"severity": []}), ("wrong metadata", {"severity": "ERROR", "metadata": []}),
                       ("wrong CWE", {"severity": "ERROR", "metadata": {"cwe": [1]}})):
        malformed = sem(5)
        malformed["extra"] = extra
        out = gate([malformed], [])
        check(f"G-002-08 reviewer: {why} fails with a diagnostic", out.returncode == 1 and "UNVERIFIED" in out.stdout and "Traceback" not in out.stderr, out.stdout + out.stderr)
    out = gate([sem(5)], [ban(5)])
    check("gate passes the fixed change: high findings only on untouched lines", out.returncode == 0, out.stdout)
    check("gate reports untouched high findings as existing", out.stdout.count("existing high") == 2, out.stdout)
    # F-139b: a finding below high on an untouched line is listed too (GlobexFrontend printed "17 finding(s),
    # 0 blocking, 0 reported only" and named none of the 17).
    out = gate([sem(5, "WARNING")], [ban(5, "LOW", "HIGH")])
    check("F-139b: existing findings below high are each listed as a NOTE line",
          out.returncode == 0 and out.stdout.count("NOTE existing below high app/svc.py:5") == 2, out.stdout)
    check("F-139b: the summary counts every finding it listed",
          "2 finding(s), 0 blocking (new high or bare suppression), 2 reported only" in out.stdout, out.stdout)
    out = gate([sem(5, "WARNING", rule=f"r{i}", cwe=f"CWE-{1000 + i}") for i in range(57)], [])
    check("F-139b: a long list is capped at 50 NOTE lines with a count of the rest",
          out.returncode == 0 and out.stdout.count("NOTE existing below high") == 50
          and "NOTE and 7 more finding(s) below blocking" in out.stdout
          and "57 finding(s), 0 blocking (new high or bare suppression), 57 reported only" in out.stdout, out.stdout)
    # The original inputs of the three checks above (several findings of one CWE on one line), kept as checks of the
    # merge rule (owner ruling 2026-10-12): one weakness on one line is one finding, high if any is.
    out = gate([sem(5, "WARNING", rule=f"r{i}") for i in range(57)], [])
    check("merge: 57 rules, one CWE, one line are one NOTE naming every rule",
          out.returncode == 0 and out.stdout.count("NOTE existing below high app/svc.py:5") == 1
          and all(f"semgrep r{i}" in out.stdout for i in range(57))
          and "57 finding(s), 0 blocking" in out.stdout, out.stdout)
    out = gate([sem(5, "WARNING"), sem(5)], [])
    check("merge: a medium and a high of one CWE on one line are one existing high",
          out.stdout.count("NOTE existing high") == 1 and "existing below high" not in out.stdout, out.stdout)
    out = gate([sem(5, "WARNING", cwe="CWE-1"), sem(5)], [])
    check("F-139b: existing high comes before existing below high",
          out.stdout.find("NOTE existing high") < out.stdout.find("NOTE existing below high"), out.stdout)

    app.write_text(app.read_text(encoding="utf-8") + "\n\ndef planted(stream):\n    return yaml.load(stream)\n",
                   encoding="utf-8", newline="\n")
    git(repo, "commit", "-q", "-am", "planted")
    out = gate([sem(5), sem(13)], [])
    check("bug-back: a new high Semgrep finding blocks", out.returncode == 1 and "BLOCK app/svc.py:13 [semgrep" in out.stdout, out.stdout)
    out = gate([], [ban(13)])
    check("bug-back: a new high Bandit finding blocks", out.returncode == 1 and "BLOCK app/svc.py:13 [bandit B506 CWE-20]" in out.stdout,
          out.stdout)
    out = gate([sem(13, "WARNING")], [ban(13, "HIGH", "LOW"), ban(13, "MEDIUM", "HIGH")])
    check("merge: two Bandit findings of one CWE on one new line are one new medium, not blocking",
          out.returncode == 0 and out.stdout.count("new medium app/svc.py:13 [bandit B506") == 1, out.stdout)
    out = gate([sem(13, "WARNING")], [ban(13, "HIGH", "LOW"), ban(13, "MEDIUM", "HIGH", cwe=21)])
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

    # A file Semgrep did not finish was not checked: it is reported as unverified, never counted as clean.
    (tmp / "s.json").write_text(json.dumps({"results": [], "errors": [
        {"type": ["Timeout", "rule"], "path": "app/svc.py", "rule_id": "eg-sql-built-from-strings"}]}),
        encoding="utf-8")
    (tmp / "b.json").write_text(json.dumps({"results": [], "errors": []}), encoding="utf-8")
    out = run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / "s.json"),
               "--bandit", str(tmp / "b.json")], cwd=repo)
    touched = "app/svc.py" in git(repo, "diff", "--name-only", base, "HEAD")
    check("a Semgrep timeout is reported as an unverified file, red when the change touches it, never a clean one",
          out.returncode == (1 if touched else 0) and "UNVERIFIED app/svc.py [Timeout]" in out.stdout
          and "1 file(s) unverified" in out.stdout, out.stdout)
    wf = (TEMPLATES / "ci" / "eg-required.yml").read_text(encoding="utf-8")
    check("CI gives Semgrep a per file timeout of 30 seconds", "--timeout 30" in wf)
    # F-139b: setup writes T3 for Node projects too (112964c), so the SAST notice must not say Python only.
    check("F-139b: the SAST notices name Python and Node projects, not Python repositories only",
          "Python repositories" not in wf and wf.count("Python and Node projects") == 3, wf.count("Python and Node projects"))
    # F-145: a line whose last word is env, printenv or set -x reads as an environment dump to the InitechProposalAgent
    # protected test (KPA-0688); a comment in this workflow tripped it. Same shape as that rule.
    dump = re.compile(r"(?:^|[\s;|&])(?:printenv|env|set -x)\s*(?:$|[;|&])", re.M)
    hits = [wf[:m.start()].count("\n") + 1 for m in dump.finditer(wf)]
    check("F-145: no line of eg-required.yml reads as an environment dump", not hits, hits)
    # G-002-08: configuration failures have spans, not a top level path.
    reports = [
        ("invalid rule", {"results": [], "errors": [
            {"type": "InvalidRuleSchemaError", "code": 4, "level": "error",
             "spans": [{"file": "fictional-rule.yml"}]},
            {"type": "SemgrepError", "code": 7, "level": "error"}]}),
        ("global scanner error", {"results": [], "errors": [{"type": "SemgrepError", "code": 2}]}),
        ("missing result arrays", {}),
        ("malformed errors", {"results": [], "errors": "broken"}),
        ("malformed error entry", {"results": [], "errors": [None]}),
        ("missing result fields", {"results": [{}], "errors": []}),
        ("missing result severity", {"results": [{"check_id": "fictional.rule", "path": "app.py",
             "start": {"line": 1}, "end": {"line": 1}, "extra": {}}], "errors": []}),
        ("unknown result severity", {"results": [{"check_id": "fictional.rule", "path": "app.py",
             "start": {"line": 1}, "end": {"line": 1}, "extra": {"severity": "UNKNOWN"}}], "errors": []}),
        ("invalid result line", {"results": [{"check_id": "fictional.rule", "path": "app.py",
             "start": {"line": True}, "end": {"line": 1}, "extra": {"severity": "ERROR"}}], "errors": []}),
        ("reversed result range", {"results": [{"check_id": "fictional.rule", "path": "app.py",
             "start": {"line": 2}, "end": {"line": 1}, "extra": {"severity": "ERROR"}}], "errors": []}),
    ]
    for name, report in reports:
        (tmp / "s.json").write_text(json.dumps(report), encoding="utf-8")
        out = run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / "s.json")], cwd=repo)
        check(f"G-002-08: {name} fails the gate", out.returncode != 0, out.stdout + out.stderr)
    (tmp / "s.json").write_text(json.dumps({"results": [], "errors": []}), encoding="utf-8")
    out = run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / "s.json"),
               "--semgrep-exit", "7"], cwd=repo)
    check("G-002-08: a failed scanner with a report and no errors fails the gate",
          out.returncode != 0 and "scanner exit" in out.stdout, out.stdout + out.stderr)
    (tmp / "s.json").write_text(json.dumps({"results": [], "errors": [
        {"type": ["Timeout", "rule"], "path": "app/svc.py"}]}), encoding="utf-8")
    out = run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / "s.json"),
               "--semgrep-exit", "3"], cwd=repo)
    check("G-002-08: a completed report of per file errors remains visibly unverified",
          out.returncode == (1 if touched else 0) and "UNVERIFIED app/svc.py" in out.stdout, out.stdout + out.stderr)
    check("G-002-08: CI forwards the scanner exit to the gate",
          "--semgrep-exit" in wf and "semgrep_code=$?" in wf and
          "--quiet || [ -s semgrep.json ]" not in wf)


    # The gate installed into a repository is itself an added file: its own source must not block.
    ci = repo / ".earned-green" / "ci"
    ci.mkdir(parents=True, exist_ok=True)
    (ci / "sast_gate.py").write_text(GATE.read_text(encoding="utf-8"), encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "install the gate")
    out = gate([], [])
    check("the installed gate does not flag its own source", out.returncode == 0 and "[suppression]" not in out.stdout,
          out.stdout)


# Release 0.7.8: only the change is judged. The dependency audit, Semgrep's targets and red on base's NOT CHECKED are
# run here as the workflow runs them (the step scripts themselves), with stand ins for pip-audit, uv, npm and Semgrep
# that answer from a fixture of advisories per package and version, so no registry or advisory database is asked.
SHIM = r'''
import json, os, sys
from pathlib import Path
tool, args = sys.argv[1], sys.argv[2:]
here = Path(os.environ["EG_SHIM_DIR"])
with open(here / "calls.log", "a", encoding="utf-8") as log:
    log.write(json.dumps({"tool": tool, "cwd": Path.cwd().name, "args": args}) + "\n")
fixture = json.loads((here / "advisories.json").read_text(encoding="utf-8"))


def value(flag):
    return args[args.index(flag) + 1] if flag in args else None


def requirements(path, seen):
    """Pins of a requirements file and of every file it includes with -r, as pip-audit 2.10.1 reads them when it
    resolves (checked with the real tool: nested -r and -r ../shared/x.txt are followed)."""
    path = Path(path).resolve()
    if path in seen:
        return []
    seen.add(path)
    text = path.read_text(encoding="utf-8")
    if "eg-shim: fail" in text:
        print("ERROR: could not resolve the requirements", file=sys.stderr)
        sys.exit(1)
    pins = []
    for line in text.splitlines():
        line = line.split("#")[0].strip()
        if line.startswith(("-r ", "--requirement ")) and "--no-deps" not in args:
            pins += requirements(path.parent / line.split(None, 1)[1], seen)
        elif "==" in line and not line.startswith("-"):
            pins.append(line.split(";")[0].strip())
    return pins


if tool == "pip-audit":
    files = [args[i + 1] for i, a in enumerate(args) if a == "-r"]
    pins, seen = [], set()
    for name in files:
        pins += requirements(name, seen)
    if not files:
        pins = (here / "environment.txt").read_text(encoding="utf-8").split()
    deps, found = [], False
    for pin in pins:
        name, version = pin.split("==")
        vulns = fixture.get("pypi", {}).get(f"{name.strip()}=={version.strip()}", [])
        found = found or bool(vulns)
        deps.append({"name": name.strip(), "version": version.strip(), "vulns": vulns})
    Path(value("--output")).write_text(json.dumps({"dependencies": deps, "fixes": []}), encoding="utf-8")
    sys.exit(1 if found else 0)
if tool == "uv":
    lock = Path("uv.lock").read_text(encoding="utf-8")
    if "--locked" in args:
        # As uv 0.12.22 does (checked with the real tool): a pyproject.toml dependency missing from uv.lock is a
        # stale lock, refused with exit 1 and no export written. --frozen exports the stale lock silently.
        import re
        project = Path("pyproject.toml").read_text(encoding="utf-8") if Path("pyproject.toml").exists() else ""
        listed = re.search(r"dependencies\s*=\s*\[(.*?)\]", project, re.S)
        wanted = re.findall(r"[\"']([A-Za-z0-9._-]+)", listed.group(1)) if listed else []
        locked = {line.split("==")[0].strip() for line in lock.splitlines() if "==" in line}
        if any(name not in locked for name in wanted):
            print("error: The lockfile at `uv.lock` needs to be updated, but `--locked` was provided.\n\n"
                  "hint: To update the lockfile, run `uv lock`.", file=sys.stderr)
            sys.exit(1)
    Path(value("-o")).write_text("# exported by the uv stand in\n" + lock, encoding="utf-8")
    sys.exit(0)
if tool == "npm":
    lock = Path("package-lock.json").read_text(encoding="utf-8")
    if "eg-shim-fail" in lock:
        print(json.dumps({"error": {"code": "EAUDITNOLOCK", "summary": "the stand in was told to fail"}}))
        sys.exit(1)
    vulns = {}
    for key, entry in json.loads(lock).get("packages", {}).items():
        name = key.rsplit("node_modules/", 1)[-1]
        for adv in fixture.get("npm", {}).get(f"{name}@{entry.get('version')}", []):
            row = vulns.setdefault(name, {"name": name, "severity": adv["severity"], "via": []})
            row["via"].append(dict(adv, name=name, range=f"<={entry.get('version')}"))
            parent = vulns.setdefault("parent-of-" + name, {"name": "parent-of-" + name, "severity": adv["severity"],
                                                            "via": []})
            parent["via"].append(name)          # a transitive entry: a package name, not an advisory
    print(json.dumps({"auditReportVersion": 2, "vulnerabilities": vulns, "metadata": {}}))
    sys.exit(1 if vulns else 0)
sys.exit(f"unknown stand in {tool}")
'''

GHSA_B, GHSA_A, GHSA_Y, GHSA_Z, GHSA_X = ("GHSA-2345-6789-cfgh", "GHSA-jmpq-rvwx-2345", "GHSA-6789-cfgh-jmpq",
                                          "GHSA-rvwx-2345-6789", "GHSA-cfgh-jmpq-rvwx")
ADVISORIES = {
    "pypi": {
        "a==1.0": [{"id": "PYSEC-2026-1", "aliases": [GHSA_A], "fix_versions": ["1.2"]}],
        "a==1.1": [{"id": GHSA_A, "aliases": ["PYSEC-2026-1"], "fix_versions": ["1.2"]}],
        "b==2.0": [{"id": GHSA_B, "aliases": [], "fix_versions": ["2.1"]}],
        "c==2.0": [{"id": "PYSEC-2026-3", "aliases": [], "fix_versions": ["2.1"]}],
        "e==1.0": [{"id": "PYSEC-2026-5", "aliases": [], "fix_versions": []}],
        **{f"p{i}==1.0": [{"id": f"PYSEC-2026-1{i:02d}", "aliases": [], "fix_versions": []}] for i in range(60)},
    },
    "npm": {
        "x@1.0.0": [{"source": 1001, "url": f"https://github.com/advisories/{GHSA_X}", "severity": "high", "title": "x"}],
        "x@1.1.0": [{"source": 1001, "url": f"https://github.com/advisories/{GHSA_X}", "severity": "high", "title": "x"}],
        "y@1.0.0": [{"source": 1002, "url": f"https://github.com/advisories/{GHSA_Y}", "severity": "critical",
                     "title": "y"}],
        "z@1.0.0": [{"source": 1003, "url": f"https://github.com/advisories/{GHSA_Z}", "severity": "moderate",
                     "title": "z"}],
    },
}


def _lock(*pins: str) -> str:
    packages = {"": {"name": "app"}}
    for pin in pins:
        name, version = pin.split("@")
        packages[f"node_modules/{name}"] = {"version": version}
    return json.dumps({"name": "app", "lockfileVersion": 3, "packages": packages})


def _script(tmp: Path, name: str, text: str) -> str:
    """The step's script as a file, as the runner runs it (the audit step is longer than a Windows command line)."""
    path = tmp / f"step-{name}.sh"
    path.write_text(text, encoding="utf-8", newline="\n")
    return str(path)


def _shims(tmp: Path, bash: str) -> tuple[Path, str]:
    shim = tmp / "shims"
    shim.mkdir(parents=True)
    (shim / "shim.py").write_text(SHIM, encoding="utf-8")
    (shim / "advisories.json").write_text(json.dumps(ADVISORIES), encoding="utf-8")
    (shim / "environment.txt").write_text("e==1.0\n", encoding="utf-8")
    py_posix = run([bash, "-c", 'cygpath -u "$1" 2>/dev/null || printf %s "$1"', "_", PY]).stdout.strip() \
        if os.name == "nt" else PY
    shim_posix = run([bash, "-c", 'cygpath -u "$1" 2>/dev/null || printf %s "$1"', "_", str(shim / "shim.py")]).stdout \
        .strip() if os.name == "nt" else str(shim / "shim.py")
    for tool in ("pip-audit", "uv", "npm"):
        (shim / tool).write_text(f'#!/bin/sh\nexec "{py_posix}" "{shim_posix}" {tool} "$@"\n', encoding="utf-8",
                                 newline="\n")
        os.chmod(shim / tool, 0o755)
        (shim / f"{tool}.cmd").write_text(f'@"{PY}" "{shim / "shim.py"}" {tool} %*\r\n', encoding="utf-8", newline="")
    # python -m pip install ... is skipped; everything else is the real interpreter (the step's inline script).
    (shim / "python").write_text(f'#!/bin/sh\nif [ "$1" = "-m" ]; then exit 0; fi\nexec "{py_posix}" "$@"\n',
                                 encoding="utf-8", newline="\n")
    os.chmod(shim / "python", 0o755)
    path = str(shim) + os.pathsep + os.environ.get("PATH", "")
    if os.name == "nt":
        path = run([bash, "-c", 'printf %s "$(cygpath -u "$1"):$PATH"', "_", str(shim)]).stdout
    return shim, path


def _calls(shim: Path, tool: str) -> list[dict]:
    log = shim / "calls.log"
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    return [row for row in rows if row["tool"] == tool]


def _dep_repo(tmp: Path, name: str, base: dict[str, str], head: dict[str, str | None]) -> tuple[Path, str]:
    repo = new_repo(tmp, name)
    for rel, text in base.items():
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base_sha = git(repo, "rev-parse", "HEAD")
    for rel, text in head.items():
        if text is None:
            (repo / rel).unlink()
        else:
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "--allow-empty", "-m", "change")
    return repo, base_sha


def _outputs(path: Path) -> dict[str, str]:
    if not path.exists():
        return {}
    return dict(line.split("=", 1) for line in path.read_text(encoding="utf-8").splitlines() if "=" in line)


def _attribution(tmp: Path, deps, rows) -> None:
    """Who answers for an advisory (owner rule 6 Nov 2026). An advisory fails only when the change adds the package,
    moves its version or changes which manifest reaches it. Anything else on the base is existing work: named in the
    notice and in deps.json, never dropped. Each shape is a real finding (classification 9, 10, 11)."""
    setup0 = "from setuptools import setup\nsetup()\n"
    workflow = ".github/workflows/eg-ci.yml"

    # Finding 9, FabrikamAirflow 1c72b9d5: pins copied from requirements/common.txt into the CI install line.
    line = "with:\n  install-command: pip install pytest==9.1.1 e==1.0\n"
    repo, base = _dep_repo(tmp, "f9", {"setup.py": setup0, "requirements/common.txt": "e==1.0\n",
                                       workflow: "with:\n  x: 1\n"}, {workflow: line})
    done, outs = deps(repo, base, cmd="pip install pytest==9.1.1 e==1.0")
    found = rows()
    check("F9: a pin copied onto the CI install line, the same at the base in a manifest: passes, stays visible",
          done.returncode == 0 and "::error::" not in done.stdout
          and "already in the base: e 1.0: PYSEC-2026-5 (pinned the same at the base in requirements/common.txt)"
          in done.stdout and outs.get("note", "").startswith("dependency audit (diff): PASS"),
          (done.returncode, done.stdout[-800:], outs))
    check("F9: it is in the structured output with everything the open list needs",
          [(r["package"], r["version"], r["id"], r["ecosystem"]) for r in found.get("existing", [])]
          == [("e", "1.0", "PYSEC-2026-5", "Python")] and "new" not in found, found)
    # Finding 9's second package: a range, not a pin, the same in the manifest and on the line.
    repo, base = _dep_repo(tmp, "f9b", {"setup.py": setup0, "requirements/common.txt": "e<2.0\n",
                                        workflow: "with:\n  x: 1\n"},
                           {workflow: 'with:\n  install-command: pip install pytest==9.1.1 "e<2.0"\n'})
    done, _ = deps(repo, base, cmd='pip install pytest==9.1.1 "e<2.0"')
    check("F9b: the same range in a manifest at the base and on the new install line passes", done.returncode == 0
          and "already in the base: e 1.0" in done.stdout, (done.returncode, done.stdout[-700:]))
    repo, base = _dep_repo(tmp, "f9c", {"setup.py": setup0, "requirements/common.txt": "e<1.0\n",
                                        workflow: "with:\n  x: 1\n"},
                           {workflow: 'with:\n  install-command: pip install pytest==9.1.1 "e<2.0"\n'})
    done, _ = deps(repo, base, cmd='pip install pytest==9.1.1 "e<2.0"')
    check("F9c: another range than the base's on the install line is a change: fails", done.returncode == 1
          and "new in this change: e 1.0" in done.stdout, (done.returncode, done.stdout[-700:]))
    # An install line only reordered: nothing was added, whatever the diff's added lines say.
    repo, base = _dep_repo(tmp, "f9d", {"setup.py": setup0, workflow: "with:\n  a: pip install f==1\n  b: e==1.0\n"},
                           {workflow: "with:\n  b: e==1.0\n  a: pip install f==1\n"})
    done, _ = deps(repo, base)
    check("F9d: a line moved inside an install input adds nothing: not a failure", done.returncode == 0
          and "new in this change" not in done.stdout, (done.returncode, done.stdout[-700:]))

    repo, base = _dep_repo(tmp, "f9e", {"setup.py": setup0, "deps/common.txt": "e==1.0\nf==1\n"},
                           {"deps/common.txt": "f==1\ne==1.0\n"})
    done, _ = deps(repo, base, cmd="pip install -r deps/common.txt")
    check("F9e: a line moved in an input with no manifest name adds nothing: never new, whether it is new stays open",
          done.returncode == 0 and "new in this change" not in done.stdout and "NOT CHECKED" in done.stdout,
          (done.returncode, done.stdout[-700:]))

    # Finding 10, FabrikamPortal e5aadc60: the change touches no dependency, the project is in src/, pins on the base.
    repo, base = _dep_repo(tmp, "f10", {"package.json": "{}\n", "src/requirements.txt": "a==1.0\nb==2.0\n", "src/app.py": "x = 1\n"},
                           {"src/app.py": "x = 2\n"})
    done, outs = deps(repo, base, wd="src")
    found = rows()
    check("F10: same version at the base: not the author's, each one named in the notice",
          done.returncode == 0 and "::error::" not in done.stdout and "2 advisory(ies) already in the base" in done.stdout
          and "already in the base: a 1.0: PYSEC-2026-1" in done.stdout and f"already in the base: b 2.0: {GHSA_B}" in done.stdout,
          (done.returncode, done.stdout[-800:]))
    check("F10: and in the structured output, with the fix version", len(found.get("existing", [])) == 2
          and {r["fix"] for r in found["existing"]} == {"1.2", "2.1"} and {"new", "not-checked"}.isdisjoint(found), found)

    # Finding 11, GlobexFrontend c01f3b4c: npm, the lock unchanged.
    repo, base = _dep_repo(tmp, "f11", {"package.json": "{}\n", "package-lock.json": _lock("x@1.0.0"), "a.js": "1\n"},
                           {"a.js": "2\n"})
    done, outs = deps(repo, base, py=False, node=True)
    found = rows()
    check("F11: Node, the lock unchanged: passes, named, the real version from the lock and npm's range both kept",
          done.returncode == 0 and "already in the base: x 1.0.0" in done.stdout and len(found.get("existing", [])) == 1
          and found["existing"][0]["version"] == "1.0.0" and found["existing"][0]["range"] == "<=1.0.0", (done.stdout[-600:], found))

    # A version the change moves, in npm: same advisory, other version.
    repo, base = _dep_repo(tmp, "n2", {"package.json": "{}\n", "package-lock.json": _lock("x@1.0.0")},
                           {"package-lock.json": _lock("x@1.1.0")})
    done, _ = deps(repo, base, py=False, node=True)
    check("N2: Node: a version the change moved with the advisory still on it fails", done.returncode == 1
          and "new in this change: x 1.1.0" in done.stdout and "version moved from 1.0.0" in done.stdout,
          (done.returncode, done.stdout[-700:]))
    # A new package.
    repo, base = _dep_repo(tmp, "n3", {"requirements.txt": "a==1.0\n"}, {"requirements.txt": "a==1.0\nb==2.0\n"})
    done, _ = deps(repo, base)
    found = rows()
    check("N3: a new package fails and only that one is new", done.returncode == 1
          and [r["package"] for r in found.get("new", [])] == ["b"] and [r["package"] for r in found.get("existing", [])] == ["a"],
          found)

    # A manifest that starts to reach the package at the same version: the pin moved from dev to production.
    repo, base = _dep_repo(tmp, "m1", {"requirements.txt": "d==1.0\n", "requirements-dev.txt": "b==2.0\n"},
                           {"requirements.txt": "d==1.0\nb==2.0\n", "requirements-dev.txt": "d==1.0\n"})
    done, _ = deps(repo, base)
    check("M1: the same version, but a manifest that did not reach it now does: fails, naming the manifest",
          done.returncode == 1 and "now also reached from requirements.txt" in done.stdout, (done.returncode, done.stdout[-700:]))
    repo, base = _dep_repo(tmp, "m2", {"requirements-a.txt": "b==2.0\n"}, {"requirements-a.txt": None, "requirements-b.txt": "b==2.0\n"})
    done, _ = deps(repo, base)
    check("M2: a renamed manifest is the same manifest: existing work", done.returncode == 0
          and "already in the base: b 2.0" in done.stdout, (done.returncode, done.stdout[-700:]))
    repo, base = _dep_repo(tmp, "m3", {"requirements.txt": "d==1.0\nb==2.0\n", "requirements-dev.txt": "b==2.0\n"},
                           {"requirements-dev.txt": "d==1.0\n"})
    done, _ = deps(repo, base)
    check("M3: a manifest that stops reaching it changes nothing for the rest: existing work", done.returncode == 0
          and "already in the base: b 2.0" in done.stdout, (done.returncode, done.stdout[-700:]))
    repo, base = _dep_repo(tmp, "m4", {"requirements.txt": "b==2.0\n"}, {"constraints.txt": "b==2.0\n"})
    done, _ = deps(repo, base)
    check("M4: a constraints file installs nothing, so it does not change reach", done.returncode == 0
          and "already in the base: b 2.0" in done.stdout, (done.returncode, done.stdout[-700:]))
    # Never dropped: more rows than the log lists.
    pins = "".join(f"p{i}==1.0\n" for i in range(60))
    repo, base = _dep_repo(tmp, "c1", {"requirements.txt": pins, "app.py": "x = 1\n"}, {"app.py": "x = 2\n"})
    done, _ = deps(repo, base)
    check("C1: past the log's cap every advisory is still in the structured output", done.returncode == 0
          and "and 10 more" in done.stdout and len(rows().get("existing", [])) == 60, (done.stdout[-300:]))

    report = tmp / "runner-temp" / "eg-findings" / "deps.json"
    check("deps.json names its schema", json.loads(report.read_text(encoding="utf-8"))["schema_version"] == 1)


def test_setup(tmp: Path) -> None:
    """R1. Earned Green could not load: finding notes 2, 6, 30, 47 and 68 had the token set and refused (the checkout
    failed with HAS_EG_TOKEN true), others had none. Either way five checks failed for one cause and no author caused
    it. Now each is NOT CHECKED, one SETUP line says why, and the job stays red: a repository that lost its gates must
    not look green. An empty earned-green-repository is the repository's choice and passes."""
    try:
        import yaml
    except ImportError:
        SKIPS.append("PyYAML missing: the SETUP Verdict not run")
        return
    bash = _bash()
    if not bash:
        SKIPS.append("bash not found: the SETUP Verdict not run")
        return
    reusable = yaml.safe_load((TEMPLATES / "ci/eg-required.yml").read_text(encoding="utf-8"))
    steps = reusable["jobs"]["eg-required"]["steps"]
    by_id = {s.get("id"): s for s in steps}
    verdict = next(s for s in steps if s.get("name") == "Verdict")
    names = ("INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "DEPS", "SAST", "MIGRATIONS", "EGSECRETS", "INTEGRITY",
             "REDBASE", "CLIENTIDS", "DEPNAMES")
    eg = {"egsecrets": "EGSECRETS", "integrity": "INTEGRITY", "redbase": "REDBASE", "clientids": "CLIENTIDS",
          "depnames": "DEPNAMES"}
    env = {**ENV, **{f"R_{n}": "success" for n in names}}
    work = tmp / "setup-work"
    work.mkdir()
    git(work, "init", "-q")
    venv = verdict.get("env", {})
    check("S0: the Verdict reads every Earned Green check's status, the repository input and the checkout's outcome",
          all(venv.get(f"S_{n}") == f"${{{{ steps.{sid}.outputs.status }}}}" for sid, n in eg.items())
          and venv.get("EG_REPO") == "${{ inputs.earned-green-repository }}"
          and venv.get("R_EGCHECKOUT") == "${{ steps.egcheckout.outcome }}", venv)

    def run_steps(repo_input: str) -> dict[str, str]:
        result = {}
        for sid, name in eg.items():
            out_file = tmp / f"setup-{sid}-{bool(repo_input)}.txt"
            done = run([bash, *GH, "-c", by_id[sid]["run"]], cwd=work, env={
                **ENV, "EG_REPO": repo_input, "EG_BASE": "abc", "EG_LABELS": "", "EG_TITLE": "t", "WD": ".", "CMD": "exit 9",
                "EG_CLIENT_MODE": "", "GITHUB_OUTPUT": str(out_file)})
            check(f"S1 {sid}: with .eg absent the step exits 0 and adds no error annotation (repository {repo_input!r})",
                  done.returncode == 0 and "::error" not in done.stdout, (done.returncode, done.stdout[-300:]))
            result[f"S_{name}"] = _outputs(out_file).get("status", "")
        return result

    lost = run_steps("org/EarnedGreen")
    check("S1: repository set and not loaded: every Earned Green step reports status setup",
          set(lost.values()) == {"setup"} and len(lost) == 5, lost)
    # Token refused, the Initech shape: the secret is set, the checkout failed.
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, **lost, "EG_REPO": "org/EarnedGreen", "HAS_EG_TOKEN": "true",
                                                      "R_EGCHECKOUT": "failure"})
    check("S2: token set but refused: one SETUP line saying so, the job stays red",
          done.returncode == 1 and done.stdout.count("SETUP: FAILED") == 1 and "the token was refused" in done.stdout,
          (done.returncode, done.stdout[-700:]))
    check("S2: one error, not five, and it says no finding in the change",
          done.stdout.count("::error::") == 1 and "This is no finding in the change" in done.stdout, done.stdout[-700:])
    check("S2: the five checks read NOT CHECKED, none as a failure",
          all(f"{n}: NOT CHECKED" in done.stdout for n in eg.values())
          and not any(f"{n}: failure" in done.stdout for n in eg.values()), done.stdout[-700:])
    # Token absent.
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, **lost, "EG_REPO": "org/EarnedGreen", "HAS_EG_TOKEN": "false",
                                                      "R_EGCHECKOUT": "skipped"})
    check("S3: no token: SETUP names the secret", done.returncode == 1 and "ORG_GITHUB_READ_TOKEN is not set" in done.stdout
          and done.stdout.count("::error::") == 1, done.stdout[-600:])
    # The checkout worked and the scripts are not there: a wrong ref or repository.
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, **lost, "EG_REPO": "org/EarnedGreen", "HAS_EG_TOKEN": "true",
                                                      "R_EGCHECKOUT": "success"})
    check("S4: checked out but no scripts: SETUP says to check the ref", done.returncode == 1
          and "check earned-green-ref" in done.stdout, done.stdout[-600:])
    # A real failure of the author is kept beside SETUP, never folded into it.
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, **lost, "EG_REPO": "org/EarnedGreen", "HAS_EG_TOKEN": "true",
                                                      "R_EGCHECKOUT": "failure", "R_TESTS": "failure"})
    check("S5: a failing test next to SETUP stays a failure of its own", done.returncode == 1
          and "::error::eg-required: TESTS is failure" in done.stdout and "SETUP: FAILED" in done.stdout, done.stdout[-600:])
    # Not configured: the repository's choice.
    chosen = run_steps("")
    check("S6: repository not configured: the steps say nothing is lost", set(chosen.values()) == {""}, chosen)
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, **chosen, "EG_REPO": "", "HAS_EG_TOKEN": "false",
                                                      "R_EGCHECKOUT": "skipped"})
    check("S6: repository not configured: the Verdict passes, shows SKIPPED with the reason, and no SETUP line",
          done.returncode == 0 and "SETUP" not in done.stdout and all(
              f"{n}: SKIPPED (earned-green-repository is not set)" in done.stdout for n in eg.values()),
          (done.returncode, done.stdout[-600:]))
    # A scanner that could not start is SETUP too, and never hides a real result.
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, "R_SAST": "failure", "S_SAST": "setup", "N_SAST": "SAST: a scanner failed",
                                                      "HAS_EG_TOKEN": "true", "R_EGCHECKOUT": "success", "EG_REPO": "org/EarnedGreen"})
    check("S7: a failed scan: SAST NOT CHECKED, one SETUP line, red, and no claim about Earned Green",
          done.returncode == 1 and "SAST: NOT CHECKED (SAST: a scanner failed)" in done.stdout and "SAST: failure" not in done.stdout
          and "SETUP: FAILED (a check could not start; not run: SAST)" in done.stdout and "could not load" not in done.stdout,
          (done.returncode, done.stdout[-600:]))
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, "R_SAST": "failure", "S_SAST": "not-checked"})
    check("S8: only status setup takes a failed step out of the failures", done.returncode == 1
          and "::error::eg-required: SAST is failure" in done.stdout, done.stdout[-500:])
    done = run([bash, *GH, "-c", verdict["run"]], env=env)
    check("S9: nothing lost: no SETUP line, and the Verdict passes", done.returncode == 0 and "SETUP" not in done.stdout,
          (done.returncode, done.stdout[-500:]))


def test_diff_scoped(tmp: Path) -> None:
    try:
        import yaml
    except ImportError:
        SKIPS.append("PyYAML missing: the 0.7.8 diff scoped steps not run")
        return
    bash = _bash()
    if not bash:
        SKIPS.append("bash not found: the 0.7.8 diff scoped steps not run")
        return
    reusable = yaml.safe_load((TEMPLATES / "ci/eg-required.yml").read_text(encoding="utf-8"))
    steps = reusable["jobs"]["eg-required"]["steps"]
    by_id = {s.get("id"): s for s in steps}
    verdict = next(s for s in steps if s.get("name") == "Verdict")
    shim, path = _shims(tmp, bash)
    runner_temp = tmp / "runner-temp"
    runner_temp.mkdir()

    def deps(repo: Path, base: str, py: bool = True, node: bool = False, wd: str = ".", tag: str = "",
             cmd: str = "", caller: str = "fabrikam-org/app/.github/workflows/eg-ci.yml@refs/pull/1/merge"
             ) -> tuple:
        (shim / "calls.log").unlink(missing_ok=True)
        out_file = tmp / f"gh-output-{tag or repo.name}.txt"
        out_file.unlink(missing_ok=True)
        done = run([bash, *GH, _script(tmp, "deps", by_id["deps"]["run"])], cwd=repo, env={
            **ENV, "BASE": base, "PY": "true" if py else "false", "NODE": "true" if node else "false", "WD": wd,
            "CMD": cmd, "CALLER": caller, "PATH": path, "EG_SHIM_DIR": str(shim), "GITHUB_OUTPUT": str(out_file),
            "RUNNER_TEMP": str(runner_temp)}, timeout=300)
        return done, _outputs(out_file)

    def rows() -> dict[str, list[dict]]:
        """eg-findings/deps.json of the last run, by state."""
        data = json.loads((runner_temp / "eg-findings" / "deps.json").read_text(encoding="utf-8"))
        found: dict[str, list[dict]] = {}
        for row in data["rows"]:
            found.setdefault(row["state"], []).append(row)
        return found

    check("D0: the dependency audit step reads the base commit", by_id["deps"].get("env", {}).get("BASE")
          == "${{ steps.ctx.outputs.base }}", by_id["deps"].get("env"))
    check("D0: and the install command and the caller workflow, whose files are the installed environment's inputs",
          by_id["deps"].get("env", {}).get("CMD") == "${{ inputs.install-command }}"
          and by_id["deps"].get("env", {}).get("CALLER") == "${{ github.workflow_ref }}", by_id["deps"].get("env"))
    # D1. The change adds a package with an advisory: it fails on that one; the base's advisory is a notice.
    repo, base = _dep_repo(tmp, "d1", {"requirements.txt": "a==1.0\n"}, {"requirements.txt": "a==1.0\nb==2.0\n"})
    done, outs = deps(repo, base)
    check("D1: a package the change adds with a known advisory fails the audit, naming it", done.returncode == 1
          and f"::error::Dependency audit (Python): new in this change: b 2.0: {GHSA_B}" in done.stdout,
          (done.returncode, done.stdout[-900:], done.stderr[-400:]))
    check("D1: the advisory already in the base is a notice with its count, not a failure",
          "::notice::Dependency audit (Python): 1 advisory(ies) already in the base" in done.stdout
          and "already in the base: a 1.0: PYSEC-2026-1" in done.stdout and "new in this change: a " not in done.stdout,
          done.stdout[-900:])
    check("D1: the summary line goes to the Verdict as the note", outs.get("note", "").startswith(
        "dependency audit (diff): FAIL: Python 1 new, 1 already in the base") and "status" not in outs, outs)
    check("D1: the base and the head are both audited (a dependency file changed)",
          len(_calls(shim, "pip-audit")) == 2, _calls(shim, "pip-audit"))
    # D2. An upgrade into a known vulnerability fails.
    repo, base = _dep_repo(tmp, "d2", {"requirements.txt": "c==1.0\n"}, {"requirements.txt": "c==2.0\n"})
    done, _ = deps(repo, base)
    check("D2: a package the change upgrades into a known advisory fails", done.returncode == 1
          and "new in this change: c 2.0: PYSEC-2026-3" in done.stdout, (done.returncode, done.stdout[-600:]))
    # D3. A dependency change with no new advisory passes; the old one stays visible.
    repo, base = _dep_repo(tmp, "d3", {"requirements.txt": "a==1.0\n"}, {"requirements.txt": "a==1.0\nd==1.0\n"})
    done, outs = deps(repo, base)
    check("D3: a dependency change that adds no advisory passes; the base's advisory is counted",
          done.returncode == 0 and "1 advisory(ies) already in the base" in done.stdout and "::error::" not in done.stdout
          and outs.get("note", "").startswith("dependency audit (diff): PASS"), (done.returncode, done.stdout[-600:]))
    # D4. Only a code file changed: the base is still audited (which files feed the requirements is open, so the
    # head's result never stands in for the base's) and every advisory is already in the base.
    repo, base = _dep_repo(tmp, "d4", {"requirements.txt": "a==1.0\nb==2.0\n", "app.py": "x = 1\n"},
                           {"app.py": "x = 2\n"})
    done, _ = deps(repo, base)
    check("D4: only a code file changed: the old advisories pass with a notice", done.returncode == 0
          and "2 advisory(ies) already in the base" in done.stdout and "the base was audited too" in done.stdout,
          (done.returncode, done.stdout[-600:]))
    check("D4: and the base is audited too (pip-audit twice, never the head's result reused)",
          len(_calls(shim, "pip-audit")) == 2 and "no dependency file changed" not in done.stdout,
          _calls(shim, "pip-audit"))
    d4_repo = repo
    # A1, A1b, A1c, A4 (review R-078-01): a package added through a file the requirements include. No list of file
    # names decides whether the base is audited, so each one fails as the added package it is.
    for case, base_files, head_files, wd in (
            ("A1 -r common.txt", {"requirements.txt": "-r common.txt\n", "common.txt": "a==1.0\n"},
             {"common.txt": "a==1.0\nb==2.0\n"}, "."),
            ("A1b -r dev-requirements.txt", {"requirements.txt": "a==1.0\n-r dev-requirements.txt\n",
                                             "dev-requirements.txt": "d==1.0\n"},
             {"dev-requirements.txt": "d==1.0\nb==2.0\n"}, "."),
            ("A1c -r requirements/common.txt", {"requirements.txt": "-r requirements/common.txt\n",
                                                "requirements/common.txt": "a==1.0\n"},
             {"requirements/common.txt": "a==1.0\nb==2.0\n"}, "."),
            ("A4 -r ../shared/reqs.txt outside working-directory", {
                "package.json": "{}\n", "backend/requirements.txt": "-r ../shared/reqs.txt\n",
                "shared/reqs.txt": "a==1.0\n"}, {"shared/reqs.txt": "a==1.0\nb==2.0\n"}, "backend")):
        repo, base = _dep_repo(tmp, case.split()[0].lower(), base_files, head_files)
        done, outs = deps(repo, base, wd=wd)
        check(f"{case}: a package added in an included file fails as new, never 'already in the base'",
              done.returncode == 1 and f"::error::Dependency audit (Python): new in this change: b 2.0: {GHSA_B}"
              in done.stdout and "already in the base: b " not in done.stdout and len(_calls(shim, "pip-audit")) == 2
              and outs.get("note", "").startswith("dependency audit (diff): FAIL"),
              (done.returncode, done.stdout[-700:], _calls(shim, "pip-audit")))
    # D5. No base commit (first push): report only.
    done, outs = deps(d4_repo, "", tag="d5")
    check("D5: no base commit: report only, every advisory listed, passes", done.returncode == 0
          and "report only" in done.stdout and f"advisory: b 2.0: {GHSA_B}" in done.stdout
          and outs.get("note", "").startswith("dependency audit (diff): PASS") and "status" not in outs,
          (done.returncode, done.stdout[-600:], outs))
    # D6. The base cannot be audited: NOT CHECKED, a warning, never a pass.
    repo, base = _dep_repo(tmp, "d6", {"requirements.txt": "a==1.0\n# eg-shim: fail\n"},
                           {"requirements.txt": "a==1.0\nb==2.0\n"})
    done, outs = deps(repo, base)
    check("D6: a base that cannot be audited is NOT CHECKED: the step passes with a warning and status not-checked",
          done.returncode == 0 and "::warning::Dependency audit (Python): NOT CHECKED" in done.stdout
          and outs.get("status") == "not-checked" and "NOT CHECKED" in outs.get("note", ""),
          (done.returncode, done.stdout[-600:], outs))
    # D7. The head cannot be audited: the step fails, as before.
    repo, base = _dep_repo(tmp, "d7", {"requirements.txt": "a==1.0\n"}, {"requirements.txt": "a==1.0\n# eg-shim: fail\n"})
    done, outs = deps(repo, base)
    check("D7: a head that cannot be audited fails the step, as SETUP: the tool did not run, so the change is not judged",
          done.returncode == 1 and "::error::Dependency audit (Python) could not run" in done.stdout
          and outs.get("status") == "setup" and outs.get("note", "").startswith("dependency audit (diff): SETUP"),
          (done.returncode, done.stdout[-600:], outs))
    # D8. The change moved the version and the advisory stands (here under its alias): the change touched that
    # package, so it answers for it (owner rule 6 Nov 2026). This was "already in the base" before.
    repo, base = _dep_repo(tmp, "d8", {"requirements.txt": "a==1.0\n"}, {"requirements.txt": "a==1.1\n"})
    done, _ = deps(repo, base)
    check("D8: a version the change moved, the same advisory under its alias: fails, saying what moved",
          done.returncode == 1 and f"new in this change: a 1.1: {GHSA_A}, fix 1.2 (version moved from 1.0)" in done.stdout
          and rows()["new"][0]["where"] == "version moved from 1.0", (done.returncode, done.stdout[-600:]))
    # D9. uv.lock: exported, unpinned lines named, audited without installing (--no-deps --disable-pip).
    repo, base = _dep_repo(tmp, "d9", {"pyproject.toml": "[project]\nname = 'k'\n", "uv.lock": "a==1.0\n"},
                           {"uv.lock": "a==1.0\nb==2.0\nprivate-meter @ git+https://example.invalid/meter\n"})
    done, _ = deps(repo, base)
    audits = _calls(shim, "pip-audit")
    check("D9: a uv.lock project is exported and the package the change adds fails", done.returncode == 1
          and f"new in this change: b 2.0: {GHSA_B}" in done.stdout and "uv.lock" in done.stdout,
          (done.returncode, done.stdout[-600:]))
    check("D9: the export is audited without installing, on both sides",
          len(audits) == 2 and all("--no-deps" in c["args"] and "--disable-pip" in c["args"] for c in audits)
          and len(_calls(shim, "uv")) == 2, audits)
    check("D9: a locked requirement without a version pin is named as not audited",
          "1 locked requirement(s) without a version pin" in done.stdout and "private-meter" in done.stdout,
          done.stdout[-600:])
    uv_calls = _calls(shim, "uv")
    check("D9: the head's lock is exported with --locked (a stale lock is refused), the base's as recorded (--frozen)",
          len(uv_calls) == 2 and "--locked" in uv_calls[0]["args"] and "--frozen" not in uv_calls[0]["args"]
          and "--frozen" in uv_calls[1]["args"], uv_calls)
    # U1 (review R-078-02): a dependency added to pyproject.toml without running uv lock. The stale lock is refused
    # and the step fails with uv's reason; --frozen would have exported the old lock and passed.
    repo, base = _dep_repo(tmp, "u1", {"pyproject.toml": "[project]\nname = 'k'\ndependencies = ['a']\n",
                                       "uv.lock": "a==1.0\n"},
                           {"pyproject.toml": "[project]\nname = 'k'\ndependencies = ['a', 'b']\n"})
    done, outs = deps(repo, base)
    check("U1: a dependency added to pyproject.toml without relocking fails: uv export failed, uv's reason shown",
          done.returncode == 1 and "::error::Dependency audit (Python) could not run: uv export failed" in done.stdout
          and "needs to be updated" in done.stdout and "uv lock" in done.stdout
          and outs.get("note", "").startswith("dependency audit (diff): FAIL"),
          (done.returncode, done.stdout[-700:], done.stderr[-400:]))
    # D10. A project audited in its installed environment (the stand in's environment holds e 1.0, PYSEC-2026-5).
    setup0 = "from setuptools import setup\nsetup()\n"
    repo, base = _dep_repo(tmp, "d10", {"setup.py": setup0, "app.py": "x = 1\n"}, {"app.py": "x = 2\n"})
    done, outs = deps(repo, base)
    check("D10: installed environment, none of the install's inputs changed: one audit, the inputs it followed are "
          "named, the advisory is in the base, pass", done.returncode == 0 and "environment" in done.stdout
          and "already in the base: e 1.0" in done.stdout and "no install input changed" in done.stdout
          and "setup.py" in done.stdout and len(_calls(shim, "pip-audit")) == 1 and "status" not in outs,
          (done.returncode, done.stdout[-600:]))
    # A2 (review R-078-03): the change names a vulnerable package in an input of the install: it fails.
    repo, base = _dep_repo(tmp, "a2", {"setup.py": setup0},
                           {"setup.py": "from setuptools import setup\nsetup(install_requires=['e==1.0'])\n"})
    done, outs = deps(repo, base)
    check("A2: installed environment: a package named on an added line of an install input fails as new",
          done.returncode == 1 and "::error::Dependency audit (Python): new in this change: e 1.0: PYSEC-2026-5"
          in done.stdout and "setup.py" in done.stdout and "status" not in outs, (done.returncode, done.stdout[-700:]))
    # A2b: the inputs are followed from the install command through -r, to any depth.
    cmd = "python -m pip install -r requirements/dev.txt pytest==9.1.1"
    repo, base = _dep_repo(tmp, "a2b", {"pyproject.toml": "[project]\nname = 'k'\n",
                                        "requirements/dev.txt": "-r common.txt\n", "requirements/common.txt": "f==1\n"},
                           {"requirements/common.txt": "f==1\ne==1.0\n"})
    done, _ = deps(repo, base, cmd=cmd)
    check("A2b: installed environment: a package added in a file the install command includes through -r fails",
          done.returncode == 1 and "new in this change: e 1.0: PYSEC-2026-5" in done.stdout
          and "requirements/common.txt" in done.stdout, (done.returncode, done.stdout[-700:]))
    # A2c: the install command lives in the caller workflow (eg-ci.yml): a package added there is an input too.
    repo, base = _dep_repo(tmp, "a2c", {"setup.py": setup0, ".github/workflows/eg-ci.yml": "with:\n  x: 1\n"},
                           {".github/workflows/eg-ci.yml": "with:\n  x: 1\n  install-command: pip install e==1.0\n"})
    done, _ = deps(repo, base, cmd="pip install e==1.0")
    check("A2c: installed environment: a package added to the install command in eg-ci.yml fails",
          done.returncode == 1 and "new in this change: e 1.0: PYSEC-2026-5" in done.stdout
          and ".github/workflows/eg-ci.yml" in done.stdout, (done.returncode, done.stdout[-700:]))
    # N1 (0.7.9, FabrikamAirflow #316): the pull request that adds eg-ci.yml. The caller workflow is new, so every
    # package on its install line would read as new; there is no comparable base: report only, never a failure.
    repo, base = _dep_repo(tmp, "n1", {"setup.py": setup0},
                           {".github/workflows/eg-ci.yml": "with:\n  install-command: pip install e==1.0\n"})
    done, outs = deps(repo, base, cmd="pip install e==1.0")
    check("N1: installed environment, the caller workflow new in the change: report only, a notice listing the "
          "advisories, the step passes and is not NOT CHECKED",
          done.returncode == 0 and "::notice::Dependency audit (Python): report only, no comparable base: the caller "
          "workflow .github/workflows/eg-ci.yml is new in this change" in done.stdout
          and "  advisory: e 1.0: PYSEC-2026-5" in done.stdout and "::error::" not in done.stdout
          and outs.get("status") is None and "dependency audit (diff): PASS: Python report only, 1 in the head"
          in outs.get("note", ""), (done.returncode, outs, done.stdout[-900:]))
    # N1b: the same caller already on the base (a later pull request) is judged as before: A2c above fails it.
    # A2d: an input changed but names no advisory's package (it may come in transitively): NOT CHECKED, never a pass.
    repo, base = _dep_repo(tmp, "a2d", {"setup.py": setup0},
                           {"setup.py": "from setuptools import setup\nsetup(install_requires=['f'])\n"})
    done, outs = deps(repo, base)
    check("A2d: installed environment, an input changed, the advisory's package not named: NOT CHECKED with the "
          "reason, never a pass", done.returncode == 0 and outs.get("status") == "not-checked"
          and "::warning::Dependency audit (Python): NOT CHECKED" in done.stdout and "e 1.0" in done.stdout
          and "cannot be rebuilt" in done.stdout and "setup.py" in done.stdout, (done.returncode, done.stdout[-700:]))
    # A2e: an install command that names no file in the repository: its inputs are unknown, so NOT CHECKED.
    repo, base = _dep_repo(tmp, "a2e", {"setup.py": setup0, "app.py": "x = 1\n"}, {"app.py": "x = 2\n"})
    done, outs = deps(repo, base, cmd="make install")
    check("A2e: installed environment, an install command that names no tracked file: NOT CHECKED, never a pass",
          done.returncode == 0 and outs.get("status") == "not-checked" and "names no file" in done.stdout,
          (done.returncode, done.stdout[-700:]))
    # D11. Node: a new high or critical advisory fails, a new lower one warns, an old one is a notice.
    repo, base = _dep_repo(tmp, "d11", {"package.json": "{}\n", "package-lock.json": _lock("x@1.0.0")},
                           {"package-lock.json": _lock("x@1.0.0", "y@1.0.0", "z@1.0.0")})
    done, outs = deps(repo, base, py=False, node=True)
    check("D11: Node: the critical advisory the change adds fails", done.returncode == 1
          and f"::error::Dependency audit (Node): new in this change: y 1.0.0: {GHSA_Y}" in done.stdout,
          (done.returncode, done.stdout[-900:]))
    check("D11: Node: the moderate one the change adds warns", f"below high: z 1.0.0: {GHSA_Z}" in done.stdout
          and "::error::Dependency audit (Node): new in this change: z" not in done.stdout, done.stdout[-900:])
    check("D11: Node: the base's high advisory is a notice, and a transitive entry is not an advisory",
          "1 advisory(ies) already in the base" in done.stdout and "parent-of" not in done.stdout, done.stdout[-900:])
    repo, base = _dep_repo(tmp, "d12", {"package.json": "{}\n", "package-lock.json": _lock("x@1.0.0")},
                           {"package-lock.json": _lock("x@1.0.0", "z@1.0.0")})
    done, _ = deps(repo, base, py=False, node=True)
    check("D12: Node: only a new moderate advisory passes with its warning", done.returncode == 0
          and "below high: z" in done.stdout, (done.returncode, done.stdout[-600:]))
    repo, base = _dep_repo(tmp, "d13", {"package.json": "{}\n", "package-lock.json": _lock("x@1.0.0")},
                           {"package-lock.json": _lock("x@1.0.0").replace('"app"', '"eg-shim-fail"', 1)})
    done, _ = deps(repo, base, py=False, node=True)
    check("D13: Node: a head npm audit that fails fails the step", done.returncode == 1
          and "could not run" in done.stdout, (done.returncode, done.stdout[-600:]))
    # D14. Monorepo: both sides are audited in the project folder.
    repo, base = _dep_repo(tmp, "d14", {"package.json": "{}\n", "backend/requirements.txt": "a==1.0\n"},
                           {"backend/requirements.txt": "a==1.0\nb==2.0\n"})
    done, _ = deps(repo, base, wd="backend")
    audits = _calls(shim, "pip-audit")
    check("D14: working-directory backend: both audits run in backend/ on its requirements", done.returncode == 1
          and len(audits) == 2 and all(c["cwd"] == "backend" and c["args"][-2:] == ["-r", "requirements.txt"]
                                       for c in audits), (done.returncode, audits, done.stdout[-400:]))
    # D15. pip-audit lists a package once per requirement file that names it: one advisory is one line.
    repo, base = _dep_repo(tmp, "d15", {"requirements.txt": "a==1.0\n", "requirements-dev.txt": "d==1.0\n"},
                           {"requirements.txt": "a==1.0\nb==2.0\n", "requirements-dev.txt": "d==1.0\nb==2.0\n"})
    done, outs = deps(repo, base)
    check("D15: the same advisory of the same package and version is reported once", done.returncode == 1
          and done.stdout.count("new in this change: b 2.0") == 1
          and outs.get("note", "").startswith("dependency audit (diff): FAIL: Python 1 new, 1 already"),
          (done.returncode, done.stdout[-600:], outs))
    _attribution(tmp, deps, rows)

    # SAST: Semgrep gets only the files the change touches; the whole tree without a base.
    sg = tmp / "sg-shims"
    sg.mkdir()
    py_posix = run([bash, "-c", 'cygpath -u "$1" 2>/dev/null || printf %s "$1"', "_", PY]).stdout.strip() \
        if os.name == "nt" else PY
    (sg / "python").write_text(f'#!/bin/sh\nif [ "$1" = "-m" ]; then exit 0; fi\nexec "{py_posix}" "$@"\n',
                               encoding="utf-8", newline="\n")
    (sg / "semgrep").write_text('#!/bin/sh\nfor a in "$@"; do printf "%s\\n" "$a"; done > semgrep-args.txt\n'
                                "printf '%s\\n' '{\"results\": [], \"errors\": []}' > semgrep.json\n",
                                encoding="utf-8", newline="\n")
    for name in ("python", "semgrep"):
        os.chmod(sg / name, 0o755)
    sg_path = str(sg) + os.pathsep + os.environ.get("PATH", "")
    if os.name == "nt":
        sg_path = run([bash, "-c", 'printf %s "$(cygpath -u "$1"):$PATH"', "_", str(sg)]).stdout
    t3 = {".earned-green/ci/eg-semgrep.yml": "rules: []\n", ".earned-green/ci/bandit.yml": "{}\n",
          ".earned-green/ci/sast_gate.py": GATE.read_text(encoding="utf-8")}
    repo, base = _dep_repo(tmp, "s1", {**t3, "a.py": "x = 1\n", "b.py": "y = 1\n", "c.py": "z = 1\n"},
                           {"a.py": "x = 2\n", "b.py": None, "new dir/d e.py": "w = 1\n",
                            ".earned-green/semgrep-local.yml": "rules: []\n"})

    def sast(repo: Path, base: str) -> tuple[subprocess.CompletedProcess, list[str]]:
        args_file = repo / "semgrep-args.txt"
        args_file.unlink(missing_ok=True)
        done = run([bash, *GH, "-c", by_id["sast"]["run"]], cwd=repo,
                   env={**ENV, "BASE": base, "PACKS": "p/python", "PY": "false", "WD": ".", "PATH": sg_path})
        return done, (args_file.read_text(encoding="utf-8").splitlines() if args_file.exists() else [])

    done, args = sast(repo, base)
    targets = args[args.index("--") + 1:] if "--" in args else None
    check("S1: with a base, Semgrep scans only the files the change touches (added, modified; a deleted file and "
          ".earned-green left out; a name with a space intact)", done.returncode == 0
          and sorted(targets or []) == ["a.py", "new dir/d e.py"], (done.returncode, args, done.stdout[-400:]))
    check("S1: the configs are passed as before", "--config" in args and ".earned-green/ci/eg-semgrep.yml" in args
          and ".earned-green/semgrep-local.yml" in args and "Semgrep scans 2 file(s) the change touches" in done.stdout,
          (args, done.stdout[-300:]))
    done, args = sast(repo, "")
    check("S2: without a base, Semgrep scans the whole tree (no target list)", done.returncode == 0 and args
          and "--" not in args and "Semgrep scans the whole tree" in done.stdout, (done.returncode, args))
    repo, base = _dep_repo(tmp, "s3", {**t3, "a.py": "x = 1\n", "b.py": "y = 1\n"}, {"b.py": None})
    done, args = sast(repo, base)
    report = json.loads((repo / "semgrep.json").read_text(encoding="utf-8")) if (repo / "semgrep.json").exists() else {}
    check("S3: a change that touches no file to scan runs no Semgrep, writes an empty report and the gate passes",
          done.returncode == 0 and args == [] and report.get("results") == [] and report.get("errors") == []
          and "0 file(s) the change touches" in done.stdout and "sast gate:" in done.stdout,
          (done.returncode, args, done.stdout[-400:], done.stderr[-300:]))

    # Red on base: exit 3 is NOT CHECKED, a warning; the other exit codes keep their meaning.
    red = tmp / "rob"
    red.mkdir()
    (red / ".eg" / "awbp").mkdir(parents=True)
    (red / ".eg" / "awbp" / "red_on_base.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    for code, line, want_exit, want_status in (
            (3, "red on base: NOT CHECKED  head HEAD against merge base abc", 0, "not-checked"),
            (1, "red on base: FAIL  head HEAD against merge base abc", 1, None),
            (2, "red on base: could not check", 2, None),
            (0, "red on base: PASS  head HEAD against merge base abc", 0, None)):
        out_file = tmp / f"rob-output-{code}.txt"
        done = run([bash, *GH, "-c", by_id["redbase"]["run"]], cwd=red, env={
            **ENV, "CMD": f"echo '{line}'; exit {code}", "EG_REPO": "org/EarnedGreen", "EG_BASE": "abc",
            "EG_LABELS": "", "EG_TITLE": "t", "WD": ".", "GITHUB_OUTPUT": str(out_file)})
        outs = _outputs(out_file)
        check(f"RB: red on base exit {code} gives step exit {want_exit}"
              f"{', status not-checked and a warning' if want_status else ', no status'}",
              done.returncode == want_exit and outs.get("status") == want_status and outs.get("note") == line
              and (("::warning::Red on base NOT CHECKED" in done.stdout) is bool(want_status)),
              (done.returncode, outs, done.stdout[-300:]))

    # Verdict: NOT CHECKED is a warning, not success and not failure.
    names = ("INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "DEPS", "SAST", "MIGRATIONS", "EGSECRETS", "INTEGRITY",
             "REDBASE", "CLIENTIDS", "DEPNAMES")
    env = {**ENV, **{f"R_{n}": "success" for n in names}}
    venv = verdict.get("env", {})
    check("V0: the Verdict reads the status and note of red on base and the dependency audit",
          venv.get("S_REDBASE") == "${{ steps.redbase.outputs.status }}"
          and venv.get("S_DEPS") == "${{ steps.deps.outputs.status }}"
          and venv.get("N_REDBASE") == "${{ steps.redbase.outputs.note }}"
          and venv.get("N_DEPS") == "${{ steps.deps.outputs.note }}", venv)
    note = "red on base: NOT CHECKED  head HEAD against merge base abc"
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, "S_REDBASE": "not-checked", "N_REDBASE": note})
    check("V1: red on base NOT CHECKED: the Verdict passes, shows NOT CHECKED with a warning, never success",
          done.returncode == 0 and f"REDBASE: NOT CHECKED ({note})" in done.stdout
          and "::warning::eg-required: REDBASE is NOT CHECKED" in done.stdout and "REDBASE: success" not in done.stdout
          and "1 check(s) NOT CHECKED" in done.stdout, (done.returncode, done.stdout[-600:]))
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, "S_DEPS": "not-checked", "N_DEPS": "dependency audit (diff): "
                                                  "NOT CHECKED: Python NOT CHECKED, 1 in the head"})
    check("V2: dependency audit NOT CHECKED: a warning, the Verdict passes", done.returncode == 0
          and "DEPS: NOT CHECKED (dependency audit (diff): NOT CHECKED" in done.stdout
          and "::warning::eg-required: DEPS is NOT CHECKED" in done.stdout, (done.returncode, done.stdout[-600:]))
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, "R_REDBASE": "failure", "S_REDBASE": "not-checked"})
    check("V3: a failed step stays a failure whatever its status says", done.returncode == 1
          and "REDBASE: failure" in done.stdout, (done.returncode, done.stdout[-400:]))
    done = run([bash, *GH, "-c", verdict["run"]], env={**env, "N_REDBASE": "red on base: PASS  head HEAD"})
    check("V4: without a status, a passing check shows success as before", done.returncode == 0
          and "REDBASE: success (red on base: PASS" in done.stdout and "NOT CHECKED" not in done.stdout,
          (done.returncode, done.stdout[-400:]))
    _bash_e_steps(tmp, bash, steps, verdict["run"], env)
    _stale_base(tmp, bash, steps)


def _stale_base(tmp: Path, bash: str, steps: list) -> None:
    """0.7.9 (InitechProposalAgent #1, FabrikamAirflow #316): GitHub keeps pull_request.base.sha at the commit the pull
    request was opened against, while the checked out merge commit holds everything the target branch gained since.
    Diffing against base.sha judged the target branch's own changes as the pull request's. The context step now
    gives the merge commit's first parent, and every diff based step reads that base (steps.ctx.outputs.base)."""
    by_id = {s.get("id"): s for s in steps}
    readers = {sid: var for sid, var in (("secrets", "BASE"), ("deps", "BASE"), ("sast", "BASE"),
                                         ("migrations", "BASE"), ("egsecrets", "EG_BASE"), ("integrity", "EG_BASE"),
                                         ("redbase", "EG_BASE"), ("clientids", "EG_BASE"), ("depnames", "EG_BASE"))}
    check("B0: every diff based step reads its base from the context step",
          all(by_id[sid].get("env", {}).get(var) == "${{ steps.ctx.outputs.base }}" for sid, var in readers.items()),
          {sid: by_id[sid].get("env", {}).get(var) for sid, var in readers.items()})
    check("B0: the context step is given the pull request's head sha",
          by_id["ctx"].get("env", {}).get("PR_HEAD") == "${{ github.event.pull_request.head.sha }}", by_id["ctx"].get("env"))
    key = "sk-" + "ant-" + "api03-" + "".join(chr(97 + (i * 7) % 26) if i % 3 else str(i % 10) for i in range(40))
    repo = new_repo(tmp, "stale-base")
    (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "opened against")
    opened = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "-b", "feature")
    (repo / "feature.py").write_text("y = 2\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "the pull request's change")
    pr_head = git(repo, "rev-parse", "HEAD")
    git(repo, "checkout", "-q", "main")
    # The target branch moves on after the pull request is opened, with a change of its own that would block.
    (repo / "master_change.py").write_text(f"API_KEY = '{key}'\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "the target branch moves on")
    moved = git(repo, "rev-parse", "HEAD")
    # The merge ref GitHub checks out: first parent the target branch, second the pull request's head.
    git(repo, "merge", "-q", "--no-ff", "-m", "Merge pull request", "feature")
    out_file = tmp / "stale-base-output.txt"

    def ctx(event: str, pr_base: str, head: str) -> tuple[int, str]:
        out_file.write_text("", encoding="utf-8")
        done = run([bash, *GH, "-c", by_id["ctx"]["run"]], cwd=repo, env={
            **ENV, "EVENT": event, "PR_BASE": pr_base, "PR_HEAD": head, "PUSH_BEFORE": "", "MG_BASE": "",
            "WD_IN": "", "GITHUB_OUTPUT": str(out_file)})
        return done.returncode, _outputs(out_file).get("base", "")

    code, base = ctx("pull_request", opened, pr_head)
    check("B1: a pull request whose base.sha is stale gets the merge commit's first parent as its base",
          code == 0 and base == moved, (code, base[:8], moved[:8], opened[:8]))
    changed = run(["git", "diff", "--name-only", base, "HEAD"], cwd=repo).stdout.split() if base else []
    check("B1: against that base only the pull request's own change is in the diff", changed == ["feature.py"], changed)
    code, other = ctx("pull_request", opened, "0" * 40)
    check("B2: a checkout that is not the merge of the pull request's head keeps pull_request.base.sha",
          code == 0 and other == opened, other[:8])
    code, push = ctx("push", "", "")
    check("B2: a push is unchanged (no pull request base)", code == 0 and push == "", push)
    # The Earned Green secret scan step, as CI runs it, with the base the context step gives and with the stale one.
    eg = repo / ".eg" / "awbp"
    eg.mkdir(parents=True)
    for name in ("secret_scan.py", "secret-patterns.json"):
        shutil.copy2(AWBP / name, eg / name)

    def scan(eg_base: str) -> subprocess.CompletedProcess:
        return run([bash, *GH, "-c", by_id["egsecrets"]["run"]], cwd=repo,
                   env={**ENV, "EG_REPO": "org/EarnedGreen", "EG_BASE": eg_base})

    done = scan(opened)
    check("B3: the stale base judged the target branch's key as the pull request's (the defect, reproduced)",
          done.returncode == 1 and "master_change.py" in done.stdout, (done.returncode, done.stdout[-400:]))
    done = scan(base)
    check("B3: with the context step's base the target branch's own change is not judged",
          done.returncode == 0 and "master_change.py" not in done.stdout, (done.returncode, done.stdout[-400:]))
    (repo / "feature.py").write_text(f"y = 2\nTOKEN = '{key}'\n", encoding="utf-8")
    git(repo, "add", "feature.py")
    git(repo, "commit", "-q", "--amend", "--no-edit")
    done = scan(base)
    check("B4: the pull request's own key still blocks against that base",
          done.returncode == 1 and "feature.py" in done.stdout, (done.returncode, done.stdout[-400:]))


def _bash_e_steps(tmp: Path, bash: str, steps: list, verdict: str, env: dict) -> None:
    """0.7.9: GitHub starts every bash step with -eo pipefail, so a step that reads a command's exit code from a
    pipeline must turn -e off around it, or the step ends at the pipeline with the raw code (FabrikamPortal PR 18,
    run 37949884890: red on base exit 3 became a step failure and the Verdict said REDBASE failure). Each step runs
    here as GitHub runs it, with a stand in command, and its outcome and outputs go into the Verdict the way the
    runner passes them (continue-on-error: outcome failure when the step exits non zero)."""
    by_id = {s.get("id"): s for s in steps}
    # Static: every step that pipes a command into tee and reads PIPESTATUS turns -e off before the pipeline.
    piped = [s.get("id") for s in steps if "PIPESTATUS" in (s.get("run") or "")]
    # 0.7.10: SAST, the Earned Green secret scan and test integrity tee their output for the inline results too.
    check("E0: the steps that read PIPESTATUS are SAST, the Earned Green secret scan, test integrity, red on base, "
          "client identifiers and dependency names",
          sorted(piped) == ["clientids", "depnames", "egsecrets", "integrity", "redbase", "sast"], piped)
    for sid in piped:
        lines = by_id[sid]["run"].splitlines()
        at = next((i for i, line in enumerate(lines) if "| tee" in line), -1)
        check(f"E0 {sid}: set +e comes right before the pipeline and PIPESTATUS is read right after it",
              at > 0 and lines[at - 1].strip() == "set +e" and lines[at + 1].strip().startswith("code=${PIPESTATUS[0]}"),
              lines[max(at - 1, 0):at + 2])
    work = tmp / "bash-e"
    (work / ".eg" / "awbp").mkdir(parents=True)
    for module in ("red_on_base.py", "client_identifiers.py", "dependency_names.py"):
        (work / ".eg" / "awbp" / module).write_text("raise SystemExit(0)\n", encoding="utf-8")
    cases = {
        "redbase": ("REDBASE", "red on base: {word}  head HEAD against merge base abc"),
        "clientids": ("CLIENTIDS", "client identifiers (diff): {word} (enforcement block)"),
        "depnames": ("DEPNAMES", "dependency names (diff): {word}"),
    }
    words = {0: "PASS", 1: "FAIL", 2: "could not check", 3: "NOT CHECKED"}
    for sid, (name, template) in cases.items():
        for code in (0, 1, 3, 2):
            line = template.format(word=words[code])
            out_file = tmp / f"bash-e-{sid}-{code}.txt"
            done = run([bash, *GH, "-c", by_id[sid]["run"]], cwd=work, env={
                **ENV, "CMD": f"echo '{line}'; exit {code}", "EG_REPO": "org/EarnedGreen", "EG_BASE": "abc",
                "EG_LABELS": "", "EG_TITLE": "t", "WD": ".", "EG_CLIENT_MODE": "block", "GITHUB_OUTPUT": str(out_file)})
            outs = _outputs(out_file)
            outcome = "success" if done.returncode == 0 else "failure"
            shown = run([bash, *GH, "-c", verdict], env={**env, f"R_{name}": outcome,
                                                         f"S_{name}": outs.get("status", ""),
                                                         f"N_{name}": outs.get("note", "")})
            if sid == "redbase" and code == 3:
                want = (0, f"{name}: NOT CHECKED ({line})", 0)
            elif code == 0 or (sid != "redbase" and code == 3):
                # Client identifiers and dependency names have no exit 3: theirs is any non zero exit, a failure.
                want = (0, f"{name}: success ({line})", 0) if code == 0 else (3, f"{name}: failure ({line})", 1)
            else:
                want = (code, f"{name}: failure ({line})", 1)
            check(f"E1 {sid}: stand in exit {code} under bash -eo pipefail gives step exit {want[0]}, its note "
                  f"recorded, and the Verdict shows {want[1].split(' (')[0]!r} and exits {want[2]}",
                  done.returncode == want[0] and outs.get("note") == line and want[1] in shown.stdout
                  and shown.returncode == want[2]
                  and (f"{name}: failure" not in shown.stdout if want[2] == 0 else True),
                  (done.returncode, outs, done.stdout[-300:], done.stderr[-300:], shown.stdout[-500:]))


# ------------------------------------------------------------------ 0.7.10: faster runs

SKIPPED_ON_DOCS = ("install", "tests", "types", "lint", "deps", "sast", "migrations")
ALWAYS_ON_DOCS = ("secrets", "egsecrets", "integrity", "redbase", "clientids", "depnames")
INLINE = "Inline results (annotations and SARIF)"
OLD_0_7_9_TESTS = '          if [ -n "$CMD" ]; then bash -c "$CMD"; exit 0; fi\n          cd "${WD:-.}"\n          ran=false\n          if [ "$PY" = true ] && { [ -d tests ] || [ -d test ]; }; then python -m pip install pytest >/dev/null; python -m pytest -q; ran=true; fi\n          if [ "$NODE" = true ] && node -e "process.exit(require(\'./package.json\').scripts?.test ? 0 : 1)"; then npm test; ran=true; fi\n          if [ "$ran" = false ]; then echo "::warning::No tests found to run; set test-command."; fi'
OUTPUT_KEYS = {"mode", "docs_only", "count", "file", "skip", "record", "capture", "skip_note", "full"}   # 0.7.12.1 adds skip to skip_note, 0.7.12.2 full


def _posix(path: Path) -> str:
    return path.as_posix()


def test_speed(tmp: Path) -> None:
    """0.7.10: dependency caches, the docs only fast path, test selection and inline results. Each is on by default
    with an input to turn it off, so a caller needs no edit; every step runs here as GitHub runs it. The docs only
    decision is the selector's NONE (one rule, both paths of a rename, R-0710-01 and 03); GITHUB_OUTPUT holds only
    fixed words (R-0710-02); a failing or empty selected run falls back to every test (R-0710-04); the scans use a
    fresh Earned Green checkout (R-0710-05)."""
    try:
        import yaml
    except ImportError:
        SKIPS.append("PyYAML missing: 0.7.10 steps not checked")
        return
    text = (TEMPLATES / "ci/eg-required.yml").read_text(encoding="utf-8")
    reusable = yaml.safe_load(text)
    caller = yaml.safe_load((TEMPLATES / "ci/eg-ci.yml").read_text(encoding="utf-8"))
    inputs = (reusable.get(True) or reusable.get("on"))["workflow_call"]["inputs"]
    steps = reusable["jobs"]["eg-required"]["steps"]
    by_id = {s.get("id"): s for s in steps if s.get("id")}
    by_name = {s.get("name"): s for s in steps}
    order = [s.get("id") or s.get("name") for s in steps]
    bash = _bash()

    # S1 inputs: all on by default (test-selection since 0.7.12.1, the CI cost release); the caller template passes
    # none of them.
    for name, default in (("dependency-cache", True), ("docs-only-fast-path", True), ("test-selection", True),
                          ("inline-results", True)):
        spec = inputs.get(name) or {}
        check(f"S1 input {name} is a boolean, {str(default).lower()} by default",
              spec.get("type") == "boolean" and spec.get("default") is default, spec)
        check(f"S1 the caller template does not set {name} (existing callers need no edit)",
              name not in (caller["jobs"]["eg"].get("with") or {}))
    job = reusable["jobs"]["eg-required"]
    check("S1 still the job named eg-required, a token that only reads (code and workflow artifacts), the job timeout input",
          "eg-required" in reusable["jobs"] and job.get("permissions") == {"contents": "read", "actions": "read"}
          and "inputs.timeout-minutes" in str(job.get("timeout-minutes")))

    # S2 dependency caches.
    restore, save = by_id.get("depcache", {}), by_name.get("Save dependency caches", {})
    check("S2 the cache restore and save steps use actions/cache restore and save at one pinned commit",
          re.fullmatch(r"actions/cache/restore@[0-9a-f]{40}", restore.get("uses", "")) is not None
          and save.get("uses", "x").split("@")[-1] == restore.get("uses", "y").split("@")[-1]
          and save.get("uses", "").startswith("actions/cache/save@"), (restore.get("uses"), save.get("uses")))
    check("S2 the uses lines carry the version in a comment",
          re.search(r"uses: actions/cache/restore@[0-9a-f]{40} # v\d", text) is not None
          and re.search(r"uses: actions/cache/save@[0-9a-f]{40} # v\d", text) is not None)
    check("S2 restore runs only when dependency-cache is on and the change is not docs only, and never fails the job",
          "inputs.dependency-cache" in restore.get("if", "") and "steps.select.outputs.skip != 'true'"
          in restore.get("if", "") and restore.get("continue-on-error") is True, restore.get("if"))
    key = (restore.get("with") or {}).get("key", "")
    for part in ("requirements*.txt", "pyproject.toml", "uv.lock", "package-lock.json", "yarn.lock", "pnpm-lock.yaml",
                 ".github/workflows/*.yml", "inputs.python-version", "inputs.node-version", "runner.os"):
        check(f"S2 the cache key covers {part}", part in key, key)
    check("S2 restore-keys fall back to the newest cache of the same Python and Node",
          (restore.get("with") or {}).get("restore-keys", "").strip() == key.split("${{ hashFiles")[0].strip())
    paths = (restore.get("with") or {}).get("path", "")
    check("S2 the cached folders are the download caches of pip (and the audit's), npm, yarn, pnpm and uv",
          all(p in paths for p in ("~/.cache/pip", "~/.cache/eg-pip-audit", "~/.npm", "~/.cache/yarn", "~/.cache/uv",
                                   "~/.local/share/pnpm/store")) and (save.get("with") or {}).get("path") == paths)
    check("S2 the save step runs even when a check failed, only after a restore that missed the exact key, with its key",
          "always()" in save.get("if", "") and "steps.depcache.outcome == 'success'" in save.get("if", "")
          and "cache-hit != 'true'" in save.get("if", "") and save.get("continue-on-error") is True
          and (save.get("with") or {}).get("key") == "${{ steps.depcache.outputs.cache-primary-key }}", save)
    check("S2 restore comes after the selection step and before the install, save after the last scanner",
          order.index("select") < order.index("depcache") < order.index("install") and order.index("migrations")
          < order.index("Save dependency caches") < order.index("egsecrets"), order)
    check("S2 the dependency audit keeps its pip-audit cache under ~/.cache on GitHub (saved with the others)",
          'Path.home() / ".cache" / "eg-pip-audit" if os.environ.get("GITHUB_ACTIONS") == "true"' in by_id["deps"]["run"])

    # S3 docs only: one rule, the selector's NONE, decided in the selection step (R-0710-01, 03).
    for sid in SKIPPED_ON_DOCS:
        check(f"S3 {sid} is skipped on a docs only change",
              by_id[sid].get("if") == "steps.select.outputs.skip != 'true'", by_id[sid].get("if"))
    for sid in ALWAYS_ON_DOCS:
        check(f"S3 {sid} still runs on a docs only change", "docs_only" not in str(by_id[sid].get("if", "")))
    check("S3 the context step makes no docs decision and lists no changed file (R-0710-02)",
          "docs_only" not in by_id["ctx"]["run"] and "git diff" not in by_id["ctx"]["run"])
    if not bash:
        SKIPS.append("bash not found: 0.7.10 step scripts not executed")
        return
    sel_step = by_id["select"]
    counter = [0]

    def select(repo: Path, base: str, event: str = "pull_request", enabled: str = "true", fast: str = "true",
               wd: str = ".", selector: bool = True, script: str | None = None):
        counter[0] += 1
        temp = tmp / f"runner-select-{counter[0]}"
        temp.mkdir()
        shutil.rmtree(repo / ".eg-select", ignore_errors=True)
        if selector:
            (repo / ".eg-select" / "awbp").mkdir(parents=True)
            if script is None:
                shutil.copy2(AWBP / "test_select.py", repo / ".eg-select" / "awbp" / "test_select.py")
            else:
                (repo / ".eg-select" / "awbp" / "test_select.py").write_text(script, encoding="utf-8")
            shutil.copy2(AWBP / "eg_test_selection.py", repo / ".eg-select" / "awbp" / "eg_test_selection.py")
        out = temp / "out.txt"
        done = run([bash, *GH, "-c", sel_step["run"]], cwd=repo, env={
            **ENV, "RUNNER_TEMP": _posix(temp), "ENABLED": enabled, "FAST_PATH": fast, "EVENT": event,
            "BASE": base, "WD": wd, "GITHUB_OUTPUT": str(out), "GITHUB_STEP_SUMMARY": str(temp / "summary.md")})
        raw = out.read_text(encoding="utf-8") if out.exists() else ""
        got = _outputs(out)
        got["_exit"] = str(done.returncode)
        got["_keys"] = sorted({line.split("=", 1)[0] for line in raw.splitlines()})
        return got, temp, done.stdout + done.stderr

    def project(name: str, files: dict) -> tuple[Path, str]:
        repo = new_repo(tmp, name)
        for rel, body in files.items():
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(body, encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "base")
        return repo, git(repo, "rev-parse", "HEAD")

    def change(repo: Path, files: dict | None = None, moves: tuple = (), empty: bool = False) -> None:
        for old, new in moves:
            (repo / new).parent.mkdir(parents=True, exist_ok=True)
            git(repo, "mv", old, new)
        for rel, body in (files or {}).items():
            if "\n" in rel:          # a name Windows cannot hold on disk goes straight into the index, as git allows
                blob = run(["git", "hash-object", "-w", "--stdin"], cwd=repo, stdin=body).stdout.strip()
                git(repo, "-c", "core.protectNTFS=false", "update-index", "--add", "--cacheinfo", f"100644,{blob},{rel}")
                continue
            (repo / rel).parent.mkdir(parents=True, exist_ok=True)
            (repo / rel).write_text(body, encoding="utf-8")
            git(repo, "add", "--", rel)
        git(repo, "add", "-u")
        git(repo, "commit", "-q", "-m", "change", *(["--allow-empty"] if empty else []))

    BASEFILES = {"README.md": "# a\n", "app/__init__.py": "", "app/core.py": "X = 1\n",
                 "app/prompts/system.md": "be brief\n", "docs/guide.md": "g\n",
                 "tests/test_core.py": "from app.core import X\n\n\ndef test_x():\n    assert X == 1\n",
                 "tests/test_other.py": "def test_o():\n    assert True\n"}

    def docs_case(label, files=None, moves=(), empty=False, want="false", **kw):
        repo, base = project("docs-" + re.sub(r"\W+", "-", label)[:40], BASEFILES)
        change(repo, files, moves, empty)
        got, temp, log = select(repo, base, **kw)
        check(f"S3 {label}: docs_only {want}", got.get("docs_only") == want and got["_exit"] == "0", (got, log[-500:]))
        return got, temp, log

    got, temp, log = docs_case("README, docs/ files and a top level image", {"README.md": "# b\n", "docs/guide.md": "h\n",
                                                                             "docs/notes.txt": "n\n", "logo.png": "p"},
                               want="true")
    check("S3 docs only: mode none (the tests step is skipped anyway)", got.get("mode") == "none", got)
    docs_case("the merge queue with docs only", {"README.md": "# c\n"}, want="true", event="merge_group")
    docs_case("a module renamed into docs/ (R-0710-01)", moves=(("app/core.py", "docs/core.md"),))
    docs_case("a module renamed to .md (R-0710-01)", moves=(("app/core.py", "app/core.md"),))
    docs_case("a prompt .md inside a package (R-0710-03)", {"app/prompts/system.md": "be long\n"})
    docs_case("docs/conf.py (R-0710-03)", {"docs/conf.py": "x = 1\n"})
    docs_case("a data file under docs/ the code may read (R-0710-03)", {"docs/limits.json": "{}\n"})
    docs_case("a requirements .txt file", {"requirements.txt": "a==1\n"})
    docs_case("a push (0.7.12.1: a docs only push takes the fast path too)", {"README.md": "# d\n"}, want="true", event="push")
    docs_case("docs-only-fast-path false", {"README.md": "# e\n"}, fast="false")
    got, _, _ = docs_case("docs only with test-selection off (the default): the selector still decides",
                          {"README.md": "# g\n"}, want="true", enabled="false")
    got, _, log = docs_case("a code change with test-selection off: every test, no list", {"app/core.py": "X = 3\n"},
                            enabled="false")
    check("S3 with test-selection off a code change gets mode all and no selected file", got.get("mode") == "all"
          and got.get("count") == "0", (got, log[-300:]))
    docs_case("an empty change", empty=True)
    docs_case("no selector in the checkout", {"README.md": "# f\n"}, selector=False)
    node, nbase = project("docs-node", {**BASEFILES, "package.json": '{"name": "x"}\n'})
    change(node, {"README.md": "# node\n"})
    got, _, log = select(node, nbase)
    check("S3 a Node project with docs only: docs_only true", got.get("docs_only") == "true", (got, log[-400:]))
    check("S3 the context step receives no docs input", "FAST_PATH" not in by_id["ctx"].get("env", {})
          and sel_step["env"].get("FAST_PATH") == "${{ inputs.docs-only-fast-path }}")

    # R-0710-02: a file name holding a newline and an output line never reaches GITHUB_OUTPUT.
    evil = "a\ndocs_only=true\nx="
    got, temp, log = docs_case("a code change plus a file named with newlines (R-0710-02)",
                               {"app/core.py": "X = 2\n", evil: "boom\n"})
    check("S3 GITHUB_OUTPUT holds only the fixed keys and docs_only appears once",
          set(got["_keys"]) <= OUTPUT_KEYS and (temp / "out.txt").is_file()
          and (temp / "out.txt").read_text(encoding="utf-8").count("docs_only=") == 1,
          got["_keys"])
    # R-0710-08: file names in the log are between stop-commands markers.
    lines = log.splitlines()
    stop = next((line for line in lines if line.startswith("::stop-commands::")), "")
    resume = "::" + stop.split("::")[-1] + "::" if stop else "?"
    check("S3 the reasons and file names in the log sit between ::stop-commands:: and its resume marker",
          bool(stop) and resume in lines and lines.index(stop) < lines.index(resume)
          and not any(line.startswith("docs_only=") for line in lines[:lines.index(stop)]), log[-600:])

    # S4 the Verdict: SKIPPED for docs only passes; every other skip still fails.
    verdict = by_name["Verdict"]["run"]
    check("S4 the Verdict reads docs only from the selection step", by_name["Verdict"]["env"].get("DOCS_ONLY")
          == "${{ steps.select.outputs.docs_only }}" and "DOCS_REASON" not in by_name["Verdict"]["env"])
    names = {"install": "INSTALL", "tests": "TESTS", "types": "TYPES", "lint": "LINT", "secrets": "SECRETS",
             "deps": "DEPS", "sast": "SAST", "migrations": "MIGRATIONS", "egsecrets": "EGSECRETS",
             "integrity": "INTEGRITY", "redbase": "REDBASE", "clientids": "CLIENTIDS", "depnames": "DEPNAMES"}
    env = {**ENV, **{f"R_{v}": "success" for v in names.values()}}
    skipped = {f"R_{names[s]}": "skipped" for s in SKIPPED_ON_DOCS}
    done = run([bash, *GH, "-c", verdict], env={**env, **skipped, "DOCS_ONLY": "true"})
    rows = [line for line in done.stdout.splitlines() if re.match(r"^[A-Z]+: ", line)]
    check("S4 docs only: the Verdict passes with the same 13 rows, the seven skipped ones SKIPPED",
          done.returncode == 0 and len(rows) == 13 and all(f"{names[s]}: SKIPPED (docs only change" in done.stdout
                                                           for s in SKIPPED_ON_DOCS)
          and "SECRETS: success" in done.stdout, (done.returncode, done.stdout[-900:]))
    done = run([bash, *GH, "-c", verdict], env={**env, **skipped, "DOCS_ONLY": "false"})
    check("S4 the same skips without docs only fail the Verdict", done.returncode == 1, done.stdout[-300:])
    done = run([bash, *GH, "-c", verdict], env={**env, **skipped, "DOCS_ONLY": "true", "R_SECRETS": "skipped"})
    check("S4 docs only does not excuse a skipped gitleaks", done.returncode == 1 and "SECRETS is skipped" in done.stdout,
          done.stdout[-300:])
    done = run([bash, *GH, "-c", verdict], env={**env, **skipped, "DOCS_ONLY": "true", "R_TESTS": "failure"})
    check("S4 docs only does not excuse a failed check", done.returncode == 1, done.stdout[-300:])

    # S5 test selection: the step picks; the early checkout serves only the selector and the plugin (R-0710-05).
    check("S5 the selection step never fails the job and is not a check the Verdict reads",
          sel_step.get("continue-on-error") is True
          and "steps.select.outcome" not in json.dumps(by_name["Verdict"].get("env")))
    early = by_id.get("egselect", {})
    late = by_id.get("egcheckout", {})
    check("S5 the early checkout goes to .eg-select before the selection step; the scans get a fresh checkout into .eg "
          "after the migration check and the cache save, before the Earned Green secret scan (R-0710-05)",
          (early.get("with") or {}).get("path") == ".eg-select" and (late.get("with") or {}).get("path") == ".eg"
          and order.index("egselect") < order.index("select") < order.index("install")
          and order.index("Save dependency caches") < order.index("egcheckout") < order.index("egsecrets"), order)
    check("S5 nothing moves Earned Green back into the tree", "mv " not in json.dumps([s.get("run", "") for s in steps
                                                                                     if s.get("id") != "select"]))
    srepo, sbase = project("select", {"backend/app/__init__.py": "", "backend/app/core.py": "X = 1\n",
                                      "backend/tests/test_core.py": "from app.core import X\n\n\ndef test_x():\n    assert X\n",
                                      "backend/tests/test_other.py": "def test_o():\n    assert True\n",
                                      "backend/pytest.ini": "[pytest]\ntestpaths = tests\n"})
    change(srepo, {"backend/app/core.py": "X = 2\n"})
    got, temp, log = select(srepo, sbase, wd="backend")
    chosen = temp / "eg-selected-tests.txt"
    picked = chosen.read_text(encoding="utf-8").split() if chosen.exists() else []
    check("S5 the real selector on a change: mode files, the test file found under the project folder, absolute",
          got.get("mode") == "files" and got.get("count") == "1" and len(picked) == 1
          and picked[0].endswith("backend/tests/test_core.py") and picked[0].startswith("/"), (got, picked, log[-500:]))
    check("S5 the early checkout is gone from the tree, the selector and the plugin wait in the runner temp folder",
          not (srepo / ".eg-select").exists() and (temp / "eg-select" / "test_select.py").is_file()
          and (temp / "eg-select" / "eg_test_selection.py").is_file())
    summary = (temp / "summary.md").read_text(encoding="utf-8") if (temp / "summary.md").exists() else ""
    check("S5 the reason goes to the job summary", "Test selection: mode files" in summary and "selected" in summary,
          summary[-300:])
    # R-0710-04: a test file outside the project folder makes every test run.
    orepo, obase = project("outside", {"backend/app/__init__.py": "", "backend/app/core.py": "X = 1\n",
                                       "backend/tests/test_core.py": "from app.core import X\n\n\ndef test_x():\n    assert X\n",
                                       "backend/tests/test_other.py": "def test_o():\n    assert True\n",
                                       "tests/test_outer.py": "def test_outer():\n    assert True\n"})
    change(orepo, {"backend/app/core.py": "X = 2\n"})
    got, temp, log = select(orepo, obase, wd="backend")
    check("S5 a test file outside the project folder: mode all (R-0710-04)",
          got.get("mode") == "all" and "outside the project folder" in log, (got, log[-400:]))

    def stand_in(lines: str, code: int = 0) -> str:
        return ("import sys\nargs = sys.argv[1:]\nout = args[args.index('--out') + 1]\n"
                f"open(out, 'w').write({lines!r})\nprint('ARGS', args)\nraise SystemExit({code})\n")

    for case, script, want in (("exit 3", stand_in("ALL\n", 3), "all"), ("ALL", stand_in("ALL\n"), "all"),
                               ("a crash", stand_in("", 2), "all"), ("names no existing file", stand_in("tests/gone.py\n"), "all")):
        got, temp, log = select(srepo, sbase, wd="backend", script=script)
        check(f"S5 test_select.py {case}: mode {want}", got.get("mode") == want and got.get("docs_only") == "false"
              and got["_exit"] == "0", (got, log[-300:]))
    got, temp, log = select(srepo, sbase, event="push", wd="backend", script=stand_in("tests/test_core.py\n"))
    check("S5 a push asks the selector and runs the selected files (0.7.12.1)", got.get("mode") == "files"
          and "ARGS" in log, (got, log[-300:]))
    for label, kwargs in (("test-selection false", {"enabled": "false", "fast": "false"}),
                          ("no base", {"base": ""})):
        got, temp, log = select(srepo, kwargs.pop("base", sbase), wd="backend", script=stand_in("tests/test_core.py\n"),
                                **kwargs)
        check(f"S5 {label}: every test, the selector is not asked", got.get("mode") == "all" and "ARGS" not in log,
              (got, log[-300:]))
    got, temp, log = select(srepo, sbase, event="merge_group", wd="backend", script=stand_in("tests/test_core.py\n"))
    check("S5 the merge queue asks the selector and runs the selected files (0.7.12.1)", got.get("mode") == "files"
          and "ARGS" in log, (got, log[-300:]))

    # S6 the tests step applies it: pytest runs only the selected files; a failing or empty selected run falls back.
    tests_step = by_id["tests"]
    check("S6 the tests step reads only fixed selection outputs", all(f"steps.select.outputs.{k}" in json.dumps(tests_step["env"])
                                                                     for k in ("mode", "count", "file"))
          and "reason" not in json.dumps(tests_step["env"]))
    trepo = new_repo(tmp, "tests-sel")
    (trepo / "tests").mkdir()
    (trepo / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n", encoding="utf-8")
    (trepo / "tests" / "test_b.py").write_text("def test_b():\n    assert False\n", encoding="utf-8")
    ttemp = tmp / "runner-tests"
    (ttemp / "eg-select").mkdir(parents=True)
    shutil.copy2(AWBP / "eg_test_selection.py", ttemp / "eg-select" / "eg_test_selection.py")
    site = tmp / "fake-site"
    site.mkdir()
    shim = tmp / "tests-shim"
    shim.mkdir()
    py_posix = run([bash, "-c", 'cygpath -u "$1" 2>/dev/null || printf %s "$1"', "_", PY]).stdout.strip() \
        if os.name == "nt" else PY
    # python -c ... sysconfig prints the stand in site folder (the real interpreter's site-packages is never written).
    (shim / "python").write_text(
        f'#!/bin/sh\ncase "$*" in *sysconfig*) printf %s "{_posix(site)}"; exit 0;; esac\nexec "{py_posix}" "$@"\n',
        encoding="utf-8", newline="\n")
    os.chmod(shim / "python", 0o755)
    path = run([bash, "-c", 'printf %s "$(cygpath -u "$1" 2>/dev/null || printf %s "$1"):$PATH"', "_", str(shim)]).stdout
    picked_file = ttemp / "picked.txt"

    def tests(mode: str, chosen: list[str], cmd: str = "python -m pytest -q -p no:cacheprovider tests"):
        picked_file.write_text("".join(_posix((trepo / c).resolve()) + "\n" for c in chosen), encoding="utf-8")
        out = ttemp / f"tests-{mode or 'empty'}.txt"
        out.write_text("", encoding="utf-8")
        env = {**ENV, "RUNNER_TEMP": _posix(ttemp), "PATH": path,
               "PYTHONPATH": os.pathsep.join(p for p in (str(site), ENV.get("PYTHONPATH")) if p),
               "CMD": cmd, "PY": "true", "NODE": "false", "WD": ".", "SELECT_MODE": mode,
               "SELECT_COUNT": str(len(chosen)), "SELECT_FILE": _posix(picked_file), "GITHUB_OUTPUT": str(out)}
        env.pop("PYTEST_ADDOPTS", None)
        return run([bash, *GH, "-c", tests_step["run"]], cwd=trepo, env=env, timeout=300), _outputs(out)

    try:
        import pytest  # noqa: F401
        have_pytest = run([PY, "-m", "pytest", "--version"], timeout=120).returncode == 0
        if not have_pytest:         # run_all's sandbox can leave pytest importable but unable to start
            SKIPS.append("pytest cannot run under this interpreter here: the tests step was not run with a selection")
    except ImportError:
        have_pytest = False
        SKIPS.append("pytest not installed: the tests step was not run with a selection")
    if have_pytest:
        (trepo / "tests" / "test_b.py").write_text("def test_b():\n    assert True\n", encoding="utf-8")
        done, outs = tests("files", ["tests/test_a.py"])
        check("S6 mode files: only the selected test_a.py runs, the step passes with a fixed note",
              done.returncode == 0 and "1 passed" in done.stdout and "1 deselected" in done.stdout
              and outs.get("note", "").startswith("selected: 1 test file(s)") and (site / "eg_test_selection.py").is_file(),
              (done.returncode, done.stdout[-500:], done.stderr[-300:]))
        (trepo / "tests" / "test_b.py").write_text("def test_b():\n    assert False\n", encoding="utf-8")
        done, outs = tests("files", ["tests/test_a.py"])
        check("S6 mode files with an old failure outside the selection: the selected run passes and the step passes",
              done.returncode == 0 and "1 passed" in done.stdout, done.stdout[-400:])
        done, outs = tests("files", ["tests/test_b.py"])
        check("S6 mode files, the selected test fails: every test runs and the step fails",
              done.returncode == 1 and "every test runs now" in done.stdout and "1 failed, 1 passed" in done.stdout,
              (done.returncode, done.stdout[-500:]))
        (trepo / "tests" / "test_b.py").write_text("def test_b():\n    assert True\n", encoding="utf-8")
        done, outs = tests("files", ["tests/test_gone.py"])
        check("S6 mode files, the selection leaves no test (pytest exit 5): every test runs and decides (R-0710-04)",
              done.returncode == 0 and "every test runs now" in done.stdout and "2 passed" in done.stdout
              and "every test" in outs.get("note", ""), (done.returncode, done.stdout[-500:]))
        (trepo / "tests" / "test_b.py").write_text("def test_b():\n    assert False\n", encoding="utf-8")
        done, outs = tests("files", ["tests/test_gone.py"])
        check("S6 mode files, no test selected and an old failure: the fallback run fails the step",
              done.returncode == 1 and "every test runs now" in done.stdout, done.stdout[-400:])
        done, outs = tests("all", [])
        check("S6 mode all: every test runs, the failing one fails the step", done.returncode == 1
              and "1 failed" in done.stdout and "deselected" not in done.stdout, done.stdout[-400:])
        done, outs = tests("", [])
        check("S6 no selection output at all (the step failed): every test runs", done.returncode == 1
              and "1 failed" in done.stdout, done.stdout[-400:])
        done, outs = tests("all", [], cmd="")
        check("S6 the detected command (no test-command) still fails on a failing test", done.returncode == 1,
              done.stdout[-400:])
    # Selection off (the default): the step is 0.7.9's, line for line, with no plugin, no marker and no rerun.
    check("S6 with selection off the tests step ends with the 0.7.9 step's lines, unchanged",
          tests_step["run"].rstrip().endswith(chr(10).join(line[10:] for line in OLD_0_7_9_TESTS.splitlines())),
          tests_step["run"][-700:])
    done, outs = tests("all", [], cmd="env | grep -c '^EG_TEST_SELECTION' || true; echo ADDOPTS=${PYTEST_ADDOPTS:-none}; exit 1")
    check("S6 mode all (selection off): the command runs once, without EG_TEST_SELECTION or the plugin, and its "
          "failure is the step's", done.returncode == 1 and done.stdout.splitlines()[:2] == ["0", "ADDOPTS=none"]
          and "every test runs now" not in done.stdout and outs.get("note") is None, (done.returncode, done.stdout[-300:], outs))
    done, outs = tests("none", [])
    check("S6 mode none: no test runs, a notice, the step passes with a fixed note",
          done.returncode == 0 and "::notice::Tests not run" in done.stdout and "passed" not in done.stdout
          and outs.get("note") == "not run: no test relates to the change", (done.returncode, done.stdout[-300:]))
    check("S6 the Verdict prints the tests note", "N_TESTS" in by_name["Verdict"]["env"])

    # S7 inline results: every scanner leaves its output where the inline results step reads it.
    check("S7 gitleaks also writes its redacted JSON report for the inline results (both modes)",
          text.count('--redact --verbose --no-banner --exit-code 1 --report-format json --report-path "$report"') == 2)
    work = new_repo(tmp, "logs")
    (work / ".eg" / "awbp").mkdir(parents=True)
    for sid, module, extra in (("egsecrets", "secret_scan.py", {}),
                               ("integrity", "test_integrity.py", {"CMD": "python -B .eg/awbp/test_integrity.py"})):
        for code in (0, 1):
            (work / ".eg" / "awbp" / module).write_text(
                f"print('BLOCK a.py:1: finding {code}')\nraise SystemExit({code})\n", encoding="utf-8")
            temp = tmp / f"runner-log-{sid}-{code}"
            done = run([bash, *GH, "-c", by_id[sid]["run"]], cwd=work, env={
                **ENV, "RUNNER_TEMP": _posix(temp), "EG_REPO": "org/EarnedGreen", "EG_BASE": "abc", "EG_LABELS": "",
                **extra})
            log = temp / "eg-findings" / f"{sid}.log"
            check(f"S7 {sid} exit {code} under bash -e: the step exits {code} and its log is kept for the inline results",
                  done.returncode == code and log.is_file() and f"finding {code}" in log.read_text(encoding="utf-8"),
                  (done.returncode, done.stdout[-300:], done.stderr[-300:]))
    for sid in ("clientids", "depnames"):
        check(f"S7 {sid} keeps its log in the findings folder", "eg-findings/" + sid + '.log"' in by_id[sid]["run"])
    check("S7 the SAST gate's log is kept, its exit code read past bash -e",
          'eg-findings/sast.log"' in by_id["sast"]["run"] and '| tee "$log"' in by_id["sast"]["run"])
    inline = by_name.get(INLINE, {})
    upload = by_name.get("Upload SARIF (workflow artifact eg-sarif)", {})
    check("S7 the inline results step runs ci_findings.py from .eg with --annotate, always, when the input is on, and "
          "never changes the Verdict (no id, continue-on-error)",
          "python -B .eg/awbp/ci_findings.py" in inline.get("run", "") and "--annotate" in inline.get("run", "")
          and inline.get("if") == "always() && inputs.inline-results" and "id" not in inline
          and inline.get("continue-on-error") is True, inline)
    check("S7 the SARIF files are uploaded as the eg-sarif artifact by a pinned upload-artifact, no code scanning upload",
          re.fullmatch(r"actions/upload-artifact@[0-9a-f]{40}", upload.get("uses", "")) is not None
          and (upload.get("with") or {}).get("name") == "eg-sarif" and upload.get("if") == "always() && inputs.inline-results"
          and "upload-sarif" not in text and "security-events" not in text, upload)
    check("S7 the inline results come after every check and before the Verdict",
          order.index("depnames") < order.index(INLINE) < order.index("verdict"))
    irepo = new_repo(tmp, "inline")
    (irepo / "a.py").write_text("x = 1\n", encoding="utf-8")
    git(irepo, "add", ".")
    git(irepo, "commit", "-q", "-m", "base")
    (irepo / ".eg" / "awbp").mkdir(parents=True)
    shutil.copy2(AWBP / "ci_findings.py", irepo / ".eg" / "awbp" / "ci_findings.py")
    temp = tmp / "runner-inline"
    (temp / "eg-findings").mkdir(parents=True)
    (temp / "eg-findings" / "gitleaks.json").write_text(json.dumps([{"File": "a.py", "StartLine": 1, "RuleID": "k"}]),
                                                        encoding="utf-8")
    done = run([bash, *GH, "-c", inline["run"]], cwd=irepo, env={**ENV, "RUNNER_TEMP": _posix(temp),
                                                                  "BASE": git(irepo, "rev-parse", "HEAD")})
    check("S7 the inline results step annotates the gitleaks finding and writes gitleaks.sarif",
          done.returncode == 0 and "::error file=a.py,line=1," in done.stdout
          and (temp / "eg-sarif" / "gitleaks.sarif").is_file(), (done.returncode, done.stdout[-400:], done.stderr[-300:]))
    shutil.rmtree(irepo / ".eg")
    done = run([bash, *GH, "-c", inline["run"]], cwd=irepo, env={**ENV, "RUNNER_TEMP": _posix(temp), "BASE": ""})
    check("S7 an Earned Green release without ci_findings.py: a notice, the step passes",
          done.returncode == 0 and "::notice::Inline results not written" in done.stdout, done.stdout[-300:])



def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-ci-templates-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        # Steps write into the runner's temp folder (0.7.10): keep it inside this run's sandbox.
        (tmp / "runner-temp").mkdir()
        ENV["RUNNER_TEMP"] = (tmp / "runner-temp").as_posix()
        for name, fn in (("installer", test_installer), ("crlf", test_crlf_checkout), ("workflow", test_workflow), ("fastapi", test_fastapi_templates),
                         ("markers", test_public_route_markers),
                         ("migrations", test_migrations), ("sast", test_sast),
                         ("diff-scoped", test_diff_scoped), ("setup", test_setup), ("speed", test_speed)):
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
