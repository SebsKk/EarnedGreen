#!/usr/bin/env python3
"""Write a repository's own Semgrep rule that makes its SQL query helpers sinks (RQ-002 G-002-05).

The shipped rule hermes-sql-built-from-strings (awbp/templates/sast/hermes-semgrep.yml, installed as
.earned-green/ci/hermes-semgrep.yml) is ERROR only when caller data in a SQL looking string reaches a supported
driver's query method; a repository helper such as read_multiple_records(query, params) gets the WARNING of
hermes-sql-string-from-caller, because Semgrep cannot see inside it. A repository that knows its helpers run the
query declares them here: this writes .earned-green/semgrep-sql-helpers.yml, the same rule (its sources, propagators
and sanitizers copied from the shipped file, so they never drift by hand) with id repo-sql-to-query-helper and the
helpers as its only sinks, severity ERROR. The eg-required workflow loads every .earned-green/semgrep-*.yml next to
the Hermes file and the public packs, and sast_gate.py blocks an ERROR on an added line.

    python -B awbp/sql_helper_rule.py --root <repo> --helper read_multiple_records [--helper run_query ...]
                                      [--keyword query] [--out .earned-green/semgrep-sql-helpers.yml] [--print]

A helper is a function or method name (letters, digits, underscore): read_multiple_records(q, ...) and
db.read_multiple_records(q, ...) both count, on the first argument, or on a keyword argument named by --keyword
(default query, sql and statement, as the driver sinks). The file is the repository's own: setup never writes,
refreshes or removes .earned-green/semgrep-*.yml. Run this again after an Earned Green update to take the newer
sources (the header records the sha256 of the shipped rule it was made from). Exit 2 on a bad helper name or when
the shipped rule no longer has the anchors this copies from.

Standard library only.
"""
from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
SOURCE = HERE / "templates" / "sast" / "hermes-semgrep.yml"
SOURCE_ID = "hermes-sql-built-from-strings"
RULE_ID = "repo-sql-to-query-helper"
DEFAULT_OUT = ".earned-green/semgrep-sql-helpers.yml"
NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
DEFAULT_KEYWORDS = ("query", "sql", "statement")


class RuleError(ValueError):
    pass


def source_block(text: str) -> str:
    """The text of the shipped SOURCE_ID rule, from its id line to the next rule (or the end)."""
    start = text.find(f"  - id: {SOURCE_ID}\n")
    if start < 0:
        raise RuleError(f"{SOURCE.name} has no rule {SOURCE_ID}")
    end = text.find("\n  - id: ", start + 1)
    return text[start:] if end < 0 else text[start:end + 1]


