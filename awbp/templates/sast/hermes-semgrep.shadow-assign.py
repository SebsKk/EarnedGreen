# Semgrep test target for hermes-semgrep.yml (semgrep --test pairs it by the name before the first dot).
# G-002-04: a name assigned or taken as a parameter is not the type or built-in it spells.
from datetime import date
from uuid import UUID

from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/rq002/uuid-reassigned")
async def sql_uuid_reassigned(db, ident):
    # UUID came from uuid, but the file assigns the name again below: Semgrep's import resolution alone would trust it.
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE id = '{UUID(ident)}'")


UUID = str


@app.get("/rq002/len-rebound")
async def sql_placeholder_helper_with_rebound_len(db, name):
    # len is rebound below, so ${len(params)} is not a number and the placeholder helper is not trusted.
    params = []

    def bind(value):
        params.append(value)
        return f"${len(params)}"

    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE name = {bind(name)}", *params)


def len(values):
    return values


def coerce(value, float):
    # A parameter named float: inside this function float is whatever the caller passed.
    return float(value)


@app.get("/rq002/float-parameter")
async def sql_float_as_parameter(db, price, float=str):
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE price > {float(price)}")


@app.get("/rq002/float-elsewhere")
async def sql_float_outside_that_function(db, price, day: date):
    # Controls: float is a parameter only of the functions above, so here it is the built-in; date is from datetime.
    # ok: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE price > {float(price)} AND day = '{day}'")


async def sql_from_request_control(request: Request, conn):
    # Control: a Request value formatted into the query is a finding whatever this file binds (it also keeps
    # the rule reporting in this file when a mutation silences the cases above).
    term = request.query_params.get("q")
    # ruleid: hermes-sql-built-from-strings
    return await conn.execute(f"SELECT * FROM t WHERE x = '{term}'")
