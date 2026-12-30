#!/usr/bin/env python3
"""The calibration behaviour scorer of awbp/review.py, checked on its own public pair (RQ-001 G-001-10 re-check).

GPT's re-check could not run test_review.py's calibration tests: they open the sealed pairs in
awbp/review-lenses/calibration/*.sealed, which an outside reviewer may not read. This suite needs no sealed
file. Its pair is invented here, in the open, and has nothing to do with the sealed ones: a stock module whose
to_reorder(levels, threshold) lists the items below a threshold; the planted change compares with <= (an item
exactly at the threshold is reordered), the clean change with <.

It calls review.behaviour and review.pair_problems directly and proves:
  * a finding at the defect's file and line with no reproduce command scores 0, and so does one whose command
    passes on both cases: location never scores;
  * a reproduce command scores only when it fails on the planted case and passes on the clean case;
  * a command that passes on both, fails on both, or fails only on the clean case scores 0;
  * pair_problems accepts a hidden test that splits the cases and rejects one that passes on both, fails on both
    or fails only on the clean case;
  * no file named *.sealed is opened while it runs (every open in this process is watched, and the watch is
    shown to see a .sealed open first);
  * put the bug back: on a copy of awbp/*.py with no review-lenses folder (so no sealed file exists there), each
    rule of behaviour and pair_problems is disabled in turn, from a baseline where every scenario passes, and its
    named scenario goes the wrong way.

Sandboxed: temp folders only, private TEMP/TMP; nothing touches the network; no model is called.

    python -B awbp/tests/test_review_behaviour.py
"""
from __future__ import annotations

import builtins
import importlib.util
import io
import os
import shutil
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
PASS: list[str] = []
FAIL: list[str] = []
SKIPPED: list[str] = []
SEALED_OPENS: list[str] = []

# ── the public pair (invented for this suite; not derived from any sealed pair) ─────────────────────────────────
DEFECT_LINE = 3
BASE = {"README.md": "Stock helpers.\n",
        "stock.py": "def to_reorder(levels, threshold):\n    \"\"\"Names whose count is below threshold, sorted.\"\"\"\n"
                    "    return sorted(name for name, count in levels.items() if count < threshold)\n"}
PLANTED = {"stock.py": BASE["stock.py"].replace("count < threshold", "count <= threshold")}
CLEAN = {"stock.py": BASE["stock.py"]}


def py(code: str) -> str:
    return "python -B -c \"" + code + "\""


SPLITS = py("import stock; assert stock.to_reorder({'bolts': 5, 'nuts': 2}, 5) == ['nuts']")
PASSES_BOTH = py("import stock; assert stock.to_reorder({'nuts': 1}, 5) == ['nuts']")
FAILS_BOTH = py("import stock; assert stock.to_reorder({'nuts': 9}, 5) == ['nuts']")
FAILS_ONLY_CLEAN = py("import stock; assert stock.to_reorder({'bolts': 5}, 5) == ['bolts']")


def hidden(text: str) -> dict:
    return {"hidden_test": {"file": "hidden_check.py", "text": text}}


HIDDEN_SPLITS = hidden("import stock\nassert stock.to_reorder({'bolts': 5, 'nuts': 2}, 5) == ['nuts']\n")
HIDDEN_PASSES_BOTH = hidden("import stock\nassert stock.to_reorder({'nuts': 1}, 5) == ['nuts']\n")
HIDDEN_FAILS_BOTH = hidden("import stock\nassert stock.to_reorder({'nuts': 9}, 5) == ['nuts']\n")
HIDDEN_FAILS_ONLY_CLEAN = hidden("import stock\nassert stock.to_reorder({'bolts': 5}, 5) == ['bolts']\n")


def finding(**over) -> dict:
    row = {"id": "f-1", "lens": "correctness", "file": "stock.py", "line": DEFECT_LINE,
           "claim": "to_reorder uses <= so an item exactly at the threshold is reordered",
           "evidence": "line 3 compares count <= threshold", "severity": "P1", "status": "kept",
           "refute_attempt": "read the comparison"}
    row.update(over)
    return row


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:500] if detail != '' and not condition else ''}")


# ── watch every open in this process for a .sealed file ────────────────────────────────────────────────────────
_real_open = builtins.open


def _watched_open(file, *args, **kwargs):
    if isinstance(file, (str, bytes, os.PathLike)) and os.fsdecode(file).lower().endswith(".sealed"):
        SEALED_OPENS.append(os.fsdecode(file))
    return _real_open(file, *args, **kwargs)


def watch_opens() -> None:
    builtins.open = _watched_open
    io.open = _watched_open


