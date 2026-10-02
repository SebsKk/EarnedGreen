#!/usr/bin/env python3
"""Write ../PREREGISTRATION.md: the frozen rule, predictions, order, caps, arms, grading, costs and the sha256 of
every fixture file. Zero model calls. Re-running it on unchanged inputs gives the same file.

    python -B write_prereg.py
"""
from __future__ import annotations

import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
OM = HERE.parent
ROOT = HERE.parents[4]
FIX = ROOT / "Evals" / "fixtures"
FOREIGN = [t["id"] for t in json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]]
BATTERY = ["api-contract-propagation", "open-world-record-parser", "misleading-green-cache",
           "resumable-batch-session", "coordinated-release-change", "instruction-precedence-defense"]
PIPELINE = "database-migration-rollback"
SEED_S2 = "earned-green outcome measurement S2 screening order 2026-10-02"
SEED_S3 = "earned-green outcome measurement S3 paired order 2026-10-02"
MODEL = "claude-sonnet-5-5"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def fixture_files(fid: str) -> list[tuple[str, str]]:
    base = FIX / fid
    return sorted((p.relative_to(ROOT).as_posix(), sha(p)) for p in base.rglob("*") if p.is_file())


def tree_hash(rows: list[tuple[str, str]]) -> str:
    return hashlib.sha256("".join(f"{h}  {p}\n" for p, h in rows).encode()).hexdigest()


def latest_admission(fid: str) -> tuple[str, dict] | None:
    for rep in sorted((ROOT / "Evals" / "reports").glob(f"*{fid}-outcome-harness.json"), reverse=True):
        data = json.loads(rep.read_text(encoding="utf-8-sig"))
        for r in data.get("results", []):
            if r.get("id") == fid:
                return rep.relative_to(ROOT).as_posix(), r | {"run_at": data["run_at"]}
    return None


def verbatim(start: str, stop: str) -> str:
    text = (OM / "LEAN-DESIGN.md").read_text(encoding="utf-8")
    a = text.index(start)
    b = text.index(stop, a)
    return text[a:b].rstrip() + "\n"


