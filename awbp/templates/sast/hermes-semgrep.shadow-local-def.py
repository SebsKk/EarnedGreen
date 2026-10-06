# Semgrep test target for hermes-semgrep.yml (semgrep --test pairs it by the name before the first dot).
# G-002-04, GPT's re-check case 4: a local function named int is not the built-in. The SQL rules trust int only
# where no binding of the name reaches the use; the rebinding cases live in their own files so that a module
# level binding cannot hide what the controls in hermes-semgrep.py prove.
from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/rq002/local-int")
async def sql_local_function_named_int(db, name):
    def int(value):
        return value

    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE id = {int(name)}")


@app.get("/rq002/local-int-later")
async def sql_local_int_bound_after_use(db, names):
    # Bound after the use in the same function: on the second pass of the loop int is the local function.
    for name in names:
        # ruleid: hermes-sql-built-from-strings
        await db.execute(f"SELECT * FROM notes WHERE id = {int(name)}")

        def int(value):
            return value


@app.get("/rq002/int-elsewhere")
async def sql_int_outside_those_functions(db, ident, limit: int, price):
    # Controls: the local int functions above belong to their own functions, so here int (as a call and as an
    # annotation) and float are the built-ins.
    # ok: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE id = {int(ident)} AND price > {float(price)} LIMIT {limit}")


async def sql_from_request_control(request: Request, conn):
    # Control: a Request value formatted into the query is a finding whatever this file binds (it also keeps
    # the rule reporting in this file when a mutation silences the cases above).
    term = request.query_params.get("q")
    # ruleid: hermes-sql-built-from-strings
    return await conn.execute(f"SELECT * FROM t WHERE x = '{term}'")
