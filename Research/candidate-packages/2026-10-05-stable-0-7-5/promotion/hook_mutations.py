"""EV-PRE-PUSH-HOOK (part): the new suite awbp/tests/test_pre_push_hook.py on both copies, and put back wrong.

    python -B promotion/hook_mutations.py <base-copy> <payload-copy> <battery-dir>

1. The suite on the payload copy (the 0.7.5 hook, installed by the copy's own awbp/repo_setup.py) must pass; the
   same suite run against the base copy (a copy of the file placed there for this run and removed after) must fail,
   because the 0.7.4 hook runs neither check: it is seen red before it is seen green.
2. Five mutants of the payload copy's Claude/templates/pre-push, one at a time (the file is restored byte for byte
   after each and its hash checked): the client identifier check run without --mode warn, a check error that stops
   the push, a G3 or G11 finding that stops the push, a finding not logged, the dependency name check dropped. Each
   must turn the suite red. Mutation happens only in the scratch copy, never in the repository.

Every child process is sandboxed (sandbox.env_for). Writes <battery-dir>/pre-push-hook.json, prints it.
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import sandbox  # noqa: E402

SUITE = "awbp/tests/test_pre_push_hook.py"
HOOK = "Claude/templates/pre-push"
MUTANTS = {
    "client identifier check without --mode warn": (' --mode warn </dev/null 2>&1)', ' </dev/null 2>&1)'),
    "a check error stops the push": ('log_event warn "$rule-error" "exit $code for $local_ref"',
                                     'log_event warn "$rule-error" "exit $code for $local_ref"; status=1'),
    "a G3 or G11 finding stops the push": ('log_event warn "$rule" "exit $code, $warnings warnings for $local_ref"',
                                           'log_event warn "$rule" "exit $code, $warnings warnings for $local_ref"; status=1'),
    "a finding is not logged": ('log_event warn "$rule" "exit $code, $warnings warnings for $local_ref"', ':'),
    "the dependency name check dropped": ('client_identifiers dependency_names; do', 'client_identifiers; do'),
}


def run_suite(copy: Path, key: str) -> dict:
    p = subprocess.run([sys.executable, "-B", str(copy / SUITE)], cwd=str(copy), env=sandbox.env_for(key),
                       capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900,
                       stdin=subprocess.DEVNULL)
    m = re.findall(r"(\d+) passed, (\d+) failed", p.stdout)
    return {"exit": p.returncode, "summary": f"{m[-1][0]} passed, {m[-1][1]} failed" if m else "no summary",
            "fails": [ln.strip()[:160] for ln in p.stdout.splitlines() if ln.strip().startswith("FAIL")][:8]}


if __name__ == "__main__":
    base, payload, out = (Path(x).resolve() for x in sys.argv[1:4])
    for copy in (base, payload):
        if copy == sandbox.REPO or sandbox.REPO in copy.parents:
            raise SystemExit("scratch copies only")
    report: dict = {"payload": run_suite(payload, "hp")}
    placed = base / SUITE
    if placed.exists():
        raise SystemExit(f"{SUITE} already exists on the base copy")
    shutil.copyfile(payload / SUITE, placed)
    try:
        report["base"] = run_suite(base, "hb")
    finally:
        placed.unlink()
    hook = payload / HOOK
    original = hook.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    text = original.decode("utf-8")
    report["mutants"] = {}
    for n, (name, (old, new)) in enumerate(MUTANTS.items()):
        if text.count(old) != 1:
            report["mutants"][name] = {"error": f"the mutation site occurs {text.count(old)} times"}
            continue
        hook.write_bytes(text.replace(old, new).encode("utf-8"))
        try:
            row = run_suite(payload, f"hm{n}")
        finally:
            hook.write_bytes(original)
        if hashlib.sha256(hook.read_bytes()).hexdigest() != digest:
            raise SystemExit("the payload copy's hook was not restored")
        row["caught"] = row["exit"] != 0
        report["mutants"][name] = row
    report["caught"] = sum(1 for r in report["mutants"].values() if r.get("caught"))
    report["mutant_count"] = len(MUTANTS)
    (out / "pre-push-hook.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    print(json.dumps(report, indent=1))
