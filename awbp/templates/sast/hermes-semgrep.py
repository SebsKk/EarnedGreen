# Semgrep test target for hermes-semgrep.yml: run `semgrep --test` in this folder.
# A "ruleid:" comment says the next line must match that rule; "ok:" says it must not.
# Not installed into product repositories (it is full of deliberate findings).
import os
import pickle
import subprocess

import httpx
import jwt
import requests
import yaml
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

app = FastAPI()
log = __import__("logging").getLogger(__name__)


async def sql_cases(db, name, sort):
    # ruleid: hermes-sql-built-from-strings
    await db.fetch(f"SELECT * FROM notes WHERE name = '{name}'")
    # ruleid: hermes-sql-built-from-strings
    db.execute("SELECT * FROM notes WHERE name = '%s'" % name)
    # ruleid: hermes-sql-built-from-strings
    db.execute("SELECT * FROM notes WHERE name = " + name)
    # ok: hermes-sql-built-from-strings
    await db.fetch("SELECT * FROM notes WHERE name = $1", name)
    # ruleid: hermes-sqlalchemy-text-from-strings
    db.execute(text(f"SELECT * FROM notes WHERE name = '{name}'"))
    # ok: hermes-sqlalchemy-text-from-strings
    db.execute(text("SELECT * FROM notes WHERE name = :name"), {"name": name})
    # ruleid: hermes-order-by-from-request
    db.query().order_by(text(sort))
    # ok: hermes-order-by-from-request
    db.query().order_by(text("created_at desc"))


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
