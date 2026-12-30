# E. Enforcing review, security and test quality mechanically

Research area E for the plan in workstreams/2026-10-03-review-and-security/PLAN.md. Written 2026-10-03. Research output, no authority until promoted (D1). Web content was read as data. Quotes are at most one per source and under 15 words.

## 1. The finding that changes everything else

A read only probe on 2026-10-03 (gh api, no settings touched) showed:

* the company's GitHub organization is on the GitHub **Free** plan (plan name "free", 0 seats).
* For FabrikamAirflow, FabrikamPortal, GlobexFrontend, GlobexBackend and EarnedGreen (all private), both the branch protection API and the rulesets API answer HTTP 403 "Upgrade to GitHub Pro or make this repository public to enable this feature".
* GitHub pricing confirms the Free plan has no protected branches, repository rules, required reviewers or code owners for private repositories. Team starts at 4 USD per user per month (github.com/pricing, read 2026-10-03).

So today **nothing on the server side can stop a merge into master**: not a failing test, not a missing review, not a leaked secret, not a force push. Every check the company has today is either local (bypassable) or advisory. Any required check, required review or CODEOWNERS rule in this file is unreachable until the owner moves the organization to Team (or higher). This is an owner and billing decision, not an Earned Green change.

One line outside the AI scope, for Alex: the same probe showed the organization does not require two factor authentication.

## 2. Where Earned Green stands today

| Area | What Earned Green holds | Status |
|---|---|---|
| Local completion gate | awbp/pre_submit_gate.py re-runs recorded commands and the frozen suite and fails closed. Finding ids include ledger-schema, task-sha256, verification-runs, check-suite-integrity, protected-files, evidence-capabilities, independent-verification, verifier-findings, calibration, coverage-manifest, necessity, change-empty, secret-in-change (9 patterns: anthropic, openai x2, json oauth, aws key id, github x2, slack, private key block), secret-allowlist, new-test-green-on-old-code, new-test-could-not-run, requirement-proof-weak, gate-tooling, evidence-json | Covered, but only when an agent runs the harness. Nothing forces the gate to run. |
| Lint, type check, tests | The gate re-runs whatever commands the agent recorded as evidence. It has no built in lint or type check step and does not discover the repository's own test command | Partly |
| Claude Code hooks | Claude/hooks: two PreToolUse hooks, protect-files.ps1 (secrets, .git, Evals hidden, Stable governance) and block-dangerous-command.ps1 (force push, reset hard, clean, recursive delete, disk format). Fail closed launchers. Template Claude/templates/settings.json with Read denies for .env, secrets, pem, key | Covered for file and command safety. **No Stop hook ships**, so no hook blocks "done" on failing checks |
| Hook install | tools/init.ps1 -InstallHooks, opt in, default off, refuses to overwrite a different settings file | Partly: opt in means most repositories run without it |
| Git hooks | None. No pre-commit or pre-push installer (awbp/safe_git.py neutralizes hooks when reading untrusted repos, which is the opposite job) | Missing |
| CI | .github/workflows/earned-green-bundle.yml runs on push to main only: knowledge check, bundle build and verify, publish. Not on pull_request, no tests of the harness itself, no merge_group, no secret scan | Partly, and for Earned Green itself only |
| Reusable CI for product repos | None | Missing |
| Branch protection, rulesets, CODEOWNERS | Card rule-enforce-hard-boundaries-mechanically names branch protection in its situations; nothing configures or audits it | Missing (and blocked by the Free plan) |
| SAST, dependency review | None | Missing |
| AI review policy | Card deadend-model-review-not-certifying: model review is reviewed-unverified, never coverage | Covered as principle; no CI template |
| Keeping checks useful | procedure-keep-review; memory rule "guards must be seen firing" | Partly: no per check false positive or flake measurement |

Drift found while reading: Claude/OPERATING_CONTRACT.md (Hooks section) says protect-files.ps1 also blocks test files (*.test.*, *.spec.*, __tests__/) and block-dangerous-command.ps1 also catches curl piped to bash and drop table. The shipped hooks contain none of those patterns. Either the contract text or the hooks should change; today the prose promises a guard that does not exist.

## 3. Practices

