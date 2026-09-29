#!/usr/bin/env python3
r"""ONE hardened way to run git against a repository the caller does not trust.

A "read-only" git query is not read-only by default. Git reads the TARGET
repository's own configuration (`.git/config`, `.gitattributes`) and will execute
programs those files name, so `git ls-files` in a hostile repo runs whatever that
repo's `core.fsmonitor` points at, and `git log` runs its `gpg.program`. An MCP
server that runs git in whatever repository an agent hands it therefore hands that
repository arbitrary code execution unless every invocation is neutralised.

CONFIG KEYS THAT EXECUTE PROGRAMS, for the subcommands this project uses
(ls-files, log, status, rev-parse, show, cat-file), each neutralised below.
Reproduced with a hostile fixture repo; see tests/test_mcp_security.py.

    core.fsmonitor           runs a program on ls-files / status  -> forced false
    log.showSignature=true   runs gpg.program on log              -> forced false
      + gpg.program / gpg.<fmt>.program                              (+ --no-show-signature)
    core.pager               runs a pager on any command          -> forced `cat`
                                                                     (and we never allocate a tty)
    core.hooksPath / hooks   runs hook scripts                    -> forced to an empty dir
    diff.external            runs a program to produce a diff     -> forced empty
    diff.<driver>.textconv   runs a program on `log -p`/`show`    -> patch output is not
    diff.<driver>.command    an external diff driver               requested by any caller,
                                                                     and diff.external is emptied
    (system / global config) can set any of the above             -> GIT_CONFIG_NOSYSTEM=1,
                                                                     GIT_CONFIG_GLOBAL=<empty file>

Everything the caller controls is validated before it reaches git: the repository
must be an existing local directory (no UNC, `\\?\`, or device path), and no
caller-supplied token may begin with `-` unless it is a known-safe flag, so a
value like `-output=PATH` cannot turn `git log` into a file-writing command.

Standard library only. No shell. A hard timeout on every call.
"""
from __future__ import annotations

import atexit
import os
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

DEFAULT_TIMEOUT = 25
MAX_COUNT = 1_000_000          # upper bound for any `-N` / `--max-count=N` argument


class SafeGitError(Exception):
    """A git call could not be run safely, timed out, or failed. Message is short
    and carries no server path or repository path."""


# ── one empty hooks dir and one empty global config, created once, reused ───────
# These live in the system temp area, never in any target repository, and are
# emptied of meaning: an empty hooks directory means no hook can fire, and an
# empty GIT_CONFIG_GLOBAL means the user's ~/.gitconfig cannot inject a program.
_SANDBOX = Path(tempfile.mkdtemp(prefix="awbp-git-"))
_EMPTY_HOOKS = _SANDBOX / "hooks"
_EMPTY_HOOKS.mkdir(exist_ok=True)
_EMPTY_GLOBAL_CONFIG = _SANDBOX / "empty.gitconfig"
if not _EMPTY_GLOBAL_CONFIG.exists():
    _EMPTY_GLOBAL_CONFIG.write_text("", encoding="utf-8")


def _cleanup_sandbox() -> None:
    # Workers are short-lived: clean the empty-hooks/empty-config sandbox on exit
    # so repeated calls do not accumulate temp directories.
    shutil.rmtree(_SANDBOX, ignore_errors=True)


# Called at interpreter exit, never by name: without it every process leaves one awbp-git-* folder.
atexit.register(_cleanup_sandbox)

_HARDENING = (
    "--no-optional-locks",
    "-c", "core.fsmonitor=false",
    "-c", "log.showSignature=false",
    "-c", "core.pager=cat",
    "-c", "diff.external=",
    "-c", f"core.hooksPath={_EMPTY_HOOKS.as_posix()}",
)

_ALLOWED_SUBCOMMANDS = {"ls-files", "log", "status", "rev-parse", "show", "cat-file"}

# Flags our own callers pass, as literal strings. Anything else beginning with `-`
# is refused, so no caller-controlled value can smuggle in an option.
_ALLOWED_FLAGS = {
    "-z", "--oneline", "--numstat", "--porcelain", "--no-show-signature",
    "--date=short", "--no-optional-locks",
}
_ALLOWED_FLAG_PREFIXES = ("--format=", "--pretty=")
_COUNT_FLAG = re.compile(r"^-(\d{1,7})$")                 # -200, -400
_MAXCOUNT_FLAG = re.compile(r"^--max-count=(\d{1,7})$")


