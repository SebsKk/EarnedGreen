#!/usr/bin/env python3
"""The client identifier check (synthesis item G3): awbp/client_identifiers.py, its CLI, and the pre-submit gate.

  * the registry: a JSON object (clients with id, name, slug, aliases, domains, urls, tenant_ids), a JSON list and
    a text file are read; enforcement, allow entries (a reason is required), ignore_values and exclude_paths; an
    identifier under 4 characters is not checked and is counted; the setup template is empty and parses;
  * the detectors: a listed identifier (any case, - _ and space alike, a domain, a tenant UUID), a branch on a client
    variable (==, !=, ===, reversed, in, includes, SQL =) and a UUID literal fire; ordinary variables, ignored
    values, the nil UUID and comments for branches do not;
  * scope: tests, fixtures, seeds, configuration, docs, vendored and Earned Green folders are left out;
  * severity: warn mode warns on everything; block mode blocks listed identifiers and branches; the gate blocks a
    listed identifier in any mode; a UUID and a comment always warn; an allow mark or entry with a reason allows,
    one without a reason allows nothing;
  * the CLI in a scratch git repository: --diff, --staged, --files and --pre-push read only added lines, print
    file, line and why, exit 0 in warn mode and 1 in block mode, 2 when git fails; --json;
  * the personal data scan reads the same registry (one list per repository);
  * the gate: a listed client in a production file fails as client-identifier-in-change, a branch warns as
    client-identifier-shape, a client name in a test file is left out.

Sandboxed: every folder is a temp folder, HOME, USERPROFILE, TEMP, TMP, APPDATA, LOCALAPPDATA and the anchor
folder are private, the environment is an allowlist, nothing touches the network, and the client names are
invented here (Earned Green ships none).

    python -B awbp/tests/test_client_identifiers.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
GATE = AWBP / "pre_submit_gate.py"
CLI = AWBP / "client_identifiers.py"
PASS: list[str] = []
FAIL: list[str] = []
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL")
CLIENT = "zeta" + "corp"            # invented, assembled here
CLIENT_NAME = "Zeta Corp Holdings"
TENANT = "3f2504e0-4f89-41d3-9a0c-0305e82c3301"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail != '' and not condition else ''}")


def sandbox(root: Path) -> None:
    private = {}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        private[name] = str(folder)
    (Path(private["USERPROFILE"]) / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
    (Path(private["USERPROFILE"]) / "AppData" / "Roaming").mkdir(parents=True, exist_ok=True)
    kept = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(private)
    os.environ["PSModuleAnalysisCachePath"] = str(Path(private["TEMP"]) / "ps-module-cache")
    os.environ.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.com"})
    tempfile.tempdir = private["TEMP"]


def registry_json(enforcement: str = "warn", **extra) -> str:
    return json.dumps({"enforcement": enforcement,
                       "clients": [{"id": "client-" + "0042", "name": CLIENT_NAME, "slug": CLIENT,
                                    "domains": [CLIENT + ".example"], "tenant_ids": [TENANT], "aliases": ["zc"]}],
                       **extra})


def kinds(rows: list[dict]) -> list[tuple[int, str]]:
    return [(row["line"], row["kind"]) for row in rows]


def test_registry(C) -> None:
    reg = C.parse_registry(registry_json(), ".earned-green/client-registry.json")
    texts = sorted(i.text.lower() for i in reg.identifiers)
    check("registry: id, name, slug, domains and tenant ids are identifiers",
          texts == sorted(["client-0042", CLIENT_NAME.lower(), CLIENT, CLIENT + ".example", TENANT]), texts)
    check("registry: an identifier under 4 characters is not checked and is counted", reg.too_short == 1, reg.too_short)
    check("registry: enforcement warn is read", reg.mode == "warn")
    listed = C.parse_registry(json.dumps([CLIENT, "abc"]), "r.json")
    check("registry: a JSON list of names is read", [i.text for i in listed.identifiers] == [CLIENT])
    text = C.parse_registry(f"# clients\n{CLIENT}\n\n{CLIENT_NAME}\n", "clients.txt")
    check("registry: a text file with one identifier a line is read", len(text.identifiers) == 2)
    bad = C.parse_registry(json.dumps({"enforcement": "loud", "clients": [],
                                       "allow": [{"path": "app/*.py"}, {"reason": "x"}]}), "r.json")
    check("registry: a bad enforcement is a problem and warn is used", bad.mode == "warn"
          and any("enforcement" in p for p in bad.problems), bad.problems)
    check("registry: an allow entry without a reason or a path allows nothing",
          not bad.allow and sum("allow[" in p for p in bad.problems) == 2, bad.problems)
    broken = C.parse_registry("{not json", "r.json")
    check("registry: invalid JSON is a problem, never a crash", broken.problems and not broken.identifiers)
    template = AWBP / "templates" / "config" / "client-registry.json"
    tpl = C.parse_registry(template.read_text(encoding="utf-8"), ".earned-green/client-registry.json")
    data = json.loads(template.read_text(encoding="utf-8"))
    check("the setup template parses with no identifiers, enforcement warn and no problems, and holds no client "
          "list (the inventory comes from the Agent Hub)",
          not tpl.identifiers and tpl.mode == "warn" and not tpl.problems and tpl.legacy_names == 0
          and not {"clients", "source", "exported", "max_age_days"} & set(data), tpl.problems)


def test_detectors(C) -> None:
    reg = C.parse_registry(registry_json(), ".earned-green/client-registry.json")
    code = "\n".join([
        "x = 1",                                                     # 1
        f'if client == "{CLIENT}":',                                 # 2 branch on a listed value
        f"    url = 'https://{CLIENT}.example/api'",                 # 3 listed domain
        f'NAME = "{CLIENT_NAME.upper().replace(" ", "_")}"',         # 4 listed, separators alike
        f'TENANT = "{TENANT}"',                                      # 5 listed tenant id (not a bare uuid)
        'if self_tenant_id != "beta":',                              # 6 an unlisted literal: not judged
        "    pass",                                                  # 7
        'if user.tenant in ("a1", "b2"):',                           # 8 unlisted: not judged
        "    pass",                                                  # 9
        'ID = "9b2e4c1a-7d3f-4e8b-a6c5-1f0e2d3c4b5a"',               # 10 uuid literal
        'NIL = "00000000-0000-0000-0000-000000000000"',              # 11 nil uuid (RFC 4122)
        f"# special handling for {CLIENT}",                          # 12 listed, in a comment
        '# if client == "beta": old code',                           # 13 a comment with no listed value: nothing
        f"def rate_for_{CLIENT}():",                                 # 14 listed, in a name
        f'    return {{"{CLIENT}": 2}}.get(k)',                      # 15 branch: a mapping key
        "",
    ])
    rows = C.find_in_text("app/service.py", code, reg)
    got = kinds(rows)
    want = [(2, "client-branch"), (3, "listed-client"), (4, "listed-client"), (5, "listed-client"),
            (10, "uuid-literal"), (12, "listed-client"), (14, "listed-client"), (15, "client-branch")]
    check("detectors: every planted client fact fires once, and nothing else does", got == want, got)
    check("detectors: a listed identifier in a comment is marked as a comment",
          [r["comment"] for r in rows if r["line"] == 12] == [True])
    extra = C.find_in_text("app/more.py", "\n".join([
        f'x = rate(c)  # tuned for {CLIENT} in March',                # 1 listed, in a trailing comment
        'ID = "11111111-1111-1111-1111-111111111111"',                # 2 a sparse UUID is still a UUID (G-001-07)
        f'url = "https://x.example/#{CLIENT}"; ok = 1',               # 3 a # inside a string is not a comment
        "",
    ]), reg)
    check("detectors: a trailing comment, a sparse UUID and a # inside a string",
          [(r["line"], r["kind"], r["comment"]) for r in extra] == [(1, "listed-client", True), (2, "uuid-literal", False),
                                                                   (3, "listed-client", False)],
          [(r["line"], r["kind"], r["comment"]) for r in extra])
    js = C.find_in_text("src/a.ts", f'const u = "{CLIENT}"; // {CLIENT} again\n', reg)
    check("detectors: in a C family file // starts the comment part",
          [r["comment"] for r in js] == [False, True], [(r["value"], r["comment"]) for r in js])
    tagged = C.parse_registry(registry_json(allow=[{"path": "dags/*.py", "line_pattern": r"product:", "reason":
                                                    "the AI meter names the product that pays"}]), "r.json")
    rows = C.find_in_text("dags/a.py", f'tags = ["product:{CLIENT} Monitoring"]\nX = "{CLIENT}"\n', tagged)
    check("an allow entry with a line_pattern allows only the lines it matches",
          [bool(r["allowed"]) for r in rows] == [True, False], rows)
    bad_pattern = C.parse_registry(registry_json(allow=[{"path": "*", "line_pattern": "(", "reason": "x"}]), "r.json")
    check("an allow entry whose line_pattern does not compile allows nothing", not bad_pattern.allow
          and any("line_pattern" in p for p in bad_pattern.problems), bad_pattern.problems)
    sql = C.find_in_text("db/report.sql", f"SELECT * FROM t WHERE tenant_id = '{CLIENT}';\nWHERE status = 'open';", reg)
    check("detectors: an SQL comparison with a listed value is a client-branch", kinds(sql) == [(1, "client-branch")],
          kinds(sql))
    rows = C.find_in_text("app/x.py", f'name = "{CLIENT}"  # eg-allow-client: the public brand page names them\n', reg)
    check("an eg-allow-client mark with a reason allows the line",
          rows and all(r["allowed"] and "public brand page" in r["allowed"] for r in rows), rows)
    rows = C.find_in_text("app/x.py", f'name = "{CLIENT}"  # eg-allow-client:\n', reg)
    check("an eg-allow-client mark without a reason allows nothing", rows and not rows[0]["allowed"]
          and rows[0]["bare_allow_mark"], rows)
    allow = C.parse_registry(registry_json(allow=[{"path": "app/brand/*.py", "value": CLIENT, "reason": "brand page"}]),
                             "r.json")
    rows = C.find_in_text("app/brand/page.py", f'X = "{CLIENT}"\n', allow)
    other = C.find_in_text("app/core.py", f'X = "{CLIENT}"\n', allow)
    check("an allow entry with a path glob and a reason allows only its files",
          rows[0]["allowed"] and not other[0]["allowed"], (rows, other))
    broken = C.check_texts([("app/broken.py", f'x = 1\nNAME = """{CLIENT} never closed\n')], reg)
    check("a Python file that does not even tokenize is named as not read, never a silent pass",
          broken.files_checked == 0 and any("could not parse" in u for u in broken.unparsed)
          and sum(broken.not_read.values()) == 1, (broken.unparsed, broken.not_read))
    newer = C.check_texts([("app/generic.py", f'def pick[S](x: S) -> S:\n    return "{CLIENT}"\n')], reg)
    check("Python syntax newer than this interpreter is read as tokens: the listed value is found, with a note",
          newer.files_checked == 1 and kinds(newer.warnings) == [(2, "listed-client")]
          and any("tokens only" in u for u in newer.unparsed), (newer.warnings, newer.unparsed))
    svelte = C.find_in_text("src/Page.svelte", "<script>\n  export let t;\n  const fee = t === \"" + CLIENT + "\"\n"
                            "    ? 1 : 2;\n</script>\n<p>Made for " + CLIENT_NAME + "</p>\n", reg)
    check("Svelte: a branch in the script block and a listed name in the markup are both found",
          kinds(svelte) == [(3, "client-branch"), (6, "listed-client")], svelte)
    bom = C.find_in_text("app/bom.py", f'\ufeffimport os\nif os.name == "{CLIENT}":\n    pass\n', reg)
    check("a file that starts with a UTF-8 byte order mark is parsed", kinds(bom) == [(2, "client-branch")], bom)


