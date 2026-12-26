#!/usr/bin/env python3
"""Hybrid retrieval (retrieval P1): BM25 plus an optional dense ranking per query, fused by RRF.

    python -B awbp/tests/test_retrieval_dense.py

Every check runs on the test_knowledge retrieval fixture with recorded vectors (FixtureEmbeddings) or a
refusing real provider. No network: socket connects raise for the whole run, and the one OpenAI request
shape check goes through an httpx MockTransport. No paid call anywhere.

  default   retrieve without a provider is exactly the answer recorded before the change (hashes below)
  hybrid    the fused score is the exact RRF sum over BM25 and dense rankings; cosines rounded, ties by id
  fallback  a provider that raises, returns bad vectors or lacks a vector: the BM25 answer, plus `dense` why
  real      OpenAIEmbeddings refuses without EG_EMBEDDINGS=1 and a key; with both, one metered request
  cache     vectors by content hash in a folder the caller names; refused inside the checkout
  surfaces  the CLI, the MCP server (EG_EMBEDDINGS=1 or not) and the answer schema
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import shutil
import socket
import sys
import tempfile
import types
from fractions import Fraction
from pathlib import Path

sys.dont_write_bytecode = True
TESTS = Path(__file__).resolve().parent
sys.path.insert(0, str(TESTS.parent))
sys.path.insert(0, str(TESTS))
import eg_embeddings as EE  # noqa: E402
import knowledge as K  # noqa: E402
import test_knowledge as TK  # noqa: E402

PASS, FAIL = [], []
A, B = "rule-verify-final-state", "procedure-run-twice"


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


# ---------------------------------------------------------------- no network, anywhere in this run

class NetworkUsed(AssertionError):
    pass


def _no_network(*_a, **_k):
    raise NetworkUsed("a test tried to open a network connection")


_REAL_CONNECT, _REAL_CREATE = socket.socket.connect, socket.create_connection   # for the loopback trickle server only
socket.socket.connect = _no_network
socket.socket.connect_ex = _no_network
socket.create_connection = _no_network


# BM25 answers recorded with the code as it was before the hybrid change (2026-10-01), on the retrieval
# fixture: sha256 of json.dumps(answer, sort_keys=True, ensure_ascii=False), first 16 hex digits.
# Re-recorded once (2026-10-01, v13): differs_from.adds no longer repeats the card's own title ("This card
# says: <title>. " dropped, the title being in the same answer). Putting that prefix back into the new
# answers reproduced all eight earlier hashes exactly, so nothing else changed.
# Re-recorded again (2026-10-02, eg_retrieve paging): the answer gains page, pages, returned and ranking_hash, and
# the instructions a sentence when there is more than one page. Dropping those four keys and restoring the old
# instructions reproduced all eight hashes exactly, so nothing else changed.
RECORDED = {
    (("zebra", "quokka", "narwhal"), "portable"): "51495b696572ed5c",
    (("zebra", "quokka", "narwhal"), "all"): "f8dcc18e6e20dfd7",
    (("narwhal",), "portable"): "a5097be4aa63e1e4",
    (("narwhal",), "all"): "e9982d5eb54c0025",
    (("verify check run tests loop budget retry review",), "portable"): "8662a8bf3e3ea7d6",
    (("verify check run tests loop budget retry review",), "all"): "40ea77c7278be1dd",
    (("ocelot",), "portable"): "7f81da0ad4f01615",
    (("ocelot",), "all"): "03e400fa9488a9b8",
}


def digest(answer: dict) -> str:
    return hashlib.sha256(json.dumps(answer, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()[:16]


def socket_stack(what: str) -> bool:
    """True when the socket-level checks can run. Only a missing httpx is a SKIP (stated); with httpx
    installed, a stack that does not import (httpcore or certifi hidden, say) is a FAIL, never a quiet SKIP."""
    import importlib.util
    if importlib.util.find_spec("httpx") is None:
        print(f"SKIP: httpx is not installed, so {what} did not run")
        return False
    try:
        import httpcore  # noqa: F401  (imports certifi)
        import httpx  # noqa: F401
    except Exception as exc:                         # noqa: BLE001
        expect(False, f"{what} could not run although httpx is installed: {type(exc).__name__}: {exc}")
        return False
    return True


def child_pythonpath() -> str:
    """PYTHONPATH for a child Python: the folders this process imports httpx, httpcore and certifi from (a
    sandboxed run can hide the per-user site folder from a child), then any PYTHONPATH already set."""
    import importlib.util
    folders = []
    for name in ("httpx", "httpcore", "certifi", "h11", "anyio", "idna", "sniffio"):
        spec = importlib.util.find_spec(name)
        if spec is not None and spec.origin:
            folder = str(Path(spec.origin).parent.parent)
            if folder not in folders:
                folders.append(folder)
    return os.pathsep.join(folders + [p for p in [os.environ.get("PYTHONPATH", "")] if p])


def hash_vectors(texts, dim: int = 8) -> dict:
    """Deterministic pseudo-vectors for any texts (for tests that need every text covered)."""
    out = {}
    for t in texts:
        h = hashlib.sha256(t.encode("utf-8")).digest()
        out[t] = [(h[i] - 127.5) / 127.5 for i in range(dim)]
    return out


def all_texts(kb: K.Knowledge) -> list[str]:
    return sorted({text for cd in kb.cards().values() for _f, text in K._retrieval_fields(cd)})


def eligible_ids(kb: K.Knowledge, scope: str = "portable") -> list[str]:
    return sorted(cid for cid, cd in kb.cards().items()
                  if cd["status"] == "current" and (scope == "all" or cd["scope"] == "portable"))


def test_default_unchanged(kb):
    for (qs, scope), want in RECORDED.items():
        got = K.retrieve(kb, list(qs), scope=scope)
        expect(digest(got) == want, f"default BM25 answer for {list(qs)} at {scope} equals the recorded one "
                                    f"({digest(got)} vs {want})")
        expect("dense" not in got, f"no provider: no `dense` field ({list(qs)}, {scope})")
        expect(list(got) == ["cards", "page", "pages", "returned", "ranking_hash", "queries", "top", "ranked",
                             "eligible", "instructions", "knowledge_release"]
               and all(list(c) == ["id", "title", "type", "applies_when", "summary", "strength", "score", "matched",
                                   "queries_hit", "differs_from"] for c in got["cards"]),
               f"default answer keeps its key order ({list(qs)}, {scope})")
        expect(K.retrieve(kb, list(qs), scope=scope, embeddings=None, vector_cache=None) == got,
               f"embeddings=None is the default ({list(qs)}, {scope})")


def shaped_provider(kb, extra=None):
    """A's situations[0] -> e1, B's title -> (0.6, 0.8, 0), every other card text -> e3; `platypus` -> e1,
    `zebra` -> e2. Optional `extra` overrides."""
    cards = kb.cards()
    vec = {t: [0.0, 0.0, 1.0] for t in all_texts(kb)}
    vec[cards[A]["situations"][0]] = [1.0, 0.0, 0.0]
    vec[cards[B]["title"]] = [0.6, 0.8, 0.0]
    vec["platypus"], vec["zebra"] = [1.0, 0.0, 0.0], [0.0, 1.0, 0.0]
    vec.update(extra or {})
    return EE.FixtureEmbeddings(vec, model="fixture-shaped", dimension=3)


def test_hybrid_rrf(kb):
    ids = eligible_ids(kb)
    # 1. Dense alone (no BM25 match for `platypus`): A at cosine 1, B at 0.6, the rest at 0 by id.
    r = K.retrieve(kb, ["platypus"], embeddings=shaped_provider(kb), top=50)
    rest = [c for c in ids if c not in (A, B)]
    expect([c["id"] for c in r["cards"]] == [A, B] + rest,
           f"dense ranking: best cosine first, ties by id ({[c['id'] for c in r['cards']]})")
    want = {cid: Fraction(1, 60 + n) for n, cid in enumerate([A, B] + rest, 1)}
    expect(all(c["score"] == round(float(want[c["id"]]), 6) for c in r["cards"]),
           "dense alone: each score is 1/(60 + dense rank)")
    expect(r["dense"] == {"used": True, "unavailable": False, "reason": None, "model": "fixture-shaped",
                          "dimension": 3, "metered": False}, f"`dense` says it was used ({r['dense']})")
    expect(r["ranked"] == len(ids) and r["eligible"] == len(ids), "the dense ranking ranks every eligible card")
    a = r["cards"][0]
    expect(a["queries_hit"] == [] and a["dense_hit"] == [1] and a["matched"] is None,
           f"queries_hit stays BM25's, dense_hit is the dense one ({a['queries_hit']}, {a['dense_hit']})")
    expect(a["dense_matched"] == {"field": "situations[0]", "text": kb.cards()[A]["situations"][0], "query": 1,
                                  "cosine": 1.0}, f"dense_matched names the best field and cosine ({a['dense_matched']})")
    # 2. BM25 and dense fused: zebra is a BM25 hit for A only; its dense ranking puts B first (0.8), then all at 0.
    r = K.retrieve(kb, ["zebra", "platypus"], embeddings=shaped_provider(kb), top=50)
    zebra_dense = [B] + [c for c in ids if c != B]
    plat_dense = [A, B] + rest
    want = {}
    for ranking in ([A], zebra_dense, plat_dense):                  # BM25 zebra; dense zebra; dense platypus
        for n, cid in enumerate(ranking, 1):
            want[cid] = want.get(cid, Fraction(0)) + Fraction(1, 60 + n)
    order = sorted(want, key=lambda c: (-want[c], c))
    got = {c["id"]: c["score"] for c in r["cards"]}
    expect([c["id"] for c in r["cards"]] == order,
           f"fused order is the exact RRF sum over BM25 and dense rankings ({[c['id'] for c in r['cards']][:4]})")
    expect(all(got[c] == round(float(want[c]), 6) for c in order), "each fused score is that exact sum, rounded once")
    expect(got[A] == round(1 / 61 + 1 / 61 + 1 / (60 + zebra_dense.index(A) + 1), 6),
           f"A by hand: BM25 zebra rank 1, dense platypus rank 1, dense zebra rank {zebra_dense.index(A) + 1}")
    by = {c["id"]: c for c in r["cards"]}
    expect(by[A]["queries_hit"] == [1] and by[A]["dense_hit"] == [1, 2] and by[B]["dense_hit"] == [1, 2],
           f"hits per ranking ({by[A]['queries_hit']}, {by[A]['dense_hit']}, {by[B]['dense_hit']})")
    expect(by[B]["dense_matched"]["field"] == "title" and by[B]["dense_matched"]["cosine"] == 0.8
           and by[B]["dense_matched"]["query"] == 1, f"B's best cosine is its title on zebra ({by[B]['dense_matched']})")
    # 3. Determinism: the same answer twice, any query order gives the same scores, and cosine noise below
    #    DENSE_ROUND places cannot reorder: a near copy of e1 for the first other card ties A, broken by id.
    expect(K.retrieve(kb, ["zebra", "platypus"], embeddings=shaped_provider(kb), top=50) == r,
           "the same queries and vectors give the same answer")
    swapped = K.retrieve(kb, ["platypus", "zebra"], embeddings=shaped_provider(kb), top=50)
    expect({c["id"]: c["score"] for c in swapped["cards"]} == got, "query order does not change the fused scores")
    other = rest[0]
    noisy = shaped_provider(kb, {kb.cards()[other]["situations"][0] if kb.cards()[other].get("situations")
                                 else kb.cards()[other]["title"]: [1.0, 1e-7, 0.0]})
    tie = K.retrieve(kb, ["platypus"], embeddings=noisy, top=50)
    first_two = [c["id"] for c in tie["cards"][:2]]
    expect(first_two == sorted([A, other]) and tie["cards"][0]["dense_matched"]["cosine"]
           == tie["cards"][1]["dense_matched"]["cosine"] == 1.0,
           f"cosines are rounded to {K.DENSE_ROUND} places and ties go by id ({first_two})")
    # 4. top cuts after fusion; scope all adds the internal card to the dense ranking as well.
    expect(len(K.retrieve(kb, ["platypus"], embeddings=shaped_provider(kb), top=2)["cards"]) == 2, "top cuts the list")
    every = K.retrieve(kb, ["platypus"], scope="all", embeddings=shaped_provider(kb), top=50)
    expect(every["eligible"] == len(eligible_ids(kb, "all")) and "definition-internal-hunk" in
           {c["id"] for c in every["cards"]}, "scope all: internal cards are ranked too")
    expect(all(c["id"] in set(eligible_ids(kb, "all")) for c in every["cards"]),
           "withdrawn and candidate cards are never ranked, dense or not")
    # 5. A fixture file loads the same vectors.
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-fixture-"))
    try:
        p = tmp / "vectors.json"
        prov = shaped_provider(kb)
        p.write_text(json.dumps({"model": prov.model, "dimension": 3, "vectors": prov.vectors}), encoding="utf-8")
        expect(K.retrieve(kb, ["zebra", "platypus"], embeddings=EE.FixtureEmbeddings.from_file(p), top=50) == r,
               "FixtureEmbeddings.from_file gives the same answer")
    finally:
        shutil.rmtree(tmp)


class Raising(EE.EmbeddingProvider):
    model, dimension = "raising", 3

    def embed(self, texts):
        raise RuntimeError("boom")


class Short(EE.EmbeddingProvider):
    model, dimension = "short", 3

    def embed(self, texts):
        return [[1.0, 0.0, 0.0]] * (len(texts) - 1)


class Wrong(EE.EmbeddingProvider):
    model, dimension = "wrong", 3

    def embed(self, texts):
        return [[1.0, 0.0]] * len(texts)


class NotFinite(EE.EmbeddingProvider):
    model, dimension = "nan", 3

    def embed(self, texts):
        return [[float("nan"), 0.0, 0.0]] * len(texts)


def test_fallback(kb):
    qs = ["zebra", "quokka", "narwhal"]
    base = K.retrieve(kb, qs)
    for prov, word in ((Raising(), "boom"), (Short(), "vectors for"), (Wrong(), "dimension"),
                       (NotFinite(), "finite"), (EE.FixtureEmbeddings({"x": [1.0, 0.0, 0.0]}), "no recorded vector")):
        r = K.retrieve(kb, qs, embeddings=prov)
        expect({k: v for k, v in r.items() if k != "dense"} == base,
               f"{prov.model}: a failing provider gives exactly the BM25 answer")
        d = r.get("dense") or {}
        expect(d.get("used") is False and d.get("unavailable") is True and word in (d.get("reason") or ""),
               f"{prov.model}: `dense` says unavailable and why ({d})")
        expect(all("dense_hit" not in c and "dense_matched" not in c for c in r["cards"]),
               f"{prov.model}: no dense fields on cards after a fall back")
    for prov, word in ((Raising(), "boom"), (Short(), "vectors for")):
        tmp = Path(tempfile.mkdtemp(prefix="eg-dense-cache-"))
        try:
            r = K.retrieve(kb, qs, embeddings=prov, vector_cache=EE.VectorCache(tmp))
            expect(r["dense"]["unavailable"] and word in r["dense"]["reason"]
                   and {k: v for k, v in r.items() if k != "dense"} == base,
                   f"{prov.model}: through the cache too, BM25 answers and says why")
            expect(list(tmp.iterdir()) == [], f"{prov.model}: a failed call writes no cache file")
        finally:
            shutil.rmtree(tmp)


def test_real_provider_refuses(kb):
    calls = []
    try:
        import httpx
    except ImportError:
        httpx = None
    transport = None
    if httpx is not None:
        def handler(request):
            calls.append(request)
            _note_request()
            body = json.loads(request.content)
            return httpx.Response(200, json={"data": [{"index": i, "embedding": [1.0, 0.0, 0.0]}
                                                      for i in reversed(range(len(body["input"])))],
                                             "usage": {"prompt_tokens": 3}})
        transport = httpx.MockTransport(handler)
    for env, word in (({}, "EG_EMBEDDINGS is not set"), ({"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k"}, "meter"), ({"EG_EMBEDDINGS": "0", "OPENAI_API_KEY": "k"}, "EG_EMBEDDINGS"),
                      ({"EG_EMBEDDINGS": "1"}, "no API key"), ({"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "  "}, "no API key"),
                      ({"OPENAI_API_KEY": "k", "EG_OPENAI_API_KEY": "k"}, "EG_EMBEDDINGS")):
        prov = EE.OpenAIEmbeddings(environ=env, transport=transport)
        try:
            prov.embed(["a"])
            expect(False, f"OpenAIEmbeddings refuses with {sorted(env)}")
        except EE.ProviderUnavailable as exc:
            expect(word in str(exc), f"OpenAIEmbeddings refuses with {sorted(env)}: {exc}")
        r = K.retrieve(kb, ["zebra"], embeddings=prov)
        expect(r["dense"]["unavailable"] and word in r["dense"]["reason"], f"retrieve falls back with {sorted(env)}")
    expect(calls == [], "a refusing provider sends no request at all")
    expect(EE.OpenAIEmbeddings().model == "text-embedding-3-small" and EE.OpenAIEmbeddings().dimension == 1536,
           "the real provider is text-embedding-3-small, 1536 dimensions")
    expect(EE.from_environment({}) == (None, None), "from_environment: nothing without EG_EMBEDDINGS=1")
    if httpx is None:
        print("SKIP: httpx is not installed, so the request-shape check did not run")
        return
    env = {"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "sk-test-not-real"}   # api.openai.com, answered by the mock
    # 1. No recording meter, no request: module absent, installed() false, no installed() at all.
    for label, meter in (("the meter module is absent", None), ("installed() is false", FakeMeter(False)),
                         ("the meter has no installed()", FakeMeter(None))):
        with meter_as(meter):
            prov = EE.OpenAIEmbeddings(environ=env, transport=transport)
            try:
                prov.embed(["a"])
                expect(False, f"refused when {label}")
            except EE.ProviderUnavailable as exc:
                expect("meter" in str(exc) and "unrecorded" in str(exc), f"refused when {label}: {exc}")
            r = K.retrieve(kb, ["zebra"], embeddings=prov)
            expect(r["dense"]["unavailable"] and "meter" in r["dense"]["reason"] and r["dense"]["metered"] is False,
                   f"retrieve falls back and says metered false when {label}")
    expect(calls == [], "without a recording meter no request is ever sent")
    # 2. A recording meter: every request runs inside scope(product="Operations", stage=...).
    meter = FakeMeter(True)
    with meter_as(meter):
        got = EE.OpenAIEmbeddings(environ=env, transport=transport).embed(["first", "second"])
    req = calls[0] if calls else None
    expect(len(calls) == 1 and str(req.url) == "https://api.openai.com/v1/embeddings"
           and req.headers.get("authorization") == "Bearer sk-test-not-real"
           and json.loads(req.content) == {"model": "text-embedding-3-small", "input": ["first", "second"]},
           "enabled, keyed and metered: one POST /embeddings with the model, the texts and the key from the environment")
    expect(got == [[1.0, 0.0, 0.0], [1.0, 0.0, 0.0]], "vectors come back in input order (sorted by index)")
    scope_kw = {"product": "Operations", "stage": "earned-green-retrieval"}
    expect(meter.events == [("enter", scope_kw), ("request", 1), ("exit", scope_kw)],
           f"the request runs inside hermes_ai_meter.scope(product='Operations', stage=...) ({meter.events})")
    calls.clear()
    meter = FakeMeter(True)
    with meter_as(meter):
        many = EE.OpenAIEmbeddings(environ=env, transport=transport).embed([f"t{i}" for i in range(EE.BATCH + 1)])
    expect(len(calls) == 2 and len(many) == EE.BATCH + 1, f"batches of {EE.BATCH} texts per request")
    expect(meter.events == [("enter", scope_kw), ("request", 1), ("exit", scope_kw)] * 2,
           "each batch's request runs inside its own meter scope")
    # 3. retrieve through the real provider (mock transport): dense used and metered; a dimension other than
    #    the model's default is asked for with `dimensions`.
    calls.clear()
    with meter_as(FakeMeter(True)):
        r = K.retrieve(kb, ["zebra", "platypus"], embeddings=EE.OpenAIEmbeddings(dimension=3, environ=env,
                                                                                transport=transport))
    expect(r["dense"]["used"] and r["dense"]["metered"] is True and r["dense"]["dimension"] == 3,
           f"retrieve with a metered provider says metered true ({r['dense']})")
    expect(calls and all(json.loads(c.content).get("dimensions") == 3 for c in calls),
           "a dimension other than 1536 is sent as `dimensions`")
    # 4. Retries: 429 and 5xx, bounded, honouring Retry-After; 4xx other than 429 is not retried.
    for answers, want_ok, want_sleeps, label in (
            ([(429, {"retry-after": "2"}), (200, {})], True, [2.0], "a 429 with Retry-After 2 waits 2 s, then succeeds"),
            ([(429, {"retry-after": "999"}), (200, {})], True, [EE.RETRY_AFTER_MAX], "a long Retry-After is capped"),
            ([(503, {}), (502, {}), (500, {})], False, [0.5, 1.0], "5xx three times: doubling backoff, then refused"),
            ([(400, {})], False, [], "a 400 is not retried")):
        seq, sleeps, sent = list(answers), [], []

        def answer(request, seq=seq, sent=sent):
            sent.append(request)
            _note_request()
            code, headers = seq.pop(0)
            if code == 200:
                return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]})
            return httpx.Response(code, headers=headers, json={"error": "x"})
        meter = FakeMeter(True)
        with meter_as(meter):
            prov = EE.OpenAIEmbeddings(environ=env, transport=httpx.MockTransport(answer), sleep=sleeps.append)
            try:
                prov.embed(["a"])
                ok = True
            except EE.ProviderUnavailable as exc:
                ok, err = False, str(exc)
        expect(ok == want_ok and sleeps == want_sleeps and len(sent) == len(answers)
               and meter.events.count(("request", 1)) == len(answers),
               f"{label} (ok {ok}, sleeps {sleeps}, {len(sent)} requests, each metered)")
        if not ok:
            expect(str(answers[-1][0]) in err, f"{label}: the reason names the status ({err})")

    # 5. Only a host the meter records as OpenAI: its host map when it has one, else api.openai.com alone.
    calls.clear()
    with_map = types.ModuleType("hermes_ai_meter.providers")
    with_map.provider_for = lambda host: {"api.openai.com": "openai", "openai-gateway.example.com": "openai",
                                          "api.anthropic.com": "anthropic"}.get(host)
    for label, providers, base, ok in (
            ("no host map: api.openai.com", None, "https://api.openai.com/v1", True),
            ("no host map: another host", None, "https://mock.invalid/v1", False),
            ("no host map: a look-alike host", None, "https://api.openai.com.evil.example/v1", False),
            ("no host map: no host at all", None, "not a url", False),
            ("host map: api.openai.com", with_map, "https://api.openai.com/v1", True),
            ("host map: a host it maps to openai", with_map, "https://openai-gateway.example.com/v1", True),
            ("host map: a host it maps to another provider", with_map, "https://api.anthropic.com/v1", False),
            ("host map: a host it does not know", with_map, "https://mock.invalid/v1", False)):
        before = len(calls)
        real_map = sys.modules.get("hermes_ai_meter.providers", "absent")
        sys.modules["hermes_ai_meter.providers"] = providers
        try:
            with meter_as(FakeMeter(True)):
                prov = EE.OpenAIEmbeddings(environ={**env, "OPENAI_BASE_URL": base}, transport=transport)
                try:
                    prov.embed(["a"])
                    passed, why = True, ""
                except Exception as exc:             # noqa: BLE001  any failure counts as not passed
                    passed, why = False, f"{type(exc).__name__}: {exc}"
                r = K.retrieve(kb, ["zebra"], embeddings=prov) if not ok else None
        finally:
            if real_map == "absent":
                sys.modules.pop("hermes_ai_meter.providers", None)
            else:
                sys.modules["hermes_ai_meter.providers"] = real_map
        if ok:
            expect(passed and len(calls) == before + 1, f"{label}: the call is allowed ({why})")
        else:
            expect(not passed and "OPENAI_BASE_URL" in why, f"{label}: refused ({why})")
            expect(len(calls) == before, f"{label}: no request is sent")
            expect(r["dense"]["unavailable"] and ("OPENAI_BASE_URL" in r["dense"]["reason"]),
                   f"{label}: retrieve answers BM25 and names OPENAI_BASE_URL ({r['dense']['reason'][:80]})")

    def broken(request):
        raise httpx.ConnectError("Illegal header value b'Bearer sk-secret\\n'")
    with meter_as(FakeMeter(True)):
        try:
            EE.OpenAIEmbeddings(environ=env, transport=httpx.MockTransport(broken)).embed(["a"])
            expect(False, "a transport error raises ProviderUnavailable")
        except EE.ProviderUnavailable as exc:
            expect(exc.__suppress_context__ and "sk-secret" not in str(exc),
                   f"a transport error is reported by type only, its context suppressed ({exc})")


class FakeMeter(types.ModuleType):
    """A stand-in hermes_ai_meter: installed() returns `live` (None: no installed() at all); scope records."""

    def __init__(self, live):
        super().__init__("hermes_ai_meter")
        self.events = []
        if live is not None:
            self.installed = lambda: live

        @contextlib.contextmanager
        def scope(**kw):
            self.events.append(("enter", kw))
            yield
            self.events.append(("exit", kw))
        self.scope = scope


@contextlib.contextmanager
def meter_as(meter):
    """sys.modules["hermes_ai_meter"] is `meter` (None: the import fails) for the block."""
    real = sys.modules.get("hermes_ai_meter", "absent")
    sys.modules["hermes_ai_meter"] = meter
    try:
        yield meter
    finally:
        if real == "absent":
            sys.modules.pop("hermes_ai_meter", None)
        else:
            sys.modules["hermes_ai_meter"] = real


def _note_request():
    m = sys.modules.get("hermes_ai_meter")
    if m is not None and hasattr(m, "events"):
        m.events.append(("request", 1))


class Flaky(EE.FixtureEmbeddings):
    """Recorded vectors, `batch` texts per call; the call numbered `fail_on` (1-based) raises."""

    def __init__(self, vectors, fail_on=None, **kw):
        super().__init__(vectors, **kw)
        self.fail_on = fail_on

    def embed(self, texts):
        if self.fail_on is not None and len(self.calls) + 1 == self.fail_on:
            self.calls.append(list(texts))
            raise EE.ProviderUnavailable("/embeddings answered 429 after 3 attempts")
        return super().embed(texts)


def test_partial_batches_kept(kb):
    qs = ["zebra", "platypus"]
    vec = shaped_provider(kb).vectors
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-partial-"))
    try:
        first = Flaky(vec, fail_on=3, model="fixture-shaped", dimension=3, batch=4)
        r = K.retrieve(kb, qs, embeddings=first, vector_cache=EE.VectorCache(tmp))
        expect(r["dense"]["unavailable"] and "429" in r["dense"]["reason"], "a failure on batch 3 falls back to BM25")
        files = list(tmp.iterdir())
        stored = json.loads(files[0].read_text(encoding="utf-8")) if files else {}
        paid = [t for call in first.calls[:2] for t in call]
        expect(len(stored) == len(paid) == 8, f"the two batches that returned were stored at once ({len(stored)})")
        again = Flaky(vec, model="fixture-shaped", dimension=3, batch=4)
        r2 = K.retrieve(kb, qs, embeddings=again, vector_cache=EE.VectorCache(tmp))
        sent = [t for call in again.calls for t in call]
        expect(r2["dense"]["used"] and not set(sent) & set(paid) and len(sent) == len(set(sent)),
               f"the rerun sends only the texts not stored ({len(sent)} sent, none of the {len(paid)} paid)")
        expect(r2 == K.retrieve(kb, qs, embeddings=shaped_provider(kb)), "and answers as an uncached run would")
    finally:
        shutil.rmtree(tmp)


class Hanging(EE.EmbeddingProvider):
    model, dimension = "hanging", 3

    def __init__(self):
        import threading
        self.release = threading.Event()
        self.calls = 0

    def embed(self, texts):
        self.calls += 1
        self.release.wait(60)
        raise EE.ProviderUnavailable("released")


def test_deadline_and_cooldown(kb, repo):
    import time
    qs = ["zebra", "quokka", "narwhal"]
    base = K.retrieve(kb, qs)
    hang = Hanging()
    try:
        t0 = time.monotonic()
        r = K.retrieve(kb, qs, embeddings=hang, dense_timeout=0.5)
        took = time.monotonic() - t0
        expect(took < 3 and r["dense"]["unavailable"] and "timed out after 0.5 s" in r["dense"]["reason"]
               and {k: v for k, v in r.items() if k != "dense"} == base,
               f"a hanging provider: BM25 after the deadline, and `dense` says timed out ({took:.2f} s)")
        t0 = time.monotonic()
        r = K.retrieve(kb, qs, embeddings=hang, dense_timeout=0.5)
        expect(time.monotonic() - t0 < 0.5 and hang.calls == 1 and "cooling down" in r["dense"]["reason"]
               and "timed out" in r["dense"]["reason"], f"the next call is not sent during the cool-down ({r['dense']})")
        other = K.retrieve(kb, qs, embeddings=EE.FixtureEmbeddings(hash_vectors(all_texts(kb) + qs)))["dense"]
        expect(other["used"], f"the cool-down is per provider: another one still runs ({other})")
    finally:
        hang.release.set()
    raising = Raising()
    K.retrieve(kb, qs, embeddings=raising)
    expect("cooling down" in K.retrieve(kb, qs, embeddings=raising)["dense"]["reason"],
           "a provider that raised is cooled down too")
    refuser = EE.OpenAIEmbeddings(environ={})
    K.retrieve(kb, qs, embeddings=refuser)
    again = K.retrieve(kb, qs, embeddings=refuser)["dense"]["reason"]
    expect("cooling down" not in again and "EG_EMBEDDINGS" in again,
           "a refusal (switch, key, meter) is not cooled down: fixing it takes effect at once")
    saved_down = dict(K._DENSE_DOWN)
    K._DENSE_DOWN.clear()
    try:
        expect(K.retrieve(kb, qs, embeddings=Raising())["dense"]["reason"].startswith("RuntimeError"),
               "a fresh provider is asked")
    finally:
        K._DENSE_DOWN.clear()
        K._DENSE_DOWN.update(saved_down)
    for bad in (0, -1, True, "5"):
        try:
            K.retrieve(kb, qs, embeddings=shaped_provider(kb), dense_timeout=bad)
            expect(False, f"dense_timeout {bad!r} is refused")
        except K.KnowledgeError:
            expect(True, f"dense_timeout {bad!r} is refused")
    # The MCP server: EG_EMBEDDINGS_TIMEOUT bounds eg_retrieve, which runs in the protocol loop.
    import mcp_server
    keys = ("EG_EMBEDDINGS", "EG_EMBEDDINGS_CACHE", "EG_EMBEDDINGS_TIMEOUT")
    saved = {k: os.environ.pop(k, None) for k in keys}
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-mcp-"))
    hang = Hanging()
    try:
        os.environ.update({"EG_EMBEDDINGS": "1", "EG_EMBEDDINGS_CACHE": str(tmp), "EG_EMBEDDINGS_TIMEOUT": "0.5"})
        mcp_server._EMBEDDINGS[str(tmp)] = (hang, EE.VectorCache(tmp), None)
        t0 = time.monotonic()
        r = mcp_server.k_retrieve(K.Knowledge(repo), {"queries": qs, "scope": "portable"})
        expect(time.monotonic() - t0 < 3 and "timed out after 0.5 s" in r["dense"]["reason"],
               f"eg_retrieve returns BM25 within EG_EMBEDDINGS_TIMEOUT when the provider hangs ({r['dense']})")
        expect(EE.timeout_from({"EG_EMBEDDINGS_TIMEOUT": "x"}, 20.0) == 20.0
               and EE.timeout_from({"EG_EMBEDDINGS_TIMEOUT": "-3"}, 20.0) == 20.0
               and EE.timeout_from({"EG_EMBEDDINGS_TIMEOUT": "7.5"}, 20.0) == 7.5,
               "EG_EMBEDDINGS_TIMEOUT: a positive number, else the default")
    finally:
        hang.release.set()
        mcp_server._EMBEDDINGS.clear()
        shutil.rmtree(tmp)
        for k in keys:
            os.environ.pop(k, None)
            if saved[k] is not None:
                os.environ[k] = saved[k]


def test_cache_key_model_and_dimension():
    text = "the same text for every provider"
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-key-"))
    try:
        cache = EE.VectorCache(tmp)
        m1 = EE.FixtureEmbeddings({text: [1.0, 0.0, 0.0]}, model="model-one", dimension=3)
        m2 = EE.FixtureEmbeddings({text: [0.0, 1.0, 0.0]}, model="model-two", dimension=3)
        m1d4 = EE.FixtureEmbeddings({text: [0.0, 0.0, 0.0, 1.0]}, model="model-one", dimension=4)
        got = [cache.vectors(p, [text]) for p in (m1, m2, m1d4)]
        expect(got == [[[1.0, 0.0, 0.0]], [[0.0, 1.0, 0.0]], [[0.0, 0.0, 0.0, 1.0]]],
               f"one cache, one text: each model and dimension gets its own vector ({got})")
        expect(len(m1.calls) == len(m2.calls) == len(m1d4.calls) == 1,
               "a second model or dimension is embedded, never served another's vector")
        fresh = EE.VectorCache(tmp)
        again = [EE.FixtureEmbeddings({}, model=p.model, dimension=p.dimension) for p in (m1, m2, m1d4)]
        expect([fresh.vectors(p, [text]) for p in again] == got and all(p.calls == [] for p in again),
               "from disk too, each model and dimension reads back its own vector")
        expect(EE.content_key("a", 3, text) != EE.content_key("b", 3, text) != EE.content_key("b", 4, text),
               "the content key covers the model and the dimension")
        # A damaged entry is dropped on load and fetched again.
        f = tmp / "vectors-model-one-3.json"
        stored = json.loads(f.read_text(encoding="utf-8"))
        stored[EE.content_key("model-one", 3, text)] = [1.0, "x"]
        f.write_text(json.dumps(stored), encoding="utf-8")
        refetch = EE.FixtureEmbeddings({text: [1.0, 0.0, 0.0]}, model="model-one", dimension=3)
        expect(EE.VectorCache(tmp).vectors(refetch, [text]) == [[1.0, 0.0, 0.0]] and len(refetch.calls) == 1,
               "a damaged cache entry is dropped on load and embedded again")
    finally:
        shutil.rmtree(tmp)


def test_cache(kb):
    qs = ["zebra", "platypus"]
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-cache-"))
    try:
        first = shaped_provider(kb)
        r1 = K.retrieve(kb, qs, embeddings=first, vector_cache=EE.VectorCache(tmp / "vectors"))
        files = sorted(p.name for p in (tmp / "vectors").iterdir())
        expect(files == ["vectors-fixture-shaped-3.json"], f"one cache file per model, in the named folder ({files})")
        expect(len(first.calls) == 1, "the first run embeds once")
        second = shaped_provider(kb)
        r2 = K.retrieve(kb, qs, embeddings=second, vector_cache=EE.VectorCache(tmp / "vectors"))
        expect(second.calls == [] and r2 == r1, "a second run reads every vector from the cache: no call, same answer")
        third = shaped_provider(kb)
        cache = EE.VectorCache(tmp / "vectors")
        K.retrieve(kb, qs + ["a brand new query text"], embeddings=EE.FixtureEmbeddings(
            {**third.vectors, "a brand new query text": [0.0, 1.0, 0.0]}, model="fixture-shaped", dimension=3),
            vector_cache=cache)
        expect(r1 == K.retrieve(kb, qs, embeddings=shaped_provider(kb)), "with or without a cache, the same answer")
        stored = json.loads((tmp / "vectors" / files[0]).read_text(encoding="utf-8"))
        key = EE.content_key("fixture-shaped", 3, "a brand new query text")
        indexed = {t for cid in eligible_ids(kb) for _f, t in K._retrieval_fields(kb.cards()[cid])}
        expect(key in stored and len(stored) == len(indexed | set(qs)) + 1,
               "only the new text was added, keyed by content hash")
        mem = shaped_provider(kb)
        cache = EE.VectorCache()
        K.retrieve(kb, qs, embeddings=mem, vector_cache=cache)
        K.retrieve(kb, qs, embeddings=mem, vector_cache=cache)
        expect(len(mem.calls) == 1, "a cache without a folder keeps vectors in memory for its lifetime")
    finally:
        shutil.rmtree(tmp)
    for inside in (EE.CHECKOUT, EE.CHECKOUT / "Knowledge" / "cache", EE.CHECKOUT / "awbp" / ".." / "x"):
        try:
            EE.VectorCache(inside)
            expect(False, f"a cache folder inside the checkout is refused ({inside.name})")
        except ValueError:
            expect(True, f"a cache folder inside the checkout is refused ({inside.name})")
        expect(not (EE.CHECKOUT / "Knowledge" / "cache").exists(), "a refused cache folder is never created")


def test_cli(repo):
    saved = {k: os.environ.pop(k, None) for k in ("EG_EMBEDDINGS", "EG_EMBEDDINGS_CACHE")}
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = K.main(["retrieve", "zebra", "quokka", "--embeddings", "openai"], repo=repo)
        r = json.loads(buf.getvalue())
        expect(code == 0 and r["dense"]["unavailable"] and "EG_EMBEDDINGS" in r["dense"]["reason"],
               "CLI --embeddings openai without EG_EMBEDDINGS=1: BM25 answer, `dense` says why")
        expect({k: v for k, v in r.items() if k != "dense"} == json.loads(json.dumps(K.retrieve(K.Knowledge(repo),
               ["zebra", "quokka"]))), "... and its cards are the BM25 answer")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = K.main(["retrieve", "zebra", "quokka"], repo=repo)
        expect(code == 0 and "dense" not in json.loads(buf.getvalue()), "CLI default: BM25 only, no `dense`")
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = K.main(["retrieve", "zebra", "--embeddings", "openai", "--embeddings-cache",
                           str(EE.CHECKOUT / "cache-here")], repo=repo)
        expect(code == 1 and "outside the Earned Green checkout" in buf.getvalue()
               and not (EE.CHECKOUT / "cache-here").exists(), "CLI refuses a cache folder inside the checkout")
    finally:
        for k, v in saved.items():
            if v is not None:
                os.environ[k] = v


def test_mcp(repo):
    import mcp_server
    keys = ("EG_EMBEDDINGS", "EG_EMBEDDINGS_CACHE", "EG_OPENAI_API_KEY", "OPENAI_API_KEY")
    saved = {k: os.environ.pop(k, None) for k in keys}
    kb = K.Knowledge(repo)
    qs = ["zebra", "quokka", "narwhal"]
    try:
        r = mcp_server.k_retrieve(kb, {"queries": qs, "scope": "portable"})
        expect("dense" not in r and {k: v for k, v in r.items() if k != "scope"} == K.retrieve(kb, qs),
               "MCP without EG_EMBEDDINGS: exactly knowledge.retrieve, BM25 only")
        os.environ["EG_EMBEDDINGS"] = "1"
        r = mcp_server.k_retrieve(kb, {"queries": qs, "scope": "portable"})
        expect(r["dense"]["unavailable"] and "no API key" in r["dense"]["reason"]
               and {k: v for k, v in r.items() if k not in ("scope", "dense")} == K.retrieve(kb, qs),
               f"MCP with EG_EMBEDDINGS=1 and no key: the BM25 answer, and `dense` says why ({r.get('dense')})")
        import test_mcp_v2 as V
        problems = V.validate({**r, "status": {"state": "ok"}, "truncated": False},
                              mcp_server.OUTPUT_SCHEMAS["eg_retrieve"])
        expect(not [p for p in problems if "status" not in p], f"the answer with `dense` fits the output schema ({problems[:2]})")
        os.environ["EG_EMBEDDINGS_CACHE"] = str(EE.CHECKOUT / "cache-here")
        r = mcp_server.k_retrieve(kb, {"queries": qs, "scope": "portable"})
        expect(r["dense"]["unavailable"] and "outside the Earned Green checkout" in r["dense"]["reason"]
               and not (EE.CHECKOUT / "cache-here").exists(), "MCP refuses a cache folder inside the checkout, BM25 answers")
        tmp = Path(tempfile.mkdtemp(prefix="eg-dense-mcp-"))
        try:
            mcp_server._EMBEDDINGS[str(tmp)] = (shaped_provider(kb), EE.VectorCache(tmp), None)
            os.environ["EG_EMBEDDINGS_CACHE"] = str(tmp)
            r = mcp_server.k_retrieve(kb, {"queries": ["zebra", "platypus"], "scope": "portable"})
            expect(r["dense"]["used"] and r["cards"] == K.retrieve(kb, ["zebra", "platypus"],
                   embeddings=shaped_provider(kb))["cards"], "MCP with a working provider: the hybrid answer")
            problems = V.validate({**r, "status": {"state": "ok"}, "truncated": False},
                                  mcp_server.OUTPUT_SCHEMAS["eg_retrieve"])
            expect(not [p for p in problems if "status" not in p], f"the hybrid answer fits the output schema ({problems[:2]})")
        finally:
            mcp_server._EMBEDDINGS.clear()
            shutil.rmtree(tmp)
    finally:
        for k in keys:
            os.environ.pop(k, None)
            if saved[k] is not None:
                os.environ[k] = saved[k]


def test_switch_exactly_one():
    for value, on in (("1", True), ("true", False), ("yes", False), ("Yes", False), ("TRUE", False), (" 1", False),
                      ("1 ", False), ("0", False), ("", False)):
        expect(EE.enabled({"EG_EMBEDDINGS": value}) is on, f"EG_EMBEDDINGS={value!r} turns paid calls {'on' if on else 'off'}")


def meter_like_map():
    """A stand-in for hermes_ai_meter.providers with the real one's matching: provider_for lower-cases and
    drops a port, then matches the host or a parent domain; it does NOT strip a trailing dot."""
    m = types.ModuleType("hermes_ai_meter.providers")

    def provider_for(host):
        host = (host or "").lower().split(":")[0]
        return "openai" if host == "api.openai.com" or host.endswith(".api.openai.com") else None
    m.provider_for = provider_for
    m.endpoint_for = lambda provider, method, path: "embedding" if path.endswith("/embeddings") else None
    return m


def test_host_exactly_as_the_meter_sees_it():
    try:
        import httpx
    except ImportError:
        print("SKIP: httpx is not installed, so the host checks through a transport did not run")
        return
    sent = []

    def handler(request):
        sent.append(str(request.url))
        return httpx.Response(200, json={"data": [{"index": 0, "embedding": [1.0, 0.0, 0.0]}]})
    bad = ["https://api.openai.com./v1", "https://api.openai.com../v1", "https://API.openai.com/v1",
           "https://Api.OpenAI.com/v1", "https://api.openai.com:443/v1", "https://api.openai.com:8443/v1",
           "https://user@api.openai.com/v1", "https://user:pw@api.openai.com/v1", "https://104.18.6.192/v1",
           "https://[2606:4700::6812:6c0]/v1", "http://api.openai.com/v1", "https://api.openai.com/v1?x=1",
           "https://api.openai.com/v1#frag", "https://api.openai.com" + chr(92) + "@evil.example/v1",
           "https://api.openai.com /v1", "https://evil.example/v1", "https://api.openai.com.evil.example/v1"]
    for maps in (None, meter_like_map()):
        real_map = sys.modules.get("hermes_ai_meter.providers", "absent")
        sys.modules["hermes_ai_meter.providers"] = maps
        try:
            with meter_as(FakeMeter(True)):
                for base in bad:
                    prov = EE.OpenAIEmbeddings(dimension=3, transport=httpx.MockTransport(handler),
                                               environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k",
                                                        "OPENAI_BASE_URL": base})
                    try:
                        prov.embed(["a"])
                        refused = False
                    except Exception as exc:             # noqa: BLE001
                        refused = "OPENAI_BASE_URL" in str(exc)
                    expect(refused, f"{'meter map' if maps else 'no map'}: {base!r} is refused")
                ok = EE.OpenAIEmbeddings(dimension=3, transport=httpx.MockTransport(handler),
                                         environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k"}).embed(["a"])
                expect(ok == [[1.0, 0.0, 0.0]], f"{'meter map' if maps else 'no map'}: https://api.openai.com/v1 passes")
        finally:
            if real_map == "absent":
                sys.modules.pop("hermes_ai_meter.providers", None)
            else:
                sys.modules["hermes_ai_meter.providers"] = real_map
    expect(sent == ["https://api.openai.com/v1/embeddings"] * 2, f"only the two plain requests were sent ({sent})")
    with_dot = EE.host_refusal("https://api.openai.com./v1/embeddings")
    expect(with_dot is not None and "trailing dot" in with_dot, "the trailing-dot host is named as such")


def test_no_retry_after_deadline(kb):
    import time
    try:
        import httpx
    except ImportError:
        print("SKIP: httpx is not installed")
        return
    sent = []

    def unavailable(request):
        sent.append(time.monotonic())
        return httpx.Response(503, headers={"retry-after": "1"}, json={"error": "busy"})
    with meter_as(FakeMeter(True)):
        prov = EE.OpenAIEmbeddings(dimension=3, transport=httpx.MockTransport(unavailable),
                                   environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k"})
        r = K.retrieve(kb, ["zebra"], embeddings=prov, dense_timeout=0.5)
        time.sleep(2.5)                              # the worker's 1 s retry wait has long passed
    expect("timed out" in r["dense"]["reason"] and len(sent) == 1,
           f"after the deadline the worker sends no retry ({len(sent)} requests)")
    left = K.finish_dense_workers(wait=5)
    expect(left == [], "no dense worker is left running")


EXIT_SCRIPT = r'''
import json, socket, sys, threading, time, types
sys.dont_write_bytecode = True
log_path, awbp, repo = sys.argv[1], sys.argv[2], sys.argv[3]
def no_net(*a, **k):
    raise AssertionError("network")
socket.socket.connect = no_net
socket.create_connection = no_net
sys.path.insert(0, awbp)
import contextlib, httpx
def note(what):
    with open(log_path, "a", encoding="utf-8") as fh:
        fh.write(what + "\n")
meter = types.ModuleType("hermes_ai_meter")
meter.installed = lambda: True
meter.scope = lambda **kw: contextlib.nullcontext()
sys.modules["hermes_ai_meter"] = meter
def answer(request):
    # Like the real meter: a Call begins when the request goes out and is recorded only at its response.
    note("begin " + str(request.url))
    body = json.loads(request.content)
    time.sleep(2.0)
    note("finish")
    return httpx.Response(200, json={"data": [
        {"index": i, "embedding": [1.0] + [0.0] * 1535} for i in range(len(body["input"]))]})
import eg_embeddings
# A mock transport: no socket and no TLS set-up. The watchdog's own test covers real sockets.
eg_embeddings.OpenAIEmbeddings._client = lambda self, httpx, sockets: httpx.Client(transport=httpx.MockTransport(answer))
import knowledge
code = knowledge.main(["retrieve", "zebra", "quokka", "--embeddings", "openai", "--embeddings-timeout", "0.5"],
                      repo=__import__("pathlib").Path(repo))
note("exit " + str(code))
'''


def test_request_in_flight_is_recorded_at_exit(repo, bug_back=False):
    """A stand-in meter that records begin and finish, as the re-audit's did: the CLI times out after
    0.5 s, prints BM25 and exits, while its one request takes 2 s. No begin may lack its finish."""
    import subprocess
    try:
        import httpx  # noqa: F401
    except ImportError:
        print("SKIP: httpx is not installed")
        return
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-exit-"))
    try:
        script, log = tmp / "cli.py", tmp / "meter.log"
        text = EXIT_SCRIPT
        if bug_back:
            text = text.replace("import knowledge\n", "import knowledge\nknowledge.finish_dense_workers = lambda wait=0: []\n")
        script.write_text(text, encoding="utf-8")
        env = {k: v for k, v in os.environ.items() if k not in ("EG_EMBEDDINGS_CACHE", "OPENAI_BASE_URL")}
        # The script brings its own stand-in meter, so the installed one must not start with Python.
        env.update({"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "sk-test-not-real", "PYTHONDONTWRITEBYTECODE": "1",
                    "PYTHONPATH": child_pythonpath(), "AI_METER_DISABLED": "1"})
        done = subprocess.run([sys.executable, "-B", str(script), str(log), str(TESTS.parent), str(repo)],
                              capture_output=True, text=True, timeout=120, env=env)
        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        begins = [ln for ln in lines if ln.startswith("begin")]
        finishes = [ln for ln in lines if ln == "finish"]
        out = json.loads(done.stdout) if done.stdout.strip().startswith("{") else {}
        return {"timed_out": "timed out" in ((out.get("dense") or {}).get("reason") or ""),
                "begins": len(begins), "finishes": len(finishes), "exit_before_finish":
                lines.index("exit 0") < lines.index("finish") if "finish" in lines and "exit 0" in lines else None,
                "reason": ((out.get("dense") or {}).get("reason") or "")[:120], "stderr": done.stderr[-300:],
                "code": done.returncode}
    finally:
        shutil.rmtree(tmp)


def test_exit_waits_for_in_flight(repo):
    got = test_request_in_flight_is_recorded_at_exit(repo)
    if got is None:
        return
    expect(got["timed_out"] and got["begins"] == 1 and got["finishes"] == 1,
           f"the CLI times out, and the request already sent finishes (is recorded) before the process ends ({got})")
    expect(got["exit_before_finish"] is False, f"... the CLI waits for it before it returns, not only at exit ({got})")


def real_meter_src() -> str | None:
    """Where the real HermesAIMeter package can be imported from: already importable (""), EG_TEST_METER_SRC,
    or a HermesAIMeter checkout beside this one (its src/ folder); None when none is found."""
    import importlib.util
    if importlib.util.find_spec("hermes_ai_meter") is not None:
        return ""
    for folder in (os.environ.get("EG_TEST_METER_SRC", ""), str(EE.CHECKOUT.parent / "HermesAIMeter" / "src")):
        if folder and (Path(folder) / "hermes_ai_meter" / "__init__.py").is_file():
            return folder
    return None


REAL_METER_SCRIPT = r'''
import json, os, socket, sys, time
sys.dont_write_bytecode = True
spool, awbp, repo, meter_src, delays, mode = sys.argv[1:7]
def no_net(*a, **k):
    raise AssertionError("network")
socket.socket.connect = no_net
socket.create_connection = no_net
if meter_src:
    sys.path.insert(0, meter_src)
sys.path.insert(0, awbp)
import hermes_ai_meter
assert hermes_ai_meter.install(service="eg-retrieval-test"), "the meter did not install"
import httpx
delays = [float(x) for x in delays.split(",")]
def answer(request):
    body = json.loads(request.content)
    time.sleep(delays.pop(0) if delays else 0.0)
    return httpx.Response(200, json={"object": "list", "model": "text-embedding-3-small",
                                     "usage": {"prompt_tokens": 5, "total_tokens": 5},
                                     "data": [{"object": "embedding", "index": i, "embedding": [1.0] + [0.0] * 1535}
                                              for i in range(len(body["input"]))]})
import eg_embeddings
# A mock transport under the meter's patched Client.send: no socket, no TLS set-up.
eg_embeddings.OpenAIEmbeddings._client = lambda self, httpx, sockets: httpx.Client(transport=httpx.MockTransport(answer))
import knowledge
if mode == "bug":
    # The code before this fix: no explicit wait in the CLI, only an atexit wait registered at the first worker.
    import atexit
    knowledge.finish_dense_workers = lambda *a, **k: []
    knowledge._DENSE_ATEXIT.append(True)
    def old_exit_wait():
        for worker, stop in list(knowledge._DENSE_WORKERS.items()):
            stop.set()
        for worker in list(knowledge._DENSE_WORKERS):
            worker.join(40)
    atexit.register(old_exit_wait)
sys.argv = ["knowledge"]
code = knowledge.main(["retrieve", "zebra", "quokka", "--embeddings", "openai", "--embeddings-timeout", "0.5"],
                      repo=__import__("pathlib").Path(repo))
# The meter keeps the rows of a mocked call in memory and never stores or uploads them. Read them as the command
# returns, so a request still in flight has no row here.
try:
    from hermes_ai_meter.testing import recent_mock_rows
except ImportError:
    recent_mock_rows = tuple
os.makedirs(spool, exist_ok=True)
with open(os.path.join(spool, "mock-rows.jsonl"), "w", encoding="utf-8") as fh:
    fh.writelines(json.dumps(row, default=str) + "\n" for row in recent_mock_rows())
'''


def stored_rows(spool: Path) -> list:
    rows = []
    for f in sorted(spool.glob("*.jsonl")) if spool.is_dir() else []:   # a file's prefix differs by meter release
        rows += [json.loads(line) for line in f.read_text(encoding="utf-8").splitlines() if line.strip()]
    return rows


def run_real_meter(repo, delays: str, mode: str = "fixed"):
    import subprocess
    src = real_meter_src()
    if src is None:
        return None
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-meter-"))
    try:
        script, spool = tmp / "cli.py", tmp / "spool"
        script.write_text(REAL_METER_SCRIPT, encoding="utf-8")
        drop = ("AI_METER_DSN", "UDS_DATABASE_URL", "DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_PORT",
                "AI_METER_DISABLED", "EG_EMBEDDINGS_CACHE", "OPENAI_BASE_URL", "PGHOST", "PGSERVICE")
        env = {k: v for k, v in os.environ.items() if k.upper() not in drop}   # no database: rows go to the spool
        env.update({"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "sk-test-not-real", "AI_METER_SPOOL_DIR": str(spool),
                    "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": child_pythonpath()})
        done = subprocess.run([sys.executable, "-B", str(script), str(spool), str(TESTS.parent), str(repo), src,
                               delays, mode], capture_output=True, text=True, timeout=180, env=env)
        out = json.loads(done.stdout) if done.stdout.strip().startswith("{") else {}
        rows = stored_rows(spool)
        return {"reason": ((out.get("dense") or {}).get("reason") or "")[:80], "rows": len(rows),
                "endpoints": sorted({r.get("endpoint") for r in rows}), "products": sorted({r.get("product") for r in rows}),
                "code": done.returncode, "stderr": done.stderr[-400:]}
    finally:
        shutil.rmtree(tmp)


def test_real_meter_stores_the_late_call(repo):
    got = run_real_meter(repo, "2.0")
    if got is None:
        print("SKIP: the real HermesAIMeter is not importable here (set EG_TEST_METER_SRC), so the stored-row "
              "check did not run")
        return
    expect(got["code"] == 0 and "timed out" in got["reason"] and got["rows"] == 1,
           f"real meter: a request in flight at the CLI's deadline is stored (1 row of 1) ({got})")
    expect(got["products"] == ["Operations"], f"real meter: the stored row's product is Operations ({got['products']})")


def test_request_wall_time_bounded():
    expect(EE.REQUEST_WALL_MAX == EE.REQUEST_MAX_SECONDS + EE.WATCHDOG_GRACE
           and EE.REQUEST_WALL_MAX + 5 <= K.DENSE_EXIT_WAIT,
           f"the exit wait ({K.DENSE_EXIT_WAIT} s) covers the longest one request can take ({EE.REQUEST_WALL_MAX} s)")


def test_canonical_path():
    for base in ("https://api.openai.com/v1/files/x/..", "https://api.openai.com/v1/./files/.",
                 "https://api.openai.com/v1/files/x/../", "https://api.openai.com/v1/%2e%2e/v1",
                 "https://api.openai.com//v1", "https://api.openai.com/v1/files/%2E"):
        why = EE.host_refusal(base.rstrip("/") + "/embeddings")
        expect(why is not None and "OPENAI_BASE_URL" in why, f"a path the client would rewrite is refused: {base}")
    expect(EE.host_refusal("https://api.openai.com/v1/embeddings") is None, "the canonical path passes")
    try:
        import httpx
    except ImportError:
        return
    real_map = sys.modules.get("hermes_ai_meter.providers", "absent")
    sys.modules["hermes_ai_meter.providers"] = meter_like_map()
    asked = []
    sys.modules["hermes_ai_meter.providers"].endpoint_for = lambda p, m, path: asked.append(path) or (
        "embedding" if path == "/v1/embeddings" else None)
    try:
        with meter_as(FakeMeter(True)):
            passed = EE.host_refusal("https://api.openai.com/v1/embeddings") is None
        expect(passed and asked == ["/v1/embeddings"],
               f"endpoint_for is asked about the path httpx sends ({asked})")
    finally:
        if real_map == "absent":
            sys.modules.pop("hermes_ai_meter.providers", None)
        else:
            sys.modules["hermes_ai_meter.providers"] = real_map


def test_metered_only_when_every_check_passes(kb):
    with meter_as(FakeMeter(True)):
        good = EE.OpenAIEmbeddings(environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k"})
        far = EE.OpenAIEmbeddings(environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k",
                                           "OPENAI_BASE_URL": "https://evil.example/v1"})
        off = EE.OpenAIEmbeddings(environ={"OPENAI_API_KEY": "k"})
        expect(good.metered() is True and far.metered() is False and off.metered() is False,
               "metered() is true only when switch, key, meter and host all pass")
        r = K.retrieve(kb, ["zebra"], embeddings=far)
        expect(r["dense"]["unavailable"] and r["dense"]["metered"] is False,
               f"a refused host: dense.metered is false ({r['dense']})")


def test_serve_finishes_workers_on_any_exit():
    import mcp_server
    calls = []
    saved = K.finish_dense_workers
    K.finish_dense_workers = lambda *a, **k: calls.append("finish") or []

    def broken_source():
        yield '{"jsonrpc": "2.0", "method": "ping", "id": 1}'
        raise RuntimeError("stdin broke")
    try:
        mcp_server.serve(stdin=iter([]), stdout=io.StringIO())
        try:
            mcp_server.serve(stdin=broken_source(), stdout=io.StringIO())
        except RuntimeError:
            pass
    finally:
        K.finish_dense_workers = saved
    expect(calls == ["finish", "finish"], f"serve() waits for dense workers on a normal and an exceptional exit ({calls})")


class TrickleServer:
    """A loopback HTTP server that answers slowly, for the request watchdog. Modes:
    headers  the status line, then one header line every `every` seconds for 88 s, then a 60 s body
    body     full headers at once, then one body byte every `every` seconds
    silent   reads the request and says nothing for 88 s
    It reads each request whole first (the request reached the provider), and stops when stop() is called."""

    def __init__(self, mode: str, every: float = 8.0):
        import threading
        self.mode, self.every = mode, every
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(4)
        self.port = self.sock.getsockname()[1]
        self.done = threading.Event()
        self.requests = 0
        self.received = 0                            # bytes any client sent
        self.thread = threading.Thread(target=self._serve, daemon=True)
        self.thread.start()

    def _serve(self):
        import threading
        while not self.done.is_set():
            try:
                self.sock.settimeout(0.2)
                conn, _ = self.sock.accept()
            except OSError:
                continue
            threading.Thread(target=self._answer, args=(conn,), daemon=True).start()

    def _answer(self, conn):
        try:
            data = b""
            while b"\r\n\r\n" not in data:
                got = conn.recv(65536)
                if not got:
                    return
                self.received += len(got)
                data += got
            head, _, body = data.partition(b"\r\n\r\n")
            length = next((int(line.split(b":")[1]) for line in head.split(b"\r\n")
                           if line.lower().startswith(b"content-length:")), 0)
            while len(body) < length:
                got = conn.recv(65536)
                if not got:
                    return
                body += got
            self.requests += 1
            if self.mode == "headers":
                conn.sendall(b"HTTP/1.1 200 OK\r\n")
                for i in range(int(88 / self.every)):
                    if self.done.wait(self.every):
                        return
                    conn.sendall(b"X-Slow: %d\r\n" % i)
                conn.sendall(b"Content-Length: 60\r\n\r\n")
                for _ in range(60):
                    if self.done.wait(1.0):
                        return
                    conn.sendall(b" ")
            elif self.mode == "body":
                conn.sendall(b"HTTP/1.1 200 OK\r\nContent-Type: application/json\r\nContent-Length: 1000\r\n\r\n")
                while not self.done.wait(self.every):
                    conn.sendall(b" ")
            else:
                self.done.wait(88)
        except OSError:
            pass
        finally:
            with contextlib.suppress(OSError):
                conn.close()

    def stop(self):
        self.done.set()
        with contextlib.suppress(OSError):
            self.sock.close()


def loopback_backend(port: int):
    """An httpcore backend that connects every request to 127.0.0.1:`port` and skips TLS (plain HTTP on the
    wire), so a request to https://api.openai.com/... reaches the local trickle server. Test only."""
    import httpcore

    class Plain(httpcore.NetworkStream):
        def __init__(self, inner):
            self.inner = inner

        def read(self, max_bytes, timeout=None):
            return self.inner.read(max_bytes, timeout)

        def write(self, buffer, timeout=None):
            return self.inner.write(buffer, timeout)

        def close(self):
            return self.inner.close()

        def start_tls(self, *args, **kwargs):
            return self

        def get_extra_info(self, info):
            return self.inner.get_extra_info(info)

    class Loopback(httpcore.SyncBackend):
        def connect_tcp(self, *args, **kwargs):
            kwargs.pop("host", None), kwargs.pop("port", None)
            return Plain(super().connect_tcp("127.0.0.1", port, *args[2:], **kwargs))
    return Loopback()


