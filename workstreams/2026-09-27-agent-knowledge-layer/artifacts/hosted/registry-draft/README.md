# Earned Green on the AI Space: registry entry draft

## Ready for the branch (2026-10-01)

Final shape per the AI Space session (gateway built, uncommitted until Sebastian pushes) and the owner (domain
Best Practices): `tool.json` with `"mcp": {"kind": "json-tools", "url_setting": "EARNED_GREEN_SERVICE_URL",
"tool_prefix": "eg_"}`, code_paths on the AI Space deploy files, no connectors (with the reason), the new domain
in `domain-addition.json` (append to registry/domains.json), five questions in `search-eval-additions.json`
(append to registry/search-eval.json `questions`).

Checked on a scratch copy of ArtificialIntelligence's working tree (the real tree untouched): `python -m
app.space.admission --base origin/master` passes, 0 blocking, 0 to check, earned-green named as the new tool;
`python -m app.space.searcheval` 90% top-3 on 48 questions (88% on 43 without Earned Green; all five Earned
Green questions answered; the one remaining miss is an Evaluations question that already missed before).
Branch name: Sebastian's call.

A draft of `backend/app/space/registry/tools/earned-green/` for the ArtificialIntelligence repository, written
from the Evaluations entry and `registry/ADMISSION.md` (rules R2 to R11), for the AI Space session to review.
Nothing here is in ArtificialIntelligence yet: the owner opens the branch.

## Connection, as of 2026-10-01 (AI Space session; uncommitted until Sebastian pushes)

- The Space MCP address: `https://ai-api.hermesintelligence.com/v0/mcp` (backend/app/routes/mcp.py). Today it
  serves only Evaluations' tools; listing and forwarding other services' tools by name is not built yet.
- The repo connector: `hermes-ai-space`, shipped in ArtificialIntelligence (.mcp.json, .codex/config.toml,
  .claude/settings.json with a SessionStart hook, scripts/agents/connect.sh adding it user-wide for Claude Code
  and Codex). Earned Green's tools keep their `eg_` names, which cannot collide with Evaluations'.
- The AI Space session sends the exact contract the loopback service must answer once forwarding is built;
  `awbp/eg_service.py` is adapted to it then.

## Open until the connection is confirmed (AI Space session with Sebastian)

- `code_paths`: where the platform keeps the Earned Green service and its bundle. Shown as
  `TODO` entries; admission requires each pattern to match a file, so they are filled in on the branch.
- `connectors`: the Space MCP connector's id (one endpoint for the whole Space, tools named
  `earned_green__<tool>`), not yet created. Shown as `TODO-space-mcp`.
- Search questions: the five in `search-eval-additions.json` go into `registry/search-eval.json`.

## What EarnedGreen already provides for it

- `knowledge bundle --out DIR` and `--verify DIR` (awbp/knowledge.py): the served bundle, every file hashed,
  built only from a clean knowledge check; tests in awbp/tests/test_bundle.py.
- `awbp/eg_service.py`, inside every bundle: the ten read-only knowledge tools over loopback HTTP
  (GET /health, GET /tools, POST /tools/<name>), no auth of its own, refuses a non-loopback address and a bundle
  that does not verify; tests in awbp/tests/test_service.py.
- `.github/workflows/earned-green-bundle.yml`: builds and verifies the bundle on every push to master and keeps it
  as an artifact; the dispatch to the platform is off until ingest is confirmed.
