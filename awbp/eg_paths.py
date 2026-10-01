#!/usr/bin/env python3
"""Where the Earned Green checkout is, and the command that runs awbp from anywhere.

Standard library only, and it imports no other awbp module, so any awbp module
(or a script outside awbp) can import it first.

    find_root(start=None) -> Path        the folder holding Runtime/stable/manifest.json
    cli_argv(*args) -> list              this interpreter, -B, the absolute awbp/awbp.py, then args
    cli_command(*args) -> str            `awbp <args>` when the first awbp on PATH is an editable install
                                         of this checkout, else cli_argv as a line that runs as printed
    cli_command_powershell(*args) -> str the same for PowerShell (differs only when no one line exists)
    join_command(argv) -> str            any argv the same way
    join_command_powershell(argv) -> str
    command_forms(argv) -> dict          {"universal", "plain", "powershell"}
    quote_argument(token) -> str         one argument, quoted the same way
    target_shell() -> str                "cmd", "powershell" or "posix": whom a non-universal line is for
    risk_vocabularies(*names) -> dict    named phrase lists from awbp/risk-signals.json
"""
from __future__ import annotations

import functools
import json
import os
import re
import shlex
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MANIFEST = Path("Runtime", "stable", "manifest.json")
RISK_SIGNALS = HERE / "risk-signals.json"
SHELL_ENV = "AWBP_SHELL"
CLI_FORM_ENV = "AWBP_CLI_FORM"   # "path": always print the runnable-path form, even when awbp is installed


def find_root(start: str | os.PathLike[str] | None = None) -> Path:
    """The Earned Green checkout: the nearest folder at or above `start` holding
    Runtime/stable/manifest.json. `start` defaults to this file's folder; a file
    is accepted and searched from. Raises RuntimeError when there is none."""
    origin = Path(start).resolve() if start is not None else HERE
    for folder in (origin, *origin.parents):
        if (folder / MANIFEST).is_file():
            return folder
    raise RuntimeError(f"Earned Green checkout (Runtime/stable/manifest.json) not found above {origin}")


# ── command lines that run as printed ─────────────────────────────────────────
# A printed command has to run, pasted as it is, in the shell the agent has:
# cmd.exe, Windows PowerShell or pwsh, Git Bash, or a POSIX sh. Measured on
# Windows 11 with the interpreter, awbp.py and the workspace under spaced,
# non-ASCII folders (P2, 2026-09-28; awbp/tests/test_org_cli2_shells.py):
#   * PowerShell rejects a line that STARTS with a quoted path ("Unexpected token
#     '-B'"); only `& "<path>" ...` runs it, and cmd.exe and sh reject the `&`;
#   * Git Bash and sh drop the backslashes of an UNQUOTED Windows path;
#   * cmd.exe reads single quotes as ordinary characters.
# So the first word is never quoted and never holds a backslash: the program's
# own path (forward slashes on Windows) when it needs no quoting, else its 8.3
# short path (Windows), else its bare name when the first match on PATH is that
# very file in that very folder (an activated venv). Every other word stays bare
# when it holds only [A-Za-z0-9_./:=+-], else goes in double quotes on Windows or
# single quotes elsewhere, which all those shells read literally unless the word
# holds a character one of them still expands there (_UNSAFE_*). When no one line
# exists, `plain` runs in cmd.exe, Git Bash and sh, `powershell` is PowerShell's
# (the call operator in front), and join_command/cli_command return the one for
# the shell that started this process, or for AWBP_SHELL (cmd, powershell, posix).
_BARE_WORD = re.compile(r"[A-Za-z0-9_./:=+-]+")
# Inside double quotes cmd.exe still expands % (and ! under delayed expansion),
# PowerShell $ and ` (and reads typographic double quotes as quotes), bash $ ` !
# and a backslash before \ or "; a trailing backslash escapes the closing quote.
_UNSAFE_IN_DOUBLE = frozenset('"$`%!\u201c\u201d\u201e')
# Inside single quotes sh expands nothing; PowerShell reads typographic single quotes as quotes.
_UNSAFE_IN_SINGLE = frozenset("'\u2018\u2019\u201a\u201b")
_FIRST_WORD_EXTRA = frozenset("_./:~+-")
# The process names between a shell and this interpreter (a venv's python.exe is a
# launcher that starts the base interpreter as its child), and the shells themselves.
_LAUNCHERS = ("python", "pythonw", "py", "uv", "env")
_SHELL_NAMES = {"powershell": "powershell", "pwsh": "powershell", "cmd": "cmd", "bash": "posix", "sh": "posix",
                "dash": "posix", "zsh": "posix", "ksh": "posix", "mksh": "posix", "ash": "posix", "busybox": "posix"}
