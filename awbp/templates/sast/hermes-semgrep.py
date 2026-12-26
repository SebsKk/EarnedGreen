# Semgrep test target for hermes-semgrep.yml: run `semgrep --test` in this folder.
# A "ruleid:" comment says the next line must match that rule; "ok:" says it must not.
# Not installed into product repositories (it is full of deliberate findings).
# The SQL rules trust a built-in (int, float, bool, len) or an imported type only while the file binds that name
# nowhere else, so the cases that rebind one live in their own files: hermes-semgrep.shadow-*.py.
import os
import pickle
import subprocess
import uuid
from datetime import date

import httpx
import jwt
import requests
import yaml
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from psycopg2 import sql
from sqlalchemy import text

app = FastAPI()
log = __import__("logging").getLogger(__name__)


@app.get("/sql")
async def sql_cases(db, name, sort):
    # ruleid: hermes-sql-built-from-strings
    await db.fetch(f"SELECT * FROM notes WHERE name = '{name}'")
    # ruleid: hermes-sql-built-from-strings
    db.execute("SELECT * FROM notes WHERE name = '%s'" % name)
    # ruleid: hermes-sql-built-from-strings
    db.execute("SELECT * FROM notes WHERE name = " + name)
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    await db.fetch("SELECT * FROM notes WHERE name = $1", name)
    # A caller value inside text() is both rules' finding.
    # ruleid: hermes-sqlalchemy-text-from-strings, hermes-sql-built-from-strings
    db.execute(text(f"SELECT * FROM notes WHERE name = '{name}'"))
    # ruleid: hermes-sql-built-from-strings
    db.execute("SELECT * FROM notes WHERE name = '{}'".format(name))
    # ok: hermes-sqlalchemy-text-from-strings
    db.execute(text("SELECT * FROM notes WHERE name = :name"), {"name": name})
    # ruleid: hermes-order-by-from-request
    db.query().order_by(text(sort))
    # ok: hermes-order-by-from-request
    db.query().order_by(text("created_at desc"))


# hermes-sql-built-from-strings, narrowed after the history measurement (E2): caller values fire,
# queries built only from fixed fragments do not.
CONFIG_TABLES = {"a": ("table_a",), "b": ("table_b",)}
SORT_COLUMNS = {"new": "created_at", "old": "updated_at"}
EDITABLE = ("title", "body")
TABLE = "notes"


def _safe(v):
    return v.replace("'", "''")


@app.get("/sql/sorted")
async def sql_via_variable(db, sort):
    # Built in one statement and run in another: a WARNING where it is built, the ERROR at the driver call.
    # ruleid: hermes-sql-string-from-caller
    q = f"SELECT * FROM notes ORDER BY {sort}"
    # ruleid: hermes-sql-built-from-strings
    await db.fetch(q)


@app.get("/aegis/list")
def sql_escaper_into_repository_helper(search, status):
    # HermesPortal S2: values escaped by hand and quoted, then a repository helper runs the SQL.
    conditions = ["1=1"]
    if search:
        conditions.append(f"t.title ILIKE '%{_safe(search)}%'")
    if status:
        conditions.append(f"t.status = '{_safe(status)}'")
    where = " AND ".join(conditions)
    # A repository helper, not a supported driver call: it stays visible as a WARNING (G-002-05).
    # ruleid: hermes-sql-string-from-caller
    return read_multiple_records(f"SELECT * FROM t WHERE {where}")


async def sql_from_request(request: Request, conn):
    term = request.query_params.get("q")
    # ruleid: hermes-sql-built-from-strings
    return await conn.fetch(f"SELECT * FROM t WHERE x = '{term}'")


@app.get("/places")
async def sql_value_after_fixed_start(pool, ws_id, name):
    conds, params = ["workspace_id = $1::uuid"], [ws_id]
    if name:
        conds.append(f"name = '{name}'")
    where = " AND ".join(conds)
    # ruleid: hermes-sql-built-from-strings
    return await pool.fetch(f"SELECT * FROM p WHERE {where}", *params)


