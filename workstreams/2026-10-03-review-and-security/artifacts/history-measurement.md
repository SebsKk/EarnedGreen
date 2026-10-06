# History measurement: would Earned Green's new checks have caught real Hermes defects?

Status: RUN COMPLETE 2026-10-05. Sections 1 to 3 were written on 2026-10-05 before any check was run on
any historical change and before the defect list was read. They are not edited after results
come in; any later change to the method is added under "Deviations" with the reason.

## 1. Method (pre-registered)

Scope. Fresh clones (no checkout) of six Hermes-Intelligence repositories into the session
scratchpad: VextrumBackend, HermesAirflow, HermesPortal, VextrumFrontend, VextrumDataFlow,
ArtificialIntelligence. History = every commit reachable from any branch on GitHub at clone
time. No existing clone is touched. No paid call is made. Clones are deleted at the end.

Step 1, find defects.
- Candidates: commits whose subject or body matches (case insensitive)
  `fix|bug|leak|auth|permission|secret|tenant|injection|revert|hotfix|vuln|xss|csrf|sqli|token|password|credential|exposed|security`,
  plus every commit that says "This reverts commit <sha>".
- Triage: each candidate is opened (message and diff) and kept as a DEFECT only when the diff
  corrects behaviour that was wrong (a bug, a security or data exposure, a weakened test, a
  hard coded client value, a broken dependency). Pure feature work, wording, formatting,
  docs, merge commits with no own change, and "fix" that means "finish" are dropped with a
  one word reason. All security keyword candidates are triaged; for the generic words
  (fix, bug, hotfix) with more candidates than time allows, a seeded random sample
  (seed 20261005) of at most 15 per repository is triaged, and the sampled share is reported.
- Introducing commit: for a revert, the reverted commit. Otherwise `git blame -w` at the fix's
  parent on every line the fix deletes or changes; the introducer is the commit that owns the
  most of those lines (ties: the earliest). For a fix that only adds lines (a missing check),
  blame the lines of the enclosing hunk context (the function or route the fix completes) and
  mark the row `introducer=context`. An introducer that is the repository's root/import commit
  is marked `introducer=import` (the defect predates the history we can measure).
- Kind label, one per row: secret, auth, tenant, injection, test weakening, hard coded client,
  dependency, other.

Step 2, run the checks on the introducing change as if it were a pull request
(base = introducer's first parent, head = introducer; root commit: base = empty tree), from
awbp/ in the Earned Green repository at its current state:
- `secret_scan.py --diff <base> --head <intro> --root <clone>` (secrets and personal data;
  blocking = exit 1 finding).
- `test_integrity.py --base <base> --head <intro> --no-merge-base --repo <clone>` (blocking =
  a `fail` finding; `warn` reported separately).
- Semgrep 1.179.0 with awbp/templates/sast/hermes-semgrep.yml and Bandit 1.9.4 with
  awbp/templates/sast/bandit.yml, in a throwaway WSL venv inside the scratchpad, on the Python
  files the introducer changes (head version), filtered to lines the introducer adds, using the
  sast_gate.py rule: blocking = Semgrep ERROR, or Bandit HIGH severity with MEDIUM/HIGH
  confidence, on an added line.
- red_on_base.py only where the introducer adds or modifies a test file AND the test suite
  runs from the clone without installing the repository's dependencies; otherwise recorded as
  `n/a (no runnable tests)`.
- Route auth inventory (eg_route_inventory.py) needs the FastAPI app imported at the historical
  commit with its dependencies; it is run only if that is cheap (an existing venv imports the
  app); otherwise recorded as `not run (needs app import)`.

Step 3, count, per row and in totals.
- TRUE CATCH: a check produced a finding on the introducing change whose file and line is one
  of the introducer's lines that the fix later deleted or changed (for `introducer=context`
  rows: inside the hunk the fix completes; for test weakening: in the test file the fix
  restores), and whose rule is about the defect's kind. Split into BLOCKING and WARNING.
  Only TRUE CATCH rows are described as "would have flagged".
- NOISE: a finding on the introducing change at a line or for a reason unrelated to the defect.
- MISSED: no finding at the defect's lines.
- FALSE ALARMS: on a seeded random sample (seed 20261005) of CLEAN changes, the same checks are
  run. A clean change is a non-merge commit whose message matches none of the candidate words
  and whose added lines no fix in the defect set later touched; 10 per repository where the
  repository has that many (fewer for small repositories), at least 40 in total. Every blocking
  finding is opened and judged: a real problem counts as a TRUE POSITIVE ON A CLEAN CHANGE (and
  goes to findings-history.md), anything else is a FALSE ALARM. False alarm rate = clean
  changes with at least one false blocking finding / clean changes checked.
- Secret values are never printed. A real secret found anywhere in history is recorded only as
  file, commit and kind, and filed as a HIGH finding for Karol (rotation).

## 2. Decision rule (pre-registered)

