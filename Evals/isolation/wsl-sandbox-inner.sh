#!/usr/bin/env bash
# Runs INSIDE the sandbox as its first process (wsl-sandbox.sh starts it through bwrap, from the read-only run
# folder). It starts the only network path out, a socat relay from 127.0.0.1:3128 to the host side proxy's Unix
# socket, then installs the seccomp filter and replaces itself with the command.
#
# The relay is started twice forked, "( ... & )": its parent exits at once, so it is re-parented to bwrap's init
# and is NOT a descendant of the command. With Yama ptrace_scope 1 (the Ubuntu and WSL default) the command then
# gets no PTRACE_MODE_ATTACH on it, which /proc/<pid>/mem, ptrace and pidfd_getfd all need. The relay carries its
# own filter too (seccomp_filter.py --relay): everything the command's filter denies, except that it may make the
# AF_UNIX socket to the proxy; never AF_VSOCK, netlink or packet sockets. A taken-over relay still reaches only
# the Unix sockets visible in the sandbox, which is the proxy's.
set -euo pipefail
dir=/run/agentic-sandbox
# Absolute paths resolved by wsl-sandbox.sh outside, never looked up on PATH here.
python_bin="$AGENTIC_SANDBOX_PYTHON"
socat_bin="$AGENTIC_SANDBOX_SOCAT"
( "$python_bin" -I -B "$dir/seccomp_filter.py" exec --relay -- \
    "$socat_bin" TCP-LISTEN:3128,bind=127.0.0.1,fork,reuseaddr "UNIX-CONNECT:$dir/egress.sock" \
    </dev/null >/dev/null 2>&1 & )
# 127.0.0.1:3128 in LISTEN state, as /proc/net/tcp spells it.
listening() { grep -q ' 0100007F:0C38 00000000:0000 0A ' /proc/net/tcp 2>/dev/null; }
for _ in $(seq 1 200); do
  listening && break
  sleep 0.025
done
if ! listening; then
  echo "sandbox: the network relay (socat) did not start inside the sandbox; the command was not started" >&2
  exit 70
fi
exec "$python_bin" -I -B "$dir/seccomp_filter.py" exec -- "$@"
