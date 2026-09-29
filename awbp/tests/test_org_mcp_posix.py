#!/usr/bin/env python3
"""The MCP suites on a POSIX host without PowerShell (WSL, Linux, macOS), 2026-09-28.

Found by running awbp/tests/run_all.py inside WSL with no PowerShell and no pytest:

  1 test_mcp_capabilities.py FAILED where neither powershell nor pwsh exists. The five
    PowerShell-backed tools rightly answered NOT AVAILABLE ON THIS PLATFORM, but their
    "answers" checks and one lowered-cap check expected a real answer, and the route_classic
    injection case counted a PASS when it had not run. Now what cannot run is named in a
    "SKIP: <reason>" line, and every check still runs where PowerShell exists.
  2 eg_validate_spec echoed the server's temp folder (/tmp/...): refused_paths repeats a
    refused evidence path, and the redaction replaced only the checkout, the caller's
    repository and the home folder. On Windows the leak was hidden twice: the default temp
    folder lies under the home folder (so it read ~\\AppData\\Local\\Temp\\...), and the
    suite's leak check could not see a JSON-escaped Windows path. mcp_capabilities now
    redacts the server's temp folder as <temp>, only where it stands as a whole path.

Checks
  redaction      in process, with the temp folder set to a POSIX form (/tmp) and to a Windows
                 form (C:\\Users\\someone\\AppData\\Local\\Temp) on every host: replaced in both
                 separator forms; a longer, more specific path (the home folder, the caller's
                 repository) still wins; src/tmp/, ./tmp, ~/tmp, /tmpl and /tmp2 are left alone;
                 a filesystem-root temp folder is never redacted
  validate_spec  end to end through the real server and worker, with HOME and TEMP in separate
                 sandbox folders (so the home rule cannot hide the leak): an evidence path under
                 the server's temp folder and outside the repository comes back as <temp>/...,
                 and the temp folder appears in no form (as written, with / or \\, JSON-escaped)
  leak forms     test_mcp_capabilities.leaks finds a JSON-escaped Windows path
  PowerShell     the skip decision in test_mcp_capabilities depends only on whether PowerShell
                 exists, covers exactly the five tools whose spec says "powershell": true, and
                 is empty where PowerShell exists; test_mcp_capabilities.py run with PowerShell
                 removed from PATH is a SKIP row (never FAIL, never PASS) that names PowerShell
                 and the five tools, with 0 failed

    python -B awbp/tests/test_org_mcp_posix.py
"""
from __future__ import annotations

import contextlib
import inspect
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AWBP = HERE.parent
sys.path.insert(0, str(AWBP))
sys.path.insert(0, str(HERE))

import mcp_capabilities as caps    # noqa: E402
import mcp_server                  # noqa: E402
import run_all                     # noqa: E402
import safe_paths                  # noqa: E402
import test_mcp_capabilities as tmc  # noqa: E402

PASS, FAIL, SKIP = [], [], []
NOT_AVAILABLE = "NOT AVAILABLE ON THIS PLATFORM"
SUITE = HERE / "test_mcp_capabilities.py"


def check(name: str, condition: bool, detail: str = "") -> None:
    """A detail is shown only on a failure, on one line: a nested suite's output in it must
    never put a line starting "SKIP:" into this suite's output (run_all.py would read it)."""
    detail = " | ".join(str(detail).splitlines())
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def forms(path) -> set[str]:
    """A path as written, with / or \\ separators, and each JSON-escaped."""
    text = str(path)
    plain = {text, text.replace("\\", "/"), text.replace("/", "\\")}
    return plain | {json.dumps(p, ensure_ascii=a)[1:-1] for p in plain for a in (False, True)}


def found_in(text: str, paths) -> list[str]:
    low = text.lower()
    return sorted({f for p in paths for f in forms(p) if f.lower() in low})


@contextlib.contextmanager
def server_folders(temp: str, home: str):
    """tempfile.gettempdir() and safe_paths.home() as the server would see them."""
    saved_temp, saved_home = tempfile.tempdir, safe_paths.home
    tempfile.tempdir = temp
    safe_paths.home = lambda: Path(home)
    try:
        yield
    finally:
        tempfile.tempdir, safe_paths.home = saved_temp, saved_home


