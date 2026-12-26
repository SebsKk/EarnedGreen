#!/usr/bin/env python3
"""The shared reusable workflow Earned Green publishes for product repositories.

Earned Green serves .github/workflows/eg-required.yml so a product repository's eg-ci.yml can call it as
Hermes-Intelligence/EarnedGreen/.github/workflows/eg-required.yml@<sha> instead of keeping a copy (the
repository's Actions access is "accessible from repositories in the organization"). It must be the promoted
template awbp/templates/ci/eg-required.yml byte for byte, and it must only be callable: `on: workflow_call` and
nothing else, so it never runs on Earned Green's own pushes. Setup (awbp/repo_setup.py, which tools/init.ps1
runs) writes a new caller that pins the recorded publishing commit, and an existing caller of a local copy keeps it.

    python -B awbp/tests/test_shared_workflow.py
"""
from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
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
    # 0.7.10: callers pin the shared workflow and pass nothing new. The check name they see stays "eg / eg-required"
    # (one job named eg-required), the token stays read only, and each faster behaviour is on unless a caller turns
    # its input off.
    call = on.get("workflow_call") if isinstance(on, dict) else {}
    inputs = (call or {}).get("inputs") or {}
    jobs = data.get("jobs") or {}
    check("the shared workflow keeps the job named eg-required, so callers still see the check eg / eg-required, "
          "and adds only the notify job, which a green run never starts",
          list(jobs) == ["eg-required", "notify"] and jobs["eg-required"].get("name") == "eg-required", list(jobs))
    check("the shared workflow's tokens stay read only (workflow and job)",
          data.get("permissions") == {"contents": "read"}
          and (jobs.get("eg-required") or {}).get("permissions") == {"contents": "read", "actions": "read"})
    for name, default in (("dependency-cache", True), ("docs-only-fast-path", True), ("test-selection", True),
                          ("inline-results", True)):
        spec = inputs.get(name) or {}
        check(f"the shared workflow's input {name} is {'on' if default else 'off (opt in)'} by default",
              spec.get("type") == "boolean" and spec.get("default") is default, spec)
    check("the shared workflow still declares only its optional secrets",
          sorted((call or {}).get("secrets") or {}) == ["EG_AI_SPACE_TOKEN", "EG_SLACK_BOT_TOKEN", "ORG_GITHUB_READ_TOKEN"]
          and not any(spec.get("required") for spec in ((call or {}).get("secrets") or {}).values()))


def _rows(result: dict) -> dict:
    return {r["path"]: r for r in result["files"]}


