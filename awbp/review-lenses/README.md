# Review lenses (G6) and their calibration pairs (G15)

The lens briefs `awbp/review.py brief` puts in front of a fresh reviewer. Each `<lens>.md` starts with
`# Lens: <title> (version N)`; raise N whenever the text changes, because a review record stores each lens's
version and content hash. `common.md` holds the rules every lens shares and the findings schema.

| lens | looks for |
|---|---|
| correctness | wrong results, crashes and lost data on inputs the code will really see, and broken callers |
| security | injection, missing authentication or authorization, secrets and personal data, unsafe defaults |
| tests | tests that would not catch the change being wrong |
| generality | client, case or environment facts written into code instead of a rule or configuration |

## Calibration: can a lens fire, and can it stay quiet?

`calibration/<lens>.sealed` holds one pair per lens: a tiny change with a planted defect and the same change
done right, over the same base files, with the task statement, a hidden test and negative findings. The file is
sealed (zlib, then hex) so a reviewer searching this repository does not read the answer; sealing is not
secrecy, which is why the reviewer gets only the case folder. To edit a pair: `review.open_sealed(text)` gives
the JSON, `review.seal_calibration(doc)` the sealed text, and `review.py calibration-selftest --lens <lens>`
must pass before it ships.

The rule is behaviour, never location. A kept finding of the lens on the planted case counts only when its
reproduce command fails on a copy of the planted case and the same command passes on a copy of the clean case
(the copies hold the files only, no `.git` and no `.agentic`). The two changes differ only in the defect, so such
a command shows the defect itself; a finding with no reproduce command, or one that fails or passes on both,
scores 0 wherever it points. The clean change must get no kept P0 or P1 finding of that lens. The hidden test must
fail on the planted case and pass on the clean one, or the case folders are not scored. Each pair ships negative
findings that must score 0, among them an unrelated finding near the defect (for correctness, the style finding
from the RQ-001 outside review).

1. `python -B <earned-green>/awbp/review.py calibration-setup --lens security --out <new folder>` builds two git
   repositories, `case-a` and `case-b`, and writes the lens brief into each. Which one is planted is not written
   into either folder, and the brief names no command and no Earned Green path.
2. Give each case folder to a reviewer in a fresh context (a new session or a subagent), with only the brief
   path. Do not give it this folder, `review.py` or the setup output. It writes the findings file the brief
   names; you record each case with the `record` command the setup output lists for it.
3. `python -B <earned-green>/awbp/review.py calibration-score --lens security --dir <that folder>` runs the
   planted case findings' reproduce commands (bash: Git for Windows' bash on Windows, `EG_REPRODUCE_BASH` to
   choose one; empty stdin; a timeout), scores both records (planted found 1 or 0, false alarm on clean 1 or 0)
   and passes them to `calibration_gate.py` as `--good` and `--hollow` with its default bands. Exit 0: the lens
   may be used. Exit 1: it missed the planted defect or raised a false alarm, so fix the brief before using it.
   Exit 2: a record is missing, or the case folders do not behave as the sealed pair says. It runs the
   reviewer's commands, so score only records from a reviewer whose commands you are willing to run.

Nothing here calls a model. The reviewer is your own session or a subagent on the subscription; a run through a
paid API needs a budget first. One pair per lens shows the lens can fire and stay quiet, not its recall on real
changes. Calibration runs on its own, never inside the task gate.
