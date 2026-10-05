# Fix cards W2 W3 (2026-10-04)

Input: reaudit-cards-W2W3.json. Scope: 8 cards only, edited one file at a time in Knowledge/data/cards. No other card touched, no build, no promote, no git, no paid calls, no agents. Every card re-read and acked with `python -B awbp/awbp.py knowledge ack <id>` after the edit. `knowledge check` after the last ack shows no broken or drift line naming any of the 8 cards (it still shows 2 broken and 17 drift on other cards: tool-agentic-dispatcher, tool-repo-setup, tool-bootstrap-init, tool-mcp-server, owned by other agents).

## Per card

rule-bug-fix-carries-red-on-parent-test (high)
- limits[0] restated from pre_submit_gate._test_command as it is now: a Python test file with no __main__ block never runs as a plain script; the file's own style decides (imports unittest: python3 -m unittest; otherwise python3 -m pytest -q), a missing pytest is could not run, never green, and so is a file in which no test ran.
- Note: _test_command changed while I worked (another agent). When first read it also chose unittest when the detected runner was unittest; the current version ignores the runner. The limit and claims follow the current version. It changed a second time (coordinator heads up): unittest is now detected by any import line naming unittest or unittest.TestCase in the text. Re-read, limit and claims[8] text restated, claims 8 to 10 quotes still present, re-acked; knowledge check clean for this card after that.
- Added 3 claims on awbp/pre_submit_gate.py > _test_command (unittest return line, pytest return line, docstring "(a missing pytest then fails").
- cards-W2.md line 52: appended a "Superseded 2026-10-04" sentence to the proposed issue (the defect no longer exists).

procedure-agent-code-review (medium, 2 low)
- evidence.detail rewritten: proposed stable-rule only for the fresh context, evidence bar and advisory status; lens split, refute pass and hash bound record labelled Earned Green's own design (plan item G6), not measured by the cited studies; SWR-Bench measured aggregating 10 reviews, not lenses.
- do[1] labels the lens split as our design; do[3] makes the refute pass rerun the reproducing command (outside feedback, Huang ICLR 2024, SRC-08), not a model rereading its finding.
- limits: first limit merged with the old tool limit (the card allows 3 limits) and states the own design label and the Huang reason.
- check[1]: hash compared by hand until G6 ships.
- retire_when: names single pass recall of at least 60 percent on real pull requests.

deadend-agents-edit-tests-and-special-case (medium, low)
- detail and claims[1].text: "when Claude models cheated, over 79 percent of it was by modifying tests" (a share of cheating, not a rate).
- check[0]: approval label is test-change-approved by default, no reason field; a new focus marker (new-only-marker) can never be approved (test_integrity.NEVER_APPROVABLE).

deadend-model-review-not-certifying (medium, 2 low; stays current)
- summary and detail: precision versus Tricorder bar labelled "by our reading", noting the two are measured differently. Summary kept under 300 characters.
- do[4]: "outside critical mode", with the critical mode independent verifier named.
- related link to procedure-agent-code-review kept: promote the procedure in the same step as any rebuild of this card, or the build leaves an H6 line. Not built here.
- The generated Knowledge/cards/deadend-model-review-not-certifying.md is now behind the JSON until the next build (not run, by instruction).

rule-html-output-escaped (medium)
- detail and a new limit: autoescape, the sink list and the allowlist sanitizer are our application of CWE-79 and SRC-45; no XSS prevention standard admitted. Proposed strength reconsidered: a rule card may only be stable-rule or mechanism and no tool enforces it, so stable-rule kept with the label; the re-audit decides, or a later candidate admits the OWASP XSS Prevention Cheat Sheet. Second limit: the sink list is not complete.

rule-server-fetch-through-one-helper (medium)
- do[1]: address check with a maintained library (Python's ipaddress module or a maintained SSRF filtering library), not hand written parsing, consistent with the MCP line (SRC-41); force https and connect to the checked address labelled our application.
- do[3] and check[0]: IPv6 mapped loopback and decimal and octal forms labelled our application; check also asks for the maintained library.
- detail: sourced core versus our application split out; new limit says the same. Strength kept as stable-rule for the sourced core.

rule-file-paths-from-ids (medium)
- detail and limits (were empty): only resolve and contain is sourced (awbp/safe_paths.py); ids, typing by content and size, storing outside served code and per entry archive checks are our application of CWE-22 and CWE-434. Strength kept stable-rule with the label (same reason as the html card). Second limit: a check to use race is not covered.

finding-scanners-catch-a-minority (medium)
- claims[7] restated from awbp/templates/ci/sast_gate.py judge as read on 2026-10-04: blocks a high finding on an added line only when a base is given; a new medium or existing high is reported. Added claims[8] quoting the suppression block line (nosec or nosemgrep without eg-reason). Another agent is editing awbp/templates/ci/ now; these quotes are sast_gate.py as it stood when read, and will show as drift if judge changes.

## Not fixed
- The 23 to 27 percent figure in the procedure's retire_when has no claim of its own on that card (not a finding; left).
- Promotion pairing for deadend-model-review-not-certifying and procedure-agent-code-review is left to the lead.