# ── 1. the redaction rule, both platforms' forms on every host ──────────────────
def test_redaction_forms() -> None:
    with server_folders("/tmp", "/home/someone"):
        r = caps.redact
        check("posix: a refused evidence path under /tmp reads <temp>/...",
              r("/tmp/tmpab12/outside/secret.txt") == "<temp>/tmpab12/outside/secret.txt",
              r("/tmp/tmpab12/outside/secret.txt"))
        check("posix: /tmp alone, at the end of a sentence", r("wrote it to /tmp") == "wrote it to <temp>",
              r("wrote it to /tmp"))
        check("posix: inside quotes and a JSON-like list", r("['/tmp/a', \"/tmp/b\"]") == "['<temp>/a', \"<temp>/b\"]",
              r("['/tmp/a', \"/tmp/b\"]"))
        check("posix: every string in a nested answer",
              r({"refused_paths": ["/tmp/x/secret.txt"], "/tmp/k": "v"})
              == {"refused_paths": ["<temp>/x/secret.txt"], "<temp>/k": "v"})
        for text in ("src/tmp/cache.py", "./tmp/x", "../tmp/x", "/tmpl/page.html", "/tmp2/x", "/var/tmp/x",
                     "GET /api/tmp/upload", "a.tmp", "tmp/x"):
            check(f"posix: a repository's own {text!r} is left alone", r(text) == text, r(text))
        check("posix: ~/tmp (a folder in home) stays ~/tmp", r("/home/someone/tmp/x") == "~/tmp/x",
              r("/home/someone/tmp/x"))
        check("posix: the caller's repository under /tmp is still <repo>",
              r("/tmp/w/proj/a.py", [(Path("/tmp/w/proj"), "<repo>")]) == "<repo>/a.py",
              r("/tmp/w/proj/a.py", [(Path("/tmp/w/proj"), "<repo>")]))
    with server_folders("/tmp/box/tmp", "/tmp/box/home"):
        check("posix: a home folder beside the temp folder is still ~",
              caps.redact("/tmp/box/home/a /tmp/box/tmp/b") == "~/a <temp>/b",
              caps.redact("/tmp/box/home/a /tmp/box/tmp/b"))

    win_temp, win_home = r"C:\Users\someone\AppData\Local\Temp", r"C:\Users\someone"
    with server_folders(win_temp, win_home):
        r = caps.redact
        text = win_temp + r"\tmpab12\outside\secret.txt"
        check("windows: a refused evidence path under the temp folder reads <temp>\\...",
              r(text) == r"<temp>\tmpab12\outside\secret.txt", r(text))
        check("windows: the / form too", r("C:/Users/someone/AppData/Local/Temp/x") == "<temp>/x",
              r("C:/Users/someone/AppData/Local/Temp/x"))
        check("windows: any letter case (Windows paths ignore it)",
              r(r"c:\users\someone\appdata\local\temp\x") == r"<temp>\x", r(r"c:\users\someone\appdata\local\temp\x"))
        check("windows: the temp folder wins over the home folder that holds it",
              not found_in(r(text), [win_temp, win_home]) and r(text).startswith("<temp>"), r(text))
        check("windows: a sibling Temp2 is not the temp folder (the home rule still applies)",
              r(win_temp + r"2\x") == r"~\AppData\Local\Temp2\x", r(win_temp + r"2\x"))
        check("windows: the home rule still applies elsewhere", r(win_home + r"\notes.txt") == r"~\notes.txt",
              r(win_home + r"\notes.txt"))

    root = os.path.abspath(os.sep)
    with server_folders(root, "/home/someone" if os.name != "nt" else r"C:\Users\someone"):
        # The root alone as a whole path: "a / b", "https://x", "copy to C:\ now".
        for sample in (str(Path(root) / "srv" / "a.txt"), f"a {root} b", f"copy to {root} now",
                       "see https://example.org/x"):
            check(f"a filesystem-root temp folder is never redacted: {sample!r}", caps.redact(sample) == sample,
                  caps.redact(sample))


def test_long_temp_is_redacted_before_the_cut(box: Path) -> None:
    """refused_paths keeps at most 120 characters of a refused path. Cut first, a temp folder
    longer than that could no longer be matched, and its start would be echoed."""
    repo = box / "repo"
    repo.mkdir()
    for long_temp in ("/tmp/" + "d" * 150, "C:\\Users\\someone\\AppData\\Local\\Temp\\" + "d" * 150):
        sep = "\\" if "\\" in long_temp else "/"
        spec = {"surface_inventory": [{"id": "s", "evidence_file": long_temp + sep + "outside" + sep + "secret.txt"}],
                "convention_inventory": [{"source_file_or_evidence": long_temp + sep + "c.md::x"}]}
        with server_folders(long_temp, "/home/someone" if sep == "/" else r"C:\Users\someone"):
            shown = caps.redact(caps._confine_spec_paths(spec, repo))
        kind = "windows" if sep == "\\" else "posix"
        check(f"{kind}: a temp folder longer than the 120-character cut is still redacted in refused_paths",
              shown == [f"<temp>{sep}outside{sep}secret.txt", f"<temp>{sep}c.md"] and "d" * 20 not in str(shown),
              str(shown)[:200])


