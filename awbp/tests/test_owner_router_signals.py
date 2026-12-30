#!/usr/bin/env python3
"""The two routers must see the same security signal, and anchors must survive plurals.

Found by the lead's independent probes after release 0.6.9: the adaptive router's
security vocabulary lacked words the classic router uses (password, login,
permission...), so "make sure the login password field is not logged" loaded no
security module adaptively, defeating the reserved security slot; and single-word
anchors matched exact words only, so "retries" and "timeouts" never reached the
reliability module whose anchors are "retry" and "timeout".

Since contract C2 (2026-09-28) both routers read their security phrases from
awbp/risk-signals.json; the check reads the key each router names (route.ps1's
Get-Vocabulary, adaptive_router.SIGNAL_VOCABULARIES) and still fails if they diverge.

    python -B awbp/tests/test_owner_router_signals.py
"""
from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
sys.dont_write_bytecode = True
import adaptive_router  # noqa: E402
from eg_paths import risk_vocabularies  # noqa: E402
from mcp_capabilities import powershell_executable  # noqa: E402

# The interpreter the MCP server uses: Windows PowerShell or pwsh on Windows, pwsh elsewhere;
# None where neither exists (WSL, Linux or macOS without pwsh). The route.ps1 checks are then
# skipped with a SKIP line instead of crashing with FileNotFoundError.
POWERSHELL = powershell_executable()

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def classic_security_words() -> tuple[set[str] | None, str | None, str]:
    """(phrases, vocabulary key or None, how they were found) for tools/route.ps1's security risk.

    Since contract C2 (2026-09-28) route.ps1 reads its lists from awbp/risk-signals.json:
    `"security" = Get-Vocabulary "<key>"` in its riskMap. A route.ps1 that still holds a
    literal `"security" = @(...)` list is read as before. Neither form found is a failed
    check (the scrape needs updating), never a crash."""
    text = (ROOT / "tools" / "route.ps1").read_text(encoding="utf-8")
    named = re.search(r'"security"\s*=\s*Get-Vocabulary\s+"([^"]+)"', text)
    if named:
        key = named.group(1)
        return set(risk_vocabularies(key)[key]), key, f"risk-signals.json[{key!r}]"
    literal = re.search(r'"security"\s*=\s*@\(([^)]*)\)', text)
    if literal:
        return set(re.findall(r'"([^"]+)"', literal.group(1))), None, "a literal list in route.ps1"
    return None, None, "neither Get-Vocabulary nor a literal list"


def adaptive_security_words() -> tuple[set[str], str]:
    """(phrases, vocabulary key) the adaptive router reads for its security signal, from risk-signals.json."""
    key = adaptive_router.SIGNAL_VOCABULARIES["security"]
    return set(risk_vocabularies(key)[key]), key


def route_records(task: str, adaptive: bool) -> dict[str, dict]:
    cmd = [POWERSHELL, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "tools" / "route.ps1"),
           "-Task", task, "-NoWrite"] + (["-Adaptive"] if adaptive else [])
    out = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180, cwd=ROOT).stdout
    return {m["id"]: m for m in json.loads(out).get("selected_modules", [])}


def route(task: str, adaptive: bool) -> set[str]:
    return set(route_records(task, adaptive))


def main() -> int:
    (classic, classic_key, found), (adaptive, adaptive_key) = classic_security_words(), adaptive_security_words()
    check("route.ps1's security vocabulary can be read", classic is not None, f"found {found}")
    classic = classic or set()
    check("both routers use the same security vocabulary", classic == adaptive,
          f"route.ps1 ({found}) only: {sorted(classic - adaptive)}; adaptive "
          f"(risk-signals.json[{adaptive_key!r}]) only: {sorted(adaptive - classic)}")
    if classic_key is not None:
        check("both routers read the same risk-signals.json key for security", classic_key == adaptive_key,
              f"route.ps1 {classic_key!r}, adaptive_router {adaptive_key!r}")
    check("adaptive_router matches with the vocabulary it names",
          set(adaptive_router.SIGNAL_PHRASES["security"]) == adaptive, str(sorted(adaptive_router.SIGNAL_PHRASES["security"])))

    check("contains(): 'retries' matches the anchor 'retry'", adaptive_router.contains("add retries", ["retry"]) == ["retry"])
    check("contains(): 'timeouts' matches the anchor 'timeout'", adaptive_router.contains("transient timeouts", ["timeout"]) == ["timeout"])
    check("contains(): 'author' does not match 'auth'", adaptive_router.contains("update the author list", ["auth"]) == [])
    check("contains(): 'retrying' is not claimed by a plural rule", adaptive_router.contains("retrying", ["retry"]) == [])

    security_task = "Rework the React dashboard layout and theme tokens, and make sure the login password field is not logged"
    reliability_task = "Add retries and a fallback around the payment provider call so transient timeouts do not fail checkout"
    if POWERSHELL is not None:
        for adaptive_mode in (False, True):
            tag = "adaptive" if adaptive_mode else "classic"
            check(f"{tag}: a password-logging task loads security-boundaries",
                  "security-boundaries" in route(security_task, adaptive_mode))
            check(f"{tag}: 'untrusted repository' loads security-boundaries",
                  "security-boundaries" in route("Run the linter on an untrusted repository a user uploaded", adaptive_mode))
            # Release 0.7.3: security-boundaries is always on in both Stable catalogs, so a task with no security
            # signal loads it too; the signal still shows in its reasons, and a near miss adds none.
            check(f"{tag}: a restyle task with no security signal still loads security-boundaries (always on)",
                  "security-boundaries" in route("Restyle the checkout page buttons and spacing in the React app", adaptive_mode))
            author = route_records("Update the author list in the README credits section", adaptive_mode).get("security-boundaries")
            author_reasons = [str(r) for r in (author or {}).get("reasons", [])]
            check(f"{tag}: an author-list edit loads security-boundaries only as always on, with no 'auth' reason",
                  author is not None and not any("auth" in r.lower() for r in author_reasons), str(author_reasons))
        check("adaptive: reliability-contract is no longer routed (release 0.7.3), even for a retries-and-timeouts task",
              "reliability-contract" not in route(reliability_task, True))

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    if POWERSHELL is None:
        print("SKIP: the 9 tools/route.ps1 checks did not run: neither Windows PowerShell nor pwsh was found "
              "(mcp_capabilities.powershell_executable())")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