def test_setup_calls_shared() -> None:
    sys.path.insert(0, str(ROOT / "awbp"))
    import ci_templates
    import repo_setup as R
    sha = ci_templates.SHARED_WORKFLOW_SHA
    uses = f"uses: {ci_templates.SHARED_WORKFLOW}@{sha}"
    check("the recorded commit is a full sha", bool(ci_templates.SHA_OK.match(sha)), sha)
    check("the shared workflow named is Earned Green's published file",
          ci_templates.SHARED_WORKFLOW == "Hermes-Intelligence/EarnedGreen/.github/workflows/eg-required.yml")
    shown = subprocess.run(["git", "cat-file", "-e", f"{sha}:.github/workflows/eg-required.yml"], cwd=ROOT,
                           capture_output=True)
    if shown.returncode != 0 and subprocess.run(["git", "cat-file", "-e", sha], cwd=ROOT,
                                                capture_output=True).returncode != 0:
        print(f"SKIP: commit {sha} is not in this clone (shallow or no git), so its copy was not read")
    else:
        check("the recorded commit has .github/workflows/eg-required.yml", shown.returncode == 0)
    caller = next(i for i in ci_templates.catalogue() if i.dest == ci_templates.CALLER_DEST)
    # read as LF: a core.autocrlf checkout has CRLF templates, and render keeps their line ends
    text = ci_templates.render(caller, shared=sha).decode("utf-8").replace("\r\n", "\n")
    check("render with a sha points eg-ci.yml's uses line at the shared workflow, and only that line changes",
          uses in text and "./.github/workflows/eg-required.yml" not in text.split("uses:", 1)[1].splitlines()[0]
          and text.replace(uses, "uses: ./.github/workflows/eg-required.yml") == caller.source.read_text("utf-8"))
    try:
        ci_templates.render(caller, shared="main")
        check("a branch name is refused as the shared workflow ref", False)
    except ValueError:
        check("a branch name is refused as the shared workflow ref", True)

    def plan(files=None, **extra):
        d = {"target_path": "C:/work/app", "earned_green_path": "C:/work/EarnedGreen", "files": files or [],
             "git": {"state": "none"}}
        d.update(extra)
        return _rows(R.plan(d, no_hooks=True))
    r = plan()
    check("a new setup (no shared_workflow_sha sent: the recorded one) plans no copy of eg-required.yml and a "
          "caller that calls the shared one", ".github/workflows/eg-required.yml" not in r
          and uses in r[".github/workflows/eg-ci.yml"]["_content"].decode("utf-8"), sorted(r))
    other = "0" * 40
    r = plan(shared_workflow_sha=other)
    check("a sha sent in the description is the one the caller pins",
          any(line.endswith(f"@{other}") for line in
                 r[".github/workflows/eg-ci.yml"]["_content"].decode("utf-8").splitlines()))
    r = plan(shared_workflow_sha="")
    check("shared_workflow_sha \"\" (--copy-workflow) copies eg-required.yml as before",
          ".github/workflows/eg-required.yml" in r and "./.github/workflows/eg-required.yml"
          in r[".github/workflows/eg-ci.yml"]["_content"].decode("utf-8"))
    local = {"path": ".github/workflows/eg-ci.yml", "content": caller.source.read_text("utf-8").replace("\n", "\r\n")}
    r = plan([local], shared_workflow_sha=sha)
    check("an existing caller of the local copy keeps it (CRLF too): eg-required.yml still planned, caller same",
          ".github/workflows/eg-required.yml" in r and r[".github/workflows/eg-ci.yml"]["action"] == "same",
          {p: r[p]["action"] for p in r if "workflows" in p})
    try:
        plan(shared_workflow_sha="abc")
        check("a description with a short sha is refused", False)
    except R.SetupError:
        check("a description with a short sha is refused", True)

    tmp = Path(tempfile.mkdtemp(prefix="eg-shared-wf-"))
    try:
        new, old = tmp / "new", tmp / "old"
        for repo in (new, old):
            repo.mkdir()
            (repo / "requirements.txt").write_text("requests==2.32.3\n", encoding="utf-8")
        cli = [sys.executable, "-B", str(ROOT / "awbp" / "repo_setup.py"), "--no-hooks", "--apply", "--target"]
        out = subprocess.run(cli + [str(new)], capture_output=True, text=True, encoding="utf-8")
        wf = new / ".github" / "workflows"
        check("repo_setup (what tools/init.ps1 runs) writes a caller of the shared workflow by default, no copy",
              out.returncode == 0 and uses in (wf / "eg-ci.yml").read_text(encoding="utf-8")
              and not (wf / "eg-required.yml").exists(), out.stdout[-400:] + out.stderr[-400:])
        out = subprocess.run(cli + [str(old), "--copy-workflow"], capture_output=True, text=True, encoding="utf-8")
        out2 = subprocess.run(cli + [str(old)], capture_output=True, text=True, encoding="utf-8")
        wf = old / ".github" / "workflows"
        check("--copy-workflow copies it as before, and a later default run keeps that caller and its copy",
              out.returncode == 0 and out2.returncode == 0 and (wf / "eg-required.yml").read_bytes()
              == TEMPLATE.read_bytes() and "./.github/workflows/eg-required.yml" in
              (wf / "eg-ci.yml").read_text(encoding="utf-8"), out2.stdout[-400:] + out2.stderr[-400:])
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    test_shared_copy()
    test_setup_calls_shared()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