def test_watchdog_cuts_slow_requests():
    """Against a loopback server: headers trickled every 8 s, a body trickled every 8 s, and silence. Each
    request must end within REQUEST_WALL_MAX (here with REQUEST_MAX_SECONDS 3 s): every httpx limit is per
    operation, so without the watchdog each runs for minutes."""
    import ssl
    import threading
    import time
    if not socket_stack("the watchdog check"):
        return
    saved = EE.REQUEST_MAX_SECONDS
    EE.REQUEST_MAX_SECONDS = 3.0
    limit = EE.REQUEST_MAX_SECONDS + EE.WATCHDOG_GRACE
    socket.socket.connect = _loopback_only(_REAL_CONNECT)
    socket.create_connection = _REAL_CREATE
    try:
        for mode in ("headers", "body", "silent"):
            server = TrickleServer(mode)
            box = {}
            try:
                with meter_as(FakeMeter(True)):
                    prov = EE.OpenAIEmbeddings(dimension=3, environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k"},
                                               network_backend=loopback_backend(server.port),
                                               verify=ssl.create_default_context())

                    def run():
                        t0 = time.monotonic()
                        try:
                            prov.embed(["a"])
                        except Exception as exc:     # noqa: BLE001
                            box["error"] = f"{type(exc).__name__}: {exc}"
                        box["took"] = time.monotonic() - t0
                    worker = threading.Thread(target=run, daemon=True)
                    worker.start()
                    worker.join(limit + 10)
            finally:
                server.stop()
            took = box.get("took")
            expect(took is not None and took <= limit and "cut by the watchdog" in box.get("error", "")
                   and server.requests == 1,
                   f"{mode}: the request reached the server and was cut within {limit:g} s "
                   f"({'still running' if took is None else f'{took:.1f} s'}, {box.get('error', '')[:70]})")
    finally:
        EE.REQUEST_MAX_SECONDS = saved
        socket.socket.connect = _no_network
        socket.create_connection = _no_network


