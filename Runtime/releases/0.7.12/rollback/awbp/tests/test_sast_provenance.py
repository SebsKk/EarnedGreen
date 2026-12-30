#!/usr/bin/env python3
"""Tests for two rules of the T3 SAST gate (awbp/templates/ci/sast_gate.py), owner ruling 2026-10-12:

1. One finding per weakness and place: findings of any rule or scanner with the same CWE on overlapping lines of
   one file are one finding (high if any is, every rule named).
2. Injection findings (CWE-77, 78, 89, 94, 95) in Python block only when the gate cannot prove that every value
   formatted into the string is a code constant. Anything not proved keeps blocking (fail closed).

    python -B awbp/tests/test_sast_provenance.py

Each case is a small repository with a base commit and a change; the gate is fed one finding in the documented
Semgrep JSON shape on the changed line, as CI does. The cases that must keep blocking come first: the rule may never
let outside input through. The constant cases come from a real pull request (FabrikamAirflow #325, 11 Oct 2026: a
schema constant, a loop over a literal dict, parameters every caller passes constants), plus their variants.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True

TESTS = Path(__file__).resolve().parent
GATE = TESTS.parent / "templates" / "ci" / "sast_gate.py"
PY = sys.executable
PASS: list[str] = []
FAIL: list[str] = []
ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8"}
ENV.pop("GITHUB_ACTIONS", None)


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail != '' and not condition else ''}")


def run(cmd, cwd=None):
    return subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=180)


def git(repo: Path, *args: str) -> str:
    out = run(["git", "-c", "user.name=eg-test", "-c", "user.email=eg-test@example.invalid", "-c",
               "commit.gpgsign=false", "-c", "core.autocrlf=false", *args], cwd=repo)
    if out.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)}: {out.stderr}")
    return out.stdout.strip()


MARK = "FLAGGED"  # the comment that marks the flagged line, in any language


def case(tmp: Path, name: str, files: dict[str, str], cwe: str = "CWE-89: SQL Injection", severity: str = "ERROR",
         flagged: str | None = None, extra: list[dict] | None = None):
    """A repository whose change adds `files`; the finding sits on the line marked # FLAGGED (in `flagged`, or the
    first file holding the mark). Returns the gate's output."""
    repo = tmp / name
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    for rel, text in files.items():
        p = repo / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "change")
    rel = flagged or next(r for r, t in files.items() if MARK in t)
    line = next(i for i, t in enumerate(files[rel].splitlines(), 1) if MARK in t)
    results = [{"check_id": "fictional.injection", "path": rel, "start": {"line": line}, "end": {"line": line},
                "extra": {"severity": severity, "message": "string handed to an interpreter",
                          "metadata": {"cwe": [cwe]}}}] + (extra or [])
    (tmp / f"{name}.json").write_text(json.dumps({"results": results, "errors": []}), encoding="utf-8")
    return run([PY, "-B", str(GATE), "--base", base, "--semgrep", str(tmp / f"{name}.json")], cwd=repo)


def blocks(out) -> bool:
    return out.returncode == 1 and "BLOCK " in out.stdout


def proved(out) -> bool:
    return out.returncode == 0 and "built only from code constants" in out.stdout and "BLOCK " not in out.stdout


