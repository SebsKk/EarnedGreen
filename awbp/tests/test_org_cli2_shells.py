#!/usr/bin/env python3
"""P2 N3: every command awbp prints runs, exactly as printed, in the shell the agent has.

The runnable awbp command (eg_paths.cli_command, and so every next step awbp prints
and eg_status `cli`) used to be quoted for cmd.exe only (subprocess.list2cmdline):

  * an interpreter under a spaced folder (C:\\Program Files\\..., a venv under a spaced
    folder) made the line START with a quoted path, which Windows PowerShell and pwsh
    reject ("Unexpected token '-B'"): Codex's shell on Windows could not run it;
  * an interpreter with no space was printed bare with backslashes, which Git Bash and
    sh drop ("C:Users<name>AppData...python.exe: command not found").

This test builds what a user can have: a venv under a spaced, non-ASCII folder, an
Earned Green checkout under another, and a workspace under a third, then EXECUTES the
printed strings unchanged in every shell present here: cmd.exe, Windows PowerShell,
pwsh (when installed), Git Bash and its sh, and, for a POSIX build of the path, bash
and sh inside WSL. Where no one line can run everywhere (no 8.3 short name and no
python on PATH that is this interpreter: simulated, since 8.3 creation cannot be
turned off without administrator rights), the plain form must run in cmd.exe, Git
Bash and sh, the PowerShell form in PowerShell, and cli_command() must pick the one
for the shell that started it.

    python -B awbp/tests/test_org_cli2_shells.py
"""
from __future__ import annotations

import base64
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP_DIR = Path(__file__).resolve().parents[1]
ROOT = AWBP_DIR.parent
sys.path.insert(0, str(AWBP_DIR))
SANDBOX = Path(tempfile.mkdtemp(prefix="p2-shells-"))
os.environ["AWBP_ANCHOR_DIR"] = str(SANDBOX / "anchors")
os.environ.pop("AWBP_SHELL", None)

PASS, FAIL, NOTES = [], [], []
WINDOWS = os.name == "nt"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:900] if detail and not condition else ''}")


def decode(raw: bytes) -> str:
    for encoding in ("utf-8", "mbcs" if WINDOWS else "latin-1"):
        try:
            return raw.decode(encoding)
        except (UnicodeDecodeError, LookupError):
            pass
    return raw.decode("latin-1", errors="replace")


# ── the shells ────────────────────────────────────────────────────────────────
def git_bash_dir() -> Path | None:
    """Git for Windows' usr/bin (bash.exe, sh.exe); never System32\\bash.exe, which is WSL."""
    roots = []
    git = shutil.which("git")
    if git:
        here = Path(git).resolve().parent
        roots += [here.parent, here.parent.parent]
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), r"C:\Program Files"):
        if base:
            roots.append(Path(base) / "Git")
    for root in roots:
        if (root / "usr" / "bin" / "bash.exe").is_file():
            return root / "usr" / "bin"
    return None


