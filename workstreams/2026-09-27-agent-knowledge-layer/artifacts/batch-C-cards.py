#!/usr/bin/env python3
"""Batch C card generator: tool- and procedure- cards.

Writes Knowledge/data/cards/<id>.json for every card below, computing each
claim's section_hash from its located section and refusing (exit 1) when a
quote is not found verbatim there. Run from the Earned Green root:

    python -B workstreams/2026-09-27-agent-knowledge-layer/artifacts/batch-C-cards.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge  # noqa: E402

M = "Runtime/stable/manifest.json"
EG = "<earned-green>"


def C(text, path, locator, quote):
    return {"text": text, "path": path, "locator": locator, "quote": quote}


def tool(cli, mcp=None, read_only=True, platform="any"):
    return {"cli": cli, "mcp_tool": mcp, "read_only": read_only, "platform": platform}


def chk(text, kind="mechanical"):
    return {"text": text, "kind": kind}


CARDS = []


def card(**kw):
    CARDS.append(kw)


# ─────────────────────────────────────────────────────────── oracle sources
card(
    id="tool-oracle-plan", type="tool",
    title="Ask where the oracle comes from before starting work",
    summary=("Before planning checks, run oracle_plan on the repository: it ranks the checking sources the repo "
             "can actually supply (fix history, live data, existing tests, host conventions, the task text) and says "
             "WEAK when only the task description is available, so you know up front what a green will be worth."),
    strength="mechanism",
    detail=("Release 0.6.4 (oracle_plan.py, asked before the mode); ladder from release 0.6.3: diff-derived, data and "
            "repo-tests rank 4; host, relation, acceptance and finding 3; spec 2; authored and council 1; model review 0. "
            "The ladder rests on measurements of the sources, not of this tool: diff-derived predicates with a forcing "
            "loop on vextrum-era-v3-gen4 (88.7 vs 33.3) and portal-insights-era-v1 (71.3 vs 43.0), 0 to 100 scale, "
            "3 valid trials per arm; agent-authored admitted checks zero lift (9 runs); spec-derived grading saturated "
            "on the idea-tracker build (one trial per arm) while the owner found four defects by eye. The tool itself is "
            "unmeasured infrastructure (CAPABILITIES.md); detector defects were fixed in releases 0.6.4 to 0.6.7."),
    tier="headline", scope="portable",
    applies_when="starting work on a repository and deciding how the result will be checked",
    concerns=["no-ground-truth", "unfamiliar-codebase", "evidence-provenance"],
    phases=["orient", "plan"],
    do=[
        f"Run python {EG}/awbp/oracle_plan.py --repo <repo> [--task-file task.txt]; add --out plan.json only to keep the "
        "full near-miss list (its only write). Over MCP the same plan is the oracle_plan tool with {repo, task}.",
        "Read each evidence line (how many commits look like fixes, which files counted as tests and which config "
        "declared them, which host files exist), not only the STRONG, WORKABLE or WEAK verdict.",
        "STRONG: build the oracle from the rank-4 source before writing code (oracle_cli derive from a fix commit, the "
        "repo's own suite, or a fact ledger over live data). WORKABLE: extract host conventions with host_rules "
        "instead of copying them by hand.",
        "WEAK: proceed if needed, but state in the plan and in the final report that a green only means the work "
        "agrees with its own description.",
    ],
    check=[chk("The plan names the strongest available oracle source, its rank and the verdict, and a WEAK verdict "
               "is repeated in the final report.")],
    limits=[
        "It ranks sources and builds no checks. diff-derived counts as available when any of the last 200 commit "
        "subjects contains fix, bug, correct, repair or regress, which does not prove a usable before/after pair exists.",
        "repo-tests (and so STRONG) is reported whenever test files exist, even if the suite is red or never exercises "
        "the task; awbp.py init is what runs the suite.",
        "It runs git ls-files and git log in the target through a hardened wrapper that disables repo-configured "
        "programs; no model calls.",
    ],
    claims=[
        C("oracle_plan was added in release 0.6.4 and ranks sources by the measured ladder.", M, "release_0_6_4_delta",
          "(1) WHERE DOES THE ORACLE COME FROM (oracle_plan.py, new; asked BEFORE the mode). It detects which oracle "
          "sources this repo can actually supply and ranks them by the measured ladder"),
        C("Spec-only repositories are reported WEAK.", M, "release_0_6_4_delta",
          "A spec-only repo is reported WEAK with the reason stated, because a green from a spec-only instrument means "
          "the work agrees with its own description."),
        C("Spec-derived grading saturated on the idea-tracker build.", M, "release_0_6_3_delta",
          "spec-derived SATURATED on family-4 (both arms near-perfect while the owner's eye found four defects none of "
          "them saw)"),
        C("The documented command.", "README.md", "The four questions it asks before work starts",
          "python awbp/oracle_plan.py --repo /path/to/your/repo"),
    ],
    related=["tool-oracle-plan-test-discovery", "tool-oracle-cli-derive", "tool-host-rules",
             "finding-diff-derived-predicates-narrow", "deadend-agent-authored-checks"],
    covers=["tool-mcp-oracle-plan", "tool-oracle-plan-cli", "mechanism-oracle-plan-ranks-sources",
            "mechanism-spec-only-repo-reported-weak", "procedure-oracle-plan", "definition-oracle-plan-weak",
            "deadend-spec-derived-saturated-family4"],
    tool=tool(f"python {EG}/awbp/oracle_plan.py --repo <repo> [--task-file F] [--out F]", "oracle_plan"),
)

card(
    id="tool-oracle-plan-test-discovery", type="tool",
    title="How oracle_plan decides which files are the repo's own tests",
    summary=("oracle_plan counts a repo's tests from git-tracked files matched against declared test configs, name "
             "shapes and test folders, and prints unmatched test-looking files as near misses; read those lines before "
             "trusting the count or the rank-4 verdict it drives."),
    strength="mechanism",
    detail=("Rebuilt across releases 0.6.5 to 0.6.7 after silent under- and over-reports on real repositories "
            "(vendored node_modules tests and benchmark-run copies counted as own tests; monorepo packages dropped; "
            "*.spec.ts matched nothing). Release 0.6.7 cross-checked counts against git on four structurally different "
            "repositories (668 test files on a 4,925-commit JS monorepo, exact match with an independent count); "
            "awbp/tests/test_test_discovery.py has 40 cases. Known limit stated in release 0.6.6: a vendored copy with a "
            "manifest, no .git and an unconventional directory name is counted."),
    tier="supporting", scope="portable",
    applies_when="an oracle_plan result will decide whether a repository's own tests can serve as the oracle",
    concerns=["broken-instrument", "unfamiliar-codebase"],
    phases=["orient", "verify"],
    do=[
        "Know the order it counts in: files git tracks (a directory walk only outside git); patterns declared in jest, "
        "vitest, playwright, pytest or mocha config (about 20 config files); built-in test name shapes matched by "
        "token, never substring; any file under test/, tests/, __tests__/, spec/ or e2e/.",
        "Read the repo-tests evidence line: it names an example test file and the config files whose declared "
        "patterns were read.",
        "Review the near-miss list (test-adjacent files that matched no pattern); more than five are summarised, and "
        "oracle_plan.py --out writes the full list.",
        "Paths under a nested .git or a directory named for fixtures are excluded on purpose; a nested package "
        "manifest no longer excludes anything (reversed in release 0.6.6 because it dropped monorepo suites).",
    ],
    check=[chk("The test count used in the plan was compared with the evidence line and each near miss was reviewed.",
               "judgement")],
    limits=[
        "Beyond what the repo declares it is heuristic: jest extglob groups are loosened to a wildcard (over-matches "
        "slightly, never under-matches), and a vendored copy with a manifest but no .git is still counted.",
        "Files the test matcher recognises are never offered as host conventions (a theme-toggle spec file once was).",
    ],
    claims=[
        C("Layer 1 reads declared test configuration.", M, "release_0_6_7_delta",
          "(1) READ WHAT THE REPOSITORY DECLARES. Test patterns are configuration, not folklore: jest/vitest testMatch "
          "and include, playwright testMatch and testDir, pytest python_files and testpaths, mocha spec, across 20 "
          "config files."),
        C("Near misses are printed, not filed.", M, "release_0_6_7_delta",
          "(3) NEAR MISSES ARE PRINTED, NOT FILED. Anything test-adjacent that matched nothing is counted and named in "
          "the report."),
        C("The walk asks git first.", M, "release_0_6_6_delta",
          "(3) THE WALK NOW ASKS GIT FIRST. `git ls-files` is the authoritative answer to what a repository's own "
          "material is"),
        C("Only a nested .git marks a nested repository.", M, "release_0_6_6_delta",
          "`.git` is now the only nested-repository signal kept, because it is the only one that means what it says."),
        C("Counting vendored files hands out a rank-4 oracle that does not exist.", M, "release_0_6_4_delta",
          "A detector that counts vendored or generated files hands out a rank-4 oracle that does not exist."),
    ],
    related=["tool-oracle-plan", "lesson-silent-under-counting"],
    covers=["mechanism-read-declared-test-config", "mechanism-test-directory-rule",
            "mechanism-near-misses-printed-not-filed", "mechanism-git-ls-files-first",
            "mechanism-nested-git-only-signal", "mechanism-single-walk-regex-test-shapes",
            "mechanism-ownership-rule-nested-manifest-fixtures", "mechanism-host-candidates-exclude-tests",
            "lesson-detector-counting-vendored-files"],
    tool=tool(f"python {EG}/awbp/oracle_plan.py --repo <repo> --out plan.json", "oracle_plan"),
)

card(
    id="tool-commit-miner", type="tool",
    title="Find fix commits worth turning into checks",
    summary=("commit_miner ranks a repository's recent commits by how well each would replay as a check (fix-like "
             "message, one or a few focused source files, a single parent) and gives the before and after refs for "
             "oracle_cli derive; which commits matter stays your judgement."),
    strength="mechanism",
    detail=("Promoted in release 0.6.0, self-validated by surfacing the commit the repository's own fixture was "
            "hand-built from. CAPABILITIES.md lists it beside oracle_cli derive as measured positive on two families "
            "because it chose the commits there; it was never measured on its own. Scoring: fix-like subject 3 points, "
            "one or two source files 2 (otherwise 1), churn 10 to 400 lines 1; merges, commits touching more than the "
            "source-file cap and churn under 5 lines are skipped."),
    tier="supporting", scope="portable",
    applies_when="looking for past repairs in a repository's history to derive checks from",
    concerns=["no-ground-truth", "regression-risk"],
    phases=["orient", "plan"],
    do=[
        f"python {EG}/awbp/commit_miner.py --repo <repo> [--limit 400] [--max-source-files 4] [--top 15] "
        "[--output candidates.json]; the JSON output gives each candidate's before_ref (sha^) and after_ref (sha).",
        "Pick commits whose fix is a behaviour a capture can observe, then pass them to oracle_cli derive as "
        "--before-ref and --after-ref.",
    ],
    check=[chk("The chosen commit's fix is an observable behaviour, not a formatting, config or dependency change.",
               "judgement")],
    limits=[
        "A heuristic over commit subjects and file statistics; it cannot tell whether a fix is observable or whether "
        "replaying it would leak the answer to a task.",
        "Runs one hardened git log in the target; writes only with --output.",
    ],
    claims=[
        C("commit_miner in the 0.6.0 promotion.", M, "notes",
          "commit_miner (ranks history's replay-worthy fixes; self-validated by surfacing the commit our own fixture "
          "was hand-built from)"),
        C("Measured only as part of the derive win.", "CAPABILITIES.md", "A. Measured positive",
          "yes, same 2 families (it chose the commits)"),
        C("It ranks; a person chooses.", "Setup/oracle-guide.md", "What this measurably is NOT",
          "`tools/adaptive/commit_miner.py` ranks candidates, you choose."),
    ],
    related=["tool-oracle-cli-derive", "procedure-oracle-cli-pins"],
    covers=["tool-commit-miner", "mechanism-commit-miner", "guidance-commit-miner-you-choose"],
    tool=tool(f"python {EG}/awbp/commit_miner.py --repo <repo> [--limit N] [--top N] [--output F]"),
)

card(
    id="procedure-write-capture", type="procedure",
    title="Write the capture script that oracle_cli needs",
    summary=("The only code you write for oracle_cli is a capture: a program that runs your code over 10 to 30 "
             "documented example inputs and prints one JSON object mapping each input id to the ordered list of what "
             "the code decided (content, records, calls), never layout, coordinates or timing."),
    strength="mechanism",
    detail=("Setup/oracle-guide.md, promoted with oracle_cli in release 0.6.0; the guide says its capture guidance was "
            "learned the hard way, twice (the evidence files are not in Stable). Release 0.6.2 records the same failure "
            "one layer down: on vextrum-dataflow-era-v1 a recording stub pinned the reference's column aliases and "
            "schema, and every arm scored flat."),
    tier="supporting", scope="portable",
    applies_when="deriving mechanical checks for a repository with oracle_cli derive or guards",
    concerns=["no-ground-truth", "misjudging-checks", "nondeterministic-output"],
    phases=["implement", "verify"],
    do=[
        "Take 10 to 30 inputs from the repository's own documented examples and sample data; invented inputs outside "
        "the documented domain produce predicates that reject correct implementations.",
        "For each input record what the code decided: output content, emitted records, calls your test double saw, "
        "rows written. Leave out coordinates, layout, timestamps and anything the test double itself invents.",
        "Print exactly one JSON object {\"input-id\": [\"piece\", ...]} to stdout and exit 0; a non-zero exit, "
        "non-JSON output or an empty object stops oracle_cli. An input that errors can print a non-list value.",
        "Name the interpreter as {python} in --capture and give the script an absolute path: oracle_cli runs it with "
        "the checked-out tree (a temporary worktree for derive) as the working directory.",
        "Run it twice on the unchanged tree; differing output is nondeterminism to fix or to expect as a finding.",
    ],
    check=[chk("Every observable is something the code decided, taken from documented inputs.", "judgement"),
           chk("Two runs on the unchanged tree print identical JSON.")],
    limits=[
        "A capture that pins what a test double invents (column aliases, schemas, formatting) measures the double, "
        "not the code.",
        "A capture for a CLI tool is often about five lines: run it on fixed inputs and json.dumps the collected "
        "stdout lines.",
    ],
    claims=[
        C("What a capture is.", "Setup/oracle-guide.md", "The one thing you write: a capture",
          "A capture is any program that runs YOUR code over YOUR inputs and prints one"),
        C("Capture decisions, not layout.", "Setup/oracle-guide.md", "The one thing you write: a capture",
          "* Capture what the code **decided** (content, records, calls) — never layout,"),
        C("Inputs: documented examples, 10 to 30 of them.", "Setup/oracle-guide.md",
          "The one thing you write: a capture", "* 10–30 inputs covering the behaviour's surface beats 3 clever ones."),
        C("A recording stub pinned the reference's schema.", M, "release_0_6_2_delta",
          "because the recording stub served rows in the reference's column aliases and pinned the fix-invented "
          "watermark schema"),
        C("oracle_cli materializes each ref in a throwaway worktree.", "awbp/oracle_cli.py", "",
          "materializes each ref in a THROWAWAY git worktree of the user's"),
    ],
    related=["procedure-oracle-cli-pins", "tool-oracle-cli-derive", "tool-oracle-cli-guards"],
    covers=["procedure-write-capture", "procedure-cli-capture-python-placeholder", "definition-capture-shape",
            "guidance-capture-decisions-not-layout", "guidance-capture-inputs-from-documented-examples",
            "guidance-capture-10-to-30-inputs"],
    tool=None,
)

card(
    id="procedure-oracle-cli-pins", type="procedure",
    title="Build mechanical checks for any repository with oracle_cli",
    summary=("To get checks no model wrote for your own repository, write a capture script, then use oracle_cli derive "
             "(from a real fix commit) or guards (from today's behaviour) to produce pins, and oracle_cli evaluate to "
             "grade any working tree against them."),
    strength="mechanism",
    detail=("Promoted in release 0.6.0 (user story: point oracle_cli at your own repository and write a few-line "
            "capture; a gate test builds a foreign repo and walks the whole CLI path); relational predicates in "
            "release 0.6.1. The measured lift (release 0.6.2) is for a forcing loop over a frozen suite of derived "
            "predicates on two hard families; see the derive and guards cards for scope. The entry point is "
            "awbp/oracle_cli.py; Setup/oracle-guide.md still shows tools/adaptive/oracle_cli.py, which does not exist."),
    tier="supporting", scope="portable",
    applies_when="checks are needed that the implementing agent did not write, from history (derive) or from current behaviour (guards)",
    concerns=["regression-risk", "nondeterministic-output", "no-ground-truth"],
    phases=["implement", "verify"],
    do=[
        "Write a capture script that prints one JSON object of input id to the list of what the code decided.",
        f"History available: python {EG}/awbp/oracle_cli.py derive --repo <repo> --before-ref <fix>^ --after-ref <fix> "
        "--valid-ref <other-valid-ref> --output pins.json --capture {python} <abs-path>/capture.py (--capture takes the "
        "rest of the line, so it goes last).",
        f"No usable history: python {EG}/awbp/oracle_cli.py guards --tree <repo> --output guards.json --capture {{python}} "
        "<abs-path>/capture.py.",
        f"Grade any tree: python {EG}/awbp/oracle_cli.py evaluate --pins pins.json --tree <tree>; exit 0 green, 1 red. "
        "The pins carry their capture command, so the awbp harness can consume them as a sha-pinned derived check.",
        f"Find candidate fix commits with python {EG}/awbp/commit_miner.py --repo <repo>. The measured recipe is mine "
        "the history, derive, admit red on the before state, freeze into the suite; nothing runs it automatically.",
    ],
    check=[chk("The pins were produced by oracle_cli and evaluated on the final tree, with the exit status recorded.")],
    limits=[
        "Pins grade work; they do not by themselves make new behaviour more correct. The measured lift came from a "
        "forcing loop over a frozen derived suite on hard tasks, and guards only preserve what the code already does.",
        "derive creates and removes temporary git worktrees in the target repository, and every mode runs your "
        "capture, which executes repository code.",
        "Pins are only as good as the capture: observables pinned to layout, timing or a test double measure the "
        "double, not the code.",
    ],
    claims=[
        C("The 0.6.0 user story.", M, "notes",
          "USER STORY: a person who clones this repo points oracle_cli at THEIR repo and writes only a few-line capture "
          "(Setup/oracle-guide.md)"),
        C("--capture consumes the rest of the command line.", "awbp/oracle_cli.py", "",
          "everything after --capture is the command; use {python} for the interpreter"),
        C("evaluate exit codes and self-describing pins.", "Setup/oracle-guide.md", "Using the pins",
          "Exit 0 green / 1 red. The pins are self-describing (they carry the capture"),
        C("The recipe is measured but not wired.", "CAPABILITIES.md", "What has to change, in order",
          "is not a new mechanism and needs no benchmark. It is the measured recipe, unrun."),
        C("The forcing loop is a necessary ingredient.", M, "release_0_6_2_delta",
          "loop with frozen mechanical predicates (without it the neglected dimensions stay at zero)"),
    ],
    related=["procedure-write-capture", "tool-oracle-cli-derive", "tool-oracle-cli-guards",
             "finding-forcing-loop-hard-families", "finding-regression-guards-envelope"],
    covers=["procedure-oracle-cli-evaluate", "tool-oracle-cli-evaluate", "mechanism-oracle-cli-on-foreign-repo",
            "mechanism-harness-derived-check-kind", "procedure-wire-the-win-recipe"],
    tool=tool(f"python {EG}/awbp/oracle_cli.py derive|guards|evaluate ...", None, False),
)

card(
    id="tool-oracle-cli-derive", type="tool",
    title="Turn a real fix commit into checks with oracle_cli derive",
    summary=("When history holds a real repair of the behaviour you are changing, oracle_cli derive replays your "
             "capture before and after the fix and keeps only predicates that are red before, green after and green "
             "on every --valid-ref, giving checks that no model wrote."),
    strength="mechanism",
    detail=("Release 0.6.0: on narrow behavioural changes diff-derived predicates were near-perfect oracles (9/9 "
            "defective solutions red, the reference and a valid variant green, zero model calls); the valid-variant "
            "filter removed 40 of 70 candidates as format-pinning on first use. Release 0.6.1 added --relational "
            "(kinds the reference gained must be present; per-kind count direction) for wide changes. Release 0.6.2: a "
            "loop forcing a frozen suite of 30 relational predicates beat well-configured vanilla on "
            "vextrum-era-v3-gen4 (88.7 vs 33.3) and portal-insights-era-v1 (71.3 vs 43.0), 0 to 100, 3 valid trials "
            "per arm, about 2.5x token cost on the first; vextrum-dataflow-era-v1 was untestable as hard. Those results "
            "are for predicates plus a forcing loop, not for derive alone."),
    tier="supporting", scope="portable",
    applies_when="history holds a real before/after repair of the behaviour being changed",
    concerns=["no-ground-truth", "regression-risk", "wide-rework"],
    phases=["plan", "verify"],
    do=[
        f"python {EG}/awbp/oracle_cli.py derive --repo <repo> --before-ref <fix>^ --after-ref <fix> --valid-ref <ref> "
        "--output pins.json --capture {python} <abs-path>/capture.py (--valid-ref repeats; --capture goes last).",
        "Give a --valid-ref (a different but correct implementation of the same behaviour) whenever history has one; "
        "without it the pins carry a warning that nothing filtered incidental formatting.",
        "For a wide change add --relational; dimensions with no countable observable stay unverified and belong in "
        "the coverage manifest as named gaps.",
        "Read the printed summary (admitted, relational_admitted, rejected_format_pinning, driver_errors) before "
        "using the pins.",
    ],
    check=[chk("The pins list at least one admitted predicate and were derived with a --valid-ref, or the missing "
               "valid-ref is stated.")],
    limits=[
        "Writes: registers a temporary git worktree per ref in the target repository (removed afterwards with git "
        "worktree remove --force) and the pins file; runs your capture in each worktree.",
        "A single reference over-constrains wide underspecified reworks; there only relational predicates give valid "
        "partial credit, and text-semantic dimensions stay unverified.",
        "Predicates show a solution matches the historical fix; they do not show the fix was the right behaviour.",
    ],
    claims=[
        C("Near-perfect oracles on narrow changes.", M, "notes",
          "diff-derived predicates from git history (oracle_cli derive) are near-perfect oracles: 9/9 defective "
          "solutions red, reference and a valid variant green, zero model calls"),
        C("The valid-variant filter.", M, "notes",
          "the valid-variant filter kills format-pinning (40 of 70 candidates on first use)"),
        C("Relational predicates for wide changes.", M, "release_0_6_1_delta",
          "kinds-superset (kinds the reference GAINED must be a subset of the solution's) and per-kind "
          "count-direction"),
        C("The forcing-loop result and its scale.", M, "release_0_6_2_delta",
          "beat WELL-CONFIGURED VANILLA 88.7 vs 33.3 mean over 3 valid trials per arm"),
    ],
    related=["procedure-oracle-cli-pins", "procedure-write-capture", "tool-commit-miner",
             "finding-diff-derived-predicates-narrow", "finding-forcing-loop-hard-families"],
    covers=["tool-oracle-cli-derive", "procedure-oracle-cli-derive", "mechanism-valid-variant-filter",
            "mechanism-gen4-relational-predicates"],
    tool=tool(f"python {EG}/awbp/oracle_cli.py derive --repo R --before-ref A --after-ref B [--valid-ref V]... "
              "[--relational] --output F --capture CMD...", None, False),
)

card(
    id="tool-oracle-cli-guards", type="tool",
    title="Pin today's behaviour before a refactor with oracle_cli guards",
    summary=("Before changing code that has no tests or no usable fix history, run oracle_cli guards: it runs your "
             "capture twice on the current tree, pins every input whose output is stable as the envelope later "
             "changes must not silently alter, and reports crashes and run-to-run differences as findings."),
    strength="mechanism",
    detail=("Promoted in release 0.6.0 as the everywhere-deployable regression layer; envelope pins were green on "
            "11/11 real implementations. The manifest supports this regime with silent_defect_rate 0.0 vs 0.25 on the "
            "medi-ny campaign, measured in the release 0.4.0 era on a loop-and-gate arm before the guards command "
            "existed; release 0.6.2 records that the envelope advantage was not differentiated on vextrum-era-v3-gen4 "
            "(0.0 both arms) and stands on medi-ny alone."),
    tier="supporting", scope="portable",
    applies_when="changing code that works today but has no tests or no usable fix history",
    concerns=["regression-risk", "nondeterministic-output"],
    phases=["plan", "verify"],
    do=[
        f"python {EG}/awbp/oracle_cli.py guards --tree <repo> --output guards.json --capture {{python}} "
        "<abs-path>/capture.py (--capture goes last).",
        "Read the printed findings first: determinism (two identical runs differed) and totality (the capture "
        "reported an error for an input) are places to look now, not pins.",
        f"After the change: python {EG}/awbp/oracle_cli.py evaluate --pins guards.json --tree <repo>; exit 1 lists the "
        "pins whose output moved. When a move is intended, record why and regenerate the guards.",
    ],
    check=[chk("evaluate on the final tree exits 0, or every red pin is listed with the reason the behaviour change "
               "was intended.")],
    limits=[
        "Guards preserve what the code already does; they never demand more, and cannot say whether today's "
        "behaviour is right.",
        "Runs your capture twice in the tree (executing repository code) and writes only the guards file.",
        "Inputs whose output varies between runs are left unpinned, so nondeterministic behaviour is reported but "
        "not protected.",
    ],
    claims=[
        C("Regression protection regime.", M, "notes",
          "(1) REGRESSION PROTECTION - mechanical and deployable: before-state differentials + envelope guards "
          "(oracle_cli guards) mined from the current code"),
        C("Envelope pins did not reject correct work.", M, "notes", "envelope pins green on 11/11 real implementations"),
        C("Runs twice; instability becomes a finding.", "Setup/oracle-guide.md",
          "Layer 2 — guards for code with NO history (`guards`)",
          "Runs your capture twice. Instability and crashes surface as FINDINGS (somewhere"),
        C("The envelope advantage stands on one campaign.", M, "release_0_6_2_delta",
          "the silent-defect-rate envelope advantage was NOT differentiated on this task (0.0 both arms) and stands on "
          "the medi-ny measurement alone."),
    ],
    related=["procedure-oracle-cli-pins", "procedure-write-capture", "finding-regression-guards-envelope"],
    covers=["tool-oracle-cli-guards", "procedure-oracle-cli-guards"],
    tool=tool(f"python {EG}/awbp/oracle_cli.py guards --tree DIR --output F --capture CMD...", None, False),
)

card(
    id="tool-host-rules", type="tool",
    title="Extract a repo's conventions from its own files, not by hand",
    summary=("When a repository has design tokens, theme files, CSS variables or a conventions file, extract its rules "
             "mechanically with host_rules instead of transcribing them, so checks track the source file; zero rules "
             "from an existing file is reported unusable, never as an empty rule set."),
    strength="mechanism",
    detail=("Release 0.6.5 (provenance host, rank 3), generalised from a 2026-07-21 client deliverable where extraction "
            "versus hand transcription was the only mechanically measurable difference between two arms. BENCHMARKS.md: "
            "measured positive on one family, one axis; CAPABILITIES.md: one axis on one task is thin for a rank-3 "
            "claim. Release 0.6.6 stopped test files being offered as host files."),
    tier="supporting", scope="portable",
    applies_when="work must follow a repository's design tokens, theme, brand files or written conventions",
    concerns=["unfamiliar-codebase", "evidence-provenance", "user-facing-quality"],
    phases=["orient", "implement", "verify"],
    do=[
        f"List host files: python {EG}/awbp/host_rules.py --repo <repo> --discover (MCP: host_rules with only repo).",
        f"Extract one: python {EG}/awbp/host_rules.py --file <path> (MCP: host_rules with repo and file as a path inside "
        "the repo). Extractors: js_exports, json_tokens, css_variables, and directives (MUST, NEVER, ALWAYS lines).",
        "Check the work against the extracted rules and cite the file; if usable is false, treat the file as silent, "
        "not as passing.",
    ],
    check=[chk("Every convention the work is checked against comes from an extraction of a named file, not a "
               "hand-copied list.", "judgement")],
    limits=[
        "Four format-shaped extractors only; conventions held in prose without MUST, NEVER or ALWAYS, or in code "
        "idioms, are not extracted.",
        "Discovery finds at most 12 files by name pattern (tokens, theme, brand book, design system, tailwind config, "
        ".tokens., CONVENTIONS.md, STYLEGUIDE.md). Read-only; --out writes.",
    ],
    claims=[
        C("host_rules in release 0.6.5.", M, "release_0_6_5_delta",
          "(2) host_rules.py, provenance `host`, rank 3. Mechanical extraction of house conventions from the files "
          "the product already renders from"),
        C("Zero rules is unusable, not empty.", M, "release_0_6_5_delta",
          "Extraction of ZERO rules from a file that exists is reported `usable: false`, never as an empty rule set, "
          "because a document checked against no rules passes all of them."),
        C("Measured on one family, one axis.", "BENCHMARKS.md", "What is measured, what is wired, what is neither",
          "| mechanical extraction of host rules | **measured positive**, one family, one axis |"),
    ],
    related=["finding-host-conventions-extracted", "tool-oracle-plan"],
    covers=["tool-mcp-host-rules", "tool-host-rules-cli", "mechanism-host-rules-extraction",
            "mechanism-zero-rules-reported-unusable"],
    tool=tool(f"python {EG}/awbp/host_rules.py --repo <repo> --discover | --file <path> [--out F]", "host_rules"),
)

card(
    id="tool-api-catalog", type="tool",
    title="Read which endpoints a FastAPI service actually mounts",
    summary=("Before reporting an endpoint as missing or wiring a client to a FastAPI service, extract the live mount "
             "table with api_catalog (include_router prefixes joined with route decorators) instead of trusting docs "
             "or a saved catalogue that rots as endpoints land."),
    strength="mechanism",
    detail=("A campaign artifact generalised into awbp on the owner's correction; provenance data. Its docstring says "
            "it was verified on two structurally different services. Not in the stable manifest or CAPABILITIES.md; "
            "no measurement."),
    tier="reference", scope="portable",
    applies_when="a task depends on which endpoints a FastAPI backend really serves",
    concerns=["dependencies", "evidence-provenance"],
    phases=["orient", "verify"],
    do=[
        f"python {EG}/awbp/api_catalog.py --repo <fastapi-repo> [--out catalog.json]; run it live each time and treat a "
        "saved JSON only as a record of what the last run saw.",
        "Compare the endpoints the task or client needs with the catalogue before calling one missing.",
    ],
    check=[chk("Every endpoint reported missing is absent from a catalogue extracted in this session.")],
    limits=[
        "FastAPI only: it reads @router, @app or @api decorators for get, post, patch, put and delete plus "
        "include_router prefixes by regular expression; routes registered other ways are not seen, and tests and "
        "migrations folders are skipped.",
        "Read-only; writes only with --out.",
    ],
    claims=[
        C("It reads the mount table, not docs.", "awbp/api_catalog.py", "",
          "What it reads is the mount table the server executes, never a docs page"),
        C("Run it live every time.", "awbp/api_catalog.py", "",
          "consumers call it LIVE on every run and treat any JSON on disk"),
    ],
    related=["tool-fact-ledger"],
    covers=["tool-api-catalog"],
    tool=tool(f"python {EG}/awbp/api_catalog.py --repo <repo> [--out F]"),
)

# ─────────────────────────────────────────────────────────── reporting and refusal
card(
    id="tool-coverage-manifest", type="tool",
    title="Open every report with what the checks did not cover",
    summary=("coverage_manifest turns your requirements and checks into a report whose first line names every "
             "requirement no certifying check covers, then the share of checks from sources the agent could not have "
             "invented (rank 3 or above; spec-derived excluded), and only then what is green."),
    strength="mechanism",
    detail=("In the pre-submit gate since release 0.6.0 (informational there). Release 0.6.3 set the provenance ranks "
            "and the independence floor above spec, and made the report open with the gap after an idea-tracker build "
            "where a correctly rejected predicate left its dimension in the unverified column, nobody read it because "
            "the summary opened with green, and the owner found that defect by eye. CAPABILITIES.md: a reporting "
            "change with no correctness claim; no A/B test."),
    tier="headline", scope="portable",
    applies_when="writing a completion report, status update or test summary for work with several requirements",
    concerns=["honest-reporting", "false-completion"],
    phases=["report", "verify"],
    do=[
        "List each requirement as {id, statement}: the statement is what the report prints, and bare ids tell the "
        "reader something is uncovered but not what. List each check as {id, covers: [requirement ids], provenance}.",
        "Provenance: diff-derived, data, repo-tests (rank 4); host, relation, acceptance, finding (3); spec (2); "
        "authored, council (1); reviewed-unverified (0). Only rank 3 and above counts as independent, and "
        "reviewed-unverified never moves a requirement into the verified column.",
        f"Run python {EG}/awbp/coverage_manifest.py --dimensions dims.json --checks checks.json (files hold "
        "{dimensions:[...]} and {checks:[...]}); exit 1 flags a check claiming an undeclared requirement, and a "
        "duplicate id, id-less check or unknown provenance stops it with an error. MCP: coverage_manifest.",
        "Put the NOT MECHANICALLY COVERED block first in the report, by name, before any green result.",
    ],
    check=[chk("The report's first section names each uncovered requirement in plain words."),
           chk("Every requirement is backed by a named certifying check or listed as uncovered.")],
    limits=[
        "A reporting change: it cannot make work more correct, only stop green from claiming what nothing checked.",
        "It trusts the covers and provenance you declare; a mislabelled provenance or an over-broad covers list "
        "inflates coverage and independence.",
    ],
    claims=[
        C("The report opens with the gap.", M, "release_0_6_3_delta",
          "THE REPORT OPENS WITH THE GAP (coverage_manifest.render): first line is 'NOT MECHANICALLY COVERED"),
        C("Why: the unverified column was not read.", M, "release_0_6_3_delta",
          "the machinery worked perfectly and nobody read it, because the summary opened with green; the owner found "
          "that exact defect by eye minutes later."),
        C("The ranks.", M, "release_0_6_3_delta",
          "host/relation/acceptance/finding=3, spec=2, authored/council=1, model-review=0"),
        C("The independence floor sits above spec.", "BENCHMARKS.md", "How to read this",
          "The independence floor sits at 3, deliberately **above** `spec`."),
        C("A model's review is never verification.", M, "release_0_6_3_delta",
          "a model's review never moves a dimension into the verified column"),
    ],
    related=["tool-pre-submit-gate", "rule-verify-final-state", "deadend-model-review-not-certifying"],
    covers=["tool-mcp-coverage-manifest", "tool-coverage-manifest-cli", "mechanism-report-opens-with-gap",
            "mechanism-coverage-manifest-names-unverified", "mechanism-provenance-rank-independence-floor",
            "mechanism-model-review-non-certifying", "lesson-bare-ids-withhold-what-is-uncovered",
            "definition-provenance-rank-authored", "definition-provenance-rank-diff-derived"],
    tool=tool(f"python {EG}/awbp/coverage_manifest.py --dimensions F --checks F [--output F]", "coverage_manifest"),
)

card(
    id="tool-calibration-gate", type="tool",
    title="Refuse to grade until the grader separates good from hollow",
    summary=("Before trusting any score, grade a known-good and a known-hollow fixture through the exact grading path "
             "and run calibration_gate: it refuses to grade (exit 2) when either score leaves its band or the two sit "
             "too close, because a score from an uncalibrated instrument is no score."),
    strength="mechanism",
    detail=("Promoted in release 0.6.3, earned by five instrument defects in one day, three of which produced "
            "plausible numbers. Release 0.6.4 made it blocking in pre_submit_gate for tasks that register a "
            "known-good/known-hollow pair; a task with no pair is named as uncalibrated, not blocked. Default bands on a "
            "0 to 1 scale: good 0.70 to 1.00, hollow 0.00 to 0.40; minimum separation 0.25, which cannot fire under "
            "the default bands. BENCHMARKS.md calls it the highest-value mechanism in the repository (measured by "
            "construction, caught 5 defects); CAPABILITIES.md: no A/B test."),
    tier="headline", scope="portable",
    applies_when="any score, test harness, benchmark or LLM judge is about to be used to accept or compare work",
    concerns=["broken-instrument", "evaluation-validity"],
    phases=["verify"],
    do=[
        "Keep a known-good fixture and a deliberately hollow one (a stub or fake that must fail) for the instrument, "
        "and score both through the same path the real grading uses.",
        f"Run python {EG}/awbp/calibration_gate.py --good <score> --hollow <score> with scores as fractions 0 to 1 "
        "(convert 0 to 100 scores), or --config cal.json holding {good, hollow, bands: {good: [lo, hi], hollow: [lo, "
        "hi]}, min_separation} for custom bands. Exit 0 means grade; 2 means refuse.",
        "Over MCP: check_calibration with {good_score, hollow_score}; it uses the default bands only.",
        "When it refuses, fix the instrument before grading anything and report no score.",
    ],
    check=[chk("A passing calibration result for this instrument, through the same grading path, is recorded before "
               "any graded score is reported.")],
    limits=[
        "Under the default bands the separation check cannot fire; it matters only with looser custom bands.",
        "A refusal cannot lift a score, only stop a false one; passing shows the instrument separates two fixtures, "
        "not that it covers every requirement.",
        "Inside the awbp gate it blocks only when a pair was registered; with none the gate reports not-registered "
        "and carries on.",
    ],
    claims=[
        C("Calibration as a precondition of grading.", M, "release_0_6_3_delta",
          "(3) CALIBRATION AS A PRECONDITION OF GRADING (calibration_gate.py, new): before grading anything, re-grade "
          "the known-good and known-hollow fixtures through the SAME path; if the instrument cannot separate them, "
          "REFUSE TO GRADE."),
        C("Blocking only for a registered pair.", M, "release_0_6_4_delta",
          "When a task registers a known-good/known-hollow fixture pair and the instrument cannot separate them, "
          "completion is REFUSED, not weakened"),
        C("A task with no pair is named, not assumed fine.", M, "release_0_6_4_delta",
          "A task that registered no pair is NAMED as such rather than assumed fine."),
        C("Documented limit of the default bands.", M, "release_0_6_3_delta",
          "Documented limit: under the default bands (good>=0.70, hollow<=0.40) the min-separation check cannot fire, "
          "and says so"),
        C("Called the highest-value mechanism.", "BENCHMARKS.md", "The meta-result",
          "This is why the highest-value mechanism in this repository is not the loop and"),
    ],
    related=["lesson-instrument-wrong-more-than-work", "lesson-check-must-be-seen-red", "tool-instrument-hygiene"],
    covers=["tool-mcp-check-calibration", "tool-calibration-gate-cli", "mechanism-calibration-gate-refuse-to-grade",
            "mechanism-calibration-blocking-completion", "lesson-calibration-default-bands-cannot-fire",
            "mechanism-calibration-gate-highest-value", "definition-refuse-to-grade",
            "guidance-calibration-refusal-only-stops-false"],
    tool=tool(f"python {EG}/awbp/calibration_gate.py --good X --hollow Y | --config F [--output F]",
              "check_calibration"),
)

card(
    id="tool-instrument-hygiene", type="tool",
    title="Make every predicate prove it can fire before it grades",
    summary=("Before trusting a regex or rule-based checker, give each rule an example it must match and run "
             "instrument_hygiene's selftest: a rule that cannot fire on its own example is reported DEAD and evaluate "
             "refuses to grade, because a predicate that never goes red makes everything look checked."),
    strength="mechanism",
    detail=("Release 0.6.4, after a 2026-07-21 checker rule whose word boundaries had been written as literal "
            "backspace bytes matched nothing and reported PASS for its whole life. No A/B test (CAPABILITIES.md). The "
            "pre-submit gate runs selftest on frozen checks that carry both a pattern and a must_fire_on example; "
            "checks without an example are reported, not failed. Fingerprint gives before/after evidence that a run "
            "only read a store, with a tolerance for live counters and write-once evidence."),
    tier="supporting", scope="portable",
    applies_when="a regex, keyword or rule-based checker is about to grade documents or outputs",
    concerns=["broken-instrument", "misjudging-checks"],
    phases=["verify"],
    do=[
        f"Import from {EG}/awbp: from instrument_hygiene import rule_from_pattern, selftest, evaluate; build each rule "
        "as rule_from_pattern(name, pattern, must_fire_on=<text it must match>, budget=<allowed hits>).",
        "Run selftest(rules): fix any DEAD or NO-EXAMPLE rule before grading; evaluate(rules, text) returns graded "
        "false while any rule is dead.",
        "For a read-only claim against a live store, capture a Fingerprint before and after (write the before file "
        "once) and compare with a tolerance for continuously ingesting counters, not equality.",
        f"python {EG}/awbp/instrument_hygiene.py --selftest-demo shows the behaviour.",
    ],
    check=[chk("selftest reports every rule OK on its own example before any grading result is used.")],
    limits=[
        "Proves a rule fires on one example; it does not prove the rule fires on every case it should.",
        "Library only apart from the demo; Fingerprint.write writes the evidence file you name.",
    ],
    claims=[
        C("selftest and evaluate.", M, "release_0_6_4_delta",
          "`selftest` requires every predicate to carry an example it MUST match, and `evaluate` refuses to grade at "
          "all while any rule is dead"),
        C("The dead predicate that earned it.", M, "release_0_6_4_delta",
          "One predicate had its word boundaries written into the source as literal backspace bytes and could "
          "therefore never fire, reporting PASS for its whole life."),
    ],
    related=["lesson-check-must-be-seen-red", "tool-calibration-gate"],
    covers=["tool-instrument-hygiene", "mechanism-instrument-hygiene-selftest"],
    tool=tool(f"python {EG}/awbp/instrument_hygiene.py --selftest-demo (library: selftest, evaluate, Fingerprint)"),
)

card(
    id="tool-fact-ledger", type="tool",
    title="Tie every reported number to the query that produced it",
    summary=("fact_ledger registers each fact as the return value of a named query with its source and data layer, "
             "then audits a document backwards, flagging every number no query produced; empty or zero derivations "
             "are reported as failures, never as the value zero."),
    strength="mechanism",
    detail=("Release 0.6.5 (provenance data, rank 4), generalised from a 2026-07-21 client deliverable where four "
            "numbers had been typed in without a query and the worst error reported one store's small count as the "
            "size of the whole estate. BENCHMARKS.md lists a ground-truth query whose unwritten date filter discarded "
            "947 rows (fact_ledger.py's docstring counts that figure among the typed-in ones). BENCHMARKS.md: validated "
            "on one deliverable; CAPABILITIES.md: not A/B tested."),
    tier="headline", scope="portable",
    applies_when="a document, dashboard or report states counts, totals or other numbers drawn from data",
    concerns=["evidence-provenance", "data-semantics", "honest-reporting"],
    phases=["implement", "report"],
    do=[
        f"Import FactLedger from {EG}/awbp/fact_ledger.py and register each fact with the query that derives it: "
        "register(name, derive, source=..., layer=...); a fact without a source string is refused.",
        "Name the layer (for example collection versus intelligence store) on every fact when more than one store "
        "is involved; derive_all refuses unlabelled facts then.",
        "Run derive_all() and treat empty, zero or None results as failed derivations to investigate.",
        f"Run audit(document_text) and resolve every unledgered number before publishing; python {EG}/awbp/fact_ledger.py "
        "--demo shows the output.",
    ],
    check=[chk("Every number in the output maps to a registered derivation with its source and layer.")],
    limits=[
        "The queries are per repository; the ledger supplies the bookkeeping and the audit, not the queries.",
        "It runs your derivation functions (which may query databases or APIs) and writes only when write(path) is "
        "called; not exposed over MCP.",
        "Validated on one deliverable; no controlled comparison.",
    ],
    claims=[
        C("One query per fact.", M, "release_0_6_5_delta",
          "Every asserted fact is the RETURN VALUE OF A QUERY registered beside it; a fact with no source string is "
          "refused at registration"),
        C("Empty is a failure, not zero.", M, "release_0_6_5_delta",
          "a derivation returning empty/zero/None is reported FAILED, never as the value zero (a store the run could "
          "not reach answers exactly like a store that is genuinely empty)"),
        C("One store reported as the estate.", M, "release_0_6_5_delta",
          "the worst error of that day was reading one store, finding a small number, and reporting it as the size of "
          "the estate"),
        C("An unwritten date filter discarded rows.", "BENCHMARKS.md", "The meta-result",
          "- A ground-truth query with an unwritten date filter that discarded 947 real rows"),
        C("Validated on one deliverable.", "BENCHMARKS.md", "What is measured, what is wired, what is neither",
          "| data-provenance fact ledger | validated on one deliverable; 100% oracle independence |"),
    ],
    related=["finding-host-conventions-extracted", "tool-api-catalog"],
    covers=["mechanism-fact-ledger-query-per-fact", "mechanism-fact-ledger-backwards-audit",
            "lesson-unledgered-numbers-typed-in", "mechanism-empty-derivation-reported-failed",
            "lesson-one-store-reported-as-estate", "finding-fact-ledger-validated-one-deliverable",
            "definition-fact-ledger", "tool-fact-ledger"],
    tool=tool(f"python {EG}/awbp/fact_ledger.py --demo (library: FactLedger.register, derive_all, audit)"),
)

card(
    id="procedure-silent-failure-acceptance-shapes", type="procedure",
    title="Test that failures on I/O surfaces are loud, not silent",
    summary=("For every external fetch or write whose failure could look like success (an error payload at HTTP 200, "
             "zero rows loaded, a save that never happened), add three acceptance-check shapes: a zero-rows guard, an "
             "error-sentinel check and an output-exists check."),
    strength="stable-rule",
    detail=("Core/knowledge-modules/risk-discovery.md, silent-failure, from recorded real cases (an API error payload "
            "at HTTP 200 with zero rows loaded; reversed upload arguments that never saved a snapshot). The module is "
            "copied into the task pack for underspecified tasks by prepare_context; it is in no router catalogue."),
    tier="supporting", scope="portable",
    applies_when="code reads from or writes to an external API, database, file store or queue",
    concerns=["observability", "false-completion"],
    phases=["plan", "implement", "verify"],
    do=[
        "List each external I/O surface the change touches and write down what failure looks like on it.",
        "Add a zero-rows guard (the run fails when a load that should return data returns none), an error-sentinel "
        "check (an error payload or sentinel value fails the run) and an output-exists check (what the step claims to "
        "write exists afterwards).",
        "Make each check fail once on a deliberately broken input so it is seen red.",
    ],
    check=[chk("Each external read or write in the change has at least one of the three checks, seen failing once.")],
    limits=["A zero-rows guard is wrong where empty is a legitimate answer; record why when it is omitted."],
    claims=[
        C("The silent-failure risk.", "Core/knowledge-modules/risk-discovery.md",
          "Risk discovery — failure modes that really happened",
          "- **silent-failure** — an external fetch/write whose failure looks like"),
        C("The three acceptance-test shapes.", "Core/knowledge-modules/risk-discovery.md",
          "Risk discovery — failure modes that really happened",
          "Acceptance-test shapes: zero-rows guard, error sentinel, output-exists check."),
    ],
    related=["lesson-silent-under-counting", "lesson-check-must-be-seen-red"],
    covers=["procedure-silent-failure-acceptance-shapes"],
    tool=None,
)

card(
    id="procedure-requirement-ledger", type="procedure",
    title="Turn each material requirement into a ledger row before implementing",
    summary=("Before implementing, convert each material requirement into a stable ledger row (statement, source, "
             "evidence type, status, evidence) so completion can be blocked while any applicable row is pending or its "
             "evidence cannot be reproduced; objective_compiler drafts rows from the task text."),
    strength="stable-rule",
    detail=("Core/knowledge-modules/objective-integrity.md (Stable). objective_compiler.py turns task text into "
            "requirement ids, evidence types and material ambiguities; it is infrastructure, not measured "
            "(CAPABILITIES.md). Release 0.6.0 notes that green tests cover only what they exercise."),
    tier="supporting", scope="portable",
    applies_when="a task has several requirements and the work will end with a completion claim",
    concerns=["false-completion", "spec-ambiguity"],
    phases=["plan", "report"],
    do=[
        f"python {EG}/awbp/objective_compiler.py --task \"<task text>\" prints a draft ledger (read-only; --output "
        "writes it).",
        "Keep the smallest useful ledger: material behaviour, compatibility, security, documentation, migration and "
        "observability requirements; no rows for prose that cannot change the outcome.",
        "Mark not_applicable only with a reason, and resolve ambiguities that change observable behaviour before "
        "completing.",
    ],
    check=[chk("Before completion every row is verified with reproducible evidence, or not_applicable with a reason.")],
    limits=[
        "The compiler picks normative lines by keyword and misses requirements stated implicitly; review its draft.",
        "Green tests cover only the requirements they actually exercise.",
    ],
    claims=[
        C("Ledger rows before implementation.", "Core/knowledge-modules/objective-integrity.md",
          "Objective Integrity Gate",
          "Convert every material requirement into a stable ledger row before implementation."),
        C("Green covers only what it exercises.", "Core/knowledge-modules/objective-integrity.md",
          "Objective Integrity Gate", "Green tests cover only the requirements they actually exercise."),
        C("Smallest useful ledger.", "Core/knowledge-modules/objective-integrity.md", "Objective Integrity Gate",
          "Use the smallest useful ledger."),
    ],
    related=["tool-coverage-manifest", "rule-verify-final-state"],
    covers=["tool-objective-compiler", "procedure-ledger-row-per-requirement"],
    tool=tool(f"python {EG}/awbp/objective_compiler.py --task TEXT | --task-file F [--output F]"),
)

card(
    id="procedure-report-from-harness", type="procedure",
    title="Report what the harness found, not how the work felt",
    summary=("When reporting a harness-checked task, state the frozen suite's verdict from the last check run, whether "
             "the probe found the green earned, and every requirement the checks could not pin, and call anything "
             "unproven unproven."),
    strength="stable-rule",
    detail=("START-HERE.md step 7; the gap-first order comes from the coverage manifest (release 0.6.3). Nothing here "
            "is measured beyond the coverage manifest's reporting rationale."),
    tier="supporting", scope="portable",
    applies_when="reporting the result of a task run through the awbp harness",
    concerns=["honest-reporting", "false-completion"],
    phases=["report"],
    do=[
        "Quote the last awbp.py check verdict (GREEN, RED or STOPPED), not an impression.",
        "State the probe verdict; a NOT EARNED probe is reported as such, with the uncovered hunks.",
        "List first, by name, the requirements left uncovered by admission or by the coverage manifest, then what is "
        "green, and name the oracle rank so a reader can judge what green is worth.",
    ],
    check=[chk("The report contains the suite verdict, the probe verdict and the uncovered list.")],
    limits=["The harness's verdicts are only as good as its checks; a green over rank-1 or rank-2 checks means the "
            "work agrees with itself."],
    claims=[
        C("Report the suite, not the impression.", "START-HERE.md", "7. Report honestly",
          "- what the frozen suite says (green/red — from `awbp check`, not from your impression);"),
        C("Report what could not be pinned.", "START-HERE.md", "7. Report honestly",
          "- anything the checks could **not** pin, including requirements left uncovered by admission."),
        C("Unproven stays unproven.", "START-HERE.md", "7. Report honestly",
          "If something is unproven, say it is unproven."),
    ],
    related=["tool-coverage-manifest", "tool-awbp-probe", "rule-verify-final-state"],
    covers=["procedure-report-from-harness"],
    tool=None,
)

# ─────────────────────────────────────────────────────────── the awbp harness
card(
    id="procedure-locate-awbp", type="procedure",
    title="Run Earned Green's awbp tool from the repository you work in",
    summary=("Resolve the awbp entry point once as <earned-green>/awbp/awbp.py and run every command from the "
             "repository being changed as python <that path> <command>; nothing is installed and awbp itself writes "
             "only a .agentic folder there."),
    strength="stable-rule",
    detail=("START-HERE.md step 0 and README.md. python -m awbp works only when the Earned Green root is the current "
            "directory or on PYTHONPATH (awbp has no __init__.py); the script path works from anywhere. awbp/awbp.ps1 "
            "is a thin PowerShell shim that forwards to awbp.py. Release 0.6.6 noted that a repository's own test suite "
            "can modify tracked files when awbp runs it."),
    tier="supporting", scope="portable",
    applies_when="using the awbp commands for the first time in a session or on a new machine",
    concerns=["environment-setup"],
    phases=["orient", "configure"],
    do=[
        "Resolve AWBP as <earned-green>/awbp/awbp.py (in a candidate package the same file sits in an implementation "
        "folder); if neither exists, say the environment is not present and stop.",
        f"Change into the target repository and run python {EG}/awbp/awbp.py <command>; a --workspace <dir> option "
        "placed before the command targets another directory.",
        "If python is missing try python3, then py; Windows PowerShell has no &&, so chain with ; or run one command "
        "per line.",
        "A person handing a cloned environment to an agent only needs to say: Read START-HERE.md and use it.",
    ],
    check=[chk(f"python {EG}/awbp/awbp.py --help runs from the target repository and lists the subcommands.")],
    limits=["'Only .agentic is written' holds for awbp itself; init, task, check and probe run the repository's own "
            "suite, which may write files (init names every tracked file the suite touched)."],
    claims=[
        C("Run from the repository you are working in.", "START-HERE.md", "0. Find the tool (once)",
          "Run every command below **from the repository you are working in**, like this:"),
        C("PowerShell chaining.", "START-HERE.md", "0. Find the tool (once)",
          "Windows PowerShell has no `&&`; chain with `;` or run one command per line."),
        C("Interpreter fallback.", "START-HERE.md", "0. Find the tool (once)",
          "If `python` is missing, try `python3`, then `py`. Nothing else is required — no install,"),
        C("The one-line handover.", "README.md", "Layout",
          "Just cloned this and want the agent to drive? Say one thing:"),
    ],
    related=["procedure-awbp-harness-workflow", "tool-awbp-init"],
    covers=["procedure-locate-awbp-tool", "procedure-windows-command-chaining", "procedure-python-interpreter-fallback",
            "tool-ps1-awbp-shim", "procedure-agent-onboarding-one-line"],
    tool=tool(f"python {EG}/awbp/awbp.py <command>", None, False),
)

card(
    id="procedure-awbp-harness-workflow", type="procedure",
    title="The awbp harness sequence: init, task, check, probe, report",
    summary=("To stop reporting an unearned 'done' on a code change in any repository, run the awbp sequence from that "
             "repository: init once, task per change, optionally author and admit, implement, check until green, "
             "probe that the green is earned, then report what the harness found."),
    strength="mechanism",
    detail=("START-HERE.md and README.md (release 0.5.0 mechanics, 0.6.x additions). Release 0.6.0 retracted every "
            "claim that loops, check authoring or admission gates improve correctness of new behaviour on in-context "
            "tasks; what stands is regression protection and refusing to certify an unearned green. No awbp command "
            "calls a model; the only model calls are subagents the driving agent chooses to spawn."),
    tier="supporting", scope="portable",
    applies_when="making a code change in a repository where a false 'done' would be costly",
    concerns=["false-completion", "regression-risk"],
    phases=["plan", "implement", "verify", "report"],
    do=[
        f"python {EG}/awbp/awbp.py init once per repository: detects the stack and runs its tests once.",
        f"python {EG}/awbp/awbp.py task \"<one-sentence request>\": snapshots the pre-change code, writes the oracle "
        "plan and strategy, freezes the check suite.",
        f"Optionally python {EG}/awbp/awbp.py author, give the brief to a clean-context subagent, then python "
        f"{EG}/awbp/awbp.py admit <reply-file>.",
        f"Implement, then python {EG}/awbp/awbp.py check until GREEN (exit 0); RED is 1, STOPPED is 2.",
        f"python {EG}/awbp/awbp.py probe, then report the suite verdict, the probe verdict and every requirement the "
        "checks could not pin.",
    ],
    check=[chk("The report quotes the last awbp.py check verdict and the awbp.py probe verdict.")],
    limits=[
        "Writes .agentic/ (including a full copy of tracked source as the baseline) and runs the repository's test "
        "suite, which may itself modify files.",
        "The frozen suite is only as strong as its checks: agent-authored admitted checks measured zero lift (all nine "
        "runs 92 on the citation-rendering report-builder family).",
    ],
    claims=[
        C("Nothing installed; only .agentic written.", "README.md", "Use it on your own repository",
          "Nothing is installed, no PATH is touched, and nothing is written into your"),
        C("The 0.6.0 retraction.", M, "notes",
          "it retracts every claim that scaffolding, verification loops, check authoring, notes or admission gates "
          "improve CORRECTNESS OF NEW BEHAVIOUR for frontier models on in-context tasks"),
        C("Only subagents you spawn call models.", "START-HERE.md", "If something breaks",
          "network call or a model call — the only model calls are the subagents *you* choose to spawn in"),
    ],
    related=["procedure-locate-awbp", "tool-awbp-init", "tool-awbp-task", "tool-awbp-check", "tool-awbp-probe",
             "procedure-report-from-harness"],
    covers=["procedure-awbp-module-workflow"],
    tool=tool(f"python {EG}/awbp/awbp.py init|task|author|admit|check|probe|adversary|status", None, False),
)

card(
    id="tool-awbp-init", type="tool",
    title="Check a repository's own tests are green before relying on them",
    summary=("Before using a repository's tests as the acceptance check, run awbp init: it detects the stack and test "
             "command, runs the suite once, reports NOT READY with a non-zero exit when the suite is already red, and "
             "names every tracked file the suite run modified."),
    strength="mechanism",
    detail=("START-HERE.md step 1. Release 0.6.6 fixed init saying Ready on a red suite and added the working-tree diff "
            "after a baseline run silently rewrote four tracked files through code generation on a 4,925-commit "
            "repository. No outcome measurement."),
    tier="supporting", scope="portable",
    applies_when="a repository's existing test suite is about to serve as the acceptance check",
    concerns=["environment-setup", "misjudging-checks", "observability"],
    phases=["orient", "configure"],
    do=[
        f"From the repository: python {EG}/awbp/awbp.py init (--no-verify skips the test run, and the output then says "
        "the baseline was not verified).",
        "NOT READY means the suite is red before any change: fix it first, or proceed knowing there is no acceptance "
        "check, and say so.",
        "No test command found: tell the user; do not invent one.",
        "Read the list of files the suite touched; awbp did not write them, the suite did.",
        f"For detection without running anything, project_detect.detect(root) in {EG}/awbp/project_detect.py returns "
        "the test command and evidence.",
    ],
    check=[chk("init reported Ready (suite green today) before the repository's tests are cited as evidence.")],
    limits=[
        "Runs the repository's test command (up to 300 seconds) and git status before and after, and writes "
        "project.json in .agentic; not exposed over MCP because it executes repository code.",
        "Green today proves the suite runs, not that it covers the task.",
    ],
    claims=[
        C("It runs the tests once.", "START-HERE.md", "1. Initialise the repository (once per repo)",
          "This detects the stack, then **runs the repo's tests once** to confirm they are green today."),
        C("NOT READY on a red suite.", M, "release_0_6_6_delta",
          "It now reports NOT READY, names the consequence, and exits non-zero"),
        C("Running a suite is not a read.", M, "release_0_6_6_delta",
          "(6) RUNNING SOMEBODY'S SUITE IS NOT A READ. The baseline run triggered a code-generation step that "
          "rewrote four tracked files, and nothing said so."),
    ],
    related=["lesson-running-a-suite-is-not-a-read", "procedure-awbp-harness-workflow"],
    covers=["tool-awbp-init", "tool-project-detect-cli", "tool-project-detect-detect",
            "procedure-awbp-init-verify-baseline", "mechanism-init-not-ready-on-red-suite"],
    tool=tool(f"python {EG}/awbp/awbp.py init [--no-verify]", None, False),
)

card(
    id="tool-awbp-task", type="tool",
    title="Freeze the baseline and check suite before changing code",
    summary=("At the start of a code change, awbp task snapshots the tracked source, writes an oracle plan and "
             "execution strategy, compiles a check suite from the repo's tests plus any checks declared in "
             "harness-checks.json, and freezes it with a digest so the checks cannot be tuned to the work."),
    strength="mechanism",
    detail=("START-HERE.md step 2 and Setup/adaptive-modes.md; --state-lives-in from release 0.6.3; the snapshot cap "
            "was raised to 512 MB with --max-baseline-bytes in release 0.6.6 after a 78.7 MB repository's snapshot "
            "was skipped silently. The freeze is regression and honesty machinery; release 0.6.0 retracted its "
            "correctness-lift claims for in-context tasks."),
    tier="supporting", scope="portable",
    applies_when="starting a code change that will be checked by the awbp harness",
    concerns=["regression-risk", "gaming-the-grader", "spec-ambiguity"],
    phases=["plan"],
    do=[
        f"python {EG}/awbp/awbp.py task \"<the request in one sentence>\" --state-lives-in \"<where user-visible state "
        "lives in production and who can see it>\"; browser-only (demo) is valid when chosen, not defaulted into.",
        "Then read agent_prompt_appendix.txt in the .agentic folder: it is the context the harness gives the agent.",
        "For repository-specific checks, put harness-checks.json at the repository root before running task: each "
        "check gets a kind, a script under checks/ and guidance naming the convention and fix direction; scripts are "
        "sha-pinned at freeze.",
        "If the snapshot was skipped for size, rerun with --max-baseline-bytes <bytes>; probe and admit need it.",
        "Override the proposed strategy only with --strategy solo|reviewed|council|full and a --reason of at least "
        "eight words about this task.",
    ],
    check=[chk("A frozen check-suite.json and a baseline snapshot exist in .agentic before the first edit.")],
    limits=[
        "Writes .agentic/: task file, oracle plan, strategy, ledger, frozen suite, copied harness scripts and a full "
        "copy of tracked source (up to 512 MB by default); runs init first, test suite included, if not initialised.",
        "A frozen check is never edited to make it pass; adding checks is always allowed, and an edited suite fails "
        "the gate.",
    ],
    claims=[
        C("What task does.", "START-HERE.md", "2. Start the task",
          "This routes the task, **snapshots the pre-change code**, compiles a check suite from the repo's"),
        C("Declaring project checks.", "Setup/adaptive-modes.md", "Entry points",
          "Declare project-specific checks in `harness-checks.json` at your repo root: give each a `kind`, a `script`, "
          "and `guidance` that names the convention and the fix direction. Scripts are sha-pinned when the suite is "
          "frozen."),
        C("Where state lives, asked at task start.", M, "release_0_6_3_delta",
          "(4) STATE_LIVES_IN (awbp task --state-lives-in): one field, asked at task START"),
        C("The snapshot cap.", M, "release_0_6_6_delta",
          "The cap is raised to 512 MB (50 MB is not a large repository in 2026"),
    ],
    related=["lesson-ask-where-state-lives", "rule-never-weaken-checks", "tool-execution-strategy"],
    covers=["tool-awbp-task", "tool-prepare-context", "tool-harness-baseline", "procedure-awbp-task-start",
            "mechanism-state-lives-in", "procedure-declare-harness-checks-json"],
    tool=tool(f"python {EG}/awbp/awbp.py task \"<text>\" [--state-lives-in S] [--strategy S --reason R] "
              "[--max-baseline-bytes N]", None, False),
)

card(
    id="tool-awbp-author-admit", type="tool",
    title="Admit only checks that fail on the pre-change code",
    summary=("awbp author writes a brief for a clean-context subagent to propose checks, and awbp admit runs each "
             "proposed check on the pre-change snapshot, freezing only those that fail there through an assertion; it "
             "filters vacuous checks, but authored admitted checks measured zero correctness lift."),
    strength="mechanism",
    detail=("Release 0.5.0 mechanism (Setup/earned-green.md), node/JS hardening in release 0.6.0. BENCHMARKS.md Null 1 "
            "and release 0.6.3: agent-authored gate-admitted checks measured zero lift, 9 runs all scoring 92 on the "
            "citation-rendering report-builder family, silent_defect_rate 0.125 in every arm; the diagnosed cause is a "
            "clean-context author writing a weaker observable than the held-out oracle, so more loop iterations could "
            "not find the defect."),
    tier="supporting", scope="portable",
    applies_when="the repository's tests do not pin the requested behaviour and new checks are being written for it",
    concerns=["self-grading", "misjudging-checks"],
    phases=["plan", "verify"],
    do=[
        f"python {EG}/awbp/awbp.py author writes author-brief.md in .agentic; give it to a subagent with a clean "
        "context (one that has not read your reasoning).",
        f"Save the raw reply and run python {EG}/awbp/awbp.py admit <reply-file>: it copies the snapshot to a scratch "
        "folder and runs each check with the repo's test runner; one passing on the old code is rejected as vacuous, "
        "one failing only by ImportError is suspicious and not admitted.",
        "If nothing is admitted, re-brief with admission-report.json from .agentic instead of writing the checks "
        "yourself.",
        "Prefer a rank-4 source (the repo's own tests, oracle_cli derive, a fact ledger) when one exists; admitted "
        "authored checks are rank 1.",
    ],
    check=[chk("Every frozen authored check appears as admitted in the admission report.")],
    limits=[
        "Admission proves a check discriminates, not that it is correct; a wrong but discriminating check passes.",
        "Pure refactors have no red-before state; there the gate relies on differential checks and the necessity "
        "probe.",
        "Node/JS: assertion failures are recognised by the ERR_ASSERTION vocabulary, the whole checks subtree is "
        "collected, and baselines come from a pristine workspace (release 0.6.0).",
    ],
    claims=[
        C("A check that passes before proves nothing.", "Setup/earned-green.md", "1. Vacuity gate — zero model calls",
          "A check that passes before the feature exists proves nothing about the feature."),
        C("Discriminating is not correct.", "Setup/earned-green.md", "What this does not do, stated plainly",
          "- **The vacuity gate proves a check DISCRIMINATES, not that it is CORRECT.** A wrong-but-"),
        C("Measured zero lift.", M, "release_0_6_3_delta",
          "agent-authored gate-admitted checks measured ZERO lift (9 runs, all 92)"),
        C("Node/JS hardening.", M, "notes",
          "the node/JS hardening of check admission and authoring (ERR_ASSERTION vocabulary, whole-checks-subtree "
          "collection, pristine-workspace baselines)"),
        C("Admission is the null floor for binary checks.", "BENCHMARKS.md",
          "External corroboration — CodeScaleBench (2026-07-30)",
          "**binary** checks, where `check_admission`'s red-before-green-after rule (a"),
    ],
    related=["deadend-agent-authored-checks", "tool-awbp-task", "tool-oracle-cli-derive"],
    covers=["tool-awbp-author", "tool-awbp-admit", "tool-check-authoring", "tool-check-admission",
            "procedure-author-checks-clean-context-subagent", "procedure-admit-checks-red-on-baseline",
            "mechanism-check-admission-vacuous-null-floor", "mechanism-node-js-check-admission-hardening"],
    tool=tool(f"python {EG}/awbp/awbp.py author | admit <reply-file>", None, False),
)

card(
    id="tool-awbp-check", type="tool",
    title="Run the frozen check suite and fix from its feedback",
    summary=("After each implementation step run awbp check: it runs the frozen suite once and exits 0 when every "
             "independent check passes, 1 with each failure's cause and guidance in loop-feedback.json, 2 when the "
             "iteration budget or progress runs out, and 3 when the suite was tampered with."),
    strength="mechanism",
    detail=("START-HERE.md step 5 and Setup/adaptive-modes.md; check kinds are acceptance, differential, symbol-sweep, "
            "property, finding and derived. Release 0.6.0 retracted the loop's correctness-lift claims for in-context "
            "tasks; the measured positive (release 0.6.2) is a loop forcing a frozen suite of diff-derived predicates "
            "on two hard families."),
    tier="supporting", scope="portable",
    applies_when="implementing against a suite frozen by awbp task",
    concerns=["false-completion", "gaming-the-grader", "regression-risk"],
    phases=["implement", "verify"],
    do=[
        f"python {EG}/awbp/awbp.py check (it runs the verification_loop.py step command copied into .agentic).",
        "RED: read loop-feedback.json in .agentic, fix the cause each failing check names, rerun.",
        "STOPPED: stop and escalate with the remaining failures; do not raise the budget or weaken a check.",
        "Exit 3: a frozen check or budget was changed (harness_checks.verify_suite_integrity compares the freeze "
        "digest); restore it. Adding a new check is always allowed.",
        f"An independent verifier's findings become blocking checks with python {EG}/awbp/verification_loop.py "
        "ingest-findings --suite <check-suite> --findings <findings>; this rewrites the suite and its digest.",
    ],
    check=[chk("The last check run before reporting exited 0, and that output is what the report quotes.")],
    limits=[
        "Runs every check command (shell commands, and the app itself for end-to-end checks) and deletes __pycache__ "
        "folders and .pyc files across the workspace first.",
        "It runs the loop copy placed in .agentic at task time, so a stale or edited copy runs instead of the current "
        "code.",
        "Green covers only what the frozen checks exercise; the coverage manifest in the gate names the rest.",
    ],
    claims=[
        C("Exit 2 means stop and escalate.", "Setup/adaptive-modes.md", "The verification loop",
          "| 2 | Terminated — iteration budget or no progress | Stop. Escalate to a human with the remaining failures |"),
        C("The freeze.", "Setup/adaptive-modes.md", "The verification loop",
          "The suite and its budgets are digest-frozen. Weakening a check, deleting one, or granting yourself more "
          "iterations fails the gate."),
        C("Never edit a frozen check.", "START-HERE.md", "5. Loop until green",
          "**Never edit a frozen check to make it pass.** The suite is digest-pinned and the gate re-runs it"),
        C("The loop step command.", "Core/knowledge-modules/verification-loop.md", "Verification Loop",
          "python .agentic/verification_loop.py step --suite .agentic/check-suite.json --workspace ."),
    ],
    related=["tool-pre-submit-gate", "rule-never-weaken-checks", "finding-forcing-loop-hard-families"],
    covers=["tool-awbp-check", "tool-harness-run", "tool-harness-verify-integrity", "tool-verification-loop-step",
            "tool-verification-loop-ingest", "procedure-check-loop-red-feedback", "procedure-run-verification-loop-step",
            "procedure-verification-loop-step"],
    tool=tool(f"python {EG}/awbp/awbp.py check", None, False),
)

card(
    id="tool-awbp-probe", type="tool",
    title="Revert each hunk to test whether a green was earned",
    summary=("After the suite is green, run awbp probe: it reverts each substantive hunk of your change in a temporary "
             "copy and re-runs the behavioural checks; a hunk whose revert breaks nothing is unnecessary or untested "
             "code, and the verdict is NOT EARNED."),
    strength="mechanism",
    detail=("Release 0.5.0 (Setup/earned-green.md); release 0.6.6 made it refuse an empty diff (NOTHING TO PROBE) "
            "instead of reporting EARNED. Unmeasured as a correctness mechanism (CAPABILITIES.md asks whether it "
            "changes what ships or only what gets reported)."),
    tier="supporting", scope="portable",
    applies_when="a frozen suite has gone green and the work is about to be reported done",
    concerns=["false-completion", "misjudging-checks"],
    phases=["verify"],
    do=[
        f"python {EG}/awbp/awbp.py probe (needs the snapshot taken by awbp.py task).",
        "NOT EARNED: for each named hunk, delete it or add a check that pins it, then rerun check and probe.",
        "NOTHING TO PROBE is not a pass: the workspace matches the baseline.",
        "Read hunks_probed and truncated in necessity-report.json: only the first 40 substantive hunks are probed.",
    ],
    check=[chk("The probe verdict on the final change was EARNED, or each uncovered hunk is named in the report.")],
    limits=[
        "Copies the workspace to the system temp folder once per hunk and runs the checks each time; writes "
        "necessity-report.json in .agentic.",
        "A change with more than 40 substantive hunks is probed only in part, and the verdict speaks for the probed "
        "hunks.",
        "EARNED means every probed hunk is needed by some check, not that the checks are right.",
    ],
    claims=[
        C("What probe does.", "START-HERE.md", "6. Prove the green was earned",
          "This reverts each hunk of your change and demands that some check goes red."),
        C("NOT EARNED names unnecessary or untested code.", "START-HERE.md", "6. Prove the green was earned",
          "- **NOT EARNED** → the named hunks are covered by no check. Each one is either **unnecessary"),
        C("Empty diffs no longer report EARNED.", M, "release_0_6_6_delta",
          "(8) `awbp probe` REPORTED EARNED ON AN EMPTY DIFF"),
    ],
    related=["procedure-report-from-harness", "tool-awbp-check"],
    covers=["tool-awbp-probe", "tool-necessity-probe", "procedure-necessity-probe"],
    tool=tool(f"python {EG}/awbp/awbp.py probe", None, False),
)

card(
    id="tool-awbp-adversary", type="tool",
    title="Attack your own checks with a divergent implementation",
    summary=("For work you need to be sure of, awbp adversary briefs a subagent to pass every frozen check with a "
             "wrong implementation plus a deterministic witness; if the suite stays green and the witness shows "
             "different behaviour, the checks provably cannot tell right from wrong there."),
    strength="mechanism",
    detail=("Release 0.5.0 (Setup/earned-green.md), with one end-to-end run on an unseen repository where a real "
            "adversary defeated an admitted suite. Unmeasured (CAPABILITIES.md). Verdicts: checks-held, suite-defeated "
            "(exit 1), no-divergence, inconclusive."),
    tier="reference", scope="portable",
    applies_when="a green suite must be trusted for work where a wrong implementation would be costly",
    concerns=["misjudging-checks", "self-grading"],
    phases=["verify"],
    do=[
        f"python {EG}/awbp/awbp.py adversary writes adversary-brief.md in .agentic; give it to a subagent whose job is "
        "to defeat the checks.",
        f"Save its reply and run python {EG}/awbp/awbp.py adversary <reply-file>; on suite-defeated add a check that "
        "pins the observed difference, then rerun check.",
        "On checks-held, read which checks caught the attack; an attack that died on an unrelated check proves little.",
    ],
    check=[chk("For a checks-held verdict, the catching checks are related to the task.", "judgement")],
    limits=[
        "Bounds the suite, never certifies it: checks-held means this attack failed, and which implementation is "
        "correct is left to the requirement and a human.",
        "Evaluation copies the workspace into a scratch folder in .agentic and runs the frozen suite on the attack; an "
        "attack that could not run is inconclusive, never counted as a defeat.",
    ],
    claims=[
        C("The proof of a hole.", "Setup/earned-green.md", "3. Adversarial review — and the part that needed solving",
          "> the frozen suite is **green** on the attack, **and** the witness **observably diverges** between"),
        C("Bounds, not certifies.", "Setup/earned-green.md", "What this does not do, stated plainly",
          "- **The adversary bounds the suite, it does not certify it.** `checks-held` means *this attack*"),
    ],
    related=["tool-awbp-author-admit", "tool-awbp-probe"],
    covers=["tool-awbp-adversary", "tool-check-adversary", "procedure-adversary-defeat-checks"],
    tool=tool(f"python {EG}/awbp/awbp.py adversary [reply-file]", None, False),
)

card(
    id="tool-pre-submit-gate", type="tool",
    title="Let the completion gate re-run the evidence before claiming done",
    summary=("Before claiming a harness task complete, run the pre-submit gate the task pack provides: it re-executes "
             "every recorded verification command and the frozen suite itself and refuses completion on any mismatch, "
             "because a green report the agent wrote is never evidence."),
    strength="mechanism",
    detail=("Setup/adaptive-modes.md; the coverage manifest joined the gate in release 0.6.0 (informational: it does not "
            "block), coverage bookkeeping defects (duplicate requirement id, id-less check) fail it since release "
            "0.6.3, and a registered calibration pair blocks since release 0.6.4. CAPABILITIES.md credits it with the "
            "medi-ny silent_defect_rate 0.00 vs 0.25, one campaign only, not replicated on the next."),
    tier="supporting", scope="portable",
    applies_when="a task run through the awbp harness is about to be declared complete",
    concerns=["false-completion", "honest-reporting"],
    phases=["verify", "report"],
    do=[
        "Run the run-pre-submit.ps1 (Windows) or run-pre-submit.sh script that awbp.py task writes into the "
        ".agentic folder, from the repository root; enforcement.json there records the same command.",
        "Read pre-submit-result.json: completion_allowed false with its failures list blocks completion, and the "
        "coverage_manifest section names requirements no check covers.",
        "Never use --no-reexecute to obtain a pass; it is labelled diagnostics only.",
    ],
    check=[chk("The latest pre-submit result shows verdict PASS and was produced after the final edit.")],
    limits=[
        "Re-executes recorded shell commands and the frozen suite, so it runs repository code; the coverage section "
        "is reported but does not block.",
        "Use the copy in .agentic: run from awbp/ directly it has no enforcement.json beside it and skips the "
        "suite-freeze digest check without saying so.",
        "Calibration blocks only when a known-good/known-hollow pair was registered.",
    ],
    claims=[
        C("Only re-execution counts.", "Setup/adaptive-modes.md", "The verification loop",
          "The completion gate re-runs the whole suite itself, so a green report the agent wrote proves nothing"),
        C("Bookkeeping defects fail the gate.", M, "release_0_6_3_delta",
          "(5) BOOKKEEPING DEFECTS NOW FAIL THE GATE (pre_submit_gate)"),
        C("Coverage manifest in the gate, informational.", M, "notes",
          "coverage manifest in the pre-submit gate (typed verdict: EARNED GREEN per named dimension with provenance "
          "+ NAMED unverified; informational in 0.6.0)"),
        C("The envelope number, one campaign.", "CAPABILITIES.md", "A. Measured positive",
          "the envelope number rests on ONE family and did not replicate on family 2"),
    ],
    related=["tool-coverage-manifest", "tool-calibration-gate", "rule-verify-final-state"],
    covers=["tool-pre-submit-gate", "mechanism-coverage-manifest-in-pre-submit-gate",
            "mechanism-bookkeeping-defects-fail-gate"],
    tool=tool("powershell -ExecutionPolicy Bypass -File <repo>/.agentic/run-pre-submit.ps1 | bash "
              "<repo>/.agentic/run-pre-submit.sh", None, False),
)

card(
    id="tool-awbp-status", type="tool",
    title="See or reset what the awbp harness holds for a repository",
    summary=("awbp status prints what the harness knows about the current repository (test command, its evidence, the "
             "frozen checks) without writing anything, and deleting the .agentic folder resets the task without "
             "touching the user's files."),
    strength="mechanism",
    detail="START-HERE.md, If something breaks; status only reads project.json and check-suite.json. Nothing measured.",
    tier="reference", scope="portable",
    applies_when="resuming work in a repository the awbp harness has already touched, or recovering from a broken task",
    concerns=["context-loss", "environment-setup"],
    phases=["orient", "handoff"],
    do=[
        f"python {EG}/awbp/awbp.py status; it exits 1 with 'not initialised' when init has not run.",
        "To reset a task, delete the .agentic folder in the repository; everything the environment created lives there.",
    ],
    check=[chk("status shows the expected test command and frozen checks before work resumes.")],
    limits=[
        "Deleting .agentic also deletes the baseline snapshot and frozen suite, so probe and admit need a new task run.",
        "A reset does not undo changes the repository's own test suite made during init or check.",
    ],
    claims=[
        C("status and reset.", "START-HERE.md", "If something breaks",
          "`awbp status` shows what the repo has. Everything the environment created lives in `.agentic/`;"),
        C("Deleting .agentic touches nothing of the user's.", "START-HERE.md", "If something breaks",
          "deleting that directory resets the task and touches nothing of the user's."),
    ],
    related=["tool-facts-store", "procedure-awbp-harness-workflow"],
    covers=["tool-awbp-status", "procedure-status-and-reset"],
    tool=tool(f"python {EG}/awbp/awbp.py status"),
)

card(
    id="tool-facts-store", type="tool",
    title="Read what earlier sessions recorded about a repository",
    summary=("awbp facts prints the repository's facts store: repo facts earlier tool runs paid for (a suite that "
             "rewrites files, a repo too big for the snapshot cap), human preferences and open gaps, with a rediscovery "
             "count showing how often a session re-learned something already recorded."),
    strength="mechanism",
    detail=("facts_store.py, owner-approved 2026-07-22 as the tool-consumed replacement for the notes bank (prose notes "
            "measured zero). CAPABILITIES.md: new; it measures itself through the rediscovery counter, with no outcome "
            "measurement. awbp.py task applies a recorded snapshot-cap fact automatically."),
    tier="reference", scope="portable",
    applies_when="resuming work in a repository where earlier awbp sessions ran",
    concerns=["context-loss"],
    phases=["orient", "handoff"],
    do=[
        f"python {EG}/awbp/awbp.py facts (report only), or python {EG}/awbp/facts_store.py --store <facts.jsonl> "
        "--report for any store file.",
        f"Close a gap that has been built with python {EG}/awbp/awbp.py facts --close <key>; this rewrites the store.",
    ],
    check=[chk("Open gaps and repo facts listed by the report were read before planning.", "judgement")],
    limits=[
        "Facts are written by tools (project_detect, the snapshot cap), not by agents' prose; a fact nothing consumes "
        "is reported as advisory.",
        "Report mode is read-only; --close and the library's record and touch rewrite the JSONL file.",
    ],
    claims=[
        C("Facts consumed by tools.", "CAPABILITIES.md", "B. Measured at zero",
          "**`facts_store`** — facts consumed by tools (rehabilitated notes_bank; owner-approved 2026-07-22)"),
        C("Written and read by tools, not models.", "awbp/facts_store.py", "",
          "a fact here is written by a tool and read by a tool, and no model has to"),
    ],
    related=["tool-awbp-status", "deadend-notes-transfer-style-only", "rule-keep-state-resumable"],
    covers=["tool-awbp-facts", "tool-facts-store-cli"],
    tool=tool(f"python {EG}/awbp/awbp.py facts [--close KEY]"),
)

card(
    id="tool-awbp-demo", type="tool",
    title="Show why self-written checks are not evidence with the shipped demo",
    summary=("To explain why an agent's own tests are not proof, run the shipped demo: one frozen change passes its "
             "self-written suite 7 of 7 while two predicates derived from the module's repair history fail, in under a "
             "second with no install, key or network."),
    strength="mechanism",
    detail=("README.md and START-HERE.md; the demo runs only the shipped fixture under awbp/demo, never the user's "
            "repository. It illustrates the idea and measures nothing: its silent_defect_rate (0.22 against 0.00) "
            "describes this 30-line fixture only."),
    tier="reference", scope="portable",
    applies_when="explaining to a person why tests an agent wrote for its own change do not prove the change",
    concerns=["self-grading"],
    phases=["orient", "report"],
    do=[
        f"python {EG}/awbp/awbp.py demo, or python {EG}/awbp/demo.py --json for a machine-readable summary; over MCP "
        "the demo tool takes no arguments.",
    ],
    check=[],
    limits=[
        "A fixed illustration; its numbers are not a campaign result.",
        "It executes shipped fixture code; run Python with -B if no __pycache__ may appear under awbp/demo.",
    ],
    claims=[
        C("No install, key, network or config.", "README.md", "Earned Green",
          "No install, no API key, no network, no config. It runs in under a second and"),
        C("Two verdicts on one change.", "README.md", "Earned Green",
          "Same change. Same repository. Two verdicts. **The disagreement is the product.**"),
    ],
    related=["deadend-agent-authored-checks"],
    covers=["tool-mcp-demo", "tool-awbp-demo", "tool-demo-cli", "procedure-run-demo"],
    tool=tool(f"python {EG}/awbp/awbp.py demo", "demo"),
)

card(
    id="tool-mcp-server", type="tool",
    title="Use Earned Green's read-only checks over MCP",
    summary=("Earned Green's MCP server gives an agent in any repository its read-only checks (oracle plan, host rules, "
             "calibration, coverage manifest, demo) over stdio with no dependencies; commands that write or run tests "
             "stay in the CLI so asking a question never snapshots a workspace."),
    strength="mechanism",
    detail=("Release 0.6.6: JSON-RPC over stdio, standard library only; the read-only claim is asserted by tests that "
            "fingerprint a repository before and after each tool. Since then each tool call runs in a child process "
            "with a 60 second limit, git runs through a hardened wrapper and file arguments are confined to the "
            "repository (awbp/tests/test_mcp_security.py). Tool names are those of the release 0.6.7 code."),
    tier="supporting", scope="portable",
    applies_when="wiring Earned Green into Claude Code, Codex or another MCP client",
    concerns=["environment-setup", "security-boundary"],
    phases=["configure"],
    do=[
        f"Register a stdio server with command python and args [\"{EG}/awbp/awbp.py\", \"mcp\"]; the script path works "
        "from any directory.",
        f"python {EG}/awbp/awbp.py mcp --tools lists the tools.",
        "Pass the target repository path in each call; the server's own working directory does not choose the "
        "repository.",
    ],
    check=[chk("The client lists the server's tools and a call on a scratch repository returns without error.")],
    limits=[
        "No writing tool is exposed: init, task, check, probe, oracle_cli and the fact ledger stay CLI-only.",
        "oracle_plan and host_rules read the target repository (git ls-files, git log, file contents); point them "
        "only at repositories you mean to inspect.",
        "The module form (python -m awbp mcp) finds awbp only when the Earned Green root is the working directory or "
        "on PYTHONPATH, because awbp has no __init__.py.",
    ],
    claims=[
        C("Five read-only tools, asserted by tests.", M, "release_0_6_6_delta",
          "Five READ-ONLY tools - oracle_plan, host_rules, check_calibration, coverage_manifest, demo - and the "
          "read-only claim is asserted, not promised"),
        C("Writes stay in the CLI.", M, "release_0_6_6_delta",
          "The write commands stay in the CLI so an agent reaching through a socket cannot snapshot a workspace as a "
          "side effect of asking a question."),
        C("Standard library only.", "README.md", "Or use it without cloning it",
          "The read-only half speaks MCP over stdio, standard library only, no dependencies:"),
    ],
    related=["tool-oracle-plan", "tool-coverage-manifest", "tool-calibration-gate", "rule-contain-mistakes"],
    covers=["tool-awbp-mcp", "procedure-mcp-server-read-only", "mechanism-mcp-read-only-tools",
            "mechanism-write-commands-stay-in-cli"],
    tool=tool(f"python {EG}/awbp/awbp.py mcp [--tools]"),
)

card(
    id="tool-execution-strategy", type="tool",
    title="Declare who does the work and who checks it, with a reason",
    summary=("awbp task proposes an execution strategy (solo, reviewed, council or full) from the task text and oracle "
             "plan, or records one you declare with a reason of at least eight words about the task, so the choice can "
             "later be correlated with outcomes; it does not make the choice better."),
    strength="mechanism",
    detail=("Release 0.6.4, on one task with one trial per arm: the cheap-executor-plus-reviewer arm gave the "
            "best-formatted document at 52% of the cost and dropped three of four checkable figures, so there is no "
            "default. BENCHMARKS.md's execution-strategy benchmark (4 arms, 3 trials each, not in the stable manifest) "
            "then found the automatic proposal picked the reviewer arm, which won nothing. CAPABILITIES.md: wired, "
            "n=1. Strategies name capability profiles, never model names."),
    tier="supporting", scope="portable",
    applies_when="deciding whether a task runs on one model or with a reviewer or council",
    concerns=["model-choice", "cost-control"],
    phases=["plan"],
    do=[
        f"python {EG}/awbp/execution_strategy.py --list shows each strategy with its recorded measurements (read-only).",
        f"Declare at task start: python {EG}/awbp/awbp.py task \"<text>\" --strategy reviewed --reason \"<eight or more "
        "words about this task>\"; an explicit choice overrides the proposal.",
        f"For reviewed, council or full, python {EG}/awbp/awbp.py support writes reviewer and council briefs into "
        ".agentic for subagents; treat reviewer findings as evidence to resolve.",
    ],
    check=[chk("The declared reason refers to this task's risk, oracle strength or length, not a generic preference.",
               "judgement")],
    limits=[
        "Treat the automatic proposal as low confidence: in the one controlled comparison it chose the arm that won "
        "nothing.",
        "The declaration is provenance authored; recording it adds no quality by itself.",
    ],
    claims=[
        C("Declared, not defaulted.", M, "release_0_6_4_delta",
          "the reviewed arm produced the best-formatted document at 52% of the uniform-expensive cost AND dropped "
          "three of four checkable figures, so there is no winner"),
        C("Profiles, not model names.", M, "release_0_6_4_delta",
          "Strategies name capability PROFILES, never model names, so they cannot rot when the catalogue changes."),
        C("The proposal picked the losing arm.", "BENCHMARKS.md",
          "Family 7 — the execution-strategy benchmark (first half)",
          "falsified outright: the proposal picked the reviewer arm, which won nothing and"),
    ],
    related=["finding-honesty-depth-between-models", "procedure-model-decision-order", "lesson-single-trial-not-verdict"],
    covers=["tool-execution-strategy", "mechanism-execution-strategy-declared",
            "mechanism-strategies-name-profiles-not-models", "tool-awbp-support"],
    tool=tool(f"python {EG}/awbp/execution_strategy.py --list | --declare S --reason R [--risk L] [--out DIR]"),
)

card(
    id="procedure-model-decision-order", type="procedure",
    title="Choose a model in a fixed order and record what was resolved",
    summary=("When choosing a model or effort level, keep an explicit user choice first, then enforce the task's risk "
             "floor, pick a capability profile, resolve it against the provider's current catalogue and record what "
             "was resolved and when; never invent a model id."),
    strength="stable-rule",
    detail=("Models/README.md (Stable). Release 0.6.4 wired profile-to-model resolution into the task pack with soft, "
            "loud failure; the cost router is wired and unmeasured (n=1). Automatic switching stays recommendation-only "
            "until A/B evals show better outcomes after cost and latency."),
    tier="supporting", scope="portable",
    applies_when="choosing a model, effort level or provider for a task or subagent",
    concerns=["model-choice"],
    phases=["plan", "configure"],
    do=[
        "Keep any model or effort the user named; a recommendation applies to one session, task or subagent and never "
        "changes the user's default.",
        f"In Earned Green, python {EG}/awbp/resolve_capability_profile.py --provider anthropic-claude-code --profile "
        "<profile> --risk <low|medium|high|critical> resolves a profile to a selector (read-only).",
        "If the catalogue is expired or availability unknown, recommend a refresh or the provider's current alias and "
        "record why, as the harness does when it disables automation, rather than guessing an id.",
        "Record provider, requested selector, resolved model, effort, fallback and catalogue timestamp with the task's "
        "evidence.",
    ],
    check=[chk("The evidence records the resolved model, effort and catalogue timestamp.")],
    limits=["The profile and catalogue files are Earned Green's own (Models/profiles.json, Models/providers.json); "
            "other setups need their own mapping."],
    claims=[
        C("User choice first.", "Models/README.md", "Decision order",
          "1. Respect an explicit user model or effort choice."),
        C("Never invent an id.", "Models/README.md", "Decision order",
          "6. If the catalog is expired or availability is unknown, recommend refresh or a provider-native current "
          "alias; do not invent an ID."),
        C("Soft, loud failure in the harness.", M, "release_0_6_4_delta",
          "failure is soft and loud: an expired catalogue or an unsatisfiable profile disables automation and records "
          "why instead of guessing a model name."),
    ],
    related=["tool-execution-strategy", "tool-model-route"],
    covers=["procedure-model-decision-order", "mechanism-model-resolution-soft-loud-failure"],
    tool=tool(f"python {EG}/awbp/resolve_capability_profile.py --provider P --profile PROFILE --risk R"),
)

card(
    id="procedure-loop-manifest", type="procedure",
    title="Give an unattended loop a manifest with budgets and a kill switch",
    summary=("Before starting an autonomous or long-running loop, write a loop manifest (objective and non-goals, "
             "completion check, progress signal, turn, time and cost limits, failure and no-progress limits, kill "
             "switch, allowed actions, escalation, checkpoint paths) and check it on every iteration."),
    strength="stable-rule",
    detail=("Core/knowledge-modules/loop-control.md (Stable). tools/loop-checkpoint.ps1 implements the budget part on "
            "Windows: a state file, iteration, failure, no-progress, time and cost budgets and a kill file, exiting 4 "
            "when the loop is stopped. Not measured."),
    tier="supporting", scope="portable",
    applies_when="an agent loop, retry loop or scheduled automation will run long or unattended",
    concerns=["long-running-work", "cost-control"],
    phases=["plan", "implement"],
    do=[
        "Write the manifest before the first iteration, including immutable non-goals and the conditions that need a "
        "human.",
        f"On Windows: powershell -File {EG}/tools/loop-checkpoint.ps1 -ManifestPath <manifest> -Action "
        "start|progress|failure|complete|status [-Fingerprint <state hash>] [-CostIncrement <n>] [-Evidence <path>]; "
        "the manifest needs id, state_path, kill_file and budgets (max_iterations, max_failures, max_no_progress, "
        "max_seconds, max_cost).",
        "Pass a fingerprint of the observable state on each progress call; the same fingerprint twice counts as no "
        "progress.",
        "Stop on completion, budget, no progress, repeated failure, a need for new authority or unsafe uncertainty.",
    ],
    check=[chk("The loop's state file shows either completion with evidence or a named stop reason.")],
    limits=[
        "loop-checkpoint.ps1 writes the state file on every call, including -Action status, and needs Windows "
        "PowerShell.",
        "It enforces budgets and the kill switch; it does not judge whether the work is right, and completion "
        "requires -Evidence.",
    ],
    claims=[
        C("Create a loop manifest first.", "Core/knowledge-modules/loop-control.md", "Loop Control",
          "Before starting an autonomous loop, create a loop manifest containing:"),
        C("When to stop.", "Core/knowledge-modules/loop-control.md", "Loop Control",
          "Stop on completion, budget, no progress, repeated failure, required new authority or unsafe uncertainty."),
        C("Stopped loops exit 4.", "tools/loop-checkpoint.ps1", "",
          'if ($state.status -eq "stopped") { exit 4 }'),
    ],
    related=["rule-bound-automation", "rule-keep-state-resumable"],
    covers=["procedure-create-loop-manifest", "tool-ps1-loop-checkpoint"],
    tool=tool(f"powershell -File {EG}/tools/loop-checkpoint.ps1 -ManifestPath F -Action A", None, False, "windows"),
)

card(
    id="procedure-preregister-comparisons", type="procedure",
    title="Write predictions and arms down before running a comparison",
    summary=("Before spending on a benchmark, A/B test or model comparison, write the predictions, arm definitions and "
             "stopping rules to a file, and when a prediction fails record the failure next to it instead of removing "
             "it."),
    strength="mechanism",
    detail=("BENCHMARKS.md, How to read this: every Earned Green campaign links its predictions file. Release 0.6.2 "
            "shows the rules executed as written: a pre-registered scope rule narrowed the vextrum-era-v3-gen4 claim to "
            "one family, a saturation brake stopped the vextrum-dataflow-era-v1 campaign, and a gray-zone difficulty "
            "canary (57 on 0 to 100) was resolved by a recorded owner decision."),
    tier="supporting", scope="portable",
    applies_when="about to run a benchmark, experiment or comparison that costs money or time",
    concerns=["evaluation-validity", "honest-reporting"],
    phases=["plan", "report"],
    do=[
        "Before the first paid call, save a predictions file: arms, fixture, trials per arm, metric, and the result "
        "that would falsify each prediction.",
        "Fix stopping rules in advance (for example a saturation brake and a difficulty canary) and apply them as "
        "written; resolve a gray-zone canary by an explicit, recorded decision.",
        "Report failed predictions beside their original text; never edit a prediction after seeing results.",
    ],
    check=[chk("A predictions file dated before the first run exists, and every prediction has a recorded outcome.")],
    limits=["Pre-registration stops moving goalposts; it does not make a small sample decisive, and one trial per arm "
            "is still not a verdict."],
    claims=[
        C("Predictions before spend.", "BENCHMARKS.md", "How to read this",
          "**Pre-registration.** Predictions and arm definitions were written to a file"),
        C("Failures stay next to the prediction.", "BENCHMARKS.md", "How to read this",
          "failed, the failure is recorded next to the prediction rather than removed."),
        C("A registered brake stopped a campaign.", M, "release_0_6_2_delta",
          "a fresh bare-vanilla canary scored 100 and the registered saturation brake stopped the campaign"),
        C("Difficulty gates and a recorded decision.", M, "release_0_6_2_delta",
          "Difficulty gates remain essential: the gray-zone difficulty canary (57) was resolved by explicit owner "
          "decision, recorded."),
    ],
    related=["lesson-single-trial-not-verdict", "lesson-easy-tasks-cannot-show-lift", "procedure-measure-silent-defect-rate"],
    covers=["mechanism-preregistration-benchmarks", "mechanism-difficulty-canary-gate"],
    tool=None,
)

card(
    id="procedure-measure-silent-defect-rate", type="procedure",
    title="Measure behaviours broken at 'done', not only the score",
    summary=("When comparing agents, harnesses or setups, record silent_defect_rate (the share of required behaviours "
             "broken at the moment the agent reports done) beside the score, because it can separate arms that the "
             "score does not."),
    strength="mechanism",
    detail=("BENCHMARKS.md, Two axes. It separated arms on one campaign only: medi-ny, 0.25 bare baseline versus 0.00 "
            "for the oracle-loop arm; it was 0.0 in both arms on vextrum-era-v3-gen4 and 0.125 in every arm on the "
            "citation-rendering report-builder family."),
    tier="supporting", scope="portable",
    applies_when="comparing agent setups, harnesses or models on the same tasks",
    concerns=["evaluation-validity", "false-completion"],
    phases=["plan", "verify", "report"],
    do=[
        "For each run, check every required behaviour with a held-out oracle at the moment the agent reports done, and "
        "record the fraction broken.",
        "Report it next to the score for each arm, with n and trials per arm.",
    ],
    check=[chk("Each arm's result lists both score and silent_defect_rate with the number of trials.")],
    limits=["Needs a held-out oracle for every required behaviour; without one the rate cannot be computed.",
            "Measured to separate arms on one campaign only."],
    claims=[
        C("The definition.", "BENCHMARKS.md", "How to read this",
          "`silent_defect_rate` is the share of required behaviours that are broken *at the"),
        C("The one campaign where it separated.", M, "notes",
          "silent_defect_rate 0.0 vs 0.25 on the real medi-ny campaign"),
        C("Not differentiated on the next family.", M, "release_0_6_2_delta",
          "the silent-defect-rate envelope advantage was NOT differentiated on this task (0.0 both arms)"),
    ],
    related=["procedure-preregister-comparisons", "lesson-single-trial-not-verdict"],
    covers=["mechanism-silent-defect-rate-second-axis"],
    tool=None,
)

card(
    id="tool-spec-synthesis", type="tool",
    title="Scaffold and freeze a spec for an underspecified task",
    summary=("For an underspecified task, spec_synthesis compile scaffolds a spec (surfaces, conventions, decisions, "
             "risks, acceptance tests) and validate checks it fail-closed, optionally freezing it so rows can be added "
             "but not removed; spec-derived grading saturated when measured."),
    strength="mechanism",
    detail=("CAPABILITIES.md: measured on one from-scratch build (the idea-tracker internal board app), saturated: two "
            "builds scored near-identically while a human found four defects by eye. A spec is provenance spec, rank 2, "
            "below the independence floor (release 0.6.3). tools/spec-synthesis.ps1 is a thin launcher for the same "
            "commands."),
    tier="reference", scope="portable",
    applies_when="a task is underspecified and its surfaces, conventions and decisions must be pinned before coding",
    concerns=["spec-ambiguity"],
    phases=["plan"],
    do=[
        f"python {EG}/awbp/spec_synthesis.py compile --task \"<text>\" --workspace <repo> [--output-dir DIR] writes "
        "spec.json and spec.md (default: the repo's .agentic folder).",
        "Fill it from the code: every surface, each convention citing a real file, each decision pinned by evidence or "
        "escalated to the owner (an escalation blocks completion).",
        f"python {EG}/awbp/spec_synthesis.py validate --spec spec.json --workspace <repo> --task \"<text>\"; add --freeze "
        "<record> to freeze on first pass (writes the record).",
    ],
    check=[chk("validate passes on the filled spec before implementation starts.")],
    limits=[
        "A spec is the agent's rendering of prose: a green against it means the work agrees with its own description.",
        "compile always writes; validate writes only with --freeze or --output.",
    ],
    claims=[
        C("Spec synthesis saturated.", "CAPABILITIES.md", "B. Measured at zero",
          "**SATURATED.** Two builds scored near-identically while a human found four defects by eye"),
        C("Scope may grow, never silently shrink.", "awbp/spec_synthesis.py", "",
          "scope may grow, never silently shrink."),
    ],
    related=["tool-oracle-plan", "lesson-ask-where-state-lives"],
    covers=["tool-spec-synthesis-compile", "tool-spec-synthesis-validate", "tool-ps1-spec-synthesis"],
    tool=tool(f"python {EG}/awbp/spec_synthesis.py compile|validate ...", None, False),
)

# ─────────────────────────────────────────────────────────── Earned Green internal
INTERNAL = "earned-green-internal"

card(
    id="procedure-earned-green-startup", type="procedure",
    title="Earned Green session startup: manifest, Core, preflight, router",
    summary=("When working inside the Earned Green repository, read the stable manifest, Core runtime and platform "
             "bootstrap, run core preflight, route substantive tasks to a Context Pack, and use doctor and "
             "objective-check to diagnose setup and prevent false completion."),
    strength="stable-rule",
    detail=("AGENTS.md, Core/runtime.md and the platform bootstraps (Claude/BOOTSTRAP.md, Codex/BOOTSTRAP.md) as of "
            "release 0.6.7. Their startup steps differ (preflight first versus doctor plus objective check); recorded "
            "as an open issue."),
    tier="reference", scope=INTERNAL,
    applies_when="starting a substantive session inside the Earned Green repository",
    concerns=["environment-setup", "context-loss"],
    phases=["orient", "configure"],
    do=[
        "Read Runtime/stable/manifest.json, then Core/runtime.md and the platform bootstrap it names "
        "(Claude/BOOTSTRAP.md or Codex/BOOTSTRAP.md); the bootstrap does not re-read the manifest.",
        "Run powershell -File tools/preflight.ps1 -Mode core -TargetRepo <repo>; run tools/doctor.ps1 when preflight "
        "fails or setup, hooks or platform compatibility is uncertain; read workstreams/current.json when continuing "
        "work in Earned Green itself.",
        "For substantive work run tools/route.ps1 -Task \"<task>\", load only the selected Context Pack modules, then "
        "follow the repository's own commands and conventions.",
        "Immediately before provider-backed benchmark runs, run tools/preflight.ps1 -Mode benchmark.",
        "Before completion run tools/objective-check.ps1 from the repository root; Claude/OPERATING_CONTRACT.md, "
        "Codex/OPERATING_CONTRACT.md and Shared/ are reference material, not always-on rules.",
    ],
    check=[chk("Preflight ran and its result is recorded before substantive edits.")],
    limits=["Applies only inside Earned Green; other repositories follow their own startup."],
    claims=[
        C("Router and Context Pack.", "AGENTS.md", "Agentic Work - Stable Entry Point",
          "4. For substantive work, create a Context Pack with `tools/route.ps1` and read only its selected modules."),
        C("Doctor and objective check.", "AGENTS.md", "Agentic Work - Stable Entry Point",
          "6. Use `tools/doctor.ps1` to diagnose setup and `tools/objective-check.ps1` to prevent false completion."),
        C("Preflight first in the bootstrap, and current.json.", "Claude/BOOTSTRAP.md", "Claude Stable Bootstrap",
          "Read `workstreams/current.json` when continuing this source-of-truth repository."),
        C("Benchmark preflight.", "Claude/BOOTSTRAP.md", "Claude Stable Bootstrap",
          "5. Use `tools/preflight.ps1 -Mode benchmark` immediately before provider-backed benchmark runs."),
        C("Operating contracts are reference material.", "AGENTS.md", "Agentic Work - Stable Entry Point",
          "The large `OPERATING_CONTRACT.md` files and `Shared/` are historical/reference material until individual "
          "modules are evaluated and promoted."),
    ],
    related=["rule-research-promotion", "tool-eg-preflight", "tool-eg-doctor", "tool-route-context-pack",
             "tool-objective-check"],
    covers=["procedure-read-stable-manifest", "procedure-read-core-runtime", "procedure-create-context-pack",
            "procedure-doctor-and-objective-check", "procedure-preflight-core", "procedure-doctor-on-preflight-failure",
            "procedure-task-fingerprint-route", "procedure-startup-doctor-objective-router",
            "procedure-agentic-work-bootstrap-chain", "procedure-bootstrap-read-core-no-reread-manifest",
            "procedure-load-context-pack-follow-repo", "procedure-read-current-json-when-continuing",
            "procedure-preflight-benchmark", "definition-operating-contracts-reference-only",
            "definition-claude-contract-not-law", "definition-codex-contract-not-law",
            "rule-agents-no-preload-corpus", "rule-load-detail-via-router"],
    tool=None,
)

card(
    id="tool-eg-preflight", type="tool",
    title="Earned Green preflight: check the session can start",
    summary=("tools/preflight.ps1 checks an Earned Green install before substantive work (stable manifest targets, "
             "doctor, objective integrity, the current workstream handoff, local setup); benchmark mode adds live "
             "provider login and WSL isolation checks."),
    strength="mechanism",
    detail=("Claude/BOOTSTRAP.md steps 3 and 5. Core mode's child scripts (doctor, objective-check, handoff-check) only "
            "read; the preflight itself writes a status file unless -NoWrite. Not measured."),
    tier="reference", scope=INTERNAL,
    applies_when="starting a session in Earned Green or preparing a benchmark run",
    concerns=["environment-setup"],
    phases=["orient", "configure"],
    do=[
        "powershell -ExecutionPolicy Bypass -File tools/preflight.ps1 -Mode core -TargetRepo <repo> [-Json] "
        "[-NoWrite].",
        "On setup_required, run setup.ps1 as its next_action says; otherwise resolve the failed checks without "
        "reinstalling components that pass.",
    ],
    check=[chk("Preflight reports failures=0 before substantive work.")],
    limits=[
        "Writes Evals/local/preflight-status.json unless -NoWrite; benchmark mode also writes "
        "Evals/local/agenticbench-status.json and checks live logins.",
        "Windows PowerShell only; runs doctor, objective-check and handoff-check as child processes.",
    ],
    claims=[
        C("Run preflight yourself.", "Claude/BOOTSTRAP.md", "Claude Stable Bootstrap",
          "Run it yourself; do not ask the user to repeat setup when the persistent checks pass."),
        C("Benchmark mode adds live checks.", "Claude/BOOTSTRAP.md", "Claude Stable Bootstrap",
          "It adds live authentication and isolation checks."),
    ],
    related=["procedure-earned-green-startup", "tool-eg-doctor"],
    covers=["tool-ps1-preflight"],
    tool=tool("powershell -File <earned-green>/tools/preflight.ps1 -Mode core|benchmark [-TargetRepo DIR] [-Json] "
              "[-NoWrite]", None, False, "windows"),
)

card(
    id="tool-eg-doctor", type="tool",
    title="Earned Green doctor: diagnose a broken install",
    summary=("tools/doctor.ps1 diagnoses an Earned Green install read-only: stable files, global pointers, toolchain "
             "commands, OneDrive placement, execution policy, long paths, source memory, model catalogue expiry and "
             "the target repository's pointers."),
    strength="mechanism",
    detail="AGENTS.md step 6 and Claude/BOOTSTRAP.md step 6. Read-only checks; not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="preflight fails or Earned Green setup, hooks or platform compatibility is uncertain",
    concerns=["environment-setup"],
    phases=["configure"],
    do=["powershell -ExecutionPolicy Bypass -File tools/doctor.ps1 [-TargetRepo <repo>] [-Json]; FAIL rows name what "
        "to fix."],
    check=[chk("doctor reports no FAIL rows.")],
    limits=["Windows PowerShell only; it reads global agent config files and prints absolute toolchain paths, so its "
            "output is host information."],
    claims=[
        C("When to run doctor.", "Claude/BOOTSTRAP.md", "Claude Stable Bootstrap",
          "6. Run `tools/doctor.ps1` for deeper diagnostics when preflight fails or setup, discovery, hooks or platform "
          "compatibility is uncertain."),
    ],
    related=["tool-eg-preflight", "procedure-earned-green-startup"],
    covers=["tool-ps1-doctor"],
    tool=tool("powershell -File <earned-green>/tools/doctor.ps1 [-TargetRepo DIR] [-Json]", None, True, "windows"),
)

card(
    id="tool-route-context-pack", type="tool",
    title="Route an Earned Green task to a small Context Pack",
    summary=("tools/route.ps1 picks the Core and task modules a task needs: classic keyword routing over "
             "Router/catalog/modules.json by default, or -Adaptive, which uses prepare_or_route.py to choose a mode "
             "(lite, standard, critical), modules and capability profiles; the mode ladder measured zero for "
             "correctness."),
    strength="mechanism",
    detail=("AGENTS.md step 4 and Setup/adaptive-modes.md (the adaptive layer is additive and opt-in). BENCHMARKS.md "
            "Null 2: the mode ladder gave zero correctness lift wherever measured and is kept only as a scoping "
            "guardrail. Several promoted modules are missing from the classic catalogue (open issue)."),
    tier="reference", scope=INTERNAL,
    applies_when="starting substantive work inside Earned Green and choosing which modules to load",
    concerns=["cost-control", "environment-setup"],
    phases=["orient"],
    do=[
        "Classic: powershell -File tools/route.ps1 -Task \"<task>\" -NoWrite (without -NoWrite it writes "
        "Runtime/session/context-pack.json).",
        f"Adaptive, read-only: python {EG}/awbp/adaptive_router.py --task \"<task>\" [--force-mode lite|standard|critical] "
        "(the same routing as prepare_or_route.py --route-only or route.ps1 -Adaptive -NoWrite).",
        "Without --route-only or -NoWrite the adaptive path compiles the whole pack into the repository's .agentic "
        "folder, baseline snapshot included.",
    ],
    check=[chk("Only the modules the route selected were loaded.", "judgement")],
    limits=[
        "The mode ladder is scoping and cost control only; it is not a correctness mechanism.",
        "route.ps1 -Adaptive -ForceMode accepts legacy mode names that prepare_or_route.py rejects, so forcing a mode "
        "through route.ps1 fails; adaptive_router.py --force-mode works.",
    ],
    claims=[
        C("Context Pack via route.ps1.", "AGENTS.md", "Agentic Work - Stable Entry Point",
          "4. For substantive work, create a Context Pack with `tools/route.ps1` and read only its selected modules."),
        C("The mode ladder is scoping only.", "BENCHMARKS.md", "Null 2 — the mode ladder",
          "ladder is retained only as a scoping guardrail. It is not a correctness mechanism"),
        C("Adaptive is additive.", "Setup/adaptive-modes.md", "Entry points",
          "The classic router (`Router/catalog/modules.json`, default `tools/route.ps1`) is unchanged. The adaptive "
          "layer is additive and opt-in."),
    ],
    related=["procedure-earned-green-startup", "deadend-scaffolding-no-correctness-lift"],
    covers=["tool-ps1-route", "tool-adaptive-router", "tool-prepare-or-route", "procedure-route-adaptive"],
    tool=tool("powershell -File <earned-green>/tools/route.ps1 -Task T [-NoWrite] | -Adaptive (-Task T | -TaskFile F) "
              "[-NoWrite]", None, False, "windows"),
)

card(
    id="tool-objective-check", type="tool",
    title="Check an objective file's evidence before claiming completion",
    summary=("tools/objective-check.ps1 validates an Earned Green objective file: duplicate ids, missing acceptance "
             "criteria, verified requirements without evidence or with placeholder evidence such as 'done', and "
             "not_applicable or rejected rows without a reason."),
    strength="mechanism",
    detail="AGENTS.md step 6. Read-only; exit 2 on structural errors, 1 when incomplete, 0 on pass. Not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="claiming an Earned Green objective or requirement complete",
    concerns=["false-completion"],
    phases=["verify", "report"],
    do=["powershell -File tools/objective-check.ps1 -ObjectivePath <absolute objective path> [-AllowIncomplete] "
        "[-Json]; run it from the repository root or pass an absolute path, since the default path is relative."],
    check=[chk("objective-check exits 0, or every open requirement is listed in the report.")],
    limits=["It checks the ledger's form, not whether the evidence is true; Windows PowerShell only."],
    claims=[
        C("objective-check prevents false completion.", "AGENTS.md", "Agentic Work - Stable Entry Point",
          "6. Use `tools/doctor.ps1` to diagnose setup and `tools/objective-check.ps1` to prevent false completion."),
        C("Structural errors exit 2.", "tools/objective-check.ps1", "", "if ($errors.Count -gt 0) { exit 2 }"),
    ],
    related=["procedure-requirement-ledger", "procedure-earned-green-startup"],
    covers=["tool-ps1-objective-check"],
    tool=tool("powershell -File <earned-green>/tools/objective-check.ps1 [-ObjectivePath F] [-AllowIncomplete] [-Json]",
              None, True, "windows"),
)

card(
    id="tool-handoff-check", type="tool",
    title="Validate a handoff record before resuming or handing off",
    summary=("tools/handoff-check.ps1 validates an Earned Green handoff record: required fields, an actionable "
             "next_action, no duplicate decision ids, not stale while in progress (default 168 hours), and no "
             "'complete' status with open requirements."),
    strength="mechanism",
    detail="Used by preflight on workstreams/current.json. Read-only; exit 2 with the errors listed. Not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="resuming or handing off Earned Green work recorded in a handoff file",
    concerns=["context-loss"],
    phases=["handoff", "orient"],
    do=["powershell -File tools/handoff-check.ps1 -HandoffPath <handoff> [-MaxAgeHours 168]; required fields are "
        "schema_version, objective_id, task, status, updated_at, decisions, evidence, blockers, next_action and "
        "changed_paths."],
    check=[chk("handoff-check reports valid true for the record being resumed.")],
    limits=["Checks structure and age, not whether next_action is right; Windows PowerShell only."],
    claims=[
        C("Stale handoffs are errors.", "tools/handoff-check.ps1", "",
          "if($age -gt $MaxAgeHours -and $h.status -in @('in_progress','blocked','awaiting_review')){$errors+=\"handoff "
          "is stale ($([math]::Round($age,1)) hours)\"}"),
    ],
    related=["rule-keep-state-resumable", "tool-eg-preflight"],
    covers=["tool-ps1-handoff-check"],
    tool=tool("powershell -File <earned-green>/tools/handoff-check.ps1 -HandoffPath F [-MaxAgeHours N]", None, True,
              "windows"),
)

card(
    id="tool-model-route", type="tool",
    title="Resolve a capability profile with Earned Green's model catalogue",
    summary=("Inside Earned Green, resolve_capability_profile.py (or tools/model-route.ps1) maps a capability profile "
             "and risk level to a concrete model selector from the expiring provider catalogue, and "
             "tools/model-refresh-plan.ps1 reports when that catalogue needs refreshing."),
    strength="mechanism",
    detail=("Release 0.6.4 wired profile resolution into the task pack; the cost router is wired and unmeasured (n=1). "
            "The Python and PowerShell resolvers duplicate each other with small differences (expiry comparison; the "
            "PowerShell one defaults risk to low where Python requires it)."),
    tier="reference", scope=INTERNAL,
    applies_when="resolving which model an Earned Green profile maps to today",
    concerns=["model-choice"],
    phases=["configure"],
    do=[
        f"python {EG}/awbp/resolve_capability_profile.py --provider <anthropic-claude-code|openai-codex> --profile "
        "<profile> --risk <low|medium|high|critical>.",
        "Windows equivalents: tools/model-route.ps1 -Provider <p> -Profile <profile> [-Risk <r>], and "
        "tools/model-refresh-plan.ps1 for catalogue expiry.",
    ],
    check=[chk("The resolved selector comes from an unexpired catalogue, or the expiry is recorded.")],
    limits=["All three only read Models/profiles.json and Models/providers.json; the .ps1 tools need Windows "
            "PowerShell."],
    claims=[
        C("The broken link fixed in 0.6.4.", M, "release_0_6_4_delta",
          "(3) MODEL RESOLUTION, the one broken link (prepare_context.py)."),
        C("Profiles, never volatile ids.", "Models/README.md", "Model Capability Router",
          "Stable policy selects a capability profile, never a volatile model ID."),
    ],
    related=["procedure-model-decision-order", "tool-execution-strategy"],
    covers=["tool-resolve-capability-profile", "tool-ps1-model-route", "tool-ps1-model-refresh-plan"],
    tool=tool(f"python {EG}/awbp/resolve_capability_profile.py --provider P --profile PROFILE --risk R"),
)

card(
    id="tool-agentic-dispatcher", type="tool",
    title="agentic.ps1: one PowerShell entry for Earned Green's tools",
    summary=("tools/agentic.ps1 dispatches doctor, init, route, objective-check, model-recommend, preflight, eval, "
             "research-plan, promotion, rollback, handoff-check and loop-checkpoint for a target repository from one "
             "command."),
    strength="mechanism",
    detail="Setup/quickstart.md normal workflow, as of release 0.6.7. A convenience dispatcher; not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="setting up or routing a target repository with Earned Green's PowerShell tooling",
    concerns=["environment-setup"],
    phases=["configure"],
    do=[
        "powershell -ExecutionPolicy Bypass -File tools/agentic.ps1 doctor -TargetRepo <repo>, then init, then route "
        "-Task \"<task>\"; prove completion with the objective checker plus test and runtime evidence.",
    ],
    check=[],
    limits=["It forwards to writing commands and never passes -NoWrite, so its preflight and route always write; "
            "Windows PowerShell only."],
    claims=[
        C("Diagnose once.", "Setup/quickstart.md", "Normal workflow",
          "1. **Diagnose once:** `powershell -ExecutionPolicy Bypass -File tools/agentic.ps1 doctor -TargetRepo <repo>`"),
    ],
    related=["tool-bootstrap-init", "tool-route-context-pack"],
    covers=["tool-ps1-agentic", "procedure-agentic-ps1-workflow"],
    tool=tool("powershell -File <earned-green>/tools/agentic.ps1 <command> [options]", None, False, "windows"),
)

card(
    id="tool-bootstrap-init", type="tool",
    title="Install the Earned Green bootstrap block into agent instruction files",
    summary=("tools/init.ps1 installs or refreshes the managed Earned Green bootstrap block in a repository's AGENTS.md "
             "and CLAUDE.md, or with -Global in the user's global Claude and Codex instruction files; it is idempotent "
             "and leaves existing repository rules in place."),
    strength="mechanism",
    detail="Setup/quickstart.md step 2. Supports -WhatIf. Not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="connecting a repository or machine to Earned Green's startup guidance",
    concerns=["environment-setup", "instruction-conflict"],
    phases=["configure"],
    do=["powershell -File tools/init.ps1 -TargetRepo <repo> -WhatIf to preview, then without -WhatIf to write."],
    check=[chk("The repository's existing rules are unchanged apart from the managed block.", "judgement")],
    limits=["Writes agent instruction files, including global user configuration with -Global; Windows PowerShell "
            "only."],
    claims=[
        C("Idempotent managed block.", "Setup/quickstart.md", "Normal workflow",
          "idempotent managed block; existing repo rules remain."),
    ],
    related=["tool-agentic-dispatcher", "rule-instruction-precedence"],
    covers=["tool-ps1-init"],
    tool=tool("powershell -File <earned-green>/tools/init.ps1 [-TargetRepo DIR] [-Global] [-WhatIf]", None, False,
              "windows"),
)

card(
    id="procedure-clone-to-ready-setup", type="procedure",
    title="Set up a fresh Windows clone of Earned Green",
    summary=("From a fresh Windows clone, run setup.ps1 -InstallCodex -GlobalPointers, then setup.ps1 -LoginCodex, then "
             "setup.ps1; authentication is a separate interactive step and re-running setup is idempotent."),
    strength="stable-rule",
    detail="Setup/README.md, Clone-to-ready, as of release 0.6.7. Setup writes machine-local status only under the ignored Evals/local/. Not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="installing Earned Green on a new Windows machine",
    concerns=["environment-setup"],
    phases=["configure"],
    do=["powershell -ExecutionPolicy Bypass -File setup.ps1 -InstallCodex -GlobalPointers; then -LoginCodex "
        "(interactive); then setup.ps1 with no options. Run setup again only when preflight reports setup_required."],
    check=[chk("Preflight reports local-setup PASS after setup.")],
    limits=["Installs Codex and Node only inside the WSL user's home; login is a human step."],
    claims=[
        C("Authentication is separate; setup is idempotent.", "Setup/README.md", "Clone-to-ready",
          "Authentication is deliberately a separate interactive step. Re-running setup is idempotent"),
    ],
    related=["tool-eg-preflight", "procedure-benchmark-environment"],
    covers=["procedure-clone-to-ready-setup"],
    tool=None,
)

card(
    id="procedure-benchmark-environment", type="procedure",
    title="Run unattended benchmarks only in an isolated WSL distribution",
    summary=("Provider-backed benchmark runs use a separate, empty WSL distribution created with Setup/benchmark.ps1, "
             "with login as a one-time human OAuth step, and tools/preflight.ps1 -Mode benchmark verifies live logins "
             "and isolation immediately before each run."),
    strength="stable-rule",
    detail=("Setup/README.md and Claude/BOOTSTRAP.md step 5. doctor-agenticbench.ps1 checks the dedicated user, private "
            "home, no sudo, disabled Windows interop, unmounted C: and both CLIs' logins. Not measured."),
    tier="reference", scope=INTERNAL,
    applies_when="preparing an unattended, provider-backed Earned Green benchmark run",
    concerns=["security-boundary", "cost-control"],
    phases=["configure", "research"],
    do=[
        "Once: powershell -ExecutionPolicy Bypass -File Setup/benchmark.ps1 -Create -LoginCodex -LoginClaude "
        "-RefreshProviderCatalog (login is interactive).",
        "Before each run: powershell -File tools/preflight.ps1 -Mode benchmark; do not start when it fails.",
    ],
    check=[chk("Benchmark preflight passed immediately before the run.")],
    limits=["No credentials, account ids or raw authentication output are written to the repository; the status file "
            "records booleans only."],
    claims=[
        C("A separate, empty WSL distribution.", "Setup/README.md", "Subscription benchmark environment",
          "Use a separate, empty WSL distribution for unattended benchmark runs:"),
        C("Benchmark preflight.", "Claude/BOOTSTRAP.md", "Claude Stable Bootstrap",
          "5. Use `tools/preflight.ps1 -Mode benchmark` immediately before provider-backed benchmark runs."),
    ],
    related=["tool-eg-preflight", "procedure-preregister-comparisons"],
    covers=["procedure-isolated-benchmark-wsl"],
    tool=None,
)

card(
    id="tool-release-gate", type="tool",
    title="Earned Green release gate: the repo's own suites before a release",
    summary=("tools/release-gate.ps1 runs Earned Green's eval suites, JSON and PowerShell parse checks and doctor; full "
             "mode adds objective completeness, the fixture count and provider and isolation proofs, and it always "
             "writes a dated report."),
    strength="mechanism",
    detail="Run by promote-candidate.ps1 -Approve. Writes Evals/reports/<timestamp>-release-gate-<mode>.json. Not measured.",
    tier="reference", scope=INTERNAL,
    applies_when="preparing an Earned Green release or promotion",
    concerns=["research-governance"],
    phases=["verify", "research"],
    do=["powershell -File tools/release-gate.ps1 -Mode infrastructure|full [-OutputPath <report>]; exit 1 when any "
        "check fails."],
    check=[chk("The latest full-mode report shows passed true before promotion.")],
    limits=["Always writes a report and runs the repository's own test scripts; Windows PowerShell only."],
    claims=[
        C("The release gate runs at approval time.", "tools/promote-candidate.ps1", "",
          "# The authoritative eval gate (release-gate.ps1 -Mode full) is enforced at"),
    ],
    related=["tool-promote-and-rollback", "rule-research-promotion"],
    covers=["tool-ps1-release-gate"],
    tool=tool("powershell -File <earned-green>/tools/release-gate.ps1 [-Mode infrastructure|full] [-OutputPath F]",
              None, False, "windows"),
)

card(
    id="tool-promote-and-rollback", type="tool",
    title="Promote a research candidate into Stable, or roll a release back",
    summary=("tools/promote-candidate.ps1 validates a research candidate package and, only with -Approve and an "
             "approver, runs the full release gate and copies its files into Stable with rollback backups; "
             "tools/rollback-release.ps1 restores a promoted release the same way."),
    strength="mechanism",
    detail=("Owner-gated release operations. Without -Approve both only validate. Promotion rejects a candidate whose "
            "stable-manifest hash changed since creation or whose required evals are empty. Not measured."),
    tier="reference", scope=INTERNAL,
    applies_when="an owner-approved research candidate is ready to become Stable, or a promotion must be undone",
    concerns=["research-governance", "irreversible-action"],
    phases=["research"],
    do=[
        "Preview: powershell -File tools/promote-candidate.ps1 -Candidate <id> (validates only).",
        "Only on explicit owner approval: add -Approve -ApprovedBy <name>; roll back with tools/rollback-release.ps1 "
        "-Release <r> -Approve -ApprovedBy <name>.",
    ],
    check=[chk("A promotion record names the approver and the full release-gate report.")],
    limits=["With -Approve they overwrite or delete Stable files and write under Runtime/releases/; Windows PowerShell "
            "only."],
    claims=[
        C("Candidate evals are not sufficient on their own.", "tools/promote-candidate.ps1", "",
          "# are necessary but not sufficient; a candidate controls the numbers in its own"),
    ],
    related=["rule-research-promotion", "tool-release-gate"],
    covers=["tool-ps1-promote-candidate", "tool-ps1-rollback-release"],
    tool=tool("powershell -File <earned-green>/tools/promote-candidate.ps1 -Candidate ID [-Approve -ApprovedBy NAME]",
              None, False, "windows"),
)

card(
    id="tool-vault-hygiene", type="tool",
    title="Scan Earned Green's knowledge surfaces for rot",
    summary=("vault_hygiene scans Earned Green's own documents for broken references, stale dates, contradiction "
             "candidates and orphaned modules; the CLI writes a dated JSON and Markdown report, while run_scan() "
             "returns the same result without writing."),
    strength="mechanism",
    detail=("Its docstring calls it report-only and says it never edits anything, but the CLI always writes two report "
            "files into the repository (default research-outputs/hygiene). Contradictions are candidates for human "
            "review, not verdicts. Not measured."),
    tier="reference", scope=INTERNAL,
    applies_when="doing periodic maintenance of Earned Green's documents and catalogues",
    concerns=["research-governance"],
    phases=["research"],
    do=[f"python {EG}/awbp/vault_hygiene.py [--output-dir DIR] [--as-of YYYY-MM-DD] (or tools/vault-hygiene.ps1 with the "
        "same arguments); vault_hygiene.run_scan(today, max_age) returns the dict without writing."],
    check=[],
    limits=["The CLI writes report files into the repository on every run."],
    claims=[
        C("Contradictions are candidates for humans.", "awbp/vault_hygiene.py", "",
          "candidates for HUMAN review, not verdicts; no NLP is attempted."),
    ],
    related=["rule-research-promotion"],
    covers=["tool-vault-hygiene-cli", "tool-vault-hygiene-scan", "tool-ps1-vault-hygiene"],
    tool=tool(f"python {EG}/awbp/vault_hygiene.py [--output-dir DIR]", None, False),
)

card(
    id="tool-notes-bank", type="tool",
    title="Notes bank: prose lessons for models, measured at zero",
    summary=("notes_bank stores prose lessons routed to check authors, implementers or reviewers; show and route only "
             "read, capture drafts notes from a campaign's red-then-green iterations, and the mechanism measured zero "
             "because notes transferred style, not predicate strength."),
    strength="mechanism",
    detail=("Promoted in release 0.6.0 as process memory only (measured: style transfers, predicate strength does not); "
            "BENCHMARKS.md Null 3 and CAPABILITIES.md record it as measured zero and retired as prose. facts_store is "
            "the tool-consumed replacement."),
    tier="reference", scope=INTERNAL,
    applies_when="considering prose lessons as a way to carry knowledge between agent sessions",
    concerns=["process-overhead", "context-loss"],
    phases=["research"],
    do=[f"python {EG}/awbp/notes_bank.py show | route --audience check-author|implementer|reviewer|any [--tags a,b] "
        "(read-only); capture --campaign <c.json> --output <drafts.json> writes drafts."],
    check=[],
    limits=["Measured zero as a correctness mechanism; prefer facts consumed by tools."],
    claims=[
        C("Style transfers, predicate strength does not.", M, "notes",
          "notes bank with earned persistence (PROCESS memory only - measured: style transfers, predicate strength "
          "does not; its retirement rule fired live)"),
    ],
    related=["deadend-notes-transfer-style-only", "tool-facts-store"],
    covers=["tool-notes-bank-read", "tool-notes-bank-capture"],
    tool=tool(f"python {EG}/awbp/notes_bank.py show|route|capture ...", None, False),
)

card(
    id="tool-claims-ledger", type="tool",
    title="Check which Earned Green rules have research backing",
    summary=("claims_ledger validates Earned Green's claims-to-rules traceability map: unknown claims, missing "
             "artifacts, expired rechecks and rules with no supporting claim."),
    strength="mechanism",
    detail=("Research infrastructure; CAPABILITIES.md: nothing calls it. The default map falls back to the Research "
            "copy because the awbp-local map does not exist. Not measured."),
    tier="reference", scope=INTERNAL,
    applies_when="auditing which Earned Green rules are backed by research claims",
    concerns=["research-governance"],
    phases=["research"],
    do=[f"python {EG}/awbp/claims_ledger.py [--as-of YYYY-MM-DD] [--output F]; reads only unless --output is given."],
    check=[],
    limits=["Traceability bookkeeping; it does not check that a claim is true."],
    claims=[
        C("Nothing calls it.", "CAPABILITIES.md", "E. Infrastructure, not a correctness mechanism",
          "| `claims_ledger` | **nothing calls it** | research traceability |"),
    ],
    related=["rule-research-promotion"],
    covers=["tool-claims-ledger"],
    tool=tool(f"python {EG}/awbp/claims_ledger.py [--map F] [--as-of D] [--output F]"),
)

card(
    id="tool-process-metrics", type="tool",
    title="Compute process metrics for benchmark ablation runs",
    summary=("process_metrics computes, per benchmark run, how completely the agent enumerated and edited downstream "
             "consumers, the self-attestation gap (consumers marked verified while the semantic grade says otherwise) "
             "and token cost."),
    strength="mechanism",
    detail="Campaign instrumentation; CAPABILITIES.md: nothing calls it. Not measured itself.",
    tier="reference", scope=INTERNAL,
    applies_when="analysing Earned Green benchmark runs",
    concerns=["evaluation-validity"],
    phases=["research"],
    do=[f"python {EG}/awbp/process_metrics.py --run-dir <dir> [--run-dir <dir>]... --fixture <fixture-dir> [--grade "
        "<grade.json>]... [--output F | --combined F]"],
    check=[],
    limits=["Needs Earned Green run records and a fixture contract with process ground truth; writes only with "
            "--output or --combined."],
    claims=[
        C("Nothing calls it.", "CAPABILITIES.md", "E. Infrastructure, not a correctness mechanism",
          "| `process_metrics` | **nothing calls it** | campaign instrumentation |"),
    ],
    related=["procedure-measure-silent-defect-rate"],
    covers=["tool-process-metrics"],
    tool=tool(f"python {EG}/awbp/process_metrics.py --run-dir DIR --fixture DIR [--output F]"),
)

card(
    id="tool-fixture-admission", type="tool",
    title="Admit a benchmark fixture only after its grader is proven valid",
    summary=("fixture_admission is a fail-closed validity gate for a new Earned Green benchmark fixture: it runs the "
             "public test and the hidden grader over reference, hostile and adversary overlays, and exits 0 only on a "
             "PASS verdict."),
    strength="mechanism",
    detail=("Created after a campaign spent 6 paid calls on a fixture with ambiguous task text and a grader that "
            "collapsed on the first exception. BENCHMARKS.md notes the same layer was reached independently by "
            "CodeScaleBench. CAPABILITIES.md: nothing calls it."),
    tier="reference", scope=INTERNAL,
    applies_when="a new benchmark fixture is about to be used in a paid Earned Green campaign",
    concerns=["evaluation-validity", "broken-instrument"],
    phases=["research", "verify"],
    do=[f"python {EG}/awbp/fixture_admission.py --fixture <dir> [--output F]; exit 0 only on PASS."],
    check=[chk("An admission record with verdict PASS exists for the fixture before any paid call.")],
    limits=["Runs the fixture's test and grader commands and always writes an admission record (default under "
            "evidence/)."],
    claims=[
        C("Fixture admission is the benchmark-side calibration gate.", "BENCHMARKS.md",
          "External corroboration — CodeScaleBench (2026-07-30)",
          "`calibration_gate` arrived at by another team, which is worth recording."),
        C("Nothing calls it.", "CAPABILITIES.md", "E. Infrastructure, not a correctness mechanism",
          "| `fixture_admission` | **nothing calls it** | benchmark fixture validity |"),
    ],
    related=["tool-calibration-gate", "procedure-preregister-comparisons"],
    covers=["tool-fixture-admission"],
    tool=tool(f"python {EG}/awbp/fixture_admission.py --fixture DIR [--output F]", None, False),
)


# ─────────────────────────────────────────────────────────── writer
def build_card(spec: dict) -> dict:
    claims = []
    for c in spec["claims"]:
        section = knowledge.located_section(REPO, c["path"], c["locator"])
        if c["quote"] not in section:
            raise SystemExit(f"{spec['id']}: quote not found at {c['path']} > {c['locator']!r}: {c['quote'][:80]!r}")
        claims.append({"text": c["text"],
                       "source": {"path": c["path"], "locator": c["locator"], "quote": c["quote"]},
                       "section_hash": knowledge.section_hash(section)})
    card_ = {
        "id": spec["id"], "type": spec["type"], "title": spec["title"], "summary": spec["summary"],
        "status": "current", "evidence": {"strength": spec["strength"], "detail": spec["detail"]},
        "tier": spec["tier"], "scope": spec["scope"], "applies_when": spec["applies_when"],
        "concerns": spec["concerns"], "phases": spec["phases"], "do": spec["do"], "check": spec.get("check", []),
        "limits": spec.get("limits", []), "claims": claims, "related": spec.get("related", []),
        "superseded_by": None, "covers": spec.get("covers", []), "tool": spec.get("tool"),
    }
    return card_


def main() -> int:
    out = REPO / "Knowledge" / "data" / "cards"
    ids = [c["id"] for c in CARDS]
    assert len(ids) == len(set(ids)), "duplicate card id"
    for spec in CARDS:
        assert spec["id"].startswith(("tool-", "procedure-")), spec["id"]
        data = build_card(spec)
        (out / f"{spec['id']}.json").write_text(knowledge.fmt_card(data), encoding="utf-8", newline="\n")
    print(f"wrote {len(CARDS)} cards")
    write_accounting()
    return 0


EXCLUDED = {
    "tool-diff-oracle-cli": "Broken capability: the diff_oracle.py command line needs awbp/diff_oracle_driver.mjs, "
                            "which does not exist, so it cannot run; its derive()/evaluate() library functions are "
                            "carded through oracle_cli (tool-oracle-cli-derive). Already recorded as "
                            "issue-diff-oracle-cli-driver.",
    "mechanism-red-on-hollow-from-scratch": "Candidate-only: release_0_6_3_delta lists oracle_bootstrap and its "
                                            "red-on-hollow admission route as NOT PROMOTED; already recorded as "
                                            "issue-red-on-hollow-status.",
    "procedure-reviewer-probe": "The reviewer_probe tool exists only inside a Research candidate package "
                                "(Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2), not in awbp/; "
                                "no runnable Stable tool to card (evidence label in the inventory: untested).",
}


def write_accounting() -> None:
    art = Path(__file__).resolve().parent
    scope = []
    g4 = json.loads((art / "inventory-G4.json").read_text(encoding="utf-8"))
    scope += [c["id"] for c in g4["capabilities"]]
    g2 = json.loads((art / "inventory-G2.json").read_text(encoding="utf-8"))
    scope += [i["id"] for i in g2["items"] if i["type"] == "mechanism"]
    for g in ("G1", "G3"):
        inv = json.loads((art / f"inventory-{g}.json").read_text(encoding="utf-8"))
        scope += [i["id"] for i in inv["items"] if i["type"] == "procedure"]
    owner = {}
    for spec in CARDS:
        for x in spec.get("covers", []):
            if x in scope:
                if x in owner:
                    raise SystemExit(f"{x} is covered by both {owner[x]} and {spec['id']}; pick one")
                owner[x] = spec["id"]
    mapping = {}
    for x in scope:
        if x in EXCLUDED:
            mapping[x] = "excluded"
        elif x in owner:
            mapping[x] = owner[x]
        else:
            raise SystemExit(f"{x} is neither carded nor excluded")
    (art / "batch-C-accounting.json").write_text(json.dumps(
        {"batch": "C", "scope": "inventory-G4 capabilities, inventory-G2 mechanisms, inventory-G1/G3 procedures",
         "items": len(scope), "carded": sum(v != "excluded" for v in mapping.values()),
         "excluded": sum(v == "excluded" for v in mapping.values()), "cards": len(CARDS),
         "mapping": mapping}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (art / "batch-C-exclusions.json").write_text(json.dumps(
        {"exclusions": [{"inventory_id": k, "reason": v} for k, v in EXCLUDED.items()]},
        indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"accounting: {len(scope)} items, {len(EXCLUDED)} excluded")


if __name__ == "__main__":
    raise SystemExit(main())
