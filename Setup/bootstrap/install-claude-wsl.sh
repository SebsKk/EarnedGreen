#!/usr/bin/env bash
set -euo pipefail
mkdir -p "$HOME/.local"
if ! "$HOME/.local/bin/node" --version >/dev/null 2>&1 && ! command -v npm >/dev/null 2>&1; then
  echo "npm is needed once to install Node into ~/.local and was not found. Install it first," >&2
  echo "e.g. sudo apt-get install -y npm (Debian/Ubuntu), then run this script again." >&2
  exit 69
fi
if ! "$HOME/.local/bin/node" --version >/dev/null 2>&1; then
  npm install -g --prefix "$HOME/.local" n
  N_PREFIX="$HOME/.local" "$HOME/.local/bin/n" lts
fi
export PATH="$HOME/.local/bin:$PATH"
version="$(npm view @anthropic-ai/claude-code dist-tags.latest)"
npm install -g --prefix "$HOME/.local" "@anthropic-ai/claude-code@$version"
claude --version
