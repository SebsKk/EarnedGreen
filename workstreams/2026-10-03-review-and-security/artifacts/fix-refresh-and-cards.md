# fix-refresh-and-cards: one refresh rule for every Earned Green file, and four cards brought to the code

Date: 2026-10-04. Follows fix-W1-findings.md (the setup manifest). No git, no paid calls, no agents. No live Stable file edited (tools/init.ps1 untouched).

## 1. The refresh rule now covers .claude/settings.json and the CI templates

Owner rule: setup refreshes only Earned Green's own content that nobody edited.

awbp/repo_setup.py
- `_owned()` gains two optional arguments: `also` (appended to the conflict reason) and `hand_merge` (replaces the default note). Its docstring names all four kinds of file it serves.
- `.claude/settings.json` goes through `_owned` instead of `_entry`: a differing settings file is an update only while its sha256 equals its record in .earned-green/setup-manifest.json. Edited since recorded, or differing with no record: a conflict whose reason ends "; no Claude hook files are planned", with the old hand merge note. With a settings conflict no hook file is planned (unchanged); with a settings update the hook files are planned.
- `--install-hooks`: the refusal text is now the conflict reason plus "; nothing is written." and the merge note. Settings Earned Green wrote and nobody edited are refreshed, not refused.
- Each CI and security template goes through `_owned` with its records: update while it hashes to its record; otherwise a conflict with the hand merge note "Keep ...; compare it with Earned Green's awbp/templates source for T.. and take what you need by hand, or move it aside and run the setup again to get Earned Green's copy."
- Pointer block: unchanged (managed=True, always refreshed in place, not recorded). Setup manifest: unchanged (managed=True).
- Module docstring (hooks, ci, refresh rule, update), MANIFEST_NOTE and the `_entry` docstring updated to the new rule.

Effect: a repository whose eg-required.yml is the unedited 0.7.4 copy (recorded in its setup manifest) now gets the fixed template as an update. A repository set up before the manifest existed still sees a differing settings or CI file as a conflict once (no record); moving it aside and running the setup again restores Earned Green's copy and records it.

CLI and eg_repo_setup: both call the same `plan()`, so the plan is the same; test_repo_setup checks it on two new cases (below).

### Not changed, for the next round

- awbp/mcp_server.py, eg_repo_setup description, still says update is "Earned Green's own block, or a hook file nobody edited since the setup manifest recorded it". I changed it, saw it drift five claims of tool-mcp-server (their section is the whole TOOLS list), and put it back because I own only four cards. Proposed text for whoever owns tool-mcp-server (then ack it): "create, update (Earned Green's own block, or a settings, hook, pre-push or CI file nobody edited since the setup manifest recorded it, refreshed), same, or conflict."
- tools/init.ps1 help text (live Stable, not edited). It has no paragraph on the setup manifest (the one fix-W1 describes is not in the file now), and two sentences are now wrong. Proposed text for the next release:
  - Replace "A <repo>/.claude/settings.json that already exists and differs from what would be written is never overwritten (the hand merge rule)." with "A <repo>/.claude/settings.json that already exists and differs from what would be written is never overwritten unless it is Earned Green's own copy that nobody edited (see the setup manifest below); otherwise it is kept (the hand merge rule)."
  - Replace "An existing file is never overwritten." (CI paragraph) with "An existing file that differs is kept unless it is Earned Green's own copy that nobody edited."
  - Add a paragraph: "The setup manifest: init writes .earned-green/setup-manifest.json last, with the Earned Green release and the sha256 of each file it wrote (the pointer files excepted). On a later run .claude/settings.json, a Claude/hooks/ file, the pre-push hook or a CI template that differs from the current template is refreshed only while it still hashes to its record, so nobody edited it. A file edited since then, or one that differs with no record (a repository set up before the manifest), is kept as a conflict with a note on what to merge by hand; move it aside and run init again to take Earned Green's copy."
- Release notes for the next release should add: settings and CI templates follow the same refresh rule as the hooks.

## 2. Cards (only these four files)

All four: statuses kept, last_review 2026-10-04, `python -B awbp/awbp.py knowledge ack <id>` run after re-reading each section (exit 0).

tool-repo-setup
- summary: names the setup manifest and the refresh rule (298 characters; the limit is 300).
- do[1]: the manifest is written last; to take Earned Green's copy of a conflicting file, move it aside and run again.
- limits[0]: rewritten to the rule (pointer block always; settings, hook, pre-push, CI only while they hash to their record; edited or unrecorded is a conflict; no hook files with a settings conflict; --install-hooks exit 1).
- claims[1]: text now says release 0.7.4 and drops "different existing settings are never overwritten" (no longer true for an unedited recorded copy); quote kept.
- claims[5] (managed), [6] (hook files, its quote was gone), [7] (settings conflict), [8] (--install-hooks), [9] (CI, its quote was gone): rewritten with quotes from the code as it is.
- New claims 17 to 22: `_owned` update rule, edited reason, no record reason, MANIFEST_PATH, pointer files not recorded, manifest written last.