# --- 1. What must keep blocking ------------------------------------------------------------------------------------
MUST_BLOCK = {
    "a caller passes request data": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n",
        "app/api.py": "from app.db import rows\n\n\ndef view(conn, request):\n    return rows(conn, request.args['t'])\n"},
    "one caller constant, one caller from input()": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn):\n    return rows(conn, 'users')\n\n\ndef b(conn):\n    return rows(conn, input())\n"},
    "the function is used as a value": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "HANDLERS = {'rows': rows}\n\n\ndef a(conn):\n    return rows(conn, 'users')\n"},
    "a module name rebound through global": {
        "app/db.py": "from sqlalchemy import text\nTABLE = 'users'\n\n\ndef switch(name):\n    global TABLE\n"
                     "    TABLE = name\n\n\ndef rows(conn):\n    return conn.execute(text(f'SELECT * FROM {TABLE}'))  # FLAGGED\n"},
    "an imported name": {
        "app/db.py": "from sqlalchemy import text\nfrom app.config import TABLE\n\n\ndef rows(conn):\n"
                     "    return conn.execute(text(f'SELECT * FROM {TABLE}'))  # FLAGGED\n",
        "app/config.py": "import os\nTABLE = os.environ['T']\n"},
    "an attribute": {
        "app/db.py": "from sqlalchemy import text\n\n\nclass Repo:\n    def rows(self, conn):\n"
                     "        return conn.execute(text(f'SELECT * FROM {self.table}'))  # FLAGGED\n"},
    "a loop over a dict that is changed in place": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef wipe(conn, extra):\n    tables = {'a': 1}\n"
                     "    tables[extra] = 2\n    for t in tables:\n"
                     "        conn.execute(text(f'DELETE FROM {t}'))  # FLAGGED\n"},
    "a loop over a call's result": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef wipe(conn):\n    for t in conn.list_tables():\n"
                     "        conn.execute(text(f'DELETE FROM {t}'))  # FLAGGED\n"},
    "the environment": {
        "app/db.py": "import os\nfrom sqlalchemy import text\n\n\ndef rows(conn):\n"
                     "    return conn.execute(text(f\"SELECT * FROM {os.environ.get('T')}\"))  # FLAGGED\n"},
    "a module name set twice": {
        "app/db.py": "import sys\nfrom sqlalchemy import text\nTABLE = 'users'\nTABLE = sys.argv[1]\n\n\n"
                     "def rows(conn):\n    return conn.execute(text(f'SELECT * FROM {TABLE}'))  # FLAGGED\n"},
    "a caller through module.function()": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn):\n    return rows(conn, 'users')\n",
        "app/api.py": "import app.db\n\n\ndef view(conn, name):\n    return app.db.rows(conn, name)\n"},
    "a method's parameter": {
        "app/db.py": "from sqlalchemy import text\n\n\nclass Repo:\n    def rows(self, conn, table):\n"
                     "        return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn):\n    return Repo().rows(conn, 'users')\n"},
    "a parameter nobody calls": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n"},
    "a caller spreading *args": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn, args):\n    return rows(conn, *args)\n"},
    "a caller importing it under another name": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn):\n    return rows(conn, 'users')\n",
        "app/api.py": "from app.db import rows as fetch\n\n\ndef view(conn, name):\n    return fetch(conn, name)\n"},
    "a file the gate cannot parse": {
        "app/db.py": "from sqlalchemy import text\nTABLE = 'users'\n\n\ndef rows(conn):\n"
                     "    return conn.execute(text(f'SELECT * FROM {TABLE}'))  # FLAGGED\n\ndef broken(:\n"},
    "a dict with a computed key": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef wipe(conn, name):\n    tables = {name: 1, 'b': 2}\n"
                     "    for t, _ in tables.items():\n        conn.execute(text(f'DELETE FROM {t}'))  # FLAGGED\n"},
    "a call inside the f-string": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn):\n"
                     "    return conn.execute(text(f'SELECT * FROM {conn.default_table()}'))  # FLAGGED\n"},
    "a shell command from argv (CWE-78)": {
        "app/run.py": "import os\nimport sys\n\n\ndef clean():\n    path = sys.argv[1]\n"
                      "    os.system(f'rm -rf {path}')  # FLAGGED\n"},
    "a %-formatted query with a parameter from a caller": {
        "app/db.py": "def rows(cur, table):\n    cur.execute('SELECT * FROM %s' % table)  # FLAGGED\n\n\n"
                     "def a(cur, req):\n    return rows(cur, req.form['t'])\n"},
    "a .format() query with a local from a call": {
        "app/db.py": "def rows(cur):\n    table = cur.pick()\n"
                     "    cur.execute('SELECT * FROM {}'.format(table))  # FLAGGED\n"},
    "a name holding a query built from input": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn):\n    sql = 'SELECT * FROM ' + input()\n"
                     "    return conn.execute(text(sql))  # FLAGGED\n"},
    "an inner function rebinding it with nonlocal": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn):\n    t = 'users'\n\n    def pick():\n"
                     "        nonlocal t\n        t = input()\n    pick()\n"
                     "    return conn.execute(text(f'SELECT * FROM {t}'))  # FLAGGED\n"},
    "a caller whose spread shifts the positions": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(parts):\n    return rows(*parts, 'users')\n"},
    "a method sharing its name with a constant-called function": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n    return table\n\n\n"
                     "class Repo:\n    def rows(self, table):\n"
                     "        return self.conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn):\n    rows(conn, 'users')\n    return Repo().rows(input())\n"},
    "a dict with ** unpacking": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef wipe(conn, more):\n    tables = {**more, 'a': 1}\n"
                     "    for t in tables:\n        conn.execute(text(f'DELETE FROM {t}'))  # FLAGGED\n"},
    "a walrus assignment": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn):\n    if (t := input()):\n"
                     "        return conn.execute(text(f'SELECT * FROM {t}'))  # FLAGGED\n"},
}

