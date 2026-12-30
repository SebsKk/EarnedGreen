"""(Copied unchanged from the 0.7.4 package for 0.7.5.) Run the verification battery on one scratch copy of Earned Green (copied from the 0.7.2 package, which
copied it from 0.7.0; release 0.7.3 added --shard and --evals so each call stays under a tool time limit; copied
unchanged into the 0.7.4 package).

    python -B run_verify.py <copy-root> <label> <out-dir> [--only awbp|evals|all] [--runner auto|run_all|files]
                            [--shard K/N] [--evals name,name]

--shard K/N runs the suites whose index in name order modulo N is K and writes <label>-awbp-suites-K.json;
release_evals.py merges every shard file of a label. --evals runs only the named Evals jobs (the knowledge
check is the job named knowledge-check).

Every child process runs with a sandboxed home (USERPROFILE/HOME), TEMP/TMP, LOCALAPPDATA,
APPDATA and AWBP_ANCHOR_DIR inside the scratch folder (B4_SCRATCH, else this file's folder;
never inside the repository), so nothing is written to the real home or the real
repository. PYTHONUSERBASE keeps pointing at the real user site (read only), so pytest's
own dependencies import as they do for the user. Results go to <out-dir>/<label>-*.json|txt.

The awbp suites run as the copy's own awbp/tests/run_all.py runs them when it exists (--runner
auto, the default since the org-readiness round, B3c: its sandbox_env, kill and judge rules per suite, each
in a fresh sandbox, SKIP allowed with a stated reason; see awbp_suites_run_all), else file by
file as B3 and B3b ran them (--runner files).
"""
from __future__ import annotations

import importlib.util
import json
import os
import re
import shutil
import site
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.dont_write_bytecode = True
SCRATCH = Path(os.environ.get("B4_SCRATCH") or Path(__file__).resolve().parent).resolve()
REPO = Path(__file__).resolve().parents[4]
if SCRATCH == REPO or REPO in SCRATCH.parents:
    raise SystemExit(f"refusing to sandbox inside the repository: set B4_SCRATCH to a scratch folder ({SCRATCH})")
REAL_USERBASE = os.environ.get("PYTHONUSERBASE") or site.getuserbase()
# Per-suite sandboxes: short, because a suite nesting its own temp folders (test_org_tests_portability
# runs run_all inside a copy inside TEMP) made a grandchild's CreateProcess spin at 100% CPU with its
# child suspended once the per-suite TEMP passed about 140 characters here (151: hang; 139: 2 s pass).
SUITE_BOXES = Path(os.environ.get("B4_SUITE_BOXES") or SCRATCH).resolve()
if SUITE_BOXES == REPO or REPO in SUITE_BOXES.parents:
    raise SystemExit(f"refusing suite sandboxes inside the repository ({SUITE_BOXES})")


def sandbox_dirs(label: str) -> tuple[Path, Path, Path]:
    """home, temp and anchor folders for a label. Short and of equal length for base and payload:
    Windows refuses a working directory longer than MAX_PATH, and a suite that nests folders in TEMP
    (test-security-hooks' broken layouts) otherwise fails on the longer label only."""
    key = {"base": "b", "payload": "p"}.get(label, label)
    return SCRATCH / f"h{key}", SCRATCH / f"t{key}", SCRATCH / f"a{key}"


def env_for(label: str) -> dict:
    home, tmp, anchors = sandbox_dirs(label)
    local, roaming = home / "AppData" / "Local", home / "AppData" / "Roaming"
    for d in (home, tmp, anchors, local, roaming):
        d.mkdir(parents=True, exist_ok=True)
    real_gitconfig = Path(os.environ.get("USERPROFILE", "")) / ".gitconfig"
    if real_gitconfig.exists() and not (home / ".gitconfig").exists():
        shutil.copyfile(real_gitconfig, home / ".gitconfig")
    e = dict(os.environ)
    e.update({"USERPROFILE": str(home), "HOME": str(home), "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp),
              "LOCALAPPDATA": str(local), "APPDATA": str(roaming), "PYTHONUSERBASE": REAL_USERBASE,
              "AWBP_ANCHOR_DIR": str(anchors), "PYTHONDONTWRITEBYTECODE": "1",
              "HOMEDRIVE": str(home)[:2], "HOMEPATH": str(home)[2:]})
    return e


SUMMARY = re.compile(r"(\d+)\s+passed,\s+(\d+)\s+failed")


def run(cmd, cwd, env, timeout):
    t0 = time.time()
    try:
        p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return p.returncode, p.stdout, p.stderr, round(time.time() - t0, 1)
    except subprocess.TimeoutExpired as ex:
        return "timeout", (ex.stdout or "") if isinstance(ex.stdout, str) else "", "", round(time.time() - t0, 1)