def test_scope_and_severity(C) -> None:
    reg = C.parse_registry(registry_json(exclude_paths=[{"path": "app/generated/*", "reason": "generated from the API "
                                                          "schema by the build"}]), ".earned-green/client-registry.json")
    for path, want in (("app/main.py", "code"), ("src/App.tsx", "code"), ("db/q.sql", "code"),
                       ("tests/test_main.py", "test"), ("app/fixtures/clients.py", "test"), ("seed_clients.py", "test"),
                       ("src/app.spec.ts", "test"), ("app/config/clients.py", "code"), ("settings.py", "code"),
                       ("vite.config.ts", "code"), ("README.md", "no parser"), ("data/clients.json", "no parser"),
                       ("app/main.go", "no parser"), ("node_modules/x/index.js", "skipped folder"),
                       (".earned-green/ci/x.py", "skipped folder"), ("vendor/lib.py", "code"),
                       ("app/generated/api.py", "excluded"), (".earned-green/client-registry.json", "skipped folder")):
        got = C.classify(path, reg)
        check(f"classify({path}) is {want}", got == want, got)
    text = (f'if client == "{CLIENT}":\n    pass\nif tenant == "beta":\n    pass\n'
            'ID = "9b2e4c1a-7d3f-4e8b-a6c5-1f0e2d3c4b5a"\n')
    items = [("app/main.py", text), ("tests/test_main.py", text), ("app/generated/clients.py", text)]
    warn = C.check_texts(items, reg)
    check("warn mode: every finding warns, the test and excluded files are left out, nothing fails",
          not warn.blocking and kinds(warn.warnings) == [(1, "client-branch"), (5, "uuid-literal")] and not warn.failed
          and warn.files_checked == 1 and warn.files_skipped == {"test": 1, "excluded": 1},
          (warn.blocking, warn.warnings, warn.files_skipped))
    block = C.check_texts(items, reg, "block")
    check("block mode: the branch on a listed value blocks, the UUID warns",
          kinds(block.blocking) == [(1, "client-branch")] and kinds(block.warnings) == [(5, "uuid-literal")]
          and block.failed, (block.blocking, block.warnings))
    gate = C.check_texts(items, reg, gate=True)
    check("the gate: a listed value and a branch on one block in warn mode, the UUID warns",
          kinds(gate.blocking) == [(1, "client-branch")] and len(gate.warnings) == 1, (gate.blocking, gate.warnings))
    comment = C.check_texts([("app/a.py", f"# {CLIENT} asked for this\n")], reg, "block", gate=True)
    check("a listed identifier in a comment only warns, even in block mode and the gate",
          not comment.blocking and len(comment.warnings) == 1)
    broken = C.parse_registry("{bad", "r.json")
    check("a broken registry fails in block mode and only warns in warn mode",
          C.check_texts([], broken, "block").failed and not C.check_texts([], broken, "warn").failed)
    added = C.added_text("a\nb\nc\n", "a\nB2\nc\nd\n")
    check("added_text keeps only added lines at their line numbers", added.split("\n") == ["", "B2", "", "d", ""],
          added.split("\n"))
    check("added_text of a new file keeps every line", C.added_text(None, "x\ny") == "x\ny")
    check("added_line_numbers names the added and changed lines; None for a new file",
          C.added_line_numbers("a\nb\nc\n", "a\nB2\nc\nd\n") == {2, 4} and C.added_line_numbers(None, "x") is None)
    only = C.check_texts([("app/main.py", text, {3})], reg, "block")
    check("only what the change touched is judged: an unchanged branch line is not a finding",
          not only.blocking and not only.warnings, (only.blocking, only.warnings))


