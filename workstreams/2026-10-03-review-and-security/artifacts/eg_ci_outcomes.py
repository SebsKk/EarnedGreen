#!/usr/bin/env python3
"""Ongoing measure for Earned Green checks: what they block, and what they make people fix.

Read only. Uses the GitHub CLI (`gh api`, the caller's own login) and local hook logs. No paid
calls, no writes anywhere except the --out folder.

    python -B eg_ci_outcomes.py --out <folder> [--org Hermes-Intelligence] [--repo NAME ...]
                                [--workflow eg-ci.yml --workflow eg-required.yml] [--since 2026-10-01]
                                [--hook-log PATH ...] [--max-runs 300]

What it counts, per repository:
  1. CI: every run of the Earned Green workflows (default: eg-ci.yml, the installed workflow whose
     job is eg-required, and eg-required.yml), and per CHECK its outcome. The check steps run with
     continue-on-error, so the jobs API reports them all as success; the real outcome of each check
     is the "<NAME>: <outcome>" line the Verdict step prints (INSTALL, TESTS, TYPES, LINT, SECRETS,
     DEPS, SAST, MIGRATIONS, EGSECRETS, INTEGRITY, REDBASE, CLIENTIDS, DEPNAMES). The script reads
     that job log (GitHub keeps logs about 90 days; older runs show "log expired or unavailable").
  2. Red to green: within one pull request (or one branch when a run has no pull request), a
     check that failed on a run and succeeded on a LATER run. That is a check that made someone
     change something. Per check.
  3. Ended red: pull requests whose LAST run still had a failed check. Split into
     merged anyway, merged with an override label (default test-change-approved), and not merged.
  4. Local hooks: lines of hook-events.jsonl ({time, hook, decision, rule, repo, reason}), counted
     per repo, hook, decision (block, ask, warn, skip, override ...) and ISO week. Default path:
     $EG_HOOK_LOG, else ~/.earned-green/hook-events.jsonl. These files are per machine; pass each
     machine's file with --hook-log to combine them.

Output: <out>/eg-outcomes.json (everything) and <out>/eg-steps.csv (one row per run and check).
Repositories without the workflow are listed under "no_workflow", not silently dropped.
Exit 0 on success, 2 when gh is missing or not logged in.
"""
from __future__ import annotations

import argparse
import collections
import csv
import datetime as dt
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
OVERRIDE_LABELS = {"test-change-approved"}


def gh(path: str) -> dict:
    """One GET through the caller's gh login. Read only: no method other than GET is ever used."""
    r = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github+json", path],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(f"gh api {path}: {r.stderr.strip()[:300]}")
    out = r.stdout.strip()
    return json.loads(out) if out else {}


VERDICT_LINE = re.compile(r"^\S+Z ([A-Z_]+): (success|failure|cancelled|skipped|not run)\b")