def shells() -> dict:
    """name -> function(line) running `line` exactly as written; returns (exit, stdout, stderr)."""
    found = {}
    if WINDOWS:
        def run_cmd(line: str):
            # /s /c "<line>": cmd strips the outer quotes and runs the rest as typed.
            done = subprocess.run(f'cmd /d /s /c "{line}"', capture_output=True, timeout=300)
            return done.returncode, decode(done.stdout), decode(done.stderr)
        found["cmd"] = run_cmd
        for exe in ("powershell", "pwsh"):
            path = shutil.which(exe)
            if not path:
                continue

            def run_ps(line: str, path=path):
                # -EncodedCommand hands PowerShell's parser the line itself (no command-line
                # re-quoting on the way); `; exit $LASTEXITCODE` only reads the exit code.
                script = line + "\nexit $LASTEXITCODE\n"
                encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
                done = subprocess.run([path, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                                      capture_output=True, timeout=300)
                return done.returncode, decode(done.stdout), decode(done.stderr)
            found[exe] = run_ps
        usr_bin = git_bash_dir()
        for exe in ("bash", "sh"):
            if usr_bin and (usr_bin / f"{exe}.exe").is_file():
                def run_posix(line: str, path=str(usr_bin / f"{exe}.exe")):
                    done = subprocess.run([path], input=line.encode("utf-8"), capture_output=True, timeout=300)
                    return done.returncode, decode(done.stdout), decode(done.stderr)
                found[f"git-{exe}"] = run_posix
    else:
        for exe in ("bash", "sh", "dash", "zsh"):
            path = shutil.which(exe)
            if path:
                def run_posix(line: str, path=path):
                    done = subprocess.run([path], input=line.encode("utf-8"), capture_output=True, timeout=300)
                    return done.returncode, decode(done.stdout), decode(done.stderr)
                found[exe] = run_posix
        path = shutil.which("pwsh")
        if path:
            def run_pwsh(line: str, path=path):
                script = line + "\nexit $LASTEXITCODE\n"
                encoded = base64.b64encode(script.encode("utf-16-le")).decode("ascii")
                done = subprocess.run([path, "-NoProfile", "-NonInteractive", "-EncodedCommand", encoded],
                                      capture_output=True, timeout=300)
                return done.returncode, decode(done.stdout), decode(done.stderr)
            found["pwsh"] = run_pwsh
    return found


POWERSHELLS = ("powershell", "pwsh")


# ── the fixture: a venv, a checkout and a workspace under spaced, non-ASCII folders ──
HELPER = r'''
import json, os, sys
sys.dont_write_bytecode = True
awbp_dir, mode = sys.argv[1], sys.argv[2]
sys.path.insert(0, awbp_dir)
import eg_paths
if mode == "fallback":
    # No 8.3 short name and no python on PATH that is this interpreter.
    eg_paths._short_path = lambda path: None
    eg_paths._on_path = lambda name: None
out = {"executable": sys.executable}
if mode == "detect-fallback":
    sys.executable = sys.argv[3]          # a spaced interpreter, so no one line runs everywhere
    eg_paths._short_path = lambda path: None
    eg_paths._on_path = lambda name: None
    out["cli"] = eg_paths.cli_command("--version")
    out["forms"] = eg_paths.command_forms(eg_paths.cli_argv("--version"))
else:
    ws = sys.argv[3]
    out["version"] = eg_paths.cli_command("--version")
    out["init"] = eg_paths.cli_command("--workspace", ws, "init")
    if mode == "fallback":
        out["forms"] = eg_paths.command_forms(eg_paths.cli_argv("--workspace", ws, "init"))
print(json.dumps(out, ensure_ascii=True))
'''


def copy_checkout(target: Path) -> Path:
    """The parts of the checkout awbp init, status and --version read, under `target`."""
    ignore = shutil.ignore_patterns("__pycache__", "tests", "*.pyc")
    shutil.copytree(AWBP_DIR, target / "awbp", ignore=ignore)
    for part in ("Router", "Models", "Core"):
        if (ROOT / part).is_dir():
            shutil.copytree(ROOT / part, target / part, ignore=ignore)
    (target / "Runtime").mkdir(parents=True)
    shutil.copytree(ROOT / "Runtime" / "stable", target / "Runtime" / "stable")
    for extra in (ROOT / "Runtime").glob("*.json"):
        shutil.copyfile(extra, target / "Runtime" / extra.name)
    for part in (Path("Research", "knowledge-base"), Path("Research", "claims")):
        if (ROOT / part).is_dir():
            shutil.copytree(ROOT / part, target / part, ignore=ignore)
    return target / "awbp"


def workspace(path: Path) -> Path:
    (path / "tests").mkdir(parents=True, exist_ok=True)
    (path / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
    (path / "tests" / "test_mod.py").write_text(
        "import unittest\nimport mod\n\n\nclass T(unittest.TestCase):\n    def test_value(self):\n"
        "        self.assertEqual(mod.value(), 1)\n", encoding="utf-8")
    return path


def reset(ws: Path) -> None:
    shutil.rmtree(ws / ".agentic", ignore_errors=True)


def helper(python: str, awbp_dir: Path, mode: str, *rest: str, runner=None) -> dict:
    script = SANDBOX / "helper.py"
    script.write_text(HELPER, encoding="utf-8")
    if runner is None:
        done = subprocess.run([python, "-B", str(script), str(awbp_dir), mode, *rest], capture_output=True,
                              timeout=300)
        code, out, err = done.returncode, decode(done.stdout), decode(done.stderr)
    else:
        code, out, err = runner
    try:
        return json.loads(out.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"error": f"exit {code}: {out[-300:]} {err[-600:]}"}


def first_word(line: str) -> str:
    return line.split(" ", 1)[0]


def quote(path: object) -> str:
    """A path the test itself writes into a line (no $, %, !, ` or quote in these paths)."""
    return f'"{path}"' if WINDOWS else shlex.quote(str(path))


def plain_launcher() -> str | None:
    """This interpreter as a first word every shell reads, written by the test, not by eg_paths."""
    exe = sys.executable
    if WINDOWS:
        if " " in exe:
            import ctypes
            buffer = ctypes.create_unicode_buffer(1024)
            if ctypes.WinDLL("kernel32").GetShortPathNameW(exe, buffer, 1024):
                exe = buffer.value
        exe = exe.replace("\\", "/")
    return None if any(ch in exe for ch in " \"'$`%!") else exe


def test_host_interpreter() -> None:
    """The interpreter running this test, in the real checkout: the line Git Bash used to break."""
    import eg_paths
    line = eg_paths.cli_command("--version")
    head = first_word(line)
    check("host: the first word is not quoted (PowerShell)", not head.startswith(('"', "'", "&")), line)
    check("host: the first word holds no backslash (Git Bash and sh drop them)", "\\" not in head, line)
    resolved = head if os.path.isabs(head) else shutil.which(head)
    check("host: the first word is this interpreter",
          bool(resolved) and os.path.isfile(resolved) and os.path.samefile(resolved, sys.executable), (line, resolved))
    for name, run in SHELLS.items():
        code, out, err = run(line)
        check(f"host: `{line}` runs unchanged in {name}", code == 0 and out.strip().startswith("awbp "),
              f"exit {code} {out[-200:]} {err[-400:]}")


def run_everywhere(label: str, line: str, ws: Path, only: tuple[str, ...] | None = None) -> None:
    """Execute `line` (an `init` in `ws`) in each shell: it must run and write ws/.agentic/project.json."""
    for name, run in SHELLS.items():
        if only is not None and name not in only:
            continue
        reset(ws)
        code, out, err = run(line)
        wrote = (ws / ".agentic" / "project.json").is_file()
        check(f"{label}: runs unchanged in {name} (init wrote .agentic/project.json in the spaced, non-ASCII "
              f"workspace)", code == 0 and wrote, f"{line}\n  exit {code} wrote={wrote} {out[-300:]} {err[-500:]}")


def test_spaced_venv() -> None:
    if not WINDOWS:
        NOTES.append("spaced venv on this POSIX host: covered by test_posix_build via the host's own shells")
    base = SANDBOX / "pört tést ż"
    venv = base / "py env ł" / "venv"
    done = subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(venv)], capture_output=True,
                          timeout=300)
    python = venv / ("Scripts/python.exe" if WINDOWS else "bin/python")
    if done.returncode != 0 or not python.is_file():
        check("fixture: a venv under a spaced, non-ASCII folder", False, decode(done.stderr)[-400:])
        return
    awbp_dir = copy_checkout(base / "Earned Green ż kopia")
    ws = workspace(base / "work spące ż")

    real = helper(str(python), awbp_dir, "real", str(ws))
    check("venv: eg_paths answers under the venv interpreter", "init" in real, real)
    if "init" not in real:
        return
    if WINDOWS:
        # Windows PowerShell rejects a line that STARTS with a quoted path, so on Windows the
        # first word must be space-free (a bare python on PATH, an 8.3 short path).
        head = first_word(real["init"])
        check("venv: the first word is not quoted and holds no backslash",
              not head.startswith(('"', "'", "&")) and "\\" not in head, real["init"])
        check("venv: the first word is the venv's interpreter, not another python",
              os.path.isfile(head) and os.path.samefile(head, python) if os.path.isabs(head)
              else bool(shutil.which(head)) and os.path.samefile(shutil.which(head), python), (head, str(python)))
    else:
        # POSIX has no short names: a spaced interpreter path is quoted, which sh and bash run
        # as written (proved by the shell loop below). What must hold is that it is the venv's own.
        head = shlex.split(real["init"])[0]
        check("venv (POSIX): the first word, parsed as sh does, is the venv's interpreter",
              os.path.isfile(head) and os.path.samefile(head, python), (head, str(python)))
    for name, run in SHELLS.items():
        code, out, err = run(real["version"])
        check(f"venv: `--version` runs unchanged in {name}", code == 0 and out.strip().startswith("awbp "),
              f"{real['version']}\n  exit {code} {out[-200:]} {err[-400:]}")
    run_everywhere("venv: the printed init", real["init"], ws)

    # awbp's OWN printed next step, from a status --json run by that venv elsewhere.
    reset(ws)
    status = subprocess.run([str(python), "-B", str(awbp_dir / "awbp.py"), "--workspace", str(ws), "status",
                             "--json"], capture_output=True, cwd=SANDBOX, timeout=300)
    try:
        next_command = json.loads(decode(status.stdout).strip().splitlines()[-1]).get("next_command")
    except (ValueError, IndexError):
        next_command = None
    check("venv: status --json names init as the next command", bool(next_command) and next_command.endswith("init"),
          decode(status.stdout)[-300:] + decode(status.stderr)[-300:])
    if next_command:
        run_everywhere("venv: status's next_command", next_command, ws)

    # No line runs everywhere: the plain form and the PowerShell form, each in its shells.
    fallback = helper(str(python), awbp_dir, "fallback", str(ws))
    forms = fallback.get("forms") or {}
    check("fallback: command_forms says no one line runs everywhere", forms.get("universal") is False, fallback)
    if forms:
        check("fallback: the PowerShell form is the plain form behind the call operator",
              forms.get("powershell") == "& " + forms.get("plain", ""), forms)
        plain_shells = tuple(name for name in SHELLS if name not in POWERSHELLS)
        run_everywhere("fallback: the plain form", forms["plain"], ws, only=plain_shells)
        run_everywhere("fallback: the PowerShell form", forms["powershell"], ws, only=POWERSHELLS)
        # cli_command() picks the form for the shell that started this process. The
        # helper is launched by an interpreter word the test writes itself.
        launcher = plain_launcher()
        if launcher is None:
            NOTES.append("this interpreter's path needs quoting and has no short name: the shell choice was not "
                         "executed here")
        for name, run in SHELLS.items() if launcher else ():
            line = " ".join([launcher, "-B", quote(SANDBOX / "helper.py"), quote(awbp_dir), "detect-fallback",
                             quote(python)])
            code, out, err = run(line)
            got = helper("", awbp_dir, "", runner=(code, out, err))
            kind = "powershell" if name in POWERSHELLS else "plain"
            expected = (got.get("forms") or {}).get(kind)
            check(f"fallback: started from {name}, cli_command() prints the {kind} form",
                  bool(expected) and got.get("cli") == expected, (line, got, err[-300:]))
    os.environ["AWBP_SHELL"] = "powershell"
    try:
        import eg_paths
        real_short, real_on_path = eg_paths._short_path, eg_paths._on_path
        eg_paths._short_path = lambda path: None
        eg_paths._on_path = lambda name: None
        saved = sys.executable
        sys.executable = str(python)
        try:
            forced = eg_paths.cli_command("--version")
            forced_ps = eg_paths.cli_command_powershell("--version")
            os.environ["AWBP_SHELL"] = "cmd"
            forced_cmd = eg_paths.cli_command("--version")
        finally:
            sys.executable = saved
            eg_paths._short_path, eg_paths._on_path = real_short, real_on_path
        check("AWBP_SHELL=powershell: cli_command() is the PowerShell form", forced.startswith("& ") and forced == forced_ps,
              (forced, forced_ps))
        check("AWBP_SHELL=cmd: cli_command() is the plain form", not forced_cmd.startswith("& ") and forced_cmd == forced[2:],
              (forced_cmd, forced))
    except AttributeError as error:
        check("eg_paths offers cli_command_powershell and the AWBP_SHELL choice", False, error)
    finally:
        os.environ.pop("AWBP_SHELL", None)