# --- 2. What the gate may prove constant ----------------------------------------------------------------------------
PROVED = {
    "a module constant (PR #325 line 210, the schema)": {
        "app/db.py": "from sqlalchemy import text\nSCHEMA = 'eu_tenders'\n\n\ndef wipe(conn):\n"
                     "    conn.execute(text(f'DELETE FROM {SCHEMA}.partner_scores'))  # FLAGGED\n"},
    "a loop over a literal dict's keys, with a comprehension reusing the name (PR #325 line 210)": {
        "app/db.py": "from sqlalchemy import text\nSCHEMA = 'eu_tenders'\n\n\ndef build(conn, a, b):\n"
                     "    tables = {'partner_scores': a, 'partner_features': b}\n"
                     "    for table, df in tables.items():\n"
                     "        conn.execute(text(f'DELETE FROM {SCHEMA}.{table}'))  # FLAGGED\n"
                     "    print(', '.join(f'{table} {len(df)}' for table, df in tables.items()))\n"},
    "parameters every caller passes constants (PR #325 lines 226 and 258)": {
        "app/db.py": "from sqlalchemy import text\nSCHEMA = 'eu_tenders'\nPROJECT_SQL = 'SELECT 1'\n\n\n"
                     "def embeddings(engine, table, key, frame, text_sql):\n"
                     "    return engine.execute(text(f'SELECT {key} FROM {SCHEMA}.{table}'))  # FLAGGED\n\n\n"
                     "def build(engine, projects, calls):\n"
                     "    embeddings(engine, 'project_embeddings', 'reference', projects, PROJECT_SQL)\n"
                     "    embeddings(engine, table='call_embeddings', key='topic', frame=calls, text_sql=PROJECT_SQL)\n",
        "app/other.py": "embeddings = []\n\n\ndef unrelated():\n    return embeddings\n"},
    "a caller in another module importing it": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n",
        "app/api.py": "from app.db import rows\nNAME = 'users'\n\n\ndef view(conn):\n    return rows(conn, NAME)\n"},
    "a default every caller leaves in place": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef rows(conn, table='users'):\n"
                     "    return conn.execute(text(f'SELECT * FROM {table}'))  # FLAGGED\n\n\n"
                     "def a(conn):\n    return rows(conn)\n"},
    "a query held in a module constant": {
        "app/db.py": "from sqlalchemy import text\nSCHEMA = 'eu'\nSQL = f'SELECT * FROM {SCHEMA}.calls'\n\n\n"
                     "def rows(conn):\n    return conn.execute(text(SQL))  # FLAGGED\n"},
    "a loop over a literal tuple": {
        "app/db.py": "from sqlalchemy import text\n\n\ndef wipe(conn):\n    for t in ('a', 'b'):\n"
                     "        conn.execute(text(f'DELETE FROM {t}'))  # FLAGGED\n"},
    "a shell command from a module constant (CWE-78)": {
        "app/run.py": "import os\nTARGET = '/tmp/build'\n\n\ndef clean():\n    os.system(f'rm -rf {TARGET}')  # FLAGGED\n"},
}


def test_must_block(tmp: Path) -> None:
    for i, (name, files) in enumerate(MUST_BLOCK.items()):
        cwe = "CWE-78: OS Command Injection" if "CWE-78" in name else "CWE-89: SQL Injection"
        out = case(tmp, f"b{i}", files, cwe=cwe)
        check(f"still blocks: {name}", blocks(out) and "built only from code constants" not in out.stdout,
              out.stdout + out.stderr)


def test_proved(tmp: Path) -> None:
    for i, (name, files) in enumerate(PROVED.items()):
        cwe = "CWE-78: OS Command Injection" if "CWE-78" in name else "CWE-89: SQL Injection"
        out = case(tmp, f"p{i}", files, cwe=cwe)
        check(f"proved constant, reported not blocking: {name}", proved(out), out.stdout + out.stderr)


