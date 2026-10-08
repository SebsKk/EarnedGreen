"""Header and message text for the G-002-04 rewrite (exact before -> after replacements)."""

R = []

R.append(("""# Verified 2026-10-06 (after the RQ-002 review: no sanitizer from name spelling, ERROR only at a
# supported driver) with semgrep 1.179.0 (the version CI pins) in a throwaway WSL Ubuntu venv:
# `semgrep --test` passed every rule (each fires on its bad examples and stays quiet on its good
# ones) and `semgrep --validate` found no configuration error; the mutants in
# workstreams/2026-10-03-review-and-security/artifacts/fix-history-gaps-semgrep-bugback.py each
# turn a named rule test red from a green baseline. awbp/tests/test_ci_templates.py runs
# `semgrep --test` when semgrep is present and reports SKIP otherwise.
""", """# Test targets: also hermes-semgrep.shadow-*.py (semgrep --test pairs every hermes-semgrep.<x>.py
# with this file): the cases that rebind a built-in name, each in its own file because a binding
# reaches the whole module.
# Verified 2026-10-06 (after the RQ-002 re-check, G-002-04: no container lookup sanitizes, taint
# kept through item assignment, aliases, element writes and helpers, a sanitizer name counts only
# while it is the built-in or the imported object) with semgrep 1.179.0 (the version CI pins) in a
# throwaway WSL Ubuntu venv: `semgrep --test` passed every rule (each fires on its bad examples and
# stays quiet on its good ones) and `semgrep --validate` found no configuration error; the mutants
# in workstreams/2026-10-03-review-and-security/artifacts/fix-history-gaps-semgrep-bugback.py each
# turn a named rule test red from a green baseline. awbp/tests/test_ci_templates.py runs
# `semgrep --test` when semgrep is present and reports SKIP otherwise. The rule file is long
# because Semgrep has no "this name is not bound in the file" operator and a leading ... in a
# region makes it several times slower: each binding statement is spelled per name.
"""))

R.append(("""  # A value stops being caller data only where its provenance is provable inside the function:
  # a parameter typed int, float, bool, UUID, date or datetime; int(), float(), len(), bool(),
  # uuid.UUID(); psycopg2 sql.Identifier, sql.Literal, sql.Placeholder; an index into a value that
  # is not caller data (MAP[key]: Semgrep's taint_assume_safe_indexes, the result is an element of
  # MAP); MAP.get(key) where MAP was assigned, in this file, a dict literal whose keys and values
  # are all literals (strings, numbers, tuples or lists of them), and is not written to after it
  # in the same block (no reassignment, MAP[k] = v, |= or writing dict method: update,
  # setdefault, pop, popitem, clear, __setitem__); a local helper whose only return is a
  # placeholder ($3, ${len(params)}, %s or ?); a tuple target given a literal. Name spelling never
  # sanitizes: an UPPER_CASE mapping filled with caller data, or a helper handed an UPPER_CASE
  # argument it ignores, keeps the taint (G-002-04).
  # Lists kept, each a closed set: SQL statement and clause keywords (the SQL standard); HTTP verbs
  # a route decorator can name; Python scalar types and number returning built-ins; psycopg2's sql
  # API; the supported drivers' query methods and query parameter names (their documented APIs);
  # Python literal syntax; the writing methods of Python's dict.
  # Outside these rules (no finding, a reviewer reads them): SQL joined from fragments without a
  # formatted SQL looking string (" ".join([...]), a fragment list joined into the query
  # argument directly); helpers in another function, file or module (the rules are
  # intraprocedural: a route that hands a value to a helper which builds and runs the SQL gives
  # only the helper's WARNING); a value checked by a regex or an `in` test before use still fires;
  # an allow list picked at run time (allowed = A if admin else B) or applied by an opaque helper
  # keeps the finding; a module dict written to from another function is not seen.
""", """  # A value stops being caller data only where its provenance is provable inside the function
  # (G-002-04, RQ-002 re-check): a parameter typed int, float, bool, UUID, date or datetime (UUID,
  # date and datetime as imported from uuid and datetime: Semgrep resolves the import); int(),
  # float(), bool(), len(), uuid.UUID(); psycopg's sql.Identifier, sql.Literal, sql.Placeholder; a
  # local helper whose only return is a placeholder ($3, ${len(params)}, %s or ?); a tuple target
  # given a literal. Each name counts only where no binding of it reaches the use: a def, class,
  # import, assignment (any target, := included), for, with or except target, parameter or star
  # import of that name, in the same function (above or below the use) or at module level (above
  # the use, or below a function that mentions it), makes it something else and the finding stays.
  # No container lookup sanitizes: MAP.get(key) and MAP[key] keep the key's taint, whatever MAP was
  # assigned, because nothing inside one function proves that MAP still holds only its literals
  # (another function or module, an alias or a helper may have written to it). A reviewed lookup is
  # suppressed on the line Semgrep reports, with the rule id and the reason on that same line:
  #   ... ORDER BY {col}")  # nosemgrep: hermes-sql-built-from-strings  # eg-reason: <why col is fixed>
  # (sast_gate.py blocks an added nosemgrep that has no eg-reason). Taint is kept through item
  # assignment (D[k] = v), the writing methods of dict, list and set, a container changed through an
  # alias or an element taken out of it, a container handed to a call, and a loop (a write later in
  # the loop reaches a read earlier in it). Name spelling never sanitizes (G-002-04).
  # Lists kept, each a closed set: SQL statement and clause keywords (the SQL standard); HTTP verbs
  # a route decorator can name; Python's scalar types and number returning built-ins; Python's name
  # binding statements (the language reference); the writing methods of dict, list and set;
  # psycopg's sql API; the supported drivers' query methods and query parameter names (their
  # documented APIs); Python literal syntax.
  # Outside these rules (no finding, a reviewer reads them): SQL joined from fragments without a
  # formatted SQL looking string (" ".join([...]), a fragment list joined into the query
  # argument directly); helpers in another function, file or module (the rules are
  # intraprocedural: a route that hands a value to a helper which builds and runs the SQL gives
  # only the helper's WARNING); a value checked by a regex or an `in` test before use still fires;
  # an allow list picked at run time (allowed = A if admin else B) or applied by an opaque helper
  # keeps the finding; a container written in another function or module, reached through an
  # attribute (self.d) or through a chain of aliases (B = A = D) is not seen; nor runtime patching
  # of a built-in (builtins.int = f) or a name bound by nested unpacking (for a, (b, int) in ...).
"""))

R.append(("""      psycopg, ? for sqlite3, :name for SQLAlchemy text()), and take identifiers from a dict
      literal in this file (MAP.get(key) or MAP[key]) or psycopg2 sql.Identifier.
""", """      psycopg, ? for sqlite3, :name for SQLAlchemy text()), and take identifiers from psycopg
      sql.Identifier or a fixed mapping in code; a reviewed lookup takes
      "# nosemgrep: hermes-sql-built-from-strings  # eg-reason: <why>" on the reported line.
"""))

R.append(("""      of the SQL. Bind values as parameters and take identifiers from a dict literal in this file;
      if every caller passes a constant, say so in a comment or move the value into a constant.
""", """      of the SQL. Bind values as parameters and take identifiers from a fixed mapping in code (a
      reviewed lookup takes nosemgrep with an eg-reason on the reported line); if every caller
      passes a constant, say so in a comment or move the value into a constant.
"""))


def apply(text: str) -> str:
    for old, new in R:
        assert text.count(old) == 1, old[:80]
        text = text.replace(old, new)
    return text