_SHELL_CHOICES = {"cmd": "cmd", "powershell": "powershell", "pwsh": "powershell", "posix": "posix", "sh": "posix",
                  "bash": "posix"}


def _word(token: str) -> str | None:
    """`token` as one word every shell on this platform reads literally, or None when there is none."""
    if _BARE_WORD.fullmatch(token):
        return token
    if not token or any(ord(ch) < 32 or ord(ch) == 127 for ch in token):
        return None
    if os.name == "nt":
        if _UNSAFE_IN_DOUBLE.intersection(token) or "\\\\" in token or token.endswith("\\"):
            return None
        return f'"{token}"'
    return None if _UNSAFE_IN_SINGLE.intersection(token) else f"'{token}'"


def _plain_word(token: str) -> str:
    """For the plain form when no universal word exists: cmd.exe quoting on Windows, sh quoting elsewhere."""
    return _word(token) or (subprocess.list2cmdline([token]) if os.name == "nt" else shlex.quote(token))


def _powershell_word(token: str) -> str:
    """PowerShell's literal form: the universal word when there is one, else single quotes, quotes doubled."""
    word = _word(token)
    if word is not None:
        return word
    return "'" + "".join(ch * 2 if ch in _UNSAFE_IN_SINGLE else ch for ch in token) + "'"


def _is_first_word(word: str) -> bool:
    return (bool(word) and word[0] not in "-~" and "\\" not in word
            and all(ch.isalnum() or ch in _FIRST_WORD_EXTRA for ch in word))


def _short_path(path: str) -> str | None:
    """The 8.3 short form of an existing Windows path (C:\\PROGRA~1\\...), or None."""
    if os.name != "nt":
        return None
    try:
        import ctypes
        from ctypes import wintypes

        get = ctypes.WinDLL("kernel32", use_last_error=True).GetShortPathNameW
        get.argtypes = [wintypes.LPCWSTR, wintypes.LPWSTR, wintypes.DWORD]
        get.restype = wintypes.DWORD
        size = get(path, None, 0)
        if not size:
            return None
        buffer = ctypes.create_unicode_buffer(size)
        return buffer.value if get(path, buffer, size) else None
    except (OSError, AttributeError, ValueError):
        return None


def _on_path(name: str) -> str | None:
    """The first `name` on PATH, the way a shell finds it (PATHEXT on Windows; the current folder is not searched)."""
    extensions = ([ext for ext in os.environ.get("PATHEXT", ".COM;.EXE;.BAT;.CMD").lower().split(";") if ext]
                  if os.name == "nt" else [""])
    for folder in os.environ.get("PATH", "").split(os.pathsep):
        folder = folder.strip().strip('"')
        if not folder:
            continue
        for extension in extensions:
            candidate = os.path.join(folder, name + extension)
            if os.path.isfile(candidate) and os.access(candidate, os.X_OK):
                return candidate
    return None


def _same_program(found: str, program: str) -> bool:
    """`found` runs `program` in the same environment: the same file in the same folder
    (a venv's bin/python links to the base interpreter, which is not the venv)."""
    try:
        folder = os.path.normcase(os.path.dirname(os.path.abspath(found)))
        return folder == os.path.normcase(os.path.dirname(os.path.abspath(program))) and os.path.samefile(found, program)
    except OSError:
        return False