RQ_NAME = "Lumen Harbor Insurance"         # GPT's fictional client from RQ-001
RQ_SLUG = "fictional-lumen"
RQ_TENANT = "4242"


def rq_registry(C, **extra):
    data = {"enforcement": "block", "source": "fictional export for the RQ-001 tests", "exported": "2026-10-01",
            "clients": [{"name": RQ_NAME, "slug": RQ_SLUG, "tenant_ids": [RQ_TENANT]}]}
    data.update(extra)
    return C.parse_registry(json.dumps(data), ".earned-green/client-registry.json")


def _rows(C, path: str, text: str, reg) -> list[tuple]:
    return [(r["line"], r["kind"], bool(r["allowed"]), r["comment"]) for r in C.find_in_text(path, text, reg)]


def test_rq001(C, root: Path) -> None:
    """GPT's RQ-001 counterexamples for G3 (G-001-01, 02, 03, 07 and the closed list rows), each in its exact form and
    in other formats, quotes and names: written red on the shipped code first, then fixed."""
    reg = rq_registry(C)
    # G-001-01: an allow marker counts only inside a real comment token, never inside a string.
    for label, path, text in (
            ("GPT's exact string", "probe/literal_allow.py", f'name = "{RQ_NAME} eg-allow-client: displayed label"\n'),
            ("single quotes with a hash inside", "app/a.py", f"label = '{RQ_NAME}  # eg-allow-client: in a string'\n"),
            ("a triple quoted string", "app/b.py", f'TEXT = """{RQ_NAME} eg-allow-client: x\nmore"""\n'),
            ("a TypeScript string with // inside", "src/a.ts",
             f'const label = "{RQ_NAME} // eg-allow-client: in a string";\n'),
            ("a template literal with /* */ inside", "src/b.tsx",
             f"const t = `{RQ_SLUG} /* eg-allow-client: x */`;\n"),
            ("an SQL string with -- inside", "db/q.sql", f"SELECT '{RQ_SLUG} -- eg-allow-client: x';\n")):
        rows = _rows(C, path, text, reg)
        check(f"G-001-01: an allow marker inside {label} allows nothing",
              rows and not any(r[2] for r in rows), rows)
    for label, path, text in (
            ("a Python comment", "app/c.py", f'NAME = "{RQ_NAME}"  # eg-allow-client: public brand page\n'),
            ("a TypeScript line comment", "src/c.ts", f'const n = "{RQ_SLUG}"; // eg-allow-client: the demo tenant\n'),
            ("a block comment before the code", "src/d.js", f'/* eg-allow-client: legal footer */ const n = "{RQ_SLUG}";\n'),
            ("an SQL comment", "db/r.sql", f"WHERE slug = '{RQ_SLUG}' -- eg-allow-client: that client's report\n")):
        rows = _rows(C, path, text, reg)
        check(f"G-001-01: an allow marker in {label} allows the line", rows and all(r[2] for r in rows), rows)
    rows = _rows(C, "app/e.py", f'# eg-allow-client: for the next line only? no\nNAME = "{RQ_SLUG}"\n', reg)
    check("G-001-01: an allow comment on another line does not allow a finding", rows and not any(r[2] for r in rows), rows)
    # G-001-02: expressions are parsed, so formatting never hides a branch on a listed client value.
    for label, path, text, line in (
            ("GPT's multiline equality", "probe/multiline.py", f'if tenant == (\n    "{RQ_SLUG}"\n):\n    pass\n', 2),
            ("another name, one token a line", "app/f.py",
             f"if (\n    insured_party\n    ==\n    '{RQ_SLUG}'\n):\n    pass\n", 4),
            ("a multiline membership test", "app/g.py", f'if org in (\n    "other",\n    "{RQ_SLUG}",\n):\n    pass\n', 3),
            ("a mapping key", "app/h.py", f'RATES = {{\n    "{RQ_SLUG}": 0.5,\n}}\n', 2),
            ("a match case", "app/i.py", f'match t:\n    case "{RQ_SLUG}":\n        pass\n', 2),
            ("a numeric tenant id", "app/j.py", f"if tenant_id == {RQ_TENANT}:\n    pass\n", 1),
            ("a multiline TypeScript comparison", "src/e.ts", f"if (\n  workspace.slug ===\n  '{RQ_SLUG}'\n) {{}}\n", 3),
            ("a switch case", "src/f.js", f'switch (t) {{\n  case "{RQ_SLUG}":\n    break;\n}}\n', 2),
            ("an includes list", "src/g.ts", f'if ([\n  "{RQ_SLUG}",\n].includes(t)) {{}}\n', 2),
            ("an SQL IN list", "db/s.sql", f"SELECT * FROM t\nWHERE slug IN (\n  'x',\n  '{RQ_SLUG}'\n);\n", 4)):
        rows = _rows(C, path, text, reg)
        check(f"G-001-02: {label} is a client-branch at line {line}", (line, "client-branch") in [r[:2] for r in rows], rows)
    # G-001-03: identity comes from the inventory, not from variable names.
    for name in ("insured_party", "organisationIdentifier", "self.cfg['who']"):
        rows = _rows(C, "app/k.py", f'if {name} == "{RQ_SLUG}":\n    pass\n', reg)
        check(f"G-001-03: {name} compared with a listed client value is a client-branch",
              [r[1] for r in rows] == ["client-branch"], rows)
    for text in ('if client == "httpx":\n    pass\n', 'if account == "checking":\n    pass\n',
                 "if workspace == 'local':\n    pass\n", 'if tenant == "beta":\n    pass\n',
                 "if (client === 'axios') {}\n"):
        path = "src/l.ts" if "===" in text else "app/l.py"
        rows = _rows(C, path, text, reg)
        check(f"G-001-03: an unlisted literal is not judged by a variable name: {text.splitlines()[0]}", not rows, rows)
    empty = C.parse_registry(json.dumps({"clients": []}), ".earned-green/client-registry.json")
    res = C.check_texts([("app/m.py", f'if insured_party == "{RQ_SLUG}":\n    pass\n')], empty)
    states = " ".join(list(getattr(res, "states", [])) + res.problems)
    check("G-001-03: an empty inventory is reported as such on the run, never a silent pass", "empty" in states, states)
    nosource = C.parse_registry(json.dumps({"clients": [RQ_SLUG]}), ".earned-green/client-registry.json")
    res = C.check_texts([], nosource)
    states = " ".join(list(getattr(res, "states", [])) + res.problems)
    check("G-001-03: an inventory without its source and export date says so", "source" in states, states)
    stale = rq_registry(C, exported="2025-01-01")
    res = C.check_texts([], stale)
    states = " ".join(list(getattr(res, "states", [])) + res.problems)
    check("G-001-03: an inventory exported long ago is reported stale", "stale" in states, states)
    # G-001-07: wrong registry types are named problems, never exceptions.
    for text in ('{"allow": 1}', '{"allow": "x"}', '{"allow": {"path": "a"}}', '{"clients": {"a": 1}}',
                 '{"clients": [{"name": 5, "slug": ["a", 7]}]}', '{"ignore_values": 3}', '{"exclude_paths": 7}',
                 '{"enforcement": ["block"]}', "5", '{"allow": [{"path": "*", "reason": "x", "line_pattern": 5}]}',
                 '{"exported": 20261001, "clients": []}', '{"max_age_days": "soon", "clients": []}'):
        try:
            got = C.parse_registry(text, "r.json")
            ok, detail = bool(got.problems), got.problems
        except Exception as error:
            ok, detail = False, f"{type(error).__name__}: {error}"
        check(f"G-001-07: registry {text} is a named problem, never an exception", ok, detail)
    for value in ("00000000-0000-4000-8000-000000000004", "11111111-1111-4111-8111-111111111111",
                  "B0000000-0000-4000-8000-000000000002"):
        for path, line in (("app/n.py", f'ID = "{value}"\n'), ("src/n.ts", f"const ID = '{value}';\n")):
            rows = _rows(C, path, line, reg)
            check(f"G-001-07: the sparse valid UUID {value} in {path} is a uuid-literal warning",
                  [r[1] for r in rows] == ["uuid-literal"], rows)
    allowed = rq_registry(C, allow=[{"path": "app/*.py", "value": "00000000-0000-4000-8000-000000000004",
                                     "reason": "the schema's fixed root id"}])
    rows = _rows(C, "app/n.py", 'ID = "00000000-0000-4000-8000-000000000004"\n', allowed)
    check("G-001-07: an explicit value with a reason exempts a UUID", rows and all(r[2] for r in rows), rows)
    rows = _rows(C, "app/n.py", 'NIL = "00000000-0000-0000-0000-000000000000"\n', reg)
    check("G-001-07: the nil UUID (RFC 4122) is still not a finding", not rows, rows)
    # Closed list rows: no guessing meaning from folder or file names; unsupported files are named, never silent.
    res = C.check_texts([("app/settings/rates.py", f'RATE = {{"{RQ_SLUG}": 2}}\n'),
                         ("deploy/handler.py", f'CLIENT = "{RQ_SLUG}"\n'),
                         ("app/main.go", f'const c = "{RQ_SLUG}"\n'), ("templates/page.html", f"<p>{RQ_NAME}</p>\n")],
                        reg)
    found = sorted({r["path"] for r in res.blocking + res.warnings})
    check("closed lists: executable code under settings and deploy folders is read",
          found == ["app/settings/rates.py", "deploy/handler.py"], found)
    not_read = getattr(res, "not_read", {})
    check("closed lists: changed files with no parser here are named as not read, by type",
          isinstance(not_read, dict) and not_read.get(".go") == 1 and not_read.get(".html") == 1, not_read)
    reasoned = rq_registry(C, exclude_paths=[{"path": "app/generated/*", "reason": "generated from the API schema"},
                                             "app/legacy/*"])
    check("closed lists: an exclusion with a reason excludes; a bare glob is a problem and excludes nothing",
          C.classify("app/generated/api.py", reasoned) == "excluded" and C.classify("app/legacy/x.py", reasoned) == "code"
          and any("exclude_paths[1]" in p for p in reasoned.problems), reasoned.problems)
    ignored = rq_registry(C, ignore_values=["internal"])
    check("closed lists: ignore_values is no longer read, and a registry that sets it is told",
          any("ignore_values" in p for p in ignored.problems), ignored.problems)
    gate_rows = C.check_texts([("src/q.ts", f"const sql = `\n-- {RQ_SLUG}\n`;\n"),
                               ("app/q.py", f'SQL = """\n# {RQ_SLUG}\n"""\n')], reg, "warn", gate=True)
    check("closed lists: a line in a string that starts like a comment is code (the gate blocks it)",
          sorted(r["path"] for r in gate_rows.blocking) == ["app/q.py", "src/q.ts"], (gate_rows.blocking, gate_rows.warnings))
    doc = C.check_texts([("app/r.py", f'def f():\n    """Rates for {RQ_NAME}."""\n    return 1\n')], reg, "warn", gate=True)
    check("closed lists: a client name in a docstring is documentation and only warns",
          not doc.blocking and [r["comment"] for r in doc.warnings] == [True], (doc.blocking, doc.warnings))
    # The same counterexamples through the CLI on a committed change (GPT's --diff path).
    repo = root / "rq-repo"
    (repo / "probe").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "client-registry.json").write_text(json.dumps(
        {"enforcement": "block", "source": "fictional", "exported": "2026-10-01",
         "clients": [{"name": RQ_NAME, "slug": RQ_SLUG}]}), encoding="utf-8")
    (repo / "probe" / "span.py").write_text(f'if tenant != (\n    "{RQ_SLUG}"\n):\n    pass\n', encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "probe" / "literal_allow.py").write_text(f'name = "{RQ_NAME} eg-allow-client: displayed label"\n',
                                                     encoding="utf-8")
    (repo / "probe" / "multiline.py").write_text(f'if tenant == (\n    "{RQ_SLUG}"\n):\n    pass\n', encoding="utf-8")
    (repo / "probe" / "span.py").write_text(f'if tenant == (\n    "{RQ_SLUG}"\n):\n    pass\n', encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "probes")
    code, out = cli(repo, "--diff", base)
    check("CLI G-001-01: the marker inside a string does not allow: BLOCK and exit 1",
          code == 1 and "BLOCK probe/literal_allow.py:1: listed-client" in out and "ALLOWED probe/literal_allow" not in out,
          out)
    check("CLI G-001-02: the multiline equality blocks as a client-branch",
          "BLOCK probe/multiline.py:2: client-branch" in out, out)
    check("CLI G-001-02: a branch whose operator line changed counts though its literal line did not",
          "probe/span.py:2: client-branch" in out, out)
    (repo / ".earned-green" / "client-registry.json").write_text('{"allow": 1}', encoding="utf-8")
    code, out = cli(repo, "--diff", base, "--mode", "warn")
    check("CLI G-001-07: a registry with a wrong type warns and the check still runs (exit 0, no traceback)",
          code == 0 and "Traceback" not in out and "allow" in out and "client identifiers (diff)" in out, out)


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def cli(repo: Path, *args: str, stdin: str | None = None) -> tuple[int, str]:
    done = subprocess.run([sys.executable, "-B", str(CLI), "--root", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", input=stdin, timeout=120)
    return done.returncode, done.stdout + done.stderr


def test_cli(C, root: Path) -> None:
    repo = root / "cli-repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "app").mkdir()
    (repo / "tests").mkdir()
    (repo / "app" / "billing.py").write_text(f'OLD = "{CLIENT}"  # already there before the change\n', encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    code, out = cli(repo, "--diff", base)
    check("CLI: no inventory and no change: exit 0, a NOTE that the client inventory was NOT CHECKED, verdict NOT "
          "CHECKED (never PASS)", code == 0 and "NOTE  client inventory NOT CHECKED" in out
          and ": NOT CHECKED (enforcement warn)" in out and ": PASS" not in out, out)
    cache = root / "cli-cache" / "client-inventory.json"
    write_inventory_cache(C, cache, inventory_doc(C, clients=[]) | {"clients": [
        {"name": "Fictional Other Client", "source": "fabrikam:ops.clients", "id": "1",
         "short_forms": ["fictional other client"]}]})
    os.environ.update({C.CACHE_ENV: str(cache), C.OFFLINE_ENV: "1"})
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "client-registry.json").write_text(registry_json(), encoding="utf-8")
    (repo / "app" / "billing.py").write_text(f'OLD = "{CLIENT}"  # already there before the change\n'
                                             f'def rate(client):\n    if client == "{CLIENT}":\n        return 2\n'
                                             '    if client.slug == "beta":\n        return 3\n'
                                             f'LABEL = "{CLIENT_NAME}"\n', encoding="utf-8")
    (repo / "tests" / "test_billing.py").write_text(f'CLIENT = "{CLIENT}"\n', encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "special case")
    code, out = cli(repo, "--diff", base)
    check("CLI --diff: warn mode exits 0 and prints file, line and why for each added finding", code == 0
          and "WARN  app/billing.py:3: client-branch" in out and "special casing" in out
          and "WARN  app/billing.py:7: listed-client" in out and "client facts belong in configuration" in out
          and "PASS (enforcement warn)" in out, out)
    check("CLI --diff: a comparison with a literal that is not in the inventory is not judged", "billing.py:5" not in out,
          out)
    check("CLI --diff: a line that was already there and the test file are not findings",
          "billing.py:1:" not in out and "test_billing" not in out, out)
    code, out = cli(repo, "--diff", base, "--mode", "block")
    check("CLI --mode block: exit 1 with BLOCK lines", code == 1 and "BLOCK app/billing.py:3" in out
          and "BLOCK app/billing.py:7" in out, out)
    (repo / ".earned-green" / "client-registry.json").write_text(registry_json("block"), encoding="utf-8")
    code, out = cli(repo, "--diff", base)
    check("CLI: the registry's enforcement block makes it exit 1", code == 1 and "enforcement block" in out, out)
    code, out = cli(repo, "--diff", base, "--mode", "warn")
    check("CLI: --mode warn overrides the registry", code == 0, out)
    code, out = cli(repo, "--diff", base, "--json")
    report = json.loads(out) if code in (0, 1) and out.strip().startswith("{") else {}
    check("CLI --json: verdict, findings with path, line, kind and why, and what was left out",
          report.get("verdict") == "FAIL" and report.get("files_left_out", {}).get("test") == 1
          and all({"path", "line", "kind", "why"} <= set(r) for r in report.get("blocking", [])), out[-400:])
    (repo / "app" / "new.py").write_text(f'HOST = "{CLIENT}.example"\n', encoding="utf-8")
    git(repo, "add", "app/new.py")
    code, out = cli(repo, "--staged", "--mode", "warn")
    check("CLI --staged reads the staged lines", code == 0 and "app/new.py:1: listed-client" in out, out)
    git(repo, "commit", "-q", "-m", "more")
    code, out = cli(repo, "--files", "app", "--mode", "warn")
    check("CLI --files reads whole files (the line that predates the change too)",
          code == 0 and "app/billing.py:1: listed-client" in out and "app/new.py:1" in out, out)
    head = git(repo, "rev-parse", "HEAD")
    code, out = cli(repo, "--pre-push", "--mode", "warn", stdin=f"refs/heads/main {head} refs/heads/main {base}\n")
    check("CLI --pre-push reads the refs on stdin", code == 0 and "app/new.py:1" in out and "billing.py:3" in out, out)
    code, out = cli(repo, "--diff", "no-such-ref")
    check("CLI: git failing exits 2 and says the check could not run", code == 2 and "could not run" in out, out)
    for name in (C.CACHE_ENV, C.OFFLINE_ENV):
        os.environ.pop(name, None)


def test_pack() -> None:
    import prepare_context
    check("the task pack carries client_identifiers.py and secret_scan.py for the gate",
          {"client_identifiers.py", "secret_scan.py"} <= set(prepare_context.PACK_MODULES), prepare_context.PACK_MODULES)


def test_shared_registry(root: Path) -> None:
    import secret_scan
    repo = root / "shared"
    (repo / ".earned-green").mkdir(parents=True)
    (repo / ".earned-green" / "client-registry.json").write_text(registry_json(), encoding="utf-8")
    config = secret_scan.load_repo_config(repo)
    check("the personal data scan reads the same .earned-green/client-registry.json (one list per repository)",
          config.registry_path == ".earned-green/client-registry.json" and CLIENT in config.client_names,
          (config.registry_path, config.client_names))


LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "add rate().", "source_line": 1, "status": "pending",
                            "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
EVIDENCE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
            "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
            "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a test fixture"}]}


