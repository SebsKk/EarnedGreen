#!/usr/bin/env python3
"""I1 (owner decision 2026-09-29): Earned Green's CLI installs org-wide as an EDITABLE tool
from a clone (`uv tool install -e <clone>` or `pipx install -e <clone>`), and awbp prints a
plain `awbp` only when the `awbp` a shell would run is that install of THIS checkout.

A non-editable install would cut the tool off from Knowledge/, Core/ and the rest of the
checkout, so the package ships one shim module and nothing else, and the runnable-path form
(python -B <checkout>/awbp/awbp.py) stays the fallback everywhere.

  1. pyproject.toml: earned-green, the version read from Runtime/stable/manifest.json,
     Python >= 3.11, no dependencies, one console script `awbp` -> the shim; only the shim's
     folder is shipped or put on sys.path.
  2. The shim runs awbp/awbp.py of the checkout it sits in, from any folder.
  3. eg_paths.cli_command / cli_command_powershell print `awbp ...` only when the first
     `awbp` on PATH is a launcher whose environment holds an editable earned-green install
     of this checkout (direct_url.json), read from files, never by running it. A fake `awbp`
     that points at another checkout, a non-editable install, a launcher that is not a
     Python entry point, and an `awbp` shadowed by another one earlier on PATH all keep the
     runnable-path form. The launchers are modelled on the real ones measured on 2026-09-29
     (pip/distlib: `#!<python>` before the zip; uv and pipx on Windows: the path in a PE
     resource; POSIX: a shebang, or `'''exec' '<python>'` when the path has a space).
  4. awbp's printed next step and eg_status's `cli` follow it.
  5. Setup/install.md gives the editable commands and the fallback, and no other install.

The real PATH is never read for a verdict: every case sets PATH to sandbox folders.

    python -B awbp/tests/test_org_installable_cli.py
"""
from __future__ import annotations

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
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))
SANDBOX = Path(tempfile.mkdtemp(prefix="i1-installable-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ["HOME"] = os.environ["USERPROFILE"] = str(SANDBOX / "home")
os.environ["AWBP_SHELL"] = "cmd" if os.name == "nt" else "posix"
os.environ.pop("AWBP_CLI_FORM", None)   # a runner may pin the path form for other suites; this one tests both
WINDOWS = os.name == "nt"
REAL_PATH = os.environ.get("PATH", "")

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail and not condition else ''}")


def release() -> str:
    return json.loads((ROOT / "Runtime" / "stable" / "manifest.json").read_text(encoding="utf-8-sig"))["release"]


# ── fake installs, shaped like the real launchers ────────────────────────────
def fake_install(base: Path, points_at: Path, style: str, editable: bool = True, copy_to_bin: bool = False) -> Path:
    """A venv holding an earned-green dist-info whose direct_url.json names `points_at`, and an
    `awbp` launcher in `style`. Returns the folder to put on PATH."""
    venv = base / "tool env ł" if style in ("sh-exec", "distlib-quoted") else base / "venv"
    scripts = venv / ("Scripts" if WINDOWS else "bin")
    site = venv / "Lib" / "site-packages" if WINDOWS else venv / "lib" / "python3.11" / "site-packages"
    scripts.mkdir(parents=True)
    site.mkdir(parents=True)
    (venv / "pyvenv.cfg").write_text("home = somewhere\n", encoding="utf-8")
    python = scripts / ("python.exe" if WINDOWS else "python")
    python.write_bytes(b"")
    dist = site / f"earned_green-{release()}.dist-info"
    dist.mkdir()
    (dist / "direct_url.json").write_text(json.dumps({"url": points_at.resolve().as_uri(),
                                                      "dir_info": {"editable": editable}}), encoding="utf-8")
    (dist / "entry_points.txt").write_text("[console_scripts]\nawbp = earned_green_cli:main\n", encoding="utf-8")
    body = b"import sys\nfrom earned_green_cli import main\nsys.exit(main())\n"
    py = str(python).encode("utf-8")
    if style == "distlib":
        data = b"MZ" + b"\x00" * 4000 + b"#!" + py + b"\n\r\nPK\x03\x04" + body + b"PK\x05\x06" + b"\x00" * 18
    elif style == "distlib-quoted":
        data = b"MZ" + b"\x00" * 4000 + b'#!"' + py + b'"\n\r\nPK\x03\x04' + body + b"PK\x05\x06" + b"\x00" * 18
    elif style == "uv-resource":
        data = (b"MZ" + b"\x00" * 3000 + b"\x98\x13\x01\x00" + py + b"PK\x03\x04\n\x00__main__.py#!" + py + b"\n"
                + body + b"</assembly>\n" + b"\x00" * 2000)
    elif style == "not-python":
        data = b"MZ" + b"\x00" * 3000 + b"a native awbp that is no Python entry point" + b"\x00" * 100
    elif style == "shebang":
        data = b"#!" + py + b"\n" + body
    elif style == "sh-exec":
        data = b"#!/bin/sh\n'''exec' '" + py + b"' \"$0\" \"$@\"\n' '''\n" + body
    else:
        raise ValueError(style)
    launcher = scripts / ("awbp.exe" if WINDOWS else "awbp")
    launcher.write_bytes(data)
    launcher.chmod(0o755)
    if not copy_to_bin:
        return scripts
    bin_dir = base / "bin"
    bin_dir.mkdir()
    target = bin_dir / launcher.name
    if WINDOWS:
        shutil.copy2(launcher, target)          # uv and pipx copy the launcher on Windows
    else:
        target.symlink_to(launcher)              # and link it elsewhere
    return bin_dir


def fake_checkout(where: Path) -> Path:
    (where / "Runtime" / "stable").mkdir(parents=True)
    shutil.copy2(ROOT / "Runtime" / "stable" / "manifest.json", where / "Runtime" / "stable" / "manifest.json")
    return where


def with_path(folders: list[Path]):
    """Run eg_paths with PATH set to exactly these sandbox folders."""
    import eg_paths

    class Scope:
        def __enter__(self):
            os.environ["PATH"] = os.pathsep.join(str(f) for f in folders)
            return eg_paths

        def __exit__(self, *exc):
            os.environ["PATH"] = REAL_PATH
    return Scope()


def is_runnable_path_form(line: str) -> bool:
    """python -B <this checkout>/awbp/awbp.py ..., never a bare awbp."""
    return "-B" in line.split() and "awbp.py" in line and not line.startswith("awbp")


# ── 1. pyproject.toml ────────────────────────────────────────────────────────
def test_pyproject() -> None:
    import tomllib

    path = ROOT / "pyproject.toml"
    check("1: pyproject.toml exists at the checkout root", path.is_file())
    if not path.is_file():
        return
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    project = data.get("project", {})
    check("1: the distribution is earned-green", project.get("name") == "earned-green", project.get("name"))
    check("1: requires-python >=3.11", project.get("requires-python") == ">=3.11", project.get("requires-python"))
    check("1: no dependencies", not project.get("dependencies"), project.get("dependencies"))
    check("1: one console script, awbp -> the shim's main",
          project.get("scripts") == {"awbp": "earned_green_cli:main"}, project.get("scripts"))
    check("1: the version is dynamic, not a second copy", "version" not in project
          and "version" in project.get("dynamic", []), project)
    version = data.get("tool", {}).get("hatch", {}).get("version", {})
    source = ROOT / str(version.get("path", ""))
    match = re.search(version.get("pattern", "(?!)"), source.read_text(encoding="utf-8")) if source.is_file() else None
    check("1: the version is read from Runtime/stable/manifest.json's release",
          version.get("path") == "Runtime/stable/manifest.json" and match is not None
          and match.group("version") == release(), version)
    wheel = data.get("tool", {}).get("hatch", {}).get("build", {}).get("targets", {}).get("wheel", {})
    check("1: only the shim's folder is shipped and put on sys.path (no awbp module leaks into an env)",
          wheel.get("only-include") == ["awbp/entry"] and wheel.get("sources") == ["awbp/entry"]
          and wheel.get("dev-mode-dirs") == ["awbp/entry"], wheel)
    shipped = sorted(p.name for p in (ROOT / "awbp" / "entry").glob("*.py"))
    check("1: the shim folder holds the shim alone", shipped == ["earned_green_cli.py"], shipped)
    backend = data.get("build-system", {})
    check("1: built by hatchling (writes no egg-info into the checkout)",
          backend.get("build-backend") == "hatchling.build", backend)


def AWBP_COPY_ENTRY() -> Path:
    """A copy of the checkout's awbp/ and Runtime/stable (what --version reads) with the shim, for a run without -B."""
    copy = SANDBOX / "copy"
    if not copy.exists():
        shutil.copytree(AWBP, copy / "awbp", ignore=shutil.ignore_patterns("__pycache__", "tests"))
        fake_checkout(copy)
    return copy / "awbp" / "entry"


# ── 2. the shim ──────────────────────────────────────────────────────────────
def test_shim() -> None:
    foreign = SANDBOX / "foreign folder"
    foreign.mkdir()
    code = ("import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); "
            "import earned_green_cli as m; sys.argv = ['awbp', *sys.argv[2:]]; m.main()")
    done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "awbp" / "entry"), "--version"], cwd=foreign,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("2: the shim runs awbp --version of this checkout from a foreign folder",
          done.returncode == 0 and done.stdout.strip() == f"awbp {release()} (the Earned Green release in "
          "Runtime/stable/manifest.json)", (done.returncode, done.stdout, done.stderr[-400:]))
    done = subprocess.run([sys.executable, "-B", "-c", code, str(ROOT / "awbp" / "entry"), "--bogus"], cwd=foreign,
                          capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    check("2: ... and passes awbp's exit code through (a usage error is not 0)", done.returncode != 0,
          (done.returncode, done.stderr[-300:]))
    # The console script imports the shim before any of its code runs, so the shim's own cache can be
    # written (git-ignored, like awbp/__main__.py's); awbp's modules then run as under -B.
    done = subprocess.run([sys.executable, "-c", code.replace("sys.path.insert(0, sys.argv[1]); ", "sys.path.insert(0, "
                           "sys.argv[1]); sys.dont_write_bytecode = False; "), str(AWBP_COPY_ENTRY()), "--version"],
                          cwd=foreign, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=120)
    written = sorted(p.relative_to(SANDBOX).as_posix() for p in (SANDBOX / "copy").rglob("*.pyc")
                     if p.parent.parent.name != "entry")
    check("2: run the way a console script runs it (no -B), awbp's modules write no bytecode",
          done.returncode == 0 and not written, (done.returncode, written[:5], done.stderr[-300:]))


# ── 3. eg_paths ──────────────────────────────────────────────────────────────
def test_cli_command_branches() -> None:
    styles = ["distlib", "distlib-quoted", "uv-resource"] if WINDOWS else ["shebang", "sh-exec"]
    for n, style in enumerate(styles):
        for copied in (False, True):
            folder = fake_install(SANDBOX / f"here-{n}-{int(copied)}", ROOT, style, copy_to_bin=copied)
            with with_path([folder]) as eg:
                line, ps = eg.cli_command("status"), eg.cli_command_powershell("status")
                args = eg.cli_command("--workspace", str(SANDBOX / "a b"), "task", "x y")
            where = "copied/linked into another folder" if copied else "in the tool's venv"
            check(f"3: {style} launcher {where} running THIS checkout: cli_command is plain awbp",
                  line == "awbp status" and ps == "awbp status", (line, ps))
            check(f"3: {style} ({where}): arguments keep their quoting after awbp",
                  args.startswith("awbp --workspace ") and args.endswith(" task \"x y\"" if WINDOWS
                                                                         else " task 'x y'"), args)

    elsewhere = fake_checkout(SANDBOX / "another checkout")
    style = styles[0]
    cases = {
        "a fake awbp whose install points at another checkout": fake_install(SANDBOX / "else", elsewhere, style),
        "a fake awbp copied elsewhere pointing at another checkout":
            fake_install(SANDBOX / "else-bin", elsewhere, style, copy_to_bin=True),
        "a NON-editable install of this checkout": fake_install(SANDBOX / "noedit", ROOT, style, editable=False),
        "an awbp that is no Python entry point": fake_install(SANDBOX / "native", ROOT, "not-python")
        if WINDOWS else fake_install(SANDBOX / "native", ROOT, "shebang"),
    }
    if not WINDOWS:   # a POSIX launcher whose interpreter is missing is no install of anything
        native = cases["an awbp that is no Python entry point"] / "awbp"
        native.write_bytes(b"#!/bin/sh\necho a native awbp\n")
    for label, folder in cases.items():
        with with_path([folder]) as eg:
            line, ps = eg.cli_command("status"), eg.cli_command_powershell("status")
        check(f"3: {label}: NOT used, the runnable-path form stays", is_runnable_path_form(line)
              and "awbp.py" in ps and not ps.startswith("awbp "), (line, ps))

    here = fake_install(SANDBOX / "shadowed-here", ROOT, style)
    with with_path([cases["a fake awbp whose install points at another checkout"], here]) as eg:
        line = eg.cli_command("status")
    check("3: an awbp of this checkout shadowed by another one earlier on PATH is not used (the shell runs the first)",
          is_runnable_path_form(line), line)
    empty = SANDBOX / "empty"
    empty.mkdir()
    with with_path([empty]) as eg:
        line = eg.cli_command("status")
    check("3: no awbp on PATH: the runnable-path form (unchanged)", is_runnable_path_form(line), line)
    with with_path([here]) as eg:
        first = eg.cli_command()
    with with_path([empty]) as eg:
        second = eg.cli_command()
    check("3: the verdict follows PATH within one process (no stale cache)",
          first == "awbp" and is_runnable_path_form(second), (first, second))
    os.environ["AWBP_CLI_FORM"] = "path"
    try:
        with with_path([here]) as eg:
            pinned, pinned_ps = eg.cli_command("status"), eg.cli_command_powershell("status")
    finally:
        os.environ.pop("AWBP_CLI_FORM", None)
    check("3: AWBP_CLI_FORM=path keeps the runnable-path form even with this checkout installed (suites that pin it)",
          is_runnable_path_form(pinned) and is_runnable_path_form(pinned_ps.removeprefix("& ")), (pinned, pinned_ps))

    import eg_paths
    source = (AWBP / "eg_paths.py").read_text(encoding="utf-8")
    body = source[source.find("def _installed_here"):source.find("def cli_command(")]
    check("3: the install check reads files only (no subprocess)", "def _installed_here" in source
          and "subprocess" not in body, body[:200])
    check("3: eg_paths still imports no other awbp module", "import awbp" not in source and "import knowledge"
          not in source)
    del eg_paths


# ── 4. the printed next step and eg_status follow ────────────────────────────
def test_followers() -> None:
    here = fake_install(SANDBOX / "followers-here", ROOT, "distlib" if WINDOWS else "shebang")
    elsewhere = fake_install(SANDBOX / "followers-else", fake_checkout(SANDBOX / "followers checkout"),
                             "distlib" if WINDOWS else "shebang")
    ws = SANDBOX / "ws"
    ws.mkdir()
    code = ("import sys, json; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); import knowledge, "
            "mcp_server; from pathlib import Path; s = mcp_server.k_status(knowledge.Knowledge(Path(sys.argv[1]).parent),"
            " {}); print(json.dumps([s['cli'], s['cli_powershell']]))")
    for label, folder, expect_plain in (("installed here", here, True), ("installed elsewhere", elsewhere, False)):
        env = dict(os.environ, PATH=os.pathsep.join([str(folder), REAL_PATH]), NO_COLOR="1")
        env.pop("PYTHONPATH", None)
        done = subprocess.run([sys.executable, "-B", str(AWBP / "awbp.py"), "--workspace", str(ws), "status", "--json"],
                              cwd=SANDBOX, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=300)
        try:
            nxt = json.loads(done.stdout.strip().splitlines()[-1]).get("next_command") or ""
        except (ValueError, IndexError):
            nxt = ""
        if expect_plain:
            check(f"4: {label}: awbp status's next step is a plain awbp command", nxt.startswith("awbp "),
                  (nxt, done.stderr[-300:]))
        else:
            check(f"4: {label}: awbp status's next step keeps the runnable-path form",
                  "awbp.py" in nxt and not nxt.startswith("awbp "), (nxt, done.stderr[-300:]))
        done = subprocess.run([sys.executable, "-B", "-c", code, str(AWBP)], cwd=SANDBOX, env=env, capture_output=True,
                              text=True, encoding="utf-8", errors="replace", timeout=300)
        try:
            cli, cli_ps = json.loads(done.stdout.strip().splitlines()[-1])
        except (ValueError, IndexError):
            cli = cli_ps = ""
        if expect_plain:
            check(f"4: {label}: eg_status's cli and cli_powershell are plain awbp", cli == cli_ps == "awbp",
                  (cli, cli_ps, done.stderr[-300:]))
        else:
            check(f"4: {label}: eg_status's cli keeps the runnable-path form", "awbp.py" in cli and "awbp.py" in cli_ps,
                  (cli, cli_ps, done.stderr[-300:]))


# ── 5. the install page ──────────────────────────────────────────────────────
def test_install_page() -> None:
    page = ROOT / "Setup" / "install.md"
    check("5: Setup/install.md exists", page.is_file())
    if not page.is_file():
        return
    text = page.read_text(encoding="utf-8")
    for command in ("uv tool install -e", "pipx install -e", "python -B", "awbp/awbp.py", "awbp --version",
                    "uv tool uninstall earned-green", "pipx uninstall earned-green"):
        check(f"5: the page gives `{command}`", command in text)
    installs = re.findall(r"(?m)^\s*(?:uv tool|pipx|pip|python -m pip|uv pip)\s+install\b.*$", text)
    check("5: every install command on the page is editable", installs and all(" -e " in f" {line} " or "--editable"
                                                                                in line for line in installs), installs)
    check("5: no machine paths on the page", not re.search(r"[A-Za-z]:\\\\?Users|/home/\w|/Users/\w", text))
    check("5: no em or en dashes", "—" not in text and "–" not in text)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        for test in (test_pyproject, test_shim, test_cli_command_branches, test_followers, test_install_page):
            try:
                test()
            except Exception as error:  # noqa: BLE001 - a crash is a failed check, never an abort
                os.environ["PATH"] = REAL_PATH
                check(f"{test.__name__} ran without crashing", False, f"{type(error).__name__}: {error}")
    finally:
        shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