Columns: what to do; source; measured or opinion; durability (High: platform feature or standard; Medium: vendor product that may change shape; Low: tied to a model, price or preview); cost; mechanism.

### 3.1 Server side merge gates (owner and admin action, needs Team plan)

**P1. Protect every default branch with one organization ruleset.**
* Do: one org level ruleset targeting the default branch of every repository: require a pull request, block force pushes, block deletion, empty bypass list (or only the owner, logged).
* Source: GitHub docs, About rulesets, docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets (read 2026-10-03). Rulesets layer, and "the most restrictive version of the rule applies". Org wide rulesets and rulesets on private repositories need Team or Enterprise.
* Evidence: documentation (mechanism, not a measurement). OpenSSF Scorecard Branch-Protection tiers put force push and deletion protection at tier 1 (github.com/ossf/scorecard/blob/main/docs/checks.md, read 2026-10-03).
* Durability: High. Cost: Team plan, 4 USD per user per month. Mechanism: Settings, Rules, Rulesets at the organization.

**P2. Require one human approval, dismiss stale approvals, and require approval of the most recent push.**
* Do: required approvals 1, dismiss stale approvals on new commits, require approval from someone other than the last pusher.
* Source: GitHub docs, Available rules for rulesets, docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/available-rules-for-rulesets (read 2026-10-03). Scorecard tier 2 asks for 1 reviewer and last push approval; tier 4 asks for 2 reviewers and code owner review.
* Why it matters for agents: "most recent push" approval means an agent cannot push new code after a human approved and still merge. AI reviewers do not satisfy it: Copilot code review always leaves a Comment review, which does not count toward required approvals (GitHub Copilot docs, docs.github.com/en/copilot/how-tos/use-copilot-agents/request-a-code-review/use-code-review, via search 2026-10-03). Claude Code Review completes neutral (see P10).
* Evidence: opinion and standard. SLSA v1.2 Source Level 4 asks for two party review by trusted persons (slsa.dev/spec/v1.2/source-requirements, approved spec, read 2026-10-03). Bacchelli and Bird (Microsoft, ICSE 2013) found only about 14% of review comments are about defects, so human review buys knowledge and accountability more than bug catching (measured; figure from search summary, paper not re-read).
* Durability: High. Cost: reviewer time; with few developers, 1 approval, not 2. Mechanism: ruleset pull request rule.

**P3. Put one aggregated required status check on every repository.**
* Do: require a single check, for example eg-required, produced by a job that depends on tests, type check, lint and scans and always reports. Set the expected source to GitHub Actions. Require branches to be up to date (strict) instead of a merge queue.
* Source: GitHub docs, Troubleshooting required status checks, docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks (read 2026-10-03). Skipped or path filtered workflows leave checks pending: "Associated checks stay in a 'Pending' state and block merging". Jobs skipped by a condition report success, so a required job must not be skippable. Check names must be unique; a mismatched source app fails.
* Evidence: documentation. Scorecard tier 3 asks for at least one required status check.
* Durability: High. Cost: Actions minutes. Mechanism: a final job with needs on all others and if: always(), which fails when any need failed or was cancelled; no path filters on that workflow.

**P4. Use CODEOWNERS only for paths where a wrong change is expensive.**
* Do: CODEOWNERS in .github/, owning .github/ (workflows, CODEOWNERS itself), migrations, auth, infrastructure, secrets handling and billing code; turn on "require review from code owners".
* Source: GitHub docs, About code owners, docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/about-code-owners (read 2026-10-03): "the last matching pattern takes the most precedence". Owners need write access; invalid lines are skipped and shown as errors. Code owners on private repos need Team.
* Evidence: documentation. Durability: High. Cost: low. Mechanism: CODEOWNERS file plus ruleset option.

**P5. Merge queue: do not adopt now.**
* Do: skip. With few developers, "require up to date before merge" gives the same safety.
* Source: GitHub docs, Managing a merge queue, docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/configuring-pull-request-merges/managing-a-merge-queue (read 2026-10-03): queue keeps the branch "never broken by incompatible changes"; required checks must also trigger on merge_group. Several sources (GitHub docs page on merging with a queue, community discussions, via search 2026-10-03) say merge queues on private repositories need Enterprise Cloud.
* Evidence: documentation. Durability: High. Cost: Enterprise Cloud. Mechanism: n/a. If adopted later, every required workflow needs on: merge_group.

