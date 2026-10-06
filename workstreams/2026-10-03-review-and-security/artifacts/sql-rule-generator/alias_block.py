"""The alias source (G-002-04)."""
from san_block import pat

MUTATING = "__setitem__|update|setdefault|append|extend|insert|add|__ior__|__iadd__"
VERBS = "^(get|post|put|patch|delete|head|options|api_route|route|websocket)$"
# A value that is not a literal (a string without {, a number, None, True or False): Python literal syntax.
NOT_LITERAL = "^(?!(?:[rRbBuU]{0,2}\"[^\"{]*\"|[rRbBuU]{0,2}'[^'{]*'|-?[0-9][0-9_.]*|None|True|False)$)"


def fn(body: str) -> str:
    """A region that is the whole function holding body (so a loop or a later line counts too)."""
    return "def $FN(...):\n  ...\n" + "\n".join("  " + l for l in body.splitlines()) + "\n  ..."


def regex(var: str, rx: str, indent: int) -> str:
    return (" " * indent + "- metavariable-regex:\n" + " " * (indent + 4) + f"metavariable: {var}\n"
            + " " * (indent + 4) + f"regex: {rx}\n")


def alias_forms(indent: int) -> str:
    """The pattern-either items (at indent) after which, or in whose function, D is read as changed."""
    i = indent
    out = " " * i + "- patterns:\n" + " " * (i + 4) + "- pattern-either:\n"
    for a in ("$A = $D", "$A = $D[$K]", "for $A in $D:\n  ...", "for $K, $A in $D.items():\n  ..."):
        out += pat("pattern-inside", a + "\n...", i + 8)
    for a in ("$A = $D.$G(...)", "for $A in $D.$G(...):\n  ..."):
        out += " " * (i + 8) + "- patterns:\n" + pat("pattern-inside", a + "\n...", i + 12)
        out += regex("$G", "^(get|setdefault|values)$", i + 12)
    out += " " * (i + 4) + "- pattern-either:\n"
    for m in ("$A[$K2] = $X", "$A |= $X"):
        out += pat("pattern-inside", fn(m), i + 8)
    for m in ("$A.$M(...)", "$A[$K2].$M(...)"):
        out += " " * (i + 8) + "- patterns:\n" + pat("pattern-inside", fn(m), i + 12)
        out += regex("$M", f"^({MUTATING})$", i + 12)
    out += " " * i + "- patterns:\n" + pat("pattern-inside", fn("$F(..., $D, ..., $X, ...)"), i + 4)
    out += regex("$X", NOT_LITERAL, i + 4)
    out += " " * i + "- patterns:\n" + pat("pattern-inside", fn("$D.$G(...).$M(...)"), i + 4)
    out += regex("$G", "^(get|setdefault)$", i + 4) + regex("$M", f"^({MUTATING})$", i + 4)
    return out


COMMENT = (
    "      # Semgrep follows no alias (G-002-04): a container changed through another name, or handed to a call\n"
    "      # that may change it, is read as caller data. D is read so after A = D, A = D[k], A = D.get(k),\n"
    "      # A = D.setdefault(k, v) or a for loop over D, D.values() or D.items(), in a function that also has\n"
    "      # A[k] = v, A |= v or a writing method of dict, list or set on A or A[k]; and anywhere in a function that\n"
    "      # hands D to a call before another argument that is not a literal (the propagator below covers D after\n"
    "      # it) or calls a writing method on D.get(k) or D.setdefault(k) (D.setdefault(k, []).append(v)). It does\n"
    "      # not ask whether the written value is caller data; a chain of aliases (B = A = D), an attribute\n"
    "      # (self.d) or another function is not followed.\n"
)

D_READ = ("          - pattern: $D\n" + regex("$D", "^[A-Za-z_][A-Za-z0-9_]*$", 10))


def caller_alias_source(first: bool) -> str:
    out = COMMENT
    out += "      - label: CALLER\n        patterns:\n"
    out += "          - pattern-either:\n"
    out += "              - patterns:\n"
    out += pat("pattern-inside", "@$APP.$VERB(...)\ndef $FN(...):\n  ...", 18)
    out += regex("$VERB", VERBS, 18)
    out += pat("pattern-inside", "def $FN(..., $RQ: Request, ...):\n  ...", 14)
    out += "          - pattern-either:\n" + alias_forms(14)
    out += D_READ
    return out


def parameter_alias_source() -> str:
    out = "      # Data through an alias: as in hermes-sql-built-from-strings, inside any other function.\n"
    out += "      - patterns:\n"
    out += pat("pattern-inside", "def $FN(...):\n  ...", 10)
    out += pat("pattern-not-inside", "@$APP.$VERB(...)\ndef $FN(...):\n  ...", 10)
    out += pat("pattern-not-inside", "def $FN(..., $RQ: Request, ...):\n  ...", 10)
    out += "          - pattern-either:\n" + alias_forms(14)
    out += D_READ
    return out


PROPAGATOR = (
    "      # A value handed to a call carries its taint into the arguments after it: the call may fill them\n"
    "      # (fill(options, name) is the alias source above; Semgrep cannot propagate to an earlier argument).\n"
    "      - pattern: $FN(..., $X, ..., $L, ...)\n"
    "        from: $X\n"
    "        to: $L\n"
)
