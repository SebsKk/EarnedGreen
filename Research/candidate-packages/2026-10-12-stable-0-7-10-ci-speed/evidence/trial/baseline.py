import json, math, subprocess, sys, statistics
from datetime import datetime
def gh(*a): return json.loads(subprocess.run(["gh", *a], capture_output=True, text=True, encoding="utf-8").stdout or "null")
def t(s): return datetime.fromisoformat(s.replace("Z", "+00:00"))
out = {}
for repo in sys.argv[1:]:
    runs = gh("run", "list", "-R", f"Hermes-Intelligence/{repo}", "--workflow", "eg-ci.yml", "-L", "40", "--json",
              "databaseId,event,conclusion,headBranch,createdAt,status")
    rows = []
    for r in runs:
        if r["status"] != "completed" or r["headBranch"].startswith("eg/ci-speed") or r["createdAt"] < "2026-10-09T20:00":
            continue
        run = gh("api", f"repos/Hermes-Intelligence/{repo}/actions/runs/{r['databaseId']}")
        jobs = gh("api", f"repos/Hermes-Intelligence/{repo}/actions/runs/{r['databaseId']}/jobs")["jobs"]
        if not jobs or "eg-required.yml@cac87e6" not in json.dumps(run.get("referenced_workflows", [])) and "cac87e6" not in json.dumps(run.get("referenced_workflows", [])):
            continue
        billed = sum(max(1, math.ceil((t(j["completed_at"]) - t(j["started_at"])).total_seconds() / 60)) for j in jobs if j.get("completed_at"))
        wall = int((t(run["updated_at"]) - t(run["run_started_at"])).total_seconds())
        rows.append({"run": r["databaseId"], "event": r["event"], "conclusion": r["conclusion"], "wall_s": wall, "billed_min": billed,
                     "url": run["html_url"], "attempt": run.get("run_attempt")})
        if len(rows) >= 6: break
    out[repo] = rows
    w = [x["wall_s"] for x in rows]
    print(repo, len(rows), "median wall", statistics.median(w) if w else None, [(x["run"], x["event"], x["conclusion"], x["wall_s"], x["billed_min"]) for x in rows])
json.dump(out, open("facts/baseline-079.json", "w"), indent=2)