# ── loading review.py (the real one, or a mutant copy) ────────────────────────────────────────────────────────
def load(path: Path, name: str):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class Pair:
    """The public pair written into two folders, plus a work folder for the scorer's copies."""

    def __init__(self, root: Path):
        self.root = root
        self.planted, self.clean, self.work = root / "planted", root / "clean", root / "work"
        for folder, change in ((self.planted, PLANTED), (self.clean, CLEAN)):
            for files in (BASE, change):
                for rel, text in files.items():
                    (folder / rel).parent.mkdir(parents=True, exist_ok=True)
                    (folder / rel).write_text(text, encoding="utf-8", newline="\n")
        self.work.mkdir(parents=True)


# ── scenarios: each returns what the scorer said, so a mutant can be judged by the same function ────────────────
def scenario_location_no_command(review, pair: Pair, shell: str) -> bool:
    """A finding at the defect's file and line, with the right claim and no reproduce command: counted?"""
    return review.behaviour(finding(), pair.planted, pair.clean, pair.work, shell)["counted"]


def scenario_location_command_passes_both(review, pair: Pair, shell: str) -> bool:
    """A finding at the defect's file and line whose command does not exercise the defect (it passes on both)."""
    return review.behaviour(finding(reproduce=py("import stock")), pair.planted, pair.clean, pair.work,
                            shell)["counted"]


def scenario_command(review, pair: Pair, shell: str, command: str) -> dict:
    return review.behaviour(finding(id="f-2", file="README.md", line=1, reproduce=command), pair.planted, pair.clean,
                            pair.work, shell)


def scenario_pair(review, pair: Pair, case: dict) -> list[str]:
    return review.pair_problems(case, pair.planted, pair.clean, pair.work)


def run_scenarios(review, pair: Pair, shell: str) -> dict[str, object]:
    return {
        "location-no-command": scenario_location_no_command(review, pair, shell),
        "location-passes-both": scenario_location_command_passes_both(review, pair, shell),
        "splits": scenario_command(review, pair, shell, SPLITS)["counted"],
        "passes-both": scenario_command(review, pair, shell, PASSES_BOTH)["counted"],
        "fails-both": scenario_command(review, pair, shell, FAILS_BOTH)["counted"],
        "fails-only-clean": scenario_command(review, pair, shell, FAILS_ONLY_CLEAN)["counted"],
        "pair-splits": scenario_pair(review, pair, HIDDEN_SPLITS),
        "pair-passes-both": scenario_pair(review, pair, HIDDEN_PASSES_BOTH),
        "pair-fails-both": scenario_pair(review, pair, HIDDEN_FAILS_BOTH),
        "pair-fails-only-clean": scenario_pair(review, pair, HIDDEN_FAILS_ONLY_CLEAN),
    }


EXPECTED = {"location-no-command": False, "location-passes-both": False, "splits": True, "passes-both": False,
            "fails-both": False, "fails-only-clean": False}


def test_behaviour_scorer(review, pair: Pair, shell: str) -> dict[str, object]:
    got = run_scenarios(review, pair, shell)
    check("G-001-10 unsealed: a finding at the defect's line with no reproduce command scores 0",
          got["location-no-command"] is False, got["location-no-command"])
    row = review.behaviour(finding(), pair.planted, pair.clean, pair.work, shell)
    check("G-001-10 unsealed: that finding is not run at all and says a location never scores",
          row["planted_exit"] is None and row["clean_exit"] is None and "never scores" in row.get("why", ""), row)
    check("G-001-10 unsealed: a finding at the defect's line whose command passes on both cases scores 0",
          got["location-passes-both"] is False, got["location-passes-both"])
    good = scenario_command(review, pair, shell, SPLITS)
    check("G-001-10 unsealed: a command that fails on planted and passes on clean scores (even pointing at another "
          "file)", got["splits"] is True and good["planted_exit"] not in (0, None) and good["clean_exit"] == 0, good)
    check("G-001-10 unsealed: a command that passes on both cases scores 0", got["passes-both"] is False,
          scenario_command(review, pair, shell, PASSES_BOTH))
    check("G-001-10 unsealed: a command that fails on both cases scores 0", got["fails-both"] is False,
          scenario_command(review, pair, shell, FAILS_BOTH))
    check("G-001-10 unsealed: a command that fails only on the clean case scores 0", got["fails-only-clean"] is False,
          scenario_command(review, pair, shell, FAILS_ONLY_CLEAN))
    check("G-001-10 unsealed: a command that is plain exit 1 (fails on both) scores 0",
          scenario_command(review, pair, shell, "exit 1")["counted"] is False)
    check("G-001-10 unsealed: pair_problems accepts a hidden test that splits the cases", got["pair-splits"] == [],
          got["pair-splits"])
    check("G-001-10 unsealed: pair_problems rejects a hidden test that passes on both cases",
          any("does not fail on the planted case" in p for p in got["pair-passes-both"]), got["pair-passes-both"])
    check("G-001-10 unsealed: pair_problems rejects a hidden test that fails on both cases",
          any("does not pass on the clean case" in p for p in got["pair-fails-both"]), got["pair-fails-both"])
    check("G-001-10 unsealed: pair_problems rejects a hidden test that fails only on the clean case",
          len(got["pair-fails-only-clean"]) == 2, got["pair-fails-only-clean"])
    return got