def _first_word(program: str) -> str | None:
    """`program` as a first word no shell here misreads, or None."""
    candidates = []
    if os.name == "nt":
        candidates.append(lambda: program.replace("\\", "/"))
        candidates.append(lambda: (_short_path(program) or "").replace("\\", "/"))
    else:
        candidates.append(lambda: program)
    if os.path.isabs(program):
        stem = os.path.basename(program)
        names = [stem[:-4]] if os.name == "nt" and stem.lower().endswith(".exe") else [stem]
        if program == sys.executable:
            names += ["python3", "python"] if os.name != "nt" else ["python", "python3"]
        for name in dict.fromkeys(names):
            candidates.append(lambda name=name: name if (_on_path(name) and _same_program(_on_path(name), program))
                              else "")
    for candidate in candidates:
        word = candidate()
        if word and _is_first_word(word):
            return word
    return None


def command_forms(argv: list[str]) -> dict:
    """`argv` as command lines: {"universal": True, "plain": line, "powershell": line} when one line
    runs in cmd.exe, PowerShell, Git Bash and sh; otherwise `plain` for cmd.exe, Git Bash and sh
    (sh and pwsh on POSIX) and `powershell` for PowerShell."""
    parts = [str(part) for part in argv]
    if not parts:
        raise ValueError("an empty command")
    first = _first_word(parts[0])
    rest = [_word(part) for part in parts[1:]]
    if first is not None and None not in rest:
        line = " ".join([first, *rest])
        return {"universal": True, "plain": line, "powershell": line}
    plain = " ".join([first or _plain_word(parts[0]), *(_plain_word(part) for part in parts[1:])])
    powershell = " ".join([first or "& " + _powershell_word(parts[0]), *(_powershell_word(part) for part in parts[1:])])
    return {"universal": False, "plain": plain, "powershell": powershell}


def _process_names_windows() -> list[str]:
    """The executable names of this process's ancestors, nearest first (Toolhelp snapshot)."""
    import ctypes
    from ctypes import wintypes

    class Entry(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD),
                    ("szExeFile", ctypes.c_wchar * 260)]

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.Process32FirstW.argtypes = kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel32.CreateToolhelp32Snapshot(0x2, 0)          # TH32CS_SNAPPROCESS
    if not snapshot or snapshot == wintypes.HANDLE(-1).value:
        return []
    table: dict[int, tuple[int, str]] = {}
    entry = Entry()
    entry.dwSize = ctypes.sizeof(Entry)
    try:
        more = kernel32.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            table[entry.th32ProcessID] = (entry.th32ParentProcessID, entry.szExeFile)
            more = kernel32.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel32.CloseHandle(snapshot)
    names, pid = [], os.getppid()
    while pid in table and len(names) < 8:
        parent, name = table[pid]
        names.append(name)
        pid = parent
    return names


def _process_names_posix() -> list[str]:
    names, pid = [], os.getppid()
    while pid > 1 and len(names) < 8:
        try:
            stat = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8", errors="replace")
            name = stat[stat.index("(") + 1:stat.rindex(")")]
            parent = int(stat[stat.rindex(")") + 2:].split()[1])
        except (OSError, ValueError, IndexError):
            try:           # no /proc (macOS): ps
                row = subprocess.run(["ps", "-o", "ppid=,comm=", "-p", str(pid)], capture_output=True, text=True,
                                     timeout=5).stdout.split(None, 1)
                parent, name = int(row[0]), row[1].strip()
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                break
        names.append(name)
        pid = parent
    return names


@functools.lru_cache(maxsize=1)
def _calling_shell() -> str | None:
    """"cmd", "powershell" or "posix": the nearest ancestor that is a shell, past the Python
    launchers between it and this interpreter; None when that ancestor is something else
    (an MCP client, an IDE) or cannot be read."""
    try:
        names = _process_names_windows() if os.name == "nt" else _process_names_posix()
    except Exception:  # noqa: BLE001 - a guess at the shell must never break a command
        return None
    for name in names:
        stem = os.path.basename(name).lower()
        stem = stem[:-4] if stem.endswith(".exe") else stem
        if stem in _SHELL_NAMES:
            return _SHELL_NAMES[stem]
        if not (stem.startswith("python") or stem in _LAUNCHERS):
            return None
    return None


def target_shell() -> str:
    """The shell a printed command is for when no one line runs everywhere: AWBP_SHELL,
    else the shell that started this process, else cmd.exe on Windows and sh elsewhere."""
    chosen = _SHELL_CHOICES.get(os.environ.get(SHELL_ENV, "").strip().lower())
    return chosen or _calling_shell() or ("cmd" if os.name == "nt" else "posix")


