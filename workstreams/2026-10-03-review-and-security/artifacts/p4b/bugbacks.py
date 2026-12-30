#!/usr/bin/env python3
"""P4b bug-backs: put each bug back on a COPY and see the suites catch it.

    python -B bugbacks.py <plain copy of the checkout (make_copy.py --no-drafts)> [--out report.json]

For each mutant: change one file in the copy (an exact text replacement that must apply once), run the named
suites from the copy, record whether any of them failed, and restore the file byte for byte before the next one.
The checkout itself is never touched. Then the unmutated copy is run once more and must be green.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

MUTANTS = [
    ("settings conflict overwritten", "awbp/repo_setup.py",
     '                          hand_merge=merge)\n        hook_rows.append(settings)',
     '                          hand_merge=merge, managed=True)\n        hook_rows.append(settings)', ["test_repo_setup"]),
    ("@AGENTS.md import rule dropped", "awbp/repo_setup.py",
     "    return _IMPORTS_AGENTS.search(claude_text) is not None", "    return False", ["test_repo_setup"]),
    ("line ending not kept (always CRLF)", "awbp/repo_setup.py",
     '    nl = "\\n" if ("\\n" in existing and "\\r\\n" not in existing) else "\\r\\n"', '    nl = "\\r\\n"',
     ["test_repo_setup"]),
    ("apply writes a create over a file that appeared", "awbp/repo_setup.py",
     '        if row["action"] == "create" and path.exists():', '        if False:', ["test_repo_setup"]),
    ("apply writes an update over a changed file", "awbp/repo_setup.py",
     '        if row["action"] == "update" and (not path.is_file() or sha256(path.read_bytes()) != row["existing_sha256"]):',
     '        if False:', ["test_repo_setup"]),
    ("a foreign pre-push hook overwritten", "awbp/repo_setup.py",
     '        if not _PRE_PUSH_MARKER.search(existing["content"]):', '        if False:', ["test_repo_setup"]),
    ("--no-ci ignored", "awbp/repo_setup.py", "    if no_ci:\n", "    if False:\n", ["test_repo_setup"]),
    ("--no-hooks ignored", "awbp/repo_setup.py", "    if no_hooks:\n", "    if False:\n", ["test_repo_setup"]),
    ("--install-hooks refusal ignored", "awbp/repo_setup.py", "            if strict_hooks:\n", "            if False:\n",
     ["test_repo_setup"]),
    ("an edited CI template overwritten", "awbp/repo_setup.py",
     '                                          f"{item.template} and take what you need by hand."))',
     '                                          f"{item.template} and take what you need by hand.", managed=True))',
     ["test_repo_setup"]),
    ("FastAPI templates planned without FastAPI", "awbp/repo_setup.py",
     '"T2": "fastapi", "T4": "fastapi"}', '"T2": None, "T4": None}', ["test_repo_setup"]),
    ("the tool drops the last content part of each page", "awbp/repo_setup.py",
     "    base.update(page=page, pages=len(pages), content=pages[page - 1])",
     "    base.update(page=page, pages=len(pages), content=pages[page - 1][:-1])", ["test_repo_setup"]),
    ("page budget ignores the file list (pages overflow the cap)", "awbp/mcp_server.py",
     "        budget = RESPONSE_CAP - base - REPO_SETUP_MARGIN", "        budget = RESPONSE_CAP * 3",
     ["test_repo_setup"]),
    ("the tool not hosted", "awbp/eg_service.py", 'HOSTED_TOOLS += ("eg_repo_setup",)', "HOSTED_TOOLS += ()",
     ["test_repo_setup", "test_service"]),
    ("the bundle leaves out the CI templates", "awbp/knowledge.py",
     'BUNDLE_SETUP = ("Claude/hooks", "Claude/templates", "awbp/templates")',
     'BUNDLE_SETUP = ("Claude/hooks", "Claude/templates")', ["test_repo_setup", "test_service"]),
    ("the tool covers nothing (parity)", "awbp/mcp_server.py", '                    "eg_repo_setup": ["py:repo_setup"]}',
     "                    }", ["test_mcp_parity"]),
    ("a sha256 that does not match the content accepted", "awbp/repo_setup.py",
     "            if digest and digest.lower() != computed:", "            if False:", ["test_repo_setup"]),
]


def run_suites(copy: Path, suites: list[str]) -> dict[str, tuple[int, str]]:
    out = {}
    for suite in suites:
        r = subprocess.run([sys.executable, "-B", str(copy / "awbp" / "tests" / f"{suite}.py")], cwd=str(copy),
                           capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=900)
        tail = [line for line in r.stdout.splitlines() if line.startswith("  FAIL") or "passed," in line]
        out[suite] = (r.returncode, "\n".join(tail[-4:]))
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("copy")
    ap.add_argument("--out")
    a = ap.parse_args(argv)
    copy = Path(a.copy).resolve()
    report = []
    for name, rel, old, new, suites in MUTANTS:
        path = copy / rel
        original = path.read_bytes()
        text = original.decode("utf-8")
        if text.count(old) != 1:
            report.append({"mutant": name, "applied": False})
            print(f"NOT APPLIED  {name} (the text to replace was found {text.count(old)} times)")
            continue
        path.write_bytes(text.replace(old, new).encode("utf-8"))
        try:
            results = run_suites(copy, suites)
        finally:
            path.write_bytes(original)
        caught = any(code != 0 for code, _ in results.values())
        report.append({"mutant": name, "file": rel, "applied": True, "caught": caught,
                       "suites": {s: {"exit": c, "tail": t} for s, (c, t) in results.items()}})
        first_fail = next((t.splitlines()[0] for c, t in results.values() if c != 0 and t), "")
        print(f"{'CAUGHT' if caught else 'MISSED'}  {name}  {first_fail[:140]}")
    clean = run_suites(copy, ["test_repo_setup", "test_service", "test_mcp_parity"])
    green = all(code == 0 for code, _ in clean.values())
    print(f"restored copy green: {green} ({'; '.join(t.splitlines()[-1] for _, t in clean.values() if t)})")
    if a.out:
        Path(a.out).write_text(json.dumps({"mutants": report, "restored_green": green}, indent=1), encoding="utf-8",
                               newline="\n")
    ok = green and all(r.get("applied") and r.get("caught") for r in report)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
