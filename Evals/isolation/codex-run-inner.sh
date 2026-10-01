#!/usr/bin/env bash
set -euo pipefail
: "${AGENTIC_MODEL:?resolved model is required}"
: "${AGENTIC_EFFORT:?reasoning effort is required}"
# Run from the sandbox's read-only run folder (/run/agentic-sandbox/codex-run-inner.sh, copied there by
# wsl-sandbox.sh), never from the writable workspace, with the workspace as its working directory.
# Runs inside wsl-sandbox.sh, which is the isolation boundary (bubblewrap, seccomp, allowlisted egress). That
# sandbox forbids new namespaces, so Codex's own bubblewrap sandbox cannot start inside it; Codex's docs say to
# use --dangerously-bypass-approvals-and-sandbox inside a container that already provides the boundary.
codex exec --ephemeral --ignore-user-config --skip-git-repo-check \
  --dangerously-bypass-approvals-and-sandbox --json -C . -m "$AGENTIC_MODEL" \
  -c "model_reasoning_effort=\"$AGENTIC_EFFORT\"" - \
  < .agentic/BENCHMARK_PROMPT.txt \
  > .agentic/provider-events.jsonl
