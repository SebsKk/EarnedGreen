"""G-002-04 rule generator (scratch): rewrites the sources and sanitizers of the three Hermes SQL taint rules.

usage: python -B gen_rules.py IN.yml OUT.yml [--keep-index-assumption]
"""
import re
import sys
from pathlib import Path

RULES = ("hermes-sql-built-from-strings", "hermes-sql-string-from-caller", "hermes-sql-built-from-parameter")
BUILTINS = ("int", "float", "len", "bool")

# Every Python statement or expression that binds a name (Naming and binding in the language reference), written
# with $B for the name. Semgrep does not unify $B with the name of a from-import, so those are spelled per name.
BIND = [
    "def $B(...):\n  ...",
    "async def $B(...):\n  ...",
    "class $B:\n  ...",
    "class $B(...):\n  ...",
    "import $M as $B",
    "$B = $V",
    "$B: $T = $V",
    "<... $B ...> = $V",
    "for $B in $I:\n  ...",
    "for <... $B ...> in $I:\n  ...",
    "with $E as $B:\n  ...",
    "with $E as <... $B ...>:\n  ...",
    "try:\n  ...\nexcept $E as $B:\n  ...",
    "if ($B := $V):\n  ...",
    "while ($B := $V):\n  ...",
    "$X = ($B := $V)",
]


def block(lines: list[str], indent: int) -> str:
    return "".join(" " * indent + l + "\n" if l else "\n" for l in lines)


def pat(key: str, body: str, indent: int) -> str:
    """'- key: |' with a multi-line pattern body."""
    return " " * indent + f"- {key}: |\n" + block(body.splitlines(), indent + 4)


def binds_of(name: str, from_imports: list[str]) -> list[str]:
    forms = [b.replace("$B", name) for b in BIND]
    forms += [f"from $M import {n}" for n in from_imports] + [f"from $M import $N as {n}" for n in from_imports]
    return forms


def rebound_not_insides(name: str, from_imports: list[str], indent: int) -> str:
    """The use is not inside a file region where name is bound: anywhere in the module or in the function that binds
    it (Semgrep's leading and trailing ... make the region the whole block that holds the binding, so a binding nested
    in another function also counts: a conservative over-approximation), nor a function that has it as a parameter."""
    out = ""
    for b in binds_of(name, from_imports) + ["from $M import *"]:
        out += pat("pattern-not-inside", "...\n" + b + "\n...", indent)
    for d in ("def", "async def"):
        for p in (f"{name}", f"{name}=$D", f"{name}: $T"):
            out += pat("pattern-not-inside", f"{d} $F(..., {p}, ...):\n  ...", indent)
    return out


PLACEHOLDER_RE = r"^f?[\"'](\$\{len\([A-Za-z_][A-Za-z0-9_.]*\)(\s*[+-]\s*[0-9]+)?\}|\$[0-9]+|%s|\?)[\"']$"


def sanitizers(old_section: str) -> str:
    """Keep the tuple sanitizer verbatim; replace the built-in, placeholder helper and literal dict sanitizers."""
    tuple_start = old_section.index("      # Tuple unpacking")
    tuple_end = old_section.index("      - pattern-either:\n          # Python built-ins")
    out = "    pattern-sanitizers:\n" + old_section[tuple_start:tuple_end]
    out += (
        "      # Python's number returning built-ins, the stdlib UUID and psycopg's sql composition API, only where the\n"
        "      # name is that object (G-002-04): not where this file binds the name anywhere (def, class, import,\n"
        "      # assignment, loop, with, except or := target, a parameter, a star import). UUID and sql must be\n"
        "      # imported from uuid and psycopg2 or psycopg (Semgrep resolves the import).\n"
        "      - patterns:\n"
        "          - pattern-either:\n"
        "              - patterns:\n"
        "                  - pattern: $B(...)\n"
        "                  - metavariable-regex:\n"
        "                      metavariable: $B\n"
        f"                      regex: ^({'|'.join(BUILTINS)})$\n"
        "              - patterns:\n"
        "                  - pattern: $B(...)\n"
        "                  - pattern: uuid.UUID(...)\n"
        "              - patterns:\n"
        "                  - pattern: $B.$SQLF(...)\n"
        "                  - pattern-either:\n"
        "                      - pattern: psycopg2.sql.$SQLF(...)\n"
        "                      - pattern: psycopg.sql.$SQLF(...)\n"
        "                  - metavariable-regex:\n"
        "                      metavariable: $SQLF\n"
        "                      regex: ^(Identifier|Literal|Placeholder)$\n"
    )
    out += rebound_not_insides("$B", list(BUILTINS), 10)
    out += "" if "--no-typed" in sys.argv else typed_sanitizer()
    out += (
        "      # A local helper whose only return is a placeholder ($3, ${len(params)}, %s or ?): its result cannot carry\n"
        "      # the value it is given. Not trusted with a second return, when the file binds its name again after it,\n"
        "      # or when the file binds len (then ${len(params)} is not a number).\n"
        "      - patterns:\n"
        "          - pattern-inside: |\n"
        "              def $BIND(...):\n"
        "                ...\n"
        "                return $R\n"
        "              ...\n"
        "          - pattern-not-inside: |\n"
        "              def $BIND(...):\n"
        "                ...\n"
        "                return $R1\n"
        "                ...\n"
        "                return $R2\n"
        "              ...\n"
        "          - metavariable-regex:\n"
        "              metavariable: $R\n"
        f"              regex: {PLACEHOLDER_RE}\n"
        "          - pattern: $BIND(...)\n"
    )
    for b in binds_of("$BIND", []):
        out += pat("pattern-not-inside", "def $BIND(...):\n  ...\n...\n" + b, 10)
    out += rebound_not_insides("len", ["len"], 10)
    return out