### 3.2 Security checks

**P6. Block secrets at push time, and also in CI.**
* Do: if the owner buys GitHub Secret Protection, turn on push protection for all repositories with delegated bypass. Without it, run a free secret scanner (gitleaks is the common choice; not fetched this session) in the required CI job and in a pre-push hook, plus Earned Green's secret-in-change scan.
* Source: GitHub docs, About push protection, docs.github.com/en/code-security/secret-scanning/introduction/about-push-protection (read 2026-10-03): blocks command line pushes, web commits, uploads and API writes; bypass needs a reason, and "false positive" or "used in tests" close the alert. Repository push protection on private repos needs Secret Protection: 19 USD per active committer per month (GitHub changelog 2025-03-04 and 2025-04-01, available to Team plans).
* Evidence: documentation. No published false positive rate found.
* Durability: High for the mechanism, Low for prices. Cost: 19 USD per committer per month, or free scanner. Mechanism: Settings, Code security; or a CI step.

**P7. SAST on the diff, blocking only on high severity.**
* Do: run one SAST tool on pull requests and block only on new high or critical findings. On private repos without GitHub Code Security, use Semgrep Community Edition with diff aware scanning (baseline against master). With Code Security, use CodeQL default setup plus the ruleset rule "require code scanning results" at High or higher.
* Sources: GitHub docs, Set code scanning merge protection, docs.github.com/en/code-security/code-scanning/managing-your-code-scanning-configuration/set-code-scanning-merge-protection (read 2026-10-03): thresholds None, Critical, High or higher, Medium or higher, All; works with CodeQL and third party tools. Semgrep docs, docs.semgrep.dev/deployment/customize-ci-jobs (read 2026-10-03): "Diff-aware scans only consider changes within modified files." Code Security costs 30 USD per active committer per month (GitHub changelog 2025-03-04).
* Evidence, measured: Facebook Infer at diff time had about a 70% fix rate versus about 0% for the same analysis run offline in batch (Distefano et al., "Scaling Static Analyses at Facebook", CACM August 2019; figure via search summary, not re-read). Google Tricorder kept the effective false positive rate just under 5% and set a bar of under 10% (Sadowski et al., "Lessons from Building Static Analysis Tools at Google", CACM April 2018; via search summary, the page returned 403).
* Durability: High (diff time, low false positive is a 7 year old, repeated result). Cost: free (Semgrep CE) or 30 USD per committer. Mechanism: CI job feeding eg-required, or code scanning ruleset.

**P8. Dependency review on pull requests.**
* Do: fail a PR that adds a dependency with a known high or critical vulnerability. With Code Security: actions/dependency-review-action with fail-on-severity: high. Without: pip-audit and npm audit (or osv-scanner) in the required job, scoped to changed lockfiles. Add Dependabot or Renovate for updates.
* Source: GitHub docs, About dependency review, docs.github.com/en/code-security/supply-chain-security/understanding-your-software-supply-chain/about-dependency-review (read 2026-10-03): by default the action "will fail if it discovers any vulnerable packages". Private repos need Code Security or Advanced Security. Scorecard Dependency-Update-Tool and Pinned-Dependencies checks.
* Evidence: documentation. Durability: High. Cost: free tools or Code Security. Mechanism: CI step.

**P9. Harden the workflows themselves.**
* Do: permissions: contents: read at the top of every workflow, raise per job only when needed; no pull_request_target that checks out PR code; pin third party actions to a commit SHA; set timeout-minutes; concurrency group per ref with cancel-in-progress.
* Source: OpenSSF Scorecard checks Dangerous-Workflow, Token-Permissions, Pinned-Dependencies (github.com/ossf/scorecard/blob/main/docs/checks.md, read 2026-10-03).
* Evidence: standard, opinion. Internal: the FabrikamAirflow AI review ran six times on one commit (66996141, 2026-10-01) because it had no concurrency group (from workstreams/ai-cost-tracking/ci-review/REVIEW-GATE-INVESTIGATION.md, agent written, spot checked).
* Durability: High. Cost: free. Mechanism: workflow YAML, checkable by Scorecard or a small linter.

### 3.3 AI review in CI