# ── a POSIX build of the path: WSL ────────────────────────────────────────────
WSL_SCRIPT = r'''
set -e
base="$(mktemp -d)/p2 tést ż"
mkdir -p "$base/py env ł"
python3 -m venv --without-pip "$base/py env ł/venv" >/dev/null 2>&1 || { echo "NOVENV"; exit 0; }
py="$base/py env ł/venv/bin/python"
awbp_dir="$1"
line=$("$py" -B -c 'import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); import eg_paths; print(eg_paths.cli_command("--version"))' "$awbp_dir")
echo "LINE:$line"
for shell in bash sh dash; do
  if command -v "$shell" >/dev/null 2>&1; then
    printf '%s\n' "$line" | "$shell" >/tmp/p2-out.txt 2>&1 && echo "RUN:$shell:$(head -c 80 /tmp/p2-out.txt)" || echo "FAILED:$shell:$(head -c 200 /tmp/p2-out.txt)"
  fi
done
active=$(PATH="$base/py env ł/venv/bin:$PATH" "$py" -B -c 'import sys; sys.dont_write_bytecode = True; sys.path.insert(0, sys.argv[1]); import eg_paths; print(eg_paths.cli_command("--version"))' "$awbp_dir")
echo "ACTIVE:$active"
for shell in bash sh; do
  printf '%s\n' "$active" | PATH="$base/py env ł/venv/bin:$PATH" "$shell" >/tmp/p2-out.txt 2>&1 && echo "RUNACTIVE:$shell:$(head -c 80 /tmp/p2-out.txt)" || echo "FAILEDACTIVE:$shell:$(head -c 200 /tmp/p2-out.txt)"
done
rm -rf "$(dirname "$base")"
'''


