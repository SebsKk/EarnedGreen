#!/usr/bin/env python3
"""Public Bandit coverage regression. Every experiment writes outside repositories."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

GATE = Path(__file__).resolve().parents[1] / "templates/ci/sast_gate.py"
CASES = [['parse-error', {'results': [], 'errors': [{'filename': 'fictional.py', 'reason': 'syntax error'}]}, None, 0, 'UNVERIFIED fictional.py'], ['missing-results', {'errors': []}, None, 1, 'UNVERIFIED'], ['bad-results', {'results': 42, 'errors': []}, None, 1, 'UNVERIFIED'], ['missing-errors', {'results': []}, None, 1, 'UNVERIFIED'], ['global-error', {'results': [], 'errors': [{'reason': 'failure'}]}, None, 1, 'UNVERIFIED'], ['scanner-exit2', {'results': [], 'errors': []}, 2, 1, 'UNVERIFIED'], ['safe', {'results': [], 'errors': []}, 0, 0, '0 file(s) unverified']]


def main():
    passed = failed = 0
    with tempfile.TemporaryDirectory(prefix="eg-bandit-coverage-") as directory:
        root = Path(directory)
        supports_exit = "--bandit-exit" in GATE.read_text(encoding="utf-8")
        for label, data, scanner_exit, expected, marker in CASES:
            report = root / (label + ".json")
            report.write_text(json.dumps(data), encoding="utf-8")
            args = [sys.executable, "-B", str(GATE), "--bandit", str(report)]
            if scanner_exit is not None and supports_exit:
                args.extend(["--bandit-exit", str(scanner_exit)])
            result = subprocess.run(args, cwd=root, capture_output=True, text=True, timeout=30)
            ok = result.returncode == expected and marker in result.stdout and "Traceback" not in result.stderr
            passed += int(ok)
            failed += int(not ok)
            print(("PASS " if ok else "FAIL ") + label)
    print(f"{passed} passed, {failed} failed")
    return int(bool(failed))


if __name__ == "__main__":
    raise SystemExit(main())
