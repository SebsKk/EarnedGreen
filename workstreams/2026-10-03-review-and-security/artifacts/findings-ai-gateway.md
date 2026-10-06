# Findings from the AI platform gateway and tenant tests

Local ids; merged into findings-ledger.md by the lead. Details in ai-gateway-tests.md.

| Id | Date | Repo | Finding | Found by | Sev | Owner | Status |
|---|---|---|---|---|---|---|---|
| AIG-1 | 2026-10-05 | ArtificialIntelligence | GET /v0/space/status always answered 500: routes/space.py status() returned spend.coverage(), an async method, without await. No data exposed | test_gateway_t7.py::test_the_status_route_answers | low | AI | fixed on branch eg/gateway-tests (await added); verify in CI |
| AIG-2 | 2026-10-05 | ArtificialIntelligence | logs have no redaction filter (T6); the canary passes only because no current log line carries a key; one added line would store a provider key | log canary bug-back | low | AI | open |
| AIG-3 | 2026-10-05 | ArtificialIntelligence | an approval can give more Evaluations access than the agent asked for: connections.approve ignores the requested scope (asked read, granted run), against SRC-41 minimal scopes | cross person test | low | AI (owner decision) | open |
| AIG-4 | 2026-10-05 | ArtificialIntelligence (Evaluations engine) | any operator can enable or pause anyone's schedule (schedules.mjs setEnabled checks the role only); a re-enabled schedule runs and spends under its owner's identity | cross person test | low | Evaluations owner (decision) | open |
| AIG-5 | 2026-10-05 | ArtificialIntelligence | GET /v0/space/search puts the search text in the URL query, so it reaches proxy and server access logs (the app logs none of it) | route review | info | AI / Karol (proxy logs) | open |
