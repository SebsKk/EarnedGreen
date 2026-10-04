# Code review, security and test quality: step plan

Now: owner go needed: commit and push the build, then approve Stable 0.7.4 (Research/candidate-packages/2026-10-04-stable-0-7-4, 13 of 13 blocking checks, dry run exit 3); then the cards, then the deliverables

Owner ask, 2026-10-03: Hermes ships with few developers into an environment where one mistake costs a lot. Agents must review code before it is pushed and merged, write tests first, avoid hard-coding, generalize across our use cases, and keep the code secure. Earned Green must hold precise, sourced, durable practice for this, and push agents to follow it. Outputs: cards and enforcement in Earned Green, plus one document in the owner's own voice (plain words, no dashes, no AI phrasing).

Decisions:
- D1. Research uses Earned Green's own way: sources into the registry, claims with quotes, a candidate package, independent re-audit, owner approval. Research output has no authority until promoted.
- D2. Prefer enforcement over prose. The repo measured prose instructions as inert and mechanical checks as the part that works, so every practice is judged first on whether a gate, hook, CI check or test can carry it.
- D3. No measurement campaigns; at most small checks, on the subscription, with the decision rule written first.
- D5. Owner, 2026-10-04: setting up a repository with Earned Green is one connected capability, reachable from the AI Space as well as the clone. One Python setup planner (pointer block, hooks, settings, pre-push hook, CI and test templates fitted to the repo) is the single source; tools/init.ps1 and a hosted read only tool (working name eg_repo_setup) both use it. The hosted tool returns the plan (files, content, hashes, conflicts); the agent writes it locally, never the remote server; existing different settings are never overwritten. The AI Space gateway side is the other session's: a hand-off note, not an edit.
- D6. Owner, 2026-10-04: hooks never permanently block developers and stay as quiet as possible. A human can always push (skip logged with a reason); agents get a hard deny only for clear harm (a secret in the change, force push or deletion of the default branch, editing existing tests inside an active awbp task); borderline actions ask the human in one click; the Stop hook is a one time nudge on fast checks only when code changed; hooks fail open on their own errors except the secret scan; every block, ask and skip is counted for the keep review.
- D4. Durable means: practices tied to stable sources (standards, Anthropic docs, peer reviewed results, our own incidents), each card with retire_when, so the keep review can prune it later.

Owner decisions on the synthesis, 2026-10-04:
- O1 GitHub Team: no for now (the owner will raise it with the team). Until then nothing server side blocks a merge, so local hooks and CI that reports red carry the load.
- O2 free scanners for now.
- O3 no AI review in CI for now.
- O4 hooks on by default for repositories set up with Earned Green (init).
- O5 a missing review record is a warning only.
- O6 no automatic relaxation of blocking checks; only by owner ruling.
- O7 every new card carries retire_when as a condition to meet, not a date: for example a model shown to do the workflow unaided, newer research or a better approach superseding it, or a tool enforcing it.
- O8 a small budget for GitHub Actions minutes.
- O9 the adversary run on high risk paths only warns.
Deliverables at the end: an explanation of the research and how it applies to the AI Space and the Earned Green repo, and a 7 to 8 slide HTML file for the team (including the GitHub Team recommendation and what it entails).

Statuses: todo, doing, done (with evidence), blocked (with who unblocks).

| Step | What | Done when | Status |
|---|---|---|---|
| P0 | Baseline: what Earned Green holds today on review, security, tests first, hard-coding, generalization | gap list in artifacts/baseline.md | done (in the lead's answer, 2026-10-03) |
| P1 | Research sweep: A agent code review, B tests first and test strength, C application security for our stack, D hard-coding and generalization, E enforcement in CI and GitHub | one sourced findings file per area in artifacts/research/ | done: A to E written (A 15, B 11, C about 40, D 13, E 17 practices); summary-only numbers marked for recheck |
| P2 | Synthesis: per gap, the practice, its source and strength, and how it is enforced | artifacts/synthesis.md, checked by a fresh reader | done: source check 139 claims (129 confirmed, 7 corrected, 3 not found); five reviews, 2 high in review 1 and none after, every medium fixed; frozen 2026-10-03 |
| P3 | Stable candidate A: the checked sources page (Setup/review-and-security-sources.md) and release notes holding the facts cards will quote | blocking evals pass, owner approves | todo |
| P4 | Build: gate checks, hooks, CI workflow template and per repo test templates, in parallel with P3; then the cards on the promoted sources | knowledge check 0, run_all green, bugs put back caught, re-audits closed | todo |
| P4b | Repo setup as one capability (D5): awbp/repo_setup.py planner, init.ps1 using it (Stable draft), hosted tool eg_repo_setup with tests and the hosted regression, hand-off note for the AI Space session | same plan from init and the tool on fixture repos; hosted baseline compared | done 2026-10-04 (artifacts/build-P4b.md): same plan on 3 fixtures via init, stdio and hosted; init draft keeps the hooks draft behaviour on 22 fixtures; 17 of 17 bugs put back caught; hosted differences only the new tool and earlier card changes. Promotion needs 8 init claims re-quoted (build-P4b.md, Left 1) |
| P5 | Stable candidate B: Core and policy changes (retire_when required for new cards if the owner agrees) | blocking evals pass, owner approves | todo |
| P6 | The owner's document in the owner's voice | owner reads and accepts | todo |

Change log:
- 2026-10-04: built and tested (uncommitted): awbp/secret_scan.py and secret-patterns.json (G1, G17; 154 checks), awbp/test_integrity.py (G2; ordinary test edits warn per D6; 62), awbp/red_on_base.py (G5; 47), awbp/ci_templates.py and awbp/templates/ (T1, T2, T3, T4, T18; 226), awbp/repo_setup.py and the hosted eg_repo_setup tool (P4b, D5; 102), O7 retire_when required for new cards (knowledge.py, AUTHORING.md), split carries retire_when; hooks, init, evals and the sources page as Stable drafts, packaged as candidate 0.7.4. run_all on the live tree: 6,063 checks, 0 failed; only untracked files and a stray PowerShell cache folder (cause fixed in test_secret_scan) were red. Read only route scan: VextrumBackend 18 of 409 routes without an auth dependency, AI backend 15 of 41 (mostly token checks in the endpoint), facts not verdicts. Team deck drafted in deliverables/.
- 2026-10-04: P4b built. Setup actions are create, update (Earned Green's own block, hook file or pre-push hook refreshed), same and conflict; init now also writes the CI templates by default (-NoCI).
- 2026-10-04: O7 needs no Stable change (knowledge.py and AUTHORING.md are not Stable): built, test_keep_review 39/0. Candidates A and B merge into one Stable 0.7.4 candidate (sources page, release notes, hooks, init through repo_setup, secret hygiene eval draft) after P4b lands; the cards follow its promotion.
- 2026-10-04: integration note (D6): test_integrity ships a quiet profile for pre-push and CI (fail on deleted tests, .only, new skip markers, fewer assertions, count drop; warn on ordinary test edits and helpers); the strict profile applies inside an awbp task.
- 2026-10-03: review 1 found cards cannot quote research files, so a Stable candidate with a checked sources page now comes before the cards (P3), and the build order changed.