# ── 2. eg_validate_spec end to end, through the server and its worker ────────────
def test_validate_spec_does_not_echo_temp(box: Path) -> None:
    home, temp = box / "home", box / "tmp"            # separate: the home rule cannot hide a temp path
    fixture = temp / "fixture"
    allowed, outside = fixture / "allowed", fixture / "outside"
    repo = allowed / "proj"
    for folder in (home, repo / "src", outside):
        folder.mkdir(parents=True, exist_ok=True)
    (repo / "src" / "calc.py").write_text("def total(a, b):\n    return a + b\n", encoding="utf-8")
    secret = outside / "secret.txt"
    secret.write_text("TOKEN_OUTSIDE_789", encoding="utf-8")
    spec = {"schema_version": 1, "objective_restatement": "x",
            "surface_inventory": [
                {"id": "s-abs", "kind": "file", "surface": "outside", "evidence_file": str(secret)},
                {"id": "s-fwd", "kind": "file", "surface": "outside", "evidence_file": secret.as_posix()},
                {"id": "s-in", "kind": "file", "surface": "inside", "evidence_file": "src/calc.py"}],
            "convention_inventory": [{"convention": "c", "source_file_or_evidence": str(secret) + "::x",
                                      "applies_because": "y"}]}
    names = ("HOME", "USERPROFILE", "TEMP", "TMP", "TMPDIR")
    saved = {name: os.environ.get(name) for name in names}
    os.environ.update(HOME=str(home), USERPROFILE=str(home), TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp))
    try:
        mcp_server.configure_roots(env=str(allowed))
        session = mcp_server.Session()
        session.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize",
                        "params": {"protocolVersion": "2025-11-25"}})
        response = session.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                   "params": {"name": "eg_validate_spec",
                                              "arguments": {"repo": str(repo), "task": "t", "spec": spec}}})
    finally:
        for name, value in saved.items():
            if value is None:
                os.environ.pop(name, None)
            else:
                os.environ[name] = value
    result = response.get("result") or {}
    text = "".join(block.get("text", "") for block in result.get("content", []))
    check("validate_spec: answers", not result.get("isError"), text[:200])
    try:
        body = json.loads(tmc.unframed(text))
    except ValueError:
        body = {}
    refused = [p.replace("\\", "/") for p in body.get("refused_paths", [])]
    check("validate_spec: the three outside evidence paths are refused", len(refused) == 3, str(refused))
    check("validate_spec: each refused path shows the server's temp folder as <temp>",
          bool(refused) and all(p == "<temp>/fixture/outside/secret.txt" for p in refused), str(refused))
    leaked = found_in(text, [temp, temp.resolve(), fixture, outside, str(temp)[:tmc.CUT]])
    check("validate_spec: the server's temp folder appears in no form (as written, / or \\, JSON-escaped, "
          f"or cut to its first {tmc.CUT} characters)", not leaked, str(leaked[:3]))
    check("validate_spec: the outside file is still reported as not found, not read",
          caps.REFUSED_EVIDENCE in text and "TOKEN_OUTSIDE_789" not in text, text[:300])


# ── 3. the suite's leak check sees an escaped Windows path ───────────────────────
def test_leak_forms() -> None:
    base = r"C:\Users\x\AppData\Local\Temp\eg-run-all-ab12cd34\eg-test_mcp_capabilities.py-ef56gh78\tmp\tmpab12"
    fx = {"base": base, "outside": base + r"\outside"}
    answer = json.dumps({"refused_paths": [fx["outside"] + r"\secret.txt"]})
    check("leak forms: a Windows path inside a JSON answer has doubled backslashes (the case the old check missed)",
          fx["outside"] not in answer and fx["outside"].replace("\\", "/") not in answer)
    check("leak forms: test_mcp_capabilities.leaks finds it", bool(tmc.leaks(answer, fx)), answer)
    cut = json.dumps({"refused_paths": [fx["base"][:tmc.CUT + 5]]})
    check("leak forms: and finds the fixture path cut short (a 120-character cut under a deep temp folder)",
          bool(tmc.leaks(cut, fx)), cut)
    check("leak forms: and still finds a plain POSIX path",
          bool(tmc.leaks("see /tmp/tmpab12/outside/secret.txt", {"base": "/tmp/tmpab12", "outside": "/tmp/tmpab12/o"})))


