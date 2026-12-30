"""Rewrite each retired card's "Retired 2026-10-03: ..." sentence as a plain reason (the first pass copied
reviewer phrasing), and point lesson-verify-refactor-by-differential at the capture format's real home.
Run from the Earned Green checkout root."""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, "awbp")
import knowledge as K  # noqa: E402

PROFILE = ("it restates one row of Models/profiles.json and the command tool-model-route already gives; the "
           "resolver applies the profile's risk ceiling and human gate itself (awbp/resolve_capability_profile.py)")
REASONS = {
    "definition-adversary-verdicts": "awbp adversary prints what each of its four verdicts means when it runs, and "
                                     "tool-awbp-adversary carries the caveats, so this definition adds nothing an agent needs",
    "definition-profile-adversarial-review": PROFILE,
    "definition-profile-architecture-high-risk": PROFILE + "; approval for irreversible actions stays with "
                                                 "rule-human-approval-irreversible-actions and the block-dangerous-command hook",
    "definition-profile-balanced-daily": PROFILE,
    "definition-profile-creative-design": PROFILE,
    "definition-profile-deep-implementation": PROFILE,
    "definition-profile-fast-low-risk": PROFILE,
    "definition-profile-research-synthesizer": PROFILE,
    "definition-profile-research-worker": PROFILE,
    "rule-derive-risks-from-real-surfaces": "generic risk prose the current model already applies; the same kind of "
                                            "template measured identical scores (deadend-prose-instruction-inert), and its "
                                            "concrete cases stay as their own cards",
    "rule-no-hardcoded-content-collections": "no recorded failure behind it, not a verification control, and the Core "
                                             "frontend-runtime module keeps the sentence for anyone who needs it",
    "rule-orient-proportionally": "current Claude Code and Codex explore before the first edit and scale it to the "
                                  "task; Core runtime rule 2 keeps the sentence",
    "tool-notes-bank": "notes as a lever measured no lift (BENCHMARKS.md Null 3); the tool stays as process memory, "
                       "described in its own MCP tool text",
}
cards = Path("Knowledge/data/cards")
for cid, why in REASONS.items():
    f = cards / f"{cid}.json"
    c = json.loads(f.read_text(encoding="utf-8"))
    assert c["status"] == "retired", cid
    d = c["evidence"]["detail"]
    new, n = re.subn(r"Retired 2026-10-03: .*$", f"Retired 2026-10-03: {why} (keep review review-2026-10-03).", d, flags=re.S)
    assert n == 1, cid
    c["evidence"]["detail"] = new
    f.write_text(K.fmt_card(c), encoding="utf-8", newline="\n")
f = cards / "lesson-verify-refactor-by-differential.json"
c = json.loads(f.read_text(encoding="utf-8"))
old = "(tool-oracle-cli-guards gives the command and its capture program)"
assert old in c["do"][0]
c["do"][0] = c["do"][0].replace(old, "(tool-oracle-cli-guards gives the command; Setup/oracle-guide.md gives the "
                                     "capture program's output format)")
f.write_text(K.fmt_card(c), encoding="utf-8", newline="\n")
print("ok")