def verdict_outcomes(org: str, repo: str, job_id: int) -> dict:
    """Per check outcome from the Verdict step's own lines in the job log (a GET, read only)."""
    r = subprocess.run(["gh", "api", "--allow-escape-sequences", f"repos/{org}/{repo}/actions/jobs/{job_id}/logs"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        return {"_log": "log expired or unavailable"}
    found = {}
    for line in r.stdout.splitlines():
        m = VERDICT_LINE.match(line.strip())
        if m:
            found[m.group(1)] = m.group(2)
    return found or {"_log": "no Verdict lines"}


def repo_list(org: str) -> list[str]:
    r = subprocess.run(["gh", "repo", "list", org, "--limit", "500", "--json", "name,isArchived"],
                       capture_output=True, text=True, encoding="utf-8")
    if r.returncode != 0:
        raise RuntimeError(r.stderr.strip()[:300])
    return sorted(x["name"] for x in json.loads(r.stdout) if not x["isArchived"])


def collect_repo(org: str, repo: str, workflow: str, since: str | None, max_runs: int) -> dict:
    q = f"repos/{org}/{repo}/actions/workflows/{workflow}/runs?per_page=100"
    if since:
        q += f"&created=%3E%3D{since}"
    try:
        data = gh(q)
    except RuntimeError as e:
        if "404" in str(e) or "Not Found" in str(e):
            return {"repo": repo, "has_workflow": False}
        raise
    runs = (data.get("workflow_runs") or [])[:max_runs]
    rows, by_group = [], collections.defaultdict(list)
    for run in runs:
        jobs = gh(f"repos/{org}/{repo}/actions/runs/{run['id']}/jobs?per_page=100").get("jobs", [])
        steps, checks = {}, {}
        for job in jobs:
            names = [s["name"] for s in job.get("steps", [])]
            for s in job.get("steps", []):
                steps[s["name"]] = s.get("conclusion") or s.get("status")
            if "Verdict" in names:
                checks.update(verdict_outcomes(org, repo, job["id"]))
        prs = [p["number"] for p in run.get("pull_requests") or []]
        group = f"pr#{prs[0]}" if prs else f"branch:{run.get('head_branch')}"
        rec = dict(run_id=run["id"], created_at=run["created_at"], event=run.get("event"),
                   branch=run.get("head_branch"), sha=run.get("head_sha", "")[:12], pr=prs[0] if prs else None,
                   conclusion=run.get("conclusion"), steps=steps, checks=checks, group=group)
        rows.append(rec)
        by_group[group].append(rec)
    check_outcomes = collections.defaultdict(collections.Counter)
    for r in rows:
        for name, c in r["checks"].items():
            check_outcomes[name][c or "none"] += 1
    red_to_green = collections.Counter()
    ended_red = []
    for group, rs in by_group.items():
        rs.sort(key=lambda r: r["created_at"])
        for i, r in enumerate(rs):
            for name, c in r["checks"].items():
                if c == "failure" and any(later["checks"].get(name) == "success" for later in rs[i + 1:]):
                    red_to_green[name] += 1
        last = rs[-1]
        failed = [n for n, c in last["checks"].items() if c == "failure"]
        if failed and last["pr"]:
            pr = gh(f"repos/{org}/{repo}/pulls/{last['pr']}")
            labels = {l["name"] for l in pr.get("labels", [])}
            ended_red.append(dict(pr=last["pr"], failed_checks=failed, merged=bool(pr.get("merged_at")),
                                  override_label=sorted(labels & OVERRIDE_LABELS)))
    return {"repo": repo, "has_workflow": True, "runs": len(rows),
            "run_conclusions": dict(collections.Counter(r["conclusion"] for r in rows)),
            "check_outcomes": {k: dict(v) for k, v in check_outcomes.items()},
            "red_to_green_by_check": dict(red_to_green),
            "ended_red": ended_red, "run_rows": rows}


def hook_counts(paths: list[Path]) -> dict:
    counts = collections.Counter()
    bad = 0
    for p in paths:
        if not p.exists():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            try:
                e = json.loads(line)
                t = dt.datetime.strptime(e["time"][:10], "%Y-%m-%d")
                week = f"{t.isocalendar()[0]}-W{t.isocalendar()[1]:02d}"
                counts[(e.get("repo") or "?", e.get("hook") or "?", e.get("decision") or "?", week)] += 1
            except Exception:
                bad += 1
    return {"files": [str(p) for p in paths if p.exists()], "unparseable_lines": bad,
            "counts": [dict(repo=k[0], hook=k[1], decision=k[2], week=k[3], n=n) for k, n in sorted(counts.items())]}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--org", default="Hermes-Intelligence")
    ap.add_argument("--repo", action="append", default=[])
    ap.add_argument("--workflow", action="append", default=[])
    ap.add_argument("--since")
    ap.add_argument("--max-runs", type=int, default=300)
    ap.add_argument("--hook-log", action="append", default=[])
    a = ap.parse_args()
    if subprocess.run(["gh", "auth", "status"], capture_output=True).returncode != 0:
        print("gh is missing or not logged in", file=sys.stderr)
        return 2
    repos = a.repo or repo_list(a.org)
    workflows = a.workflow or ["eg-ci.yml", "eg-required.yml"]
    results, no_wf = [], []
    for r in repos:
        found = False
        for wf in workflows:
            res = collect_repo(a.org, r, wf, a.since, a.max_runs)
            if not res["has_workflow"]:
                continue
            found = True
            res["workflow"] = wf
            results.append(res)
            print(f"{r} [{wf}]: {res['runs']} runs, red->green {sum(res['red_to_green_by_check'].values())}, "
                  f"ended red {len(res['ended_red'])}")
        if not found:
            no_wf.append(r)
            print(f"{r}: no Earned Green workflow")
    logs = [Path(p) for p in a.hook_log] or [Path(os.environ.get("EG_HOOK_LOG") or Path.home() / ".earned-green" / "hook-events.jsonl")]
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    report = {"generated_at": dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%SZ"), "org": a.org,
              "workflows": workflows, "since": a.since, "repos": results, "no_workflow": no_wf,
              "hooks": hook_counts(logs)}
    (out / "eg-outcomes.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    with open(out / "eg-checks.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["repo", "workflow", "run_id", "created_at", "event", "pr", "branch", "sha", "run_conclusion", "check", "outcome"])
        for res in results:
            for r in res["run_rows"]:
                for name, c in r["checks"].items():
                    w.writerow([res["repo"], res["workflow"], r["run_id"], r["created_at"], r["event"], r["pr"], r["branch"], r["sha"],
                                r["conclusion"], name, c])
    print(f"wrote {out / 'eg-outcomes.json'} and {out / 'eg-checks.csv'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
