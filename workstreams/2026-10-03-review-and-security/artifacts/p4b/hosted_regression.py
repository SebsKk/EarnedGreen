#!/usr/bin/env python3
"""P4b hosted regression: the knowledge layer's hosted baseline, rerun on bundles served locally.

    python -B hosted_regression.py <scratch folder> <control-src folder> [--out report.json]

Two bundles are built in <scratch folder> from one snapshot of the checkout (copies made with make_copy.py
--no-drafts):
  after     the checkout as it is (P4b in)
  control   the same, with the code files P4b changed put back as they were before P4b (from <control-src>,
            saved before the first edit), awbp/repo_setup.py removed, and `knowledge ack tool-mcp-server` run in
            that copy so the card's section hashes match the old code again
Each bundle is served by its own eg_service.py on a free loopback port, and the knowledge layer's
hosted_baseline.py (workstreams/2026-09-27-agent-knowledge-layer/artifacts/keep-review/hosted-baseline, not
edited) runs against it with --compare baseline-answers.json. The baseline script stops with "tools listed by
GET /tools but not called" for a tool it does not know; this wrapper catches exactly that, for eg_repo_setup only,
and then makes the new tool's calls (labels repo_setup/...), so every earlier call is made unchanged. Every service
is stopped and checked gone by PID.

Each answer that differs from the baseline is put in one of two sets: P4b (after differs from control) or earlier
changes (control differs from the baseline); an answer in both is broken down field by field.
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
BASELINE_DIR = REPO / "workstreams" / "2026-09-27-agent-knowledge-layer" / "artifacts" / "keep-review" / "hosted-baseline"
P4B_CODE = ["awbp/mcp_server.py", "awbp/eg_service.py", "awbp/knowledge.py", "awbp/ci_templates.py"]

REPO_SETUP_CALLS = [
    ("repo_setup/empty", {"target_path": "/home/dev/app", "earned_green_path": "/home/dev/EarnedGreen",
                          "git": {"state": "clone", "hooks_dir": ".git/hooks"}}),
    ("repo_setup/imports-and-settings", {
        "target_path": "/home/dev/svc", "earned_green_path": "/home/dev/EarnedGreen",
        "files": [{"path": "CLAUDE.md", "content": "# rules\n@AGENTS.md\n"},
                  {"path": ".claude/settings.json", "content": "{\"permissions\": {}}\n"},
                  {"path": "pyproject.toml", "content": "[project]\ndependencies = ['fastapi']\n"}],
        "git": {"state": "clone", "hooks_dir": ".git/hooks"}}),
    ("repo_setup/no-clone-named", {"target_path": "/home/dev/app"}),
    ("repo_setup/error/page-past-end", {"page": 99}),
]


def load_baseline_module():
    spec = importlib.util.spec_from_file_location("hosted_baseline", BASELINE_DIR / "hosted_baseline.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def patched_run(module):
    original = module.run

    def run(client):
        try:
            original(client)
        except SystemExit as exc:
            if "not called" not in str(exc) or "['eg_repo_setup']" not in str(exc):
                raise
        names = [x["name"] for x in (next(r for r in client.records if r["label"] == "tools")["response"].get("tools") or [])]
        if "eg_repo_setup" in names:
            for label, args in REPO_SETUP_CALLS:
                first = client.tool(f"{label}/page1", "eg_repo_setup", args)
                pages = int(((first.get("result") or {}).get("pages")) or 1)
                for page in range(2, pages + 1):
                    client.tool(f"{label}/page{page}", "eg_repo_setup", dict(args, page=page))
    return run


def pid_alive(pid: int) -> bool:
    if os.name == "nt":
        r = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in r.stdout
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def build(copy: Path, out: Path) -> None:
    r = subprocess.run([sys.executable, "-B", str(copy / "awbp" / "awbp.py"), "knowledge", "bundle", "--out", str(out)],
                       cwd=str(copy), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    if r.returncode != 0:
        raise SystemExit(f"bundle build failed in {copy}: {r.stdout[-500:]} {r.stderr[-500:]}")


def serve_and_record(bundle: Path, out_json: Path, cwd: Path) -> dict:
    module = load_baseline_module()
    module.run = patched_run(module)
    proc = subprocess.Popen([sys.executable, "-B", str(bundle / "awbp" / "eg_service.py"), "--port", "0"],
                            cwd=str(cwd), stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    line = proc.stdout.readline()
    if "http://" not in line:
        proc.kill()
        raise SystemExit(f"the service did not start: {line} {proc.stderr.read()[-400:]}")
    url = "http://" + line.strip().split("http://", 1)[1]
    try:
        code = module.main(["--base-url", url, "--out", str(out_json), "--compare",
                            str(BASELINE_DIR / "baseline-answers.json")])
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=30)
        time.sleep(1)
    return {"pid": proc.pid, "gone_by_pid": not pid_alive(proc.pid), "compare_exit": code, "url": url}


def field_diffs(a, b, path=""):
    """Paths of leaves that differ between two JSON values (lists compared by index)."""
    if isinstance(a, dict) and isinstance(b, dict):
        out = []
        for k in sorted(set(a) | set(b)):
            if k in ("latency_ms", "recorded_at"):
                continue
            out += field_diffs(a.get(k), b.get(k), f"{path}.{k}")
        return out
    if isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        out = []
        for i, (x, y) in enumerate(zip(a, b)):
            out += field_diffs(x, y, f"{path}[{i}]")
        return out
    return [] if a == b else [path or "(root)"]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scratch")
    ap.add_argument("control_src")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    scratch = Path(a.scratch).resolve()
    work = scratch / "hosted"
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    make = HERE / "make_copy.py"
    for label in ("after", "control"):
        r = subprocess.run([sys.executable, "-B", str(make), str(work / f"src-{label}"), "--no-drafts"],
                           capture_output=True, text=True)
        if r.returncode != 0:
            raise SystemExit(r.stderr)
    control = work / "src-control"
    for rel in P4B_CODE:
        shutil.copyfile(Path(a.control_src) / rel, control / rel)
    (control / "awbp" / "repo_setup.py").unlink()
    r = subprocess.run([sys.executable, "-B", str(control / "awbp" / "awbp.py"), "knowledge", "ack", "tool-mcp-server"],
                       cwd=str(control), capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit(f"ack in the control copy failed: {r.stdout[-300:]} {r.stderr[-300:]}")
    runs = {}
    for label in ("after", "control"):
        build(work / f"src-{label}", work / f"bundle-{label}")
        runs[label] = serve_and_record(work / f"bundle-{label}", work / f"answers-{label}.json", work)
        print(f"{label}: service pid {runs[label]['pid']} gone by PID check: {runs[label]['gone_by_pid']}")
    baseline = {r["label"]: r for r in json.loads((BASELINE_DIR / "baseline-answers.json").read_text(encoding="utf-8"))["records"]}
    after = {r["label"]: r for r in json.loads((work / "answers-after.json").read_text(encoding="utf-8"))["records"]}
    ctrl = {r["label"]: r for r in json.loads((work / "answers-control.json").read_text(encoding="utf-8"))["records"]}
    classes = {"p4b_only": {}, "earlier_only": {}, "both": {}, "new_p4b": [], "missing": []}
    for label in sorted(set(baseline) | set(after)):
        if label not in after:
            if label in ctrl:
                classes["missing"].append(label)
            else:
                classes["earlier_only"][label] = ["(gone in control too)"]
            continue
        if label not in baseline:
            if label in ctrl:
                classes["earlier_only"][label] = ["(new in control too)"]
            else:
                classes["new_p4b"].append(label)
            continue
        mine = field_diffs(ctrl.get(label), after[label]) if label in ctrl else ["(not in control)"]
        earlier = field_diffs(baseline[label], ctrl[label]) if label in ctrl else []
        total = field_diffs(baseline[label], after[label])
        if not total:
            continue
        if mine and earlier:
            classes["both"][label] = {"p4b": mine[:12], "earlier": earlier[:12],
                                      "unexplained": sorted(set(total) - set(mine) - set(earlier))[:12]}
        elif mine:
            classes["p4b_only"][label] = mine[:12]
        else:
            classes["earlier_only"][label] = earlier[:12]
    unexplained = {k: v["unexplained"] for k, v in classes["both"].items() if v["unexplained"]}
    report = {"runs": runs, "differs_from_baseline": sum(1 for lab in after if lab in baseline and
                                                         field_diffs(baseline[lab], after[lab])),
              "classes": classes, "unexplained": unexplained,
              "control_vs_after_labels": sorted(set(after) ^ set(ctrl))}
    print(json.dumps({"p4b_only": classes["p4b_only"], "new_p4b": classes["new_p4b"],
                      "both": {k: v["p4b"] for k, v in classes["both"].items()},
                      "earlier_only_count": len(classes["earlier_only"]), "missing": classes["missing"],
                      "unexplained": unexplained}, indent=1)[:6000])
    if a.out:
        Path(a.out).write_text(json.dumps(report, indent=1), encoding="utf-8", newline="\n")
    ok = all(r["gone_by_pid"] for r in runs.values()) and not unexplained and not classes["missing"]
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
