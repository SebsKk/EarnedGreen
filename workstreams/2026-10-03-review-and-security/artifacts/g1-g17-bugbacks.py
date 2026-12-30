#!/usr/bin/env python3
"""Put each G1 and G17 bug back, on a COPY of awbp (never the real tree), and see the tests catch it.

    python -B workstreams/2026-10-03-review-and-security/artifacts/g1-g17-bugbacks.py [--keep]

For each mutation: copy awbp/ (and the PowerShell draft at its relative path) into a fresh temp folder,
apply one text replacement (it must apply exactly once), run the suites that should catch it, and record
which checks failed. A mutation no suite catches is printed as MISSED and the exit code is 1.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DRAFT = Path("workstreams/2026-10-03-review-and-security/stable-drafts/Evals/tools/check-secret-hygiene.ps1")
SUITES = {"scan": "awbp/tests/test_secret_scan.py", "gate": "awbp/tests/test_gate_secret_scan.py"}

# (id, file relative to the copy root, old text, new text, suites to run, what the bug is)
MUTATIONS = [
    ("M01", "awbp/secret-patterns.json", '"name": "jwt"', '"name": "jwt-renamed"', ["scan"],
     "a pattern renamed or dropped from the list"),
    ("M02", "awbp/secret_scan.py", "if row.placeholder_check and patterns.placeholder.search(value):\n                continue\n            start",
     "if False:\n                continue\n            start", ["scan"], "the placeholder filter is gone"),
    ("M03", "awbp/secret-patterns.json", '"threshold_bits": 4.2', '"threshold_bits": 9.0', ["scan"],
     "the entropy threshold no key can reach"),
    ("M04", "awbp/secret_scan.py", "* math.log2(count / total)", "* math.log(count / total, 4)", ["scan"],
     "the entropy function computes the wrong quantity"),
    ("M05", "awbp/secret_scan.py", "if (10 - sum(d * w for d, w in zip(digits, weights)) % 10) % 10 != digits[10]:",
     "if False:", ["scan"], "the PESEL checksum is not checked"),
    ("M06", "awbp/secret_scan.py", "return int(\"\".join(str(int(c, 36)) for c in moved)) % 97 == 1", "return True",
     ["scan"], "the IBAN mod 97 check is not done"),
    ("M07", "awbp/secret_scan.py", "return chr(ord(\"A\") + total % 26) == code[15]", "return True", ["scan"],
     "the codice fiscale control letter is not checked"),
    ("M08", "awbp/secret_scan.py", "\"severity\": \"block\" if test_data and row.kind in patterns.block_kinds else \"warn\"",
     "\"severity\": \"warn\"", ["scan"], "personal data in test data only warns"),
    ("M09", "awbp/secret_scan.py", "    if _compact(value) in patterns.known_fakes:\n        return False\n", "", ["scan"],
     "published test values are not recognised"),
    ("M10", "awbp/secret_scan.py", "elif entry[\"pattern\"] in globbable:", "elif True:", ["scan"],
     "a provider key can be allowlisted by path glob"),
    ("M11", "awbp/secret_scan.py", "return 1 if failed else 0", "return 0", ["scan"],
     "the CLI exits 0 on a finding"),
    ("M12", "awbp/secret_scan.py", "return f\"{value[:4]}:len={len(value)}:sha256={digest}\"",
     "return f\"{value}:len={len(value)}:sha256={digest}\"", ["scan", "gate"],
     "the fingerprint carries the whole value"),
    ("M13", "awbp/pre_submit_gate.py", "return ([{\"id\": \"secret-scan-unavailable\", \"reason\": reason}], [],",
     "return ([], [{\"id\": \"secret-scan-unavailable\", \"reason\": reason}],", ["scan"],
     "a gate without secret_scan.py passes instead of failing closed"),
    ("M14", "awbp/pre_submit_gate.py", "rows = _secret_matches(text, rel, entropy=not record and not binary)",
     "rows = _secret_matches(text, rel, entropy=True)", ["scan"],
     "the entropy rule runs on the run's records"),
    ("M15", "awbp/pre_submit_gate.py", "(personal_block if row[\"severity\"] == \"block\" else personal_warn).append(row)",
     "personal_warn.append(row)", ["scan"], "the gate never blocks on personal data"),
    ("M16", "awbp/secret_scan.py", "            if any(start < b and a < end for a, b in spans):\n                continue    # an earlier",
     "            if False:\n                continue    # an earlier", ["scan", "gate"],
     "one value is named twice by two patterns"),
    ("M17", str(DRAFT).replace("\\", "/"), "$bits -= $p * [Math]::Log($p, 2)", "$bits -= $p * [Math]::Log($p, 4)",
     ["scan"], "the PowerShell entropy twin drifts from Python's"),
    ("M18", "awbp/secret_scan.py", "                    or _domain_allowed(domain, allowed))",
     "                    or False)", ["scan"], "test email domains are not allowed"),
    ("M19", "awbp/secret_scan.py", "line_no = int(found.group(1)) if found else 0", "line_no = int(found.group(1)) - 1 if found else 0",
     ["scan"], "a diff finding names the wrong line"),
    ("M20", "awbp/pre_submit_gate.py", "personal_data = secret_scan.pop(\"personal_data\", None)",
     "personal_data = None", ["scan"], "the gate drops the personal data section"),
]


def copy_tree(dest: Path) -> None:
    shutil.copytree(ROOT / "awbp", dest / "awbp", ignore=shutil.ignore_patterns("__pycache__"))
    # test_gate_secret_scan imports prepare_context, which finds the checkout by Runtime/stable/manifest.json.
    shutil.copytree(ROOT / "Runtime" / "stable", dest / "Runtime" / "stable")
    (dest / DRAFT).parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(ROOT / DRAFT, dest / DRAFT)


def main() -> int:
    keep = "--keep" in sys.argv
    base = Path(tempfile.mkdtemp(prefix="eg-g1-bugback-"))
    results = []
    try:
        for mid, rel, old, new, suites, what in MUTATIONS:
            dest = base / mid
            copy_tree(dest)
            target = dest / rel
            text = target.read_text(encoding="utf-8")
            count = text.count(old)
            if count != 1:
                results.append({"id": mid, "what": what, "status": f"NOT APPLIED (found {count} times)"})
                continue
            target.write_text(text.replace(old, new), encoding="utf-8", newline="\n")
            caught = []
            for suite in suites:
                done = subprocess.run([sys.executable, "-B", str(dest / SUITES[suite])], cwd=dest, capture_output=True,
                                      text=True, encoding="utf-8", errors="replace", timeout=900)
                fails = [line[6:] for line in done.stdout.splitlines() if line.startswith("FAIL: ")]
                summary = (done.stdout.strip().splitlines() or ["(no output)"])[-1]
                caught.append({"suite": SUITES[suite], "exit": done.returncode, "summary": summary,
                               "first_failures": [re.sub(r" - .*", "", f)[:120] for f in fails[:3]]})
            hit = any(c["exit"] != 0 for c in caught)
            results.append({"id": mid, "what": what, "status": "CAUGHT" if hit else "MISSED", "runs": caught})
            print(f"{mid} {'CAUGHT' if hit else 'MISSED'}: {what}", flush=True)
    finally:
        if not keep:
            shutil.rmtree(base, ignore_errors=True)
    print(json.dumps(results, indent=2))
    return 0 if all(r["status"] == "CAUGHT" for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