def test_posix_build() -> None:
    if not WINDOWS:
        return
    wsl = shutil.which("wsl")
    if not wsl:
        NOTES.append("no WSL: the POSIX build was not executed here")
        return
    try:
        probe = subprocess.run([wsl, "-e", "python3", "-c", "import sys; print(sys.version_info >= (3, 11))"],
                               capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired) as error:
        NOTES.append(f"WSL did not answer ({error}): the POSIX build was not executed here")
        return
    if decode(probe.stdout).strip() != "True":
        NOTES.append("WSL has no python3 3.11+: the POSIX build was not executed here")
        return
    base = SANDBOX / "wsl kopia ż"
    awbp_dir = copy_checkout(base / "Earned Green ż")
    mount = subprocess.run([wsl, "-e", "wslpath", "-a", str(awbp_dir).replace("\\", "/")], capture_output=True,
                           timeout=120)
    posix_dir = decode(mount.stdout).strip()
    done = subprocess.run([wsl, "-e", "bash", "-s", "--", posix_dir], input=WSL_SCRIPT.encode("utf-8"),
                          capture_output=True, timeout=600)
    text = decode(done.stdout)
    if "NOVENV" in text:
        NOTES.append("WSL python3 cannot make a venv: the POSIX build was not executed here")
        return
    line = next((row[5:] for row in text.splitlines() if row.startswith("LINE:")), "")
    check("wsl: eg_paths printed a POSIX line for a spaced, non-ASCII venv", bool(line), text[-400:] + decode(done.stderr)[-400:])
    ran = [row for row in text.splitlines() if row.startswith("RUN:")]
    failed = [row for row in text.splitlines() if row.startswith("FAILED:")]
    check("wsl: that line runs unchanged in bash and sh inside WSL", len(ran) >= 2 and not failed
          and all("awbp " in row for row in ran), (line, ran, failed))
    active = next((row[7:] for row in text.splitlines() if row.startswith("ACTIVE:")), "")
    check("wsl: with the venv on PATH the first word is a bare python3", active.split(" ", 1)[0] in ("python3", "python"),
          active)
    ran = [row for row in text.splitlines() if row.startswith("RUNACTIVE:")]
    failed = [row for row in text.splitlines() if row.startswith("FAILEDACTIVE:")]
    check("wsl: the bare form runs unchanged in bash and sh", len(ran) == 2 and not failed, (active, ran, failed))


