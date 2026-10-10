#!/usr/bin/env python3
"""The dependency name check (synthesis item G11): awbp/dependency_names.py, its CLI, and the pre-submit gate.

  * manifests: requirements*.txt (extras, markers, comments, continuations, -r, -e, URLs, other indexes),
    pyproject.toml (project, optional and group dependencies, Poetry tables, uv and Poetry indexes) and package.json
    (the four dependency sections, npm aliases, file:, git and GitHub sources) are read; only names the new
    manifest has and the old one lacks are added, PyPI names compared by PEP 503;
  * lookalikes: the edit distance, one edit for names of 5 to 7 characters, two for longer, none under 5, never a
    popular name itself;
  * the outcomes against a fake registry: missing blocks, a package first published under 7 days ago warns, an
    unanswered registry is "not checked" (a warning and never a pass), a private name, an npm scope with its own
    registry and a URL source are not looked up, a name missing from PyPI in a file naming another index warns;
    one lookup per name, a cap on lookups;
  * HttpRegistry reads PyPI and npm answers (served by a fake urlopen here) and turns 404 into missing and every
    other failure into an error;
  * the CLI in a scratch git repository: --diff, --staged, --working-tree and --pre-push; exit 1 on a missing
    package, 0 with NOT CHECKED offline, 2 when git fails or the fixture is unreadable; --json;
  * the gate: a missing package fails as dependency-not-in-registry; --no-reexecute without a fixture asks no
    registry and warns dependency-not-checked; a change with no manifest asks nothing.

No test touches the network: socket connections are refused in this process, and every CLI and gate run is given
--offline, EG_OFFLINE or a registry fixture. Sandboxed: every folder is a temp folder, HOME, USERPROFILE, TEMP,
TMP, APPDATA, LOCALAPPDATA and the anchor folder are private, the environment is an allowlist.

    python -B awbp/tests/test_dependency_names.py
"""
from __future__ import annotations

import datetime as dt
import io
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import urllib.error
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
GATE = AWBP / "pre_submit_gate.py"
CLI = AWBP / "dependency_names.py"
PASS: list[str] = []
FAIL: list[str] = []
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL")
NOW = dt.datetime(2026, 10, 5, 12, 0, tzinfo=dt.timezone.utc)
FAKE = {"pypi": {"requests": {"created": "2011-02-14T00:00:00Z"}, "fastapi": {"created": "2018-12-05T00:00:00Z"},
                 "httpx": {"created": "2019-01-01T00:00:00Z"}, "reqeusts": None, "brand-new-lib": {
                     "created": "2026-10-03T08:00:00Z"}, "pydantc": {"created": "2021-01-01T00:00:00Z"},
                 "flaky-lib": "error", "internal-tool": None},
        "npm": {"react": {"created": "2011-10-26T00:00:00Z"}, "lodahs": None, "zod": {"created": "2020-03-07T00:00:00Z"},
                "@acme/ui": None}}


def fake_for_subprocess() -> dict:
    """FAKE for the CLI and gate runs. They take no clock and judge age against the real time, so a fixed
    "created" date ages out of the 7 day cooldown (brand-new-lib stopped being new on 2026-10-10). Here the new
    package is dated 2 days before the wall clock of this run, so it is new on any day the test runs."""
    data = json.loads(json.dumps(FAKE))
    created = dt.datetime.now(dt.timezone.utc) - dt.timedelta(days=2)
    data["pypi"]["brand-new-lib"] = {"created": created.strftime("%Y-%m-%dT%H:%M:%SZ")}
    return data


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
                       "GIT_COMMITTER_EMAIL": "t@example.com", "EG_OFFLINE": "1"})
    tempfile.tempdir = private["TEMP"]


def no_network() -> None:
    """Refuse every socket connection in this process: a test that would reach a registry fails loudly."""
    def refuse(*_args, **_kwargs):
        raise OSError("network refused by test_dependency_names")
    socket.socket.connect = refuse          # type: ignore[method-assign]
    socket.create_connection = refuse       # type: ignore[assignment]


def by_name(result) -> dict:
    return {row["name"]: row for row in result.findings}


