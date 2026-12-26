#!/usr/bin/env python3
"""Nothing Earned Green ships names a machine: no home folder, no user name, no local path.

Owner rules (2026-09-29): Earned Green must work fully agnostically on any machine, with no reference
to the author's machine; and no tracked file, records included, may contain a machine-specific path
or user name. Code, docs, cards, Stable files, setup, skills and tests reach every path through the
environment (Path.home(), the clone's own location, placeholders such as <earned-green>); records
and logs write the portable forms:

    a path inside the checkout   repo-relative, or <earned-green>/... where the reader needs the anchor
    the temp folder              <temp>/...
    the home folder              ~/...          (a Claude project slug of it: <home-slug>)
    the user name                never

Part 1 runs each tool that writes a record or a report which ends up tracked, in a sandbox, and
fails when its output names the sandbox's checkout, temp or home folder in any form (backslash,
JSON-escaped, slash, /c/, /mnt/c/), the interpreter's own path, or this machine:
- tools/_python.ps1 ConvertTo-EGPortableText and the Python portable_text of run_all.py and
  knowledge.py turn the same sample into the same portable text;
- tools/release-gate.ps1 (its parts_folder and every row), tools/promote-candidate.ps1 (the promotion
  record's release_gate.report is repo-relative), awbp/tests/run_all.py --json (root, temp, rows),
  `knowledge round` (the work list, the snapshot, ROUND.md and the briefs), and
  Evals/tools/check-platform-portability.ps1 (its root) run for real;
- every other Evals report writer passes its report through ConvertTo-EGPortableText (read from
  the source: they spawn providers, hooks and WSL, too heavy to run here).

Part 2 scans EVERY file a clone ships (git's tracked and not-ignored files, or a walk when there is
no git), record folders included, and fails on:
- THIS machine's identity, worked out at run time (never written here): the home folder in its
  backslash, slash, /c/, /mnt/c/ and Claude-project-slug forms, and the user name;
- ANY absolute home folder of ANY user (C:\\Users\\<name>, /home/<name>, /Users/<name>) whose name
  is not one of the obviously fictional fixture names below or the product's own account, so a
  second developer's path is caught too. Vendored third-party packages (a node_modules folder) are
  held to the first rule only: their authors' example paths are not ours. So is the upstream code
  copied into a foreign fixture (Evals/fixtures/foreign-*: public/ except .eg-fixture/, and
  hidden/reference/ and hidden/tests-overlay/) when its hidden/task-provenance.json names the
  upstream repository; a self-test proves the fixture's own files and every other path are still caught.
- One exclusion from both rules: an outside reviewer's findings file
  (workstreams/<ws>/reviews/<reviewer>/findings/RQ-NNN.md). The review protocol of that folder
  (reviews/<reviewer>/PROTOCOL.md) forbids us to edit the reviewer's file, which is kept verbatim as
  evidence of what the reviewer ran; only that exact shape is skipped, and a self-test proves the
  requests, responses, protocol, other files in findings/ and every other path are still scanned.

    python -B tests/test_org_machine_agnostic.py
"""
from __future__ import annotations

import contextlib
import getpass
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
TESTS = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
PASS, FAIL = [], []

# Fictional user names the tests use as fixtures (a Polish name checks non-ASCII handling).
FIXTURE_USERS = {"someone", "alex", "a", "x", "u", "user", "username", "name", "<name>", "<user>", "you", "me", "test",
                 "runner", "public", "default", "all users", "\u0141ukasz", "j\u00f3zef", "rosa", "xavi", "dev",
                 "jane", "john", "ci", "vscode", "node", "root", "ubuntu", "runneradmin", "stub", "bob", "lukasz"}
# Accounts the product itself creates, the same on every machine: setup's dedicated AgenticBench WSL user.
PRODUCT_ACCOUNTS = {"agenticbench"}
# An absolute home folder: not preceded by a name, a variable or a dot ("$root/home/.codex" is a sandbox folder).
HOME_RX = re.compile(r"(?<![\w}$.])(?:[A-Za-z]:[\\/]{1,2}Users[\\/]{1,2}|/home/|/Users/|/mnt/[a-z]/Users/|/[a-z]/Users/)"
                     r"([^\\/\s\"'`<>|:*?,;&)\]]+)", re.I)