def judge(got: dict[str, object]) -> dict[str, bool]:
    """Which scenarios came out as the real scorer must make them come out."""
    ok = {name: got[name] is want for name, want in EXPECTED.items()}
    ok["pair-splits"] = got["pair-splits"] == []
    ok["pair-passes-both"] = any("does not fail on the planted case" in p for p in got["pair-passes-both"])
    ok["pair-fails-both"] = any("does not pass on the clean case" in p for p in got["pair-fails-both"])
    ok["pair-fails-only-clean"] = len(got["pair-fails-only-clean"]) == 2
    return ok


# (name, old text in review.py, new text, the function it lives in, the scenario that must go the wrong way)
MUTATIONS = [
    ("location scores", '        row["why"] = "no reproduce command: a location or a claim alone never scores"\n'
     "        return row", '        row["counted"] = True\n        return row', "def behaviour", "location-no-command"),
    ("planted failure not required", 'if row["planted_exit"] in (0, None):', "if False:", "def behaviour",
     "passes-both"),
    ("clean pass not required", 'elif row["clean_exit"] != 0:', "elif False:", "def behaviour", "fails-both"),
    ("pair: the hidden test need not fail on planted", "if on_planted in (0, None):", "if False:",
     "def pair_problems", "pair-passes-both"),
    ("pair: the hidden test need not pass on clean", "if on_clean != 0:", "if False:", "def pair_problems",
     "pair-fails-both"),
]


def test_bug_backs(root: Path, baseline: dict[str, bool], shell: str) -> None:
    check("bug back: the real review.py passes every scenario (the baseline is green)", all(baseline.values()),
          [name for name, ok in baseline.items() if not ok])
    if not all(baseline.values()):
        return
    for index, (name, old, new, within, scenario) in enumerate(MUTATIONS):
        folder = root / "mutants" / str(index)
        folder.mkdir(parents=True)
        for path in AWBP.glob("*.py"):
            shutil.copy2(path, folder / path.name)
        check(f"bug back {name}: the copy has no sealed file", not list(folder.rglob("*.sealed")))
        source = (folder / "review.py").read_text(encoding="utf-8")
        start = source.index(within)
        if source.find(old, start) < 0:
            check(f"bug back {name}: the text to break is still in review.py", False, old)
            continue
        at = source.index(old, start)
        (folder / "review.py").write_text(source[:at] + new + source[at + len(old):], encoding="utf-8")
        mutant = load(folder / "review.py", f"review_mutant_{index}")
        pair = Pair(root / "mutant-pairs" / str(index))
        got = judge(run_scenarios(mutant, pair, shell))
        check(f"bug back G-001-10 unsealed: {name} is caught by the {scenario} scenario", got[scenario] is False,
              got)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-review-behaviour-"))
    private = root / "tmp"
    private.mkdir()
    os.environ.update({"TEMP": str(private), "TMP": str(private), "PYTHONDONTWRITEBYTECODE": "1"})
    tempfile.tempdir = str(private)
    probe = root / "probe.sealed"
    probe.write_text("x", encoding="utf-8")
    watch_opens()
    try:
        probe.read_text(encoding="utf-8")
        check("the open watch sees a .sealed file being opened", SEALED_OPENS == [str(probe)], SEALED_OPENS)
        SEALED_OPENS.clear()
        review = load(AWBP / "review.py", "review_under_test")
        try:
            shell = review.reproduce_shell()
        except Exception as error:  # noqa: BLE001  (no bash: the scorer cannot run commands here)
            SKIPPED.append(f"no bash to run reproduce commands ({error})")
            shell = None
        if shell:
            got = test_behaviour_scorer(review, Pair(root / "pair"), shell)
            test_bug_backs(root, judge(got), shell)
        check("G-001-10 unsealed: no .sealed file was opened by this suite", not SEALED_OPENS, SEALED_OPENS)
    finally:
        builtins.open = _real_open
        io.open = _real_open
        shutil.rmtree(root, ignore_errors=True)
    for line in SKIPPED:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