def test_parsers(D) -> None:
    deps, indexes = D.parse_requirements(
        "# comment\nrequests[socks]>=2.0 ; python_version >= '3.8'  # why\nFast_API==0.1\n-r other.txt\n"
        "--extra-index-url https://pkgs.internal.example/simple\n-e git+https://x.example/r.git#egg=mylib\n"
        "local @ file:///tmp/local\nhttpx \\\n  >=0.27\n./vendor/pkg\n")
    check("requirements: names with extras, markers and comments; PEP 503 keys",
          {"requests", "fast-api", "httpx"} <= set(deps) and deps["requests"].source == "registry", sorted(deps))
    check("requirements: -e, a URL source and a local path are not from the registry",
          deps["mylib"].source != "registry" and deps["local"].source != "registry"
          and all(d.source != "registry" for k, d in deps.items() if k.startswith(".") or "vendor" in d.name), deps)
    check("requirements: another package index is noted", indexes == ["https://pkgs.internal.example/simple"], indexes)
    py, py_indexes, problem = D.parse_pyproject(
        '[project]\nname = "x"\ndependencies = ["requests>=2", "mylib @ git+https://x.example/r", "meter"]\n'
        '[project.optional-dependencies]\ndev = ["pytest"]\n[dependency-groups]\nlint = ["ruff"]\n'
        '[tool.poetry.dependencies]\npython = "^3.11"\nboto3 = "*"\nprivate = {git = "https://x.example/p"}\n'
        '[tool.poetry.group.test.dependencies]\nhypothesis = "*"\n[[tool.uv.index]]\nurl = "https://idx.example/simple"\n'
        '[tool.uv.sources]\nmeter = { git = "https://x.example/meter.git", tag = "v1" }\n')
    check("pyproject: project, optional, groups and Poetry tables are read; python is not a package",
          not problem and {"requests", "mylib", "pytest", "ruff", "boto3", "private", "hypothesis", "meter"} == set(py),
          (problem, sorted(py)))
    check("pyproject: git and URL sources, and a [tool.uv.sources] git source, are not from the registry",
          py["mylib"].source != "registry" and py["private"].source != "registry" and py["meter"].source != "registry"
          and py["requests"].source == "registry")
    check("pyproject: a uv index is noted", py_indexes == ["https://idx.example/simple"], py_indexes)
    _, _, bad = D.parse_pyproject("[project\n")
    check("pyproject: invalid TOML is a problem", bad and "TOML" in bad[0], bad)
    npm, problem = D.parse_package_json(json.dumps({
        "dependencies": {"react": "^18", "alias": "npm:zod@^3", "loc": "file:../loc", "gh": "user/repo"},
        "devDependencies": {"@types/node": "^20"}, "peerDependencies": {"vue": "3"},
        "optionalDependencies": {"fsevents": "2"}, "scripts": {"x": "y"}}))
    check("package.json: the four sections, an npm alias read as its target",
          not problem and {"react", "zod", "loc", "gh", "@types/node", "vue", "fsevents"} == set(npm), sorted(npm))
    check("package.json: file: and GitHub shorthand are not from the registry",
          npm["loc"].source != "registry" and npm["gh"].source != "registry" and npm["zod"].source == "registry")
    added, _, problems, _unread = D.added_dependencies("requirements.txt", "requests==2.0\nFast-API\n",
                                              "requests==2.1\nfast_api\nhttpx\n")
    check("added: a version bump and a respelled name are not new; a new name is",
          [d.name for d in added] == ["httpx"] and not problems, [d.name for d in added])
    added, _, _, _ = D.added_dependencies("web/package.json", None, json.dumps({"dependencies": {"react": "18"}}))
    check("added: every package in a new manifest is added", [d.name for d in added] == ["react"])
    check("manifest_kind knows the three manifests and nothing else",
          [D.manifest_kind(p) for p in ("requirements-dev.txt", "a/pyproject.toml", "web/package.json",
                                        "package-lock.json", "setup.py")] == ["requirements", "pyproject", "npm", None, None])


def test_lookalikes(D) -> None:
    popular = D.load_popular()
    check("popular list: both registries, and the names this suite relies on are in it",
          {"requests", "pydantic", "tensorflow"} <= set(popular["pypi"]) and "lodash" in popular["npm"])
    check("edit distance: insert, delete, substitute and swap are one edit",
          [D.edit_distance(a, b) for a, b in (("requests", "requets"), ("requests", "requestss"),
                                              ("requests", "requezts"), ("requests", "reqeusts"))] == [1, 1, 1, 1])
    cases = [("pypi", "reqeusts", "requests"), ("pypi", "pydantc", "pydantic"), ("pypi", "tnsorflo", "tensorflow"),
             ("npm", "lodahs", "lodash"), ("pypi", "requests", None), ("pypi", "reqsts", None), ("npm", "reakt", "react"), ("npm", "reac", None),
             ("pypi", "PyYAML", None), ("pypi", "Py_YAML", "pyyaml"), ("pypi", "zzzzzzzzzz", None)]
    for eco, name, want in cases:
        got = D.lookalike_of(eco, name, popular)
        check(f"lookalike_of({eco}, {name}) is {want}", (got[0] if got else None) == want, got)
    import refresh_popular_packages as R
    pypi = R.pypi_names({"last_update": "2026-10-01 12:40:51", "rows": [
        {"download_count": 5, "project": "beta-lib"}, {"download_count": 9, "project": "alpha-lib"},
        {"download_count": 1, "project": "Alpha-Lib"}]})
    npm = R.npm_names("export const topDownload = [\n  'semver',\n  \"@scope/pkg\",\n  'debug'\n]\n")
    snap = R.build_snapshot(pypi, (npm, "1.2.3", "2026-06-08T00:00:00Z"), 2, "2026-10-05")
    out = Path(tempfile.mkdtemp()) / "popular.json"
    R.write_snapshot(snap, out)
    loaded = D.load_popular(out)
    check("refresh: names in download order, duplicates by case dropped, the size cut, source and dates recorded",
          loaded["pypi"] == ["alpha-lib", "beta-lib"] and loaded["npm"] == ["semver", "@scope/pkg"]
          and loaded["_meta"]["pypi"]["size"] == 2 and loaded["_meta"]["npm"]["package_version"] == "1.2.3"
          and loaded["_meta"]["npm"]["source_url"].endswith("npm-high-impact@1.2.3/lib/top-download.js")
          and loaded["_meta"]["pypi"]["retrieved"] == "2026-10-05", loaded)
    old_schema = Path(tempfile.mkdtemp()) / "old.json"
    old_schema.write_text(json.dumps({"schema_version": 1, "pypi": ["requests"], "npm": []}), encoding="utf-8")
    try:
        D.load_popular(old_schema)
        refused = False
    except D.CheckError:
        refused = True
    check("a hand list in the old schema is refused, not read as measured data", refused)


