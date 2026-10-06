# Findings from the G3 and G11 build

Local ids; merged into findings-ledger.md by the lead. Client names left out on purpose. Method: both checks read only over the last 30 days of 21 local repositories.

| Id | Repo | Finding | Sev | Owner |
|---|---|---|---|---|
| G3G11-01 | KairosProposalAgent, HermesAIMeter | hermes-ai-meter is not registered on PyPI; KairosProposalAgent lists it bare in [project].dependencies and fetches it through [tool.uv.sources] git; pip ignores uv sources, so whoever registers the name gets installed wherever pip is used (dependency confusion). ai-meter-drill and BattleVerseDemo use a direct @ git+ reference, which pip honours. Fix: direct reference, or hold the name on PyPI | medium | AI |
| G3G11-02 | HermesAirflow and meter users | meter product tags contain client names (104 of 223 HermesAirflow hits); line_pattern allow entries built; registries should list client slugs and ids, not product names | info | AI |
| G3G11-03 | HermesAirflow | per client pipelines named by client slug (DAG ids, modules, spiders, schemas, TEAM tags), about 90 hits in 30 days; block mode unusable there without exclude_paths | low | product team (Airflow): accept, exclude or rename |
| G3G11-04 | VextrumBackend | app/universe/export_xlsx.py lines 263 and 268 default the export file prefix to one client's name; today's routes pass their own prefix, a future caller relying on the default would leak it | low | product team (Vextrum) |
| G3G11-05 | VextrumBackend | demo and QA SQL and scripts select by a client slug (ddl/kairos_v1_demo_teardown.sql:41, ddl/qa_counterparty.sql, scripts/kairos_*) | info | product team (Vextrum) |
| G3G11-06 | VextrumFrontend | src/home/catalog.jsx client named catalog entries; src/i18n/en.js client prefixed keys; known client surfaces | info | product team (Vextrum) |
| G3G11-07 | HermesPortal | hard coded UUIDs in routes/daily.py:44, routes/review.py:39, db/127_daily_standup.sql; hermes_website_prototype/scripts/prepare-approved-photos.mjs:7 has a personal machine path | low | product team (Portal) |
| G3G11-08 | HermesAirflow | vextrum/src/ml/train_v37.py:52 hard codes UNIVERSE_ID | low | AI / product team |
| G3G11-09 | Earned Green | no repository has a client registry yet; setup now writes an empty one; ownership of each list is synthesis open question 3; client names that are place names fire on geography, so list slugs | info | owner decision |
| G3G11-10 | Earned Green | real repositories found 4 defects the green suites missed (uv git source treated as public, client == "-" read as a branch, trailing comments read as code, made up UUIDs reported); all fixed with tests | low | AI |
| G3G11-11 | Earned Green | cards rule-no-client-identifiers-in-code and rule-new-dependency-must-exist say no check ships; tool-pre-submit-gate, tool-eg-ci-workflow, tool-repo-setup do not mention the new checks | low | AI: next card round |
| G3G11-12 | Earned Green | pre-push is a Stable file; draft in build-G3-G11/pre-push.next (both checks warn) | info | owner (Stable release) |
| G3G11-14 | Earned Green | G11 found nothing on 30 days (132 packages); its value is a hallucinated name not yet met (SRC-52) | info | AI |