def workspace(root: Path, name: str) -> Path:
    ws = root / name
    (ws / "tests").mkdir(parents=True)
    (ws / "app").mkdir()
    (ws / "app" / "billing.py").write_text("def rate(client):\n    return 1\n", encoding="utf-8")
    (ws / ".earned-green").mkdir()
    (ws / ".earned-green" / "client-registry.json").write_text(registry_json(), encoding="utf-8")
    agentic = ws / ".agentic"
    agentic.mkdir()
    (agentic / "objective-ledger.json").write_text(json.dumps(LEDGER), encoding="utf-8")
    (agentic / "evidence.json").write_text(json.dumps(EVIDENCE), encoding="utf-8")
    shutil.copytree(ws, agentic / "baseline-workspace", ignore=shutil.ignore_patterns(".agentic"))
    (agentic / "baseline-record.json").write_text(json.dumps(
        {"schema_version": 1, "snapshot": "complete", "path": "baseline-workspace", "inventory": {}}), encoding="utf-8")
    return ws


def gate(ws: Path, root: Path) -> dict:
    out = root / f"{ws.name}-result.json"
    subprocess.run([sys.executable, "-B", str(GATE), "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
                    "--evidence", str(ws / ".agentic" / "evidence.json"), "--workspace", str(ws), "--no-reexecute",
                    "--output", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                   timeout=300, cwd=root)
    try:
        return json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def test_gate(root: Path) -> None:
    ws = workspace(root, "gate-listed")
    (ws / "app" / "billing.py").write_text(f'def rate(client):\n    if client == "{CLIENT}":\n        return 2\n'
                                           "    return 1\n", encoding="utf-8")
    (ws / "tests" / "test_billing.py").write_text(f'CLIENT = "{CLIENT}"\n', encoding="utf-8")
    result = gate(ws, root)
    ids = [f["id"] for f in result.get("failures", [])]
    reasons = " ".join(f["reason"] for f in result.get("failures", []) if f["id"] == "client-identifier-in-change")
    check("gate: a branch on a listed client in production code fails as client-identifier-in-change, naming file, "
          "line and why", "client-identifier-in-change" in ids and "app/billing.py line 2: client-branch" in reasons
          and "special casing" in reasons, (ids, reasons[:300]))
    section = result.get("client_identifiers", {})
    check("gate: the client_identifiers section names the registry and leaves the test file out",
          section.get("registry") == ".earned-green/client-registry.json" and section.get("files_left_out", {}).get("test")
          == 1 and "test_billing" not in json.dumps(section.get("findings")), section)
    ws = workspace(root, "gate-branch")
    (ws / "app" / "billing.py").write_text('def rate(client):\n    if client == "beta":\n        return 2\n'
                                           '    return "9b2e4c1a-7d3f-4e8b-a6c5-1f0e2d3c4b5a"\n', encoding="utf-8")
    (ws / "app" / "main.go").write_text(f'package main\nconst c = "{CLIENT}"\n', encoding="utf-8")
    result = gate(ws, root)
    ids = [f["id"] for f in result.get("failures", [])]
    warns = {w["id"]: w["reason"] for w in result.get("warnings", [])}
    check("gate: an unlisted literal is not judged; a UUID literal only warns (client-identifier-shape)",
          "client-identifier-in-change" not in ids and "uuid-literal" in warns.get("client-identifier-shape", "")
          and "beta" not in warns.get("client-identifier-shape", ""), (ids, warns))
    check("gate: a changed file with no parser is a named warning (client-identifier-not-read), never silent",
          ".go 1" in warns.get("client-identifier-not-read", ""), warns)
    ws = workspace(root, "gate-clean")
    (ws / "app" / "billing.py").write_text("def rate(client):\n    return client.rate\n", encoding="utf-8")
    result = gate(ws, root)
    check("gate: a change with no client fact has no client identifier finding",
          not [f for f in result.get("failures", []) + result.get("warnings", [])
               if f["id"] in ("client-identifier-in-change", "client-identifier-shape")]
          and result.get("client_identifiers", {}).get("status") == "checked", result.get("client_identifiers"))
    warns = {w["id"]: w["reason"] for w in result.get("warnings", [])}
    check("gate: a registry that still lists client names is a named warning (client-identifier-inventory, "
          "Deprecated)", "Deprecated" in warns.get("client-identifier-inventory", ""), warns)
    # No inventory at all: told on every run as a note, never a warning (a repository that never listed clients
    # would otherwise carry the same warning on every gate run); the UUID detector still runs.
    ws = workspace(root, "gate-no-registry")
    for folder in (ws, ws / ".agentic" / "baseline-workspace"):
        (folder / ".earned-green" / "client-registry.json").unlink()
    (ws / "app" / "billing.py").write_text('def rate(client):\n    return "9b2e4c1a-7d3f-4e8b-a6c5-1f0e2d3c4b5a"\n',
                                           encoding="utf-8")
    result = gate(ws, root)
    warns = {w["id"]: w["reason"] for w in result.get("warnings", [])}
    section = result.get("client_identifiers", {})
    check("gate: no client inventory is a note in client_identifiers.notes on every run, not a warning",
          "client-identifier-inventory" not in warns
          and any("client inventory NOT CHECKED" in n for n in section.get("notes", []))
          and "uuid-literal" in warns.get("client-identifier-shape", ""), (warns, section.get("notes")))


# ── the client inventory from the Agent Hub (fake endpoint, no network) ──────────────

BASE = "https://ai.example.test"            # a reserved name: never resolves
SECRET = "eg-test-staff-" + "token-7f3a91"   # a fictional token; must never appear in any output or file
AGENT = "eg-test-agent-" + "token-2c5d08"
ONE_WORD_SHORT = "Atlas"                     # invented; a one word name under 8 characters is not checked
ONE_WORD_LONG = "Northwindia"                # invented; a one word name of 8 or more is checked


def inventory_doc(C, exported=None, failed=None, clients=None) -> dict:
    stamp = exported or C._stamp(C._now())
    rows = clients if clients is not None else [
        {"name": CLIENT_NAME, "source": "fabrikam:ops.clients", "database": "fabrikam", "table": "ops.clients", "id": "7",
         "master": True, "short_forms": ["zeta corp holdings", "zeta-corp-holdings", "zeta_corp_holdings",
                                         "zetacorpholdings"]},
        {"name": ONE_WORD_SHORT, "source": "fabrikam:webpage.organizations", "id": "8", "master": False,
         "short_forms": [ONE_WORD_SHORT.lower()]},
        {"name": ONE_WORD_LONG, "source": "globex:globex_v0.organizations", "id": "9", "master": False,
         "short_forms": [ONE_WORD_LONG.lower()]}]
    return {"exported": stamp, "sources_answered": ["fabrikam:ops.clients", "fabrikam:webpage.organizations"],
            "sources_failed": failed or [], "master_source": "fabrikam:ops.clients", "clients": rows}


class FakeSpace:
    """Stands in for C._open: records each request, answers what it was told to."""

    def __init__(self, status=200, body=None, error=None):
        self.status, self.body, self.error, self.calls = status, body, error, []

    def __call__(self, request, timeout):
        self.calls.append({"url": request.full_url, "headers": dict(request.header_items()), "timeout": timeout})
        if self.error is not None:
            raise self.error
        data = self.body if isinstance(self.body, (bytes, bytearray)) else json.dumps(self.body).encode("utf-8")
        return self.status, data


def write_inventory_cache(C, path: Path, doc: dict, read_at=None, source=BASE + "/v0/space/clients") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema_version": C.CACHE_SCHEMA, "source": source,
                                "read_at": read_at or doc["exported"], "response": doc}), encoding="utf-8")