def scopes(kind: str) -> tuple[str, str]:
    """(pattern-either of function scopes, extra clauses) for a source that holds inside the rule's functions."""
    if kind == "caller":
        either = ""
        for d in ("def", "async def"):
            either += pat("pattern-inside", f"@$APP.$VERB(...)\n{d} $FN(...):\n  ...", 14)
        for d in ("def", "async def"):
            either += pat("pattern-inside", f"{d} $FN(..., $RQ: Request, ...):\n  ...", 14)
        return either, ""
    either = ""
    for d in ("def", "async def"):
        either += pat("pattern-inside", f"{d} $FN(...):\n  ...", 14)
    extra = ""
    for d in ("def", "async def"):
        extra += pat("pattern-not-inside", f"@$APP.$VERB(...)\n{d} $FN(...):\n  ...", 10)
    for d in ("def", "async def"):
        extra += pat("pattern-not-inside", f"{d} $FN(..., $RQ: Request, ...):\n  ...", 10)
    return either, extra


MUTATING = ("__setitem__", "update", "setdefault", "append", "extend", "insert", "add", "__ior__", "__iadd__")


def alias_source(kind: str, label: str) -> str:
    either, extra = scopes(kind)
    out = (
        "      # Semgrep tracks no aliases: a container changed through another name, or handed to a call that may\n"
        "      # change it, carries caller data from then on (G-002-04). D is read after A = D, A = D[k], A = D.get(k),\n"
        "      # A = D.setdefault(k, v) or a for loop over D, D.values() or D.items(), followed by A[k] = v, A |= v or a\n"
        "      # writing method on A or A[k]; after D is handed to a call before another argument (a call that may fill\n"
        "      # it; D after the value is a propagator below); or after a writing method on D.get(k) or D.setdefault(k)\n"
        "      # (the D.setdefault(k, []).append(v) idiom). It does not ask whether the written value is caller data.\n"
    )
    out += (label and f"      - label: {label}\n        patterns:\n" or "      - patterns:\n")
    out += "          - pattern-either:\n" + either + extra
    out += "          - pattern-either:\n              - patterns:\n                  - pattern-either:\n"
    for a in ("$A = $D", "$A = $D[$K]", "$A = $D.get(...)", "$A = $D.setdefault(...)", "for $A in $D:\n  ...",
              "for $A in $D.values():\n  ...", "for $K, $A in $D.items():\n  ..."):
        out += pat("pattern-inside", a + "\n...", 22)
    out += "                  - pattern-either:\n"
    muts = ["$A[$K2] = $X", "$A |= $X"] + [f"$A.{m}(...)" for m in MUTATING] + [f"$A[$K2].{m}(...)" for m in MUTATING]
    for m in muts:
        out += pat("pattern-inside", m + "\n...", 22)
    out += pat("pattern-inside", "$F(..., $D, ..., $X, ...)\n...", 14)
    for g in ("get", "setdefault"):
        for m in MUTATING:
            out += pat("pattern-inside", f"$D.{g}(...).{m}(...)\n...", 14)
    out += ("          - pattern: $D\n          - metavariable-regex:\n              metavariable: $D\n"
            "              regex: ^[A-Za-z_][A-Za-z0-9_]*$\n")
    return out