def build_rule(text: str, helpers: list[str], keywords: list[str]) -> str:
    """The repository rule file: SOURCE_ID's sources, propagators and sanitizers, the helpers as sinks."""
    bad = [h for h in helpers + keywords if not NAME.fullmatch(h)]
    if not helpers or bad:
        raise RuleError(f"helper and keyword names must be identifiers (letters, digits, underscore): {bad or 'none given'}")
    block = source_block(text)
    for anchor in ("    severity: ERROR\n", "    message: >-\n", "    metadata: ", "    pattern-sources:\n",
                   "    pattern-sinks:\n"):
        if block.count(anchor) != 1:
            raise RuleError(f"{SOURCE.name}: rule {SOURCE_ID} no longer has exactly one {anchor.strip()!r}; "
                            "update sql_helper_rule.py")
    head, rest = block.split("    message: >-\n", 1)
    _old_message, rest = rest.split("    metadata: ", 1)
    body, _old_sinks = rest.split("    pattern-sinks:\n", 1)
    names = "|".join(sorted(set(helpers)))
    kws = "|".join(sorted(set(keywords)))
    message = (f"    message: >-\n"
               f"      A value from the API caller (a route parameter or the request) is formatted into a SQL\n"
               f"      string that reaches one of this repository's query helpers ({', '.join(sorted(set(helpers)))}),\n"
               f"      declared in .earned-green as running its query argument as SQL. Pass values as bound\n"
               f"      parameters through the helper, and take identifiers from psycopg2 sql.Identifier; a\n"
               f"      reviewed fixed lookup carries nosemgrep plus eg-reason on its line.\n")
    sinks = ("    pattern-sinks:\n"
             "      # The query argument of a helper this repository declared (sql_helper_rule.py --helper).\n"
             "      - requires: SQL\n"
             "        patterns:\n"
             "          - pattern-either:\n"
             "              - pattern: $H($Q, ...)\n"
             "              - pattern: $O.$H($Q, ...)\n"
             "              - patterns:\n"
             "                  - pattern-either:\n"
             "                      - pattern: $H(..., $KW=$Q, ...)\n"
             "                      - pattern: $O.$H(..., $KW=$Q, ...)\n"
             "                  - metavariable-regex:\n"
             "                      metavariable: $KW\n"
             f"                      regex: ^({kws})$\n"
             "          - metavariable-regex:\n"
             "              metavariable: $H\n"
             f"              regex: ^({names})$\n"
             "          - focus-metavariable: $Q\n")
    head = head.replace(f"  - id: {SOURCE_ID}\n", f"  - id: {RULE_ID}\n", 1)
    digest = hashlib.sha256(block.encode("utf-8")).hexdigest()
    header = (f"# The repository's own Semgrep rule: its SQL query helpers are sinks, so caller data in a SQL\n"
              f"# string reaching one is ERROR (blocks on an added line). Written by Earned Green's\n"
              f"# awbp/sql_helper_rule.py from rule {SOURCE_ID} of hermes-semgrep.yml\n"
              f"# (sha256 of that rule's text: {digest}).\n"
              f"# Owned by this repository: setup never writes, refreshes or removes\n"
              f"# .earned-green/semgrep-*.yml; the eg-required workflow loads it. Run\n"
              f"#   python -B <Earned Green>/awbp/sql_helper_rule.py --root . "
              + " ".join(f"--helper {h}" for h in sorted(set(helpers)))
              + "\n# again after an Earned Green update to take the newer sources and sanitizers.\n")
    return header + "rules:\n" + head + message + "    metadata: " + body + sinks


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="sql_helper_rule.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--root", default=".", help="the repository root (default: this folder)")
    parser.add_argument("--helper", action="append", default=[], help="a query helper name (repeat for several)")
    parser.add_argument("--keyword", action="append", default=[],
                        help=f"a keyword argument that carries the query (default {', '.join(DEFAULT_KEYWORDS)})")
    parser.add_argument("--out", default=DEFAULT_OUT, help=f"the rule file, relative to --root (default {DEFAULT_OUT})")
    parser.add_argument("--source", default=str(SOURCE), help="the shipped hermes-semgrep.yml (default: beside this script)")
    parser.add_argument("--print", action="store_true", help="print the rule instead of writing it")
    args = parser.parse_args(argv)
    try:
        text = Path(args.source).read_text(encoding="utf-8")
        rule = build_rule(text, args.helper, args.keyword or list(DEFAULT_KEYWORDS))
    except (OSError, RuleError) as error:
        print(f"sql_helper_rule: {error}; nothing written", file=sys.stderr)
        return 2
    if args.print:
        sys.stdout.write(rule)
        return 0
    out = Path(args.out)
    if not out.name.startswith("semgrep-") or out.suffix != ".yml" or out.parent.as_posix() not in (".earned-green",):
        print(f"sql_helper_rule: --out must be .earned-green/semgrep-<name>.yml (the path eg-required loads), not "
              f"{args.out}; nothing written", file=sys.stderr)
        return 2
    target = Path(args.root) / out
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(rule, encoding="utf-8", newline="\n")
    print(f"wrote {out.as_posix()}: rule {RULE_ID}, sinks {', '.join(sorted(set(args.helper)))}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
