# Semgrep test target for hermes-semgrep.yml (semgrep --test pairs it by the name before the first dot).
# G-002-04: a star import may bring any name, int included, so no built-in is trusted in this file.
from fastapi import FastAPI, Request
from query_helpers import *

app = FastAPI()


@app.get("/rq002/star-import")
async def sql_after_star_import(db, name):
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE id = {int(name)}")


@app.get("/rq002/star-import-bound")
async def sql_bound_after_star_import(db, name):
    # Control: a bound parameter needs no sanitizer.
    # ok: hermes-sql-built-from-strings
    return await db.execute("SELECT * FROM notes WHERE id = $1", name)


async def sql_from_request_control(request: Request, conn):
    # Control: a Request value formatted into the query is a finding whatever this file binds (it also keeps
    # the rule reporting in this file when a mutation silences the cases above).
    term = request.query_params.get("q")
    # ruleid: hermes-sql-built-from-strings
    return await conn.execute(f"SELECT * FROM t WHERE x = '{term}'")