def awbp_suites(root: Path, label: str, out: Path, runner: str = "auto", shard: str | None = None) -> dict:
    run_all = root / "awbp" / "tests" / "run_all.py"
    if runner == "run_all" or (runner == "auto" and run_all.is_file()):
        return awbp_suites_run_all(root, label, out, shard=shard)
    return awbp_suites_by_file(root, label, out)


def load_run_all(root: Path):
    """The copy's own awbp/tests/run_all.py as a module (it only defines functions at import)."""
    spec = importlib.util.spec_from_file_location("eg_run_all_" + re.sub(r"\W", "_", str(root))[-40:],
                                                  root / "awbp" / "tests" / "run_all.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def awbp_suites_run_all(root: Path, label: str, out: Path, jobs: int = 8, shard: str | None = None) -> dict:
    """Every suite as the copy's own awbp/tests/run_all.py runs it (contract C4): the same command
    (this interpreter, -B, the suite's absolute path) from the copy's root, a fresh sandbox per
    suite made by run_all.run_command (HOME/USERPROFILE, TEMP/TMP/TMPDIR and AWBP_ANCHOR_DIR, removed
    afterwards; output to a file; the process tree killed on timeout) and run_all.judge's verdict
    (PASS, SKIP with a stated reason, FAIL, CRASH, NO-SUMMARY, TIMEOUT), largest suites first, jobs
    at a time. One difference: each sandbox is <B4_SUITE_BOXES>/<b|p><NN> (run_all.sandbox_env's
    home, tmp and anchors inside it), not run_all's eg-run-all-*/eg-<suite name>-* folders, because
    under this scratch folder those nested names push git and working directories past Windows'
    MAX_PATH (git exit 128, WinError 267) and made one nested process creation hang, which fails
    suites for the path, not for the code. The knowledge row runs in evals() and the tracked-files
    row needs git (a scratch copy has no .git), so both are out."""
    ra = load_run_all(root)
    base_env = env_for(label)
    key = {"base": "b", "payload": "p"}.get(label, label)
    boxes = SUITE_BOXES
    boxes.mkdir(parents=True, exist_ok=True)
    # Shards by name order, so base and payload copies split the same suites even when an edited test file
    # changes size; inside a shard the largest suites start first.
    indexed = list(enumerate(sorted((root / "awbp" / "tests").glob("test_*.py"), key=lambda p: p.name)))
    tag = ""
    if shard:
        k, n = (int(x) for x in shard.split("/"))
        indexed = [(i, s) for i, s in indexed if i % n == k]
        tag = f"-{k}"
    indexed.sort(key=lambda item: -item[1].stat().st_size)
    suites = [s for _, s in indexed]
    progress = out / f"{label}-suites-progress{tag}.jsonl"
    progress.write_text("", encoding="utf-8")
    t0 = time.time()

    def one(item):
        # run_all.run_command, with the sandbox at <boxes>/<b|p><NN> instead of a mkdtemp name
        index, path = item
        box = boxes / f"{key}{index:02d}"
        if box.exists():
            ra._remove(box)
        env = ra.sandbox_env(box, base_env)
        out_path = box / "output.txt"
        start = time.monotonic()
        timed_out, code = False, None
        with open(out_path, "wb") as fh:
            proc = subprocess.Popen([sys.executable, "-B", str(path)], cwd=root, env=env, stdout=fh,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
            try:
                code = proc.wait(timeout=ra.DEFAULT_TIMEOUT)
            except subprocess.TimeoutExpired:
                timed_out = True
                ra._kill_tree(proc)
                try:
                    proc.wait(timeout=30)
                except subprocess.TimeoutExpired:
                    pass
        output = out_path.read_bytes().decode("utf-8", errors="replace")
        removed = ra._remove(box)
        row = ra.judge(path.name, {"output": output, "exit_code": code, "timed_out": timed_out,
                                   "seconds": round(time.monotonic() - start, 2), "timeout": ra.DEFAULT_TIMEOUT,
                                   "sandbox_left": None if removed else str(box)})
        with open(progress, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({k: row.get(k) for k in ("name", "status", "passed", "failed", "seconds")}) + "\n")
        return path.name, row

    with ThreadPoolExecutor(max_workers=jobs) as ex:
        rows = dict(ex.map(one, indexed))
    results = {name: {"exit": r["exit_code"], "status": r["status"], "passed": r["passed"], "failed": r["failed"],
                      "seconds": r["seconds"], "reason": r.get("reason", ""),
                      "tail": (r.get("tail") or "")[-1500:] if r["status"] != "PASS" else "",
                      **({"sandbox_left": r["sandbox_left"]} if r.get("sandbox_left") else {})}
               for name, r in sorted(rows.items())}
    ok = ra.OK_STATUSES
    summary = {"label": label, "root": str(root),
               "runner": "awbp/tests/run_all.py run_command and judge per suite (sandboxes at a short path)",
               "seconds": round(time.time() - t0, 1), "jobs": jobs, "suites": len(results),
               "green": sorted(k for k, v in results.items() if v["status"] in ok),
               "red": sorted(k for k, v in results.items() if v["status"] not in ok),
               "skip": sorted(k for k, v in results.items() if v["status"] == "SKIP"),
               "checks_passed": sum(v["passed"] or 0 for v in results.values()),
               "checks_failed": sum(v["failed"] or 0 for v in results.values()),
               "results": results}
    summary["shard"] = shard
    (out / f"{label}-awbp-suites{tag}.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    (out / f"{label}-run-all-table{tag}.txt").write_text(ra.render(list(rows.values()), summary["seconds"]), encoding="utf-8")
    return summary

def awbp_suites_by_file(root: Path, label: str, out: Path) -> dict:
    env = env_for(label)
    tests = sorted((root / "awbp" / "tests").glob("test_*.py"))

    def one(t: Path):
        code, so, se, dt = run([sys.executable, "-B", f"tests/{t.name}"], root / "awbp", env, 900)
        m = SUMMARY.findall(so or "")
        passed, failed = (int(m[-1][0]), int(m[-1][1])) if m else (None, None)
        fails = [ln.strip() for ln in (so or "").splitlines() if ln.strip().startswith("FAIL")]
        return t.name, {"exit": code, "passed": passed, "failed": failed, "seconds": dt,
                        "fail_lines": fails[:40], "stderr_tail": (se or "")[-1500:] if code not in (0,) else "",
                        "stdout_tail": (so or "")[-1500:] if passed is None else ""}

    with ThreadPoolExecutor(max_workers=6) as ex:
        results = dict(ex.map(one, tests))
    summary = {"label": label, "root": str(root), "suites": len(results),
               "green": sorted(k for k, v in results.items() if v["exit"] == 0),
               "red": sorted(k for k, v in results.items() if v["exit"] != 0),
               "checks_passed": sum(v["passed"] or 0 for v in results.values()),
               "checks_failed": sum(v["failed"] or 0 for v in results.values()),
               "results": results}
    (out / f"{label}-awbp-suites.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def ps(script: Path, args: list[str], root: Path, env: dict, timeout=1200):
    return run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script)] + args,
               root, env, timeout)


def evals(root: Path, label: str, out: Path, names: list[str] | None = None) -> dict:
    env = env_for(label)
    res = {}
    jobs = {
        "run-evals": (root / "Evals/run-evals.ps1", ["-OutputPath", str(out / f"{label}-run-evals.json")]),
        "run-model-routing": (root / "Evals/run-model-routing.ps1", ["-OutputPath", str(out / f"{label}-run-model-routing.json")]),
        "test-runtime-controls": (root / "Evals/test-runtime-controls.ps1", ["-OutputPath", str(out / f"{label}-test-runtime-controls.json")]),
        "test-security-hooks": (root / "Evals/test-security-hooks.ps1", ["-OutputPath", str(out / f"{label}-test-security-hooks.json")]),
        "check-platform-portability": (root / "Evals/tools/check-platform-portability.ps1", ["-Root", str(root), "-OutputPath", str(out / f"{label}-check-platform-portability.json")]),
        "doctor": (root / "tools/doctor.ps1", ["-TargetRepo", str(root), "-Json"]),
    }

    def one(item):
        name, (script, args) = item
        code, so, se, dt = ps(script, args, root, env)
        (out / f"{label}-{name}.stdout.txt").write_text((so or "") + "\n--- stderr ---\n" + (se or ""), encoding="utf-8")
        return name, {"exit": code, "seconds": dt}

    if names:
        jobs = {k: v for k, v in jobs.items() if k in names}
    with ThreadPoolExecutor(max_workers=3) as ex:
        res.update(dict(ex.map(one, jobs.items())))
    if not names or "knowledge-check" in names:
        code, so, se, dt = run([sys.executable, "-B", "awbp/awbp.py", "knowledge", "check"], root, env, 900)
        (out / f"{label}-knowledge-check.txt").write_text(f"exit={code}\n{so}\n--- stderr ---\n{se}", encoding="utf-8")
        res["knowledge-check"] = {"exit": code, "seconds": dt}
    summary_path = out / f"{label}-evals-summary.json"
    old = json.loads(summary_path.read_text(encoding="utf-8")) if summary_path.exists() else {}
    old.update(res)
    summary_path.write_text(json.dumps(old, indent=2), encoding="utf-8")
    return res


if __name__ == "__main__":
    root, label, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
    opts = dict(zip(sys.argv[4::2], sys.argv[5::2]))
    only, runner = opts.get("--only", "all"), opts.get("--runner", "auto")
    names = [n for n in opts.get("--evals", "").split(",") if n] or None
    out.mkdir(parents=True, exist_ok=True)
    if only in ("all", "evals"):
        print(json.dumps(evals(root, label, out, names), indent=1))
    if only in ("all", "awbp"):
        s = awbp_suites(root, label, out, runner, opts.get("--shard"))
        print(json.dumps({k: s[k] for k in ("suites", "green", "red", "checks_passed", "checks_failed") if k in s}, indent=1))

