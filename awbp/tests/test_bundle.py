#!/usr/bin/env python3
"""`knowledge bundle`: what a host serves, and the checks that let it refuse a bad one.

A bundle is built only from a checkout whose knowledge check found nothing, only into a new folder outside the
checkout; it carries the card data, the serving code, the release and the recorded check, every file hashed.
`--verify` refuses a changed, missing or extra file and a manifest that does not add up. Served from the bundle,
the knowledge tools answer exactly as the checkout does (the harness command aside, which names where it runs).
"""
from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import tempfile
from contextlib import redirect_stdout
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE))
import knowledge as K  # noqa: E402
import test_knowledge as TK  # noqa: E402

PASS, FAIL = [], []


def expect(cond, label):
    (PASS if cond else FAIL).append(label)


def fixture():
    repo = TK.make_repo()
    (repo / "awbp").mkdir()
    (repo / "awbp" / "serve.py").write_text("print('serve')\n", encoding="utf-8")
    (repo / "awbp" / "tests").mkdir()
    (repo / "awbp" / "tests" / "test_x.py").write_text("x = 1\n", encoding="utf-8")
    K.build(K.Knowledge(repo))
    return repo


def refused(fn, needle):
    try:
        fn()
        return ""
    except K.KnowledgeError as exc:
        return str(exc) if needle in str(exc) else f"(wrong message) {exc}"


def test_build_and_verify():
    repo = fixture()
    tmp = Path(tempfile.mkdtemp(prefix="eg-bundle-test-"))
    try:
        kb = K.Knowledge(repo)
        out = tmp / "b"
        m = K.build_bundle(kb, out)
        expect(K.verify_bundle(out) == [], f"a fresh bundle verifies ({K.verify_bundle(out)})")
        expect(m["schema"] == K.BUNDLE_SCHEMA and m["knowledge_release"] == kb.release()
               and m["cards"]["total"] == len(kb.cards()), "the manifest names schema, release and card counts")
        expect("awbp/serve.py" in m["files"] and not any(f.startswith("awbp/tests/") for f in m["files"]),
               "the serving code is carried, its tests are not")
        expect(all(f.startswith(("Knowledge/data/", "awbp/", "Runtime/stable/")) for f in m["files"]),
               "only card data, serving code and the release stub are carried")
        expect(json.loads((out / "Runtime/stable/manifest.json").read_text(encoding="utf-8")) == {"release": kb.release()},
               "the release stub carries the release and nothing else")
        served = K.Knowledge(out)
        expect(served.cards() == {cid: {**cd} for cid, cd in kb.cards().items()}, "the bundle serves the same cards")
        expect(K.catalogue(served) == K.catalogue(kb), "the bundle answers the catalogue exactly as the checkout")
        expect(K.check_report(served) == m["check_report"] and not m["check_report"]["problems"],
               "in a bundle the check report is the one recorded at build time, with no problems")
        expect(refused(lambda: K.build_bundle(served, tmp / "c"), "build from a checkout"),
               "a bundle is never built from a bundle")
        # verify refuses each kind of damage
        p = out / "Knowledge/data/concerns.json"
        original = p.read_bytes()
        p.write_bytes(original + b" ")
        expect(any(x.startswith("changed Knowledge/data/concerns.json") for x in K.verify_bundle(out)), "an edited file is refused")
        p.write_bytes(original)
        (out / "awbp" / "extra.py").write_text("x\n", encoding="utf-8")
        expect("extra awbp/extra.py" in K.verify_bundle(out), "an added file is refused")
        (out / "awbp" / "extra.py").unlink()
        moved = out / "awbp" / "serve.py"
        keep = moved.read_bytes()
        moved.unlink()
        expect("missing awbp/serve.py" in K.verify_bundle(out), "a missing file is refused")
        moved.write_bytes(keep)
        mf = out / K.BUNDLE_MANIFEST
        man = json.loads(mf.read_text(encoding="utf-8"))
        bad = dict(man, content_hash="0" * 64)
        mf.write_text(json.dumps(bad), encoding="utf-8")
        expect("content_hash does not match the file list" in K.verify_bundle(out), "a wrong content hash is refused")
        mf.write_text(json.dumps(dict(man, schema=99)), encoding="utf-8")
        expect(any("schema 99" in x for x in K.verify_bundle(out)), "another schema is refused")
        mf.write_text(json.dumps(dict(man, check_report=dict(man["check_report"], problems=["x"]))), encoding="utf-8")
        expect("the recorded knowledge check has problems" in K.verify_bundle(out), "a recorded check with problems is refused")
        mf.unlink()
        expect(any("no readable" in x for x in K.verify_bundle(out)), "a bundle without its manifest is refused")
        # build refusals
        expect(refused(lambda: K.build_bundle(kb, repo / "inside"), "outside the checkout"),
               "a bundle is never written inside the checkout")
        (tmp / "full").mkdir()
        (tmp / "full" / "x").write_text("x", encoding="utf-8")
        expect(refused(lambda: K.build_bundle(kb, tmp / "full"), "is not empty"), "a non-empty folder is refused")
        card = TK.load_card(repo, "rule-loop-budget")
        card["summary"] = "x" * 301
        TK.write_card(repo, card)
        expect(refused(lambda: K.build_bundle(kb, tmp / "d"), "knowledge check found"),
               "a checkout whose check has problems is refused")
        expect(not (tmp / "d").exists() or not any((tmp / "d").iterdir()), "a refused build writes nothing")
        out2 = io.StringIO()
        with redirect_stdout(out2):
            code = K.main(["bundle", "--verify", str(tmp / "nothing-here")], repo=repo)
        expect(code == 1 and "bundle refused" in out2.getvalue(), "the CLI's --verify exits 1 on a bad bundle")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        shutil.rmtree(repo, ignore_errors=True)


