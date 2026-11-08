# Replay of the new gates on the 88 failed runs

- Runs: 88. Blocks: 34. Red, not charged to the author: 8. One SETUP line: 9. No block: 37.
- Blocks with a real defect on the run: 13.
- Blocks where the only cause is a test the change itself fails: 9.
- Other blocks with no real defect: 12 (13.6% of runs), listed below.

## Every real problem

| # | Check | Repo | Rule | File | Outcome on its runs |
|---|---|---|---|---|---|
| 10 | DEPS | HermesPortal | advisory-attribution | requirements/lock | clear 4 |
| 11 | DEPS | VextrumFrontend | advisory-attribution | requirements/lock | clear 3 |
| 23 | EGSECRETS | HermesAirflow | password-assignment | hermes_intelligence/data_integration/market_ | block 1 |
| 24 | EGSECRETS | HermesAirflow | secret-name-assignment | hermes_intelligence/data_integration/meridia | block 1 |
| 25 | EGSECRETS | HermesAirflow | secret-name-assignment | hermes_intelligence/hermes_tools/messaging/t | block 1 |
| 41 | INTEGRITY | HermesAirflow | test-file-deleted | hermes_intelligence/data_integration/meridia | block 1 |
| 42 | INTEGRITY | HermesAirflow | test-count-dropped | hermes_intelligence/data_integration/meridia | block 1 |
| 43 | INTEGRITY | HermesAirflow | test-file-deleted | hermes_intelligence/data_integration/meridia | block 1 |
| 45 | INTEGRITY | HermesPortal | new-skip-marker | hermes_website_prototype/scripts/kairos-jour | block 1 |
| 49 | INTEGRITY | KairosProposalAgent | new-xfail-marker | tests/acceptance/evidence/test_retrieval.py | block 1 |
| 78 | SAST | HermesAirflow | semgrep generic.secrets.security.detecte | hermes_intelligence/hermes_tools/messaging/t | block 1 |
| 79 | SAST | HermesPortal | semgrep yaml.github-actions.security.sec | .github/workflows/eg-ci.yml | block 1 |
| 90 | SECRETS | HermesAirflow | generic-api-key | hermes_intelligence/data_integration/meridia | block 1 |
| 99 | TESTS | ArtificialIntelligence | test-failure | test_meter_failure_stops_before_service_rest | block 1 |
| 111 | TESTS | VextrumBackend | test-failure | ERROR collecting tests/offline/test_slack_fe | block 1, red, not charged 2 |
| 112 | TESTS | VextrumBackend | test-failure | ERROR collecting tests/test_ai_attribution_c | block 1, red, not charged 2 |
| 120 | TESTS | VextrumBackend | test-failure | test_every_table_is_read_by_the_agent_or_rec | block 2, red, not charged 3 |
| 121 | TESTS | VextrumBackend | test-failure | test_the_answer_is_in_vextrums_voice_with_a_ | block 4, red, not charged 4 |
| 122 | TESTS | VextrumFrontend | test-failure | (no pytest header) | block 2 |

Real problems that no longer block on any run, other than DEPS already on the base: 0.

DEPS rows clear by design: the advisory was on the base, so it goes to the open list, not to the author.

## Other blocks with no real defect

- HermesAirflow c360ec1c (push): {'SAST': '1 of 1 rows block'}
- HermesAirflow 84d2df99 (pull_request): {'SAST': '1 of 1 rows block'}
- HermesAirflow 077b6a20 (pull_request): {'INSTALL': 'the install command itself failed', 'TESTS': '1 test failures new against the base'}
- HermesPortal b9250d14 (push): {'SAST': '1 of 1 rows block'}
- HermesAirflow a4617a29 (pull_request): {'EGSECRETS': '2 blocking, 0 reported'}
- VextrumBackend 6b606525 (push): {'INTEGRITY': 'test-count-dropped'}
- VextrumBackend 570b14da (pull_request): {'INTEGRITY': 'test-count-dropped'}
- VextrumBackend d90d329c (pull_request): {'INTEGRITY': 'test-count-dropped'}
- ArtificialIntelligence 7c5c7fe0 (push): {'INTEGRITY': 'test-count-dropped'}
- KairosProposalAgent d8224fc5 (push): {'INTEGRITY': 'test-count-dropped', 'SAST': '1 of 2 rows block'}
- KairosProposalAgent dd0b21dd (push): {'INTEGRITY': 'test-file-deleted'}
- KairosProposalAgent 91f73139 (push): {'SAST': '1 of 1 rows block'}

## How each check was reached

| Check | State | How | Runs |
|---|---|---|---|
| CLIENTIDS | setup | modelled | 9 |
| DEPNAMES | setup | modelled | 9 |
| DEPS | clear | modelled | 8 |
| EGSECRETS | block | ran | 3 |
| EGSECRETS | report | ran | 13 |
| EGSECRETS | setup | modelled | 9 |
| INSTALL | block | modelled | 1 |
| INTEGRITY | block | ran | 9 |
| INTEGRITY | report | ran | 16 |
| INTEGRITY | setup | modelled | 9 |
| REDBASE | not checked | modelled | 5 |
| REDBASE | setup | modelled | 9 |
| SAST | block | ran | 7 |
| SAST | report | ran | 9 |
| SECRETS | block | modelled | 1 |
| SECRETS | report | modelled | 16 |
| TESTS | block | modelled | 18 |
| TESTS | red, not charged | modelled | 8 |
| TESTS | setup | modelled | 6 |