PROPAGATOR = (
    "      # A call that may fill a container it is given: a value handed to a call carries its taint into the\n"
    "      # arguments after it (Semgrep cannot propagate to an earlier argument; the alias source covers those).\n"
    "      - pattern: $FN(..., $X, ..., $L, ...)\n"
    "        from: $X\n"
    "        to: $L\n"
)

SCALARS = {"int": None, "float": None, "bool": None, "UUID": "uuid.UUID", "datetime": "datetime.datetime",
           "date": "datetime.date"}


def typed_sanitizer() -> str:
    """A parameter typed with a scalar type, only while the annotation is that type."""
    out = (
        "      # A parameter typed int, float, bool, UUID, date or datetime cannot carry SQL text, only while the\n"
        "      # annotation is that type (G-002-04): not where this file binds the name otherwise; UUID, date and\n"
        "      # datetime must come from uuid and datetime (Semgrep resolves the import).\n"
        "      - patterns:\n"
        "          - pattern-either:\n"
        "              - patterns:\n"
        "                  - pattern-either:\n"
    )
    typed = ""
    for d in ("def", "async def"):
        typed += pat("pattern-inside", f"{d} $FN(..., $P: $B, ...):\n  ...", 22)
    out += typed
    out += ("                  - metavariable-regex:\n                      metavariable: $B\n"
            "                      regex: ^(int|float|bool)$\n")
    out += "              - patterns:\n                  - pattern-either:\n" + typed
    out += "                  - pattern-either:\n"
    for name, qual in SCALARS.items():
        if qual:
            for d in ("def", "async def"):
                out += pat("pattern-inside", f"{d} $FN(..., $P: {qual}, ...):\n  ...", 22)
    out += "          - pattern: $P\n"
    out += rebound_not_insides("$B", ["int", "float", "bool"], 10)
    return out


def drop_typed_exclusions(rule: str) -> str:
    """The typed parameter exclusions move from the sources to typed_sanitizer (which checks the binding)."""
    rule, n = re.subn(r"          # A parameter typed as a number, a bool, a UUID or a date cannot carry SQL text\.\n"
                      r"(?:          - pattern-not-inside: \|\n              (?:async )?def \$FN\(\.\.\., \$P: [\w.]+, \.\.\.\):\n"
                      r"                \.\.\.\n)+", "", rule)
    assert n == 1, n
    return rule


def main() -> None:
    src, dst = Path(sys.argv[1]), Path(sys.argv[2])
    keep_index = "--keep-index-assumption" in sys.argv
    text = src.read_text(encoding="utf-8")
    starts = [(m.start(), m.group(1)) for m in re.finditer(r"^  - id: ([\w-]+)\n", text, re.M)]
    spans = {rid: (a, starts[i + 1][0] if i + 1 < len(starts) else len(text)) for i, (a, rid) in enumerate(starts)}
    for rid in reversed(RULES):
        a, b = spans[rid]
        rule = text[a:b]
        kind = "parameter" if rid == "hermes-sql-built-from-parameter" else "caller"
        label = "CALLER" if rid == "hermes-sql-built-from-strings" else ""
        s0, s1 = rule.index("    pattern-sanitizers:\n"), rule.index("    pattern-sinks:\n")
        rule = rule[:s0] + sanitizers(rule[s0:s1]) + rule[s1:]
        p0 = rule.index("    pattern-propagators:\n")
        alias = "" if "--no-alias" in sys.argv else alias_source(kind, label)
        prop = "" if "--no-prop" in sys.argv else PROPAGATOR
        rule = rule[:p0] + alias + "    pattern-propagators:\n" + prop + rule[p0 + 26:]
        rule = drop_typed_exclusions(rule)
        if not keep_index:
            assert rule.count("      taint_assume_safe_indexes: true\n") == 1
            rule = rule.replace("      taint_assume_safe_indexes: true\n", "")
        text = text[:a] + rule + text[b:]
    dst.write_text(text, encoding="utf-8", newline="\n")
    print(dst, len(text.splitlines()), "lines")


if __name__ == "__main__":
    main()
