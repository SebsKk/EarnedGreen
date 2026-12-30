#!/usr/bin/env python3
"""The pre-submit gate fails on a secret in the change or in the run's records, and never shows it.

Cards rule-never-expose-secrets and lesson-run-artifacts-can-leak-credentials (check sketch in
workstreams/2026-09-27-agent-knowledge-layer/artifacts/retrieval-095/gate-classification.json):

  * every file the change adds or modifies against the baseline snapshot, and the run's records in
    .agentic, are scanned with pre_submit_gate.SECRET_PATTERNS and SECRET_FILE_NAMES; a match is a
    secret-in-change failure naming path, line, pattern and a masked fingerprint;
  * the pre-change copies in .agentic (baseline-workspace) are not the change and are not scanned;
  * .agentic/secret-allowlist.json allows a known fake by path and fingerprint, and an entry with no
    reason (or a malformed file) is a secret-allowlist failure that allows nothing;
  * with no baseline snapshot the records are still scanned and secret-scan-unmeasured says why the
    change was not;
  * the secret value never appears in the gate's stdout, stderr or result file.

Sandboxed: every folder is a temp folder this suite creates, HOME, USERPROFILE, TEMP, TMP, APPDATA,
LOCALAPPDATA and the anchor folder are private, the environment is an allowlist, nothing touches the
network, and awbp/ is byte-identical before and after (files another agent edits concurrently are
left out of that comparison, see CONCURRENT_EDITS). Fake keys are assembled at run time so this file
holds no secret shaped literal.

    python -B awbp/tests/test_gate_secret_scan.py
"""
from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
GATE = AWBP / "pre_submit_gate.py"
PASS: list[str] = []
FAIL: list[str] = []
# awbp files another agent may edit while this suite runs; the byte-identical check leaves them out.
CONCURRENT_EDITS = re.compile(r"^(knowledge\.py|mcp_server\.py|tests/test_catalogue\.py|tests/test_knowledge\w*\.py"
                              r"|tests/test_mcp\w*\.py)$")
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL")


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:600] if detail != '' and not condition else ''}")


def repo_snapshot() -> dict[str, str]:
    rows = {}
    for path in sorted(AWBP.rglob("*")):
        rel = path.relative_to(AWBP).as_posix()
        if path.is_file() and "__pycache__" not in path.parts and not CONCURRENT_EDITS.match(rel):
            rows[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return rows


def sandbox(root: Path) -> None:
    """Private folders and an allowlisted environment for this process and every child."""
    private = {}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        private[name] = str(folder)
    kept = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(private)
    os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
    os.environ["PYTHONIOENCODING"] = "utf-8"
    tempfile.tempdir = private["TEMP"]


def fakes() -> dict[str, tuple[str, str]]:
    """{pattern name: (the line to write, the secret value inside it)}, assembled so no literal matches."""
    ant = "sk-" + "ant-" + "api03-" + "Q7wE" * 8
    proj = "sk-" + "proj-" + "Zx9_" * 8
    classic = "sk-" + "A1b2C3d4" * 6
    aws = "AK" + "IA" + "QWERTYUIOP234567"
    ghp = "gh" + "p_" + "a1B2" * 10
    pat = "github" + "_pat_" + "11ABCDEFG" * 4
    slack = "xo" + "xb-" + "1234567890-abcdefghijKL"
    token = "z9Y8" * 6
    pem = ("-----BEGIN " + "RSA PRIVATE KEY-----\n" + "MIIBOgIBAAJBAKj34GkxFhD90vcNLYLInFEX6Ppy1tPf9Cnzj4p4WGeKLs1Pt8Qu\n"
           + "-----END " + "RSA PRIVATE KEY-----")
    return {
        "anthropic-api-key": (f"KEY = '{ant}'", ant),
        "openai-project-key": (f"KEY = '{proj}'", proj),
        "openai-api-key": (f"KEY = '{classic}'", classic),
        "aws-access-key-id": (f"aws_access_key_id = {aws}", aws),
        "github-token": (f"token: {ghp}", ghp),
        "github-fine-grained-token": (f"token: {pat}", pat),
        "slack-token": (f"SLACK = \"{slack}\"", slack),
        "json-oauth-token": ('{"' + 'accessToken": "' + token + '"}', token),
        "private-key-block": (pem, pem),
    }


LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "add discount(x).", "source_line": 1, "status": "pending",
                            "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
EVIDENCE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
            "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
            "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a test fixture"}]}


