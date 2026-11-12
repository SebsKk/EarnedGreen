#!/usr/bin/env python3
"""Write the Earned Green CI and security templates into a product repository.

    python -B awbp/ci_templates.py --target <repo> [--list] [--what-if] [--only T1,T3]
                                   [--tests-dir tests/security] [--project-dir backend]
                                   [--shared-workflow recorded|<commit sha>]

Templates (sources under awbp/templates/, synthesis items of the 2026-10-03 review and
security workstream):
  T1   .github/workflows/eg-required.yml   reusable workflow, one aggregated eg-required job
       .github/workflows/eg-ci.yml         the caller: pull requests, pushes, merge queue
       Test integrity (awbp/test_integrity.py) and red on base (awbp/red_on_base.py) import
       other awbp modules, so they are not copied: the workflow checks out Earned Green into .eg
       when the caller sets earned-green-repository and the ORG_GITHUB_READ_TOKEN secret, and otherwise
       skips those two steps with a note.
  T3   .earned-green/ci/hermes-semgrep.yml, bandit.yml, sast_gate.py, gate_policy.py, gate-policy.json
  T18  .earned-green/ci/migration_check.py
  T2   <tests-dir>/test_route_auth_inventory.py
  T4   <tests-dir>/test_cross_tenant.py
  T2 and T4 share <tests-dir>/eg_route_inventory.py and <tests-dir>/eg_security_config.py
  (the config is the repository's own file: written once, then edited there).

--project-dir names the folder holding the project when it is not the root (a monorepo's
backend): eg-ci.yml is written with it as the working-directory input, and the pytest templates
default to <project-dir>/tests/security. Without it every file is the template, byte for byte.

--shared-workflow makes a new eg-ci.yml call Earned Green's published reusable workflow,
Hermes-Intelligence/EarnedGreen/.github/workflows/eg-required.yml@<sha> ("recorded": the commit in
SHARED_WORKFLOW_SHA), instead of copying eg-required.yml into the repository. A repository whose eg-ci.yml
already calls ./.github/workflows/eg-required.yml keeps its copy, planned as before. Without the option the
copy is written (awbp/repo_setup.py, which tools/init.ps1 runs, uses the recorded commit by default).

Never overwrites: a file that already exists is kept and reported as "kept" (or "same" when it
already matches the template). --what-if prints what would be written and writes nothing.
Exit 0 on success, 2 on a bad target or option.
"""
from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True

AWBP = Path(__file__).resolve().parent
TEMPLATES = AWBP / "templates"


@dataclass(frozen=True)
class Item:
    template: str      # T1, T2, ...
    source: Path
    dest: str          # relative to the target; {tests} is replaced by --tests-dir
    what: str


def catalogue() -> list[Item]:
    t = TEMPLATES
    return [
        Item("T1", t / "ci" / "eg-required.yml", ".github/workflows/eg-required.yml",
             "reusable workflow: one eg-required job running every check"),
        Item("T1", t / "ci" / "eg-ci.yml", ".github/workflows/eg-ci.yml",
             "caller workflow for pull requests, pushes and the merge queue (edit its inputs)"),
        Item("T1", t / "ci" / "eg-sweep.yml", ".github/workflows/eg-sweep.yml",
             "weekday sweep: closes what is fixed, reminds about what is not (only with the shared workflow)"),
        Item("T3", t / "sast" / "hermes-semgrep.yml", ".earned-green/ci/hermes-semgrep.yml",
             "Hermes Semgrep rules for FastAPI, SQL, subprocess, requests, yaml, pickle, jwt, logging"),
        Item("T3", t / "sast" / "bandit.yml", ".earned-green/ci/bandit.yml", "Bandit config"),
        Item("T3", t / "ci" / "sast_gate.py", ".earned-green/ci/sast_gate.py",
             "blocks only on new high Semgrep or Bandit findings in the diff"),
        Item("T3", t / "ci" / "gate_policy.py", ".earned-green/ci/gate_policy.py",
             "the one answer to whether a finding stops a change, read by sast_gate.py"),
        Item("T3", t / "ci" / "gate-policy.json", ".earned-green/ci/gate-policy.json",
             "which findings block and which are reported, with the evidence for each row"),
        Item("T18", t / "ci" / "migration_check.py", ".earned-green/ci/migration_check.py",
             "flags destructive operations in new Alembic migrations"),
        Item("T2", t / "security" / "test_route_auth_inventory.py", "{tests}/test_route_auth_inventory.py",
             "every FastAPI route has the auth dependency or a public_route marker with a reason; no untyped bodies"),
        Item("T4", t / "security" / "test_cross_tenant.py", "{tests}/test_cross_tenant.py",
             "a second tenant's token gets 403 or 404 on every resource read or written by id"),
        Item("T2,T4", t / "security" / "eg_route_inventory.py", "{tests}/eg_route_inventory.py",
             "route walker shared by T2 and T4"),
        Item("T2,T4", t / "security" / "eg_security_config.py", "{tests}/eg_security_config.py",
             "the repository's facts: auth dependency names, exception lists, tenant fixtures (edit it)"),
    ]


