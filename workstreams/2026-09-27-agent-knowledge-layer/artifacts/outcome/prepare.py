"""Prompts, schedule and MCP configs for the outcome test (see PREREGISTRATION.md).

  python prepare.py <set> <runs per arm> [task ids, comma-separated]

Writes <set>/prompts/<task>.<arm>.txt, <set>/schedule.tsv (run id, arm, task, index, in a seeded
interleaved order), and mcp-control.json / mcp-treatment.json next to this file. Prints counts
only, never task text.
"""
from __future__ import annotations

import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ART = HERE.parent
REPO_WSL = "/mnt/c/Users/kaczm/Desktop/GithubRepos/EarnedGreen"

TAIL = ("There is no codebase, repository or other material available to you: plan from this description "
        "alone. Write the plan you would follow for this task. {review} Do not ask questions; state your "
        "assumptions. Output only the final plan between <plan> and </plan>, and do not mention where any "
        "of your guidance came from.")
REVIEW = {"control": "Review your plan carefully for risks and gaps before you finalize it.",
          "treatment": "Review your plan carefully for risks and gaps, and check it with Earned Green, "
                       "before you finalize it."}


def main(name: str, runs: int, only: str | None = None) -> None:
    tasks = json.loads((ART / "sealed" / f"eval-{name}.json").read_text(encoding="utf-8-sig"))["tasks"]
    if only:
        keep = set(only.split(","))
        tasks = [t for t in tasks if t["id"] in keep]
    out = HERE / name
    (out / "prompts").mkdir(parents=True, exist_ok=True)
    (out / "runs").mkdir(parents=True, exist_ok=True)
    for t in tasks:
        for arm, review in REVIEW.items():
            text = t["task_text"].strip() + "\n\n" + TAIL.format(review=review)
            (out / "prompts" / f"{t['id']}.{arm}.txt").write_text(text, encoding="utf-8", newline="\n")
    rows = [(arm, t["id"], i) for t in tasks for arm in REVIEW for i in range(1, runs + 1)]
    random.Random(f"outcome:{name}").shuffle(rows)
    lines = [f"{t}.{arm}.{i}\t{arm}\t{t}\t{i}" for arm, t, i in rows]
    (out / "schedule.tsv").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    (HERE / "mcp-control.json").write_text(json.dumps({"mcpServers": {}}, indent=1), encoding="utf-8", newline="\n")
    (HERE / "mcp-treatment.json").write_text(json.dumps({"mcpServers": {"earned-green": {
        "command": "python3", "args": ["-B", f"{REPO_WSL}/awbp/awbp.py", "mcp"],
        "env": {"AWBP_MCP_ROOTS": "/mnt/c/Users/kaczm/Desktop/GithubRepos"}}}}, indent=1),
        encoding="utf-8", newline="\n")
    arms = {a: sum(1 for r in rows if r[0] == a) for a in REVIEW}
    print(f"{name}: {len(tasks)} tasks, {len(rows)} runs {arms}; first 4 in order: {[l.split(chr(9))[0][:6] + '...' for l in lines[:4]]}")


if __name__ == "__main__":
    main(sys.argv[1], int(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else None)
