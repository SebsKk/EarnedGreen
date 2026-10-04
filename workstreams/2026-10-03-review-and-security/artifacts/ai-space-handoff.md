# Hand-off to the AI Space session: eg_repo_setup

From: the Earned Green review and security workstream, step P4b (owner decision D5, 2026-10-04).
To: whoever owns the AI Space gateway in ArtificialIntelligence. Nothing in that repository was edited.

## What is new

The Earned Green service (awbp/eg_service.py, served from a bundle) now serves eleven tools instead of ten. The new one is `eg_repo_setup`. It answers one question: what does a repository get when it is set up with Earned Green?

* Input: a description of the person's repository that the agent sends: the relevant files that exist (AGENTS.md, CLAUDE.md and an existing git pre-push hook with their content; .claude/settings.json, the files under Claude/hooks/, pyproject.toml, requirements*.txt, alembic.ini and the CI files with content or sha256), the git hooks folder, and optionally the stack and options (no_hooks, no_ci, install_hooks, tests_dir, page).
* Output: a plan. Each file has a path, content, sha256 and an action: create, update (Earned Green's own pointer block or hook file refreshed), same, or conflict (never written, with a hand merge note). Content comes in pages that each fit one answer (about 36,000 characters); the agent calls again with page 2 and up.
* The service never writes anything. The agent writes the plan in the person's repository, after showing the person the files, and never overwrites a conflict. The tool's description says so.
* It is read only and deterministic, like the other ten: the same description and the same bundle give the same plan_hash.
* It is the same planner the clone uses (awbp/repo_setup.py; tools/init.ps1 will call it once its Stable draft is promoted), so a person gets the same files whether they set up from the AI Space or from a clone.

## What the gateway needs

The gateway already forwards eg_ tools, so nothing should need to change. Please check three things:

1. The tool list comes from `GET /tools` (cached by `content_hash`), not from a fixed list or a count of ten. A new bundle has a new content_hash, so a cached list refreshes.
2. Request bodies: a description with file contents can be large. The service accepts arguments up to 250,000 characters (body limit 1 MB). If the gateway caps request bodies lower, large AGENTS.md or CLAUDE.md files will be refused there; please allow at least that much for `POST /tools/eg_repo_setup`, or tell us the cap and we will say it in the tool description.
3. Any test on the AI Space side that expects exactly ten Earned Green tools, or the exact `eg_status` text "hosted: the read-only knowledge tools only", needs its number or text updated (eg_status now says "hosted: the read-only knowledge tools and the repository setup planner" and lists 11).

The new tool appears only when the AI Space serves a bundle built from an Earned Green checkout that has P4b in it (`knowledge bundle --out DIR`, then `--verify`). Bundles now also carry Claude/hooks/, Claude/templates/ and awbp/templates/, which the planner reads; `--verify` covers them like every other file.

## A doc line you may want

For wherever the AI Space lists the Earned Green tools:

> eg_repo_setup: plans what a repository gets when it is set up with Earned Green (the pointer block, Claude Code hooks, pre-push hook, CI and security templates). Send it the repository's relevant files; it returns every file with its content and an action. It writes nothing: your agent writes the plan locally after showing you, and never overwrites a file you changed.

## Proof on our side

* Hosted regression: the knowledge layer's hosted baseline was rerun on a bundle served locally. The only differences from P4b are the new tool's own answers, `GET /tools` (the new entry and the content hash), `GET /health` (11 tools and the content hash) and eg_status (tools listed 11 and the line above). Every other difference comes from card changes and release 0.7.3 made before P4b. Details: artifacts/build-P4b.md.
* tests: awbp/tests/test_service.py serves a real bundle and calls eg_repo_setup over HTTP; awbp/tests/test_repo_setup.py checks that the tool served from a bundle plans exactly as the checkout does.

Questions: the Earned Green workstream at workstreams/2026-10-03-review-and-security/.