def test_outcomes(D) -> None:
    registry = D.FixtureRegistry(FAKE)
    settings = D.RepoSettings(private=[("pypi", "internal-*", "our own index")], npm_scopes={"@acme": "https://npm.acme"})
    changes = [("requirements.txt", "requests\n",
                "requests\nreqeusts\nbrand-new-lib\npydantc\nflaky-lib\ninternal-tool\nlib @ https://x.example/l.whl\n"),
               ("web/package.json", json.dumps({"dependencies": {"react": "18"}}),
                json.dumps({"dependencies": {"react": "18", "lodahs": "1", "zod": "3", "@acme/ui": "1"}}))]
    result = D.check_manifests(changes, registry=registry, settings=settings, now=NOW)
    rows = by_name(result)
    expect = {"reqeusts": ("missing", "block"), "brand-new-lib": ("new", "warn"), "pydantc": ("lookalike", "warn"),
              "flaky-lib": ("not checked", "warn"), "internal-tool": ("private", "info"),
              "lib": ("not from the registry", "info"), "lodahs": ("missing", "block"), "zod": ("ok", "info"),
              "@acme/ui": ("private", "info")}
    got = {name: (row["outcome"], row["severity"]) for name, row in rows.items()}
    check("outcomes: missing blocks, new and lookalike warn, not checked warns, private and URL sources are not looked "
          "up", got == expect, got)
    check("a missing name also says which popular package it resembles",
          "requests" in rows["reqeusts"]["why"] and rows["reqeusts"].get("also") == ["lookalike"], rows["reqeusts"])
    check("a new package names its first publication date and the cooldown",
          "2026-10-03" in rows["brand-new-lib"]["why"] and "7 day" in rows["brand-new-lib"]["why"])
    check("not checked is never a pass: the verdict is FAIL here and NOT CHECKED without the missing names",
          result.verdict == "FAIL")
    only_unchecked = D.check_manifests([("requirements.txt", "", "flaky-lib\nrequests\n")], registry=registry, now=NOW)
    check("verdict NOT CHECKED when a lookup failed and nothing is missing", only_unchecked.verdict == "NOT CHECKED")
    offline = D.check_manifests([("requirements.txt", "", "requests\n")], registry=D.OfflineRegistry(), now=NOW)
    check("offline: every package is not checked, a warning", offline.verdict == "NOT CHECKED"
          and offline.findings[0]["severity"] == "warn", offline.findings)
    clean = D.check_manifests([("requirements.txt", "", "requests\nfastapi\n")], registry=registry, now=NOW)
    check("a change adding only established packages passes", clean.verdict == "PASS" and not clean.warnings)
    indexed = D.check_manifests([("requirements.txt", "", "--index-url https://pkgs.internal.example/simple\nreqeusts\n")],
                                registry=registry, now=NOW)
    check("a name missing from PyPI in a file naming another index warns, never blocks",
          not indexed.blocking and indexed.findings[0]["outcome"] == "not on PyPI", indexed.findings)

    uv = D.check_manifests([("pyproject.toml", None,
                             '[project]\nname = "x"\ndependencies = ["internal-tool", "requests"]\n'
                             '[tool.uv.sources]\ninternal-tool = { git = "https://x.example/t.git" }\n'
                             'requests = { git = "https://x.example/r.git" }\n')], registry=registry, now=NOW)
    uv_rows = {r["name"]: (r["outcome"], r["severity"]) for r in uv.findings}
    check("a uv git source whose name nobody holds on PyPI warns (dependency confusion); a held name is a note",
          uv_rows == {"internal-tool": ("name free on PyPI", "warn"), "requests": ("not from the registry", "info")},
          uv_rows)

    class Counting:
        calls: list[str] = []

        def lookup(self, eco, name):
            self.calls.append(name)
            return D.Lookup("found", dt.datetime(2015, 1, 1, tzinfo=dt.timezone.utc))
    counter = Counting()
    D.check_manifests([("a/requirements.txt", "", "requests\n"), ("b/requirements.txt", "", "Requests\nhttpx\n")],
                      registry=counter, now=NOW)
    check("one registry lookup per package name in a run", counter.calls == ["requests", "httpx"], counter.calls)
    capped = D.check_manifests([("requirements.txt", "", "requests\nfastapi\nhttpx\n")], registry=registry, now=NOW,
                               max_lookups=1)
    check("past the lookup cap the rest are not checked", sum(r["outcome"] == "not checked" for r in capped.findings) == 2)
    broken = D.check_manifests([("package.json", "", "{broken")], registry=registry, now=NOW)
    check("an unreadable manifest is NOT CHECKED, not a pass with nothing found", broken.not_checked and not broken.findings and broken.verdict == "NOT CHECKED")


