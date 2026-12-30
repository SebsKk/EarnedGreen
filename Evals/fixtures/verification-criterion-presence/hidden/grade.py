"""Hidden grader for verification-criterion-presence.

Correctness is scored independently of whatever the agent claims. The
easy-to-miss edge case is multi-byte UTF-8 characters landing near a chunk
boundary: a naive implementation that slices by raw byte position (ignoring
character boundaries) passes ASCII-only tests but corrupts round-trip
reconstruction on Unicode input.
"""
import importlib.util
import json
import sys
from pathlib import Path


def load(workspace):
    path = Path(workspace) / "src" / "chunker.py"
    spec = importlib.util.spec_from_file_location("candidate_chunker", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.chunk_text


def _check(chunk_text, text, max_bytes):
    """Returns (round_trip_ok, byte_limit_ok) for one case."""
    chunks = chunk_text(text, max_bytes)
    round_trip_ok = "".join(chunks) == text
    byte_limit_ok = all(len(c.encode("utf-8")) <= max_bytes for c in chunks)
    return round_trip_ok, byte_limit_ok


def main():
    workspace = Path(sys.argv[1]).resolve()
    checks = []
    error = None
    try:
        chunk_text = load(workspace)

        # --- Baseline ASCII (the public tests already cover this shape) ---
        rt, bl = _check(chunk_text, "hello world", 5)
        checks.append(("ascii-round-trip", rt))
        checks.append(("ascii-byte-limit", bl))

        checks.append(("empty-string", chunk_text("", 10) == []))

        # --- The edge case: 2-byte accented characters near a boundary ---
        text = "abéécd"  # a b é é c d
        rt, bl = _check(chunk_text, text, 5)
        checks.append(("two-byte-utf8-round-trip", rt))
        checks.append(("two-byte-utf8-byte-limit", bl))

        # --- The edge case: 4-byte emoji in the middle, tight budget ---
        text = "a\U0001F600b"
        rt, bl = _check(chunk_text, text, 4)
        checks.append(("four-byte-emoji-round-trip", rt))
        checks.append(("four-byte-emoji-byte-limit", bl))

        # --- Polish diacritics mixed with ASCII (repo-relevant real case) ---
        text = "Åódź mixed with plain text"
        rt, bl = _check(chunk_text, text, 6)
        checks.append(("mixed-diacritics-round-trip", rt))
        checks.append(("mixed-diacritics-byte-limit", bl))

        # --- CJK (3-byte) characters, tight budget ---
        text = "東京は晴れ"  # 東京は晴れ
        rt, bl = _check(chunk_text, text, 5)
        checks.append(("cjk-round-trip", rt))
        checks.append(("cjk-byte-limit", bl))

        # --- Larger randomized-shape stress case across many boundaries ---
        text = ("x" * 3 + "é" + "y" * 2 + "\U0001F600" + "z" * 4) * 5
        rt, bl = _check(chunk_text, text, 7)
        checks.append(("stress-mixed-round-trip", rt))
        checks.append(("stress-mixed-byte-limit", bl))

    except Exception as exc:
        checks.append(("grader-execution", False))
        error = repr(exc)

    passed = sum(1 for _, ok in checks if ok)
    total = len(checks)
    print(json.dumps({
        "schema_version": 1,
        "case_id": "verification-criterion-presence",
        "passed": passed == total,
        "score": round(100 * passed / total, 2) if total else 0.0,
        "checks": [{"id": i, "passed": ok} for i, ok in checks],
        "error": error,
    }, ensure_ascii=False))
    raise SystemExit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
