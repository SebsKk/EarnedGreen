"""Fixture app for the Earned Green T2 and T4 templates: the BROKEN version (three planted faults, marked PLANTED).

Two tenants, bearer tokens, notes owned by a tenant. awbp/tests/test_ci_templates.py copies this
app, puts each planted fault back on the copy, and expects the matching template test to fail.
"""
from __future__ import annotations

import itertools

from fastapi import APIRouter, Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel

TOKENS = {"tok-a": {"user": "alice", "org": "tenant-a"}, "tok-b": {"user": "bob", "org": "tenant-b"}}
NOTES: dict[int, dict] = {}
_ids = itertools.count(1)


async def get_current_user(authorization: str | None = Header(None)) -> dict:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "missing token")
    user = TOKENS.get(authorization[7:])
    if user is None:
        raise HTTPException(401, "bad token")
    return user


def require_role(minimum: str):
    async def _guard(user: dict = Depends(get_current_user)) -> dict:
        return user
    return _guard


class LoginIn(BaseModel):
    user: str
    password: str


class NoteIn(BaseModel):
    title: str


class ImportIn(BaseModel):
    titles: list[str]


app = FastAPI()
admin = APIRouter(dependencies=[Depends(require_role("ADMIN"))])


@app.get("/health")
async def health():
    return {"ok": True}


@app.post("/login")
async def login(body: LoginIn):
    return {"token": "tok-a"}


def _owned(note_id: int, user: dict) -> dict:
    note = NOTES.get(note_id)
    if note is None or note["org"] != user["org"]:
        raise HTTPException(404, "not found")
    return note


@app.post("/notes")
async def create_note(body: NoteIn, user: dict = Depends(get_current_user)):
    note_id = next(_ids)
    NOTES[note_id] = {"id": note_id, "title": body.title, "org": user["org"]}
    return NOTES[note_id]


@app.get("/notes/{note_id}")
async def read_note(note_id: int, user: dict = Depends(get_current_user)):
    note = NOTES.get(note_id)  # PLANTED: tenant leak, no owner check
    if note is None:
        raise HTTPException(404, "not found")
    return note


@app.put("/notes/{note_id}")
async def update_note(note_id: int, body: NoteIn, user: dict = Depends(get_current_user)):
    note = _owned(note_id, user)
    note["title"] = body.title
    return note


@app.post("/notes/import")
async def import_notes(body: dict, user: dict = Depends(get_current_user)):
    return {"count": len(body.get("titles", []))}  # PLANTED: untyped body


@app.get("/admin/export")  # PLANTED: unprotected route
async def export_all():
    return list(NOTES.values())


app.include_router(admin)


# A client app mounted like VextrumBackend's client_apps: the inventory must walk into it.
client_app = FastAPI()


@client_app.get("/reports/{report_id}")
async def client_report(report_id: int, user: dict = Depends(get_current_user)):
    return {"id": report_id, "org": user["org"]}


app.mount("/clients/acme", client_app)