# Upstream code copied verbatim into a foreign fixture of the outcome measurement (Evals/fixtures/foreign-*,
# built by workstreams/.../outcome-measurement/s0/build_fixtures.py): the public repository's parent tree, the
# fix's reference files and the fix's own tests. Like node_modules, these are held to the first rule only (this
# machine): their authors' example paths are not ours. Only those three places, only in a fixture whose
# hidden/task-provenance.json names the upstream repository; the fixture's own files (hidden/grade.py, its
# config, public/.eg-fixture/) are scanned in full.
FOREIGN_UPSTREAM_RX = re.compile(r"^(Evals/fixtures/foreign-[a-z0-9-]+)/(?:public/(?!\.eg-fixture/)|hidden/reference/|"
                                 r"hidden/tests-overlay/)")


# An outside reviewer's findings file (reviews/<reviewer>/PROTOCOL.md: neither side edits the other's files; the
# reviewer's findings are kept verbatim as evidence). We may not rewrite a path the reviewer quoted, so this exact
# shape, and nothing else in the review folder, is left out of both rules.
EXTERNAL_REVIEW_RX = re.compile(r"^workstreams/[^/]+/reviews/[^/]+/findings/RQ-\d{3,}\.md$")


def external_review_output(rel: str) -> bool:
    """True only for an outside reviewer's findings file, which the review protocol forbids us to edit."""
    return EXTERNAL_REVIEW_RX.match(rel) is not None


def external_review_exclusion_is_narrow() -> None:
    skipped = ["workstreams/2026-10-03-review-and-security/reviews/gpt/findings/RQ-001.md",
               "workstreams/w/reviews/other/findings/RQ-1234.md"]
    scanned = ["workstreams/w/reviews/gpt/requests/RQ-001-x.md", "workstreams/w/reviews/gpt/responses/RQ-001.md",
               "workstreams/w/reviews/gpt/PROTOCOL.md", "workstreams/w/reviews/gpt/INDEX.md",
               "workstreams/w/reviews/gpt/findings/notes.md", "workstreams/w/reviews/gpt/findings/RQ-001.json",
               "workstreams/w/reviews/gpt/findings/sub/RQ-001.md", "workstreams/w/x/reviews/gpt/findings/RQ-001.md",
               "awbp/reviews/gpt/findings/RQ-001.md", "workstreams/w/artifacts/RQ-001.md"]
    check("external review: only an outside reviewer's findings file RQ-NNN.md is excluded",
          all(map(external_review_output, skipped)) and not any(map(external_review_output, scanned)),
          f"skipped {[p for p in skipped if not external_review_output(p)]} wrongly scanned, "
          f"{[p for p in scanned if external_review_output(p)]} wrongly skipped")


def foreign_upstream(rel: str, root: Path | None = None) -> bool:
    """True for a file of upstream code inside a foreign fixture that records where it came from."""
    match = FOREIGN_UPSTREAM_RX.match(rel)
    if not match:
        return False
    provenance = (root or ROOT) / match.group(1) / "hidden" / "task-provenance.json"
    try:
        return bool(json.loads(provenance.read_text(encoding="utf-8")).get("repo"))
    except (OSError, ValueError, AttributeError):
        return False


# Text formats the any-user check reads (every file, binary included, is searched for this machine).
TEXT_SUFFIXES = {".py", ".ps1", ".psm1", ".sh", ".cmd", ".bat", ".md", ".json", ".jsonl", ".toml", ".txt", ".yml",
                 ".yaml", ".js", ".mjs", ".cjs", ".ts", ".html", ".css", ".cfg", ".ini", ".csv", ".tsv", ".xml",
                 ".svg", ".log", ".gitignore", ".gitattributes", ""}
# The Evals and tools scripts whose report or summary is kept as evidence (Evals/reports, candidate packages).
REPORT_WRITERS = ["Evals/run-evals.ps1", "Evals/run-model-routing.ps1", "Evals/test-benchmark-safety.ps1",
                  "Evals/test-run-lifecycle.ps1", "Evals/test-runtime-controls.ps1", "Evals/test-security-hooks.ps1",
                  "Evals/test-windows-platform.ps1", "Evals/test-wsl-isolation.ps1",
                  "Evals/validate-outcome-harness.ps1", "Evals/tools/check-platform-portability.ps1",
                  "Evals/tools/summarize-benchmark-campaign.ps1", "Evals/tools/summarize-complex-screen.ps1",
                  "Evals/tools/summarize-experiment.ps1", "Evals/tools/summarize-real-world-battery.ps1",
                  "tools/release-gate.ps1", "tools/promote-candidate.ps1"]


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def shipped_files() -> list[str]:
    try:
        out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-co", "--exclude-standard", "-z"],
                             capture_output=True, timeout=120)
        if out.returncode == 0 and out.stdout:
            return sorted({p for p in out.stdout.decode("utf-8", "replace").split("\0") if p})
    except (OSError, subprocess.SubprocessError):
        pass
    found = []
    for path in ROOT.rglob("*"):
        rel = path.relative_to(ROOT).as_posix()
        if path.is_file() and not rel.startswith(".git/"):
            found.append(rel)
    return sorted(found)


