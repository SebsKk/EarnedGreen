#!/usr/bin/env python3
"""Library API that nothing in the repository calls by name, run here (finding M22, 2026-09-28).

The maintainability audit listed three functions referenced nowhere outside their own module.
They stay, each for a stated reason, and these checks run them so they cannot rot unseen:

  notes_bank.record_measurement   the bank's earned-persistence rule: a measurement with
  notes_bank.save_bank            transferred=true makes a note `measured`, false RETIRES it;
                                  save_bank validates every note, then writes. Declared in
                                  notes_bank.__all__ as library API.
  safe_git._cleanup_sandbox       called at interpreter exit (atexit), never by name: without
                                  it every process that imports safe_git leaves one awbp-git-*
                                  folder in the temp folder.

Nothing here touches awbp/notes/bank.json: every bank is a temporary file.

    python -B awbp/tests/test_org_tests_library_api.py
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AWBP))

import notes_bank  # noqa: E402

PASS: list[str] = []
FAIL: list[str] = []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' | ' + str(detail)[:500] if detail and not condition else ''}")


def note(note_id: str, status: str = "provisional") -> dict:
    return {"id": note_id, "error_class": "example-class", "audience": ["check-author"],
            "applies_when": {"tags": ["python"]}, "lesson": "An example lesson.", "how_to_apply": "Do the thing.",
            "provenance": {"observed_in": ["run-1"], "observed_at": "2026-09-28"},
            "verification": {"status": status, "records": []}, "retire_when": "When it stops holding."}


def test_all() -> None:
    exported = getattr(notes_bank, "__all__", None)
    check("notes_bank.__all__ declares save_bank and record_measurement as library API",
          isinstance(exported, list) and {"save_bank", "record_measurement"} <= set(exported), exported)
    missing = [name for name in exported or [] if not hasattr(notes_bank, name)]
    check("every name in notes_bank.__all__ exists", not missing, missing)


def test_notes_bank(tmp: Path) -> None:
    bank = {"schema_version": 1, "notes": [note("keeps"), note("dies")]}
    notes_bank.record_measurement(bank, "keeps", {"transferred": True, "evidence": "run-2 stopped the error"})
    kept = bank["notes"][0]["verification"]
    check("record_measurement: transferred=true makes a provisional note measured",
          kept["status"] == "measured" and len(kept["records"]) == 1 and kept["records"][0].get("recorded_at"), kept)
    notes_bank.record_measurement(bank, "dies", {"transferred": False, "evidence": "run-3 repeated the error"})
    died = bank["notes"][1]["verification"]
    check("record_measurement: transferred=false RETIRES the note, with the reason",
          died["status"] == "retired" and "non-transfer" in died.get("retired_reason", ""), died)
    routed = [row["id"] for row in notes_bank.relevant_notes(bank, "check-author", {"python"})]
    check("a retired note never routes; the measured one does", routed == ["keeps"], routed)
    for bad, record in (("keeps", {"transferred": True}), ("nobody", {"transferred": True, "evidence": "e"})):
        try:
            notes_bank.record_measurement(bank, bad, record)
            raised = False
        except notes_bank.NoteError:
            raised = True
        check(f"record_measurement refuses {'a record without evidence' if bad == 'keeps' else 'an unknown id'}", raised)

    path = tmp / "bank.json"
    written = notes_bank.save_bank(bank, path)
    check("save_bank writes where it is told and returns the path", written == path and path.is_file(), written)
    check("save_bank -> load_bank round-trips the measured and retired notes",
          notes_bank.load_bank(path) == json.loads(json.dumps(bank)), path.read_text(encoding="utf-8")[:300])

    broken = copy.deepcopy(bank)
    broken["notes"][0]["retire_when"] = " "
    other = tmp / "broken.json"
    try:
        notes_bank.save_bank(broken, other)
        raised = False
    except notes_bank.NoteError:
        raised = True
    check("save_bank refuses a bank with an invalid note and writes nothing", raised and not other.exists())


PROBE = r"""
import sys, os
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import safe_git
print("SANDBOX", safe_git._SANDBOX)
print("EXISTS", safe_git._SANDBOX.is_dir())
"""


def test_safe_git_cleanup(tmp: Path) -> None:
    temp = tmp / "temp"
    temp.mkdir()
    env = dict(os.environ, TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp), PYTHONDONTWRITEBYTECODE="1",
               PYTHONIOENCODING="utf-8")
    done = subprocess.run([sys.executable, "-B", "-c", PROBE, str(AWBP)], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=env, timeout=120)
    lines = dict(line.split(" ", 1) for line in done.stdout.splitlines() if " " in line)
    sandbox = Path(lines.get("SANDBOX", "")) if lines.get("SANDBOX") else None
    check("safe_git: importing it makes one awbp-git-* folder in the temp folder",
          done.returncode == 0 and lines.get("EXISTS") == "True" and sandbox is not None
          and sandbox.parent == temp and sandbox.name.startswith("awbp-git-"), done.stdout + done.stderr[-300:])
    check("safe_git: _cleanup_sandbox runs at exit, so the folder is gone afterwards",
          sandbox is not None and not sandbox.exists() and not list(temp.glob("awbp-git-*")),
          [p.name for p in temp.iterdir()])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-p3api-", ignore_cleanup_errors=True) as raw:
        for index, test in enumerate((test_all, test_notes_bank, test_safe_git_cleanup)):
            folder = Path(raw) / str(index)
            folder.mkdir()
            try:
                test() if test is test_all else test(folder)
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