def test_quoting_rules() -> None:
    """In-process: the forms, and what makes a word impossible to write for every shell."""
    import eg_paths
    try:
        forms = eg_paths.command_forms
    except AttributeError as error:
        check("eg_paths.command_forms exists", False, error)
        return
    fake = r"C:\Program Files\Python 3\python.exe" if WINDOWS else "/opt/py thon/bin/python3"
    got = forms([fake, "-B", "script.py", "a b"])
    check("a spaced interpreter with no short name and not on PATH: not universal", got["universal"] is False, got)
    check("its plain form starts with the quoted interpreter", got["plain"].startswith(('"', "'")), got)
    check("its PowerShell form is `& ` + the plain form", got["powershell"] == "& " + got["plain"], got)
    got = forms(["python", "-B", "C:\\x y\\awbp.py" if WINDOWS else "/x y/awbp.py", "--workspace",
                 "C:\\repo\\a" if WINDOWS else "/repo/a", "task", "--finish"])
    check("a bare interpreter and plain paths: one universal line", got["universal"] is True
          and got["plain"] == got["powershell"], got)
    if WINDOWS:
        check("a backslash path is double-quoted even without a space (Git Bash)", '"C:\\repo\\a"' in got["plain"], got)
        dollar = forms(["python", "-B", "C:\\x$y\\awbp.py"])
        check("a word holding $ cannot be written for every shell: not universal", dollar["universal"] is False, dollar)
        check("... and PowerShell gets it single-quoted", "'C:\\x$y\\awbp.py'" in dollar["powershell"], dollar)
    else:
        check("a spaced path is single-quoted", "'/x y/awbp.py'" in got["plain"], got)
    check("join_command() of a universal argv is that line",
          eg_paths.join_command(["python", "-B", "a.py"]) == "python -B a.py")


def main() -> int:
    global SHELLS
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    SHELLS = shells()
    NOTES.append(f"shells executed: {', '.join(SHELLS) or 'none'}")
    if WINDOWS and "pwsh" not in SHELLS:
        NOTES.append("pwsh is not installed here: Windows PowerShell stands for it (the same parser rule)")
    for test in (test_quoting_rules, test_host_interpreter, test_spaced_venv, test_posix_build):
        try:
            test()
        except Exception as error:  # noqa: BLE001 - a crash is a failure, and the next test still runs
            check(f"{test.__name__} ran", False, f"{type(error).__name__}: {error}")
    shutil.rmtree(SANDBOX, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for line in NOTES:
        print(f"  note  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


SHELLS: dict = {}

if __name__ == "__main__":
    raise SystemExit(main())