async def sql_identifier_from_caller(pool, table, row_id):
    # A helper: its caller decides the table, so it warns (the route that calls it is not seen).
    # ruleid: hermes-sql-built-from-parameter
    return await pool.fetchval(f"SELECT 1 FROM exposure.{table} WHERE id = $1::uuid", row_id)


def sql_helper_value(conn, name):
    # ruleid: hermes-sql-built-from-parameter
    return conn.execute(f"SELECT * FROM notes WHERE name = '{name}'")


@app.get("/search")
async def sql_helper_without_allow_list(pool, body):
    where = build_where(body)
    # ruleid: hermes-sql-built-from-strings
    return await pool.fetch(f"SELECT * FROM t WHERE {where}")


async def sql_table_from_fixed_map(pool, config_type, ws_id):
    # A key picks from a module dict: nothing in the function proves the dict still holds only its literals (any
    # function or module may have written to it), so the finding stays (G-002-04). A reviewed lookup carries
    # nosemgrep with an eg-reason on the same line, as sql_reviewed_fixed_lookup shows.
    entry = CONFIG_TABLES.get(config_type)
    if not entry:
        raise ValueError(config_type)
    # ruleid: hermes-sql-built-from-parameter
    return await pool.fetch(f"SELECT * FROM vextrum_v0.{entry[0]} WHERE workspace_id = $1::uuid", ws_id)


async def sql_sort_from_fixed_map(pool, sort):
    # The same for an index: MAP[key] is caller data when the key is (no taint_assume_safe_indexes).
    col = SORT_COLUMNS[sort]
    # ruleid: hermes-sql-built-from-parameter
    return await pool.fetch(f"SELECT * FROM t ORDER BY {col}")


async def sql_counter_placeholders(pool, ws_id, q, limit, offset):
    params = [ws_id]
    where = "workspace_id = $1::uuid"
    idx = 2
    if q:
        where += f" AND (title ILIKE ${idx} OR summary ILIKE ${idx})"
        params.append(f"%{q}%")
        idx += 1
    params.extend([limit, offset])
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    return await pool.fetch(f"SELECT * FROM e WHERE {where} LIMIT ${idx} OFFSET ${idx + 1}", *params)


@app.get("/places/bound")
async def sql_bind_helper(pool, ws_id, q, since):
    conds, params = ["workspace_id = $1::uuid"], [ws_id]

    def bind(value):
        params.append(value)
        return f"${len(params)}"

    if q:
        ph = bind(f"%{q}%")
        conds.append(f"(mention ILIKE {ph} OR name ILIKE {ph})")
    if since:
        conds.append(f"ts >= {bind(since)}::timestamptz")
    where = " AND ".join(conds)
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    return await pool.fetch(f"SELECT * FROM p WHERE {where}", *params)


async def sql_module_constant(pool, item_id):
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    return await pool.fetchrow(f"SELECT * FROM {TABLE} WHERE id = $1", item_id)


async def sql_editable_columns(pool, body: dict, item_id):
    cols = [c for c in EDITABLE if c in body]
    sets = ", ".join(f"{c} = ${i + 2}" for i, c in enumerate(cols))
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    return await pool.execute(f"UPDATE notes SET {sets} WHERE id = $1", item_id, *[body[c] for c in cols])


async def sql_helper_given_allow_list(pool, body, org_id):
    clause, values = assignments(body, EDITABLE, start=2)
    # A helper handed an UPPER_CASE allow list may ignore it: nothing proves clause is fixed (G-002-04).
    # ruleid: hermes-sql-built-from-parameter
    return await pool.fetchrow(f"UPDATE orgs SET {clause} WHERE id = $1::uuid RETURNING *", org_id, *values)


@app.patch("/users")
async def sql_helper_given_chosen_allow_list(pool, body, user_id, is_admin):
    allowed = EDITABLE if is_admin else ("title",)
    clause, values = assignments(body, allowed, start=2)
    # An allow list picked at run time and applied by an opaque helper is not proof: the finding stays.
    # ruleid: hermes-sql-built-from-strings
    return await pool.fetchrow(f"UPDATE users SET {clause} WHERE id = $1::uuid", user_id, *values)


