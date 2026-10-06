#!/usr/bin/env python3
"""Rerun GPT's RQ-001 G3, G11 and wiring probes (reviews/gpt/findings/RQ-001.md; GPT's drivers probes.py, extra.py,
integration.py and final_probes.py in %TEMP%/eg-gpt-rq001-20261005) against the current awbp/ checkout.

Read only on every repository: the fixtures are built in a temp folder, GPT's ordinary samples are re-read from his
clones in his temp folder (only the commits he already admitted), and no file under any repository is written. No
paid call; G11 runs against a registry fixture except where GPT's own sample asked the live free registries (then
--timeout 3, as he did). Prints one JSON report with counts and kinds, never client names.

    python -B rq001-probe-rerun.py [--gpt-dir DIR] [--out FILE]
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
EG = Path(__file__).resolve().parents[4]
AWBP = EG / "awbp"
sys.path.insert(0, str(AWBP))
import client_identifiers as C  # noqa: E402
import dependency_names as D  # noqa: E402

VARIANTS = {
    "named": 'if tenant == "fictional-lumen":\n    pass\n',
    "different_name": 'if insured_party == "fictional-lumen":\n    pass\n',
    "multiline": 'if tenant == (\n    "fictional-lumen"\n):\n    pass\n',
    "mapping": 'rate = {"fictional-lumen": 0}.get(tenant, 4)\n',
    "switch": 'switch (tenant) { case "fictional-lumen": return 0; }\n',
    "listed": 'name = "Lumen Harbor Insurance"\n',
    "literal_allow": 'name = "Lumen Harbor Insurance eg-allow-client: displayed label"\n',
    "uuid": 'identity = "a34bc92e-7651-42ef-8342-50a493761ec7"\n',
    "config_code": 'if tenant == "fictional-lumen":\n    pass\n',
}


def git(root: Path, *args: str) -> str:
    done = subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    return done.stdout.strip()


def cli(module: str, root: Path, *args: str) -> tuple[int, dict]:
    done = subprocess.run([sys.executable, "-B", str(AWBP / module), "--root", str(root), *args, "--json"],
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=600)
    try:
        return done.returncode, json.loads(done.stdout)
    except ValueError:
        return done.returncode, {"error": (done.stdout + done.stderr)[-300:]}


def fixture_repo(area: Path, clients: list) -> tuple[Path, str]:
    repo = area / f"fixture-{len(clients)}"
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / ".earned-green").mkdir()
    (repo / ".earned-green" / "client-registry.json").write_text(json.dumps(
        {"clients": clients, "enforcement": "block", "source": "fictional", "exported": dt.date.today().isoformat()}),
        encoding="utf-8")
    (repo / "requirements.txt").write_text("requests==2.32.3\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "fixture baseline")
    base = git(repo, "rev-parse", "HEAD")
    for name, code in VARIANTS.items():
        rel = "settings/policy.py" if name == "config_code" else f"probe/{name}{'.js' if name == 'switch' else '.py'}"
        (repo / rel).parent.mkdir(parents=True, exist_ok=True)
        (repo / rel).write_text(code, encoding="utf-8")
    (repo / "requirements.txt").write_text("requests==2.32.3\nfictional-nonexistent-package\npydantc\nfresh-probe\n",
                                           encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "fictional planted change")
    return repo, base


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--gpt-dir", default=str(Path(tempfile.gettempdir()) / "eg-gpt-rq001-20261005"))
    parser.add_argument("--out")
    args = parser.parse_args()
    gpt = Path(args.gpt_dir)
    out: dict = {}
    area = Path(tempfile.mkdtemp(prefix="rq001-rerun-"))
    try:
        rows = lambda d, keys: [{k: r.get(k) for k in keys} for r in d]   # noqa: E731
        for label, clients in (("gpt_registry_name_only", ["Lumen Harbor Insurance"]),
                               ("name_and_slug_listed", [{"name": "Lumen Harbor Insurance", "slug": "fictional-lumen"}])):
            repo, base = fixture_repo(area / label, clients)
            code, g3 = cli("client_identifiers.py", repo, "--diff", base)
            out[f"g3_diff_{label}"] = {"exit": code, "files": g3.get("files_checked"), "not_read": g3.get("not_read"),
                                       "blocks": rows(g3.get("blocking", []), ["path", "line", "kind"]),
                                       "warnings": rows(g3.get("warnings", []), ["path", "line", "kind"]),
                                       "allowed": rows(g3.get("allowed", []), ["path", "line", "kind"])}
        fixture = area / "registry-fixture.json"
        fixture.write_text(json.dumps({"pypi": {"requests": {"created": "2011-01-01T00:00:00Z"},
                                                "fictional-nonexistent-package": None,
                                                "pydantc": {"created": "2020-01-01T00:00:00Z"},
                                                "fresh-probe": {"created": dt.datetime.now(dt.timezone.utc).isoformat()}}}),
                           encoding="utf-8")
        code, g11 = cli("dependency_names.py", repo, "--diff", base, "--registry-fixture", str(fixture))
        out["g11_diff"] = {"exit": code, "verdict": g11.get("verdict"),
                           "findings": rows(g11.get("findings", []), ["name", "outcome", "severity"])}
        fake = D.FixtureRegistry({"pypi": {"missing-probe": None, "uv-probe": "error"}, "npm": {"missing-probe": None}})
        edges = [("package.json", None, "{"), ("pyproject.toml", None, "[project\ndependencies=[]"),
                 ("pyproject.toml", None, '[project]\ndependencies=["uv-probe"]\n[tool.uv.sources]\n'
                                          'uv-probe={git="https://example.invalid/lib"}'),
                 ("requirements.txt", "missing-probe @ https://example.invalid/pkg.whl\n", "missing-probe==1.0\n")]
        out["g11_edges"] = []
        for change in edges:
            res = D.check_manifests([change], registry=fake)
            out["g11_edges"].append({"path": change[0], "input": change[2], "verdict": res.verdict,
                                     "not_checked": len(res.not_checked),
                                     "findings": rows(res.findings, ["outcome", "severity"])})
        out["local_paths"] = [{"value": spec, "parsed": [(x.name, x.source) for x in
                                                         D.parse_requirements(spec)[0].values()]}
                              for spec in ("./libs/", "../libs/", "/opt/libs/", "C:/libs/")]
        out["g3_config"] = []
        for broken in ({"allow": 1}, {"allow": {"path": "*.py"}}, {"clients": 42}, []):
            try:
                reg = C.parse_registry(json.dumps(broken), "r.json")
                out["g3_config"].append({"input": broken, "problems": len(reg.problems)})
            except Exception as error:          # an exception is the defect GPT reported
                out["g3_config"].append({"input": broken, "exception": type(error).__name__})
        listed = C.parse_registry(json.dumps({"clients": [{"slug": "fictional-lumen"}]}), "r.json")
        out["ordinary_snippets"] = []
        for label, text in (("transport", 'if client == "httpx":\n    pass\n'),
                            ("account_type", 'if account == "checking":\n    pass\n'),
                            ("workspace_protocol", 'if workspace == "local":\n    pass\n')):
            for reg_label, reg in (("empty registry", C.Registry()), ("one listed client", listed)):
                res = C.check_texts([("app/backend.py", text)], reg)
                out["ordinary_snippets"].append({"label": label, "registry": reg_label, "warnings": len(res.warnings),
                                                 "blocks": len(res.blocking)})
        out["more_client_cases"] = []
        for label, text in (("number", "if tenant_id == 42:\n    pass\n"),
                            ("camel_suffix", 'if organisationIdentifier == "fictional-lumen":\n    pass\n')):
            for reg_label, reg in (("empty registry", C.Registry()), ("slug listed", listed)):
                res = C.check_texts([("app/policy.py", text)], reg)
                out["more_client_cases"].append({"case": label, "registry": reg_label, "warnings":
                                                 [r["kind"] for r in res.warnings]})
        res = C.check_texts([("app/schema.py", 'schema_id = "00000000-0000-4000-8000-000000000004"\n')], C.Registry())
        out["valid_sparse_uuid"] = {"warnings": [r["kind"] for r in res.warnings], "blocks": len(res.blocking)}
        out["unlisted_popular_lookalike"] = D.lookalike_of("pypi", "xgboosf", D.load_popular())
        # The CI scripts with Git Bash: an older pinned release (.eg/awbp present, modules absent) and a caller with
        # no Earned Green inputs at all.
        bash = shutil.which("bash") or r"C:\Program Files\Git\bin\bash.exe"
        try:
            import yaml
            flow = yaml.safe_load((AWBP / "templates/ci/eg-required.yml").read_text(encoding="utf-8"))
            steps = flow["jobs"]["eg-required"]["steps"]
            ci = area / "ci-probe"
            (ci / ".eg" / "awbp").mkdir(parents=True)
            env = {**os.environ, "EG_REPO": "Hermes-Intelligence/EarnedGreen", "EG_BASE": "a" * 40, "EG_CLIENT_MODE": "",
                   "GITHUB_OUTPUT": str(ci / "output"), "CMD": "true"}
            out["ci"] = []
            for case, extra in (("old_earned_green_pin", {}), ("old_pin_block_mode", {"EG_CLIENT_MODE": "block"}),
                                ("no_inputs_no_eg", {"EG_REPO": ""})):
                if case == "no_inputs_no_eg":
                    shutil.rmtree(ci / ".eg")
                for sid in ("clientids", "depnames"):
                    step = next(s for s in steps if s.get("id") == sid)
                    done = subprocess.run([bash, "-c", step["run"]], cwd=ci, env={**env, **extra}, capture_output=True,
                                          text=True)
                    out["ci"].append({"case": case, "step": sid, "exit": done.returncode,
                                      "error": "::error::" in done.stdout, "warning": "::warning::" in done.stdout,
                                      "notice": "::notice::" in done.stdout})
        except ImportError:
            out["ci"] = "PyYAML missing: not run"
        # GPT's ordinary samples, re-read from his clones (only the commits he admitted).
        probe_results = gpt / "probe-results.json"
        out["ordinary"] = []
        if probe_results.is_file():
            for row in json.loads(probe_results.read_text(encoding="utf-8")).get("ordinary", []):
                root = gpt / row["repo"]
                if not (root / ".git").exists():
                    continue
                e3, g3 = cli("client_identifiers.py", root, "--diff", row["base"], "--head", row["commit"])
                e11, g11 = cli("dependency_names.py", root, "--diff", row["base"], "--head", row["commit"],
                               "--timeout", "3")
                out["ordinary"].append({"repo": row["repo"], "commit": row["commit"][:12],
                                        "g3_before": {"warnings": len(row["g3"]["warnings"]), "blocks": row["g3"]["blocks"]},
                                        "g3_after": {"exit": e3, "warnings": [r["kind"] for r in g3.get("warnings", [])],
                                                     "blocks": len(g3.get("blocking", [])),
                                                     "not_read": g3.get("not_read"), "files": g3.get("files_checked")},
                                        "g11_before": [f["outcome"] for f in row["g11"]["findings"]],
                                        "g11_after": {"exit": e11, "verdict": g11.get("verdict"),
                                                      "outcomes": [f["outcome"] for f in g11.get("findings", [])]}})
    finally:
        shutil.rmtree(area, ignore_errors=True)
    text = json.dumps(out, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