def join_command(argv: list[str]) -> str:
    """`argv` as one command line that runs as printed (see command_forms)."""
    forms = command_forms(argv)
    if forms["universal"]:
        return forms["plain"]
    return forms["powershell"] if target_shell() == "powershell" else forms["plain"]


def join_command_powershell(argv: list[str]) -> str:
    """`argv` as a command line for Windows PowerShell and pwsh."""
    return command_forms(argv)["powershell"]


def quote_argument(token: str) -> str:
    """One argument (never the first word) quoted the way join_command quotes it."""
    word = _word(str(token))
    if word is not None:
        return word
    return _powershell_word(str(token)) if target_shell() == "powershell" else _plain_word(str(token))


def cli_argv(*args: str) -> list[str]:
    """This interpreter, -B, the absolute awbp/awbp.py, then `args`."""
    script = HERE / "awbp.py"
    if not script.is_file():
        script = find_root() / "awbp" / "awbp.py"
    interpreter = sys.executable or ("python" if os.name == "nt" else "python3")
    return [interpreter, "-B", str(script), *args]


# ── the installed `awbp` (owner decision I1, 2026-09-29) ──────────────────────
# pyproject.toml installs awbp EDITABLE from a clone (uv tool install -e / pipx install -e): a
# launcher whose environment holds earned-green with a direct_url.json (PEP 610) naming the
# clone. A plain `awbp` is printed only when the first `awbp` on PATH is such a launcher for
# THIS checkout, read from files: the launcher names its interpreter (pip/distlib: `#!<python>`
# before its zip; uv and pipx on Windows: the path in a resource; POSIX: a shebang, or
# `'''exec' '<python>'` when the path has a space), the interpreter's venv holds the dist-info.
_LAUNCHER_BYTES = 4 << 20
_WINDOWS_PYTHON = re.compile(rb"[A-Za-z]:\\[^\x00-\x1f\"*<>|?]*?\\pythonw?\.exe", re.I)
_POSIX_PYTHON = re.compile(rb"""(?:^#!\s*|'''exec'\s+['"]|exec\s+['"])(/[^\x00\n'"]*?/python[0-9.]*)(?=['"\s]|$)""", re.M)


def _launcher_interpreters(launcher: str) -> list[str]:
    """The interpreter paths a console-script launcher names, in the order they appear."""
    try:
        with open(launcher, "rb") as handle:
            data = handle.read(_LAUNCHER_BYTES)
    except OSError:
        return []
    pattern = _WINDOWS_PYTHON if os.name == "nt" else _POSIX_PYTHON
    found = []
    for match in pattern.finditer(data if os.name == "nt" else data[:4096]):
        raw = match.group(1) if match.groups() else match.group(0)
        path = raw.decode("utf-8", errors="replace")
        if path not in found:
            found.append(path)
    return found


