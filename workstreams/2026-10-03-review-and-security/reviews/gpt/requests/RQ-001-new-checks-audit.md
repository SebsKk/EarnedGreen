# RQ-001: audit the new checks before they roll out to every Hermes repository

Kind: review with verdicts. Requested 2026-10-05 by the build lead.

## Why this matters

These checks will run on every Hermes product repository, in pre-push hooks and CI, on code that handles client insurance, legal and government data. The owner's goal: agents write code that is correct, secure, really tested (not only happy path tests) and does what the agent says it does. A check that passes while its defect ships is worse than no check, and a check that cries wolf gets switched off. Attack both failure modes.

Read first: `workstreams/2026-10-03-review-and-security/PLAN.md` (decisions D1 to D6 and O1 to O9; D6 means hooks never permanently block a developer), `artifacts/synthesis.md` items G3, G6, G11, G15, `artifacts/history-measurement.md`, and `findings-ledger.md`. Paths are relative to the Earned Green repository root unless they start with artifacts/ (then under the workstream folder).

## Scope

| Item | Files | Build log |
|---|---|---|
| G3 client identifier check | `awbp/client_identifiers.py`, `awbp/templates/config/client-registry.json`, `awbp/tests/test_client_identifiers.py` | artifacts/build-G3-G11.md |
| G11 dependency name check | `awbp/dependency_names.py`, `awbp/popular-packages.json`, `awbp/tests/test_dependency_names.py` | artifacts/build-G3-G11.md |
| G6 review command and G15 calibration | `awbp/review.py`, `awbp/review-lenses/`, `awbp/tests/test_review.py` | artifacts/build-G6-G15.md |
| Wiring | `awbp/pre_submit_gate.py`, `awbp/repo_setup.py`, `awbp/templates/ci/eg-required.yml`, `awbp/templates/ci/eg-ci.yml` | the logs above |
| Cards | `Knowledge/data/cards/tool-client-identifiers.json`, `tool-dependency-names.json`, `tool-review-command.json` | Knowledge/AUTHORING.md |

A fix round is running at the same time on `awbp/secret-patterns.json`, `awbp/secret_scan.py`, `awbp/templates/sast/hermes-semgrep.yml` and several cards. Leave those for RQ-002; if a file changes under you, re-read it.

## What to attack

1. Does each check catch the defect it exists for? Plant realistic violations in a copy of a real Hermes repository (outside every repository folder) and run the check the way CI runs it (`--diff` against a base). For G3: a client name in production code, a per client branch written several different ways, a client UUID. For G11: a package that does not exist, a lookalike of a popular package, a brand new package (use the registry fixture mechanism for the parts that need a fake registry). For G6: a stale record, a forged record, findings for another diff, a high finding left open.
2. Does it generalize, or is it tuned to the repositories it was built on? The G3 and G11 builder ran on 21 repositories. Pick at least three Hermes repositories it did not tune on (list them with `gh repo list Hermes-Intelligence`; clone read only into a temporary folder) and report findings per check: true issues, false alarms, could not run.
3. False alarms on ordinary code: run each check on a sample of recent ordinary changes in those repositories and count warnings and blocks that are wrong.
4. D6 and safety: can any of these block a developer outright where D6 says warn? Can a broken config, a network outage or a missing file make CI red for a reason the developer cannot fix, or make a check silently pass? Does `eg-required.yml` still run unchanged for repositories that do not set the new inputs?
5. Do the cards say only what the code does (each claim quotes shipped code or promoted files; strength and limits honest)?
6. The bug back scripts (`artifacts/build-G3-G11-bugback.py`, the bug backs in test_review.py): do they really put the bug back, and would they fail if the check were removed?

7. Closed lists judging open content (owner rule, 2026-10-05): a hand-written list of words or names is acceptable only where the set is really closed (a vendor defined key format, a checksum format, our own schema values). List every list these checks use (for example the variable names G3's client-branch detector looks for, `awbp/popular-packages.json`, the proxy header list) and say for each whether its set is closed, what breaks when an item is missing, and the general mechanism that should replace it.

## What a verdict means

One line per item: `Verdict G3: agree`, `Verdict G11: agree`, `Verdict G6: agree`, `Verdict G15: agree`, `Verdict wiring: agree`, or `disagree`. Agree means: ready to roll out to every product repository as configured (warn where D6 says warn), with no High finding open. Add the `Reviewer:` line from the protocol.

Run the suites with `py -3.11 -B awbp/tests/test_<name>.py` from the Earned Green root. No paid calls; free PyPI and npm reads are fine.
