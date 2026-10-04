#!/usr/bin/env python3
"""T18: flag destructive operations in new Alembic migrations.

Shipped by Earned Green (awbp/templates/ci); copied to .earned-green/ci/ in a product
repository and run by the eg-required workflow. Standard library only.

    python -B migration_check.py --base <ref> [--paths DIR ...]   # new migrations since <ref>
    python -B migration_check.py --files a.py b.py                 # check these files as new

It parses each migration with Python's ast (it never imports or runs it) and reads upgrade()
and the module functions upgrade() calls. BLOCK findings (exit 1):
  drop_table, drop_column             op.drop_table, op.drop_column, batch_op.drop_column
  type_narrowing                      alter_column(type_=...) that narrows existing_type, or a
                                      type change with no existing_type, so it cannot be judged
  not_null_without_default            add_column(Column(..., nullable=False)) or
                                      alter_column(nullable=False) with no server_default
  missing_downgrade                   no downgrade(), an empty one, or one that raises
  raw_sql_destructive                 op.execute / conn.execute of a literal holding DROP TABLE,
                                      DROP COLUMN, TRUNCATE, DELETE without WHERE, ALTER ... TYPE
                                      or SET NOT NULL
WARN findings (printed, exit 0): renames, drop_constraint, create_index without
postgresql_concurrently=True, SQL the checker cannot read (built at runtime), an edited or
deleted existing migration, enum changes.

A BLOCK is accepted when the migration file itself records the plan, one line per kind:
    # eg-allow: drop_column -- <the expand and contract plan, 20 characters or more>
It then prints as ACK, so the plan is in the diff for the reviewer.

What it cannot see: operations built dynamically (getattr, helpers imported from other
modules), SQL assembled at runtime, table size and lock time, whether running code still reads
a dropped or renamed column, drift between models and the database (alembic check needs a
database), whether downgrade() really reverses upgrade(), data loss inside UPDATE statements,
and plain .sql migrations (not Alembic).
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

sys.dont_write_bytecode = True

BLOCK_KINDS = ("drop_table", "drop_column", "type_narrowing", "not_null_without_default",
               "missing_downgrade", "raw_sql_destructive")
ALLOW_RE = re.compile(r"#\s*eg-allow:\s*([a-z_]+)\s*--\s*(.+)$", re.M)
MIN_PLAN = 20
SKIP_DIRS = {".git", ".venv", "venv", "node_modules", "__pycache__", "site-packages"}

DESTRUCTIVE_SQL = [
    (re.compile(r"\bDROP\s+(TABLE|SCHEMA|DATABASE)\b", re.I), "DROP TABLE/SCHEMA"),
    (re.compile(r"\bDROP\s+COLUMN\b", re.I), "DROP COLUMN"),
    (re.compile(r"\bTRUNCATE\b", re.I), "TRUNCATE"),
    (re.compile(r"\bALTER\s+COLUMN\s+\S+\s+(SET\s+DATA\s+)?TYPE\b", re.I), "ALTER COLUMN ... TYPE"),
    (re.compile(r"\bSET\s+NOT\s+NULL\b", re.I), "SET NOT NULL"),
]
DELETE_RE = re.compile(r"\bDELETE\s+FROM\b", re.I)
WHERE_RE = re.compile(r"\bWHERE\b", re.I)
RENAME_SQL = re.compile(r"\bRENAME\s+(TO|COLUMN)\b", re.I)

STRING_TYPES = {"String", "VARCHAR", "Unicode", "CHAR", "NCHAR", "NVARCHAR"}
TEXT_TYPES = {"Text", "UnicodeText", "TEXT", "CLOB"}
INT_RANK = {"SmallInteger": 1, "SMALLINT": 1, "Integer": 2, "INTEGER": 2, "INT": 2, "BigInteger": 3, "BIGINT": 3}
NUMERIC_TYPES = {"Numeric", "NUMERIC", "DECIMAL"}
FLOAT_TYPES = {"Float", "FLOAT", "REAL", "Double", "DOUBLE_PRECISION"}
JSON_TYPES = {"JSON", "JSONB"}


@dataclass
class Finding:
    level: str      # BLOCK, WARN, ACK
    kind: str
    file: str
    line: int
    message: str


# ------------------------------------------------------------------ type comparison

def _type_of(node: ast.AST | None) -> tuple[str, list]:
    """(name, literal args) of a type expression such as sa.String(50) or postgresql.JSONB."""
    if node is None:
        return ("", [])
    if isinstance(node, ast.Call):
        name, _ = _type_of(node.func)
        args = []
        for a in node.args:
            args.append(a.value if isinstance(a, ast.Constant) else None)
        for kw in node.keywords:
            if kw.arg in ("length", "precision") and isinstance(kw.value, ast.Constant):
                args = [kw.value.value] + args[1:] if args else [kw.value.value]
            if kw.arg == "scale" and isinstance(kw.value, ast.Constant):
                args = (args + [None])[:1] + [kw.value.value]
        return (name, args)
    if isinstance(node, ast.Attribute):
        return (node.attr, [])
    if isinstance(node, ast.Name):
        return (node.id, [])
    return ("?", [])


def _family(name: str) -> str:
    if name in STRING_TYPES:
        return "string"
    if name in TEXT_TYPES:
        return "text"
    if name in INT_RANK:
        return "int"
    if name in NUMERIC_TYPES:
        return "numeric"
    if name in FLOAT_TYPES:
        return "float"
    if name in JSON_TYPES:
        return "json"
    if name in ("DateTime", "TIMESTAMP"):
        return "datetime"
    if name in ("Date", "DATE"):
        return "date"
    if name in ("Boolean", "BOOLEAN"):
        return "bool"
    if name in ("Enum", "ENUM"):
        return "enum"
    return "unknown"


def narrowing(old: tuple[str, list], new: tuple[str, list]) -> str | None:
    """A reason string when new narrows old, '' when it is the same or wider, None if unknown."""
    (on, oa), (nn, na) = old, new
    of, nf = _family(on), _family(nn)
    olen = oa[0] if oa else None
    nlen = na[0] if na else None
    if of == nf == "string":
        if olen is None and nlen is not None:
            return f"{on} without a length to {nn}({nlen})"
        if isinstance(olen, int) and isinstance(nlen, int) and nlen < olen:
            return f"{on}({olen}) to {nn}({nlen})"
        return ""
    if of == "text" and nf == "string":
        return f"{on} to {nn}({nlen if nlen is not None else ''})"
    if of in ("string", "text") and nf in ("string", "text"):
        return ""        # string to text widens
    if of == nf == "int":
        return f"{on} to {nn}" if INT_RANK[nn] < INT_RANK[on] else ""
    if of == "int" and nf in ("numeric", "float"):
        return ""
    if of == nf == "numeric":
        op, os_ = (oa + [None, None])[:2]
        np_, ns = (na + [None, None])[:2]
        if isinstance(op, int) and isinstance(np_, int) and np_ < op:
            return f"precision {op} to {np_}"
        if isinstance(os_, int) and isinstance(ns, int) and ns < os_:
            return f"scale {os_} to {ns}"
        return ""
    if of in ("numeric", "float") and nf == "int":
        return f"{on} to {nn} drops the fraction"
    if of == "datetime" and nf == "date":
        return f"{on} to {nn} drops the time"
    if of == "date" and nf == "datetime":
        return ""
    if of == nf == "json":
        return ""
    if of != nf and "unknown" not in (of, nf):
        return f"{on} to {nn} changes the type family; existing values may not convert"
    if of == nf and of != "unknown":
        return ""
    return None


# ------------------------------------------------------------------ AST walk

def _kw(call: ast.Call, name: str) -> ast.AST | None:
    for kw in call.keywords:
        if kw.arg == name:
            return kw.value
    return None


def _is_none(node: ast.AST | None) -> bool:
    return node is None or (isinstance(node, ast.Constant) and node.value is None)


def _is_false(node: ast.AST | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is False


def _literal(node: ast.AST) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Call) and node.args and _call_name(node).endswith("text"):
        return _literal(node.args[0])
    return None


def _call_name(call: ast.Call) -> str:
    f = call.func
    parts = []
    while isinstance(f, ast.Attribute):
        parts.append(f.attr)
        f = f.value
    if isinstance(f, ast.Name):
        parts.append(f.id)
    return ".".join(reversed(parts))


def _src(node: ast.AST) -> str:
    try:
        return ast.unparse(node)[:80]
    except Exception:
        return "<expr>"


class MigrationChecker:
    def __init__(self, path: Path, display: str):
        self.path, self.display = path, display
        self.findings: list[Finding] = []

    def add(self, level: str, kind: str, node: ast.AST | int, message: str) -> None:
        line = node if isinstance(node, int) else getattr(node, "lineno", 0)
        self.findings.append(Finding(level, kind, self.display, line, message))

    def run(self) -> list[Finding]:
        text = self.path.read_text(encoding="utf-8", errors="replace")
        try:
            tree = ast.parse(text)
        except SyntaxError as exc:
            self.add("BLOCK", "unparseable", exc.lineno or 0, f"cannot parse: {exc.msg}")
            return self.findings
        funcs = {n.name: n for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
        is_alembic = any(isinstance(n, (ast.Assign, ast.AnnAssign)) and "revision" in _src(n).split("=")[0]
                         for n in tree.body)
        if "upgrade" not in funcs:
            if is_alembic:
                self.add("BLOCK", "missing_upgrade", 1, "migration has no upgrade()")
            return self.findings
        for fn in self._reachable(funcs, "upgrade"):
            self._check_upgrade(fn)
        self._check_downgrade(funcs.get("downgrade"))
        self._apply_allows(text)
        return self.findings

    def _reachable(self, funcs: dict, start: str) -> list[ast.AST]:
        order, todo, seen = [], [start], set()
        while todo:
            name = todo.pop()
            if name in seen or name not in funcs or (name == "downgrade" and start != "downgrade"):
                continue
            seen.add(name)
            order.append(funcs[name])
            for node in ast.walk(funcs[name]):
                if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                    todo.append(node.func.id)
        return order

    def _receivers(self, fn: ast.AST) -> set[str]:
        names = {"op"}
        for node in ast.walk(fn):
            if isinstance(node, (ast.With, ast.AsyncWith)):
                for item in node.items:
                    if (isinstance(item.context_expr, ast.Call) and _call_name(item.context_expr).endswith("batch_alter_table")
                            and isinstance(item.optional_vars, ast.Name)):
                        names.add(item.optional_vars.id)
        return names

    def _check_upgrade(self, fn: ast.AST) -> None:
        receivers = self._receivers(fn)
        for node in ast.walk(fn):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
                continue
            method = node.func.attr
            recv = node.func.value
            on_op = isinstance(recv, ast.Name) and recv.id in receivers
            if method == "execute":
                self._check_sql(node)
                continue
            if not on_op:
                continue
            args = ", ".join(_src(a) for a in node.args[:2])
            if method == "drop_table":
                self.add("BLOCK", "drop_table", node, f"drop_table({args}) deletes the table and its data")
            elif method == "drop_column":
                self.add("BLOCK", "drop_column", node, f"drop_column({args}) deletes the column and its data")
            elif method == "alter_column":
                self._check_alter(node, args)
            elif method == "add_column":
                self._check_add(node, args)
            elif method in ("rename_table",):
                self.add("WARN", "rename", node, f"rename_table({args}) breaks running code that uses the old name")
            elif method == "drop_constraint":
                self.add("WARN", "drop_constraint", node, f"drop_constraint({args}) removes a guarantee on existing data")
            elif method == "create_index":
                conc = _kw(node, "postgresql_concurrently")
                if not (isinstance(conc, ast.Constant) and conc.value is True):
                    self.add("WARN", "index_lock", node,
                             f"create_index({args}) without postgresql_concurrently=True locks writes on a large table")

    def _check_alter(self, node: ast.Call, args: str) -> None:
        new_type = _kw(node, "type_")
        if new_type is not None:
            old_type = _kw(node, "existing_type")
            if old_type is None:
                self.add("BLOCK", "type_narrowing", node,
                         f"alter_column({args}) changes the type to {_src(new_type)} without existing_type, so "
                         "the checker cannot tell whether it narrows; add existing_type=")
            else:
                old, new = _type_of(old_type), _type_of(new_type)
                why = narrowing(old, new)
                if why is None:
                    self.add("BLOCK", "type_narrowing", node,
                             f"alter_column({args}) changes {_src(old_type)} to {_src(new_type)}; the checker cannot judge it")
                elif why:
                    self.add("BLOCK", "type_narrowing", node, f"alter_column({args}) narrows the type: {why}")
                if "enum" in (_family(old[0]), _family(new[0])):
                    self.add("WARN", "enum_change", node, f"alter_column({args}) changes an enum; check removed values")
        if _is_false(_kw(node, "nullable")) and _is_none(_kw(node, "server_default")):
            self.add("BLOCK", "not_null_without_default", node,
                     f"alter_column({args}, nullable=False) with no server_default fails on existing NULLs "
                     "or needs a backfill first")
        if _kw(node, "new_column_name") is not None:
            self.add("WARN", "rename", node, f"alter_column({args}) renames a column that running code may still read")

    def _check_add(self, node: ast.Call, args: str) -> None:
        for arg in node.args:
            if isinstance(arg, ast.Call) and _call_name(arg).split(".")[-1] == "Column":
                not_null = _is_false(_kw(arg, "nullable")) or (
                    isinstance(_kw(arg, "primary_key"), ast.Constant) and _kw(arg, "primary_key").value is True)
                if not_null and _is_none(_kw(arg, "server_default")):
                    col = _src(arg.args[0]) if arg.args else "?"
                    self.add("BLOCK", "not_null_without_default", node,
                             f"add_column({args.split(',')[0]}, {col} NOT NULL) has no server_default, so it fails "
                             "on a table that already has rows")

    def _check_sql(self, node: ast.Call) -> None:
        if not node.args:
            return
        sql = _literal(node.args[0])
        if sql is None:
            self.add("WARN", "sql_unreadable", node, f"execute({_src(node.args[0])}) builds SQL at runtime; not checked")
            return
        for pattern, label in DESTRUCTIVE_SQL:
            if pattern.search(sql):
                self.add("BLOCK", "raw_sql_destructive", node, f"execute() runs {label}: {sql.strip()[:80]!r}")
        for statement in sql.split(";"):
            if DELETE_RE.search(statement) and not WHERE_RE.search(statement):
                self.add("BLOCK", "raw_sql_destructive", node, f"execute() runs DELETE without WHERE: {statement.strip()[:80]!r}")
        if RENAME_SQL.search(sql):
            self.add("WARN", "rename", node, f"execute() renames: {sql.strip()[:80]!r}")

    def _check_downgrade(self, fn: ast.AST | None) -> None:
        if fn is None:
            self.add("BLOCK", "missing_downgrade", 1, "no downgrade(); the migration cannot be rolled back")
            return
        body = [s for s in fn.body if not (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))]
        if not body or all(isinstance(s, ast.Pass) for s in body):
            self.add("BLOCK", "missing_downgrade", fn, "downgrade() is empty; the migration cannot be rolled back")
            return
        for s in body:
            if isinstance(s, ast.Raise):
                self.add("BLOCK", "missing_downgrade", s, "downgrade() raises; the migration cannot be rolled back")
                return

    def _apply_allows(self, text: str) -> None:
        allowed = {}
        for kind, plan in ALLOW_RE.findall(text):
            if len(plan.strip()) >= MIN_PLAN:
                allowed[kind] = plan.strip()
            else:
                self.add("BLOCK", "allow_without_plan", 1,
                         f"eg-allow: {kind} needs a plan of {MIN_PLAN} characters or more, got {plan.strip()!r}")
        for f in self.findings:
            if f.level == "BLOCK" and f.kind in allowed:
                f.level = "ACK"
                f.message += f" [plan: {allowed[f.kind]}]"


# ------------------------------------------------------------------ discovery and git

def discover_dirs(root: Path) -> list[Path]:
    dirs = []
    for env in root.rglob("env.py"):
        if any(part in SKIP_DIRS for part in env.parts):
            continue
        versions = env.parent / "versions"
        if versions.is_dir():
            dirs.append(versions)
    return sorted(dirs)


def git_changes(root: Path, base: str, dirs: list[Path]) -> list[tuple[str, str]]:
    rels = [d.relative_to(root).as_posix() for d in dirs]
    if not rels:
        return []
    out = subprocess.run(["git", "diff", "--name-status", "--no-renames", base, "HEAD", "--", *rels],
                         cwd=root, capture_output=True, text=True)
    if out.returncode != 0:
        raise SystemExit(f"migration check: git diff against {base!r} failed: {out.stderr.strip()}")
    rows = []
    for line in out.stdout.splitlines():
        parts = line.split("\t")
        if len(parts) == 2 and parts[1].endswith(".py"):
            rows.append((parts[0][0], parts[1]))
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", default=".", help="repository root (default: current folder)")
    ap.add_argument("--base", help="git ref; check migrations added since it")
    ap.add_argument("--paths", nargs="*", help="migration folders (default: every versions/ next to an env.py)")
    ap.add_argument("--files", nargs="*", help="check these files as new migrations (no git)")
    ap.add_argument("--json", action="store_true", help="print findings as JSON")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    findings: list[Finding] = []
    checked: list[str] = []
    if a.files:
        for f in a.files:
            p = Path(f)
            checked.append(f)
            findings += MigrationChecker(p, p.as_posix()).run()
    else:
        dirs = [root / p for p in a.paths] if a.paths else discover_dirs(root)
        if not dirs:
            print("migration check: no Alembic versions/ folder found; nothing to check")
            return 0
        if not a.base:
            print("migration check: no --base given, so no way to tell new migrations; pass --base or --files")
            return 2
        for status, rel in git_changes(root, a.base, dirs):
            if status == "A":
                checked.append(rel)
                findings += MigrationChecker(root / rel, rel).run()
            elif status == "M":
                findings.append(Finding("WARN", "edited_migration", rel, 0,
                                        "an existing migration was edited; databases that already ran it will not rerun it"))
            elif status == "D":
                findings.append(Finding("WARN", "deleted_migration", rel, 0, "an existing migration was deleted"))
    if a.json:
        print(json.dumps({"checked": checked, "findings": [asdict(f) for f in findings]}, indent=2))
    else:
        for f in findings:
            print(f"{f.level} {f.file}:{f.line} {f.kind}: {f.message}")
        blocks = sum(f.level == "BLOCK" for f in findings)
        print(f"migration check: {len(checked)} new migration(s), {blocks} blocking, "
              f"{sum(f.level == 'WARN' for f in findings)} warning(s), {sum(f.level == 'ACK' for f in findings)} acknowledged")
        print("not checked: dynamic operations, runtime SQL, table size and lock time, code still reading "
              "dropped columns, model drift, downgrade correctness, .sql migrations")
    return 1 if any(f.level == "BLOCK" for f in findings) else 0


if __name__ == "__main__":
    sys.exit(main())