async def sql_placeholder_list(pool, values: list):
    placeholders = ", ".join(f"${i + 1}" for i in range(len(values)))
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    return await pool.fetch(f"SELECT * FROM t WHERE id IN ({placeholders})", *values)


@app.get("/typed")
async def sql_typed_numbers(pool, limit: int = 50, day: date = None):
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    return await pool.fetch(f"SELECT * FROM t WHERE d > '{day}' LIMIT {limit}")



SELECT_TENDERS = "SELECT t.* FROM tenders t"


@app.get("/aegis/count")
def sql_keyword_in_a_constant(search, status):
    # HermesPortal S2 as it stands: the SELECT lives in a constant, the caller values in a WHERE clause.
    conditions = []
    if search:
        conditions.append(f"t.title ILIKE '%{_safe(search)}%'")
    # ruleid: hermes-sql-string-from-caller
    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    return read_multiple_records(f"{SELECT_TENDERS} {where}")

@app.get("/fragments")
def sql_fragment_behind_a_parenthesis(status):
    # ruleid: hermes-sql-string-from-caller
    clause = ("where status = " + status)
    return read_multiple_records(clause)


@app.get("/percent")
def lower_case_sql_with_percent(status):
    # ruleid: hermes-sql-string-from-caller
    query = ("select * from tenders where status = '%s'" % status)
    return read_multiple_records(query)


@app.get("/explain")
def lower_case_select_inside_the_text(ref):
    # ruleid: hermes-sql-string-from-caller
    plan = f"explain select id from tenders where ref = {ref}"
    # ruleid: hermes-sql-string-from-caller
    nested = f"id in (select id from tenders where ref = {ref})"
    # ruleid: hermes-sql-string-from-caller
    view = f"create table v as select {ref} from tenders"
    return read_multiple_records(plan, nested, view)


@app.get("/where")
def upper_case_word_in_prose(place):
    # ok: hermes-sql-string-from-caller, hermes-sql-built-from-strings
    return {"message": f"Tell me WHERE {place} lives"}


@app.get("/greet")
async def not_sql_text(name, log_db):
    # A caller value in text that is not SQL is not this rule's business, even near a driver.
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    message = f"Hello {name}, please select a plan from the list"
    await log_db.execute("INSERT INTO greetings (message) VALUES ($1)", message)
    return {"message": message}


# RQ-002 G-002-04: name spelling never sanitizes. GPT's two cases, and the provable lookups that do.
FIXED_OPTIONS = ("alpha", "beta")
SORT_SQL = {"new": "created_at DESC", "old": ("created_at",), "rank": 1}
WRITABLE_SORTS = {"new": "created_at"}
OUTPUT_TABLES = {
    "entities": ("entities", "Extracted named entities."),
    # A comment inside the literal does not make it less fixed.
    "metrics": ("metrics", "Extracted numbers."),
}


def passthrough(value, allowed):
    return value


@app.get("/rq002/uppercase-mapping")
async def sql_uppercase_mapping_of_caller_data(db, name):
    REQUEST_NAMES = {"chosen": name}
    chosen = REQUEST_NAMES["chosen"]
    # ruleid: hermes-sql-built-from-strings
    await db.fetch(f"SELECT * FROM notes WHERE name = '{chosen}'")
    picked = REQUEST_NAMES.get("chosen")
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes WHERE name = '{picked}'")


@app.get("/rq002/passthrough")
async def sql_helper_ignoring_its_allow_list(db, name):
    picked = passthrough(name, FIXED_OPTIONS)
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes WHERE name = '{picked}'")


# RQ-002 re-check G-002-04: a dict literal is not proof. Semgrep cannot show that nothing changed it before the
# lookup (another function or module, an alias, a helper), so MAP.get(key) and MAP[key] keep the key's taint.
@app.get("/rq002/literal-map")
async def sql_sort_from_literal_dict(db, sort):
    col = SORT_SQL.get(sort)
    # ruleid: hermes-sql-built-from-strings
    await db.fetch(f"SELECT * FROM notes ORDER BY {col}")
    fallback = SORT_SQL.get(sort, "created_at")
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes ORDER BY {fallback}")


