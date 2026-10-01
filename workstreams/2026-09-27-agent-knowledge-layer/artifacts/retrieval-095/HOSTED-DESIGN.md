# Earned Green hosted on the AI platform: design for approval

## Revision, 2026-10-01 (supersedes "Design" points 3 to 5 and phases P3 to P5 below)

Measured since approval: embeddings added nothing (hybrid 38/63 against BM25 42/63 in the top 30), and the agent
judging the whole catalogue (v12) beat every search (TUNE 0.839, dev 0.903). Owner direction: engineers connect
through the AI Space's own connection, one sign-in to the Space and nothing else.

- Retrieval: the catalogue (`eg_catalogue`, paged), with `eg_retrieve` (BM25) for word search. No embeddings, no
  paid calls, no budget.
- Serving: one Space MCP endpoint and one sign-in for every AI Space tool; Earned Green's tools appear behind it
  as `earned_green__<tool>` (AI Space session proposal, being settled with Sebastian; no URL until confirmed).
  The Space backend forwards to `awbp/eg_service.py`, a loopback JSON service started inside a verified
  bundle, with no auth of its own.
- Bundle: `knowledge bundle --out DIR` (cards, serving code, release, the recorded knowledge check, every file
  hashed; built only from a clean check) and `--verify DIR` before a host swaps it in; built on every push to
  master by `.github/workflows/earned-green-bundle.yml`, dispatch off until ingest is confirmed.
- Registry: draft entry in `../hosted/registry-draft/` (Evaluations as template) for the AI Space session to
  review; code_paths and the connector id open until the connection is settled.

Status: P3 built and tested (test_bundle.py, test_service.py; CI steps run on Linux in WSL); P4 waits for the
connection decision (then the platform side: ingest, forwarding, admission); P5 docs follow the confirmed URL.

Owner decision 2026-10-01: the Earned Green MCP server is hosted on the AI platform (ArtificialIntelligence);
the EarnedGreen repo is the research repo, and its changes reach the hosted tool. Retrieval uses embeddings,
computed centrally, simply, for everyone.

## What the platform already has (reuse, build nothing parallel)

- A hosted MCP server pattern: Evaluations, Streamable HTTP, behind the FastAPI gateway at
  ai-api.hermesintelligence.com/v0/evaluations/machine/mcp, per-user bearer tokens (Workbench > Agent
  connections, scoped, expiring), access tied to staff account and role.
- Hybrid search: backend/app/space/search.py (BM25F plus OpenAI text-embedding-3-small cosine, fused by rank),
  vectors cached on disk by content hash, a monthly budget cap (budget.py).
- Metering: HermesAIMeter installed by the deploy at a pinned version; scope(product=...) per call.
- Admission: registry/tools/<id>/ with tool.json, docs, guidelines, requirements, search-eval questions;
  CI and the deploy refuse a registry that fails admission.

## Design

1. Source. EarnedGreen stays the research repo and the single source of truth. A CI job in EarnedGreen,
   on every push to master, builds a versioned knowledge bundle (current cards, situations, concerns, the
   release, a content hash) and tells the platform a new bundle exists (repository dispatch).
2. Ingest. The platform deploy fetches that bundle by commit and validates it (knowledge check at 0 problems,
   schema, size) before swapping it in; a bad bundle is refused and the previous one keeps serving.
3. Retrieval. Hybrid, on the server: Earned Green's own BM25 over situations and card text, plus
   text-embedding-3-small cosine over the same, fused with reciprocal rank fusion, top 30. Situation vectors
   are computed once per bundle (about 1,750 short strings, cents), cached by content hash; query vectors per
   call (4 to 10 short strings). Every embedding call is metered (product to be named on the Portal workflow
   page) and under the platform budget cap. If the embedding provider fails, retrieval falls back to BM25 and
   says so in the answer.
4. Serving. A new hosted MCP endpoint, /v0/earned-green/machine/mcp, with the same tokens and access rules as
   Evaluations; the read-only Earned Green tools (eg_retrieve first, eg_get_cards, eg_status and the rest of
   the read-only set). The local stdio server stays as an offline fallback with BM25 only.
5. Agent side. One connector line for Claude Code and Codex; the skill and server instructions keep the
   two-step flow (queries, then a yes/maybe/no mark per card), opening yes cards and at most two maybes, since
   v11 measured maybe cards at 68 to 80 percent irrelevant.
6. Measurement. The TUNE and CONFIRM protocol is unchanged; the eval harness calls the same hybrid retrieve
   function the server runs (the embedding calls are paid and metered, so they need the owner's budget first).

## Phases (each ends with a done check)

- P1 Hybrid retrieval in Earned Green, behind a provider interface (BM25 only by default). Done: tests green,
  deterministic with a recorded embedding fixture, no paid call in tests.
- P2 Measure v12 on TUNE and dev with real embeddings. Needs: owner budget for embedding calls (estimate below).
  Done: bars report; stop rule applied.
- P3 Bundle build and dispatch in EarnedGreen CI. Done: a push produces a validated bundle.
- P4 Platform tool: registry entry, ingest, hosted MCP endpoint, metering, admission green. Done: a staff
  token reaches eg_retrieve from Claude Code and from Codex.
- P5 Docs and onboarding: README, Setup, START-HERE point to the hosted endpoint; stdio documented as offline.

## Costs and open decisions

- Embedding cost: text-embedding-3-small is priced per token; the bundle is under 100k tokens (one-off per
  change, well under one US dollar), each query set a few hundred tokens. A TUNE plus dev run is about 34 tasks
  times about 8 queries: a few cents. Budget asked: 5 US dollars for P2.
- Product name for metering: which Portal workflow product pays (suggest "Earned Green").
- Bundle source: master (every research change goes live) or the last promoted Stable release (only promoted
  changes go live). Recommendation: master for cards, since cards already carry status rules (only current
  cards are served), and Stable for the rules the cards quote.