# ── 4. PowerShell: skipped only where it is missing, never failed, never passed ──
def path_without_powershell() -> str:
    names = ("powershell.exe", "pwsh.exe", "powershell", "pwsh")
    keep = [entry for entry in os.environ.get("PATH", "").split(os.pathsep)
            if entry and not any((Path(entry) / n).is_file() for n in names)]
    return os.pathsep.join(keep)


def powershell_tools() -> list[str]:
    return sorted(n for n, s in caps.SPEC_BY_NAME.items() if s.get("powershell"))


def test_skip_decision() -> None:
    spec_tools = powershell_tools()
    by_code = sorted(n for n, handler in caps.HANDLERS.items() if "run_powershell(" in inspect.getsource(handler))
    check("the spec's powershell flag names exactly the tools whose handler runs PowerShell",
          bool(spec_tools) and spec_tools == by_code, f"spec {spec_tools} code {by_code}")
    check("test_mcp_capabilities asks the server's own resolver", tmc.POWERSHELL == caps.powershell_executable(),
          f"{tmc.POWERSHELL!r} vs {caps.powershell_executable()!r}")
    here = [n for n in caps.SPEC_BY_NAME if tmc.powershell_missing(n)]
    if caps.powershell_executable() is not None:
        check("PowerShell is here, so no check of test_mcp_capabilities is skipped for it", here == [], str(here))
    else:
        check("no PowerShell here, so exactly the five tools' real-answer checks are skipped", sorted(here) == spec_tools,
              str(here))
    saved = tmc.POWERSHELL
    try:
        tmc.POWERSHELL = "powershell"
        check("with PowerShell every check is enforced (nothing skipped)",
              not any(tmc.powershell_missing(n) for n in caps.SPEC_BY_NAME))
        tmc.POWERSHELL = None
        check("without PowerShell only the five PowerShell tools are skipped",
              sorted(n for n in caps.SPEC_BY_NAME if tmc.powershell_missing(n)) == spec_tools)
    finally:
        tmc.POWERSHELL = saved


def test_suite_without_powershell() -> None:
    base = dict(os.environ, PATH=path_without_powershell())
    probe = subprocess.run([sys.executable, "-B", "-c", "import mcp_capabilities as m; print(m.powershell_executable())"],
                           cwd=AWBP, env=base, capture_output=True, text=True, timeout=120)
    if probe.stdout.strip() != "None":
        SKIP.append(f"could not hide PowerShell from PATH here ({probe.stdout.strip()!r}), so "
                    "test_mcp_capabilities.py was not run without it")
        return
    run = run_all.run_command(SUITE.name, [sys.executable, "-B", str(SUITE)], 1500, run_all.ROOT, base_env=base)
    row, out = run_all.judge(SUITE.name, run), run["output"]
    check("no PowerShell: test_mcp_capabilities.py is a SKIP row, not FAIL and not PASS", row["status"] == "SKIP",
          f"{row['status']}: {row['reason'][:300]} {out[-600:]}")
    check("no PowerShell: 0 checks failed", row["failed"] == 0, str(row["failed"]))
    reason = row.get("reason", "")
    check("no PowerShell: the SKIP says PowerShell is missing", "PowerShell" in reason, reason[:300])
    tools = powershell_tools()
    check(f"no PowerShell: the SKIP names the {len(tools)} PowerShell tools", all(t in reason for t in tools),
          reason[:400])
    said = [t for t in tools if re.search(rf"^  ok    {t} \(NOT AVAILABLE here\): answers {NOT_AVAILABLE}", out, re.M)]
    check("no PowerShell: each of the five was checked to answer NOT AVAILABLE ON THIS PLATFORM", said == tools,
          str(said))
    claimed = [t for t in tools if re.search(rf"^  ok    {t}: answers", out, re.M)]
    check("no PowerShell: no line claims a real answer from a PowerShell tool", not claimed, str(claimed))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    test_redaction_forms()
    box = Path(tempfile.mkdtemp(prefix="eg-org-posix-")).resolve()
    try:
        test_long_temp_is_redacted_before_the_cut(box)
        test_validate_spec_does_not_echo_temp(box)
    finally:
        shutil.rmtree(box, ignore_errors=True)
    test_leak_forms()
    test_skip_decision()
    test_suite_without_powershell()

    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for reason in SKIP:
        print(f"SKIP: {reason}")                        # the form awbp/tests/run_all.py reads
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