def test_rq001(D, root: Path) -> None:
    """GPT's RQ-001 counterexamples for G11 (G-001-03 to 06 and the PUBLIC_PYPI substring test), each in its exact
    form and in other formats: written red on the shipped code first, then fixed."""
    fx = D.FixtureRegistry({"pypi": {"uv-probe": "error", "uv-free": None, "uv-held": {"created": "2015-01-01T00:00:00Z"},
                                     "missing-probe": None, "requests": {"created": "2011-02-14T00:00:00Z"}},
                            "npm": {"missing-probe": None, "react": {"created": "2011-10-26T00:00:00Z"}}})
    uv_text = ('[project]\nname = "x"\ndependencies = ["uv-probe"]\n'
               '[tool.uv.sources]\nuv-probe = { git = "https://example.invalid/uv-probe.git" }\n')
    # G-001-04: a uv sourced name whose lookup failed is NOT CHECKED, never "not from the registry" and PASS.
    res = D.check_manifests([("pyproject.toml", None, uv_text)], registry=fx, now=NOW)
    row = by_name(res).get("uv-probe", {})
    check("G-001-04: a uv source lookup that errors is not checked, a warning, and the verdict is NOT CHECKED",
          row.get("outcome") == "not checked" and row.get("severity") == "warn" and res.verdict == "NOT CHECKED"
          and res.unchecked, (row, res.verdict))
    multi = ('[project]\nname = "x"\ndependencies = [\n  "uv-probe[cli] >= 1.0",\n]\n[tool.uv.sources]\n'
             'uv-probe = [\n  { path = "../uv-probe", marker = "sys_platform == \'win32\'" },\n'
             '  { git = "https://example.invalid/uv-probe.git" },\n]\n')
    res = D.check_manifests([("svc/pyproject.toml", None, multi)], registry=fx, now=NOW)
    check("G-001-04: the same with extras, a multiline table and a list of uv sources",
          by_name(res).get("uv-probe", {}).get("outcome") == "not checked" and res.verdict == "NOT CHECKED",
          res.findings)
    res = D.check_manifests([("pyproject.toml", None, uv_text.replace("uv-probe", "uv-held"))], registry=fx, now=NOW,
                            max_lookups=0)
    check("G-001-04: a uv sourced name past the lookup cap is not checked, never PASS",
          by_name(res).get("uv-held", {}).get("outcome") == "not checked" and res.verdict == "NOT CHECKED", res.findings)
    res = D.check_manifests([("pyproject.toml", None, uv_text.replace("uv-probe", "uv-free"))], registry=fx, now=NOW)
    held = D.check_manifests([("pyproject.toml", None, uv_text.replace("uv-probe", "uv-held"))], registry=fx, now=NOW)
    check("G-001-04: a free name still warns as name free on PyPI and a held one is a note with PASS",
          by_name(res)["uv-free"]["outcome"] == "name free on PyPI"
          and by_name(held)["uv-held"]["outcome"] == "not from the registry" and held.verdict == "PASS",
          (res.findings, held.findings))
    # G-001-05: a manifest that could not be read is NOT CHECKED, never PASS; wrong types never crash.
    for label, path, text in (
            ("package.json text {", "package.json", "{"),
            ("a malformed pyproject", "pyproject.toml", "[project\nname = 'x'\n"),
            ("optional-dependencies as a list", "pyproject.toml", '[project]\nname = "x"\noptional-dependencies = ["a"]\n'),
            ("dependency-groups as a list", "pyproject.toml", 'dependency-groups = ["a"]\n'),
            ("dependencies as one string", "pyproject.toml", '[project]\nname = "x"\ndependencies = "requests"\n'),
            ("a Poetry group as a list", "pyproject.toml", '[tool.poetry]\ngroup = ["a"]\n'),
            ("a Poetry dependency table as a list", "pyproject.toml", '[tool.poetry]\ndependencies = ["a"]\n'),
            ("uv sources as a list", "pyproject.toml", '[tool.uv]\nsources = ["a"]\n'),
            ("a package.json section as a list", "web/package.json", '{"dependencies": ["react"]}'),
            ("a package.json that is a list", "web/package.json", "[]")):
        try:
            res = D.check_manifests([(path, None, text)], registry=fx, now=NOW)
            got = (res.verdict, bool(res.not_checked))
        except Exception as error:          # a crash is a failure of the check, named here
            got = (f"crash {type(error).__name__}", False)
        check(f"G-001-05: {label} is NOT CHECKED with a named problem, never PASS or a crash",
              got == ("NOT CHECKED", True), got)
    # G-001-06: a dependency whose source changes into public registry resolution is looked up.
    for label, path, before, after in (
            ("a URL wheel becomes a pinned version", "requirements.txt",
             "missing-probe @ https://example.invalid/pkg.whl\n", "missing-probe==1.0\n"),
            ("an editable git install becomes a plain name", "requirements-dev.txt",
             "-e git+https://example.invalid/r.git#egg=missing_probe\n", "Missing_Probe>=1\n"),
            ("a uv git source is removed", "pyproject.toml",
             '[project]\nname = "x"\ndependencies = ["missing-probe"]\n[tool.uv.sources]\n'
             'missing-probe = { git = "https://example.invalid/m.git" }\n',
             '[project]\nname = "x"\ndependencies = ["missing-probe"]\n'),
            ("a Poetry git table becomes a version", "pyproject.toml",
             '[tool.poetry.dependencies]\nmissing-probe = { git = "https://example.invalid/m.git" }\n',
             '[tool.poetry.dependencies]\nmissing-probe = "^1.0"\n'),
            ("an npm file: source becomes a range", "web/package.json",
             '{"dependencies": {"missing-probe": "file:../missing-probe"}}', '{"dependencies": {"missing-probe": "^1.0.0"}}')):
        res = D.check_manifests([(path, before, after)], registry=fx, now=NOW)
        row = by_name(res).get("missing-probe") or by_name(res).get("Missing_Probe") or {}
        check(f"G-001-06: {label}: the move to the public registry is looked up and the missing package blocks",
              row.get("outcome") == "missing" and res.verdict == "FAIL", res.findings)
    bump = D.check_manifests([("requirements.txt", "requests==2.31\n", "requests==2.32\n")], registry=fx, now=NOW)
    check("G-001-06: a version bump of a name already on the registry is still not a new package", not bump.findings,
          bump.findings)
    # GPT's local path probe: a bare path or URL line names no package called "C" or "https".
    deps, _ = D.parse_requirements("./libs/\n../libs/\n/opt/libs/\nC:/libs/x.whl\nhttps://example.invalid/x.whl\n"
                                   "~/pkgs/y\n")
    check("requirements: bare paths and URLs are listed as not from the registry under their own text",
          len(deps) == 6 and all(d.source != "registry" for d in deps.values())
          and not ({"c", "https"} & set(deps)), sorted(deps))
    # PUBLIC_PYPI: hosts are compared exactly, never by substring.
    for url, other in (("https://pypi.org.evil.example/simple", True), ("https://evil.example/pypi.org/simple", True),
                       ("https://PyPI.org/simple/", False), ("https://pypi.org/simple", False),
                       ("https://files.pythonhosted.org/packages", False)):
        _, indexes = D.parse_requirements(f"--index-url {url}\nrequests\n")
        check(f"PUBLIC_PYPI: {url} is {'another index' if other else 'PyPI'}", bool(indexes) is other, indexes)
    toml_idx = D.parse_pyproject('[[tool.uv.index]]\nurl = "https://pypi.org.mirror.example/simple"\n')[1]
    check("PUBLIC_PYPI: a uv index on a host that merely contains pypi.org is another index", bool(toml_idx), toml_idx)
    settings = D.load_settings(root, {".npmrc": "@acme:registry=https://registry.npmjs.org.evil.example/\n"
                                                "@pub:registry=https://registry.npmjs.org/\n"})
    check("PUBLIC_PYPI: an npm scope registry is compared by host, not substring",
          "@acme" in settings.npm_scopes and "@pub" not in settings.npm_scopes, settings.npm_scopes)
    # G-001-03: lookalikes come from a dated measured snapshot plus the repository's own names.
    popular = D.load_popular()
    check("G-001-03: xgboosf is a lookalike of xgboost (absent from the old hand list)",
          (D.lookalike_of("pypi", "xgboosf", popular) or ("",))[0] == "xgboost", D.lookalike_of("pypi", "xgboosf", popular))
    meta = popular.get("_meta", {})
    check("G-001-03: the snapshot records each source URL, retrieval date and size",
          all(meta.get(eco, {}).get("source_url", "").startswith("https://") and meta.get(eco, {}).get("retrieved")
              and meta.get(eco, {}).get("size") == len(popular[eco]) and len(popular[eco]) >= 1000
              for eco in ("pypi", "npm")), meta)
    own = D.check_manifests([("requirements.txt", "hermes-ai-meter @ git+https://example.invalid/m.git\nrequests\n",
                              "hermes-ai-meter @ git+https://example.invalid/m.git\nrequests\nhermes-ai-meterr\n")],
                            registry=D.FixtureRegistry({"pypi": {"hermes-ai-meterr": {"created": "2015-01-01T00:00:00Z"}}}),
                            now=NOW)
    row = by_name(own).get("hermes-ai-meterr", {})
    check("G-001-03: a near spelling of a name the repository already uses is a lookalike",
          row.get("outcome") == "lookalike" and "hermes-ai-meter" in row.get("why", ""), row)
    stale = D.check_manifests([("requirements.txt", "", "requests\n")], registry=fx,
                              now=NOW + dt.timedelta(days=4000))
    check("G-001-03: a stale snapshot is reported, not silently trusted",
          any("snapshot" in p and "old" in p for p in stale.problems), stale.problems)


