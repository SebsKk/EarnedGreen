"""Write promotion/notes-0.7.4.md, the 0.7.4 release notes this package ships (build_payload.py turns it into CRLF).

    python -B promotion/make_notes.py [--root <repo>]

Source: the drafted notes of candidate A (workstreams/2026-10-03-review-and-security/stable-drafts/Runtime/stable/
release-notes/0.7.4.md). Its items (1), (2) and (4) are kept word for word; item (3) keeps every owner ruling word
for word and only its last sentence changes, because O4 now ships in this release and O7 needed no Stable change
(PLAN.md change log, 2026-10-04); the headline and the opening widen to the whole batch (candidates A and B merged
into one 0.7.4 candidate); items (5) to (14) are new, one per Stable change of candidate B and the P4b init
wrapper (stable-drafts/HOOKS.md, artifacts/build-P4b.md, artifacts/build-G1-G17.md); NOT CLAIMED keeps the drafted
sentence and adds the hook claims; VERIFIED is filled from this candidate's run (VERIFIED below, kept in step with
evidence/promotion-evals.json by release_evals.py, which fails EV-NOTES-TEXT when the count differs); AFTER
PROMOTION is the drafted list widened. One paragraph, ASCII, no dash as punctuation.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
DRAFT = "workstreams/2026-10-03-review-and-security/stable-drafts/Runtime/stable/release-notes/0.7.4.md"

HEADLINE = ("SOURCES BEFORE CARDS, AND HOOKS THAT NEVER PERMANENTLY BLOCK A DEVELOPER: THE CHECKED SOURCES PAGE FOR "
            "CODE REVIEW, TESTS FIRST AND APPLICATION SECURITY, REPOSITORY SETUP AS ONE PLANNER, AND THE SAFETY HOOKS "
            "REBUILT UNDER OWNER RULE D6; NO CARD OR CORE CHANGE, NO NEW MEASUREMENT.")
OPENING = ("Candidate: one Stable candidate for the review and security plan (workstreams/2026-10-03-review-and-security/"
           "PLAN.md), which merged its candidates A (step P3, the sources page and these notes) and B (the hooks, "
           "repository setup and the secret hygiene eval of steps P4 and P4b) into this release on 2026-10-04. Why the "
           "sources come first: every card claim must quote a file in this repository, and the knowledge check refuses "
           "Research/, workstreams/ and the operating contracts, so until these facts sit in a promoted file no planned "
           "card can pass the knowledge check (Knowledge/AUTHORING.md, Where a card's authority comes from).")
ITEM3_OLD_WHY = ("Why: cards and gate code built in step P4 follow these rulings, and the ones that change Core, policy or "
                 "the knowledge check (O4 hooks default, O7 retire_when required) ship later through Stable candidate B "
                 "(PLAN.md P5), not in this release.")
ITEM3_NEW_WHY = ("Why: cards and gate code built in step P4 follow these rulings. O4 ships in this release (item 10). O7 "
                 "needed no Stable change, because the knowledge check and Knowledge/AUTHORING.md that carry it are not "
                 "Stable files; it is built outside this release.")

NEW_ITEMS = [
    "(5) OWNER DECISIONS D5 AND D6, 2026-10-04. What changed: two owner rulings are recorded here as he gave them. D5: "
    "setting up a repository with Earned Green is one connected capability, reachable from the Agent Hub as well as the "
    "clone. One Python setup planner (the pointer block, the hooks, the settings, the pre-push hook, and the CI and test "
    "templates fitted to the repository) is the single source, and tools/init.ps1 and a hosted read only tool, "
    "eg_repo_setup, both use it. The hosted tool returns the plan (files, content, hashes, conflicts); the agent writes "
    "it locally, never the remote server; existing different settings are never overwritten. D6: hooks never "
    "permanently block developers and stay as quiet as possible. A person can always push, and a skip is logged with "
    "its reason. Agents get a hard deny only for clear harm: a secret in the change, a force push to or deletion of the "
    "default branch, or editing existing tests inside an active awbp task. Borderline actions ask the person in one "
    "click. The Stop hook is a one time nudge on fast checks, only when code changed. Hooks fail open on their own "
    "errors, except the secret scan. Every block, ask and skip is counted locally for the keep review. Why: items (6) to "
    "(12) are built to these two rulings, and a later reader of a hook or of init needs the ruling it follows in a "
    "promoted file.",
    "(6) COMMAND HOOK: DENY, ASK OR ALLOW. What changed: Claude/hooks/block-dangerous-command.ps1 is rewritten around "
    "three answers, with its helpers in the new shared file Claude/hooks/eg-hook-lib.ps1. It refuses only a force push "
    "to the default branch (any force flag, a plus refspec, or an implicit push while on that branch) and deleting the "
    "default branch. It asks the person about a direct push to the default branch, any other force push or branch "
    "deletion, --no-verify on a commit or a push, a core.hooksPath override, git reset --hard, git clean -f, rm -rf in "
    "every flag form and its PowerShell and cmd forms, disk formatting, a download piped into a shell, drop table, "
    "drop database, drop schema and truncate table. Everything else is allowed silently. The default branch comes from "
    "the repository's hook settings, else from git, else main and master, and an unknown answer never denies. Under the "
    "PowerShell hook shell (Windows without Git Bash) an ask cannot reach Claude Code, so the .cmd entry points set "
    "EG_HOOK_VIA=cmd and the hook refuses there instead, with a reason saying the person can run the command or install "
    "Git Bash. Why: D6. The old hook refused every rm -rf and git reset --hard outright, which stopped people as well as "
    "agents; the same commands now reach the person, who decides.",
    "(7) EXISTING TESTS FROZEN ONLY DURING A LIVE AWBP TASK. What changed: Claude/hooks/protect-files.ps1 refuses an edit "
    "of an existing test file, or of a file .agentic/baseline.json pins, only while an awbp task is live (read from the "
    "task lock awbp already writes), and asks before an edit of the hook settings then; new test files stay allowed, and "
    "in an ordinary session test files are not blocked at all. EG_ALLOW_TEST_EDIT=1 is the owner override. The hook "
    "still refuses secrets, hidden eval material and the Stable governance surface, and still fails closed, because it "
    "guards secrets. It also reads notebook_path for NotebookEdit, which it used to miss, so it refused every notebook "
    "edit. Why: D6 names editing existing tests inside an active awbp task as clear harm, and only there.",
    "(8) STOP HOOK: ONE NUDGE, THEN IT LETS GO. What changed: new Claude/hooks/stop-checks.ps1 and stop-checks.cmd, and a "
    "Stop entry in Claude/templates/settings.json and in this repository's .claude/settings.json, in the same fail "
    "closed command shape as the other hooks, timeout 60 seconds. The hook acts only when the repository lists fast "
    "checks in .claude/earned-green-hooks.json (example: Claude/templates/earned-green-hooks.json), git shows changed "
    "code files, and that state of the code was not nudged before; then a failing check is told to Claude once, with "
    "the command and the end of its output. The second attempt to finish always goes through, as does any stop with "
    "nothing configured, a slow or missing check, or EG_STOP_CHECKS=off. This repository configures no checks, so here "
    "it stays silent. Why: D6, a nudge and not a wall; a guessed command could run the full suite every turn or pass "
    "forever, so the hook never guesses one.",
    "(9) GIT PRE-PUSH HOOK. What changed: new Claude/templates/pre-push, installed by init into a clone's hooks folder "
    "with the path of this checkout written in. For each pushed ref it runs awbp/secret_scan.py and awbp/test_integrity.py "
    "on the change. A secret finding stops the push, and so does a secret scan that cannot run (it fails closed). A test "
    "integrity finding is printed and logged as a warning and the push goes on. EG_SKIP_CHECKS with a reason skips both "
    "and logs the skip; git push --no-verify skips the hook, as git always allows. Why: D6, a person can always push, "
    "and a secret in the change is the one clear harm the hook stops.",
    "(10) INIT: ONE SETUP PLANNER, HOOKS ON BY DEFAULT. What changed: tools/init.ps1 is now a thin wrapper over "
    "awbp/repo_setup.py, the one setup planner, which the hosted read only tool eg_repo_setup also uses, so both give "
    "the same plan for the same repository. Hooks are installed by default when a repository is set up: "
    ".claude/settings.json, Claude/hooks/ and the pre-push hook; -NoHooks opts out. A different existing "
    ".claude/settings.json is never overwritten: by default init keeps it, installs no Claude hook files, prints the "
    "merge to do by hand and still writes the pointer block and the pre-push hook; with -InstallHooks named it stops "
    "before writing anything, as before. The CI and security templates are written by default too, fitted to the "
    "repository, and -NoCI opts out. -PlanJson prints the whole plan and writes nothing. init now needs Python 3.11 or "
    "newer. In this checkout itself nothing is installed. Why: D5 makes setup one capability with one source, and O4 "
    "puts hooks on by default for repositories set up with Earned Green.",
    "(11) LOCAL COUNTS OF EVERY BLOCK, ASK AND SKIP. What changed: every deny, ask, Stop nudge, slow or missing check, "
    "hook error, pre-push stop, warning and skip appends one line to EG_HOOK_LOG, else to "
    "~/.earned-green/hook-events.jsonl: the time, the hook, the decision, the rule, the repository folder name and a "
    "short reason, with command text cut to 200 characters. Nothing leaves the machine, and a log that cannot be "
    "written never fails a hook. Why: D6, so the keep review can see which hooks are noisy; demoting a hook stays an "
    "owner ruling (O6).",
    "(12) SECRET HYGIENE EVAL READS THE ONE PATTERN LIST. What changed: Evals/tools/check-secret-hygiene.ps1 no longer "
    "carries its own three patterns. It reads awbp/secret-patterns.json, the list the gate, the pre-push hook and CI "
    "read, applies the placeholder rule and the high entropy rule (with a PowerShell twin of the Python entropy "
    "function) and an allowlist, and writes path, line, pattern and a masked fingerprint, never a value. Its report "
    "keeps the old keys and adds schema_version 2. The new Evals/tools/secret-allowlist.json holds the 17 findings it "
    "makes on this checkout, each a test fake or a digest under a name ending in secret or pwd, each with its reason "
    "and its exact fingerprint. Why: one list of secret patterns instead of several that drift apart.",
    "(13) SECURITY HOOKS EVAL. What changed: Evals/test-security-hooks.ps1 now holds 225 cases. It keeps every earlier "
    "launcher, fail closed and install case, expects an ask for the destructive commands that used to be refused, and "
    "adds a case for each rule above, including those D6 asked for by name: a person's skip of the pre-push checks goes "
    "ahead and is logged, the Stop hook allows the second attempt, a stop_hook_active flag alone allows, a change with "
    "no code file triggers nothing, the person's off switch and an unconfigured repository are silent, a slow check is "
    "counted and lets the stop through, a broken command hook fails open with a note, and every block, ask and skip is "
    "counted locally. Why: each rule is shown working, and each case was seen failing when the rule was put back wrong.",
    "(14) OPERATING CONTRACT CORRECTED. What changed: Claude/OPERATING_CONTRACT.md line 85 promised that protect-files "
    "blocks test files and that the command hook catches curl piped to bash and drop table; the shipped hooks did "
    "neither. The line now says what the hooks do: the test rule applies only during a live awbp task, and the command "
    "hook refuses only a force push to or deletion of the default branch and asks about the rest. The Stop paragraph now "
    "describes the shipped nudge hook instead of a hypothetical verify script. Why: the contract is reference text, and "
    "it must not promise what the hooks do not do.",
]
NOT_CLAIMED_ADD = (" Nor is it claimed that the hooks catch every harmful command or every test edit (an agent can still "
                   "change a frozen test through the shell, which the pre-submit gate catches at the end of the task), "
                   "that asks reach the person under the PowerShell hook shell (they become refusals there), or that "
                   "the local counts have been read by anyone yet.")
VERIFIED = (
    "VERIFIED before promotion (evidence/promotion-evals.json, 13 of 13 blocking checks): the payload files are exactly "
    "the drafted Stable files plus these notes and the allowlist, and apply byte for byte to a copy of the current "
    "Stable; the manifest changes only the release fields; tools/doctor.ps1 passes on both copies with the same status "
    "apart from the knowledge layer and reads release 0.7.4; on two scratch copies of the repository taken at the same "
    "moment, all 119 awbp suites and the Evals give the same result on the payload copy as on the base copy, or add "
    "cases, and each difference is explained (three suites skip and one check fails only until the 8 init claims are "
    "re-quoted, and one WSL suite is flaky on both copies); the security hooks eval passes 225 of 225 cases on the "
    "payload copy (133 of 133 on the base copy), the D6 cases included, and independent probes see the command hook "
    "refuse only the 7 force pushes to or deletions of the default branch, ask about 11 borderline commands and allow 7 "
    "ordinary ones; init gives the same plan as awbp/repo_setup.py and the eg_repo_setup tool on 5 fixture repositories "
    "in 8 variants; the secret hygiene eval passes on the payload copy with the allowlist and finds exactly its 17 "
    "entries without it. Zero provider calls.")
AFTER = (
    "AFTER PROMOTION: apply the candidate's non-Stable edits (two awbp test files whose block example moves from git "
    "reset --hard to a force push of the default branch, and the .gitattributes line that keeps "
    "Claude/templates/pre-push LF); re-quote the 8 card claims that quote functions tools/init.ps1 no longer has "
    "(tool-bootstrap-init 7, tool-agentic-dispatcher 1) to awbp/repo_setup.py, and re-read and ack the claims whose "
    "source section changed (both listed in the candidate's evidence); cover Setup/review-and-security-sources.md, "
    "these notes and the other new files the knowledge check lists with a card or an exclusion with a reason, as "
    "AUTHORING requires; rebuild the knowledge index (python -B awbp/knowledge.py build); then write the cards of the "
    "synthesis card tables, each quoting only this page, these notes, Core, BENCHMARKS.md, earlier release notes and "
    "shipped code, through candidates, an independent re-audit and then current; and decide whether "
    "Setup/evidence-and-external-corroboration.md section 6 points to the new page for the ImpossibleBench and system "
    "card numbers. A repository set up before this release gets the new hooks by running tools/init.ps1 again.")


def build(root: Path) -> str:
    draft = (root / DRAFT).read_bytes().decode("utf-8")
    if "\r" in draft:
        raise SystemExit("expected the drafted notes in LF")
    head, body = draft.split("\n\n", 1)
    if head != "# Release 0.7.4":
        raise SystemExit("unexpected heading in the drafted notes")
    body = body.strip()
    i1, i2, i3, i4 = (body.index(f"({n}) ") for n in (1, 2, 3, 4))
    nc, ver = body.index("NOT CLAIMED:"), body.index("VERIFIED before promotion")
    items = [body[i1:i2].strip(), body[i2:i3].strip(), body[i3:i4].strip(), body[i4:nc].strip()]
    if items[2].count(ITEM3_OLD_WHY) != 1:
        raise SystemExit("item (3)'s last sentence is not as drafted")
    items[2] = items[2].replace(ITEM3_OLD_WHY, ITEM3_NEW_WHY)
    not_claimed = body[nc:ver].strip() + NOT_CLAIMED_ADD
    text = " ".join([HEADLINE, OPENING] + items + NEW_ITEMS + [not_claimed, VERIFIED, AFTER])
    if any(ord(c) > 127 for c in text):
        raise SystemExit("not ASCII")
    return "# Release 0.7.4\n\n" + text + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=str(HERE.parents[3]))
    a = ap.parse_args()
    out = HERE / "notes-0.7.4.md"
    out.write_bytes(build(Path(a.root)).encode("utf-8"))
    print("wrote", out.name, out.stat().st_size)