def path_forms(path: str | Path) -> set[str]:
    """Every spelling a file could carry `path` in: as given, JSON-escaped, slashes, /c/ and /mnt/c/."""
    text = str(path)
    if len(text) <= 4:
        return set()
    posix = text.replace("\\", "/")
    forms = {text, posix, text.replace("\\", "\\\\")}
    drive = re.match(r"^([A-Za-z]):/(.*)$", posix)
    if drive:
        letter, rest = drive.group(1).lower(), drive.group(2)
        forms |= {f"/{letter}/{rest}", f"/mnt/{letter}/{rest}", re.sub(r"[^A-Za-z0-9]", "-", text)}
    return forms


def machine_markers() -> list[str]:
    """This machine's identity in every form a file could carry it; computed, never stored."""
    markers = path_forms(Path.home())
    for name in {os.environ.get("USERNAME", ""), os.environ.get("USER", ""), _login()}:
        if len(name) >= 4 and name.lower() not in FIXTURE_USERS:
            markers.add(name)
    return sorted(m for m in markers if m)


def marker_at(lower: str, marker: str) -> int:
    """Where `marker` stands in lower-cased text, -1 when nowhere. A bare login name does not count inside a
    longer word: a login is often the start of its owner's surname, and an approval record names the person, not the
    machine. It counts with digits after it, and after an escape whose last letter touches it (JSON, URL)."""
    if re.fullmatch(r"\w+", marker):
        found = re.search(r"(?:(?<![^\W_])|(?<=\\[nrt])|(?<=\\u[0-9a-f]{4})|(?<=%[0-9a-f]{2}))"
                          + re.escape(marker.lower()) + r"(?![^\W\d_])", lower)
        return found.start() if found else -1
    return lower.find(marker.lower())


def _login() -> str:
    try:
        return getpass.getuser()
    except Exception:
        return ""


def leaks(text: str, *paths) -> list[str]:
    """The markers of `paths` (every form) and of this machine that `text` contains."""
    markers = set(machine_markers())
    for p in paths:
        markers |= path_forms(p)
    lower = text.lower() if os.name == "nt" else text
    return sorted(m for m in markers if (m.lower() if os.name == "nt" else m) in lower)


def powershell() -> str | None:
    return shutil.which("powershell") or shutil.which("pwsh")


def sandbox_env(box: Path, user: str = "lukasz") -> dict:
    home = box / "home" / "\u0141ukasz Dev"
    temp = home / "AppData" / "Local" / "Temp"
    for folder in (home / "AppData" / "Roaming", temp):
        folder.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ, USERPROFILE=str(home), HOME=str(home), LOCALAPPDATA=str(home / "AppData" / "Local"),
               APPDATA=str(home / "AppData" / "Roaming"), TEMP=str(temp), TMP=str(temp), TMPDIR=str(temp),
               USERNAME=user, USER=user, PYTHONUTF8="1")
    env.pop("PYTHONPATH", None)
    return env


def run_ps(shell: str, script: Path, *args: str, cwd: Path, env: dict) -> subprocess.CompletedProcess:
    return subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), *args],
                          cwd=cwd, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                          timeout=600)


# ── part 1: the writers ─────────────────────────────────────────────────────────────────────────