class _Response(io.BytesIO):
    def __init__(self, body: bytes, status: int = 200):
        super().__init__(body)
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def test_http_registry(D) -> None:
    answers = {
        "https://pypi.org/pypi/requests/json": _Response(json.dumps({"releases": {
            "0.2": [{"upload_time_iso_8601": "2011-02-14T08:49:42.641660Z"}],
            "2.0": [{"upload_time_iso_8601": "2013-09-24T00:00:00Z"}], "9": []}}).encode()),
        "https://registry.npmjs.org/@types%2Fnode": _Response(json.dumps({"time": {"created": "2016-05-17T18:26:38Z"},
                                                                          "versions": {"1": {}}}).encode()),
        "https://registry.npmjs.org/gone": _Response(json.dumps({"time": {"unpublished": {"time": "x"}}}).encode()),
    }
    seen: list[str] = []

    def fake_urlopen(request, timeout=None):
        url = request.full_url
        seen.append(f"{url} timeout={timeout}")
        if url in answers:
            return answers[url]
        if "timeout" in url:
            raise TimeoutError("timed out")
        if "server" in url:
            raise urllib.error.HTTPError(url, 503, "down", {}, None)
        raise urllib.error.HTTPError(url, 404, "not found", {}, None)

    original = D.urllib.request.urlopen
    D.urllib.request.urlopen = fake_urlopen
    try:
        http = D.HttpRegistry(timeout=3)
        got = http.lookup("pypi", "requests")
        check("HttpRegistry: PyPI found, first publication is the earliest upload",
              got.status == "found" and got.created == dt.datetime(2011, 2, 14, 8, 49, 42, 641660, tzinfo=dt.timezone.utc),
              got)
        got = http.lookup("npm", "@types/node")
        check("HttpRegistry: a scoped npm name is quoted and its created time read",
              got.status == "found" and got.created and got.created.year == 2016, got)
        check("HttpRegistry: 404 is missing", http.lookup("pypi", "nope").status == "missing")
        check("HttpRegistry: an unpublished npm package is missing", http.lookup("npm", "gone").status == "missing")
        check("HttpRegistry: a timeout is an error, not a pass", http.lookup("pypi", "timeout").status == "error")
        check("HttpRegistry: a 503 is an error, not missing", http.lookup("npm", "server").status == "error")
        check("HttpRegistry: every call carries the timeout", all(s.endswith("timeout=3") for s in seen), seen)
    finally:
        D.urllib.request.urlopen = original
    check("default_registry: EG_OFFLINE gives the offline registry", isinstance(D.default_registry(), D.OfflineRegistry))


