# Findings from the history measurement

Local ids; merged into findings-ledger.md by the lead. No secret values here. "In history" means gone from the current tree but kept in git history, so the credential must be revoked and replaced at the provider; no value was used or tested, so treat all as live until revoked. Method and every row: history-measurement.md.

| Id | Repo | Finding | Sev | Owner |
|---|---|---|---|---|
| H1 | HermesAirflow | Production DB password committed in ece908ccb (archive/clinical_trials/clinical_trials_analytics.py, clinical_trials_app.py), 800009ef3 (archive/events/event_explorer.py) and 5b224623a (archive/test.py, also an AWS secret key, an OpenAI key and a proxy password in comments). Removed by 9db6fb273; in history | high | Karol |
| H2 | HermesAirflow | AWS access key id and secret in clinical_trials_disease.ipynb, commit 217b57769c. Gone from HEAD; in history | high | Karol |
| H3 | HermesAirflow | OpenAI admin key (financial_management/openai.py) and Zyte org key (financial_management/zyte.py) in ce23fbd76; FTP password (system/website/dynamic_sync.py) in cb52d2f88. Removed by 90a8c4cc2; in history | high | Karol |
| H4 | HermesAirflow | OpenAI key in forums/testforum.py (082f77011); email service server token in event_monitoring/email_dispatch.py (ed81b8afb); literal default DB password in asian_forum_monitor/db.py (4cb014bae). Removed by 9db6fb273; in history | high | Karol |
| H5 | VextrumBackend | internal Slack webhook URL in f1faf7fee (kairos/routers/auth.py), 8dafe84de (kairos/routers/feedback.py, ddl/kairos_v3_additions.sql) and 3bd1091e7 (routes/product_requests.py). Removed by b826942ea; in history | high | Karol |
| H6 | VextrumBackend, VextrumDataFlow | Discord webhook URL in VextrumBackend e5d1ef8db (deploy/deploy.sh, watchdog.sh; removed by f0cefe8c2) and VextrumDataFlow 228ecc78c (pipeline/worker.py; removed by d379158a1). In history | high | Karol |
| H7 | HermesAirflow | AT HEAD: vextrum/src/ml/train_v37.py has a DB URL with a literal password to an RDS host | high | Karol |
| H8 | HermesAirflow | AT HEAD: hermes_tools/messaging/whatsapp.py has a hard coded messaging API token (last changed 06d1c71c9); secret_scan does not flag it | high | Karol |
| H9 | HermesPortal | AT HEAD: routes/data_api.py compares an x_api_key query parameter with a hard coded API key (since cb9847af9), so the key travels in URLs | high | Karol |
| S1 | HermesAirflow | AT HEAD, unverified: API key literals in fred_comodities_prices etl.py and spider.py, world_bank_listing_of_ineligible_firms/spider.py, digital_markets_act_designations/spider.py; a password literal in monitoring/nexus_health_check.py | medium | Karol |
| S2 | HermesPortal | routes/aegis.py builds SQL with f-strings and a _safe() escaper (08537cd72, 5f0c8220d); the Semgrep rule misses it because read_multiple_records is not in its method list | medium | Karol |
| S3 | HermesPortal | raw invoice title went into the Content-Disposition header (dba0c9d9c, fixed 6ff47d2e9); no check covers header injection | low | Karol |
| S4 | HermesAirflow | Algolia public search only key in north_standard/spider.py (8f4f835cf); public by design | low | Karol |
| E1 | EarnedGreen | secret_scan has no patterns for Slack or Discord webhook URLs, sk-admin keys, bare TOKEN = or *_SERVER_TOKEN names, or getenv literal defaults (7 of 13 historical secrets missed, plus H8) | medium | AI |
| E2 | EarnedGreen | hermes-sql-built-from-strings: 0 catches, false alarms on 6 of 60 clean changes (safe asyncpg queries); narrow to caller controlled values or keep as a warning | medium | AI |
| E3 | EarnedGreen | no Hermes SAST rules for JS or HTML (the one injection defect, the Portal XSS 4a9366a0c, was in HTML); the public packs CI loads were not measured | medium | AI |
| E4 | EarnedGreen | env-file-secret flags the placeholder change-me-in-production in ArtificialIntelligence backend/.env.example | low | AI |
| E5 | EarnedGreen | the personal data rule blocks company domain emails in tests and fictional mock emails; repos need .agentic/personal-data.json when the check is installed | low | AI |
| E6 | EarnedGreen | red_on_base in bug fix mode would fail 60 of 63 historical fixes, which carry no test | info | AI |
| E7 | ArtificialIntelligence | red_on_base sent the backend Python tests to the npm runner; needs --project-dir backend | low | AI | fixed 2026-10-05 (37b4e55 working-directory input) |