def workspace(root: Path, name: str, baseline: bool = True) -> Path:
    ws = root / name
    (ws / "tests").mkdir(parents=True)
    (ws / "pricing.py").write_text("def name():\n    return 'p'\n", encoding="utf-8")
    (ws / "tests" / "test_base.py").write_text("import unittest\n", encoding="utf-8")
    agentic = ws / ".agentic"
    agentic.mkdir()
    (agentic / "objective-ledger.json").write_text(json.dumps(LEDGER), encoding="utf-8")
    (agentic / "evidence.json").write_text(json.dumps(EVIDENCE), encoding="utf-8")
    if baseline:
        shutil.copytree(ws, agentic / "baseline-workspace", ignore=shutil.ignore_patterns(".agentic"))
        (agentic / "baseline-record.json").write_text(json.dumps(
            {"schema_version": 1, "snapshot": "complete", "path": "baseline-workspace", "inventory": {}}),
            encoding="utf-8")
    return ws


def gate(ws: Path, root: Path) -> tuple[dict, str]:
    """The gate from the checkout, as a separate process: (result, stdout + stderr + result file)."""
    out = root / f"{ws.name}-result.json"
    completed = subprocess.run(
        [sys.executable, "-B", str(GATE), "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
         "--evidence", str(ws / ".agentic" / "evidence.json"), "--workspace", str(ws), "--no-reexecute",
         "--output", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        cwd=root)
    file_text = out.read_text(encoding="utf-8") if out.is_file() else ""
    try:
        result = json.loads(completed.stdout)
    except ValueError:
        result = {"unparsed": completed.stdout[-400:] + completed.stderr[-400:]}
    return result, completed.stdout + "\n" + completed.stderr + "\n" + file_text


def ids(rows) -> list[str]:
    return [row.get("id") for row in rows or []]


def reasons(rows, wanted: str) -> str:
    return " | ".join(row.get("reason", "") for row in rows or [] if row.get("id") == wanted)


def no_fragment(name: str, output: str, values: list[str], width: int = 16) -> None:
    """No run of `width` characters from any secret's body appears: a whole-value search misses a key whose
    prefix was cut off before it was printed."""
    leaked = [value[:4] for value in values
              for i in range(0, max(1, len(value) - width + 1))
              if value[i:i + width].strip() and len(value[i:i + width]) == width and value[i:i + width] in output]
    check(f"{name}: no {width}-character fragment of a planted secret in the output", not leaked, leaked[:3])


def no_leak(name: str, output: str, values: list[str]) -> None:
    leaked = [value[:6] for value in values if value in output]
    check(f"{name}: no secret value appears in stdout, stderr or the result file", not leaked, leaked)


def test_coverage_limits(root):
    ws=workspace(root,'coverage-limits')
    inputs={'broken.py':'def broken(:\n', 'branches.ts':'const password = choose ? left : right;\n', 'plain.txt':'public instructions\n'}
    for rel,source in inputs.items(): (ws/rel).write_text(source,encoding='utf-8')
    (ws/'.agentic'/'note.txt').write_text('public record\n',encoding='utf-8')
    result,output=gate(ws,root)
    rows=(result.get('secret_scan') or {}).get('coverage_limits',[])
    paths={r.get('path') for r in rows}
    check('coverage: malformed Python is named', 'broken.py' in paths)
    check('coverage: unsupported conditional includes its line',any(r.get('path')=='branches.ts' and r.get('line')==1 for r in rows))
    check('coverage: unsupported file type is named','plain.txt' in paths)
    check('coverage: run record limits are named','.agentic/note.txt' in paths)
    # F-150 (release 0.7.7): coverage limits are a standing state, told as a NOTE line, never a warning.
    check('coverage: limits are not a gate warning',not reasons(result.get('warnings'),'secret-scan-coverage'),
          [w.get('id') for w in result.get('warnings') or []])
    lines=output.splitlines()
    check('coverage: a NOTE line directs the reviewer to the complete limits',
          any(l.startswith('NOTE: secret scan coverage') and 'coverage_limits' in l and 'unverified' in l for l in lines))
    check('coverage: no WARNING line about secret scan coverage',
          not any(l.startswith('WARNING:') and 'secret coverage' in l for l in lines))
    notes=(result.get('secret_scan') or {}).get('notes') or []
    check('coverage: the section notes carry the same line',any('coverage_limits' in n for n in notes),notes)
    check('coverage: clean parsed Python has no limit','pricing.py' not in paths)
    check('coverage: reports retain ordinary finding fields', isinstance((result.get('secret_scan') or {}).get('findings'),list))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    before = repo_snapshot()
    root = Path(tempfile.mkdtemp(prefix="awbp-gate-secret-"))
    sandbox(root)
    sys.path.insert(0, str(AWBP))
    import pre_submit_gate  # noqa: E402
    values = [value for _, value in fakes().values()]
    try:
        test_coverage_limits(root)
        # S1. A clean change: scanned, nothing found, no secret finding.
        ws = workspace(root, "s1-clean")
        (ws / "pricing.py").write_text("def name():\n    return 'p'\n\n\ndef discount(x):\n    return x\n",
                                       encoding="utf-8")
        result, output = gate(ws, root)
        scan = result.get("secret_scan") or {}
        check("S1: a clean change is scanned (status scanned, the changed file counted)",
              scan.get("status") == "scanned" and scan.get("files_scanned") == 1 and scan.get("records_scanned", 0) >= 2,
              scan)
        check("S1: and has no finding and no secret failure",
              scan.get("findings") == [] and "secret-in-change" not in ids(result.get("failures")), result.get("failures"))

        # S2. Each pattern, in an added file, is named with its line and fingerprint.
        ws = workspace(root, "s2-patterns")
        lines, expected = [], []
        for name, (line, value) in fakes().items():
            lines.append(line)
            expected.append((name, sum(text.count("\n") + 1 for text in lines[:-1]) + 1, value))
        (ws / "config.py").write_text("\n".join(lines) + "\n", encoding="utf-8")
        result, output = gate(ws, root)
        found = {(row.get("pattern"), row.get("line"), row.get("fingerprint"))
                 for row in (result.get("secret_scan") or {}).get("findings") or []}
        for name, line, value in expected:
            check(f"S2: {name} is found at its line with its masked fingerprint",
                  (name, line, pre_submit_gate.secret_fingerprint(value)) in found, sorted(found))
        text = reasons(result.get("failures"), "secret-in-change")
        check("S2: the verdict is FAIL with one secret-in-change failure per value",
              result.get("verdict") == "FAIL" and ids(result.get("failures")).count("secret-in-change") == len(expected),
              ids(result.get("failures")))
        check("S2: each failure names the path, the line and the pattern",
              "config.py: line 1 matches anthropic-api-key" in text and "aws-access-key-id" in text, text[:300])
        no_leak("S2", output, values)

        # S3. A secret in a modified existing file, on its own line.
        ws = workspace(root, "s3-modified")
        line, value = fakes()["github-token"]
        (ws / "pricing.py").write_text("def name():\n    return 'p'\n# " + line + "\n", encoding="utf-8")
        result, output = gate(ws, root)
        rows = (result.get("secret_scan") or {}).get("findings") or []
        check("S3: a modified file's secret is found at line 3",
              [(r.get("path"), r.get("line"), r.get("pattern")) for r in rows] == [("pricing.py", 3, "github-token")], rows)
        no_leak("S3", output, values)

        # S4. A credential file by its name.
        ws = workspace(root, "s4-filename")
        (ws / "auth.json").write_text('{"note": "nothing secret shaped here"}', encoding="utf-8")
        result, output = gate(ws, root)
        rows = (result.get("secret_scan") or {}).get("findings") or []
        check("S4: auth.json in the change fails as a credential store by its name",
              any(r.get("path") == "auth.json" and r.get("pattern") == "credential-file-name" for r in rows)
              and "credential store" in reasons(result.get("failures"), "secret-in-change"), rows)

        # S5. The run's records: a loop report and an evidence note; the baseline copy is not scanned.
        ws = workspace(root, "s5-records")
        line, value = fakes()["anthropic-api-key"]
        (ws / ".agentic" / "loop-report.json").write_text(json.dumps({"output_tail": "env dump\n" + line}),
                                                          encoding="utf-8")
        evidence = dict(EVIDENCE, completion_claim={"summary": fakes()["slack-token"][0]})
        (ws / ".agentic" / "evidence.json").write_text(json.dumps(evidence), encoding="utf-8")
        (ws / ".agentic" / "baseline-workspace" / "old.py").write_text(fakes()["aws-access-key-id"][0], encoding="utf-8")
        result, output = gate(ws, root)
        rows = (result.get("secret_scan") or {}).get("findings") or []
        paths = {(r.get("path"), r.get("pattern"), r.get("where")) for r in rows}
        check("S5: a secret in a loop report is found as a run record",
              (".agentic/loop-report.json", "anthropic-api-key", "run record") in paths, sorted(paths))
        check("S5: a secret in evidence.json is found",
              (".agentic/evidence.json", "slack-token", "run record") in paths, sorted(paths))
        check("S5: the pre-change copy in .agentic/baseline-workspace is not scanned",
              not any("baseline-workspace" in str(r.get("path")) for r in rows), sorted(paths))
        no_leak("S5", output, values)

        # S5b. Subagent run workspaces: a file the author or adversary subagent wrote is scanned; a copy of a
        # file the repository already had (same bytes as the pre-change copy) is not blamed on the run.
        ws = workspace(root, "s5b-scratch")
        old = fakes()["aws-access-key-id"][0]
        (ws / ".agentic" / "baseline-workspace" / "settings.py").write_text(old, encoding="utf-8")
        (ws / "settings.py").write_text(old, encoding="utf-8")
        # The layouts the harness really writes: awbp author copies the baseline straight into author-scratch
        # (check_authoring._scratch_baseline); awbp adversary writes adversary-scratch/adversary and
        # adversary-scratch/candidate, each a repository copy (check_adversary._review).
        (ws / ".agentic" / "author-scratch").mkdir()
        (ws / ".agentic" / "author-scratch" / "settings.py").write_text(old, encoding="utf-8")
        for copy in ("adversary", "candidate"):
            (ws / ".agentic" / "adversary-scratch" / copy).mkdir(parents=True)
            (ws / ".agentic" / "adversary-scratch" / copy / "settings.py").write_text(old, encoding="utf-8")
        (ws / ".agentic" / "author-scratch" / "test_new.py").write_text(fakes()["github-token"][0], encoding="utf-8")
        (ws / ".agentic" / "adversary-scratch" / "candidate" / "attack.py").write_text(fakes()["slack-token"][0],
                                                                                        encoding="utf-8")
        result, output = gate(ws, root)
        rows = (result.get("secret_scan") or {}).get("findings") or []
        paths = {r.get("path") for r in rows}
        check("S5b: a secret the author subagent wrote in author-scratch is found",
              ".agentic/author-scratch/test_new.py" in paths, sorted(paths))
        check("S5b: a secret the adversary subagent wrote in adversary-scratch/candidate is found",
              ".agentic/adversary-scratch/candidate/attack.py" in paths, sorted(paths))
        check("S5b: no secret-in-change failure from repository copies the adversary made",
              not any("settings.py" in reasons_text for reasons_text in [reasons(result.get("failures"), "secret-in-change")]),
              reasons(result.get("failures"), "secret-in-change"))
        check("S5b: a scratch copy of a file the repository already had is not scanned",
              not any(str(p).endswith("settings.py") for p in paths), sorted(paths))
        no_leak("S5b", output, values)

        # S6. Allowlisted with a reason: no failure, a warning a reviewer reads.
        ws = workspace(root, "s6-allowed")
        line, value = fakes()["openai-project-key"]
        (ws / "tests" / "fixture_keys.py").write_text(line + "\n", encoding="utf-8")
        fingerprint = pre_submit_gate.secret_fingerprint(value)
        (ws / ".agentic" / "secret-allowlist.json").write_text(json.dumps({"entries": [
            {"path": "tests/fixture_keys.py", "fingerprint": fingerprint, "reason": "a placeholder in a test fixture"}]}),
            encoding="utf-8")
        result, output = gate(ws, root)
        scan = result.get("secret_scan") or {}
        check("S6: an allowlisted fake with a reason is not a failure",
              "secret-in-change" not in ids(result.get("failures")) and "secret-allowlist" not in ids(result.get("failures"))
              and scan.get("findings") == [], result.get("failures"))
        check("S6: it is listed as allowlisted with its reason, and warned for a reviewer",
              [(r.get("path"), r.get("reason")) for r in scan.get("allowlisted") or []]
              == [("tests/fixture_keys.py", "a placeholder in a test fixture")]
              and fingerprint in reasons(result.get("warnings"), "secret-allowlisted"), scan.get("allowlisted"))
        no_leak("S6", output, values)

        # S7. Allowlisted without a reason: a failure, and the secret still fails.
        (ws / ".agentic" / "secret-allowlist.json").write_text(json.dumps({"entries": [
            {"path": "tests/fixture_keys.py", "fingerprint": fingerprint, "reason": "  "}]}), encoding="utf-8")
        result, output = gate(ws, root)
        check("S7: an entry without a reason is a secret-allowlist failure",
              "gives no reason" in reasons(result.get("failures"), "secret-allowlist"), result.get("failures"))
        check("S7: and it allowlists nothing, so the secret fails too",
              "secret-in-change" in ids(result.get("failures")) and result.get("verdict") == "FAIL",
              ids(result.get("failures")))
        no_leak("S7", output, values)

        # S8. A malformed allowlist is a failure, never a traceback.
        (ws / ".agentic" / "secret-allowlist.json").write_text("{not json", encoding="utf-8")
        result, output = gate(ws, root)
        check("S8: an unreadable allowlist is a secret-allowlist failure naming the shape",
              "unreadable" in reasons(result.get("failures"), "secret-allowlist")
              and "secret-in-change" in ids(result.get("failures")), result.get("failures") or result)
        (ws / ".agentic" / "secret-allowlist.json").write_text(json.dumps({"entries": [{"path": 3}]}), encoding="utf-8")
        result, output = gate(ws, root)
        check("S8: an entry without path and fingerprint is a secret-allowlist failure",
              "entries[0]" in reasons(result.get("failures"), "secret-allowlist"), result.get("failures"))

        # S9. No baseline snapshot: a warning says why the change was not scanned; records still are.
        ws = workspace(root, "s9-no-baseline", baseline=False)
        (ws / "config.py").write_text(fakes()["github-token"][0], encoding="utf-8")
        (ws / ".agentic" / "loop-feedback.json").write_text(json.dumps({"tail": fakes()["anthropic-api-key"][0]}),
                                                            encoding="utf-8")
        result, output = gate(ws, root)
        scan = result.get("secret_scan") or {}
        text = reasons(result.get("warnings"), "secret-scan-unmeasured")
        check("S9: no baseline is a secret-scan-unmeasured warning saying why",
              "not scanned" in text and "baseline snapshot" in text, result.get("warnings"))
        check("S9: status records only, with the reason in the section",
              scan.get("status") == "records only" and "baseline" in str(scan.get("reason")), scan)
        check("S9: the run's records are still scanned and fail",
              any(r.get("path") == ".agentic/loop-feedback.json" for r in scan.get("findings") or [])
              and "secret-in-change" in ids(result.get("failures")), scan.get("findings"))
        no_leak("S9", output, values)

        # S10. In process: a file past the read cap is named as truncated (the cap is a named constant).
        ws = workspace(root, "s10-truncated")
        (ws / "big.txt").write_text("x" * 64 + "\n" + fakes()["github-token"][0], encoding="utf-8")
        saved = pre_submit_gate.SECRET_SCAN_MAX_BYTES
        pre_submit_gate.SECRET_SCAN_MAX_BYTES = 32
        try:
            with contextlib.redirect_stderr(io.StringIO()) as err:
                failures, warnings, section = pre_submit_gate._secret_scan(ws, None)
        finally:
            pre_submit_gate.SECRET_SCAN_MAX_BYTES = saved
        check("S10: a file larger than SECRET_SCAN_MAX_BYTES is named in truncated and warned",
              "big.txt" in section.get("truncated", []) and "secret-scan-truncated" in ids(warnings), section)
        no_leak("S10", json.dumps([failures, warnings, section]) + err.getvalue(), values)

        # S11. The gate's own pack code holds nothing the scan would flag on every task.
        sys.path.insert(0, str(AWBP))
        import prepare_context  # noqa: E402
        flagged = [name for name in prepare_context.PACK_MODULES
                   if pre_submit_gate._secret_matches((AWBP / name).read_text(encoding="utf-8-sig"))]
        check("S11: no pack module matches a secret pattern (the scan reads .agentic copies of them)", not flagged, flagged)

        # S12. The gate's own output is redacted: whatever a result quotes back (a recorded command, a check's
        # output) leaves stdout and --output with every secret replaced by its fingerprint.
        planted = [fakes()[name][1] for name in ("anthropic-api-key", "github-token", "json-oauth-token",
                                                  "aws-access-key-id")]
        quoted = {"verdict": "FAIL", "completion_allowed": False, "failures": [
            {"id": "verification-run", "reason": "recorded command failed: " + fakes()["anthropic-api-key"][0]},
            {"id": "x", "reason": fakes()["json-oauth-token"][0]}],
            "nested": [{"output": fakes()["github-token"][0] + " " + fakes()["aws-access-key-id"][0]}]}
        ws = workspace(root, "s12-output")
        driver = root / "s12_driver.py"
        driver.write_text(
            "import json, sys\n"
            f"sys.path.insert(0, {str(AWBP)!r})\n"
            "import pre_submit_gate as g\n"
            f"g.validate = lambda *a, **k: json.loads({json.dumps(json.dumps(quoted))})\n"
            "sys.argv = ['pre_submit_gate.py'] + sys.argv[1:]\n"
            "g.main()\n", encoding="utf-8")
        out = root / "s12-result.json"
        done = subprocess.run(
            [sys.executable, "-B", str(driver), "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
             "--evidence", str(ws / ".agentic" / "evidence.json"), "--workspace", str(ws), "--no-reexecute",
             "--output", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=300, cwd=root)
        text = done.stdout + done.stderr + (out.read_text(encoding="utf-8") if out.is_file() else "")
        check("S12: the gate's stdout and result file carry no planted secret",
              out.is_file() and not any(v in text for v in planted), done.stderr[-300:])
        check("S12: each redacted secret is replaced by its fingerprint",
              all(pre_submit_gate.secret_fingerprint(v) in text for v in planted), text[:300])
        no_fragment("S12", text, planted)

        # S13. A warning printed on stderr is redacted too, and an output cut to its tail is redacted before the
        # cut, so a key whose prefix falls outside the tail cannot leak its body.
        from contextlib import redirect_stderr
        line, value = fakes()["anthropic-api-key"]
        err = io.StringIO()
        with redirect_stderr(err):
            row = pre_submit_gate._warn("new-test-could-not-run", "the run printed " + line)
        check("S13: _warn redacts its stderr line and its finding",
              value not in err.getvalue() and value not in row["reason"], err.getvalue()[-200:])
        no_fragment("S13 stderr", err.getvalue(), [value])
        pem = fakes()["private-key-block"][1]
        for secret in (value, pem):
            padded = "x" * 50 + secret + "\n" + "y" * 20      # the secret's prefix lies before the last 200 characters
            outcome, why = pre_submit_gate._old_code_outcome(
                "tests/test_x.py", padded, None, root, root, [], lambda _o: "unknown")
            no_fragment("S13 cut tail (run did not finish)", why, [secret])
            outcome, why = pre_submit_gate._old_code_outcome(
                "tests/test_x.py", padded, 1, root, root, [], lambda _o: "unknown")
            no_fragment("S13 cut tail (failed without an assertion)", why, [secret])
    finally:
        shutil.rmtree(root, ignore_errors=True)
    after = repo_snapshot()
    changed = sorted(set(before.items()) ^ set(after.items()))
    check("awbp/ is byte-identical before and after this suite", not changed, [row[0] for row in changed][:10])
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