@app.get("/rq002/literal-map-commented")
async def sql_table_from_commented_literal_dict(db, output_type):
    entry = OUTPUT_TABLES.get(output_type)
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM vextrum_v0.{entry[0]} LIMIT 10")


@app.get("/rq002/reviewed-lookup")
async def sql_reviewed_fixed_lookup(db, sort):
    # A reviewer read SORT_SQL and every writer of it: the suppression names the rule and says why, on the line
    # Semgrep reports (sast_gate.py blocks a nosemgrep without an eg-reason).
    col = SORT_SQL.get(sort, "created_at")
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    return await db.fetch(f"SELECT * FROM notes ORDER BY {col}")  # nosemgrep: hermes-sql-built-from-strings  # eg-reason: col is one of SORT_SQL's fixed values, nothing writes SORT_SQL


@app.get("/rq002/gpt-dict-item-assigned")
async def sql_dict_item_assigned_caller_data(db, name):
    # GPT's re-check case 1: a one entry literal dict, one entry then assigned the route parameter.
    options = {"one": "created_at"}
    options["one"] = name
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}")


@app.get("/rq002/gpt-dict-alias")
async def sql_dict_changed_through_alias(db, name):
    # GPT's re-check case 2: the same through an alias of the dict.
    options = {"one": "created_at"}
    alias = options
    alias["one"] = name
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}")


@app.get("/rq002/gpt-dict-list-element")
async def sql_dict_list_element_changed(db, name):
    # GPT's re-check case 3: an element of a list stored in the dict is changed.
    options = {"one": ["created_at"]}
    options["one"].append(name)
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}")


@app.get("/rq002/setdefault-after-use")
async def sql_dict_setdefault_after_use(db, names):
    # Written after the lookup in the text, before it in the second pass of the loop.
    options = {"one": "created_at"}
    for n in names:
        # ruleid: hermes-sql-built-from-strings
        await db.execute(f"SELECT * FROM notes ORDER BY {options.get('two')}")
        options.setdefault("two", n)


@app.get("/rq002/update-keyword")
async def sql_dict_updated_by_keyword(db, name):
    options = {"one": "created_at"}
    options.update(one=name)
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}")


def fill_option(target, value):
    target["one"] = value


@app.get("/rq002/helper-fills-dict")
async def sql_dict_filled_by_helper(db, name):
    # A helper (here or in another module) may write the caller value into the dict it is given.
    options = {"one": "created_at"}
    fill_option(options, name)
    # ruleid: hermes-sql-built-from-strings
    await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}")
    later = {"one": "created_at"}
    merge_value(name, later)
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes ORDER BY {later['one']}")


@app.get("/rq002/element-alias")
async def sql_dict_element_changed_through_alias(db, name):
    options = {"one": ["created_at"]}
    column_list = options["one"]
    column_list.append(name)
    # ruleid: hermes-sql-built-from-strings
    await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}")
    groups = {"one": ["created_at"]}
    for members in groups.values():
        members.extend([name])
    # ruleid: hermes-sql-built-from-strings
    await db.execute(f"SELECT * FROM notes ORDER BY {groups['one']}")
    buckets = {}
    buckets.setdefault("one", []).append(name)
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes ORDER BY {buckets['one']}")


@app.get("/rq002/alias-unchanged")
async def sql_alias_never_written(db, name):
    # Controls: an alias that nothing writes through, and a helper handed only literals, leave the dict alone.
    options = {"one": "created_at"}
    alias = options
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    await db.execute(f"SELECT * FROM notes ORDER BY {options.get('one')}", alias)
    fixed = {"one": "created_at"}
    fill_option(fixed, "updated_at")
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    return await db.execute(f"SELECT * FROM notes WHERE x = $1 ORDER BY {fixed.get('one')}", name)


@app.get("/rq002/builtins-intact")
async def sql_builtins_not_rebound(db, limit, ident, table, price: float, day: date):
    # Controls: in this file int, uuid.UUID, psycopg2's sql and the typed parameters are what they claim to be.
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    await db.execute(f"SELECT * FROM notes WHERE price > {price} AND day = '{day}' LIMIT {int(limit)}")
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    await db.execute(f"SELECT * FROM notes WHERE id = '{uuid.UUID(ident)}'")
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    return await db.execute(f"SELECT * FROM {sql.Identifier(table)}")