def sample(root: Path, temp: Path, home: Path) -> tuple[str, str]:
    """(text naming root, temp and home in every form, the portable text expected from it)."""
    esc = lambda p: str(p).replace("\\", "\\\\")
    slug = re.sub(r"[^A-Za-z0-9]", "-", str(home))
    lines = [
        (f"root {root}{os.sep}awbp{os.sep}x.py", f"root <earned-green>{os.sep}awbp{os.sep}x.py"),
        (f'json "{esc(root)}{esc(os.sep)}Evals"', f'json "<earned-green>{esc(os.sep)}Evals"'),
        (f"slash {root.as_posix()}/Knowledge", "slash <earned-green>/Knowledge"),
        (f"root alone: {root}", "root alone: <earned-green>"),
        (f"sibling {root}2{os.sep}x", f"sibling ~{os.sep}src{os.sep}Earned Green2{os.sep}x"),
        (f"temp {temp}{os.sep}eg-1{os.sep}f.txt", f"temp <temp>{os.sep}eg-1{os.sep}f.txt"),
        (f"escaped line\\n{esc(temp)}{esc(os.sep)}x", f"escaped line\\n<temp>{esc(os.sep)}x"),
        (f"home {home}{os.sep}.codex{os.sep}AGENTS.md", f"home ~{os.sep}.codex{os.sep}AGENTS.md"),
        (f"see {home}.", "see ~."),
        ("wsl /home/lukasz/.claude/x", "wsl ~/.claude/x"),
        (f"projects {slug}-src-x", "projects <home-slug>-src-x"),
        ("other D:\\data\\keep.txt and /opt/tool", "other D:\\data\\keep.txt and /opt/tool"),
    ]
    if os.name == "nt":
        posix = root.as_posix()
        letter, rest = posix[0].lower(), posix[3:]
        lines += [(f"bash /{letter}/{rest}/tools", "bash <earned-green>/tools"),
                  (f"wsl /mnt/{letter}/{rest}/tools", "wsl <earned-green>/tools"),
                  (f"upper {str(root).upper()}", "upper <earned-green>")]
    return "\n".join(a for a, _ in lines) + "\n", "\n".join(b for _, b in lines) + "\n"


