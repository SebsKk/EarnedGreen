#!/usr/bin/env python3
"""Is the green EARNED? Revert each hunk and demand that some check notices.

A green suite means "the checks passed". It does not mean the checks could have
failed. SpecBench (arXiv 2605.21384) measures that a saturated visible suite is
where reward hacking hides rather than where it is absent, and PBT-Bench (arXiv
2605.15229) measures that agent-derived checks miss 17-58% of seeded bugs. We
cannot fix that miss rate. We CAN measure a suite's discriminating power over
the change actually made, and refuse to certify when it is decorative.

The mechanism: the harness holds the pre-change baseline AND the agent's diff.
So revert ONE hunk at a time and re-run the suite.

  some check turns red  -> that hunk is NECESSARY: something tests it
  no check turns red    -> UNCOVERED: the hunk is either unneeded or untested
  everything errors out -> INCONCLUSIVE: the revert broke the code structurally
                           (e.g. half a function), so the red proves nothing

Chosen over classic mutation testing (PIT/Stryker/mutmut) deliberately: this
operates on the DIFF, not the AST, so it is language-agnostic, needs no
per-ecosystem dependency, is deterministic, and its message is directly
actionable - "reverting src/api.py:40-48 breaks no check".

Zero model calls.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
sys.dont_write_bytecode = True   # entry points write no __pycache__ into the checkout, with or without -B
import tempfile
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import harness_checks

# Only BEHAVIOURAL checks can answer "is this hunk necessary". The symbol sweep
# asks whether the AGENT inspected consumers and a finding check asks whether a
# verifier's issue was resolved: neither is a function of the code under revert,
# and including them reddens every revert and certifies anything.
BEHAVIOURAL_KINDS = {"acceptance", "differential", "property"}


def _compiles(path: Path) -> bool:
    """Does this file still parse? Distinguishes a broken revert from a real red."""
    if path.suffix != ".py":
        return True
    try:
        compile(path.read_text(encoding="utf-8-sig", errors="replace"), str(path), "exec")
        return True
    except (SyntaxError, ValueError):
        return False


# What the change is, hunk by hunk, is counted in harness_checks, where the
# pre-submit gate (whose task-pack copy cannot import this module) counts it the
# same way. These names stay importable from here for awbp, the adversary and tests.
changed_files = harness_checks.changed_files
hunks_for = harness_checks.hunks_for
is_substantive = harness_checks.is_substantive
suite_owned_paths = harness_checks.suite_owned_paths


def revert_hunk(baseline_dir: Path, workspace: Path, destination: Path, hunk: dict[str, Any]) -> None:
    """Copy the workspace to `destination` with exactly this hunk reverted."""
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(workspace, destination, ignore=shutil.ignore_patterns(*harness_checks.EXCLUDED_DIRS))
    rel = hunk["path"]
    base = baseline_dir / rel
    before = harness_checks.read_lines(base) if base.is_file() else []
    after = harness_checks.read_lines(workspace / rel)
    i1, i2 = hunk["baseline_span"]
    j1, j2 = hunk["current_span"]
    reverted = after[:j1] + before[i1:i2] + after[j2:]
    target = destination / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text("\n".join(reverted) + "\n", encoding="utf-8")


def _awbp(workspace: Path, *args: str) -> str:
    """The runnable awbp command line for a remedy, as awbp.py's awbp_command prints it: --workspace only when
    the workspace is not the current folder."""
    try:
        here = Path.cwd().resolve() == Path(workspace).resolve()
    except OSError:
        here = False
    prefix = [] if here else ["--workspace", str(workspace)]
    try:
        import eg_paths
        return eg_paths.cli_command(*prefix, *args)
    except (ImportError, AttributeError, RuntimeError):
        return " ".join(["awbp", *prefix, *args])


def _span(row: dict[str, Any]) -> str:
    """A hunk as a reader finds it: path#n (lines a-b of the current file)."""
    first, last = row["current_span"]
    if last <= first:
        return f"{row['hunk_id']} (a removal)"
    return f"{row['hunk_id']} ({f'line {first + 1}' if last - first == 1 else f'lines {first + 1}-{last}'})"


CHECK_ADDITION_NOTE = ("hunks in test files (a test-file name, a tests/test/spec/__tests__ folder, or the test "
                       "folder awbp init detected) are CHECK ADDITIONS: they are what makes other hunks "
                       "necessary, so they are not themselves probed or counted as substantive")


