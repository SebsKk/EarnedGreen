# Proposed changes: 2026-09-28-stable-0-7-0 (release 0.7.0)

> **Nothing here has been applied.** No live file was edited. Promotion is the owner's step:
> `tools/promote-candidate.ps1 -Candidate 2026-09-28-stable-0-7-0 -Approve -ApprovedBy <owner>`.

Owner decisions of 2026-09-28 (#7, #16, #18, #35, #36, #40, #43), six clarifications from the
manifest-wins sweep, three owner-ruled clarifications of Core files (g check kinds, h one verdict token,
i design references per #17), delta item (8), which records the same day's owner decisions that
changed awbp code rather than Stable files, and delta item (9), which records the organisation-readiness
changes to code and documents (runnable commands, one exit-code table, the stricter gate, fail-closed
hooks, one test runner and the rest, each with its regression test). No new Stable mechanism, no router
logic change, no new correctness measurement.

## Files (13)

| Target | Change | Decision |
|---|---|---|
| `Core/runtime.md` | Startup rewritten as the only statement of the startup steps; preflight vs doctor reconciled. Rule 10 defines when an expected-output update is not weakening, and writes NOT_APPLICABLE. Completion: repo-scoped objective ledger plus per-task requirement ledger. | #7, #40, #16, (h) |
| `AGENTS.md` | Two pointer lines (startup, completion) plus the tools/init.ps1 managed block exactly as init.ps1 writes it. | #7, #16 |
| `CLAUDE.md` | `@AGENTS.md` on its own line and one line importing `@Claude/BOOTSTRAP.md`. | #7 |
| `Claude/BOOTSTRAP.md`, `Codex/BOOTSTRAP.md` | Two lines each: continue with Core Startup; the platform note. | #7 |
| `Core/knowledge-modules/objective-integrity.md` | "Two scopes" paragraph. | #16 |
| `Core/knowledge-modules/verification-loop.md` | "Scope of the claim" paragraph (0.6.0 retraction, 0.6.2 exception); the differential check points to rule 10; e2e and derived bullets after finding, so the list matches the seven kinds run_suite runs. | #36, #40, (g) |
| `Core/knowledge-modules/verification-evidence.md` | One sentence after the verdict line: in a ledger file the verdict is the status value `not_applicable` and needs a reason (`notes` for tools/objective-check.ps1, `reason` for the pre-submit gate). | (h) |
| `Core/policies/workstream-logging.md` | Design references leave the artifacts line; they are linked from the log where they inform a decision, and still belong with their consumer. LF kept. | #17, (i) |
| `Core/knowledge-modules/loop-control.md` | Closing paragraph: controls bound cost, risk and authority, not correctness. | #36 |
| `Runtime/adaptive-modes.json` | `status` candidate -> stable, new `stable_scope`. Nothing else. | #18 |
| `Router/catalog/adaptive-modules.json` | Same. | #18 |
| `Runtime/stable/manifest.json` | release 0.7.0, promoted_at/by, new `release_0_7_0_delta` (items 1 to 9 and clarifications a to i). No older delta or the notes changed. | all |

## How the payload is built

`promotion/build_payload.py` reads the live files and applies anchored edits (each anchor must match
exactly once or the build stops), keeping UTF-8 without BOM and each file's own line endings. The delta text is
`promotion/release_0_7_0_delta.txt`. `promotion/build_manifest.py` computes before/after hashes.

## Startup, before and after

Before: four places, three versions. AGENTS.md: manifest, Core, precedence, route, objective IDs, doctor
and objective check. Bootstraps: Core (do not re-read the manifest), precedence, preflight, task
fingerprint, preflight -Mode benchmark, doctor on failure, platform note. Core: doctor, objective check,
router.

After: Core/runtime.md > Startup, six steps: load the chain once; preflight (it runs doctor and the
objective check); doctor only to diagnose; route to a Context Pack (the fingerprint is its field);
preflight -Mode benchmark before provider runs; then the repository's own way. Every one of the 20
older instructions is still present exactly once (EV-STARTUP-SINGLE-SOURCE).

## Follow-ups outside Stable (not in this payload)

* `tools/init.ps1`: its in-source managed block still names the load chain in prose. Changing the
  template to a pointer would let a later release shrink AGENTS.md further.
* `awbp/knowledge.py` `CANDIDATE_ONLY_SOURCES` still lists both adaptive files; after promotion it
  forces cards citing them to status candidate. `awbp/adaptive_router.py` still labels its output
  `candidate-not-authoritative`.
* Knowledge cards citing changed sections go stale at promotion (evidence/knowledge-stale-cards.json);
  re-read, ack, then `python -B awbp/knowledge.py build` (the index records the release).
* BENCHMARKS.md release history and README name the previous release.
* `Setup/quickstart.md` wrote NOT APPLICABLE in the snapshot this candidate was verified on; after
  promotion it should follow rule 10's NOT_APPLICABLE (it is documentation, outside this payload).
* Delta items (8) and (9) record code and document changes that are already in the repository; nothing
  in this payload changes code.