def test_inventory(C, root: Path) -> None:
    import datetime as dt
    import urllib.error
    real_open = C._open
    home = root / "inv-home"
    home.mkdir()
    cache = root / "inv-cache" / "client-inventory.json"
    env = {"AGENT_HUB_API_URL": BASE, C.TOKEN_ENV: SECRET, C.CACHE_ENV: str(cache)}
    try:
        fake = FakeSpace(body=inventory_doc(C))
        C._open = fake
        inv = C.load_inventory(env=env, home=home)
        call = fake.calls[0] if fake.calls else {}
        check("inventory: fetched from GET <Agent Hub>/v0/space/clients with the staff bearer token",
              inv.state == C.CHECKED and call.get("url") == BASE + "/v0/space/clients"
              and call.get("headers", {}).get("Authorization") == "Bearer " + SECRET and not inv.from_cache,
              (inv.state, inv.reason, call.get("url")))
        check("inventory: exported, sources and the master source are kept", inv.exported and inv.master_source
              == "fabrikam:ops.clients" and inv.sources_answered and inv.sources_failed == [], inv.summary())
        stored = cache.read_text(encoding="utf-8") if cache.is_file() else ""
        data = json.loads(stored) if stored else {}
        check("inventory: cached as a dated cache with its source and read time, without the token",
              data.get("source") == BASE + "/v0/space/clients" and data.get("read_at") and data.get("response")
              and SECRET not in stored, sorted(data))
        reg = C.attach_inventory(C.Registry(), inv)
        texts = {i.text for i in reg.identifiers}
        check("inventory: every short form is an identifier (the joined form too)",
              {"zeta corp holdings", "zetacorpholdings", ONE_WORD_LONG.lower()} <= texts, texts)
        check("inventory: a one word name under 8 characters is not checked, by the stated rule, and is counted",
              ONE_WORD_SHORT.lower() not in texts and inv.names_filtered == 1
              and inv.summary()["names_not_checked_one_word"] == 1, (texts, inv.names_filtered))
        tiny = C.Inventory(state=C.CHECKED, clients=[{"name": "Ab Co", "short_forms": ["ab co", "ab-co", "abco", "ab"]}])
        tiny_ids = {i.text for i in C.inventory_identifiers(tiny)}
        check("inventory: a two word name is checked, but a form under 4 characters is not (counted)",
              "ab co" in tiny_ids and "abco" in tiny_ids and "ab" not in tiny_ids and tiny.forms_too_short == 1,
              (tiny_ids, tiny.forms_too_short))
        rows = C.find_in_text("app/rate.py", 'def rate(c):\n    if c.slug == "zetacorpholdings":\n        return 2\n', reg)
        check("inventory: a branch on an inventory short form is a client-branch, with no name kept in the repository",
              [(r["line"], r["kind"]) for r in rows] == [(2, "client-branch")] and "client inventory" in rows[0]["why"],
              rows)
        res = C.check_texts([("app/rate.py", "X = 1\n")], reg)
        check("inventory: every source answered and nothing found: PASS, the summary names the inventory checked",
              res.verdict == "PASS" and "client inventory checked: PASS" in C.summary_line(res, "files"),
              C.summary_line(res, "files"))

        # the cache: used while fresh (no call), refused when stale
        fake = FakeSpace(error=AssertionError("must not be called"))
        C._open = fake
        again = C.load_inventory(env=env, home=home)
        check("inventory: a fresh cache is used without a call", again.state == C.CHECKED and again.from_cache
              and not fake.calls, (again.state, again.reason))
        old = C._stamp(C._now() - dt.timedelta(hours=30))
        write_inventory_cache(C, cache, inventory_doc(C, exported=old))
        stale = C.load_inventory(env=env, home=home, offline=True)
        check("inventory: a cache older than the stated maximum age is refused (NOT CHECKED), never used",
              stale.state == C.NOT_CHECKED and "refused" in stale.reason and "24 hours" in stale.reason
              and not stale.standing and not fake.calls, (stale.state, stale.reason))
        res = C.check_texts([], C.attach_inventory(C.Registry(), stale))
        check("inventory: a refused stale cache makes the verdict NOT CHECKED and is a warning state, not a pass",
              res.verdict == "NOT CHECKED" and any("NOT CHECKED" in s for s in res.states) and not res.notes
              and ": PASS" not in C.summary_line(res, "diff"), (res.verdict, res.states))
        longer = C.load_inventory(env=env, home=home, offline=True, max_age_hours=48)
        check("inventory: the maximum age is stated and can be set (48 hours accepts a 30 hour old cache)",
              longer.state == C.CHECKED and longer.from_cache, (longer.state, longer.reason))
        unreachable = FakeSpace(error=urllib.error.URLError(OSError("no route")))
        C._open = unreachable
        down = C.load_inventory(env=env, home=home)
        check("inventory: unreachable with only a stale cache: NOT CHECKED naming both, not standing",
              down.state == C.NOT_CHECKED and "unreachable" in down.reason and "refused" in down.reason
              and not down.standing and unreachable.calls, down.reason)
        cache.unlink()

        # unreachable, refused, malformed
        C._open = FakeSpace(error=urllib.error.URLError(OSError("no route")))
        down = C.load_inventory(env=env, home=home)
        res = C.check_texts([("app/x.py", "X = 1\n")], C.attach_inventory(C.Registry(), down))
        check("inventory: an unreachable endpoint is NOT CHECKED (a warning), never a silent pass",
              down.state == C.NOT_CHECKED and "unreachable" in down.reason and res.verdict == "NOT CHECKED"
              and res.states and not cache.exists(), (down.reason, res.verdict))
        C._open = FakeSpace(status=401, body=b"")
        refused = C.load_inventory(env=env, home=home)
        check("inventory: a refused token is NOT CHECKED with the HTTP status, and the token is not in the reason",
              refused.state == C.NOT_CHECKED and "HTTP 401" in refused.reason and SECRET not in refused.reason,
              refused.reason)
        C._open = FakeSpace(body={"clients": "all of them"})
        bad = C.load_inventory(env=env, home=home)
        check("inventory: an answer that is not the inventory is NOT CHECKED, never read as one",
              bad.state == C.NOT_CHECKED and "did not answer the client inventory" in bad.reason, bad.reason)

        # a failed source at the Agent Hub
        C._open = FakeSpace(body=inventory_doc(C, failed=[{"source": "globex:globex_v0.organizations",
                                                           "database": "globex", "table": "globex_v0.organizations",
                                                           "reason": "database unreachable"}]))
        part = C.load_inventory(env=env, home=home, refresh=True)
        res = C.check_texts([("app/x.py", "X = 1\n")], C.attach_inventory(C.Registry(), part))
        check("inventory: a failed source is incomplete, named with its reason, the verdict INCOMPLETE (not PASS)",
              part.state == C.INCOMPLETE and "globex:globex_v0.organizations (database unreachable)" in part.reason
              and res.verdict == "INCOMPLETE" and any("incomplete" in s for s in res.states)
              and part.sources_failed[0]["source"] == "globex:globex_v0.organizations", (part.reason, res.states))
        cache.unlink()

        # nothing configured: a standing note, no call
        fake = FakeSpace(error=AssertionError("must not be called"))
        C._open = fake
        none = C.load_inventory(env={C.CACHE_ENV: str(cache), "AGENT_HUB_API_URL": BASE}, home=home)
        res = C.check_texts([], C.attach_inventory(C.Registry(), none))
        check("inventory: without a token: NOT CHECKED as a standing note naming EG_AGENT_HUB_TOKEN, no call",
              none.state == C.NOT_CHECKED and none.standing and C.TOKEN_ENV in none.reason and not fake.calls
              and res.notes and not res.states and res.verdict == "NOT CHECKED", (none.reason, res.notes, res.states))
        nobase = C.load_inventory(env={C.CACHE_ENV: str(cache), C.TOKEN_ENV: SECRET}, home=home)
        check("inventory: without an Agent Hub address: NOT CHECKED, no address typed into the code, no call",
              nobase.state == C.NOT_CHECKED and "AGENT_HUB_API_URL" in nobase.reason and not fake.calls, nobase.reason)
        plain = C.load_inventory(env={C.CACHE_ENV: str(cache), C.TOKEN_ENV: SECRET,
                                      "AGENT_HUB_API_URL": "http://ai.example.test"}, home=home)
        check("inventory: the token is never sent over plain http to another machine",
              plain.state == C.NOT_CHECKED and "not https" in plain.reason and not fake.calls, plain.reason)

        # the Agent Hub agent client's conventions: its saved sign in names the address and carries a token
        signin = home / ".agent-hub"
        signin.mkdir(parents=True)
        (signin / "credentials.json").write_text(json.dumps({
            "version": 1, "url": BASE + "/v0/mcp", "access_token": AGENT, "refresh_token": "r-" + "fictional",
            "expires_at": C._now().timestamp() + 3600}), encoding="utf-8")
        fake = FakeSpace(status=401, body=b"")
        C._open = fake
        agent = C.load_inventory(env={C.CACHE_ENV: str(cache)}, home=home)
        check("inventory: the agent sign in gives the address and token; refused there, it is a standing note "
              "saying to set EG_AGENT_HUB_TOKEN", bool(fake.calls) and fake.calls[0]["url"] == BASE + "/v0/space/clients"
              and agent.state == C.NOT_CHECKED and agent.standing and C.TOKEN_ENV in agent.reason
              and AGENT not in agent.reason, agent.reason)
        C._open = FakeSpace(body=inventory_doc(C))
        ok = C.load_inventory(env={C.CACHE_ENV: str(cache)}, home=home)
        check("inventory: once the agent sign in is accepted, it reads the inventory", ok.state == C.CHECKED, ok.reason)
        cache.unlink()
        (signin / "credentials.json").unlink()

        # the token is never printed: the CLI in process, every outcome, text and JSON
        repo = root / "inv-cli"
        repo.mkdir()
        git(repo, "init", "-q", "-b", "main")
        (repo / "app").mkdir()
        (repo / "app" / "rate.py").write_text('def rate(c):\n    if c == "zeta-corp-holdings":\n        return 2\n',
                                              encoding="utf-8")
        git(repo, "add", ".")
        git(repo, "commit", "-q", "-m", "base")
        saved_env = dict(os.environ)
        outputs = []
        try:
            os.environ.update(env)
            for answer in (FakeSpace(body=inventory_doc(C)), FakeSpace(status=401, body=b""),
                           FakeSpace(error=urllib.error.URLError(OSError("no route"))), FakeSpace(body=b"not json")):
                for extra in ([], ["--json"]):
                    if cache.exists():
                        cache.unlink()
                    C._open = answer
                    out, err = io.StringIO(), io.StringIO()
                    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                        code = C.main(["--root", str(repo), "--files", "app", *extra])
                    outputs.append((code, out.getvalue() + err.getvalue()))
        finally:
            os.environ.clear()
            os.environ.update(saved_env)
        text = "\n".join(o for _c, o in outputs)
        check("inventory: the staff token is never printed (fetched, refused, unreachable, malformed; text and JSON)",
              len(outputs) == 8 and SECRET not in text, [c for c, _o in outputs])
        check("inventory: the CLI finds the inventory's short form and says the inventory was checked",
              "client-branch zeta-corp-holdings" in outputs[0][1] and "client inventory checked" in outputs[0][1],
              outputs[0][1][-600:])
        check("inventory: the CLI says NOT CHECKED when the endpoint refuses or is unreachable, exit 0 (D6)",
              all(c == 0 and "NOT CHECKED" in o for c, o in outputs[2:6]), [o[-300:] for _c, o in outputs[2:6]])
        report = json.loads(outputs[1][1]) if outputs[1][1].strip().startswith("{") else {}
        check("inventory: --json carries client_inventory (state, source, read time, sources_failed), no names",
              report.get("client_inventory", {}).get("state") == "checked"
              and report["client_inventory"].get("source") == BASE + "/v0/space/clients"
              and "sources_failed" in report["client_inventory"] and CLIENT_NAME not in json.dumps(
                  report["client_inventory"]), report.get("client_inventory"))
    finally:
        C._open = real_open