CHILD = r'''
import json, sys
sys.path.insert(0, sys.argv[1] + "/awbp")
import mcp_server, knowledge
kb = knowledge.Knowledge(mcp_server.REPO)
out = {}
for name, args in json.loads(sys.argv[2]):
    r = mcp_server.KNOWLEDGE_TOOLS[name](kb, args)
    r["status"] = mcp_server.knowledge_status(kb, r)
    r["status"].pop("server_version", None)
    for k in ("cli", "cli_powershell", "harness"):
        r.pop(k, None)
    out[name + json.dumps(args, sort_keys=True)] = r
print(json.dumps(out))
'''
CALLS = [["eg_status", {}], ["eg_list_concerns", {}], ["eg_catalogue", {"scope": "portable"}],
         ["eg_catalogue", {"page": 2, "scope": "all"}],
         ["eg_get_cards", {"ids": ["rule-verify-final-state", "tool-mcp-server"]}],
         ["eg_get_card", {"id": "rule-verify-final-state"}],
         ["eg_retrieve", {"queries": ["backfill the orders table", "duplicate rows on rerun"], "scope": "portable"}],
         ["eg_check_plan", {"plan": "add a retry to the payment call", "concerns": ["false-completion"],
                            "scope": "portable"}],
         ["eg_search", {"query": "retry"}], ["eg_list_cards", {"type": "tool"}]]


def test_real_bundle_answers_like_the_checkout():
    """On this checkout's real cards and code: every knowledge tool answers the same from a bundle (a check that
    is not clean here, mid-edit, is reported as a skip, never as a pass)."""
    kb = K.Knowledge(K.REPO)
    if K.check_report(kb)["problems"]:
        print("SKIP: this checkout's knowledge check has problems right now, so no bundle can be built from it")
        return
    tmp = Path(tempfile.mkdtemp(prefix="eg-bundle-real-"))
    try:
        out = tmp / "b"
        K.build_bundle(kb, out)
        expect(K.verify_bundle(out) == [], "the real bundle verifies")
        answers = {}
        for label, root in (("checkout", K.REPO), ("bundle", out)):
            r = subprocess.run([sys.executable, "-B", "-c", CHILD, str(root), json.dumps(CALLS)], capture_output=True,
                               text=True, encoding="utf-8", cwd=str(tmp), timeout=600)
            expect(r.returncode == 0, f"the {label} answers every call ({r.stderr[-300:]})")
            answers[label] = json.loads(r.stdout) if r.returncode == 0 else {}
        for key, want in answers["checkout"].items():
            expect(answers["bundle"].get(key) == want, f"served from the bundle, {key[:60]} answers as the checkout")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    test_build_and_verify()
    test_real_bundle_answers_like_the_checkout()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
