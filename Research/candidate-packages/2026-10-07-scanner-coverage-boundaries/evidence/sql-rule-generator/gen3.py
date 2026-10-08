"""G-002-04 rule generator v3 (scratch, no YAML anchors: semgrep --validate rejects them).
usage: python -B gen3.py IN.yml OUT.yml [--keep-index-assumption]"""
import re
import sys
from pathlib import Path

import gen_rules as g  # noqa: E402  (RULES, drop_typed_exclusions)
import san_block as s  # noqa: E402
import alias_block as ab  # noqa: E402
import typed_block as tb  # noqa: E402

RULES = g.RULES


PARAM_INTRO = (
    "      # No other sanitizer here (G-002-04): this WARNING rule taints every function parameter, so proving a\n"
    "      # built-in (the binding checks of hermes-sql-built-from-strings) costs more than Semgrep's 5 second\n"
    "      # per file budget on large files; int(x), len(x), uuid.UUID(x) and placeholder helpers keep the warning.\n"
)


def sanitizer_section(old_section: str, rid: str) -> str:
    t0 = old_section.index("      # Tuple unpacking")
    t1 = old_section.index("      - pattern-either:\n          # Python built-ins")
    head = "    pattern-sanitizers:\n"
    if rid == RULES[0]:
        intro = (
            "      # A name counts as Python's built-in (int, float, bool, len) or as the imported type or module\n"
            "      # (uuid.UUID, datetime.date, datetime.datetime, psycopg sql) only where no binding of that name can\n"
            "      # reach the use (G-002-04): a def or class of it, an import of it, an assignment to it (any target, :=\n"
            "      # included), a for, with or except target (single names and pairs), a parameter, or a star import, in\n"
            "      # the same function (above or below the use) or at module level (above the use, or below a function\n"
            "      # that mentions the name). Semgrep resolves imports, so UUID(x) counts only where UUID is from uuid.\n"
            "      # Not seen: runtime patching (builtins.int = f, globals()), and names bound by nested unpacking.\n"
        )
    else:
        intro = "      # Built-ins, imported types and placeholder helpers: as in hermes-sql-built-from-strings.\n"
    entries = "" if "--no-san" in sys.argv else s.sanitizer_entries()
    if rid == RULES[2] and "--param-minimal" in sys.argv:
        intro = PARAM_INTRO
        entries = ""
    if rid != RULES[0]:
        entries = "".join(l + "\n" for l in entries.splitlines() if not l.lstrip().startswith("# "))
    return head + old_section[t0:t1] + intro + entries


def alias_source(rid: str) -> str:
    if rid == RULES[2]:
        return ab.parameter_alias_source()
    text = ab.caller_alias_source(True)
    if rid == RULES[1]:
        text = text.replace(ab.COMMENT, "      # Caller data through an alias: as in hermes-sql-built-from-strings.\n")
        text = text.replace("      - label: CALLER\n        patterns:\n", "      - patterns:\n")
    return text


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    keep_index = "--keep-index-assumption" in sys.argv
    text = src.read_text(encoding="utf-8")
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^  - id: ([\w-]+)\n", text, re.M)]
    spans = {rid: (a, starts[i + 1][0] if i + 1 < len(starts) else len(text)) for i, (a, rid) in enumerate(starts)}
    for rid in reversed(RULES):
        a, b = spans[rid]
        rule = text[a:b]
        s0, s1 = rule.index("    pattern-sanitizers:\n"), rule.index("    pattern-sinks:\n")
        rule = rule[:s0] + sanitizer_section(rule[s0:s1], rid) + rule[s1:]
        p0 = rule.index("    pattern-propagators:\n")
        alias = "" if "--no-alias" in sys.argv else alias_source(rid)
        kind = "parameter" if rid == RULES[2] else "caller"
        alias = tb.shadow_source(kind, "CALLER" if rid == RULES[0] else "") + alias
        prop = "" if "--no-prop" in sys.argv else ab.PROPAGATOR
        rule = (rule[:p0] + alias + "    pattern-propagators:\n" + prop
                + rule[p0 + len("    pattern-propagators:\n"):])
        rule = tb.replace_exclusions(rule)
        upd = "      - pattern: $L.update($X)\n        from: $X\n        to: $L\n"
        assert rule.count(upd) == 1
        rule = rule.replace(upd, upd + "      - pattern: $L.update(..., $KW=$X, ...)\n        from: $X\n        to: $L\n")
        if not keep_index:
            assert rule.count("      taint_assume_safe_indexes: true\n") == 1
            rule = rule.replace("      taint_assume_safe_indexes: true\n", "")
        if "--keep-number-assumption" not in sys.argv:
            for opt in ("numbers", "booleans"):
                assert rule.count(f"      taint_assume_safe_{opt}: true\n") == 1
                rule = rule.replace(f"      taint_assume_safe_{opt}: true\n", "")
        rule = rule.replace("    options:\n    pattern-sources:\n", "    pattern-sources:\n")
        text = text[:a] + rule + text[b:]
    import header_block
    text = header_block.apply(text)
    if "hermes-sql-alias" in text or "*hermes" in text:
        raise SystemExit("an anchor or alias leaked")
    dst.write_text(text, encoding="utf-8", newline="\n")
    print(dst, len(text.splitlines()), "lines")


if __name__ == "__main__":
    main()