# The reusable workflow Earned Green publishes (.github/workflows/eg-required.yml, the promoted template byte for
# byte, awbp/tests/test_shared_workflow.py) and the commit that published it. Move SHARED_WORKFLOW_SHA to a later
# commit when a release changes the template and that commit has the new copy.
SHARED_WORKFLOW = "Hermes-Intelligence/EarnedGreen/.github/workflows/eg-required.yml"
SHARED_WORKFLOW_SHA = "27047938d5143331cb00a7c202598eeda653b66d"
LOCAL_USES_LINE = "    uses: ./.github/workflows/eg-required.yml\n"
SHA_OK = re.compile(r"^[0-9a-f]{40}$")
CALLER_DEST = ".github/workflows/eg-ci.yml"
REUSABLE_DEST = ".github/workflows/eg-required.yml"
SWEEP_DEST = ".github/workflows/eg-sweep.yml"


def shared_sha(value: str | None) -> str | None:
    """The commit a new caller pins: None for none (copy eg-required.yml), "recorded" for SHARED_WORKFLOW_SHA, or a
    full 40 character commit sha. ValueError for anything else."""
    if not value:
        return None
    sha = SHARED_WORKFLOW_SHA if value == "recorded" else value.strip().lower()
    if not SHA_OK.match(sha):
        raise ValueError(f"the shared workflow needs a full 40 character commit sha, not {value!r}")
    return sha


def calls_local_copy(caller: bytes | str | None) -> bool:
    """Whether an existing eg-ci.yml calls the repository's own copy of eg-required.yml (CRLF read as LF)."""
    if caller is None:
        return False
    text = caller.decode("utf-8", "replace") if isinstance(caller, bytes) else caller
    return LOCAL_USES_LINE in text.replace("\r\n", "\n")


def uses_shared(caller: bytes | str | None, sha: str | None) -> str | None:
    """The commit eg-ci.yml calls the shared workflow at, or None for the repository's own copy: shared only with a
    commit given and no existing caller that calls the local copy (existing callers keep working as they are)."""
    return None if not sha or calls_local_copy(caller) else sha


def dest_path(item: Item, tests_dir: str) -> str:
    """Where `item` goes, relative to the target, with forward slashes (awbp/repo_setup.py plans with it too)."""
    return item.dest.replace("{tests}", tests_dir.replace("\\", "/").strip("/"))


# A project folder written into eg-ci.yml: plain path segments only, so it can never break the YAML.
PROJECT_DIR_OK = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*$")
WORKING_DIRECTORY_LINE = '      # working-directory: "."\n'
NODE_VERSION_LINE = '      # node-version: "20"\n'
# A Node version written into eg-ci.yml (what actions/setup-node reads: 20, v20.11.1, 20.x, lts/iron, >=18 <21):
# letters, digits and the version range characters only, so it can never break the quoted YAML value.
NODE_VERSION_OK = re.compile(r"^[0-9A-Za-z.*^~<>=|/-](?:[0-9A-Za-z.*^~<>=| /-]{0,38}[0-9A-Za-z.*^~<>=|/-])?$")


