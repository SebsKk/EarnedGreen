"""Give the 0.7.12 release notes their knowledge claims, on a clone with the payload installed.

    python -B add_release_claims.py <clone>

knowledge check fails on a release note section no card cites, so a release that leaves this out turns the bundle
red: 0.7.11 added the same claims to tool-eg-ci-steps in its release commit. Each quote is checked by knowledge ack.
The promoted_by claims of rule-eg-model-mapping-changes-gated and tool-promote-and-rollback quote a manifest field
whose section holds the release number. Their text is unchanged and still true, so they only need the new hash."""
import json
import subprocess
import sys
from pathlib import Path

NOTES = "Runtime/stable/release-notes/0.7.12.md"
CLAIMS = [
    ("Release 0.7.12: Earned Green stops a change only for a real defect and tells the right person in Slack.",
     "Release 0.7.12", "Earned Green now stops a change only for a real defect, and when it stops one it tells the right person in Slack."),
    ("Release 0.7.12: the replay of 88 failed runs gave 34 blocks, 8 red not charged, 9 setup lines and 37 with no block, with no real problem missed.",
     "Release 0.7.12", "34 block, 8 are red but not charged to the author, 9 are one setup line, 37 no longer block, and no real problem was missed."),
    ("Release 0.7.12: anything gate-policy.json does not list blocks.",
     "What changes in your CI", "Anything not listed blocks, so a new rule or a typo can only be too strict."),
    ("Release 0.7.12: a skip or xfail marker blocks only on a test that existed at the base.",
     "What changes in your CI", "A skip or xfail marker blocks only on a test that existed at the base."),
    ("Release 0.7.12: the dependency audit blocks only when the change adds or moves the package.",
     "What changes in your CI", "It blocks only when your change adds or moves the package."),
    ("Release 0.7.12: the eg-notify job runs only on a red run.",
     "What changes in your CI", "A red run starts one short job, `eg-notify`. A green run starts nothing."),
    ("Release 0.7.12: bars are read at the base, so a change cannot loosen its own gate.",
     "What changes in your CI", "are read at the base, so a change cannot loosen its own gate."),
    ("Release 0.7.12: moving the pin without issues: write on the calling job stops the workflow from starting.",
     "How to get it", "Without this line the workflow cannot start."),
    ("Release 0.7.12: without EG_SLACK_BOT_TOKEN a red run sends nothing and nothing else changes.",
     "How to get it", "Without the secret a red run sends nothing and nothing else changes"),
    ("Release 0.7.12: accepted-findings.json replaces the test-change-approved label.",
     "How to clear a false alarm", "This replaces the `test-change-approved` label, which cannot work on a push."),
    ("Release 0.7.12: 12 of the 88 replayed runs still block with no real defect, over the 10 percent bar.",
     "Not claimed", "12 of the 88 replayed runs (13.6 percent) still block with no real defect, over our 10 percent bar."),
    ("Release 0.7.12: no real Slack message has been sent yet.",
     "Not claimed", "No real Slack message has been sent yet."),
    ("Release 0.7.12: a forged green blocks a merge only where branch protection requires eg-notify.",
     "Not claimed", "so it blocks a merge only where branch protection requires that job."),
]


def main():
    clone = Path(sys.argv[1]).resolve()
    path = clone / "Knowledge/data/cards/tool-eg-ci-steps.json"
    card = json.loads(path.read_text(encoding="utf-8"))
    have = {c["text"] for c in card["claims"]}
    add = [{"text": t, "source": {"path": NOTES, "locator": loc, "quote": q}, "section_hash": ""}
           for t, loc, q in CLAIMS if t not in have]
    at = max(i for i, c in enumerate(card["claims"]) if c["source"]["path"].endswith("0.7.11.md"))
    card["claims"][at + 1:at + 1] = add
    path.write_text(json.dumps(card, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n")
    cli = [sys.executable, "-B", "awbp/awbp.py", "knowledge"]
    for card_id in ("tool-eg-ci-steps", "rule-eg-model-mapping-changes-gated", "tool-promote-and-rollback"):
        subprocess.run(cli + ["ack", card_id], cwd=clone, check=True, capture_output=True)
    subprocess.run(cli + ["build"], cwd=clone, check=True, capture_output=True)
    print("claims added", len(add))


if __name__ == "__main__":
    main()
