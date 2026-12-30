#!/usr/bin/env python3
"""A data-store HINT is not a reachable store (issue-awbp-oracle-plan-data-marker).

oracle_plan marked the rank-4 `data` source available whenever a .env,
alembic.ini or docker-compose.yml sat at the root, any path had a `migrations`
component, or a *schema*.sql existed. Reproduced 2026-09-27: a repository whose
only rank-4 signal was a gitignored .env was reported STRONG with the evidence
line "data: store reachable: .env". A config file says a store is configured
somewhere; it does not show that any data can be reached from here.

The rule these checks pin:

    hints alone (.env, alembic.ini, docker-compose.yml, migrations, schema.sql)
        -> the data row is reported, available=False, and never makes STRONG
    evidence of reach (a fact-ledger summary with at least one derived fact,
    or a SQLite database file in the repo)
        -> available=True, rank 4

    python -B tests/test_fix_oracle_plan_data_marker.py
"""
from __future__ import annotations

import json
import shutil
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import oracle_plan          # noqa: E402

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' — ' + detail if detail else ''}")


def write(root: Path, rel: str, body: str = "x") -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(body, encoding="utf-8")
    return path


def data_row(repo: Path) -> dict | None:
    oracle_plan._NESTED_CACHE.clear()
    return {row["source"]: row for row in oracle_plan.detect(repo)}.get("data")


def verdict(repo: Path) -> str:
    oracle_plan._NESTED_CACHE.clear()
    return oracle_plan.plan(repo)["verdict"]


def test_env_alone_is_not_strong(base: Path) -> None:
    repo = base / "env-only"
    write(repo, ".env", "DATABASE_URL=postgres://localhost/app\n")
    write(repo, "app.py", "print(1)\n")
    row = data_row(repo)
    check(".env alone: data is not available", row is None or not row["available"],
          str(row and row["evidence"]))
    check(".env alone: verdict is not STRONG", verdict(repo) != "STRONG", verdict(repo))
    if row is not None:
        check(".env alone: evidence does not claim the store is reachable",
              "store reachable" not in row["evidence"], row["evidence"])


def test_every_hint_together_is_not_strong(base: Path) -> None:
    repo = base / "all-hints"
    write(repo, ".env", "DB_HOST=localhost\n")
    write(repo, "alembic.ini", "[alembic]\n")
    write(repo, "docker-compose.yml", "services: {db: {image: postgres}}\n")
    write(repo, "app/migrations/0001_initial.py", "x = 1\n")
    write(repo, "db/schema.sql", "CREATE TABLE t (id int);\n")
    row = data_row(repo)
    check("all five hints: data is not available", row is None or not row["available"],
          str(row and row["evidence"]))
    check("all five hints: verdict is not STRONG", verdict(repo) != "STRONG", verdict(repo))
    check("all five hints: the hints are still reported, not hidden",
          row is not None and ".env" in row["evidence"], str(row and row["evidence"]))


def test_fact_ledger_with_a_derived_fact_is_reach(base: Path) -> None:
    repo = base / "ledger"
    write(repo, ".env", "DB_HOST=localhost\n")
    write(repo, "reports/fact-ledger.json", json.dumps({
        "schema_version": 1, "provenance": "data",
        "facts": {"records.total": {"name": "records.total", "ok": True, "value": 42,
                                    "source": "SELECT count(*) FROM t", "error": ""}},
        "failed": [], "usable": True}))
    row = data_row(repo)
    check("a ledger with a derived fact: data is available",
          row is not None and row["available"], str(row and row["evidence"]))
    check("a ledger with a derived fact: verdict is STRONG", verdict(repo) == "STRONG",
          verdict(repo))


def test_fact_ledger_with_only_failed_facts_is_not_reach(base: Path) -> None:
    repo = base / "failed-ledger"
    write(repo, "reports/fact-ledger.json", json.dumps({
        "schema_version": 1, "provenance": "data",
        "facts": {"records.total": {"name": "records.total", "ok": False, "value": None,
                                    "source": "SELECT count(*) FROM t", "error": "timeout"}},
        "failed": ["records.total"], "usable": False}))
    row = data_row(repo)
    check("a ledger whose every fact failed: data is not available",
          row is None or not row["available"], str(row and row["evidence"]))


def test_sqlite_database_is_reach(base: Path) -> None:
    repo = base / "sqlite"
    (repo / "data").mkdir(parents=True)
    connection = sqlite3.connect(repo / "data" / "app.db")
    connection.execute("CREATE TABLE t (id int)")
    connection.commit()
    connection.close()
    write(repo, "notes.db", "not a database, just a file with that suffix")
    row = data_row(repo)
    check("a SQLite database in the repo: data is available",
          row is not None and row["available"], str(row and row["evidence"]))
    check("the evidence names the real database, not the impostor",
          row is not None and "app.db" in row["evidence"] and "notes.db" not in row["evidence"],
          str(row and row["evidence"]))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    base = Path(tempfile.mkdtemp(prefix="eg-fix-data-marker-"))
    try:
        test_env_alone_is_not_strong(base)
        test_every_hint_together_is_not_strong(base)
        test_fact_ledger_with_a_derived_fact_is_reach(base)
        test_fact_ledger_with_only_failed_facts_is_not_reach(base)
        test_sqlite_database_is_reach(base)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
