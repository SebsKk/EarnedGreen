# MCP protocol notes for `awbp/mcp_server.py` (server v2)

Every protocol decision in the server, with the spec page it rests on. Pages read 2026-09-27 on modelcontextprotocol.io. Tests: `awbp/tests/test_mcp_v2.py`.

## Versions served

| Era | Versions | How a client selects it |
|---|---|---|
| legacy | 2024-11-05, 2025-06-18, 2025-11-25 | `initialize`; the requested version is echoed if listed, otherwise the answer is 2025-11-25 |
| modern | 2026-07-28 | per-request `_meta["io.modelcontextprotocol/protocolVersion"]`, plus `server/discover` |

- Echo, else answer our latest: "If the server supports the requested protocol version, it MUST respond with the same version. Otherwise, the server MUST respond with another protocol version it supports." [2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle), same text in [2025-06-18](https://modelcontextprotocol.io/specification/2025-06-18/basic/lifecycle) and [2024-11-05](https://modelcontextprotocol.io/specification/2024-11-05/basic/lifecycle).
- 2025-03-26 is not offered. It is the only version that added JSON-RPC batching ([2025-03-26 changelog](https://modelcontextprotocol.io/specification/2025-03-26/changelog)); 2025-06-18 removed it ([2025-06-18 changelog](https://modelcontextprotocol.io/specification/2025-06-18/changelog)); the 2024-11-05 schema defines no batch type. So a top-level array is never valid here: it gets one `-32600` error and none of its members run.
- A dual-era server "MAY implement both behaviors"; an `initialize` request selects legacy semantics scoped to the stdio process, and a request carrying modern `_meta` is served statelessly; both may be served concurrently. [2026-07-28 versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)

## Legacy era

- Before `initialize` only `ping` and `server/discover` are answered; any other request gets `-32600` "not initialized". Clients "SHOULD NOT send requests other than pings before the server has responded to the initialize request". [2025-11-25 lifecycle](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
- Notifications (`notifications/initialized`, `notifications/cancelled`, anything) never get a response: "The receiver MUST NOT send a response." [2026-07-28 basic](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)
- `instructions` is returned in `InitializeResult` for every legacy version; the field exists in the 2024-11-05 schema (`instructions?: string`, [schema.ts 2024-11-05](https://github.com/modelcontextprotocol/modelcontextprotocol/blob/main/schema/2024-11-05/schema.ts)) and in the 2025-06-18/2025-11-25 lifecycle examples.
- `serverInfo.title` only from 2025-06-18 ("Add `title` field for human-friendly display names", [2025-06-18 changelog](https://modelcontextprotocol.io/specification/2025-06-18/changelog)).
- Resource not found: `-32002` for legacy versions ([2025-11-25 resources](https://modelcontextprotocol.io/specification/2025-11-25/server/resources)).

## Modern era (2026-07-28)

- Stateless; no handshake; every request carries `io.modelcontextprotocol/protocolVersion` and `io.modelcontextprotocol/clientCapabilities` in `_meta`. "A request missing any required field is malformed; the server MUST reject it with JSON-RPC error code -32602." [2026-07-28 basic, `_meta`](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)
- A request is treated as modern only when `_meta` holds the protocol-version key, because legacy clients may also send `_meta` (for `progressToken`, trace context).
- Unsupported version: `-32022`, message "Unsupported protocol version", `data: {supported, requested}`. [2026-07-28 versioning](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning). `supported` lists only 2026-07-28: a legacy version cannot be selected per request (legacy versions need `initialize`), so listing one would send a client round in a loop. A legacy version sent in `_meta` therefore also gets `-32022`.
- `server/discover` is implemented (servers MUST) and returns `supportedVersions`, `capabilities`, `instructions`, `_meta["io.modelcontextprotocol/serverInfo"]`. [2026-07-28 discover](https://modelcontextprotocol.io/specification/2026-07-28/server/discover). Without the `_meta` version it is malformed (`-32602`), which a dual-era client reads as "legacy" and falls back ([stdio backward compatibility](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio): "fall back on any error that is not a recognized modern error"; "MUST NOT be keyed to one specific error code").
- Every result carries `resultType: "complete"` ("The result MUST include a resultType field", [2026-07-28 basic](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)) and `_meta["io.modelcontextprotocol/serverInfo"]` (SHOULD, same page).
- `ttlMs` and `cacheScope` on `server/discover`, `tools/list`, `resources/list`, `resources/templates/list`, `resources/read` (MUST, [2026-07-28 caching](https://modelcontextprotocol.io/specification/2026-07-28/server/utilities/caching)). `server/discover` and `tools/list` are `private`: the discover `instructions` carry this machine's runnable harness command, and the tool list depends on where the server was started (outside the Earned Green checkout it leaves out the nine tools that read the checkout itself, unless `AWBP_MCP_ALL_TOOLS=1`). The three resource results are the same for every caller, so they are `public` (`_PRIVATE` and `_CACHEABLE` in `mcp_server.py`).
- `ping` was removed in 2026-07-28 ([changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) item 5), so a modern `ping` is `-32601`. A legacy `ping` still answers `{}`.
- Resource not found is `-32602` with `data.uri` ([2026-07-28 resources](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)); `-32002` MUST NOT be emitted in this version ([basic, error codes](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)).

## Field gating (per negotiated version)

| Field | 2024-11-05 | 2025-06-18 / 2025-11-25 | 2026-07-28 | Source |
|---|---|---|---|---|
| tool `annotations` | no | yes | yes | added in 2025-03-26 ([changelog](https://modelcontextprotocol.io/specification/2025-03-26/changelog)); absent from the 2024-11-05 Tool ([tools](https://modelcontextprotocol.io/specification/2024-11-05/server/tools)) |
| tool `title`, resource `title` | no | yes | yes | [2025-06-18 changelog](https://modelcontextprotocol.io/specification/2025-06-18/changelog) |
| `outputSchema`, `structuredContent` | no | yes | yes | [2025-06-18 tools](https://modelcontextprotocol.io/specification/2025-06-18/server/tools) |
| `resultType`, `ttlMs`, `cacheScope`, result `_meta` serverInfo | no | no | yes | [2026-07-28 changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog) |

- Annotations on every tool: `readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false` (plus `title`). All default to false and clients treat them as untrusted unless the server is trusted ([2026-07-28 tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
- `structuredContent` is always a JSON object (2025-06-18 and 2025-11-25 require an object; 2026-07-28 allows any value), it conforms to the tool's `outputSchema` ("Servers MUST provide structured results that conform to this schema"), and the same JSON is the text block ("SHOULD also return the serialized JSON in a TextContent block"). [2025-11-25 tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
- Only the eight knowledge tools declare `outputSchema`. The 26 capability tools (the first five, and the ones added in v2.1; all specified in `mcp_capabilities.SPECS`) return their report as text (compact JSON for most v2.1 tools); an output schema is optional. Every tool declares a strict input schema (`additionalProperties: false`), and one validator, `mcp_capabilities.validate_arguments`, checks the arguments before any tool code runs: in the worker for capability tools, in the server for knowledge tools.
- Schemas use only 2020-12 keywords (`type`, `properties`, `required`, `items`, `enum`, `additionalProperties`, `minimum`, `maximum`, `maxItems`, `minItems`, `minLength`, `maxLength`, `pattern`), the default dialect ([2026-07-28 basic, JSON Schema usage](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)). Tools with no parameters use `{"type":"object","additionalProperties":false}`, the recommended form ([tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)).
- `tools/list` is in a fixed order (SHOULD be deterministic, [2026-07-28 tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)). No pagination: the list fits in one page, so no `nextCursor` is ever returned.

## Errors

- Unknown tool, malformed `tools/call`: JSON-RPC `-32602`. Bad arguments, a missing card, unreadable knowledge data: a result with `isError: true` and an actionable message, because clients "SHOULD provide tool execution errors to language models to enable self-correction". [2025-11-25 tools](https://modelcontextprotocol.io/specification/2025-11-25/server/tools)
- No new codes are allocated; `-32020..-32099` is reserved for the spec and only `-32022` is used, with its specified meaning ([2026-07-28 basic, error codes](https://modelcontextprotocol.io/specification/2026-07-28/basic/index)).

## Transport

- One JSON-RPC message per line on stdout, nothing else on stdout; diagnostics go to stderr; the server exits when stdin reaches end-of-file. [2026-07-28 stdio](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)

## Client limits this server is shaped for (research brief, not the spec)

- Tool responses are capped at 36,000 characters (about 9k tokens) across content blocks; Claude Code warns at 10,000 tokens. By default `eg_check_plan` and `eg_find_guidance` answer with a menu of every portable card (162 lines, about 23k characters; inside the Earned Green checkout, where scope is all, 198 lines, about 28k); `eg_get_cards` with 12 cards is about 23k characters at the median, and over the cap it leaves out whole cards from the tail, named in `omitted`, with a note to ask again. The menu is the first thing dropped from a guidance answer over the cap. Capability tools keep their own 5,400-character budget. Truncation says so (`truncated: true`, `omitted` ids, a note) and still matches the output schema.
- `instructions` open with the reference-data sentence and explain `eg_check_plan` within the first 512 characters, which is what Codex relies on.