def probe(suite: dict[str, Any], baseline_dir: Path, workspace: Path,
          evidence: dict[str, Any] | None = None, max_hunks: int = 40) -> dict[str, Any]:
    baseline_dir, workspace = Path(baseline_dir), Path(workspace)
    # The REAL baseline inventory, not an empty one. With an empty inventory the
    # symbol sweep treats every file as newly added, so it reddens on every
    # revert and scores every hunk "necessary" - the probe would certify
    # anything. (Found on the first fresh-repo run.)
    baseline_record = {
        "inventory": {
            path.relative_to(baseline_dir).as_posix(): harness_checks.sha256_bytes(path)
            for path in harness_checks.workspace_files(baseline_dir)
        },
        "snapshot": "complete",
        "path": baseline_dir.name,
    }
    behavioural = dict(suite, checks=[c for c in suite.get("checks", []) if c.get("kind") in BEHAVIOURAL_KINDS])
    behavioural["harness_freeze_sha256"] = harness_checks.harness_freeze_sha256(behavioural)
    if not behavioural["checks"]:
        problem = "the suite has no behavioural check, so necessity cannot be measured at all"
        return {"schema_version": 1, "earned": False, "necessity_ratio": None, "hunks": [], "uncovered_hunks": [],
                "hunks_total": 0, "hunks_substantive": 0, "hunks_probed": 0, "truncated": False,
                "necessary": 0, "uncovered": 0, "inconclusive_structural": 0,
                "problem": problem, "verdict": "NOT EARNED", "summary": f"NOT EARNED: {problem}.",
                "remedy": ("only an acceptance, differential or property check can say whether a hunk is needed; "
                           "add one to the frozen suite: write it as a test that fails on the old code, then admit it "
                           f"({_awbp(workspace, 'admit', '<reply file>')}), and probe again")}
    # Counted by harness_checks, exactly as the pre-submit gate counts it.
    change = harness_checks.measure_change(baseline_dir, workspace, suite)
    all_hunks = change["hunks"]
    substantive = [h for h in all_hunks if h["substantive"]]
    additions = change["check_addition_hunks"]
    shared = {
        "check_additions": len(additions),
        "check_addition_hunks": additions,
        "check_addition_note": CHECK_ADDITION_NOTE,
        "deleted_files": change["deleted_files"],
        "change_fingerprint": change["fingerprint"],
    }
    rows: list[dict[str, Any]] = []
    truncated = len(substantive) > max_hunks
    for hunk in substantive[:max_hunks]:
        with tempfile.TemporaryDirectory(prefix="necessity-") as temp:
            destination = Path(temp) / "reverted"
            revert_hunk(baseline_dir, workspace, destination, hunk)
            # A revert that leaves the file unparseable proves nothing: the red
            # would be about broken syntax, not about coverage. Decide this by
            # actually compiling the file, not by pattern-matching the output -
            # an ImportError because the reverted function is GONE is exactly
            # the signal we want to count.
            if not _compiles(destination / hunk["path"]):
                verdict, failures = "inconclusive-structural", []
            else:
                report = harness_checks.run_suite(behavioural, destination, evidence=evidence,
                                                  baseline_record=baseline_record, baseline_dir=baseline_dir)
                failures = [row for row in report["checks"] if row["verdict"] != "PASS"]
                verdict = "necessary" if failures else "uncovered"
        rows.append({
            "hunk_id": hunk["hunk_id"], "path": hunk["path"],
            "current_span": hunk["current_span"],
            "verdict": verdict,
            "reddened_checks": [row["id"] for row in failures],
            "preview": "\n".join(hunk["current_lines"][:3])[:200],
        })
    necessary = [row for row in rows if row["verdict"] == "necessary"]
    uncovered = [row for row in rows if row["verdict"] == "uncovered"]
    inconclusive = [row for row in rows if row["verdict"] == "inconclusive-structural"]
    decidable = len(necessary) + len(uncovered)

    # A probe with nothing to probe is not a pass. `earned = not uncovered` is
    # vacuously true when the change is empty, so an untouched workspace used to
    # print EARNED - which is the exact defect this whole tool exists to catch,
    # in the tool itself, on the path the README sends a stranger down. There is
    # no verdict to give about a change that does not exist.
    if not substantive:
        if additions:
            shown = ", ".join(additions[:5]) + (" ..." if len(additions) > 5 else "")
            reason = (f"no substantive change to probe: the change holds only test material "
                      f"({len(additions)} hunk(s) in test files, counted as check additions: {shown}) and no "
                      "product code a check could need. This is NOT a pass. Implement first, then probe.")
        else:
            reason = ("no substantive change to probe. This is NOT a pass: the question "
                      "'is this green earned' has no meaning when nothing was changed. "
                      "Implement first, then probe.")
        return {
            "schema_version": 1, "earned": False, "nothing_to_probe": True,
            "hunks_total": len(all_hunks), "hunks_substantive": 0, "hunks_probed": 0,
            "truncated": False, "necessary": 0, "uncovered": 0,
            "inconclusive_structural": 0, "necessity_ratio": None,
            "uncovered_hunks": [], "hunks": [],
            "reason": reason,
            "rule": "a probe over an empty diff proves nothing and must not report earned",
            "verdict": "NOTHING TO PROBE", "summary": f"NOTHING TO PROBE: {reason}",
            **shared,
        }

    # At least one hunk must be SHOWN necessary. `not uncovered` alone was
    # vacuously true when every revert broke the syntax (inconclusive counts
    # as neither), so a change no check was ever shown to need scored earned.
    earned = bool(necessary) and not uncovered
    counts = (f"{len(necessary)} of {len(substantive)} substantive hunk(s) necessary for a check"
              + (f", {len(uncovered)} uncovered" if uncovered else "")
              + (f", {len(inconclusive)} not judged (the revert leaves the file unparseable)" if inconclusive else "")
              + (f", {len(substantive) - len(rows)} not probed (over --max-hunks {max_hunks})" if truncated else "")
              + (f"; {len(additions)} hunk(s) in test files counted as check additions" if additions else ""))
    if earned:
        summary = f"EARNED{' FOR THE PROBED HUNKS ONLY' if truncated else ''}: {counts}."
        remedy = (f"probe them all: {_awbp(workspace, 'probe', '--max-hunks', str(len(substantive)))}"
                  if truncated else "")
    else:
        named = "; ".join(_span(row) for row in uncovered[:10]) + (" ..." if len(uncovered) > 10 else "")
        summary = f"NOT EARNED: {counts}" + (f". Uncovered: {named}." if uncovered else ".")
        remedy = ("each uncovered hunk is unneeded code or untested code. Remove it, or add a check that fails "
                  "without it: a test in the repository's test folder that the frozen public-tests check runs "
                  "(hunks in test files are check additions, never counted as uncovered). "
                  f"Then probe again: {_awbp(workspace, 'probe')}. Only when a requirement needs a check of its own "
                  f"in the frozen suite, admit it: {_awbp(workspace, 'admit', '<reply file>')} (opt in)")
    return {
        "schema_version": 1,
        "nothing_to_probe": False,
        "hunks_total": len(all_hunks),
        "hunks_substantive": len(substantive),
        "hunks_probed": len(rows),
        "truncated": truncated,
        "necessary": len(necessary),
        "uncovered": len(uncovered),
        "inconclusive_structural": len(inconclusive),
        "necessity_ratio": (len(necessary) / decidable) if decidable else None,
        "earned": earned,
        "uncovered_hunks": uncovered,
        "hunks": rows,
        "verdict": "EARNED" if earned else "NOT EARNED",
        "summary": summary,
        "remedy": remedy,
        **shared,
        "rule": ("every substantive hunk of the change must be necessary for at least one check; an uncovered hunk is "
                 "either unneeded code or untested code, and both are worth surfacing"),
        "policy": ("the pre-submit gate names every uncovered hunk as a warning (its `necessity` section) in "
                   "every mode; cover each one, or say in your report why it needs no check. Nothing should "
                   "reach a human gate with unexplained, untested code in the diff."),
    }


def main() -> None:
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--workspace", type=Path, required=True)
    parser.add_argument("--evidence", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--max-hunks", type=int, default=40)
    args = parser.parse_args()
    suite = json.loads(args.suite.read_text(encoding="utf-8-sig"))
    evidence = json.loads(args.evidence.read_text(encoding="utf-8-sig")) if args.evidence else None
    result = probe(suite, args.baseline, args.workspace, evidence=evidence, max_hunks=args.max_hunks)
    rendered = json.dumps(result, ensure_ascii=False, indent=2)
    if args.output:
        args.output.write_text(rendered + "\n", encoding="utf-8")
    print(rendered)
    raise SystemExit(0 if result["earned"] else 1)


if __name__ == "__main__":
    main()