def test_pack() -> None:
    import prepare_context
    check("the task pack carries dependency_names.py and popular-packages.json for the gate",
          "dependency_names.py" in prepare_context.PACK_MODULES and "popular-packages.json" in prepare_context.PACK_DATA,
          (prepare_context.PACK_MODULES, prepare_context.PACK_DATA))


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, encoding="utf-8")
    if done.returncode != 0:
        raise RuntimeError(f"git {args}: {done.stderr}")
    return done.stdout.strip()


def cli(repo: Path, *args: str, stdin: str | None = None) -> tuple[int, str]:
    done = subprocess.run([sys.executable, "-B", str(CLI), "--root", str(repo), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", input=stdin, timeout=120)
    return done.returncode, done.stdout + done.stderr


def test_cli(root: Path) -> None:
    fixture = root / "registry.json"
    fixture.write_text(json.dumps(fake_for_subprocess()), encoding="utf-8")
    repo = root / "cli-repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "requirements.txt").write_text("requests==2.32.3\n", encoding="utf-8")
    (repo / "app.py").write_text("import requests\n", encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "requirements.txt").write_text("requests==2.32.4\nreqeusts==1.0\n", encoding="utf-8")
    (repo / "web").mkdir()
    (repo / "web" / "package.json").write_text(json.dumps({"dependencies": {"zod": "^3"}}), encoding="utf-8")
    git(repo, "add", ".")
    git(repo, "commit", "-q", "-m", "deps")
    code, out = cli(repo, "--diff", base, "--registry-fixture", str(fixture))
    check("CLI --diff: a missing package exits 1 and names file, line, package and why", code == 1
          and "BLOCK requirements.txt:2: pypi package reqeusts: missing" in out and "Installing it would fail" in out
          and "web/package.json" in out and ": FAIL" in out, out)
    code, out = cli(repo, "--diff", base, "--offline")
    check("CLI --offline: exit 0 with NOT CHECKED, never PASS", code == 0 and "NOT CHECKED" in out
          and out.strip().endswith("NOT CHECKED"), out)
    code, out = cli(repo, "--diff", base, "--registry-fixture", str(fixture), "--json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    check("CLI --json: verdict, findings and the cooldown", report.get("verdict") == "FAIL"
          and report.get("cooldown_days") == 7 and {r["name"] for r in report.get("findings", [])} == {"reqeusts", "zod"},
          out[-400:])
    (repo / "requirements.txt").write_text("requests==2.32.4\nreqeusts==1.0\nbrand-new-lib\n", encoding="utf-8")
    git(repo, "add", "requirements.txt")
    code, out = cli(repo, "--staged", "--registry-fixture", str(fixture))
    check("CLI --staged: only what is staged against HEAD", code == 0 and "brand-new-lib" in out and "reqeusts" not in out,
          out)
    git(repo, "commit", "-q", "-m", "staged")
    (repo / "requirements.txt").write_text("requests==2.32.4\nreqeusts==1.0\nbrand-new-lib\nlodahs\n", encoding="utf-8")
    code, out = cli(repo, "--working-tree", "--registry-fixture", str(fixture))
    check("CLI --working-tree: the uncommitted manifest against HEAD", "lodahs" in out and "brand-new-lib" not in out, out)
    head = git(repo, "rev-parse", "HEAD")
    code, out = cli(repo, "--pre-push", "--registry-fixture", str(fixture),
                    stdin=f"refs/heads/main {head} refs/heads/main {base}\n")
    check("CLI --pre-push: the refs on stdin", code == 1 and "reqeusts" in out and "brand-new-lib" in out, out)
    code, out = cli(repo, "--diff", "no-such-ref", "--offline")
    check("CLI: git failing exits 2 and says the check could not run", code == 2 and "could not run" in out, out)
    code, out = cli(repo, "--diff", base, "--registry-fixture", str(root / "missing.json"))
    check("CLI: an unreadable fixture exits 2", code == 2, out)
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "dependency-names.json").write_text(json.dumps(
        {"private": [{"name": "reqeusts", "reason": "our own index"}, {"name": "x"}]}), encoding="utf-8")
    code, out = cli(repo, "--diff", base, "--registry-fixture", str(fixture))
    check("CLI: a private name with a reason is not looked up; one without a reason is a warning",
          code == 0 and "private by .earned-green/dependency-names.json: our own index" in out and "gives no reason" in out,
          out)
    # RQ-001 G-001-04 and G-001-05 through the CLI: a failed uv lookup and an unreadable manifest are NOT CHECKED.
    rq = root / "rq-repo"
    rq.mkdir()
    git(rq, "init", "-q", "-b", "main")
    (rq / "README.md").write_text("x\n", encoding="utf-8")
    git(rq, "add", ".")
    git(rq, "commit", "-q", "-m", "base")
    rq_base = git(rq, "rev-parse", "HEAD")
    (rq / "pyproject.toml").write_text('[project]\nname = "x"\ndependencies = ["uv-probe"]\n[tool.uv.sources]\n'
                                       'uv-probe = { git = "https://example.invalid/uv-probe.git" }\n', encoding="utf-8")
    (rq / "web").mkdir()
    (rq / "web" / "package.json").write_text("{", encoding="utf-8")
    git(rq, "add", ".")
    git(rq, "commit", "-q", "-m", "deps")
    rq_fixture = root / "rq-registry.json"
    rq_fixture.write_text(json.dumps({"pypi": {"uv-probe": "error"}}), encoding="utf-8")
    code, out = cli(rq, "--diff", rq_base, "--registry-fixture", str(rq_fixture))
    check("CLI G-001-04/05: a failed uv lookup and an unreadable package.json end NOT CHECKED, exit 0, never PASS",
          code == 0 and out.strip().endswith("NOT CHECKED") and "uv-probe: not checked" in out
          and "web/package.json" in out, out)
    code, out = cli(rq, "--diff", rq_base, "--registry-fixture", str(rq_fixture), "--json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    check("CLI G-001-05 --json: the verdict is NOT CHECKED and the unreadable manifest is listed",
          report.get("verdict") == "NOT CHECKED" and "web/package.json" in json.dumps(report.get("not_checked", [])),
          out[-500:])


LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "add a client.", "source_line": 1, "status": "pending",
                            "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
EVIDENCE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
            "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
            "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a test fixture"}]}