@app.get("/rq002/typed-str")
async def sql_typed_as_text(db, name: str):
    # A parameter typed str (or any type outside int, float, bool, UUID, date, datetime) is caller text.
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE name = '{name}'")


def passthrough_placeholder(value):
    return value


@app.get("/rq002/bind-rebound")
async def sql_placeholder_helper_rebound(db, name):
    params = []

    def bind_once(value):
        params.append(value)
        return "%s"

    # The helper's name is bound again below (after it, the name holds a function that returns the caller value;
    # in a loop that is also true before it), so the placeholder rule vouches for no call of it from its def on.
    # ruleid: hermes-sql-built-from-strings
    await db.execute(f"SELECT * FROM notes WHERE name = {bind_once(name)}", params)
    bind_once = passthrough_placeholder
    # ruleid: hermes-sql-built-from-strings
    return await db.execute(f"SELECT * FROM notes WHERE name = {bind_once(name)}", params)


@app.get("/rq002/literal-map-written")
async def sql_literal_dict_written_with_caller_data(db, sort):
    WRITABLE_SORTS["mine"] = sort
    col = WRITABLE_SORTS.get("mine")
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes ORDER BY {col}")


@app.get("/rq002/literal-map-updated")
async def sql_literal_dict_updated_with_caller_data(db, sort):
    WRITABLE_SORTS.update({"mine": sort})
    col = WRITABLE_SORTS.get("mine")
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes ORDER BY {col}")


@app.get("/rq002/literal-map-merged")
async def sql_literal_dict_merged_with_caller_data(db, sort):
    WRITABLE_SORTS |= {"mine": sort}
    col = WRITABLE_SORTS.get("mine")
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes ORDER BY {col}")


@app.get("/rq002/literal-map-dynamic-default")
async def sql_literal_dict_with_caller_default(db, sort):
    col = SORT_SQL.get("missing", sort)
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes ORDER BY {col}")


@app.get("/rq002/bind-unsound")
async def sql_helper_returning_its_argument(db, name):
    def bind_raw(value):
        return f"${value}"

    def bind_two_returns(value, params):
        if value:
            return value
        return f"${len(params)}"

    # ruleid: hermes-sql-built-from-strings
    await db.fetch(f"SELECT * FROM notes WHERE x = {bind_raw(name)}")
    # ruleid: hermes-sql-built-from-strings
    return await db.fetch(f"SELECT * FROM notes WHERE x = {bind_two_returns(name, [])}")


@app.get("/rq002/joined")
async def sql_joined_from_fragments(db, name):
    # Outside the rules, stated in the header: SQL joined from fragments with no formatted SQL looking string.
    query = " ".join(["SELECT * FROM notes WHERE name =", "'" + name + "'"])
    # todoruleid: hermes-sql-built-from-strings
    return await db.fetch(query)


# RQ-002 G-002-05: ERROR only where a supported driver runs the string; logs, messages and helpers warn.
@app.get("/rq002/safe-log")
async def safe_log(name):
    # GPT's case: a log message with SQL words is not a query.
    # ruleid: hermes-sql-string-from-caller
    log.info(f"UPDATE received FROM {name}")
    # ruleid: hermes-sql-string-from-caller
    log.warning("SELECT skipped WHERE owner = %s" % name)
    return {}


@app.get("/rq002/display")
async def sql_words_in_a_message(name, status):
    # ruleid: hermes-sql-string-from-caller
    detail = f"Could not UPDATE the record FROM {name}"
    # ruleid: hermes-sql-string-from-caller
    return {"message": "Rows WHERE status = {}".format(status), "detail": detail}


@app.post("/rq002/helper")
async def sql_into_repository_helper(name):
    # A repository helper may run it; no driver call is seen here, so it warns.
    # ruleid: hermes-sql-string-from-caller
    return save_record(f"INSERT INTO t (name) VALUES ('{name}')")