def _editable_roots(interpreter: str) -> list[str]:
    """The folders earned-green is installed editable from, in the venv of `interpreter`."""
    folder = os.path.dirname(interpreter)
    venv = next((d for d in (folder, os.path.dirname(folder)) if os.path.isfile(os.path.join(d, "pyvenv.cfg"))), None)
    if venv is None:
        return []
    sites = ([Path(venv, "Lib", "site-packages")] if os.name == "nt"
             else sorted(Path(venv).glob("lib/python3*/site-packages")))
    roots = []
    for site in sites:
        for record in site.glob("earned_green-*.dist-info/direct_url.json"):
            try:
                data = json.loads(record.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            url = data.get("url") if isinstance(data, dict) else None
            if not (isinstance(url, str) and url.startswith("file:")
                    and isinstance(data.get("dir_info"), dict) and data["dir_info"].get("editable") is True):
                continue
            from urllib.parse import urlparse
            from urllib.request import url2pathname

            parsed = urlparse(url)
            path = url2pathname(parsed.path)
            if parsed.netloc and parsed.netloc != "localhost":
                path = f"//{parsed.netloc}{path}"
            roots.append(path)
    return roots


@functools.lru_cache(maxsize=16)
def _installed_here_cached(launcher: str, stamp: tuple, root: str) -> bool:
    here = os.path.normcase(os.path.realpath(root))
    for interpreter in _launcher_interpreters(launcher):
        for installed in _editable_roots(interpreter):
            if os.path.normcase(os.path.realpath(installed)) == here:
                return True
    return False


def _installed_here() -> bool:
    """The first `awbp` on PATH is an editable earned-green install of this checkout, and
    AWBP_CLI_FORM is not "path" (test suites that pin the runnable-path form set it).
    Files only, never a run of the launcher; cached per launcher file and its size and mtime."""
    if os.environ.get(CLI_FORM_ENV, "").strip().lower() == "path":
        return False
    launcher = _on_path("awbp")
    if launcher is None:
        return False
    try:
        root = find_root()
        info = os.stat(launcher)
    except (RuntimeError, OSError):
        return False
    if not (root / "awbp" / "entry" / "earned_green_cli.py").is_file():
        return False
    return _installed_here_cached(os.path.realpath(launcher), (info.st_size, info.st_mtime_ns), str(root))


def cli_command(*args: str) -> str:
    """The command that runs awbp here, as printed: `awbp` then `args` when the first `awbp` on
    PATH is an editable install of this checkout and AWBP_CLI_FORM is not "path" (see
    _installed_here), else this interpreter,
    -B, the absolute awbp/awbp.py, then `args` (see command_forms for the quoting)."""
    return join_command(["awbp", *args] if _installed_here() else cli_argv(*args))


def cli_command_powershell(*args: str) -> str:
    """cli_command for Windows PowerShell and pwsh (the same line whenever one line runs everywhere)."""
    return join_command_powershell(["awbp", *args] if _installed_here() else cli_argv(*args))


def risk_vocabularies(*names: str, path: str | os.PathLike[str] | None = None) -> dict[str, list[str]]:
    """The named phrase lists from awbp/risk-signals.json, after validating the whole file.

    Fails loudly (RuntimeError naming the file and the problem) when the file is
    missing, is not JSON, has another schema_version, holds a phrase that is empty,
    padded, upper-case or repeated, lists a vocabulary without its consumers, or
    lacks a requested name. A router that silently fell back to an empty list would
    route every task as if it carried no risk."""
    source = Path(path) if path is not None else RISK_SIGNALS

    def fail(problem: str) -> RuntimeError:
        return RuntimeError(f"risk vocabularies unusable ({source}): {problem}")

    try:
        data = json.loads(source.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise fail("the file is missing") from None
    except (OSError, ValueError) as error:
        raise fail(f"{type(error).__name__}: {error}") from None
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise fail("expected a JSON object with schema_version 1")
    vocabularies, consumers = data.get("vocabularies"), data.get("consumers")
    if not isinstance(vocabularies, dict) or not vocabularies:
        raise fail("'vocabularies' must be a non-empty object of name -> [phrases]")
    if not isinstance(consumers, dict):
        raise fail("'consumers' must be an object of name -> [files]")
    for name, phrases in vocabularies.items():
        if not isinstance(phrases, list) or not phrases:
            raise fail(f"vocabulary {name!r} must be a non-empty list")
        for phrase in phrases:
            if not isinstance(phrase, str) or not phrase or phrase != phrase.strip() or phrase != phrase.lower():
                raise fail(f"vocabulary {name!r} holds {phrase!r}; phrases are non-empty, unpadded lower-case strings "
                           f"(every router lower-cases the task before matching)")
        if len(set(phrases)) != len(phrases):
            raise fail(f"vocabulary {name!r} repeats a phrase")
        files = consumers.get(name)
        if not isinstance(files, list) or not files or not all(isinstance(f, str) and f for f in files):
            raise fail(f"vocabulary {name!r} has no consumers entry; list every file that reads it")
    unknown = sorted(set(consumers) - set(vocabularies))
    if unknown:
        raise fail(f"consumers names vocabularies that do not exist: {unknown}")
    missing = [name for name in names if name not in vocabularies]
    if missing:
        raise fail(f"missing vocabularies {missing}")
    return {name: list(vocabularies[name]) for name in names}
