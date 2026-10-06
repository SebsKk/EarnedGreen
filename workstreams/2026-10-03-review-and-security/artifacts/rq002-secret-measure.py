#!/usr/bin/env python3
"""RQ-002 secret scan measurement (2026-10-06): one scanner folder (secret_scan.py and secret-patterns.json side by
side) run read only over the local clones of the six Hermes repositories.

  1. current trees: secret_scan --diff <empty tree> --head HEAD --json per repository (the census method of
     history-measurement.md section 4, deviation 7c), blocking findings counted by kind and pattern;
  2. the 60 clean changes of history-measurement.md section 7 (seed 20261005): secret_scan --diff <sha>^ --head <sha>;
  3. the 13 historical secrets (section 6, kind secret): each introducing commit scanned the same way; a row is
     caught when a blocking secret finding sits on an added line whose text the fix later deleted.

Nothing is printed or written but counts, paths, line numbers, pattern names and the scanner's own fingerprints (in
the JSON written to --out, which belongs in a scratch folder). Git is only read (diff, show, rev-parse).

    python -B rq002-secret-measure.py --scanner <folder> --repos <folder holding the clones> --out <file.json>
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
REPOS = ("VextrumBackend", "HermesAirflow", "HermesPortal", "VextrumFrontend", "VextrumDataFlow",
         "ArtificialIntelligence")
HISTORICAL = (  # (row, repo, fix, introducer) from history-measurement.md section 6, kind secret
    (7, "VextrumBackend", "b826942ea", "f1faf7fee"), (8, "VextrumBackend", "b826942ea", "8dafe84de"),
    (9, "VextrumBackend", "b826942ea", "3bd1091e7"), (10, "VextrumBackend", "f0cefe8c2", "e5d1ef8db"),
    (25, "HermesAirflow", "90a8c4cc2", "ce23fbd76"), (26, "HermesAirflow", "90a8c4cc2", "cb52d2f88"),
    (27, "HermesAirflow", "9db6fb273", "ece908ccb"), (28, "HermesAirflow", "9db6fb273", "800009ef3"),
    (29, "HermesAirflow", "9db6fb273", "5b224623a"), (30, "HermesAirflow", "9db6fb273", "4cb014bae"),
    (31, "HermesAirflow", "9db6fb273", "ed81b8afb"), (32, "HermesAirflow", "9db6fb273", "082f77011"),
    (69, "VextrumDataFlow", "d379158a1", "228ecc78c"))


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=repo, capture_output=True, timeout=600)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args[:3])} failed in {repo.name}: {done.stderr.decode('utf-8', 'replace')[:200]}")
    return done.stdout.decode("utf-8", "replace")


def scan(scanner: Path, repo: Path, base: str, head: str) -> dict:
    done = subprocess.run([sys.executable, "-B", str(scanner / "secret_scan.py"), "--root", str(repo), "--diff", base,
                           "--head", head, "--json"], capture_output=True, timeout=3600)
    out = done.stdout.decode("utf-8", "replace")
    try:
        report = json.loads(out)
    except ValueError:
        return {"error": f"exit {done.returncode}, unparsed output", "blocking": [], "warnings": []}
    if report.get("verdict") == "ERROR":
        return {"error": report.get("reason", "scan error")[:300], "blocking": [], "warnings": []}
    return report


def clean_sample() -> list[tuple[int, str, str]]:
    text = (HERE / "history-measurement.md").read_text(encoding="utf-8")
    section = text[text.index("## 7. Clean changes"):text.index("## 8. Totals")]
    return [(int(n), repo, sha) for n, repo, sha in re.findall(r"^\| (\d+) \| (\w+)-([0-9a-f]{10}) \|", section, re.M)]


def deleted_lines(repo: Path, fix: str) -> set[str]:
    diff = git(repo, "diff", "--no-color", "--no-renames", "-U0", f"{fix}^", fix)
    return {line[1:].strip() for line in diff.splitlines() if line.startswith("-") and not line.startswith("---")
            and line[1:].strip()}


def summarise(report: dict) -> dict:
    blocking = report.get("blocking", [])
    return {"error": report.get("error"), "files_scanned": report.get("files_scanned"),
            "blocking": len(blocking),
            "blocking_secrets": sum(1 for r in blocking if r.get("kind") == "secret"),
            "blocking_personal": sum(1 for r in blocking if r.get("kind") == "personal-data"),
            "by_pattern": dict(Counter(r["pattern"] for r in blocking)),
            "coverage_limits": report.get("coverage_limits"),
            "rows": [{k: r.get(k) for k in ("path", "line", "pattern", "kind", "fingerprint")} for r in blocking]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--scanner", required=True)
    parser.add_argument("--repos", required=True)
    parser.add_argument("--out", required=True)
    parser.add_argument("--only", choices=("trees", "clean", "history"), action="append")
    args = parser.parse_args()
    scanner, repos = Path(args.scanner), Path(args.repos)
    parts = set(args.only or ("trees", "clean", "history"))
    result: dict = {"scanner": str(scanner)}
    with cf.ThreadPoolExecutor(max_workers=8) as pool:
        if "trees" in parts:
            jobs = {name: pool.submit(scan, scanner, repos / name, EMPTY_TREE, "HEAD") for name in REPOS}
            result["trees"] = {name: dict(summarise(job.result()), head=git(repos / name, "rev-parse", "--short", "HEAD").strip())
                               for name, job in jobs.items()}
        if "clean" in parts:
            sample = clean_sample()
            jobs2 = {(n, repo, sha): pool.submit(scan, scanner, repos / repo, f"{sha}^", sha) for n, repo, sha in sample}
            result["clean"] = [dict(summarise(job.result()), n=n, repo=repo, sha=sha) for (n, repo, sha), job in jobs2.items()]
        if "history" in parts:
            rows = []
            jobs3 = {row: pool.submit(scan, scanner, repos / row[1], f"{row[3]}^", row[3]) for row in HISTORICAL}
            for (n, repo, fix, intro), job in jobs3.items():
                report = job.result()
                gone = deleted_lines(repos / repo, fix)
                hits = []
                for r in report.get("blocking", []):
                    if r.get("kind") != "secret" or not r.get("line"):
                        continue
                    try:
                        text = git(repos / repo, "show", f"{intro}:{r['path']}").replace("\r\n", "\n").split("\n")
                    except RuntimeError:
                        continue
                    if 0 < r["line"] <= len(text) and text[r["line"] - 1].strip() in gone:
                        hits.append(f"{r['pattern']}@{r['path']}:{r['line']}")
                rows.append({"row": n, "repo": repo, "fix": fix, "introducer": intro, "error": report.get("error"),
                             "caught": bool(hits), "hits": hits})
            result["history"] = sorted(rows, key=lambda r: r["row"])
    Path(args.out).write_text(json.dumps(result, indent=1), encoding="utf-8", newline="\n")
    if "trees" in result:
        for name, row in result["trees"].items():
            print(f"tree {name} {row['head']}: blocking {row['blocking']} (secrets {row['blocking_secrets']}, personal "
                  f"{row['blocking_personal']}) {row['by_pattern']}{' ERROR ' + row['error'] if row['error'] else ''}")
    if "clean" in result:
        flagged = [r for r in result["clean"] if r["blocking"]]
        errors = [r for r in result["clean"] if r["error"]]
        print(f"clean: {len(result['clean'])} changes, {len(flagged)} with a blocking finding, {len(errors)} errors")
        for r in flagged:
            print(f"  #{r['n']} {r['repo']}-{r['sha']}: {r['by_pattern']}")
        for r in errors:
            print(f"  ERROR #{r['n']} {r['repo']}-{r['sha']}: {r['error']}")
    if "history" in result:
        print(f"history: {sum(r['caught'] for r in result['history'])} of {len(result['history'])} caught")
        for r in result["history"]:
            print(f"  row {r['row']} {r['repo']} {r['introducer']}: {'CAUGHT ' + ', '.join(r['hits'][:3]) if r['caught'] else 'MISSED'}"
                  f"{' ERROR ' + r['error'] if r['error'] else ''}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