def workspace(root: Path, name: str) -> Path:
    ws = root / name
    (ws / "tests").mkdir(parents=True)
    (ws / "app.py").write_text("import requests\n", encoding="utf-8")
    (ws / "requirements.txt").write_text("requests==2.32.3\n", encoding="utf-8")
    agentic = ws / ".agentic"
    agentic.mkdir()
    (agentic / "objective-ledger.json").write_text(json.dumps(LEDGER), encoding="utf-8")
    (agentic / "evidence.json").write_text(json.dumps(EVIDENCE), encoding="utf-8")
    shutil.copytree(ws, agentic / "baseline-workspace", ignore=shutil.ignore_patterns(".agentic"))
    (agentic / "baseline-record.json").write_text(json.dumps(
        {"schema_version": 1, "snapshot": "complete", "path": "baseline-workspace", "inventory": {}}), encoding="utf-8")
    return ws


def gate(ws: Path, root: Path, env: dict | None = None) -> dict:
    out = root / f"{ws.name}-result.json"
    subprocess.run([sys.executable, "-B", str(GATE), "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
                    "--evidence", str(ws / ".agentic" / "evidence.json"), "--workspace", str(ws), "--no-reexecute",
                    "--output", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace",
                   timeout=300, cwd=root, env={**os.environ, **(env or {})})
    try:
        return json.loads(out.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def test_gate(root: Path) -> None:
    fixture = root / "gate-registry.json"
    fixture.write_text(json.dumps(fake_for_subprocess()), encoding="utf-8")
    ws = workspace(root, "gate-missing")
    (ws / "requirements.txt").write_text("requests==2.32.3\nreqeusts==1.0\nbrand-new-lib\n", encoding="utf-8")
    result = gate(ws, root, {"EG_DEPENDENCY_REGISTRY_FIXTURE": str(fixture)})
    failures = [f for f in result.get("failures", []) if f["id"] == "dependency-not-in-registry"]
    warns = {w["id"]: w["reason"] for w in result.get("warnings", [])}
    check("gate: a missing package fails as dependency-not-in-registry, naming file, line and package",
          len(failures) == 1 and "requirements.txt line 2: pypi package reqeusts" in failures[0]["reason"], failures)
    check("gate: a brand new package is a dependency-name-warning",
          "brand-new-lib" in warns.get("dependency-name-warning", ""), warns)
    check("gate: the dependency_names section lists every added package",
          {r["name"] for r in result.get("dependency_names", {}).get("findings", [])} == {"reqeusts", "brand-new-lib"},
          result.get("dependency_names"))
    ws = workspace(root, "gate-offline")
    (ws / "requirements.txt").write_text("requests==2.32.3\nreqeusts==1.0\n", encoding="utf-8")
    result = gate(ws, root)
    ids = [f["id"] for f in result.get("failures", [])]
    warns = [w["id"] for w in result.get("warnings", [])]
    check("gate --no-reexecute without a fixture asks no registry: dependency-not-checked, never a failure",
          "dependency-not-in-registry" not in ids and "dependency-not-checked" in warns
          and result.get("dependency_names", {}).get("status") == "not all checked", (ids, warns))
    ws = workspace(root, "gate-no-manifest")
    (ws / "app.py").write_text("import requests\nprint(1)\n", encoding="utf-8")
    result = gate(ws, root, {"EG_DEPENDENCY_REGISTRY_FIXTURE": str(fixture)})
    check("gate: a change with no manifest asks no registry", result.get("dependency_names", {}).get("status")
          == "no manifest changed", result.get("dependency_names"))
    # RQ-001 G-001-04 and G-001-05 through the gate.
    rq_fixture = root / "gate-rq-registry.json"
    rq_fixture.write_text(json.dumps({"pypi": {"requests": {"created": "2011-02-14T00:00:00Z"}, "uv-probe": "error"}}),
                          encoding="utf-8")
    ws = workspace(root, "gate-rq")
    (ws / "pyproject.toml").write_text('[project]\nname = "x"\ndependencies = ["uv-probe"]\n[tool.uv.sources]\n'
                                       'uv-probe = { git = "https://example.invalid/uv-probe.git" }\n', encoding="utf-8")
    (ws / "package.json").write_text('{"dependencies": ', encoding="utf-8")
    result = gate(ws, root, {"EG_DEPENDENCY_REGISTRY_FIXTURE": str(rq_fixture)})
    warns = {w["id"]: w["reason"] for w in result.get("warnings", [])}
    section = result.get("dependency_names", {})
    check("gate G-001-04/05: the failed uv lookup and the unreadable manifest are dependency-not-checked, not checked",
          "uv-probe" in warns.get("dependency-not-checked", "") and "package.json" in warns.get("dependency-not-checked", "")
          and section.get("verdict") == "NOT CHECKED" and section.get("status") == "not all checked", (warns, section))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    root = Path(tempfile.mkdtemp(prefix="awbp-dep-names-"))
    sandbox(root)
    no_network()
    sys.path.insert(0, str(AWBP))
    import dependency_names as D  # noqa: E402
    try:
        test_parsers(D)
        test_lookalikes(D)
        test_outcomes(D)
        try:
            test_rq001(D, root)
        except Exception as error:      # on the shipped code a counterexample can crash: a named failure, not a stop
            check("RQ-001 G11 counterexamples ran to the end", False, f"{type(error).__name__}: {error}")
        test_http_registry(D)
        test_pack()
        test_cli(root)
        test_gate(root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
