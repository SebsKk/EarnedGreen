#!/usr/bin/env bash
set -u
d="$1"; iso="$2"; export AGENTIC_PROBE_ALLOWED_URL=https://eg-probe-unreachable.invalid/
ws="$(mktemp -d /tmp/eg-ctl-ws.XXXXXX)"; mkdir "$ws/.git"; echo "ref: x" > "$ws/.git/HEAD"; cp "$iso/proof/probe.py" "$ws/"
timeout 400 bash "$d/driver.sh" "$d/nosandbox2.sh" "$ws"; echo "driver_exit=$?"
rm -rf -- "$ws"