**P10. AI review is advisory, never a required check.**
* Do: if used, AI review posts comments and its check never decides merge. Gate merges only on deterministic checks and the human approval.
* Sources:
  * Claude Code Review docs, code.claude.com/docs/en/code-review (read 2026-10-03): "The check run always completes with a neutral conclusion" so it never blocks merging; runs are best effort; research preview for Team and Enterprise; average 15 to 25 USD per review; about 20 minutes; monthly spend cap in admin settings; REVIEW.md tunes severity, nit caps, skip rules. It does expose a machine readable severity count that a team may choose to gate on; this research advises against that until its false positive rate is measured on company PRs.
  * anthropics/claude-code-security-review README (github.com/anthropics/claude-code-security-review, read 2026-10-03): "not hardened against prompt injection attacks"; use on trusted PRs only. It ships no accuracy or false positive numbers.
  * Anthropic, "How Anthropic secures its AI native software development lifecycle", claude.com/blog, 2026-07-21: layered agentic review, SAST, risk weighted human sampling, secret and dependency scanning, least privilege agent identities; "focus shifts from reviewing code to monitoring loops". Reported numbers: substantive review comments on 54% of PRs (from 16%); about one third of past incident bugs would now be caught. Vendor self report.
  * Internal incident: FabrikamAirflow "AI Code Review" used one model call with the model's own passed flag as the deploy gate; same commit gave 5 fails and 1 pass on 2026-10-01 (memory record ci-ai-review-gate-deferred, investigation doc above). Earned Green card deadend-model-review-not-certifying already says a model approval is reviewed-unverified.
* Evidence, measured (external, industrial): Cihan et al., "Automated Code Review In Practice", arXiv 2412.18531 (Dec 2024): 73.8% of LLM review comments resolved across 4,335 PRs, but PR closure time rose from 5 h 52 min to 8 h 20 min. ByteDance BitsAI-CR, arXiv 2501.15134 (Jan 2025): 75.0% precision after a rule plus filter pipeline, 26.7% "outdated rate" (lines changed after a comment) for Go. Google, "Resolving code review comments with ML" (research.google blog, May 2023): end to end only 7.5% of reviewer comments were addressed with an ML edit, though offline the model addressed 52%. All via search summaries, not re-read.
* Reading: precision of 75% means one in four comments is noise, far above Tricorder's 10% bar for a blocking check. Fine as advice, wrong as a gate.
* Durability: Medium (products change shape fast); the advisory principle is High. Cost: see P11.

**P11. If an AI reviewer runs in CI, bound it.**
* Do: run only on pull_request from same repository branches, opened or ready_for_review (not every push); concurrency group per PR with cancel-in-progress; timeout-minutes; --max-turns in claude_args; pin --model; least permissions (contents read, pull-requests write only if commenting); a monthly spend cap; log per run cost; never feed it secrets beyond the API key.
* Source: Claude Code GitHub Actions docs, code.claude.com/docs/en/github-actions (read 2026-10-03): cost advice lists --max-turns, workflow timeouts and concurrency controls; the action refuses bot actors unless allowed_bots lists them, and needs write access from the triggering user. The quick setup review workflow posts inline comments and skips drafts.
* Evidence: documentation and the internal incident. Durability: Medium. Cost: tokens per PR; the owner already rejected an 80 USD per month multi reviewer design and has an open budget rule (no paid calls without an approved budget).
* Mechanism: workflow YAML. Measure usefulness as the share of AI comments that lead to a code change on the flagged lines (BitsAI-CR's outdated rate, or Code Review's auto resolved count), and drop the reviewer if that share stays low.

### 3.4 Local enforcement that agents cannot talk their way past