def converters(shell: str | None, box: Path) -> None:
    env = sandbox_env(box / "conv")
    home, temp = Path(env["HOME"]), Path(env["TEMP"])
    root = home / "src" / "Earned Green"
    text, want = sample(root, temp, home)
    got = {}
    probe = ("import json, os, sys; sys.path.insert(0, sys.argv[1]); import importlib; m = importlib.import_module(sys.argv[2]);"
             "t = open(sys.argv[3], encoding='utf-8').read();"
             "open(sys.argv[4], 'w', encoding='utf-8', newline='').write(m.portable_text(t, sys.argv[5]))")
    src = box / "sample.txt"
    src.write_text(text, encoding="utf-8", newline="")
    for label, folder, module in (("portable.py", ROOT / "awbp", "portable"), ("run_all.py", TESTS, "run_all"),
                                  ("knowledge.py", ROOT / "awbp", "knowledge")):
        out = box / f"out-{module}.txt"
        done = subprocess.run([sys.executable, "-B", "-c", probe, str(folder), module, str(src), str(out), str(root)],
                              env=env, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
        got[label] = out.read_text(encoding="utf-8") if out.is_file() else f"(no output) {done.stderr[-400:]}"
    if shell:
        out = box / "out-ps.txt"
        script = box / "conv.ps1"
        script.write_text(". $env:EG_T_HELPER\n$t = [IO.File]::ReadAllText($env:EG_T_IN)\n"
                          "[IO.File]::WriteAllText($env:EG_T_OUT, (ConvertTo-EGPortableText -Text $t -Root $env:EG_T_ROOT))\n",
                          encoding="utf-8-sig")
        done = run_ps(shell, script, cwd=box, env=dict(env, EG_T_HELPER=str(ROOT / "tools" / "_python.ps1"),
                                                         EG_T_IN=str(src), EG_T_OUT=str(out), EG_T_ROOT=str(root)))
        got["_python.ps1"] = out.read_text(encoding="utf-8") if out.is_file() else f"(no output) {done.stderr[-400:]}"
    for label, result in got.items():
        diff = [f"{a!r} -> {b!r}" for a, b in zip(result.splitlines(), want.splitlines()) if a != b]
        check(f"{label}: the portable converter writes the checkout, temp and home in their portable forms",
              result == want, "; ".join(diff[:6]) or result[-300:])


def release_gate_and_promote(shell: str, box: Path) -> None:
    sys.path.insert(0, str(TESTS))
    import test_org_promotion_gate as PG      # its sandbox fixtures: the real scripts beside stub children
    fx = PG.gate_fixture(box / "g")
    PG.set_state(fx)
    report_path = box / "gate-report.json"
    done = run_ps(shell, fx / "tools" / "release-gate.ps1", "-Mode", "promotion", "-OutputPath", str(report_path),
                  cwd=fx, env=sandbox_env(box / "gate-env"))
    text = report_path.read_text(encoding="utf-8-sig") if report_path.is_file() else ""
    try:
        parts = json.loads(text).get("parts_folder", "")
    except ValueError:
        parts = ""
    check("release-gate: the report is written", bool(text), done.stdout[-300:] + done.stderr[-300:])
    check("release-gate: parts_folder is <temp>/..., not the temp folder's path", parts.startswith("<temp>/"), parts)
    check("release-gate: the tokens read as themselves (<temp>, not Windows PowerShell's \\u003ctemp\\u003e)",
          "<temp>/" in text and "\\u003c" not in text.lower(), text[-200:])
    check("release-gate: the report names no machine path (checkout, temp, home, user)",
          not leaks(text, fx, box), ", ".join(leaks(text, fx, box))[:300])

    sb = PG.promote_fixture(box / "p")
    (sb / "gate-scenario.txt").write_text("pass", encoding="utf-8")
    done = run_ps(shell, sb / "tools" / "promote-candidate.ps1", "-Candidate", "test-candidate", "-Root", str(sb),
                  "-Approve", "-ApprovedBy", "test", cwd=sb, env=sandbox_env(box / "promote-env"))
    record_path = sb / "Runtime" / "releases" / "0.2.0-test" / "promotion-record.json"
    text = record_path.read_text(encoding="utf-8-sig") if record_path.is_file() else ""
    try:
        report = (json.loads(text).get("release_gate") or {}).get("report") or ""
    except ValueError:
        report = ""
    check("promote-candidate: the promotion record's release_gate.report is repo-relative (Evals/reports/<file>)",
          re.fullmatch(r"Evals/reports/[\w.-]+\.json", report) is not None and (sb / report).is_file(),
          f"{report!r} {done.stderr[-300:]}")
    check("promote-candidate: the promotion record names no machine path",
          bool(text) and not leaks(text, sb, box), ", ".join(leaks(text, sb, box))[:300])


LEAKY_SUITE = '''import os, sys, tempfile
print("suite file", os.path.abspath(__file__))
print("suite temp", tempfile.gettempdir())
print("0 passed, 1 failed")
sys.exit(1)
'''


def run_all_json(box: Path) -> None:
    eg = box / "eg"
    (eg / "awbp" / "tests").mkdir(parents=True)
    shutil.copy2(TESTS / "run_all.py", eg / "awbp" / "tests" / "run_all.py")
    shutil.copy2(ROOT / "awbp" / "portable.py", eg / "awbp" / "portable.py")   # run_all's conversion lives there
    (eg / "awbp" / "tests" / "test_leaky.py").write_text(LEAKY_SUITE, encoding="utf-8")
    out = box / "run-all.json"
    env = sandbox_env(box / "runall-env")
    done = subprocess.run([sys.executable, "-B", str(eg / "awbp" / "tests" / "run_all.py"), "--no-knowledge",
                           "--no-tracked", "--jobs", "1", "--json", str(out)], cwd=box, env=env,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
    text = out.read_text(encoding="utf-8") if out.is_file() else ""
    try:
        data = json.loads(text)
    except ValueError:
        data = {}
    check("run_all --json: the report is written and the leaky suite ran (its row fails)",
          any(r.get("name") == "test_leaky.py" and r.get("status") == "FAIL" for r in data.get("rows", [])),
          done.stdout[-300:] + done.stderr[-300:])
    check("run_all --json: root is <earned-green> and temp is <temp>",
          data.get("root") == "<earned-green>" and data.get("temp") == "<temp>",
          f"root {data.get('root')!r} temp {data.get('temp')!r}")
    check("run_all --json: no row names a machine path (a failing suite's tail included)",
          bool(text) and not leaks(text, eg, box, env["TEMP"]), ", ".join(leaks(text, eg, box, env["TEMP"]))[:300])


def knowledge_round(box: Path) -> None:
    sys.path.insert(0, str(TESTS))
    sys.path.insert(0, str(ROOT / "awbp"))
    import test_org_knowledge_round as KR      # its fixture repository (never the real cards)
    import knowledge as K
    try:
        repo = KR.make_repo("machine-paths")
        out = box / "round"
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = K.main(["round", "--out", str(out), "--slices", "2"], repo=repo)
        files = sorted(p for p in out.rglob("*") if p.is_file()) if out.is_dir() else []
        check("knowledge round: writes the work list, snapshot, ROUND.md and briefs",
              code == 0 and len(files) >= 4, f"exit {code}, {len(files)} files: {buf.getvalue()[-300:]}")
        bad = []
        for f in files:
            text = f.read_text(encoding="utf-8")
            found = leaks(text, repo, out, box, KR.SCRATCH, sys.executable)
            if found:
                bad.append(f"{f.name}: {', '.join(found)[:120]}")
        check("knowledge round: no written file names the checkout, the round folder, temp, home or the interpreter",
              bool(files) and not bad, "; ".join(bad[:4]))
        summary = (out / "ROUND.md").read_text(encoding="utf-8") if (out / "ROUND.md").is_file() else ""
        check("knowledge round: ROUND.md names the checkout as <earned-green> and the folder as <temp>/...",
              "<earned-green>" in summary and f"<temp>/" in summary, summary[:300])
    finally:
        shutil.rmtree(KR.SCRATCH, ignore_errors=True)


def platform_portability(shell: str, box: Path) -> None:
    env = sandbox_env(box / "port-env")
    tree = Path(env["TEMP"]) / "scan-tree"
    (tree / "Evals").mkdir(parents=True)
    (tree / "Evals" / "ok.ps1").write_text("Write-Output 'fine'\n", encoding="utf-8")
    out = box / "portability.json"
    run_ps(shell, ROOT / "Evals" / "tools" / "check-platform-portability.ps1", "-Root", str(tree),
           "-OutputPath", str(out), cwd=box, env=env)
    text = out.read_text(encoding="utf-8-sig") if out.is_file() else ""
    try:
        root = json.loads(text).get("root", "")
    except ValueError:
        root = ""
    check("check-platform-portability: root is portable (<temp>/scan-tree for a tree in the temp folder)",
          re.fullmatch(r"<temp>[\\/]scan-tree", root) is not None, repr(root))
    check("check-platform-portability: the report names no machine path",
          bool(text) and not leaks(text, tree, box), ", ".join(leaks(text, tree, box))[:300])


def report_writers_use_the_converter() -> None:
    missing = [rel for rel in REPORT_WRITERS
               if "ConvertTo-EGPortableText" not in (ROOT / rel).read_text(encoding="utf-8", errors="replace")]
    check("every Evals/tools report writer kept as evidence passes its report through ConvertTo-EGPortableText",
          not missing, ", ".join(missing))


# ── part 2: the scan ────────────────────────────────────────────────────────────────────────────

def read_text(path: Path) -> str:
    data = path.read_bytes()
    text = data.decode("utf-8", errors="replace")
    if b"\x00" in data[:4096]:
        for enc in ("utf-16-le", "utf-16-be"):
            text += "\n" + data.decode(enc, errors="replace")
    return text


def other_homes(rel: str, text: str, root: Path | None = None) -> list[str]:
    """Absolute home folders of any user that `text` (the file `rel`) names, unless the file is vendored."""
    vendored = "node_modules/" in f"/{rel}" or foreign_upstream(rel, root)
    if vendored or not (Path(rel).suffix.lower() in TEXT_SUFFIXES or Path(rel).name.startswith(".")):
        return []
    found = []
    for match in HOME_RX.finditer(text):
        name = match.group(1).strip()
        if text[match.end():match.end() + 2] in ("\\u", "\\U"):
            continue                  # a fixture name written with an escape (józef), not a real folder
        if (name.lower() not in {u.lower() for u in FIXTURE_USERS | PRODUCT_ACCOUNTS}
                and not name.startswith(("<", "$", "%", "{", "."))):
            found.append(f"{rel}:{text[:match.start()].count(chr(10)) + 1} {match.group(0)[:60]}")
    return found


def foreign_fixture_exclusion_is_narrow(box: Path) -> None:
    """The foreign fixture exclusion skips only upstream code in a fixture with a provenance record."""
    fixture = box / "Evals" / "fixtures" / "foreign-demo-1"
    (fixture / "hidden").mkdir(parents=True)
    text = "path = '/home/" + "realdev/project/x'\n"   # joined at run time, so this file names no home folder
    up = "Evals/fixtures/foreign-demo-1/public/tests/test_x.py"
    check("foreign fixture: without a provenance record, upstream-looking code is still scanned",
          bool(other_homes(up, text, box)))
    (fixture / "hidden" / "task-provenance.json").write_text('{"repo": "someone/demo"}', encoding="utf-8")
    check("foreign fixture: the upstream parent tree, reference and fix tests are held to the first rule only",
          all(not other_homes(f"Evals/fixtures/foreign-demo-1/{p}", text, box)
              for p in ("public/tests/test_x.py", "hidden/reference/src/x.py", "hidden/tests-overlay/tests/t.py")))
    ours = ["Evals/fixtures/foreign-demo-1/hidden/grade.py", "Evals/fixtures/foreign-demo-1/hidden/grader-config.json",
            "Evals/fixtures/foreign-demo-1/public/.eg-fixture/run_tests.py", "Evals/fixtures/foreign-demo-1/hidden/x.md",
            "Evals/fixtures/other-fixture/public/tests/test_x.py", "Evals/fixtures/foreign-demo-1x/public/a.py",
            "workstreams/demo/outcome-measurement/s0/grader-image/Dockerfile", "awbp/foreign-demo-1/public/a.py"]
    caught = [p for p in ours if other_homes(p, text, box)]
    check("foreign fixture: a real home folder in the fixture's own files or anywhere else is still caught",
          len(caught) == len(ours), f"caught {len(caught)} of {len(ours)}: missed "
          + ", ".join(sorted(set(ours) - set(caught))))


def login_matches_whole_words() -> None:
    for text, hit in (("c:/users/someone/src", True), ("by someone on 5 may", True), ("someone_laptop", True),
                      ("someone-pc", True), ("approved by a someoneson", False), ("xsomeone", False), ("someone2", True), (r"line\nsomeone ran it", True),
                      ("%5cusers%5csomeone", True), (r"\u005csomeone", True), ("lonesomeone", False)):
        check(f"the login name someone is {'found' if hit else 'not found'} in {text!r}", (marker_at(text, "someone") >= 0) is hit)
    check("a home folder is found wherever it stands", marker_at("see c:/users/someone/src", "C:/Users/someone") >= 0)


def scan() -> None:
    files = shipped_files()
    check("the scan covers every shipped file: code, docs, cards, Stable, setup, tests AND the records",
          all(any(f.startswith(p) for f in files) for p in ("awbp/", "Knowledge/", "workstreams/", "Evals/reports/",
                                                          "Research/candidate-packages/", "Runtime/releases/"))
          and "README.md" in files, f"{len(files)} files")
    markers = machine_markers()
    own, foreign = [], []
    for rel in files:
        if external_review_output(rel):
            continue
        try:
            text = read_text(ROOT / rel)
        except OSError:
            continue
        lower = text.lower()
        for marker in markers:
            at = marker_at(lower, marker)
            if at >= 0:
                line = lower[:at].count("\n") + 1
                own.append(f"{rel}:{line} names this machine ({'the user name' if os.sep not in marker and '/' not in marker else 'the home folder'})")
                break
        foreign += other_homes(rel, text)
    check("no shipped file names this machine's home folder or user name", not own,
          f"{len(own)} files: " + "; ".join(own[:15]))
    check("no shipped file names any user's absolute home folder (use Path.home(), ~ or a placeholder)",
          not foreign, f"{len(foreign)}: " + "; ".join(foreign[:15]))


def main() -> int:
    shell = powershell()
    box = Path(tempfile.mkdtemp(prefix="eg-mpath-"))
    try:
        for step in (lambda: converters(shell, box / "c"), lambda: run_all_json(box / "r"),
                     lambda: knowledge_round(box / "k"), report_writers_use_the_converter,
                     lambda: foreign_fixture_exclusion_is_narrow(box / "ff"), external_review_exclusion_is_narrow,
                     *((lambda: release_gate_and_promote(shell, box / "g"),
                        lambda: platform_portability(shell, box / "pp")) if shell else ())):
            try:
                step()
            except Exception as exc:  # a writer test that crashes is a failure, never a pass
                check(f"writer test {getattr(step, '__name__', 'step')} ran", False, f"{type(exc).__name__}: {exc}")
        if not shell:
            print("SKIP: no PowerShell (powershell or pwsh) on PATH; the PowerShell writers were not run")
    finally:
        shutil.rmtree(box, ignore_errors=True)
    login_matches_whole_words()
    scan()
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
