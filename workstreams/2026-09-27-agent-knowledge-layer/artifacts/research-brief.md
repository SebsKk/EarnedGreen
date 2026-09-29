# Research brief: agent knowledge layer (cards + stdlib MCP server)

All sources accessed 2026-09-27. "UNVERIFIED" = not confirmed from a primary source.

## 1. MCP specification

- Current protocol version is **`2026-07-28`**; previous is `2025-11-25`. [Versioning](https://modelcontextprotocol.io/specification/versioning)
- 2026-07-28 is **stateless**: the `initialize` handshake is removed; each request carries `_meta` keys `io.modelcontextprotocol/protocolVersion` and `.../clientCapabilities`; servers MUST implement `server/discover`; all results carry required `resultType` (`"complete"`). [Changelog](https://modelcontextprotocol.io/specification/2026-07-28/changelog)
- Unsupported version in the modern era: error code `-32022`, `data: {supported:[...], requested}`; client retries with a supported one. [Versioning and compatibility](https://modelcontextprotocol.io/specification/2026-07-28/basic/versioning)
- Legacy (initialize) negotiation: if server supports the requested version it MUST echo it; otherwise it MUST reply with another version it supports (SHOULD be its latest); client SHOULD disconnect if it cannot use that. [Lifecycle 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/lifecycle)
- Dual-era stdio clients probe with `server/discover`; **any other error or a timeout means "legacy"** and they fall back to `initialize`. Fallback MUST NOT key on one error code. "Legacy client + modern-only server" fails. [stdio transport](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/stdio)
- Changes since 2024-11-05 that matter: tool **annotations** added in 2025-03-26 ([changelog](https://modelcontextprotocol.io/specification/2025-03-26/changelog)); **structured output** (`outputSchema`, `structuredContent`), `resource_link` content, `title` fields in 2025-06-18 ([changelog](https://modelcontextprotocol.io/specification/2025-06-18/changelog)).
- `ToolAnnotations`: `title`, `readOnlyHint`, `destructiveHint`, `idempotentHint`, `openWorldHint`; all default false; clients MUST treat them as untrusted unless the server is trusted. [Schema](https://modelcontextprotocol.io/specification/2026-07-28/schema), [Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- Tool names SHOULD be 1 to 128 chars from `A-Z a-z 0-9 _ - .`; tools/list SHOULD be deterministic order. If `outputSchema` is given, server MUST conform; a tool returning `structuredContent` SHOULD also return the serialized JSON as a text block. [Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- Errors: unknown tool / malformed request = JSON-RPC error (e.g. `-32602`); validation and business errors = result with `isError: true`, which clients SHOULD show the model for self-correction. [Tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- Prompts are **user-controlled**, "for example, as slash commands"; invalid name or missing args = `-32602`. [Prompts](https://modelcontextprotocol.io/specification/2026-07-28/server/prompts)
- Resources are application-driven; `resources/list`, `resources/read`, `resources/templates/list` (RFC 6570 `uriTemplate`); custom URI schemes allowed; annotations `audience`, `priority` (0 to 1), `lastModified`. Not-found is now `-32602` (clients SHOULD also accept old `-32002`). [Resources](https://modelcontextprotocol.io/specification/2026-07-28/server/resources)
- Pagination: opaque `cursor` in, `nextCursor` out on all list methods. [Schema](https://modelcontextprotocol.io/specification/2026-07-28/schema)

**Implication:** stay on the legacy handshake for now (both clients use it by default, see 3 and 4) but answer `initialize` by echoing any version we support and otherwise returning our latest; add `2025-06-18`/`2025-11-25` support so annotations and `structuredContent` are in-version. Return a JSON-RPC error (not silence) for unknown pre-initialize methods such as `server/discover`, so dual-era clients fall back fast. Dual-era support is a later, optional step.

## 2. Anthropic guidance on tools for agents

- "Writing effective tools for agents" (Ken Aizawa, 2025-09-11): consolidate into fewer high-impact tools; namespace by service and resource (prefix vs suffix choice had "non-trivial effects" in their evals); return high-signal, natural-language fields instead of `uuid`/`mime_type`-style IDs; offer a `response_format` enum (their example: concise 72 tokens vs detailed 206); paginate, filter, truncate with sensible defaults; truncation and error text should steer the agent to narrower calls; errors should be "specific and actionable", not opaque codes or tracebacks; unambiguous parameter names (`user_id`). [Post](https://www.anthropic.com/engineering/writing-tools-for-agents)
- "Effective context engineering" (2025-09-29): smallest set of high-signal tokens; keep lightweight identifiers and load just in time; Claude Code's hybrid of up-front CLAUDE.md plus grep/glob. [Post](https://www.anthropic.com/engineering/effective-context-engineering-for-ai-agents)
- "Advanced tool use" (2025-11-24): on-demand Tool Search (regex/BM25) raised Opus 4 tool selection 49% to 74% and Opus 4.5 79.5% to 88.1%; tool use examples 72% to 90% on complex parameters. [Post](https://www.anthropic.com/engineering/advanced-tool-use)

**Implication:** a small tool set (`eg_find_guidance`, `eg_get_card`, `eg_list_cards`, `eg_check_plan`) with consistent prefix; default responses return card id + one-line rule + why-it-applies, with `detail="full"` opt-in; an empty or overbroad query returns an actionable hint (e.g. "add a concern tag; valid concerns: ...").

## 3. Claude Code

- Register stdio at user scope (stored in `~/.claude.json`): `claude mcp add --transport stdio --scope user earned-green -- python <path>\server.py`. Scopes: `local` (default, `~/.claude.json` under the project path), `project` (`.mcp.json`), `user`. Env: `--env KEY=value` (put another option between `--env` and the name). JSON form: `claude mcp add-json <name> '<json>' --scope user`. [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- Output: warning above 10,000 tokens, cap 25,000 by default (`MAX_MCP_OUTPUT_TOKENS`); per-tool override via `_meta["anthropic/maxResultSizeChars"]` up to 500,000 chars. Startup timeout `MCP_TIMEOUT` (ms). [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- Tool search defers tool definitions; only tool names and **server instructions** load at start. Each tool description and server instructions are truncated at 2,048 chars by default. [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- Protocol: v2 runtime (MCP TS SDK 2.0) supports 2026-07-28 but only asks HTTP servers; stdio stays on the earlier handshake unless `MCP_PROTOCOL_NEGOTIATION=auto`. [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- **MCP prompts become slash commands**: listed as `/servername:promptname (MCP)`; `/mcp__servername__promptname` also works; args are whitespace-split, one token each. [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- **Resources can be @-mentioned**: `@server:protocol://resource/path`; Claude Code also gives the model list/read resource tools. [Claude Code MCP](https://code.claude.com/docs/en/mcp)
- Skills: user skills at `~/.claude/skills/<name>/SKILL.md`; `.claude/commands/*.md` still works but is merged into skills. Frontmatter: `name`, `description` (+`when_to_use`, combined cap 1,536 chars), `argument-hint`, `disable-model-invocation`, `allowed-tools`; `$ARGUMENTS`, `$0`. Keep SKILL.md under 500 lines; link `reference.md` files loaded on demand. [Skills](https://code.claude.com/docs/en/skills)
- Progressive disclosure: name+description, then SKILL.md body, then linked files (2025-10-16). [Agent Skills post](https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills)
- Windows: the current page has no native-Windows `cmd /c` note (it appeared in older versions). UNVERIFIED whether any Windows wrapper is needed for a `python` command; test locally.

**Implication:** an MCP prompt `check` gives `/earned-green:check` in Claude Code for free, but whitespace-split args cannot carry a plan, so the prompt should tell the model to pass the current plan from the conversation to `eg_check_plan`. Put "when to call us" in the first lines of server instructions.

## 4. OpenAI Codex CLI

- Config in `~/.codex/config.toml` (or trusted-project `.codex/config.toml`). [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp.md?surface=cli)
- CLI: `codex mcp add earned-green --env KEY=VALUE -- python <path>/server.py`; `codex mcp list`; `/mcp` in the TUI. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp.md?surface=cli)
- TOML:
  ```toml
  [mcp_servers.earned-green]
  command = "python"
  args = ["<path>/server.py"]
  startup_timeout_sec = 10   # default 10
  tool_timeout_sec = 60      # default 60
  default_tools_approval_mode = "writes"  # prompts only for tools not marked read-only
  [mcp_servers.earned-green.env]
  EG_ROOT = "<path>"
  ```
  Other keys: `env_vars`, `cwd`, `enabled`, `required`, `enabled_tools`, `disabled_tools`, `tools.<tool>.output_token_limit`. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp.md?surface=cli)
- Codex reads the `instructions` field from initialization; keep the first 512 chars self-contained. [Codex MCP](https://learn.chatgpt.com/docs/extend/mcp.md?surface=cli)
- **MCP prompts: not supported as slash commands.** The docs list no prompt support and [issue #5059 "Feature request: MCP prompts support"](https://github.com/openai/codex/issues/5059) is still open (updated 2026-09-27). Resources: the model appears to get a `list_mcp_resources` tool ([issue #11264](https://github.com/openai/codex/issues/11264)); official docs don't say. UNVERIFIED.
- Custom prompts (`~/.codex/prompts/*.md`, invoked `/prompts:<name>`, `$1..$9`, `$ARGUMENTS`) are **deprecated** in favor of skills. [Custom prompts](https://learn.chatgpt.com/docs/custom-prompts.md)
- Skills: user skills at `$HOME/.agents/skills/<name>/SKILL.md` (needs `name`, `description`); invoke with `/skills` or `$name`, or implicitly by description; initial list capped at 2% of context (8,000 chars if unknown); `agents/openai.yaml` `policy.allow_implicit_invocation`. [Build skills](https://learn.chatgpt.com/docs/build-skills.md)
- WSL: the CLI in WSL uses the Linux `~/.codex`, not `%USERPROFILE%\.codex`; share with `export CODEX_HOME=/mnt/c/Users/<user>/.codex` or sync. Native Windows runs in PowerShell with a Windows sandbox. [ChatGPT docs, full export](https://learn.chatgpt.com/docs/llms-full.txt), [Windows](https://learn.chatgpt.com/docs/windows/windows-sandbox.md)
- AGENTS.md: combined project docs capped by `project_doc_max_bytes` (32 KiB default). [AGENTS.md guide](https://learn.chatgpt.com/docs/agent-configuration/agents-md.md)

**Implication:** the portable "check this with Earned Green" entry point is a **skill**, not an MCP prompt: ship one `earned-green-check` SKILL.md installed to both `~/.claude/skills/` and `~/.agents/skills/` (and the WSL home if Codex runs there) that calls `eg_check_plan`. Set `readOnlyHint: true` on every tool so Codex `writes` mode auto-approves them. In WSL the server command must be a Linux path (`python3 /mnt/c/...`).

## 5. Agent-readable knowledge bases

- llms.txt: H1 name (only required part), blockquote summary, H2 link lists; an `## Optional` section marks skippable links; pages offer `.md` twins. Jeremy Howard, Sept 2024. [llmstxt.org](https://llmstxt.org/)
- AGENTS.md: "README for agents"; nearest file wins; user prompts override; stewarded by the Agentic AI Foundation (Linux Foundation). [agents.md](https://agents.md/). Claude Code reads `AGENTS.md` when no CLAUDE.md exists. [Claude Code memory](https://code.claude.com/docs/en/memory)
- Evidence on context files:
  - Gloaguen et al., ETH (2026-02-12, rev. 2026-06-23): context files did not raise task success and raised inference cost by over 20%; overviews gave no benefit; useful for non-standard practices. [arXiv 2602.11988](https://arxiv.org/abs/2602.11988)
  - Lulla et al. (2026-01, ICSE JAWs): AGENTS.md associated with 28.64% lower median runtime and 16.58% fewer output tokens, completion comparable. [arXiv 2601.20404](https://arxiv.org/abs/2601.20404)
  - Khatri (2026-07-28): 288 runs on Claude Code and Codex; context strategy did not measurably move correctness; failures were implementation skill, not missing repo knowledge. [arXiv 2607.27250](https://arxiv.org/abs/2607.27250)
  - McMillan (2026-05-11): file size, position, architecture and contradictions had no detectable effect on adherence; compliance odds fell about 5.6% per additional generated function. [arXiv 2605.10039](https://arxiv.org/abs/2605.10039)
- Metadata-first retrieval: Anthropic's progressive disclosure (skills) and on-demand tool search results (section 2) favor a small always-loaded index plus search on demand. No primary source found comparing tag-based vs full-text retrieval for rule cards. UNVERIFIED.

**Implication:** cards should carry only non-obvious, measured rules (overviews don't help); keep the always-loaded surface tiny (index line per card, server instructions, skill description) and fetch bodies on demand; since adherence decays within a session, the check should be callable mid-plan and return a short, applicable list, not the corpus. Our own measurements should decide whether concern tags beat full-text search.
