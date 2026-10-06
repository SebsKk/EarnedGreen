# Semgrep test target for hermes-semgrep.yml (semgrep --test pairs it by the name before the first dot).
# G-002-04: int imported from another module is not the built-in, here or in an annotation.
from fastapi import FastAPI, Request
from numbers_helpers import int

app = FastAPI()


@app.get("/rq002/imported-int")
async def sql_imported_int(db, name):
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE id = {int(name)}")


@app.get("/rq002/imported-int-typed")
async def sql_typed_with_imported_int(db, limit: int):
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes LIMIT {limit}")


@app.get("/rq002/bool-intact")
async def sql_bool_not_rebound(db, flag, size):
    # Controls: bool and len are not rebound in this file.
    # ok: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE archived = {bool(flag)} LIMIT {len(size)}")


async def sql_from_request_control(request: Request, conn):
    # Control: a Request value formatted into the query is a finding whatever this file binds (it also keeps
    # the rule reporting in this file when a mutation silences the cases above).
    term = request.query_params.get("q")
    # ruleid: hermes-sql-built-from-strings
    return await conn.execute(f"SELECT * FROM t WHERE x = '{term}'")