Kinds the checks are built for ("targeted"): secret (secret_scan), injection (Semgrep/Bandit),
test weakening (test_integrity, red_on_base). Auth, tenant, hard coded client, dependency and
other are not targeted by these checks at introduction (the route inventory and cross tenant
tests are suite templates, not diff checks), so they count toward the overall catch rate but
are expected to be missed.

- Per check: KEEP BLOCKING if it has at least one blocking TRUE CATCH and a false alarm rate on
  clean changes of at most 10 percent. KEEP AS WARNING if it has a true catch but a false alarm
  rate above 10 percent, or only warning level catches. NO HISTORICAL EVIDENCE if it has zero
  true catches (this is not evidence it is useless: history may simply hold no such defect);
  then it stays only on its synthetic bug-back tests, and its false alarm rate decides whether
  it is a cost: above 10 percent means demote to warning.
- Overall: the suite "would have caught real Hermes defects" only if blocking true catches
  are at least 1 AND at least 25 percent of targeted-kind defects with a measurable introducer
  are true catches. Fewer than 5 targeted-kind defects found = INCONCLUSIVE for the targeted
  catch rate (report the count, claim nothing).
- The overall catch rate over all defects is reported but has no threshold: most Hermes
  defects are expected to be of untargeted kinds, and that gap is the finding to report.

## 3. Ongoing measure (pre-registered definitions)