def test_watchdog_slow_connect_never_sends():
    """A connect that completes only after the watchdog fired (a slow name lookup or connect): the
    connection is closed before anything is sent, and the call fails as cut."""
    import ssl
    import threading
    import time
    if not socket_stack("the slow-connect check"):
        return
    import httpcore
    saved = EE.REQUEST_MAX_SECONDS
    EE.REQUEST_MAX_SECONDS = 1.0
    socket.socket.connect = _loopback_only(_REAL_CONNECT)
    socket.create_connection = _REAL_CREATE
    server = TrickleServer("silent")
    fast = loopback_backend(server.port)

    class SlowConnect(httpcore.SyncBackend):
        def connect_tcp(self, *args, **kwargs):
            time.sleep(2.5)                          # past the 1 s watchdog, then the connection succeeds
            return fast.connect_tcp(*args, **kwargs)
    box = {}
    try:
        with meter_as(FakeMeter(True)):
            prov = EE.OpenAIEmbeddings(dimension=3, environ={"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "k"},
                                       network_backend=SlowConnect(), verify=ssl.create_default_context())

            def run():
                try:
                    prov.embed(["a"])
                except Exception as exc:             # noqa: BLE001
                    box["error"] = f"{type(exc).__name__}: {exc}"
            worker = threading.Thread(target=run, daemon=True)
            worker.start()
            worker.join(10)
        time.sleep(0.5)                              # let the server read whatever arrived
    finally:
        server.stop()
        EE.REQUEST_MAX_SECONDS = saved
        socket.socket.connect = _no_network
        socket.create_connection = _no_network
    expect("cut by the watchdog" in box.get("error", "") and server.received == 0 and server.requests == 0,
           f"a connect completing after the watchdog fired sends nothing and fails as cut "
           f"({server.received} bytes reached the server, {box.get('error', 'still running')[:80]})")


def _loopback_only(real_connect):
    def connect(self, address, *a, **k):
        host = address[0] if isinstance(address, tuple) else ""
        if host not in ("127.0.0.1", "::1", "localhost"):
            raise NetworkUsed(f"a test tried to reach {host}")
        return real_connect(self, address, *a, **k)
    return connect


WATCHDOG_METER_SCRIPT = r'''
import json, os, ssl, sys
sys.dont_write_bytecode = True
spool, awbp, tests, meter_src, port = sys.argv[1:6]
if meter_src:
    sys.path.insert(0, meter_src)
sys.path.insert(0, awbp)
sys.path.insert(0, tests)
import socket
_real = socket.socket.connect
def guarded(self, address, *a, **k):
    if not (isinstance(address, tuple) and address[0] in ("127.0.0.1", "::1")):
        raise AssertionError("network")
    return _real(self, address, *a, **k)
socket.socket.connect = guarded
import hermes_ai_meter
assert hermes_ai_meter.install(service="eg-retrieval-test")
import httpcore
import eg_embeddings as EE
class Plain(httpcore.NetworkStream):
    def __init__(self, inner): self.inner = inner
    def read(self, n, timeout=None): return self.inner.read(n, timeout)
    def write(self, b, timeout=None): return self.inner.write(b, timeout)
    def close(self): return self.inner.close()
    def start_tls(self, *a, **k): return self
    def get_extra_info(self, info): return self.inner.get_extra_info(info)
class Loopback(httpcore.SyncBackend):
    def connect_tcp(self, *args, **kwargs):
        kwargs.pop("host", None), kwargs.pop("port", None)
        return Plain(super().connect_tcp("127.0.0.1", int(port), *args[2:], **kwargs))
def loopback_backend(_port):
    return Loopback()
EE.REQUEST_MAX_SECONDS = 3.0
prov = EE.OpenAIEmbeddings(dimension=3, network_backend=loopback_backend(int(port)), verify=ssl.create_default_context())
try:
    prov.embed(["a"])
    print("no error")
except EE.ProviderUnavailable as exc:
    print(str(exc))
hermes_ai_meter.flush()
'''


def test_watchdog_row_with_real_meter():
    import subprocess
    import time
    src = real_meter_src()
    if src is None:
        print("SKIP: the real HermesAIMeter is not importable here, so the watchdog's stored row was not checked")
        return
    if not socket_stack("the watchdog's stored-row check"):
        return
    server = TrickleServer("headers")
    tmp = Path(tempfile.mkdtemp(prefix="eg-dense-watchdog-"))
    try:
        script, spool = tmp / "w.py", tmp / "spool"
        script.write_text(WATCHDOG_METER_SCRIPT, encoding="utf-8")
        drop = ("AI_METER_DSN", "UDS_DATABASE_URL", "DB_HOST", "DB_NAME", "DB_USER", "DB_PASSWORD", "DB_PORT",
                "AI_METER_DISABLED", "OPENAI_BASE_URL", "PGHOST", "PGSERVICE")
        env = {k: v for k, v in os.environ.items() if k.upper() not in drop}
        env.update({"EG_EMBEDDINGS": "1", "OPENAI_API_KEY": "sk-test-not-real", "AI_METER_SPOOL_DIR": str(spool),
                    "PYTHONDONTWRITEBYTECODE": "1", "PYTHONPATH": child_pythonpath(),
                    "AI_SPACE_URL": "https://127.0.0.1:9"})   # a made-up row must never reach the company meter
        t0 = time.monotonic()
        try:
            done = subprocess.run([sys.executable, "-B", str(script), str(spool), str(TESTS.parent), str(TESTS), src,
                                   str(server.port)], capture_output=True, text=True, timeout=40, env=env)
            out = done.stdout.strip()
        except subprocess.TimeoutExpired:
            out = "still running after 40 s"
        took = time.monotonic() - t0
        rows = stored_rows(spool)
        # meter releases differ: "error" with the error's text, or (newer) "cut" with the reason in extra
        errors = [r for r in rows if (r.get("status") == "error" and r.get("error"))
                  or (r.get("status") == "cut" and ((r.get("extra") or {}).get("cut") or {}).get("reason"))]
        expect("cut by the watchdog" in out and len(rows) == 1 and len(errors) == 1
               and rows[0].get("product") == "Operations" and rows[0].get("endpoint") == "embedding",
               f"real meter: a request whose headers trickle is cut and stored as an error or cut row "
               f"({took:.1f} s, {out[:60]!r}, {len(rows)} rows, {[(r.get('status'), r.get('error')) for r in rows]})")
    finally:
        server.stop()
        shutil.rmtree(tmp)


def test_exit_wait_runs_once():
    import time
    calls = []
    saved_finish = K.finish_dense_workers
    saved = (K._DENSE_STARTED[0], K._DENSE_FINISHED[0])
    try:
        K._DENSE_STARTED[0] += 1                     # a worker started since the last finish
        K.finish_dense_workers = lambda *a, **k: calls.append("wait") or []
        K._finish_dense_workers_at_exit()
        expect(calls == ["wait"], "atexit waits when no explicit finish covered the workers")
        K.finish_dense_workers = saved_finish
        K.finish_dense_workers(wait=0)
        K.finish_dense_workers = lambda *a, **k: calls.append("wait again") or []
        K._finish_dense_workers_at_exit()
        expect(calls == ["wait"], f"after an explicit finish, the atexit hook does not wait a second time ({calls})")
    finally:
        K.finish_dense_workers = saved_finish
        K._DENSE_STARTED[0], K._DENSE_FINISHED[0] = saved


def main() -> int:
    repo = TK.retrieval_repo()
    try:
        kb = K.Knowledge(repo)
        test_default_unchanged(kb)
        test_hybrid_rrf(kb)
        test_fallback(kb)
        test_real_provider_refuses(kb)
        test_cache(kb)
        test_partial_batches_kept(kb)
        test_deadline_and_cooldown(kb, repo)
        test_cache_key_model_and_dimension()
        test_switch_exactly_one()
        test_host_exactly_as_the_meter_sees_it()
        test_no_retry_after_deadline(kb)
        test_exit_waits_for_in_flight(repo)
        test_real_meter_stores_the_late_call(repo)
        test_request_wall_time_bounded()
        test_canonical_path()
        test_metered_only_when_every_check_passes(kb)
        test_serve_finishes_workers_on_any_exit()
        test_watchdog_cuts_slow_requests()
        test_watchdog_row_with_real_meter()
        test_watchdog_slow_connect_never_sends()
        test_exit_wait_runs_once()
        test_cli(repo)
        test_mcp(repo)
    finally:
        shutil.rmtree(repo)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


def without_live_meter() -> int | None:
    """An installed meter starts with Python and patches httpx before this file runs; the checks here put a stand-in
    module in its place, which breaks those patches. Run the suite in a child Python where the meter does not start
    (no check makes a real call). The real-meter checks start it themselves in their own child."""
    if "hermes_ai_meter" not in sys.modules or os.environ.get("AI_METER_DISABLED") == "1":
        return None
    import subprocess
    return subprocess.run([sys.executable, "-B", str(Path(__file__).resolve()), *sys.argv[1:]],
                          env=dict(os.environ, AI_METER_DISABLED="1")).returncode


if __name__ == "__main__":
    code = without_live_meter()
    raise SystemExit(main() if code is None else code)