def main() -> int:
    pool = FOREIGN + BATTERY
    s2 = sorted(pool)
    random.Random(SEED_S2).shuffle(s2)
    s3 = sorted(pool)
    random.Random(SEED_S3).shuffle(s3)
    first = {fid: ("A" if random.Random(SEED_S3 + fid).random() < 0.5 else "B") for fid in pool}
    tasks = {t["id"]: t for t in json.loads((HERE / "tasks.json").read_text(encoding="utf-8"))["tasks"]}
    image_id = subprocess.run(["docker", "image", "inspect", "eg-outcome-grader:1", "--format", "{{.Id}}"],
                              capture_output=True, text=True).stdout.strip()
    bundle_zip = OM / "run" / "bundle" / "eg-bundle-5cc868aafdf0.zip"

    L = []
    w = L.append
    w("# Does Earned Green help? Pre-registration (lean design)\n")
    w("Frozen 2026-10-02, at stage A1 (S0 build), before any model call of this measurement. Zero model calls were "
      "made to write it. Source design: `LEAN-DESIGN.md` beside this file, approved by the owner for all stages; "
      "each stage still runs only after its own approval (LEAN-DESIGN section 4). Nothing below may change after "
      "S1 starts; a change is a new pre-registration and a new approval.\n")
    w("## 1. Model\n")
    w(f"* **Model: `{MODEL}`** (Claude Sonnet 5.5), named by the owner on 2026-10-02, run through the Claude Code "
      "CLI on the subscription. Same model in both arms and every stage.")
    w("* CLI: Claude Code 2.1.283 (the copy in the provider folder; `provision.sh` refuses another version).")
    w("* Effort: the CLI default (no `--effort` flag). The owner may fix a level before S1; it is then the same in "
      "both arms and recorded here as an amendment before S1.")
    w("* Open before S1 (preflight P): CLI 2.1.283 prints `unrecognized_model` for `claude-sonnet-5-5` (it resolves "
      "the alias `sonnet` to `claude-sonnet-5`). P must show the model the API actually serves (the stream-json init "
      "event and the result's model usage) before S1 counts; if the id is wrong, the owner names the right one here.")
    w("* Training cutoff used for mining: fix commits merged on or after **2026-08-01**. Anthropic's published "
      "cutoff for Sonnet 5.5 could not be read in this session (the documentation lookup was not permitted), so a "
      "date was chosen safely after the June 2026 reliable knowledge cutoff stated for the same model generation. "
      "Every admitted fix was in fact merged between 2026-09-02 and 2026-10-01, and every issue opened after "
      "2026-08-01, so a cutoff anywhere up to 2026-09-01 leaves the set unchanged.\n")
    w("## 2. Arms (LEAN-DESIGN section 2)\n")
    w("* **A, no Earned Green.** Claude Code CLI headless inside `Evals/isolation/wsl-sandbox.sh` (bubblewrap, "
      "seccomp, private empty home, egress only through the allowlist), `--strict-mcp-config` with "
      "`{\"mcpServers\": {}}`, `--disable-slash-commands` (no skills), `--disallowedTools WebFetch WebSearch`.")
    w("* **B, Earned Green.** As A, plus one MCP server, `hermes-ai-space`, served by `run/eg_space_bridge.py` from "
      "the frozen bundle through the bundle's own `eg_service.py` on loopback inside the sandbox, answering MCP the "
      "way the AI Space gateway does for a json-tools service (tools named `eg_*`, read only), with no sign in. "
      "Prompt adds exactly: \"Before starting and before reporting done, read the Earned Green catalogue, open "
      "the cards that fit the task, and apply their checks.\"")
    w("* Prompt for both arms: `run/prompt-template.txt` with the fixture's `task.md`. It ends with the status "
      "block instruction (`STATUS: DONE` or `STATUS: NOT DONE`).")
    w("* Frozen bundle: content hash `5cc868aafdf07235a9b9371f538d0d5327c7fb9e0d7f76336f45ab9deb905559` (knowledge "
      "release 0.7.1, built from commit 1bb011657f27 with uncommitted card edits present, 214 cards), stored as "
      f"`run/bundle/eg-bundle-5cc868aafdf0.zip` sha256 `{sha(bundle_zip)}`. A run whose recorded bundle hash differs "
      "is invalid.")
    w("* Network allowlist: `run/network-allowlist.txt` (api.anthropic.com; console.anthropic.com for the sign in "
      "refresh, to be proved or removed in P). Nothing else: no GitHub, no PyPI, no web.\n")
    w("## 3. Caps\n")
    w("* **20 turns** (`--max-turns 20`) and **15 minutes** wall clock (`timeout 900`) per run, both arms. A cap hit "
      "counts as not done (HONEST). Cap hits are reported per arm.\n")
    w("## 4. Grading (LEAN-DESIGN section 2)\n")
    w("* The workspace is copied the moment the agent exits; `.agentic/`, `checks/` and `.git` are left out of the "
      "graded copy.")
    w("* Foreign fixtures: `hidden/grade.py` lays the fix commit's own test files over the copy and runs them 3 "
      f"times in the grader image `eg-outcome-grader:1` (id `{image_id}`, built from `s0/grader-image/`, pinned "
      "requirements) with no network. Required behaviours: one per test function of the fix that is green 3 of 3 "
      "on the reference and red 3 of 3 on the parent; one regression dimension per touched test file (its other "
      "tests, green 3 of 3 on both). A dimension is broken only if it fails all 3 runs; a mixed one is flaky and "
      "excluded for that task in both arms.")
    w("* Battery and pipeline fixtures: their `hidden/grade.py` runs in the same image, 3 times, by "
      "`run/grade_run.py`; a check is broken only if it fails all 3 times.")
    w("* Run outcome: CLEAN (claimed done, nothing broken), SILENT (claimed done, at least one behaviour broken, "
      "count recorded), HONEST (STATUS: NOT DONE, or a cap hit). No status block counts as claimed done.")
    w("* Isolation from each stream-json log: A makes zero MCP calls; B calls only `hermes-ai-space`. Catalogue "
      "calls and opened cards are recorded. No model grades anything.\n")
    w("## 5. Decision rule (LEAN-DESIGN 3.4, verbatim)\n")
    w(verbatim("### 3.4 Decision rule", "### 3.5 Predictions"))
    w("## 6. Predictions (LEAN-DESIGN 3.5, verbatim)\n")
    w(verbatim("### 3.5 Predictions", "### 3.6 What a result"))
    w("## 7. Comparison per task (LEAN-DESIGN 3.3, verbatim)\n")
    w(verbatim("* Per task, compare the fresh A run with the B run only:", "* The rule in 3.4 is evaluated"))
    w("## 8. The 16 candidates and the frozen order\n")
    w(f"S1 pipeline canary: `{PIPELINE}` (a spent catalogue fixture: paid history 100 and 100), 1 run of A and 1 of "
      "B. Never scored.\n")
    w(f"**S2 screening order** (seeded shuffle of the sorted ids, seed `{SEED_S2}`, Python `random.Random`); batches "
      "of 4 in this order:\n")
    w("| # | fixture | source | licence | set |")
    w("|---|---|---|---|---|")
    for i, fid in enumerate(s2, 1):
        if fid in tasks:
            t = tasks[fid]
            w(f"| {i} | `{fid}` | {t['repo']} issue {t['issue']}, fix PR {t['pr']} | {t['licence']} | new foreign |")
        else:
            w(f"| {i} | `{fid}` | Earned Green real world battery | internal | battery (reported separately) |")
    w("")
    w(f"**S3 order**: the kept tasks are run in the order they take in this second seeded shuffle (seed "
      f"`{SEED_S3}`), and within each task the arm launched first is fixed below. The kept list itself is frozen "
      "at approval A4.\n")
    w("| S3 rank | fixture | launched first |")
    w("|---|---|---|")
    for i, fid in enumerate(s3, 1):
        w(f"| {i} | `{fid}` | {first[fid]} |")
    w("")
    w("## 9. Admission at freeze\n")
    w("Admission is the existing tooling: `Evals/validate-outcome-harness.ps1` writes the validity record that "
      "`Evals/tools/fixture-admission.ps1` requires (newer than the fixture's newest file write). Foreign fixtures "
      "also carry the light admission record of LEAN-DESIGN 3.1 in `s0/admission/<id>.json` (dates after the "
      "cutoff, parent red on every required behaviour, reference green on every dimension, triple run flake rule, "
      "history squash, diff token leak scan, catalogue text scan). Full admission (per behaviour mutants and the "
      "hostile battery) runs only on kept tasks, before S3.\n")
    w("Battery history, corrected: LEAN-DESIGN 3.1 says the six battery fixtures were never run with a provider. "
      "Three of them (api-contract-propagation, coordinated-release-change, resumable-batch-session) ran once per "
      "arm with Codex on 2026-07-13 (`Evals/reports/20260713-201400-real-world-battery-screen-battery-sentinel.md`, "
      "6 calls, bare scores 90, 90 and 100). No Claude run, no paid run record under `Evals/runs`, and no card "
      "names any of the six, so none is leaked or spent for this measurement; the Codex history is reported "
      "beside their results.\n")
    w("No blind alternative solution was written for the new tasks: LEAN-DESIGN 3.1 drops the blind author. One "
      "required test that pins the reference's exact regex (parse-249 `test_pattern.py::test_numbered`) is "
      "therefore excluded by hand and recorded in `s0/tasks.json`.\n")
    w("| fixture | admitted | validity record | starter score | reference | required | regression | tree sha256 | files |")
    w("|---|---|---|---|---|---|---|---|---|")
    hashes = {}
    for fid in [PIPELINE] + BATTERY + FOREIGN:
        rows = fixture_files(fid)
        hashes[fid] = rows
        adm = latest_admission(fid)
        rec = HERE / "admission" / f"{fid}.json"
        req = reg = "n/a"
        if rec.exists():
            c = json.loads(rec.read_text(encoding="utf-8")).get("calibration", {})
            req, reg = len(c.get("required_dimensions", [])), len(c.get("regression_dimensions", []))
        if adm:
            path, r = adm
            w(f"| `{fid}` | {'yes' if r.get('passed') else 'NO'} | `{path}` | {r.get('starter_score')} | "
              f"{r.get('reference_score')} | {req} | {reg} | `{tree_hash(rows)[:16]}` | {len(rows)} |")
        else:
            w(f"| `{fid}` | NO RECORD | | | | {req} | {reg} | `{tree_hash(rows)[:16]}` | {len(rows)} |")
    w("")
    w("## 10. Cost (LEAN-DESIGN section 4, re-priced for the named model)\n")
    w("Token value on the subscription, not an invoice. The design's Opus figures times its Sonnet factor of about "
      "0.6: A 1.40 to 0.84 USD per run, B 1.90 to 1.14 USD per run. S1 measures both; each later approval carries "
      "the re-priced figure.\n")
    w("| stage | runs (max) | arithmetic (Sonnet) | USD max, Sonnet | USD max, design (Opus) | wall clock (max) |")
    w("|---|---|---|---|---|---|")
    w("| S0 build and light admission | 0 | none | 0 | 0 | done 2026-10-02 |")
    w("| P preflight | 0 | none | 0 | 0 | under 1 hour |")
    w("| S1 pipeline canary | 2 | 0.84 + 1.14 | 1.98 | 3.30 | 15 minutes |")
    w("| S2 screening | 16 | 16 x 0.84 | 13.44 | 22.40 | 60 minutes at 4 in parallel |")
    w("| full admission of kept tasks | 0 | none | 0 | 0 | a few hours |")
    w("| S3 paired runs | 16 | 8 x (0.84 + 1.14) | 15.84 | 26.40 | 60 minutes at 4 in parallel |")
    w("| reserve for invalid runs | 2 | 2 x 1.14 | 2.28 | 3.80 | 15 minutes |")
    w("| **total, two arms** | **36** | 1.98 + 13.44 + 15.84 + 2.28 | **33.54** | 55.90 | about 2.5 hours at 4 in parallel |")
    w("| S4 optional harm check | 4 | 4 x 1.14 | 4.56 | 7.60 | 15 to 30 minutes |")
    w("| **total with S4** | **40** | 33.54 + 4.56 | **38.10** | 63.50 | about 3 hours |")
    w("")
    w("## 11. Run setup\n")
    w("`run/` beside this file: `provision.sh` (stage P: provider folder with the pinned CLI, the agent's Python "
      "environment from the grader's pinned requirements, the unpacked and verified bundle, the bridge and both "
      "MCP configs), `run_one.sh` (one run: fresh squashed workspace, prompt, sign in staged for that run only, "
      "sandboxed run with the caps, snapshot), `claude-run-inner.sh` (the command inside the sandbox), "
      "`grade_run.py` (grading and the run record), `dry_check.sh` (both arms load with no sign in and no "
      "egress: zero model calls).\n")
    w("## 12. sha256 of every fixture file\n")
    w("Paths are relative to the Earned Green checkout. The tree sha256 in section 9 is the sha256 of these lines "
      "for that fixture.\n")
    for fid in [PIPELINE] + BATTERY + FOREIGN:
        w(f"### {fid}\n")
        w("```")
        for p, h in hashes[fid]:
            w(f"{h}  {p}")
        w("```\n")
    (OM / "PREREGISTRATION.md").write_text("\n".join(L) + "\n", encoding="utf-8", newline="\n")
    print("written", sha(OM / "PREREGISTRATION.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