tool-bootstrap-init
- summary: adds the setup manifest and "refreshes only Earned Green files nobody edited".
- limits[0]: what init writes now includes .earned-green/setup-manifest.json; the refresh rule replaces "every file in Claude/hooks/ even when edited there".
- claims[8]: text in the past tense for release 0.7.4 (quote kept). claims[19], [20]: rewritten to `_owned` (the update rule; an edited file is kept). New claims 22, 23: MANIFEST_PATH, manifest written last.

tool-eg-ci-workflow
- limits[0]: SAST and migration skip with a notice and pass when T3 or T18 is absent; an incomplete T3 set, or migrations-paths without T18, fails.
- limits[2]: secrets scanned twice, gitleaks always and Earned Green's secret_scan.py --diff when the Earned Green checkout step ran.
- do[1]: three steps need earned-green-repository, earned-green-ref and EG_READ_TOKEN (Earned Green's secret scan, test integrity, red on base); configured but not checked out fails.
- New claims 10 to 17 quote awbp/tests/test_ci_templates.py `_optional_steps` (a .yml source would be hashed as a whole file and warn).

tool-secret-scan
- limits[0]: "The CI template runs gitleaks, not this scanner." replaced: it always runs gitleaks and runs this scanner (--diff) when its Earned Green checkout step ran.
- do[1]: "Exit 1 means a blocking value or a broken allowlist" (the re-audit's low finding).
- claims[5]: now quotes awbp/tests/test_secret_scan.py `test_cli` "CLI: a broken pattern file exits 2 and says the scan could not run". The re-audit suggested the docstring line "Exit 2: the scan could not run"; that line is in the module docstring, which only a whole-file claim can quote (a warning), so I used the test that shows exit 2.
- claims[12]: now quotes the whole second line of the fingerprint docstring ("the first 12 hex digits of its sha256..."); new claim 16 quotes the return line for the first 4 characters and the length.
- New claims 17 to 19: a broken allowlist exits 1 (test), CI runs this scanner with --diff, gitleaks kept.

knowledge check after: 247 cards, 59 problems, all "generated" (out of date files; not built, as told); 0 broken, 0 drift, 0 warnings.

## 3. Tests

awbp/tests/test_repo_setup.py: 166 passed, 0 failed (was 135; bundle case SKIP as before, because the checkout's generated files are out of date).
- New `test_settings_and_ci_refresh`: settings matching their record refresh and hook files are then planned; a CI template matching its record refreshes to the current template; both re-recorded; --install-hooks does not refuse unedited recorded settings; edited settings: conflict, reason says edited and no hook files, hand merge note, no hook files planned; edited CI file: conflict with the awbp/templates note; edited files keep their old record; --install-hooks with edited settings refuses; differing with no record: conflicts; a CI file described by sha256 only that matches its record refreshes; the pointer block stays managed and unrecorded; real folder: older unedited settings and workflow planned as updates, apply refreshes them, planning again is all same, an edited workflow is a conflict and kept by apply.
- `test_cli_and_tool_agree`: two new cases, "after-setup-older-settings-and-ci" (both updates) and "after-setup-ci-edited" (conflict); CLI and tool give the same plan_hash, rows, content and notes, and neither writes.
- Helper `_record_old` puts an older copy in a folder and records it in its manifest.

awbp/tests/test_ci_templates.py: 246 passed (semgrep, bandit SKIP as before). test_mcp_server.py: 139 passed. test_mcp_parity.py: 135 passed.

python -B awbp/tests/run_all.py: 122 rows, 113 PASS, 7 SKIP, 2 FAIL; suite checks 6111 passed, 0 failed. The two FAIL rows: "awbp knowledge check" (generated lines only) and "tracked files" (awbp/tests/test_test_command.py not tracked by git; not from this change, also in fix-W1).

## Bug-backs (fix-refresh-bugback.py, each on a copy of awbp with Claude/, Knowledge/ and the Runtime manifest)

6 of 6 caught by test_repo_setup.py:
1. settings keep the old rule (records ignored): 8 failing checks.
2. CI templates keep the old rule: 7.
3. settings refreshed even when edited: 12.
4. CI templates refreshed even when edited: 6.
5. a refreshed settings file plans no hook files: 1.
6. a settings conflict no longer says no hook files are planned: 1.

## Files changed

- awbp/repo_setup.py
- awbp/tests/test_repo_setup.py
- Knowledge/data/cards/tool-repo-setup.json
- Knowledge/data/cards/tool-bootstrap-init.json
- Knowledge/data/cards/tool-eg-ci-workflow.json
- Knowledge/data/cards/tool-secret-scan.json
- workstreams/2026-10-03-review-and-security/artifacts/fix-refresh-bugback.py (new)
- this log (new)

awbp/mcp_server.py was edited and put back byte for byte to the same text (see above).

## Left

- eg_repo_setup description wording (needs the tool-mcp-server owner to ack).
- init.ps1 help text and release notes (next release).
- knowledge build (generated files), not run as told.