**P12. Add a Stop hook that runs the fast checks and blocks "done".**
* Do: ship a Stop hook template that runs the repository's fast check command (tests that finish in under about 2 minutes, type check, lint) and, when an Earned Green task is active, the pre-submit gate; exit 2 with the failure on stderr; exit 0 when stop_hook_active is true to avoid loops.
* Sources: Claude Code hooks reference, code.claude.com/docs/en/hooks (read 2026-10-03): Stop, SubagentStop and TaskCompleted can block; "exit 2 blocks whether or not you print JSON". Hooks guide, code.claude.com/docs/en/hooks-guide (read 2026-10-03): Claude Code overrides a Stop hook after 8 blocks in a row without progress (raise with CLAUDE_CODE_STOP_HOOK_BLOCK_CAP); check stop_hook_active. PreToolUse deny "blocks the tool even in `bypassPermissions` mode".
* Org level: managed settings with allowManagedHooksOnly and disableAllHooks only in managed settings let an admin make hooks that user or project settings cannot turn off (hooks reference).
* Evidence: documentation; Earned Green's own measurement that prose is inert and mechanical checks work (PLAN.md D2).
* Durability: High while Claude Code hooks exist; the event names have been stable. Cost: wall time per stop. Mechanism: Claude/templates/settings.json "Stop" entry plus a hook script in Claude/hooks, with tests that put the bug back.

**P13. Add a pre-push git hook, but treat it as a speed bump.**
* Do: an installer that sets core.hooksPath to a tracked folder with a pre-push hook running the secret scan and fast checks.
* Source: git documentation, githooks, git-scm.com/docs/githooks (read 2026-10-03): the pre-commit hook "can be bypassed with the `--no-verify` option"; push aborts when pre-push exits non zero; the hooks path is set by core.hooksPath.
* Evidence: documentation. A local hook is opt in and bypassable, so it never replaces P3. Its value is catching the problem before CI minutes and before a secret leaves the machine. Pair it with block-dangerous-command.ps1 refusing --no-verify in agent shells (a pattern the hook does not have today).
* Durability: High. Cost: free. Mechanism: tools/init.ps1 option plus a hook pattern.

### 3.5 Keeping enforcement useful as models change

**P14. Few checks, each with a measured effective false positive rate under 10%.**
* Do: for every blocking check, record firings, overrides (bypass, allowlist entries, reruns that pass) and fixes. Demote a blocking check to advisory when overrides exceed 10% of firings over a month; retire it when it never fires and has a retire_when.
* Source: Sadowski et al. CACM 2018 (Tricorder, under 10% effective false positives, about 5% achieved). Google eng practices, google.github.io/eng-practices/review/reviewer/standard.html (read 2026-10-03): "favor approving a CL once it definitely improves the overall code health", which argues against gates that block on taste.
* Evidence: measured (Google), opinion (Google guide). Durability: High. Cost: a counter per check. Mechanism: the gate and CI emit one JSON line per firing; procedure-keep-review reads them.

**P15. Treat a flaky required check as a broken check.**
* Do: a required check that fails and then passes on rerun with no code change is quarantined from the required set until fixed; never add automatic retries to hide it.
* Source: Google Testing Blog, "Flaky Tests at Google and How We Mitigate Them" (May 2016): about 1.5% of test runs flaky, about 16% of tests showed some flakiness, and most pass to fail transitions involved a flaky test (figures via search summary). Internal: the FabrikamAirflow AI gate was 5 of 6 different on one commit.
* Evidence: measured. Durability: High. Cost: low. Mechanism: record check id, commit SHA, result per run; same SHA with different results marks the check flaky.

**P16. Prefer deterministic checks because they do not drift when the model changes.**
* Do: put a rule in a test, a linter rule, a scanner rule or a hook before writing it in REVIEW.md or a prompt. If a model based check is kept, pin the model version, keep a small labelled set of past findings, and re-measure precision when the model changes.
* Source: SLSA v1.2 source track: technical controls must be enforced continuously, and "Control continuity reflects an organization's ongoing commitment to a technical control" (approved spec). Earned Green PLAN.md D2 and D4.
* Evidence: standard plus Earned Green's own measurement. Durability: High. Cost: small. Mechanism: Earned Green cards with retire_when, and a calibration pair per model based check (tool-calibration-gate already exists).

**P17. Audit the settings, do not assume them.**
* Do: a read only audit script that, per repository, reads the plan, rulesets, required checks and their source, CODEOWNERS presence and errors, secret scanning and push protection status, workflow permissions and pinned actions, and prints gaps. Run it weekly.
* Source: OpenSSF Scorecard does this for public repositories (Branch-Protection, Code-Review, CI-Tests, SAST, Token-Permissions and more). This session's probe is the first manual run of such an audit and found the Free plan gap.
* Evidence: tool. Durability: High. Cost: free, read only token. Mechanism: gh api calls in a script under tools/, output into the workstream.

