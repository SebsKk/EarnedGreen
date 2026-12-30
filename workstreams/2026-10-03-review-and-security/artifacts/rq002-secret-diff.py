#!/usr/bin/env python3
"""Compare two rq002-secret-measure.py reports (before, after): the blocking locations each adds and drops, per
repository and pattern, with the source line shown MASKED: every quoted string and every value after = or : becomes
<len=N classes entropy>, so no value is printed. Read only (git show of HEAD in the clones).

    python -B rq002-secret-diff.py <before.json> <after.json> --repos <folder> [--part trees|clean] [--show N]
"""
from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from collections import Counter
from pathlib import Path


def shape(value: str) -> str:
    counts = Counter(value)
    bits = -sum(c / len(value) * math.log2(c / len(value)) for c in counts.values()) if value else 0.0
    classes = "".join(k for k, test in (("U", str.isupper), ("l", str.islower), ("d", str.isdigit))
                      if any(test(ch) for ch in value))
    return f"<len={len(value)} {classes or '-'} H={bits:.1f}>"


def mask(line: str) -> str:
    line = re.sub(r"""(["'`])((?:\\.|(?!\1).){3,}?)\1""", lambda m: m.group(1) + shape(m.group(2)) + m.group(1), line)
    line = re.sub(r"""([=:]\s*)([^\s"'`<,;)}\]]{4,})""", lambda m: m.group(1) + shape(m.group(2)), line)
    line = re.sub(r"://([^:/\s@]+):([^@\s]+)@", lambda m: "://" + shape(m.group(1)) + ":" + shape(m.group(2)) + "@", line)
    return line[:220]


def source_line(repo: Path, rev: str, path: str, line: int) -> str:
    done = subprocess.run(["git", "show", f"{rev}:{path}"], cwd=repo, capture_output=True)
    lines = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n").split("\n")
    return mask(lines[line - 1]) if 0 < line <= len(lines) else "?"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--repos", required=True)
    parser.add_argument("--part", default="trees", choices=("trees", "clean"))
    parser.add_argument("--show", type=int, default=400)
    args = parser.parse_args()
    before, after = json.loads(Path(args.before).read_text()), json.loads(Path(args.after).read_text())
    repos = Path(args.repos)
    if args.part == "trees":
        units = [(name, "HEAD", before["trees"][name]["rows"], after["trees"][name]["rows"]) for name in after["trees"]]
    else:
        old = {(r["repo"], r["sha"]): r for r in before["clean"]}
        units = [(f"{r['repo']}#{r['n']}", r["sha"], old[(r["repo"], r["sha"])]["rows"], r["rows"]) for r in after["clean"]
                 if r["rows"] or old[(r["repo"], r["sha"])]["rows"]]
    shown = 0
    for name, rev, rows_before, rows_after in units:
        repo = repos / name.split("#")[0]
        key = lambda r: (r["path"], r["line"], r["fingerprint"])
        b = {key(r): r for r in rows_before}
        a = {key(r): r for r in rows_after}
        added = [a[k] for k in a if k not in b]
        dropped = [b[k] for k in b if k not in a]
        renamed = [(b[k]["pattern"], a[k]["pattern"]) for k in a if k in b and a[k]["pattern"] != b[k]["pattern"]]
        print(f"== {name}: before {len(b)}, after {len(a)}, added {len(added)}, dropped {len(dropped)}, renamed {len(renamed)}")
        for kind, rows in (("+", added), ("-", dropped)):
            for r in sorted(rows, key=lambda r: (r["pattern"], r["path"], r["line"])):
                if shown >= args.show:
                    break
                shown += 1
                print(f"  {kind} {r['pattern']} {r['path']}:{r['line']}  {source_line(repo, rev, r['path'], r['line'])}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
