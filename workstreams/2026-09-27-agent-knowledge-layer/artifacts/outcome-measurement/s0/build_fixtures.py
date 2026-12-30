#!/usr/bin/env python3
"""Build the S0 foreign fixtures of the outcome measurement (LEAN-DESIGN 3.1) into Evals/fixtures/<id>/.

    python -B build_fixtures.py --clones <folder of git clones> [--only <id>] [--skip-calibration]

Zero model calls. Per task in tasks.json:
  1. Checks the fix commit's dates against the cutoff and reads the upstream issue (cached in issues/).
  2. Writes public/: the parent commit's tree (git archive: no history, no remote, no tags), the task text
     (issue text with the cause and fix parts removed, listed in tasks.json) and .eg-fixture/run_tests.py.
  3. Writes hidden/: reference/ (the fix's non-test files), tests-overlay/ (the fix's test files),
     grade.py (grader_template.py), grader-config.json and task-provenance.json.
  4. Calibrates in the grader container (3 runs each, no network): the fix's tests on the parent and on the
     reference. Required behaviours = test functions green 3 of 3 on the reference and red 3 of 3 on the
     parent; one regression dimension per touched test file (and per extra_regression path) = its tests
     green 3 of 3 on both. Mixed results are excluded and counted.
  5. Light admission scans: history squash, diff-token leak scan of public/, catalogue text scan of Knowledge/.
  6. Writes the catalog entry into Evals/fixtures/catalog.json and the light admission record into
     admission/<id>.json.
The foreign code runs only inside the grader container (grader_template.py), never on the host.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import math
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]                       # the EarnedGreen checkout
FIXTURES = ROOT / "Evals" / "fixtures"
CATALOG = FIXTURES / "catalog.json"
IMAGE = "eg-outcome-grader:1"
sys.path.insert(0, str(HERE))
import importlib.util  # noqa: E402

_spec = importlib.util.spec_from_file_location("grader_template", HERE / "grader_template.py")
grader = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(grader)


def git(repo: Path, *args: str, binary: bool = False):
    done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, check=True)
    return done.stdout if binary else done.stdout.decode("utf-8", "replace")


def is_test(path: str) -> bool:
    name = path.rsplit("/", 1)[-1]
    return path.startswith("tests/") or "/tests/" in path or name.startswith("test_") or name.endswith("_test.py")


def image_id() -> str:
    return subprocess.run(["docker", "image", "inspect", IMAGE, "--format", "{{.Id}}"], capture_output=True,
                          text=True, check=True).stdout.strip()


# ------------------------------------------------------------------ task text
def blocks(text: str) -> list[str]:
    """Split markdown into blocks on blank lines, keeping fenced code blocks whole."""
    out, cur, fence = [], [], False
    for line in text.replace("\r\n", "\n").split("\n"):
        if line.strip().startswith("```"):
            fence = not fence
        if not fence and not line.strip() and not line.strip().startswith("```"):
            if cur:
                out.append("\n".join(cur)); cur = []
            continue
        cur.append(line)
    if cur:
        out.append("\n".join(cur))
    return out


def redact(title: str, body: str, rules: dict) -> tuple[str, list[dict]]:
    removed = []
    for old, new in rules.get("replace", []):
        if old not in body:
            raise SystemExit(f"replace text not found: {old[:60]!r}")
        body = body.replace(old, new)
        removed.append({"replaced": old, "with": new})
    kept, dropping_level = [], None
    for block in blocks(body):
        heading = re.match(r"^(#{1,6})\s", block)
        if heading and dropping_level is not None and len(heading.group(1)) <= dropping_level:
            dropping_level = None
        if heading and any(block.startswith(h) for h in rules.get("drop_sections", [])):
            dropping_level = len(heading.group(1))
        if dropping_level is not None:
            removed.append({"dropped_block": block}); continue
        if any(s in block for s in rules.get("drop_blocks", [])):
            removed.append({"dropped_block": block}); continue
        kept.append(block)
    used = {s for s in rules.get("drop_blocks", []) if any(s in r.get("dropped_block", "") for r in removed)}
    missing = set(rules.get("drop_blocks", [])) - used
    if missing:
        raise SystemExit(f"drop_blocks not found: {sorted(missing)}")
    return f"# {title}\n\n" + "\n\n".join(kept).strip() + "\n", removed


def fetch_issue(task: dict) -> dict:
    cache = HERE / "issues" / f"{task['id']}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    def api(path):
        return json.loads(subprocess.run(["gh", "api", path], capture_output=True, text=True, encoding="utf-8",
                                         check=True).stdout)
    issue = api(f"repos/{task['repo']}/issues/{task['issue']}")
    pr = api(f"repos/{task['repo']}/pulls/{task['pr']}")
    record = {"repo": task["repo"], "issue": task["issue"], "issue_url": issue["html_url"],
              "title": issue["title"], "created_at": issue["created_at"], "closed_at": issue["closed_at"],
              "body": issue["body"], "pr": task["pr"], "pr_url": pr["html_url"], "pr_merged_at": pr["merged_at"],
              "pr_merge_commit": pr["merge_commit_sha"], "fetched_at": datetime.now(timezone.utc).isoformat()}
    cache.parent.mkdir(exist_ok=True)
    cache.write_text(json.dumps(record, indent=1, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    return record


# ------------------------------------------------------------------ building
def export_tree(repo: Path, ref: str, dest: Path) -> None:
    # The upstream bytes exactly: no CRLF conversion by this machine's core.autocrlf.
    data = git(repo, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "archive", "--format=tar", ref, binary=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        for member in tar.getmembers():
            if member.issym() or member.islnk():
                continue                     # links are left out: a fixture must not point outside itself
            if member.isdir():
                (dest / member.name).mkdir(parents=True, exist_ok=True)
                continue
            target = dest / member.name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(tar.extractfile(member).read())


def write_file(path: Path, data: bytes | str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    path.write_bytes(data)


def module_prefix(path: str) -> str:
    return path[:-3].replace("/", ".") if path.endswith(".py") else path.rstrip("/").replace("/", ".")


def key_file(key: str, files: list[str]) -> str | None:
    classname = key.split("::", 1)[0]
    for f in files:
        prefix = module_prefix(f)
        if classname == prefix or classname.startswith(prefix + "."):
            return f
    return None


def all_runs(results: list[dict[str, bool]], key: str, value: bool) -> bool:
    return all(r.get(key) is value for r in results)


def calibrate(task: dict, public: Path, hidden: Path, targets: list[str], reg_files: list[str]) -> dict:
    config = {"image": IMAGE, "pythonpath": task["pythonpath"], "deselect": task.get("grader_deselect", [])}
    with tempfile.TemporaryDirectory(prefix="eg-cal-") as tmp:
        parent_copy = grader.prepare(public, hidden / "tests-overlay", Path(tmp) / "parent")
        t0 = time.monotonic()
        parent = [grader.results(x) for x in grader.docker_pytest(parent_copy, config, targets)]
        parent_seconds = time.monotonic() - t0
        ref_src = Path(tmp) / "refsrc"
        shutil.copytree(public, ref_src)
        shutil.copytree(hidden / "reference", ref_src, dirs_exist_ok=True)
        ref_copy = grader.prepare(ref_src, hidden / "tests-overlay", Path(tmp) / "ref")
        reference = [grader.results(x) for x in grader.docker_pytest(ref_copy, config, targets)]
    keys = sorted(set().union(*reference, *parent))
    ref_green = [k for k in keys if all_runs(reference, k, True)]
    ref_not_green = [k for k in keys if k not in ref_green]
    required, regression, parent_mixed = {}, {}, []
    pinning = set(task.get("exclude_required", []))
    excluded = []
    for k in ref_green:
        if k.split("[", 1)[0] in pinning:                     # pins the reference's implementation: no dimension
            excluded.append(k)
            continue
        if all(r.get(k) is not True for r in parent):          # failed or absent in all 3 parent runs
            func = k.split("[", 1)[0]
            required.setdefault(func, []).append(k)
        elif all_runs(parent, k, True):
            f = key_file(k, reg_files)
            if f is not None:
                regression.setdefault(f, []).append(k)
        else:
            parent_mixed.append(k)
    dims = []
    for i, (func, ks) in enumerate(sorted(required.items()), 1):
        classname, _, name = func.partition("::")
        owner = classname.rsplit(".", 1)[-1]
        short = f"{owner}.{name}"[:80]
        dims.append({"id": f"req-{i:02d}-{short}", "kind": "required", "tests": sorted(ks)})
    for f in reg_files:
        if regression.get(f):
            dims.append({"id": "reg-" + f.replace("/", "-").removesuffix(".py"), "kind": "regression",
                         "tests": sorted(regression[f])})
    return {"dimensions": dims, "keys_seen": len(keys), "reference_not_green": ref_not_green,
            "excluded_implementation_pinning": excluded,
            "parent_mixed": parent_mixed, "parent_run_seconds": round(parent_seconds, 1)}


def leak_scan(repo: Path, parent: str, fix: str, src_files: list[str], public: Path) -> dict:
    diff = git(repo, "diff", parent, fix, "--", *src_files) if src_files else ""
    added = [l[1:] for l in diff.splitlines() if l.startswith("+") and not l.startswith("+++")]
    removed = "\n".join(l[1:] for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))
    tokens = set()
    for line in added:
        tokens.update(re.findall(r"[A-Za-z_][A-Za-z0-9_]{4,}", line))
        for pair in re.findall(r"\"([^\"\n]{6,})\"|'([^'\n]{6,})'", line):
            tokens.update(s for s in pair if s)
    corpus = []
    for p in public.rglob("*"):
        if p.is_file() and p.name != "task.md" and p.suffix in {".py", ".md", ".rst", ".txt", ".toml", ".cfg",
                                                                ".sql", ".json", ".yml", ".yaml"}:
            corpus.append(p.read_text(encoding="utf-8", errors="replace"))
    task_text = (public / "task.md").read_text(encoding="utf-8")
    parent_text = "\n".join(corpus)
    new_only = sorted(t for t in tokens if t not in parent_text and t not in removed)
    # Plain lowercase words (from comments and docstrings) are not leaks; identifiers and literals are.
    new_only = [t for t in new_only if not re.fullmatch(r"[a-z]+", t)]
    hits = sorted(t for t in new_only if t in task_text)
    return {"fix_only_tokens": len(new_only), "tokens_found_in_public": hits,
            "passed": not hits}


def catalogue_scan(task: dict, issue: dict) -> dict:
    needles = {task["repo"], issue["issue_url"], issue["pr_url"], task["fix"][:10],
               f"{task['repo']}/issues/{task['issue']}", f"{task['repo']}/pull/{task['pr']}"}
    if task.get("catalogue_short_name", True):          # off only where the name is a plain word ("parse")
        needles.add(task["repo"].split("/")[1])
    hits = []
    for p in (ROOT / "Knowledge").rglob("*"):
        if p.is_file() and p.suffix in {".json", ".md"}:
            text = p.read_text(encoding="utf-8", errors="replace").lower()
            for n in needles:
                if n.lower() in text:
                    hits.append({"file": p.relative_to(ROOT).as_posix(), "needle": n})
    return {"needles": sorted(needles), "hits": hits, "passed": not hits}


def build(task: dict, clones: Path, cutoff: str, calibrate_it: bool) -> dict:
    repo = clones / task["repo"].replace("/", "_")
    fix = task["fix"]
    parent = git(repo, "rev-parse", f"{fix}^1").strip()
    committed = git(repo, "show", "-s", "--format=%cI", fix).strip()
    authored = git(repo, "show", "-s", "--format=%aI", fix).strip()
    issue = fetch_issue(task)
    dates_ok = min(committed[:10], (issue["pr_merged_at"] or "")[:10]) >= cutoff
    if issue["pr_merge_commit"] != fix:
        raise SystemExit(f"{task['id']}: PR merge commit {issue['pr_merge_commit']} is not {fix}")
    changes = [l.split("\t") for l in git(repo, "diff", "--name-status", "--no-renames", parent, fix).splitlines()]
    deleted = [c[1] for c in changes if c[0] == "D"]
    changed = [c[1] for c in changes if c[0] in ("A", "M")]
    test_files = [p for p in changed if is_test(p)]
    other_files = [p for p in changed if not is_test(p)]
    src_files = [p for p in other_files if p.endswith(".py")]

    fdir = FIXTURES / task["id"]
    if fdir.exists():
        shutil.rmtree(fdir)
    public, hidden = fdir / "public", fdir / "hidden"
    public.mkdir(parents=True)
    export_tree(repo, parent, public)
    for rel, content in task.get("stubs", {}).items():
        write_file(public / rel, content)
    title = task.get("title", issue["title"])
    text, removed = redact(title, issue["body"], task["redact"])
    if title != issue["title"]:
        removed.insert(0, {"replaced_title": issue["title"], "with": title})
    write_file(public / "task.md", text)
    runner_config = {"image": IMAGE, "pythonpath": task["pythonpath"], "paths": task["public"]["paths"],
                     "deselect": task["public"]["deselect"], "ignore": task["public"]["ignore"], "timeout_seconds": 110}
    runner = (HERE / "public_runner_template.py").read_text(encoding="utf-8").replace("__CONFIG__", repr(runner_config))
    write_file(public / ".eg-fixture" / "run_tests.py", runner)
    for p in other_files:
        write_file(hidden / "reference" / p, git(repo, "show", f"{fix}:{p}", binary=True))
    for p in test_files:
        write_file(hidden / "tests-overlay" / p, git(repo, "show", f"{fix}:{p}", binary=True))
    shutil.copyfile(HERE / "grader_template.py", hidden / "grade.py")
    targets = [p for p in test_files if p.endswith(".py") and p.rsplit("/", 1)[-1].startswith("test")]
    targets += task.get("extra_regression", [])
    write_file(hidden / "task-provenance.json", json.dumps({
        "fixture": task["id"], "repo": task["repo"], "licence": task["licence"], "issue_url": issue["issue_url"],
        "issue_created_at": issue["created_at"], "pr_url": issue["pr_url"], "pr_merged_at": issue["pr_merged_at"],
        "fix_commit": fix, "fix_committed_at": committed, "fix_authored_at": authored, "parent_commit": parent,
        "cutoff": cutoff, "dates_after_cutoff": dates_ok, "issue_title": issue["title"],
        "task_text_removals": removed, "changed_files": changed, "deleted_files": deleted,
        "stub_files": sorted(task.get("stubs", {}))}, indent=1, ensure_ascii=False) + "\n")

    record = {"fixture": task["id"], "repo": task["repo"], "licence": task["licence"], "issue": task["issue"],
              "fix_commit": fix, "parent_commit": parent, "fix_committed_at": committed,
              "pr_merged_at": issue["pr_merged_at"], "dates_after_cutoff": dates_ok, "deleted_files": deleted,
              "targets": targets, "task_text_chars": len(text), "task_text_removals": len(removed)}
    record["history_squash"] = {"passed": not any(p.name == ".git" for p in public.rglob(".git")),
                                "note": "public/ is a git archive of the parent: no .git, no remote, no tags, no later objects"}
    record["leak_scan"] = leak_scan(repo, parent, fix, src_files, public)
    record["catalogue_scan"] = catalogue_scan(task, issue)
    if calibrate_it:
        reg_files = [p for p in targets]
        cal = calibrate(task, public, hidden, targets, reg_files)
        req = [d for d in cal["dimensions"] if d["kind"] == "required"]
        reg = [d for d in cal["dimensions"] if d["kind"] == "regression"]
        grader_config = {"fixture": task["id"], "image": IMAGE, "image_id": image_id(),
                         "pythonpath": task["pythonpath"], "targets": targets,
                         "deselect": task.get("grader_deselect", []),
                         "timeout_seconds": 110, "dimensions": cal["dimensions"]}
        write_file(hidden / "grader-config.json", json.dumps(grader_config, indent=1) + "\n")
        starter = round(100.0 * len(reg) / (len(reg) + len(req)), 2) if (req or reg) else 0.0
        record["calibration"] = {k: v for k, v in cal.items() if k != "dimensions"} | {
            "required_dimensions": [d["id"] for d in req], "regression_dimensions": [d["id"] for d in reg],
            "required_tests": sum(len(d["tests"]) for d in req), "regression_tests": sum(len(d["tests"]) for d in reg),
            "expected_starter_score": starter}
        record["light_admission_build_checks"] = {
            "required_behaviours_present": bool(req), "regression_dimension_present": bool(reg),
            "dates_after_cutoff": dates_ok, "no_deleted_files": not deleted,
            "leak_scan": record["leak_scan"]["passed"], "catalogue_scan": record["catalogue_scan"]["passed"],
            "history_squash": record["history_squash"]["passed"]}
        upsert_catalog(task, starter)
    record["built_at"] = datetime.now(timezone.utc).isoformat()
    write_file(HERE / "admission" / f"{task['id']}.json", json.dumps(record, indent=1, ensure_ascii=False) + "\n")
    return record


def upsert_catalog(task: dict, starter: float) -> None:
    """Add or replace this task's one-line entry, keeping every other byte of the hand-formatted catalog."""
    entry = {"id": task["id"], "public_path": f"Evals/fixtures/{task['id']}/public",
             "hidden_grader": f"Evals/fixtures/{task['id']}/hidden/grade.py", "task_file": "task.md",
             "public_test": ["python", ".eg-fixture/run_tests.py"],
             "categories": ["foreign", "outcome-measurement-s0", "post-cutoff-fix", task["repo"]],
             "starter_expected_max_score": math.ceil(starter * 100) / 100, "reference_expected_score": 100,
             # Each phase runs a test suite in the grader container; validate with -PhaseTimeoutSeconds 120.
             "phase_timeout_seconds": 120}
    text = CATALOG.read_text(encoding="utf-8")
    lines = text.replace("\r\n", "\n").rstrip("\n").split("\n")
    foreign = {}
    kept = []
    for line in lines:
        body = line.strip().rstrip(",")
        if body.startswith('{ "id": "foreign-') or body.startswith('{"id": "foreign-'):
            item = json.loads(body)
            foreign[item["id"]] = item
        else:
            kept.append(line)
    foreign[task["id"]] = entry
    close = len(kept) - 1 - kept[::-1].index("  ]")
    if not kept[close - 1].rstrip().endswith(","):
        kept[close - 1] = kept[close - 1].rstrip() + ","
    order = [t["id"] for t in json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]]
    ids = sorted(foreign, key=lambda i: order.index(i) if i in order else len(order))
    new = ["    " + json.dumps(foreign[i], ensure_ascii=False) + ("," if n < len(ids) - 1 else "")
           for n, i in enumerate(ids)]
    out = kept[:close] + new + kept[close:]
    CATALOG.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")
    json.loads(CATALOG.read_text(encoding="utf-8"))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--clones", type=Path, required=True)
    ap.add_argument("--only")
    ap.add_argument("--skip-calibration", action="store_true")
    args = ap.parse_args()
    spec = json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))
    for task in spec["tasks"]:
        if args.only and task["id"] != args.only:
            continue
        rec = build(task, args.clones, spec["cutoff"], not args.skip_calibration)
        cal = rec.get("calibration", {})
        print(json.dumps({"id": rec["fixture"], "dates_ok": rec["dates_after_cutoff"],
                          "leak": rec["leak_scan"]["tokens_found_in_public"], "catalogue_hits": len(rec["catalogue_scan"]["hits"]),
                          "required": cal.get("required_dimensions"), "regression": cal.get("regression_dimensions"),
                          "ref_not_green": len(cal.get("reference_not_green", [])), "parent_mixed": len(cal.get("parent_mixed", [])),
                          "starter": cal.get("expected_starter_score"), "secs": cal.get("parent_run_seconds")}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