## 4. What belongs where

**In Earned Green (versioned, tested, portable, agent facing):**
1. Stop hook template and script (P12), with put the bug back tests, fail closed like the existing hooks.
2. Pre-push hook and installer option in tools/init.ps1 (P13); add --no-verify and git push to protected branches to block-dangerous-command.ps1.
3. A reusable GitHub workflow (workflow_call) that product repositories call: tests, type check, lint, secret scan, dependency audit, diff aware SAST, one aggregated eg-required job, read only permissions, pinned actions, concurrency, timeouts, merge_group ready (P3, P6 to P9).
4. An optional advisory AI review workflow with the bounds of P11, off by default, behind a budget the owner approves.
5. The settings audit script (P17) and per check firing and override counters fed to procedure-keep-review (P14, P15).
6. Cards: one rule card "a merge gate is server side or it is not a gate", one finding card on AI review precision versus the 10% bar, and an update to rule-enforce-hard-boundaries-mechanically linking the templates. Fix the OPERATING_CONTRACT.md hook drift.

**In each product repository's GitHub settings (owner and admin action, not Earned Green):**
1. Move the organization from Free to Team. Prerequisite for every item below.
2. Organization ruleset on default branches: PR required, 1 approval, dismiss stale, approval of most recent push, code owner review, required check eg-required from GitHub Actions, up to date branch, block force push and deletion, minimal bypass (P1 to P3).
3. CODEOWNERS in each repository for .github/ and high cost paths (P4).
4. Decide on Secret Protection (19 USD per committer) and Code Security (30 USD per committer), or rely on the free scanners in the reusable workflow (P6 to P8).
5. Agent identity: agents push from an identity with no bypass and no approval rights on its own PRs.
6. Optional: Claude Code managed settings so the safety and Stop hooks cannot be turned off locally (P12).

## 5. Open questions for the owner

1. Approve moving fabrikam-org to the Team plan? Without it, server side enforcement is impossible for private repositories.
2. Paid GitHub security add-ons, or free scanners in CI?
3. Is any AI review in CI wanted at all, and with what monthly budget? The FabrikamAirflow decision is still deferred.
4. Should Earned Green hooks become default on (managed settings) rather than opt in?

## 6. Sources

* GitHub docs, rulesets (about, available rules), required status checks troubleshooting, merge queue, code owners, push protection, dependency review, code scanning merge protection: docs.github.com, all read 2026-10-03.
* GitHub pricing, github.com/pricing, read 2026-10-03. GitHub changelog 2025-03-04 and 2025-04-01 (Secret Protection and Code Security, via search).
* GitHub Copilot code review docs (Comment reviews do not count toward approvals), via search 2026-10-03.
* Claude Code docs: hooks reference, hooks guide, GitHub Actions, Code Review; code.claude.com, read 2026-10-03.
* anthropics/claude-code-security-review README, read 2026-10-03.
* Anthropic blog, How Anthropic secures its AI native SDLC, 2026-07-21.
* OpenSSF Scorecard checks, github.com/ossf/scorecard docs/checks.md, read 2026-10-03.
* SLSA v1.2 source requirements, slsa.dev, approved, read 2026-10-03.
* Google eng practices, the standard of code review, read 2026-10-03.
* git-scm.com githooks, read 2026-10-03.
* Semgrep docs, customize CI jobs, read 2026-10-03.
* Sadowski et al. CACM April 2018; Distefano et al. CACM August 2019; Google Testing Blog May 2016; Bacchelli and Bird ICSE 2013; Cihan et al. arXiv 2412.18531; BitsAI-CR arXiv 2501.15134; Google research blog May 2023. These were read through search summaries only and should be re-read before any card cites them as primary.
* Internal: live gh api probe 2026-10-03; workstreams/ai-cost-tracking/ci-review/REVIEW-GATE-INVESTIGATION.md (via memory record); awbp/pre_submit_gate.py; Claude/hooks; Claude/templates/settings.json; tools/init.ps1; .github/workflows/earned-green-bundle.yml; Knowledge/data/cards rule-enforce-hard-boundaries-mechanically, tool-pre-submit-gate, deadend-model-review-not-certifying.
