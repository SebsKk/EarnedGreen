"""Facts of one eg run: wall time, billed minutes (each job rounded up to a whole minute), verdict rows, step
times, test selection line, annotations. usage: python run_facts.py <repo> <run id> [--json out]"""
import json
import math
import re
import subprocess
import sys
from datetime import datetime

ORG = "Hermes-Intelligence"
ROWS = ("INSTALL", "TESTS", "TYPES", "LINT", "SECRETS", "DEPS", "SAST", "MIGRATIONS", "EGSECRETS", "INTEGRITY",
        "REDBASE", "CLIENTIDS", "DEPNAMES")


def gh(*args, raw=False):
    done = subprocess.run(["gh", *args], capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stdout if raw else json.loads(done.stdout or "null")


def t(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def facts(repo, rid, attempt=None):
    base = f"repos/{ORG}/{repo}/actions/runs/{rid}" + (f"/attempts/{attempt}" if attempt else "")
    run = gh("api", base)
    jobs = gh("api", f"{base}/jobs")["jobs"]
    attempt = run.get("run_attempt", 1)
    out = {"repo": repo, "run": rid, "attempt": attempt, "url": run["html_url"], "event": run["event"],
           "head_sha": run["head_sha"][:7], "conclusion": run["conclusion"],
           "wall_s": int((t(run["updated_at"]) - t(run["run_started_at"])).total_seconds()), "jobs": []}
    billed = 0
    for j in jobs:
        if not j.get("completed_at") or not j.get("started_at"):
            continue
        d = (t(j["completed_at"]) - t(j["started_at"])).total_seconds()
        billed += max(1, math.ceil(d / 60))
        steps = {s["name"][:40]: int((t(s["completed_at"]) - t(s["started_at"])).total_seconds())
                 for s in j["steps"] if s.get("started_at") and s.get("completed_at")}
        log = gh("api", "--allow-escape-sequences", f"repos/{ORG}/{repo}/actions/jobs/{j['id']}/logs", raw=True)
        rows = {}
        for line in log.splitlines():
            m = re.search(r"Z (" + "|".join(ROWS) + r"): (success|failure|skipped|cancelled|not run|NOT CHECKED|SKIPPED)\b(.*)$", line)
            if m:
                rows[m.group(1)] = m.group(2)
        log = chr(10).join(l for l in log.splitlines() if chr(27) + "[36;1m" not in l)
        sel = [re.sub(r"^\S+Z ", "", l) for l in log.splitlines() if "test selection: " in l or "eg test selection:" in l]
        cache = [re.sub(r"^\S+Z ", "", l) for l in log.splitlines()
                 if re.search(r"Cache restored from key|Cache not found|Cache saved with key", l)]
        docs = [re.sub(r"^\S+Z ", "", l) for l in log.splitlines() if "docs only fast path:" in l]
        inline = [re.sub(r"^\S+Z ", "", l) for l in log.splitlines() if l.split("Z ", 1)[-1].startswith("inline results:")]
        ann = gh("api", f"repos/{ORG}/{repo}/check-runs/{j['id']}/annotations?per_page=100") or []
        out["jobs"].append({"name": j["name"], "conclusion": j["conclusion"], "seconds": int(d), "steps": steps,
                            "verdict": rows, "selection": sel[:3], "cache": cache[:4], "docs": docs[:1],
                            "inline": inline[:1],
                            "annotations": [{"level": a["annotation_level"], "path": a["path"], "line": a["start_line"],
                                             "title": a.get("title"), "message": a["message"][:160]} for a in ann]})
    out["billed_min"] = billed
    return out


if __name__ == "__main__":
    att = next((a.split("=", 1)[1] for a in sys.argv if a.startswith("--attempt=")), None)
    data = facts(sys.argv[1], sys.argv[2], att)
    if "--json" in sys.argv:
        open(sys.argv[sys.argv.index("--json") + 1], "w", encoding="utf-8").write(json.dumps(data, indent=2))
    j = data["jobs"][0] if data["jobs"] else {}
    print(f"{data['repo']} run {data['run']} att {data['attempt']} {data['event']} {data['conclusion']} wall {data['wall_s']}s "
          f"billed {data['billed_min']}m")
    for job in data["jobs"]:
        print(" job", job["name"], job["conclusion"], job["seconds"], "s")
        print("  verdict", job["verdict"])
        print("  steps", {k: v for k, v in job["steps"].items() if v >= 2})
        for key in ("selection", "cache", "docs", "inline"):
            if job[key]:
                print(" ", key, job[key])
        print("  annotations", len(job["annotations"]), [(a["level"], a["path"], a["line"]) for a in job["annotations"]][:12])