def _reject_bad_path(raw: str) -> None:
    text = str(raw)
    if text.startswith("\\\\") or text.startswith("//"):
        raise SafeGitError("repository path is a UNC or network path, which is not allowed")
    if text.startswith("\\\\?\\") or text.startswith("\\\\.\\"):
        raise SafeGitError("repository path is an extended-length or device path, which is not allowed")


def resolve_repo(raw) -> Path:
    """A repository we are willing to run git in: an existing LOCAL directory."""
    text = "" if raw is None else str(raw)
    if not text.strip():
        raise SafeGitError("repository path is required")
    _reject_bad_path(text)
    path = Path(text).expanduser()
    try:
        resolved = path.resolve()
    except (OSError, ValueError, RuntimeError):
        raise SafeGitError("repository path could not be resolved")
    _reject_bad_path(str(resolved))
    if not resolved.is_dir():
        raise SafeGitError("repository path is not an existing directory")
    return resolved


def _validate_args(args: tuple) -> list:
    if not args:
        raise SafeGitError("no git subcommand given")
    subcommand = args[0]
    if not isinstance(subcommand, str) or subcommand not in _ALLOWED_SUBCOMMANDS:
        raise SafeGitError("git subcommand is not on the read-only allow-list")
    clean: list = [subcommand]
    for token in args[1:]:
        if not isinstance(token, str):
            raise SafeGitError("git argument is not a string")
        if "\x00" in token or "\n" in token or "\r" in token:
            raise SafeGitError("git argument contains a control character")
        if token.startswith("-"):
            if token in _ALLOWED_FLAGS or token.startswith(_ALLOWED_FLAG_PREFIXES):
                clean.append(token)
                continue
            count = _COUNT_FLAG.match(token) or _MAXCOUNT_FLAG.match(token)
            if count and int(count.group(1)) <= MAX_COUNT:
                clean.append(token)
                continue
            raise SafeGitError("git argument is an option that is not allowed")
        clean.append(token)
    return clean


def _env() -> dict:
    env = dict(os.environ)
    env["GIT_CONFIG_NOSYSTEM"] = "1"
    env["GIT_CONFIG_GLOBAL"] = str(_EMPTY_GLOBAL_CONFIG)
    env["GIT_TERMINAL_PROMPT"] = "0"
    env["GIT_OPTIONAL_LOCKS"] = "0"
    env["GIT_ATTR_NOSYSTEM"] = "1"
    # Do not inherit an ambient pager or editor that could run a program.
    env.pop("GIT_PAGER", None)
    env.pop("PAGER", None)
    env.pop("GIT_EXTERNAL_DIFF", None)
    return env


def run(repo, *args, timeout: int = DEFAULT_TIMEOUT) -> subprocess.CompletedProcess:
    """Run one hardened, validated git command in `repo`. Never uses a shell.

    Raises SafeGitError on a validation failure or a timeout. A non-zero exit is
    returned in the CompletedProcess for the caller to inspect; the error text
    here never contains a filesystem path.
    """
    resolved = resolve_repo(repo)
    validated = _validate_args(args)
    command = ["git", *_HARDENING, *validated]
    try:
        return subprocess.run(
            command, cwd=str(resolved), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout, env=_env(),
            shell=False,
        )
    except subprocess.TimeoutExpired:
        raise SafeGitError("git command timed out")
    except (OSError, subprocess.SubprocessError):
        raise SafeGitError("git command could not be started")


def capture(repo, *args, timeout: int = DEFAULT_TIMEOUT) -> str:
    """stdout of a successful hardened git command, or "" on any failure.

    This is the swallow-errors form: a directory that is not a git repository, a
    git that is not installed, a timeout, and a validation failure all return "".
    """
    try:
        completed = run(repo, *args, timeout=timeout)
    except SafeGitError:
        return ""
    return completed.stdout if completed.returncode == 0 else ""
