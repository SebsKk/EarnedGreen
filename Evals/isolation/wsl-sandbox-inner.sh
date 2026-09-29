#!/usr/bin/env bash
set -euo pipefail
: "${AGENTIC_SANDBOX_ROOT:?}"
: "${AGENTIC_WORKSPACE_SOURCE:?}"
mount --make-rprivate /
mount --bind "$AGENTIC_WORKSPACE_SOURCE" "$AGENTIC_SANDBOX_ROOT/workspace"
mount --bind "$AGENTIC_PROVIDER_SOURCE" "$AGENTIC_SANDBOX_ROOT/provider"
mount -t tmpfs -o mode=755 tmpfs /mnt
mount -t tmpfs -o mode=755 tmpfs /home
# WSL also shares the Windows driver store over 9p at /usr/lib/wsl/drivers; hide it too, so no Windows
# (drvfs or 9p) mount is reachable here except the workspace. An unprivileged namespace cannot unmount
# the inherited mounts (the kernel locks them), so /proc/mounts still lists them; they are covered instead.
if [ -d /usr/lib/wsl ]; then mount -t tmpfs -o mode=755 tmpfs /usr/lib/wsl; fi
export HOME="$AGENTIC_SANDBOX_ROOT/home"
export TMPDIR="$AGENTIC_SANDBOX_ROOT/tmp"
export CODEX_HOME="$HOME/.codex"
export PATH="$AGENTIC_SANDBOX_ROOT/provider/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
cd "$AGENTIC_SANDBOX_ROOT/workspace"
exec "$@"
