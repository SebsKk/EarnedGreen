"""The shared sanitizer list (G-002-04): literal names, so Semgrep prefilters and stays fast."""

import os

PLACEHOLDER_RE = r"^f?[\"'](\$\{len\([A-Za-z_][A-Za-z0-9_.]*\)(\s*[+-]\s*[0-9]+)?\}|\$[0-9]+|%s|\?)[\"']$"


def block(lines, indent):
    return "".join(" " * indent + l + "\n" if l else "\n" for l in lines)


def pat(key, body, indent):
    return " " * indent + f"- {key}: |\n" + block(body.splitlines(), indent + 4)


def bind_forms(n, imports=True):
    """Statements that bind the name n (the language reference's Naming and binding), as Semgrep patterns."""
    forms = [
        f"def {n}(...):\n  ...",
        f"class {n}:\n  ...",
        f"import $M as {n}",
    ]
    if imports:
        forms += [f"from $M import {n}", f"from $M import $X as {n}"]
    forms += [
        f"<... {n} ...> = $V",
        f"for {n} in $I:\n  ...",
        f"for $A, {n} in $I:\n  ...",
        f"for {n}, $A in $I:\n  ...",
        f"with $E as {n}:\n  ...",
        f"try:\n  ...\nexcept $E as {n}:\n  ...",
    ]
    return forms


def not_rebound(n, indent, imports=True):
    """The use is outside every region where a binding of n holds: after it (deeper blocks included), anywhere in the
    function that holds it (a loop, or a use above it), in a function defined above a later def, class, import or
    assignment of n at the same level that mentions n, or in a function with a parameter n. A leading ... would
    say this in one pattern but makes Semgrep several times slower, so the regions are spelled out."""
    import os
    regions = os.environ.get("G_REGIONS", "after,fn,late").split(",")
    out = ""
    for b in bind_forms(n, imports):
        if "after" in regions:
            out += pat("pattern-not-inside", b + "\n...", indent)
        if "fn" in regions:
            out += pat("pattern-not-inside", "def $F(...):\n  ...\n" + "\n".join("  " + l for l in b.splitlines())
                       + "\n  ...", indent)
        if "late" in regions and b.startswith(("def ", "class ", "from ", "<... ")):
            out += pat("pattern-not-inside", f"def $F(...):\n  ...\n  <... {n} ...>\n  ...\n...\n" + b, indent)
    out += pat("pattern-not-inside", f"def $F(..., {n}, ...):\n  ...", indent)
    return out


STAR = tuple(os.environ.get("G_STAR", "after").split(",")) and (("from $M import *" + chr(10) + "...",) if os.environ.get("G_STAR", "after") == "after" else ("from $M import *" + chr(10) + "...", "def $F(...):" + chr(10) + "  ..." + chr(10) + "..." + chr(10) + "from $M import *"))


def typed(annotation, indent):
    return (" " * indent + "- patterns:\n"
            + pat("pattern-inside", f"def $FN(..., $P: {annotation}, ...):\n  ...", indent + 4)
            + " " * (indent + 4) + "- pattern: $P\n")


def entry(comment, positives, name, imports=True):
    out = "".join(f"      # {c}\n" for c in comment)
    out += "      - patterns:\n          - pattern-either:\n" + positives
    out += not_rebound(name, 10, imports)
    for star in STAR:
        out += pat("pattern-not-inside", star, 10)
    return out


def sanitizer_entries():
    out = ""
    for n in ("int", "float", "bool"):
        out += entry([f"{n}(...), while {n} is the built-in (see above)."],
                     f"              - pattern: {n}(...)\n", n)
    bind = (
        "              - patterns:\n"
        + pat("pattern-inside", "def $BIND(...):\n  ...\n  return $R\n...", 18)
        + pat("pattern-not-inside", "def $BIND(...):\n  ...\n  return $R1\n  ...\n  return $R2\n...", 18)
        + "                  - metavariable-regex:\n                      metavariable: $R\n"
        + f"                      regex: {PLACEHOLDER_RE}\n"
        + "                  - pattern: $BIND(...)\n"
    )
    for b in (bind_forms("$BIND", imports=False) if os.environ.get("G_BINDALL") else ["def $BIND(...):" + chr(10) + "  ...", "<... $BIND ...> = $V"]):
        bind += pat("pattern-not-inside", "def $BIND(...):\n  ...\n...\n" + b + "\n...", 18)
    out += entry(["len(...), and a local helper whose only return is a placeholder ($3, ${len(params)}, %s or ?): its",
                  "result cannot carry the value it is given. Not trusted with a second return, when the file binds",
                  "the helper's name again after it, or when the file binds len."],
                 "              - pattern: len(...)\n" + ("" if __import__("os").environ.get("G_NOBIND") else bind), "len")
    out += entry(["uuid.UUID(...), UUID imported from uuid (Semgrep resolves the import), while the file does not",
                  "bind UUID otherwise."],
                 "              - pattern: uuid.UUID(...)\n", "UUID", imports=False)
    sqlpos = ""
    for mod in ("psycopg2", "psycopg"):
        for f in ("Identifier", "Literal", "Placeholder"):
            sqlpos += f"              - pattern: {mod}.sql.{f}(...)\n"
    out += entry(["psycopg's sql composition API (sql.Identifier, sql.Literal, sql.Placeholder), imported from",
                  "psycopg2 or psycopg, while the file does not bind sql otherwise."], sqlpos, "sql", imports=False)
    return out
