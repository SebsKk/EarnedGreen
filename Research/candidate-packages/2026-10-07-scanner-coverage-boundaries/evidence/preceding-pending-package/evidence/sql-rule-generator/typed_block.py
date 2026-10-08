"""Typed parameters (G-002-04): source exclusions by resolved type, and a source that takes them back where the
file binds the type's name otherwise."""
import re

from san_block import pat, bind_forms
from alias_block import regex, VERBS

EXCLUDED = ("int", "float", "bool", "uuid.UUID", "datetime.date", "datetime.datetime")
NAMES = {"int": True, "float": True, "bool": True, "UUID": False, "date": False, "datetime": False}  # name: from-imports


def exclusions(indent: int = 10) -> str:
    out = (" " * indent + "# A parameter typed as a number, a bool, a UUID or a date cannot carry SQL text (UUID, date and\n"
           + " " * indent + "# datetime as imported from uuid and datetime: Semgrep resolves the import). The next source\n"
           + " " * indent + "# takes the parameter back where the file binds that name otherwise (G-002-04).\n")
    for t in EXCLUDED:
        out += pat("pattern-not-inside", f"def $FN(..., $P: {t}, ...):\n  ...", indent)
    return out


def regions(b: str, n: str) -> list[str]:
    out = [b + "\n...", "def $F(...):\n  ...\n" + "\n".join("  " + l for l in b.splitlines()) + "\n  ..."]
    if b.startswith(("def ", "class ", "from ", "<... ")):
        out.append(f"def $F(...):\n  ...\n  <... {n} ...>\n  ...\n...\n" + b)
    return out


def shadow_source(kind: str, label: str) -> str:
    out = ("      # A parameter typed int, float, bool, UUID, date or datetime where this file binds that name otherwise\n"
           "      # (a def, class, import, assignment, loop, with or except target, or star import that reaches the\n"
           "      # function): the annotation proves nothing, so the parameter is a source again (G-002-04).\n")
    out += (f"      - label: {label}\n        patterns:\n" if label else "      - patterns:\n")
    if kind == "caller":
        out += pat("pattern-inside", "@$APP.$VERB(...)\ndef $FN(..., $P: $T, ...):\n  ...", 10)
        out += regex("$VERB", VERBS, 10)
    else:
        out += pat("pattern-inside", "def $FN(..., $P: $T, ...):\n  ...", 10)
        out += pat("pattern-not-inside", "@$APP.$VERB(...)\ndef $FN(...):\n  ...", 10)
    out += "          - pattern: $P\n          - pattern-either:\n"
    for n, imports in NAMES.items():
        # (a metavariable-regex on $T inside this branch does not see the outer binding, so the type is spelled)
        out += "              - patterns:\n" + pat("pattern-inside", f"def $FN(..., $P: {n}, ...):\n  ...", 18)
        out += "                  - pattern-either:\n"
        for b in bind_forms(n, imports) + ["from $M import *"]:
            for r in regions(b, n):
                out += pat("pattern-inside", r, 22)
    return out


def replace_exclusions(rule: str) -> str:
    rule, k = re.subn(r"          # A parameter typed as a number, a bool, a UUID or a date cannot carry SQL text\.\n"
                      r"(?:          - pattern-not-inside: \|\n              (?:async )?def \$FN\(\.\.\., \$P: [\w.]+, \.\.\.\):\n"
                      r"                \.\.\.\n)+", lambda m: exclusions(), rule)
    assert k == 2 or k == 1, k
    return rule