def render(item: Item, project_dir: str = "", node_version: str | None = None, shared: str | None = None) -> bytes:
    """The bytes written for `item`: the template itself, except that eg-ci.yml gets the project folder as its
    working-directory input when the project is not at the root, and the Node version as its node-version input
    when one is given (awbp/repo_setup.py plans with it too). Line ends do not matter: a Windows checkout with
    core.autocrlf has the template with CRLF, which is filled in the same way and keeps its CRLF (R-078-06).
    shared (a commit sha) makes eg-ci.yml call Earned Green's published eg-required.yml at that commit."""
    data = item.source.read_bytes()
    project = (project_dir or "").replace("\\", "/").strip("/")
    project = "" if project == "." else project
    node = (node_version or "").strip()
    if item.source.name == "eg-sweep.yml":
        return item.source.read_bytes().replace(b"EG_COMMIT", (shared or SHARED_WORKFLOW_SHA).encode())
    if item.source.name == "eg-ci.yml" and shared:
        return call_shared(render(item, project_dir, node_version), shared)
    if item.source.name != "eg-ci.yml" or (not project and not node):
        return data
    text = data.decode("utf-8")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if project:
        if not PROJECT_DIR_OK.match(project):
            raise ValueError(f"project folder {project!r} must be plain path segments (letters, digits, . _ -)")
        if WORKING_DIRECTORY_LINE not in text:
            raise ValueError("eg-ci.yml template has no working-directory line to fill in")
        text = text.replace(WORKING_DIRECTORY_LINE, f'      working-directory: "{project}"\n', 1)
    if node:
        if not NODE_VERSION_OK.match(node):
            raise ValueError(f"Node version {node!r} must be letters, digits and . * ^ ~ < > = | / - only")
        if NODE_VERSION_LINE not in text:
            raise ValueError("eg-ci.yml template has no node-version line to fill in")
        text = text.replace(NODE_VERSION_LINE, f'      node-version: "{node}"\n', 1)
    return (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")


def call_shared(caller: bytes, shared: str) -> bytes:
    """eg-ci.yml's bytes with its uses line pointing at Earned Green's published eg-required.yml at commit shared
    instead of the repository's own copy (CRLF kept)."""
    if not SHA_OK.match(shared or ""):
        raise ValueError(f"the shared workflow needs a full 40 character commit sha, not {shared!r}")
    text = caller.decode("utf-8")
    crlf = "\r\n" in text
    text = text.replace("\r\n", "\n")
    if LOCAL_USES_LINE not in text:
        raise ValueError("eg-ci.yml has no uses line calling ./.github/workflows/eg-required.yml to point elsewhere")
    text = text.replace(LOCAL_USES_LINE, f"    uses: {SHARED_WORKFLOW}@{shared}\n", 1)
    return (text.replace("\n", "\r\n") if crlf else text).encode("utf-8")


def same_text(a: bytes, b: bytes) -> bool:
    """The same bytes with CRLF read as LF: a file that differs only in line ends (a core.autocrlf checkout) is the
    same file."""
    return a.replace(b"\r\n", b"\n") == b.replace(b"\r\n", b"\n")


def tests_dir_problem(tests_dir: str) -> str | None:
    """Why `tests_dir` is not a relative path inside the target, or None when it is."""
    tests_dir = tests_dir.replace("\\", "/")
    if Path(tests_dir).is_absolute() or tests_dir.startswith("/") or ".." in Path(tests_dir).parts:
        return "--tests-dir must be a relative path inside the target"
    return None


def plan(target: Path, tests_dir: str, only: set[str] | None, project_dir: str = "",
         shared: str | None = None) -> list[tuple[Item, Path, str]]:
    caller = target / CALLER_DEST
    shared = uses_shared(caller.read_bytes() if caller.is_file() else None, shared)
    rows = []
    for item in catalogue():
        if only and not (set(item.template.split(",")) & only):
            continue
        if shared and item.dest == REUSABLE_DEST:
            continue                      # eg-ci.yml calls Earned Green's published copy; none is written here
        if not shared and item.dest == SWEEP_DEST:
            continue                      # it calls the published sweep: a repository with its own copy has no bot
        dest = target / dest_path(item, tests_dir)
        if dest.exists():
            same = dest.is_file() and same_text(dest.read_bytes(), render(item, project_dir, shared=shared))
            rows.append((item, dest, "same" if same else "kept (exists; not overwritten)"))
        else:
            rows.append((item, dest, "write"))
    return rows


def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(description="Write Earned Green CI and security templates into a repository.")
    ap.add_argument("--target", help="the product repository folder")
    ap.add_argument("--list", action="store_true", help="list the templates and exit")
    ap.add_argument("--what-if", action="store_true", help="show what would be written; write nothing")
    ap.add_argument("--only", help="comma separated template ids, for example T1,T3")
    ap.add_argument("--tests-dir", default=None,
                    help="where the pytest templates go (default tests/security, under --project-dir when given)")
    ap.add_argument("--project-dir", default="",
                    help="the project folder when it is not the root; written into eg-ci.yml as working-directory")
    ap.add_argument("--shared-workflow", default=None, metavar="recorded|SHA",
                    help="a new eg-ci.yml calls Earned Green's published eg-required.yml at this commit (recorded: "
                         "the one in SHARED_WORKFLOW_SHA) instead of copying it into the repository")
    a = ap.parse_args(argv)

    if a.list:
        for item in catalogue():
            print(f"{item.template:6} {item.dest:48} {item.what}")
        return 0
    if not a.target:
        print("ci_templates: --target <repo> is required (or --list)", file=sys.stderr)
        return 2
    target = Path(a.target).resolve()
    if not target.is_dir():
        print(f"ci_templates: target {target} is not a folder", file=sys.stderr)
        return 2
    if target == AWBP.parent:
        print("ci_templates: the target is Earned Green itself; give a product repository", file=sys.stderr)
        return 2
    project_dir = a.project_dir.replace("\\", "/").strip("/")
    if project_dir == ".":
        project_dir = ""
    if project_dir and (not PROJECT_DIR_OK.match(project_dir) or not (target / project_dir).is_dir()):
        print("ci_templates: --project-dir must be an existing folder inside the target", file=sys.stderr)
        return 2
    tests_dir = (a.tests_dir or (f"{project_dir}/tests/security" if project_dir else "tests/security")).replace("\\", "/")
    problem = tests_dir_problem(tests_dir)
    if problem:
        print(f"ci_templates: {problem}", file=sys.stderr)
        return 2
    only = {x.strip().upper() for x in a.only.split(",")} if a.only else None
    known = {t for item in catalogue() for t in item.template.split(",")}
    if only and not only <= known:
        print(f"ci_templates: unknown template id(s) {sorted(only - known)}; known {sorted(known)}", file=sys.stderr)
        return 2

    try:
        shared = shared_sha(a.shared_workflow)
    except ValueError as exc:
        print(f"ci_templates: --shared-workflow: {exc}", file=sys.stderr)
        return 2
    rows = plan(target, tests_dir, only, project_dir, shared)
    shared = uses_shared((target / CALLER_DEST).read_bytes() if (target / CALLER_DEST).is_file() else None, shared)
    written = 0
    for item, dest, status in rows:
        rel = dest.relative_to(target).as_posix()
        if status == "write":
            if a.what_if:
                print(f"would write  {rel}")
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(render(item, project_dir, shared=shared))
            written += 1
            print(f"wrote        {rel}")
        else:
            print(f"{status.split(' ')[0]:12} {rel}")
    if shared:
        print(f"shared       {CALLER_DEST} calls {SHARED_WORKFLOW}@{shared}; no copy of eg-required.yml is written")
    print(f"ci_templates: {written} written, {sum(s != 'write' for _, _, s in rows)} not written"
          f"{' (what-if: nothing written)' if a.what_if else ''}")
    if not a.what_if and written:
        print("next: edit eg_security_config.py and .github/workflows/eg-ci.yml for this repository, then "
              "run the tests locally (python -m pytest " + tests_dir + ")")
    return 0


if __name__ == "__main__":
    sys.exit(main())