def test_deprecated_registry_names(C) -> None:
    reg = C.parse_registry(registry_json(), ".earned-green/client-registry.json")
    res = C.check_texts([], C.attach_inventory(reg, C.Inventory(state=C.CHECKED, clients=[])))
    check("a registry that still lists client names gets a deprecation note on every run (its values still checked)",
          any("Deprecated" in s and "clients" in s for s in res.states) and reg.legacy_names == 6
          and any(i.text == CLIENT for i in reg.identifiers), res.states)
    clean = C.parse_registry(json.dumps({"enforcement": "warn", "allow": [], "exclude_paths": []}), "r.json")
    res = C.check_texts([], C.attach_inventory(clean, C.Inventory(state=C.CHECKED, clients=[
        {"name": CLIENT_NAME, "short_forms": [CLIENT_NAME.lower()]}])))
    check("a registry with only enforcement, allow and exclude_paths has no deprecation note",
          not any("Deprecated" in s for s in res.states), res.states)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-client-ids-"))
    sandbox(root)
    sys.path.insert(0, str(AWBP))
    import client_identifiers as C  # noqa: E402
    try:
        test_registry(C)
        test_detectors(C)
        test_scope_and_severity(C)
        try:
            test_rq001(C, root)
        except Exception as error:      # on the shipped code a counterexample can crash: a named failure, not a stop
            check("RQ-001 G3 counterexamples ran to the end", False, f"{type(error).__name__}: {error}")
        test_cli(C, root)
        test_inventory(C, root)
        test_deprecated_registry_names(C)
        test_shared_registry(root)
        test_pack()
        test_gate(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