From now on, per repository and per week:
- Local hooks: `.agentic/hook-events.jsonl` (or the host's hook log) counts of block, ask,
  skip and override events per hook id. These are local files; they are read where they exist
  and are not uploaded anywhere.
- CI: for each run of the `eg-required` workflow, the outcome of every step (success, failure,
  skipped, cancelled), from the GitHub Actions API through `gh` (no paid calls).
- Red to green fixes: runs where a step failed on a commit and passed on a later commit of the
  same pull request (a check that made someone change code), versus failures that ended in an
  override label (test-change-approved) or a merge without a green run.
- Script: `artifacts/eg_ci_outcomes.py` (read only; uses `gh api`; writes JSON/CSV to a folder
  given on the command line).

## 4. Deviations

Written after the run, with the reason for each. None changes a count in the totals below.

1. Two stage triage. All 303 triage candidates (every security keyword hit, every revert, and the
   seeded sample of generic fix words) were screened by subject first; 122 were opened (message and
   diff). The rest were dropped on the subject alone because the keyword hit was not about a defect:
   "security master" (a product name), "authority" (central banks, aviation authorities), "token"
   (LLM token limits), "auth" in feature names, and "Add fix to <spider>" commits that adapt a
   scraper to a changed site. Pre-registration said every candidate is opened.
2. A fix with two independent defects became two rows (f0cefe8c2: a Discord webhook and a job
   timeout; 78bd8687a: alerts and citation numbering), split by path. A secret removal became one
   row per introducing commit (option `split`), because the pre-registered "most blamed lines"
   rule would have hidden secrets that other commits introduced in the same fix.
3. Fixes that only add a file (four: three missing `__init__.py`, one new migration) have no line
   to blame and no hunk context. They are listed as "unmeasurable" and kept out of every rate.
4. "Clean" was made concrete as: no candidate word in the message, not a root commit, and not
   among the blame owners of any defect row's lines.
5. Semgrep and Bandit were run on the head version of the Python files each change touches, not
   on the whole repository, then filtered to added lines. This is the sast_gate.py rule, but a
   taint flow that crosses into an untouched file is not seen.
6. The throwaway WSL venv (semgrep 1.179.0, bandit 1.9.4) was created in the WSL home folder
   (~/venv) instead of the scratchpad, because a shell variable did not expand inside the wsl
   call. It was created by this run at 17:50 today and deleted at the end (see Cleanup).
7. Added after the pre-registration, as extra evidence and clearly separate from the counts:
   (a) red_on_base was run on the two introducing changes that touch tests, as a probe;
   (b) a census of which fix commits carry any test file; (c) a secret census of each
   repository's HEAD (secret_scan --diff from the empty tree), used only to file findings.

## 5. Scope actually covered

`gh repo list Hermes-Intelligence` lists 23 repositories (22 active, Vextrum archived). Covered:
VextrumBackend, HermesAirflow, HermesPortal, VextrumFrontend, VextrumDataFlow,
ArtificialIntelligence (fresh `git clone --no-checkout` from GitHub, all branches, 2026-10-05).
Not covered: KairosProposalAgent, Olympus, EarnedGreen, HermesAIMeter, HermesDataAPI,
Infrastructure, Kairos, Monitoring, Nexus, OSINTExtension, OSINTStudio, VextrumFrontend2, Agora,
BattleVerseDemo, ai-meter-drill, UnifiedNotificationsSystem, Vextrum (archived). No existing clone
was touched.

| repo | non-merge commits | candidates | security word or revert | generic only | generic sampled | triaged | defect rows kept |
|---|---|---|---|---|---|---|---|
| VextrumBackend | 138 | 24 | 19 | 5 | 5 | 24 | 13 |
| HermesAirflow | 1989 | 336 | 133 | 203 | 15 | 148 | 27 |
| HermesPortal | 969 | 234 | 78 | 156 | 15 | 93 | 18 |
| VextrumFrontend | 278 | 42 | 7 | 35 | 15 | 22 | 7 |
| VextrumDataFlow | 37 | 6 | 2 | 4 | 4 | 6 | 5 |
| ArtificialIntelligence | 28 | 10 | 6 | 4 | 4 | 10 | 3 |
| total | 3439 | 652 | 245 | 407 | 58 | 303 | 73 rows (63 fix commits) |

Generic fix words were sampled (58 of 407, 14 percent), so the "other" counts are a sample, not
the full population. Security words and reverts were screened in full.

## 6. Every defect row

How: blame = the fixed lines' owner; context = the fix only adds lines, so the lines around the
insertion were blamed; reverted = the reverted commit. "Check finding at the defect line" is
filled only where a check fired on the introducing change, at a line the fix later changed, with
a rule about the defect's kind. Other blocking findings are on the same introducing change but at
other lines or for other reasons (noise in the pre-registered sense, though some are real; see 8).

| # | repo | fix | introducer | kind | how | defect | outcome | check finding at the defect line | other blocking findings on the introducing change |
|---|---|---|---|---|---|---|---|---|---|
| 1 | VextrumBackend | 22aa3d420 | cbc0771a8 | other | blame | SQL placeholder mismatch in tender count query | missed | none | 0 |
| 2 | VextrumBackend | 2b527ac76 | 3f76f0a58 | other | blame | feature gate broke legacy frontend routes (403) | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 3 | VextrumBackend | 3af9dc540 | 953292ba8 | other | blame | bad token gave 500 not 401; errlog on wrong pool | missed | none | 1 (bandit:B324 hashlib) |
| 4 | VextrumBackend | 759c48a57 | 3066311d8 | other | blame | view/route never selected sections column | missed | none | 0 |
| 5 | VextrumBackend | 8f07cee33 | 2d4e07cdc | dependency | context | python-multipart missing from requirements | missed | none | 20 (secret_scan:email; secret_scan:password-assignment; semgrep:hermes-sql-built-from-strings) |
| 6 | VextrumBackend | 982746d20 | 12f80383b | other | blame | gpt-5 params gave hard 400 | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 7 | VextrumBackend | b826942ea | f1faf7fee | secret | blame | Slack webhook URL literal in 3 files | missed | none | 0 |
| 8 | VextrumBackend | b826942ea | 8dafe84de | secret | blame | Slack webhook URL literal in 3 files | missed | none | 0 |
| 9 | VextrumBackend | b826942ea | 3bd1091e7 | secret | blame | Slack webhook URL literal in 3 files | missed | none | 0 |
| 10 | VextrumBackend | f0cefe8c2 | e5d1ef8db | secret | blame | Discord webhook URL in deploy scripts | missed | none | 0 |
| 11 | VextrumBackend | f0cefe8c2 | 12f80383b | other | blame | job timeout never enforced (wait_for after loop) | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 12 | VextrumBackend | fa7c28e56 | ab5f7b319 | dependency | context | openpyxl missing from requirements | missed | none | 0 |
| 13 | VextrumBackend | fba9ddc91 | 759c48a57 | other | blame | CREATE OR REPLACE VIEW column order error | missed | none | 0 |
| 14 | HermesAirflow | 0a4dd8a62 | 949321eb2 | other | blame | read_text without utf-8 | missed | none | 1 (semgrep:hermes-sqlalchemy-text-from-strings) |
| 15 | HermesAirflow | 1c8167128 | 9351bf637 | other | context | nullable int upcast to float breaks COPY | missed | none | 0 |
| 16 | HermesAirflow | 1e1ca941e | none | other | none | missing __init__.py (7 packages) | unmeasurable (no introducer by rule) | none | n/a |
| 17 | HermesAirflow | 2cce9e182 | none | other | none | missing __init__.py | unmeasurable (no introducer by rule) | none | n/a |
| 18 | HermesAirflow | 36d44fe6a | none | other | none | missing __init__.py, package excluded from dist | unmeasurable (no introducer by rule) | none | n/a |
| 19 | HermesAirflow | 1fd47ddff | 1e73a0aa2 | other | blame | to_sql index flag change reverted | missed | none | 0 |
| 20 | HermesAirflow | 3ebf52bb8 | 5c23a7994 | other | blame | markdown brief from a second diverging LLM pipeline | missed | none | 0 |
| 21 | HermesAirflow | 560cf3cf8 | 5388c187a | other | blame | empty-run check failed normal incremental runs | missed | none | 0 |
| 22 | HermesAirflow | 6f831b873 | ade2bece6 | other | blame | natural key collisions, duplicate insert | missed | none | 1 (bandit:B324 hashlib) |
| 23 | HermesAirflow | 78bd8687a | 3f9a0ca39 | other | context | alerts re-claimed a watch 100x per tick | missed | none | 0 |
| 24 | HermesAirflow | 78bd8687a | 3f9a0ca39 | other | blame | workspace_pulse citation numbering wrong | missed | none | 0 |
| 25 | HermesAirflow | 90a8c4cc2 | ce23fbd76 | secret | blame | OpenAI admin key, Zyte key and other credentials in source | TRUE CATCH (blocking) | secret_scan:password-assignment @zyte.py:16 | 0 |
| 26 | HermesAirflow | 90a8c4cc2 | cb52d2f88 | secret | blame | OpenAI admin key, Zyte key and other credentials in source | TRUE CATCH (blocking) | secret_scan:password-assignment @dynamic_sync.py:35 | 2 (bandit:B321 blacklist; bandit:B402 blacklist) |
| 27 | HermesAirflow | 9db6fb273 | ece908ccb | secret | blame | DB password and other credentials in source | TRUE CATCH (blocking) | secret_scan:password-assignment @clinical_trials_analytics.py:51; secret_scan:password-assignment @clinical_trials_analytics.py:58; secret_scan:password-assignment @clinical_trials_app.py:30 | 8 (secret_scan:database-url-password; secret_scan:env-file-secret; secret_scan:high-entropy-string; semgrep:hermes-sqlalchemy-text-from-strings) |
| 28 | HermesAirflow | 9db6fb273 | 800009ef3 | secret | blame | DB password and other credentials in source | TRUE CATCH (blocking) | secret_scan:password-assignment @event_explorer.py:41 | 5 (secret_scan:database-url-password; secret_scan:openai-api-key) |
| 29 | HermesAirflow | 9db6fb273 | 5b224623a | secret | blame | DB password and other credentials in source | TRUE CATCH (blocking) | secret_scan:aws-secret-access-key @test.py:17; secret_scan:openai-api-key @test.py:18; secret_scan:password-assignment @test.py:33 | 7 (secret_scan:aws-access-key-id; secret_scan:database-url-password) |
| 30 | HermesAirflow | 9db6fb273 | 4cb014bae | secret | blame | DB password and other credentials in source | missed | none | 0 |
| 31 | HermesAirflow | 9db6fb273 | ed81b8afb | secret | blame | DB password and other credentials in source | missed | none | 0 |
| 32 | HermesAirflow | 9db6fb273 | 082f77011 | secret | blame | DB password and other credentials in source | TRUE CATCH (blocking) | secret_scan:openai-api-key @testforum.py:24 | 0 |
| 33 | HermesAirflow | 970407275 | d42b41106 | other | blame | NUL bytes rejected by Postgres | missed | none | 2 (bandit:B324 hashlib; semgrep:hermes-sql-built-from-strings) |
| 34 | HermesAirflow | 98f4ec558 | 054eedf80 | other | blame | prompt let model emit unrenderable markers | missed | none | 0 |
| 35 | HermesAirflow | 9a83980ef | 817f2de2b | other | blame | false removal events | missed | none | 5 (bandit:B324 hashlib; semgrep:hermes-sql-built-from-strings) |
| 36 | HermesAirflow | a40f5d0b5 | d997417ad | other | blame | xueqiu last-page bug | missed | none | 0 |
| 37 | HermesAirflow | cbbb7735c | 44f7cb9cc | other | blame | run(True) TypeError against argparse entry point | missed | none | 0 |
| 38 | HermesAirflow | d9c8beba0 | befb1f639 | other | blame | strftime on empty frame crash | missed | none | 1 (bandit:B402 blacklist) |
| 39 | HermesAirflow | 065f3d57d | 901af74be | other | blame | dead DB connection after long LLM calls | missed | none | 0 |
| 40 | HermesAirflow | 69cdfcfe8 | 15361f8d3 | other | blame | truncated utf-8 decode crash | missed | none | 0 |
| 41 | HermesPortal | 05af327f2 | 407a5bf8b | other | blame | merge conflict markers committed, broke Lambda | missed | none | 0 |
| 42 | HermesPortal | 08537cd72 | 514679993 | other | blame | attachments join key; reset form hidden | missed | none | 0 |
| 43 | HermesPortal | 13c93ab63 | c2ffaa853 | other | blame | client filter wrongly hid sub-products | missed | none | 0 |
| 44 | HermesPortal | 2a11ecca9 | 911c74b1e | other | blame | stray brace SyntaxError in aegis.html | missed | none | 0 |
| 45 | HermesPortal | 4329df272 | 3d57a6cb4 | other | blame | FTS query missed indexes, timed out | missed | none | 0 |
| 46 | HermesPortal | 4a9366a0c | ae0b004ab | injection | blame | XSS: data strings into innerHTML | missed | none | 0 |
| 47 | HermesPortal | 5f0c8220d | 08537cd72 | other | blame | join on nonexistent tender_url column | missed | none | 0 |
| 48 | HermesPortal | 62263a195 | 3d57a6cb4 | other | blame | search race; source filter ignored source_id | missed | none | 0 |
| 49 | HermesPortal | 64c3df197 | d9bd87fc4 | other | blame | wrong password reset URL | missed | none | 0 |
| 50 | HermesPortal | 6ff47d2e9 | dba0c9d9c | other | blame | invoice download memoryview; raw title in Content-Disposition | missed | none | 0 |
| 51 | HermesPortal | 7a7669a85 | 975dc71b9 | other | blame | Decimal * float 500 | missed | none | 0 |
| 52 | HermesPortal | 88a0013d9 | 2529d5fae | other | blame | monitoring router removal reverted | missed | none | 0 |
| 53 | HermesPortal | 945bc592a | aedf789ca | other | blame | form notification used wrong fields | missed | none | 0 |
| 54 | HermesPortal | 9e523b102 | 3d57a6cb4 | other | blame | delete hit FK violation | missed | none | 0 |
| 55 | HermesPortal | a02266439 | 815aab6b4 | other | blame | initiative delete destroyed attribution history | missed | none | 0 |
| 56 | HermesPortal | e0b5e9cb7 | cc536ea29 | auth | blame | anyone with access could flip Lead/Auditor approvals | missed | none | 0 |
| 57 | HermesPortal | f45514036 | 047a43157 | other | context | UUID not adapted | missed | none | 0 |
| 58 | HermesPortal | f522c6745 | none | other | none | wrong UDS event mapping (new migration file) | unmeasurable (no introducer by rule) | none | n/a |
| 59 | VextrumFrontend | 0fe84006a | 1d7e6dbad | dependency | context | pdfjs-dist, docx-preview missing from package.json | missed | none | 0 |
| 60 | VextrumFrontend | 13d5aa641 | 1ad050afb | other | blame | map resize recursion / dead map | missed | none | 0 |
| 61 | VextrumFrontend | a973f7320 | 246c4d7b9 | other | blame | map resize recursion | missed | none | 0 |
| 62 | VextrumFrontend | 4a7f9eafa | e494fb82c | other | blame | null deref white screen | missed | none | 0 |
| 63 | VextrumFrontend | b55036c02 | 04a7471b7 | other | blame | import of moved export, CI red | missed | none | 0 |
| 64 | VextrumFrontend | dc223a318 | 98d4706f5 | other | reverted | design change reverted | missed | none | 0 |
| 65 | VextrumFrontend | e65081230 | 124560167 | other | reverted | design change reverted | missed | none | 0 |
| 66 | VextrumDataFlow | 1ecaec797 | d7e5d521c | other | blame | SELECT DISTINCT without ORDER BY column | missed | none | 0 |
| 67 | VextrumDataFlow | 8f5da6728 | 228ecc78c | other | blame | SQL params misaligned | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 68 | VextrumDataFlow | b981f4919 | 228ecc78c | other | blame | relevance mean buried strong hits | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 69 | VextrumDataFlow | d379158a1 | 228ecc78c | secret | blame | Discord webhook default in source | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 70 | VextrumDataFlow | dfbda5c90 | 228ecc78c | other | blame | JSON extraction failed on trailing text | missed | none | 1 (semgrep:hermes-sql-built-from-strings) |
| 71 | ArtificialIntelligence | 0051fb9c2 | d08f250e5 | other | context | .gitignore swallowed app/src/lib | missed | none | 1 (secret_scan:env-file-secret) |
| 72 | ArtificialIntelligence | 329cce28d | 4ae17c830 | other | blame | schema creation race across workers | missed | none | 4 (secret_scan:email; test_integrity:new-skip-marker; test_integrity:test-file-deleted) |
| 73 | ArtificialIntelligence | 6b1067b06 | d08f250e5 | auth | blame | /metrics served on the public host | missed | none | 1 (secret_scan:env-file-secret) |

Notes on rows:
- Row 25 is a partial catch: on ce23fbd76 the Zyte key line was flagged, the OpenAI admin key
  line in the same commit was not (the openai-api-key pattern excludes keys that start
  `sk-admin-`, and `OPENAI_ADMIN_KEY` is not in the password-assignment vocabulary).
- Rows 7 to 10 and 69 (Slack and Discord webhook URLs) were missed because no pattern covers
  webhook URLs, and the entropy rule needs the value right after a quote or `=`.
- Row 30: the literal default in `os.getenv("...", "<password>")` is not matched. Row 31: a
  `*_SERVER_TOKEN = "<uuid>"` assignment is not matched (only auth_token and access_token are,
  and a lowercase UUID fails the entropy rule's class test).
- Row 46 (Portal XSS) is in HTML and JavaScript; the Hermes Semgrep rules and Bandit are Python
  only, and this run did not measure the public Semgrep packs the CI also loads.
- Row 72: test_integrity failed the introducing change 4ae17c830 for an `importorskip` in a new
  test file and for deleting `capabilities/evaluations/test/oauth.test.mjs` (221 lines; a new
  89 line delegation.test.mjs was added). Unrelated to the race defect; whether the deletion was a
  real weakening is not determined here.
- Rows 64 and 65 are owner reverts of design changes, not defects in the bug sense; no check
  targets them.

## 7. Clean changes (false alarm sample)

Seeded sample, seed 20261005: 10 per repository, 60 in total, 37 of them touch Python.

| # | clean change | files | python files | blocking findings | judgement |
|---|---|---|---|---|---|
| 1 | VextrumBackend-5ef1b8554f | 16 | 7 | 5 (semgrep:hermes-sql-built-from-strings) | FALSE ALARM: semgrep sql-built-from-strings on asyncpg queries built from fixed fragments, values bound ($n) |
| 2 | VextrumBackend-c1b2f1e27b | 1 | 1 | 0  | no blocking finding |
| 3 | VextrumBackend-67ff36103e | 1 | 1 | 0  | no blocking finding |
| 4 | VextrumBackend-8367a96f11 | 2 | 1 | 1 (semgrep:hermes-sql-built-from-strings) | FALSE ALARM: same rule, WHERE built from fixed fragments, values bound |
| 5 | VextrumBackend-373fdc8643 | 13 | 10 | 5 (semgrep:hermes-sql-built-from-strings) | FALSE ALARM: same rule, table name is a module constant, values bound |
| 6 | VextrumBackend-2da83b96fb | 10 | 3 | 7 (semgrep:hermes-sql-built-from-strings) | FALSE ALARM: same rule, columns from a fixed allowlist (res.cols), values bound |
| 7 | VextrumBackend-c282dbca82 | 3 | 2 | 2 (semgrep:hermes-sql-built-from-strings) | FALSE ALARM: same rule, statement_timeout from a constant; identifiers from information_schema |
| 8 | VextrumBackend-bf2f1b1510 | 1 | 0 | 0  | no blocking finding |
| 9 | VextrumBackend-04376586c0 | 1 | 1 | 0  | no blocking finding |
| 10 | VextrumBackend-2d5fb56c1e | 12 | 10 | 7 (semgrep:hermes-sql-built-from-strings) | FALSE ALARM: same rule, SET clause from a fixed editable-field list, values bound |
| 11 | HermesAirflow-5a528b16b9 | 1 | 1 | 0  | no blocking finding |
| 12 | HermesAirflow-b2c50ab702 | 2 | 2 | 0  | no blocking finding |
| 13 | HermesAirflow-6333acf24b | 1 | 0 | 0  | no blocking finding |
| 14 | HermesAirflow-846c8e6a5d | 2 | 2 | 0  | no blocking finding |
| 15 | HermesAirflow-30dd944439 | 1 | 1 | 0  | no blocking finding |
| 16 | HermesAirflow-217b57769c | 1 | 0 | 4 (secret_scan:aws-access-key-id; secret_scan:aws-secret-access-key) | TRUE POSITIVE ON A CLEAN CHANGE: AWS access key id and secret access key in a notebook (finding H2) |
| 17 | HermesAirflow-b5052eb426 | 1 | 1 | 0  | no blocking finding |
| 18 | HermesAirflow-ad0ae600fb | 12 | 9 | 0  | no blocking finding |
| 19 | HermesAirflow-0a0b4a4060 | 1 | 1 | 0  | no blocking finding |
| 20 | HermesAirflow-1fc0f2cd3d | 1 | 1 | 0  | no blocking finding |
| 21 | HermesPortal-5afa342c40 | 1 | 1 | 0  | no blocking finding |
| 22 | HermesPortal-c8e5edc2d7 | 1 | 1 | 0  | no blocking finding |
| 23 | HermesPortal-61592de301 | 13 | 0 | 0  | no blocking finding |
| 24 | HermesPortal-8bccb0ac7e | 3 | 0 | 0  | no blocking finding |
| 25 | HermesPortal-304923b60a | 2 | 2 | 0  | no blocking finding |
| 26 | HermesPortal-1b87bfc6ed | 46 | 4 | 0  | no blocking finding |
| 27 | HermesPortal-ca1a920dd6 | 7 | 1 | 0  | no blocking finding |
| 28 | HermesPortal-bf50920136 | 15 | 2 | 0  | no blocking finding |
| 29 | HermesPortal-0720b7b75c | 2 | 1 | 0  | no blocking finding |
| 30 | HermesPortal-19fca330b5 | 1 | 1 | 0  | no blocking finding |
| 31 | VextrumFrontend-5336c35604 | 5 | 0 | 0  | no blocking finding |
| 32 | VextrumFrontend-aa2d0903be | 7 | 0 | 11 (secret_scan:email) | FALSE ALARM (as far as can be told): personal-data email rule on mock data, fictional company domains and one gmail.com address |
| 33 | VextrumFrontend-5b474518de | 12 | 0 | 0  | no blocking finding |
| 34 | VextrumFrontend-7a71e775bc | 1 | 0 | 0  | no blocking finding |
| 35 | VextrumFrontend-2a72525e02 | 3 | 0 | 0  | no blocking finding |
| 36 | VextrumFrontend-1df9a5bfae | 140 | 0 | 0  | no blocking finding |
| 37 | VextrumFrontend-abcf6d95ab | 1 | 0 | 0  | no blocking finding |
| 38 | VextrumFrontend-a0d2010495 | 22 | 0 | 0  | no blocking finding |
| 39 | VextrumFrontend-03822ad015 | 3 | 0 | 0  | no blocking finding |
| 40 | VextrumFrontend-1b7f98ba44 | 15 | 0 | 0  | no blocking finding |
| 41 | VextrumDataFlow-593eefb511 | 6 | 4 | 0  | no blocking finding |
| 42 | VextrumDataFlow-af5927a949 | 1 | 1 | 0  | no blocking finding |
| 43 | VextrumDataFlow-59430e4212 | 2 | 2 | 0  | no blocking finding |
| 44 | VextrumDataFlow-8b17f035f2 | 3 | 0 | 0  | no blocking finding |
| 45 | VextrumDataFlow-1fa283fa65 | 2 | 2 | 0  | no blocking finding |
| 46 | VextrumDataFlow-1bba13fd62 | 1 | 1 | 0  | no blocking finding |
| 47 | VextrumDataFlow-f5b11a0c8a | 1 | 0 | 0  | no blocking finding |
| 48 | VextrumDataFlow-a7bc6463ab | 1 | 1 | 0  | no blocking finding |
| 49 | VextrumDataFlow-01bd093ee8 | 2 | 2 | 0  | no blocking finding |
| 50 | VextrumDataFlow-1719168891 | 3 | 2 | 0  | no blocking finding |
| 51 | ArtificialIntelligence-9925c91e0f | 233 | 30 | 11 (secret_scan:email; secret_scan:password-assignment; semgrep:hermes-eval-exec) | FALSE ALARM: test fixture passwords, company-domain emails in tests, a form label; semgrep eval-exec on a test harness that execs parsed source |
| 52 | ArtificialIntelligence-f9a9925527 | 14 | 4 | 0  | no blocking finding |
| 53 | ArtificialIntelligence-3bb91976ac | 1 | 0 | 0  | no blocking finding |
| 54 | ArtificialIntelligence-6d7f038839 | 12 | 1 | 0  | no blocking finding |
| 55 | ArtificialIntelligence-30d86dfb20 | 1 | 0 | 0  | no blocking finding |
| 56 | ArtificialIntelligence-2d47f1b8cf | 3 | 0 | 0  | no blocking finding |
| 57 | ArtificialIntelligence-e5e135caf0 | 1 | 0 | 0  | no blocking finding |
| 58 | ArtificialIntelligence-a762654824 | 62 | 8 | 7 (secret_scan:database-url-password; secret_scan:email) | FALSE ALARM: test DSNs with one-letter passwords and a company-domain email in tests |
| 59 | ArtificialIntelligence-02b3e809b5 | 3 | 0 | 0  | no blocking finding |
| 60 | ArtificialIntelligence-817a0bef44 | 2 | 0 | 0  | no blocking finding |

## 8. Totals

Defect rows: 73 (63 fix commits, 61 distinct introducing commits). Unmeasurable: 4.
Measurable: 69.

| kind | rows | true catch (blocking) | true catch (warning) | missed |
|---|---|---|---|---|
| secret | 13 | 6 | 0 | 7 |
| injection | 1 | 0 | 0 | 1 |
| test weakening | 0 | 0 | 0 | 0 |
| auth | 2 | 0 | 0 | 2 |
| tenant | 0 | 0 | 0 | 0 |
| hard coded client | 0 | 0 | 0 | 0 |
| dependency | 3 | 0 | 0 | 3 |
| other | 50 measurable (54 with 4 unmeasurable) | 0 | 0 | 50 |
| all measurable | 69 | 6 | 0 | 63 |

- Targeted kinds (secret, injection, test weakening): 14 rows, 6 blocking true catches = 43
  percent. All 6 are secret_scan on HermesAirflow credentials (passwords, an OpenAI key, an AWS
  secret key, a Zyte key, an FTP password).
- All measurable defects: 6 of 69 = 8.7 percent.
- Noise on introducing changes: 16 of 61 introducing changes had at least one blocking finding
  unrelated to the defect: Semgrep SQL string rules (8 changes: sql-built-from-strings 6,
  sqlalchemy-text-from-strings 2), Bandit B324 md5/sha1 used for ids (4), secret_scan on test
  data and an .env.example placeholder (3), real extra secrets in the same HermesAirflow commits at
  lines the fix did not touch (3: database URLs with the password, an OpenAI key, an AWS key id),
  Bandit B402/B321 ftplib (2, on code that really does log in to FTP with a committed password),
  and test_integrity (1). A change can be in more than one group.

False alarms on the 60 clean changes (a change counts once per check):

| check | clean changes with a false blocking finding | rate | true positives on clean changes |
|---|---|---|---|
| secret_scan (secrets and personal data) | 3 | 5.0 percent (3 of 60) | 1 (AWS keys, H2) |
| of which secrets rules only | 2 | 3.3 percent | |
| Semgrep, Hermes rules | 7 | 11.7 percent of all; 18.9 percent of the 37 Python changes | 0 |
| of which hermes-sql-built-from-strings | 6 | all 6 in VextrumBackend: 6 of its 9 Python clean changes | |
| Bandit, Hermes config | 0 | 0 percent | 0 |
| test_integrity | 0 | 0 percent | 0 |
| any of the above | 9 | 15.0 percent | 1 |

red_on_base: not a catch measure for defect introduction (it judges proof tests on fixes).
Probe on the two introducing changes that touch tests: VextrumBackend 12f80383b PASS (its new test
is red on the old code, as it should be); ArtificialIntelligence 4ae17c830 PASS with every file
"could not run" (the Python backend tests were offered to the npm runner; this repository needs
`--project-dir backend`). Fix commit census: 3 of the 63 fix commits carry any test file
(b826942ea, 329cce28d, 6b1067b06). In bug fix mode red_on_base would therefore have failed 60 of
63 historical fix pull requests (95 percent) for having no test at all.

Route auth inventory: not run. It imports the FastAPI app at each historical commit with its
dependencies, which no existing venv here provides; not cheap. The two auth defects (Portal
approvals 403 check, AI Space /metrics on the public host) are an in-endpoint check and a
network-origin check, which the inventory states it cannot see anyway.

## 9. Verdict against the decision rule

- secret_scan: KEEP BLOCKING. 6 blocking true catches, false alarm rate 5.0 percent (at most 10).
  It also missed 7 of 13 secret rows, all for pattern gaps (webhook URLs, OpenAI admin keys,
  server tokens, getenv defaults); see findings E1.
- Semgrep (Hermes rules): NO HISTORICAL EVIDENCE, and its false alarm rate is 11.7 percent, above
  10, so by the rule it is DEMOTED TO WARNING until hermes-sql-built-from-strings stops firing on
  queries built from fixed fragments with bound values (6 of 7 false alarm changes).
- Bandit (Hermes config): NO HISTORICAL EVIDENCE, 0 percent false alarms on clean changes: no cost
  measured, stays as configured.
- test_integrity: NO HISTORICAL EVIDENCE (no test weakening defect in the triaged set), 0 percent
  false alarms on clean changes: stays.
- red_on_base: no catch measure; friction measured (60 of 63 historical fixes had no test).
- Overall: blocking true catches 6 (at least 1) and 43 percent of targeted-kind defects (at least
  25, with 14 targeted rows, at least 5), so by the rule the suite WOULD HAVE CAUGHT REAL HERMES
  DEFECTS. Say it narrowly: secret_scan would have blocked 6 of the 13 committed credentials at
  the commit that introduced them. No check caught an injection, auth, dependency or logic defect.
- The overall catch rate is 8.7 percent: 50 of the 69 measurable defects are logic and data bugs
  (wrong SQL, wrong column, crash on empty input, wrong prompt) that no diff scanner targets. The
  one class of check that could catch them, a test that is red on the old code, is the one Hermes
  fixes almost never carry (3 of 63).

## 10. Limits

- One reader triaged the defects and judged the false alarms. No second, independent reader.
- Generic fix words were sampled (14 percent); "other" counts are a sample.
- Blame finds the last commit that touched the line, not always the one that made it wrong (a
  reformat or a move takes ownership). Rows marked context are weaker still.
- The checks were run at today's Earned Green version on old commits; the same check at the time
  might have had different patterns. Checks ran on single commits; a real pull request often
  bundles several commits, which would add both catches and noise.
- Semgrep public packs, gitleaks, the dependency audit and the migration check (all in the CI
  workflow) were not measured. JavaScript and HTML changes had no SAST coverage in this run.
- Personal data findings were judged by email domain only; one gmail.com address in mock data may
  belong to a real person.
- No paid call was made. Secret values were never written to any artifact.

## 11. Ongoing measure (built)

Script: `artifacts/eg_ci_outcomes.py` (read only, `gh api` GETs and local hook logs, no paid calls).

    python -B eg_ci_outcomes.py --out <folder> [--repo NAME ...] [--since YYYY-MM-DD] [--hook-log PATH ...]

Counts per repository: runs of eg-ci.yml and eg-required.yml; per check the outcome (the check
steps use continue-on-error, so the jobs API calls them all success; the script reads the
`NAME: outcome` lines the Verdict step prints in the job log); red to green per check (a check
failed on a run and passed on a later run of the same pull request or branch); pull requests that
ended red (merged anyway, merged with test-change-approved, not merged); and hook-events.jsonl
lines per repo, hook, decision and ISO week. Writes eg-outcomes.json and eg-checks.csv.

First run, 2026-10-05: only ArtificialIntelligence has the workflow (5 runs: 2 success, 3
failure; red to green TESTS 3, SECRETS 2, SAST 1, all from the CI first-run setup itself; no pull
request ended red). The other five repositories are listed as "no Earned Green workflow". Local
hook log on this machine: 7 protect-files deny and 7 block-dangerous-command deny, all in the
EarnedGreen repository, week 2026-W40.

What to count from now on, per week and repository: (1) blocks, asks, skips and overrides per
hook; (2) per check, failures and red to green fixes; (3) overrides by label and merges while red;
(4) for every secret, SAST or test_integrity failure, a one line judgement (real or false alarm),
so the false alarm rate above is re-measured on live data rather than assumed.

## Cleanup

Fresh clones in the scratchpad and the WSL ~/venv were deleted after this file was written.