def test_scope_of_the_rule(tmp: Path) -> None:
    const = PROVED["a module constant (PR #325 line 210, the schema)"]
    out = case(tmp, "s1", const, cwe="CWE-327: Broken crypto")
    check("another weakness on a constant string still blocks (the rule is for injection only)", blocks(out),
          out.stdout)
    # JavaScript that happens to be valid Python too: only the file's language decides, never whether it parses
    js = {"app/db.js": "SCHEMA = 'eu'\nconn.query('DELETE FROM ' + SCHEMA) // FLAGGED\n"}
    out = case(tmp, "s2", js)
    check("another language still blocks (only Python is read)", blocks(out), out.stdout)
    out = case(tmp, "s3", const, severity="WARNING")
    check("a medium finding stays a plain new medium note", out.returncode == 0 and "new medium" in out.stdout
          and "built only from code constants" not in out.stdout, out.stdout)
    out = case(tmp, "s4", const)
    check("the note says why it is constant", "SCHEMA is a module constant" in out.stdout, out.stdout)


def test_merge(tmp: Path) -> None:
    files = {"app/db.py": "import hashlib\n\n\ndef h(t):\n    return hashlib.md5(t)  # FLAGGED\n"}
    line = 5

    def row(rule, sev, cwe, start=line, end=line):
        return {"check_id": rule, "path": "app/db.py", "start": {"line": start}, "end": {"line": end},
                "extra": {"severity": sev, "message": f"msg {rule}", "metadata": {"cwe": [cwe]}}}

    out = case(tmp, "m1", files, cwe="CWE-327: weak hash", severity="WARNING",
               extra=[row("second.rule", "ERROR", "CWE-327: weak hash")])
    block_lines = [ln for ln in out.stdout.splitlines() if ln.startswith("BLOCK ")]
    check("two rules, one weakness, one line: one BLOCK naming both, high wins, message of the high one",
          len(block_lines) == 1 and "fictional.injection" in block_lines[0] and "second.rule" in block_lines[0]
          and "msg second.rule" in block_lines[0] and "NOTE new medium" not in out.stdout, out.stdout)
    out = case(tmp, "m2", files, cwe="CWE-327: weak hash", extra=[row("other.rule", "ERROR", "CWE-79: XSS")])
    check("two weaknesses on one line stay two findings", out.stdout.count("BLOCK ") == 2, out.stdout)
    out = case(tmp, "m3", files, cwe="CWE-327: weak hash",
               extra=[row("range.rule", "ERROR", "CWE-327", start=line - 1, end=line)])
    check("overlapping line ranges of one weakness merge", out.stdout.count("BLOCK ") == 1, out.stdout)
    out = case(tmp, "m4", files, cwe="CWE-327: weak hash",
               extra=[row("far.rule", "ERROR", "CWE-327", start=1, end=2)])
    check("the same weakness on separate lines stays separate", out.stdout.count("BLOCK ") + out.stdout.count(
        "NOTE ") >= 2 and "far.rule" in out.stdout and "fictional.injection" in out.stdout, out.stdout)
    nocwe = {"check_id": "no.cwe", "path": "app/db.py", "start": {"line": line}, "end": {"line": line},
             "extra": {"severity": "ERROR", "message": "m"}}
    out = case(tmp, "m5", files, cwe="CWE-327: weak hash", extra=[nocwe])
    check("a finding without a CWE is never merged", out.stdout.count("BLOCK ") == 2, out.stdout)
    out = case(tmp, "m6", files, cwe="CWE-327: weak hash", extra=[row("second.rule", "ERROR", "CWE-327: weak hash")])
    check("the summary still counts every scanner finding", "2 finding(s)" in out.stdout, out.stdout)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    with tempfile.TemporaryDirectory(prefix="eg-sast-prov-", ignore_cleanup_errors=True) as raw:
        tmp = Path(raw)
        for name, fn in (("block", test_must_block), ("proved", test_proved), ("scope", test_scope_of_the_rule),
                         ("merge", test_merge)):
            area = tmp / name
            area.mkdir()
            try:
                fn(area)
            except Exception as exc:  # a crash in one area is a failure, not a silent stop
                check(f"{name} area ran without crashing", False, repr(exc))
    for row in FAIL:
        print("FAIL " + row)
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    sys.exit(main())