@app.post("/rq002/drivers")
async def sql_into_each_supported_driver(con, cur, session, conn, name):
    # sqlite3
    # ruleid: hermes-sql-built-from-strings
    con.executescript(f"DELETE FROM t WHERE name = '{name}'")
    # psycopg, the query passed by keyword
    # ruleid: hermes-sql-built-from-strings
    cur.execute(query=f"SELECT * FROM t WHERE name = '{name}'")
    # SQLAlchemy
    # ruleid: hermes-sql-built-from-strings
    conn.exec_driver_sql("SELECT * FROM t WHERE name = '%s'" % name)
    # ruleid: hermes-sql-string-from-caller
    stmt = "SELECT * FROM t WHERE name = '" + name + "'"
    # ruleid: hermes-sql-built-from-strings
    session.scalars(text(stmt))
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    cur.execute("SELECT * FROM t WHERE name = %s", (name,))
    # A SQL looking caller string as a bound parameter is data, not SQL.
    # ok: hermes-sql-built-from-strings, hermes-sql-string-from-caller
    cur.execute("INSERT INTO audit (note) VALUES (%s)", (f"UPDATE asked FROM {name}",))
    return {}

def read_multiple_records(query, params=None):
    cur = None
    # ok: hermes-sql-built-from-strings, hermes-sql-built-from-parameter
    cur.execute(query, params)


def shell_cases(user_value):
    # ruleid: hermes-subprocess-shell
    subprocess.run(f"convert {user_value}", shell=True)
    # ok: hermes-subprocess-shell
    subprocess.run(["convert", user_value])
    # ruleid: hermes-subprocess-shell
    os.system("rm " + user_value)
    # ok: hermes-subprocess-shell
    os.system("true")


@app.get("/fetch")
async def fetch(url: str, item_id: int):
    # ruleid: hermes-outbound-request-to-caller-url
    requests.get(url, timeout=5)
    # ok: hermes-outbound-request-to-caller-url
    requests.get(f"https://api.internal.example/items/{item_id}", timeout=5)
    async with httpx.AsyncClient() as client:
        # ruleid: hermes-outbound-request-to-caller-url
        await client.get(url)
    cache = {}
    # ok: hermes-outbound-request-to-caller-url
    cache.get(url)
    # ruleid: hermes-requests-verify-off
    requests.get("https://example.org", verify=False)
    return {}


def deserialise(blob, stream):
    # ruleid: hermes-yaml-unsafe-load
    yaml.load(stream)
    # ruleid: hermes-yaml-unsafe-load
    yaml.load(stream, Loader=yaml.Loader)
    # ok: hermes-yaml-unsafe-load
    yaml.load(stream, Loader=yaml.SafeLoader)
    # ok: hermes-yaml-unsafe-load
    yaml.safe_load(stream)
    # ruleid: hermes-pickle-load
    pickle.loads(blob)


def tokens(token, secret):
    # ruleid: hermes-jwt-verification-off
    jwt.decode(token, options={"verify_signature": False})
    # ruleid: hermes-jwt-verification-off
    jwt.decode(token, secret, algorithms=["none"])
    # ok: hermes-jwt-verification-off
    jwt.decode(token, secret, algorithms=["HS256"])


@app.post("/hook")
async def hook(request: Request, body_model=None):
    # ruleid: hermes-log-request-body
    log.info("hook body %s", await request.body())
    raw = await request.json()
    # ruleid: hermes-log-request-body
    log.warning("payload %s", raw)
    # ok: hermes-log-request-body
    log.info("hook received %d bytes", len(await request.body()))
    # ruleid: hermes-print-request-body
    print(await request.body())
    # ruleid: hermes-log-model-dump
    log.info("model %s", body_model.model_dump())
    return {}


def dynamic(code):
    # ruleid: hermes-eval-exec
    eval(code)
    # ok: hermes-eval-exec
    eval("1 + 1")


# ruleid: hermes-cors-wildcard-with-credentials
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True)
# ok: hermes-cors-wildcard-with-credentials
app.add_middleware(CORSMiddleware, allow_origins=["https://app.example.org"], allow_credentials=True)
