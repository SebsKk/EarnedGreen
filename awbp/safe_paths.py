#!/usr/bin/env python3
"""Path confinement for everything reachable over MCP. The ONE place this lives.

The MCP tools are read-only and auto-approvable, so the question is not only
"can a path escape its repository" (answered by `resolve_file_within`) but also
"which directories may be pointed at at all". Before this module was wired in,
any local directory was acceptable: the whole drive, the Windows directory, the
user's home. That is a confinement-SCOPE gap (red-team finding P2), because a
steered agent could aim `host_rules` at an application's config directory.

ALLOWED ROOTS, decided once when the server starts:

    AWBP_MCP_ROOTS set      its `;`-separated entries, each validated below.
                            If every entry is rejected there are NO roots and
                            every repository-taking tool refuses: an explicit
                            configuration that fails closes, it never falls
                            back to something wider.
    AWBP_MCP_ROOTS unset    the server's working directory at start-up, which
                            is the project folder the agent host launched it in.

A root is REJECTED when it is a filesystem or drive root, the user's home
directory itself, any directory that contains the home directory (so
`C:\\Users` cannot smuggle the home back in), anything inside a hidden folder
of the home directory (~/.ssh, ~/.codex, ~/.claude: credentials and agent
config), anything inside an operating-system tree (a Windows host can launch a
child in System32; on POSIX the trees are POSIX_SYSTEM_TREES), or when it does
not exist.

The POSIX trees are the system's own (/etc, /usr/bin, /usr/lib, /proc, /var/lib,
/System, /Library ...), NOT /var and /usr wholesale: macOS puts every temp folder
under /var/folders (/private/var/folders once resolved), and projects live in
/var/www, /var/tmp, /usr/src and /usr/local/src (Docker's WORKDIR /usr/src/app).

A `repo` argument is accepted only when, AFTER resolution (realpath: symlinks
and Windows junctions followed), it is an existing directory equal to or inside
one of the roots, and is not a filesystem root or the home directory itself.
Refused before any filesystem call: UNC (\\\\server\\share, //server/share),
the \\\\?\\ and \\\\.\\ device namespaces, drive-relative forms (C:foo),
alternate data streams, reserved device names (NUL, CON, COM1 ...), NUL bytes.

Error messages never contain the path the caller supplied or any server path.
A path outside the roots and a path that does not exist get the SAME message,
so a caller cannot use the refusal to learn what exists on the machine.

HARD LINKS (red-team round 2, F2). Realpath containment cannot see a hard link:
it has no reparse target, and its directory entry genuinely lives inside the
repository, while its other name can be any file on the same volume. So a
regular file whose link count (st_nlink) is above 1 is REFUSED wherever a caller
names a file to read (`resolve_file_within`, `resolve_in_roots(kind="file")`),
and tools that read a fixed name or walk a tree skip or refuse such files through
`is_hard_linked`. The cost: a legitimately hard-linked file inside a repository
(pnpm's node_modules store, a `cp -l` backup) is not read either; it can be
copied instead. What this still does not close: a file that becomes a hard link
between the check and the read (a race needing write access to the volume,
outside the threat model), and a whole-tree walker that reads files the check
was not applied to (oracle_plan and project_detect read by name and return
extracted facts, not file contents).

Standard library only.
"""
from __future__ import annotations

import os
import re
import stat
from pathlib import Path, PurePosixPath

ROOTS_ENV = "AWBP_MCP_ROOTS"
ROOTS_SEPARATOR = ";"

# Operating-system trees on POSIX hosts (Linux, macOS, WSL). A root inside one is
# refused. Each is resolved before comparing, so /etc also covers macOS's
# /private/etc; /private/etc is listed too for a path that is already resolved.
POSIX_SYSTEM_TREES = (
    "/etc", "/bin", "/sbin", "/boot", "/dev", "/proc", "/sys", "/run",
    "/lib", "/lib32", "/lib64", "/libx32",
    "/usr/bin", "/usr/sbin", "/usr/lib", "/usr/lib32", "/usr/lib64", "/usr/libexec", "/usr/share",
    "/usr/include",
    "/var/lib", "/var/log", "/var/cache", "/var/spool", "/var/run", "/var/db", "/var/root", "/var/mail",
    "/System", "/Library",
    "/private/etc", "/private/var/db", "/private/var/root",
)

OUTSIDE = ("`repo` is not a directory inside the allowed roots: give an existing local "
           "directory under the folder this server was started in, or under a folder "
           "listed in AWBP_MCP_ROOTS")
NO_ROOTS = ("no allowed roots are configured, so no repository can be read: start the server "
            "from the project folder, or set AWBP_MCP_ROOTS to one or more project folders "
            "(not a drive root and not the home directory itself)")
TOO_WIDE = "`repo` must not be a drive or filesystem root, or the home directory itself"

_RESERVED = re.compile(r"^(con|prn|aux|nul|conin\$|conout\$|com[0-9]|lpt[0-9])(\..*)?$", re.I)


class PathRefused(Exception):
    """A path was refused. The message is short, actionable and path-free."""


def is_hard_linked(path: Path) -> bool:
    """True when `path` is a regular file with more than one name (st_nlink > 1).
    Missing or unreadable paths are not hard links; the caller's own existence
    check decides about those."""
    try:
        info = os.stat(path)
    except (OSError, ValueError):
        return False
    return stat.S_ISREG(info.st_mode) and info.st_nlink > 1


def refuse_hard_link(path: Path, what: str = "file") -> None:
    if is_hard_linked(path):
        raise PathRefused(f"`{what}` is a hard link (the same file also has another name, which may "
                          "be outside the allowed folders), so it is not read; copy it instead")


# ── lexical checks: run before anything touches the filesystem ──────────────────
def lexical_problem(text: str, what: str = "path") -> str | None:
    """Why this path text is refused before any filesystem call, or None."""
    if not isinstance(text, str) or not text.strip():
        return f"`{what}` is required"
    if any(ch in text for ch in "\x00\r\n"):
        return f"`{what}` contains a control character"
    if text.startswith(("\\\\", "//")):
        # Also covers \\?\ and \\.\ : is_dir() on a UNC path makes an outbound SMB
        # connection, which on Windows can leak NTLM credentials.
        return f"`{what}` must not be a UNC, network, or device path"
    path = Path(text)
    if path.drive and not path.root and os.name == "nt":
        return f"`{what}` must not be drive-relative (like C:folder); give a full path"
    rest = text[len(path.drive):] if path.drive else text
    if ":" in rest:
        return f"`{what}` must not name an alternate data stream"
    for part in Path(rest).parts:
        name = part.strip().rstrip(". ")
        if name and _RESERVED.match(name):
            return f"`{what}` must not use a reserved device name"
    return None


# ── roots ───────────────────────────────────────────────────────────────────────
def home() -> Path | None:
    """The user's home directory, resolved, or None. The ONE home helper: the root
    rules here and the output redaction in mcp_capabilities both call it, so a test
    that patches it patches both."""
    try:
        return Path.home().resolve()
    except (OSError, RuntimeError, KeyError):
        return None


def is_filesystem_root(path: Path) -> bool:
    return path.parent == path


def within(path: Path, root: Path) -> bool:
    """True when `path` is `root` or inside it. Both must already be resolved.
    pathlib compares Windows paths case-insensitively."""
    return path == root or root in path.parents


def validate_root(raw: str) -> tuple[Path | None, str]:
    """(resolved root, "") when acceptable, else (None, reason)."""
    problem = lexical_problem(raw, "root")
    if problem:
        return None, problem
    try:
        root = Path(raw).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, ValueError):
        return None, "root does not exist"
    if not root.is_dir():
        return None, "root is not a directory"
    if is_filesystem_root(root):
        return None, "root is a drive or filesystem root"
    user_home = home()
    if user_home is not None and (root == user_home or root in user_home.parents):
        return None, "root is the home directory, or contains it"
    if user_home is not None and user_home in root.parents:
        # ~/.ssh, ~/.codex, ~/.aws, ~/.config ...: credentials and agent config.
        first = root.relative_to(user_home).parts[0]
        if first.startswith("."):
            return None, "root is inside a hidden folder of the home directory"
    for system in _system_dirs():
        if within(root, system):
            return None, "root is inside an operating-system directory"
    return root, ""


def posix_system_tree(text: str) -> str | None:
    """The POSIX_SYSTEM_TREES entry a POSIX path lies in, or None. Lexical (no
    resolution), so it answers the same on any host; validate_root compares
    resolved paths against the resolved trees."""
    path = PurePosixPath(text)
    for tree in POSIX_SYSTEM_TREES:
        top = PurePosixPath(tree)
        if path == top or top in path.parents:
            return tree
    return None


def _system_dirs() -> list[Path]:
    """Operating-system directories a host might launch the server in (Windows
    hosts sometimes start child processes in System32). Never a project."""
    names = [os.environ.get("SystemRoot"), os.environ.get("WINDIR")] if os.name == "nt" else \
        list(POSIX_SYSTEM_TREES)
    out = []
    for name in names:
        if not name:
            continue
        try:
            path = Path(name).resolve()
        except (OSError, RuntimeError, ValueError):
            continue
        if path not in out and not is_filesystem_root(path):
            out.append(path)
    return out


def allowed_roots(env: str | None = None, cwd: str | Path | None = None) -> tuple[list[Path], list[tuple[str, str]]]:
    """(accepted roots, [(entry, reason) for each rejected entry]).

    `env` defaults to the AWBP_MCP_ROOTS variable, `cwd` to the current working
    directory. A set-but-empty variable counts as unset."""
    if env is None:
        env = os.environ.get(ROOTS_ENV)
    if env is not None and env.strip():
        entries = [e.strip() for e in env.split(ROOTS_SEPARATOR) if e.strip()]
    else:
        entries = [str(cwd if cwd is not None else os.getcwd())]
    roots: list[Path] = []
    rejected: list[tuple[str, str]] = []
    for entry in entries:
        root, reason = validate_root(entry)
        if root is None:
            rejected.append((entry, reason))
        elif root not in roots:
            roots.append(root)
    return roots, rejected


def roots_source(env: str | None = None) -> str:
    """Where allowed_roots(env) takes its entries from, in words (for eg_status)."""
    if env is None:
        env = os.environ.get(ROOTS_ENV)
    if env is not None and env.strip():
        return f"{ROOTS_ENV} (entries separated by '{ROOTS_SEPARATOR}')"
    return f"the folder this server was started in ({ROOTS_ENV} is not set)"


# ── the two checks every tool uses ──────────────────────────────────────────────
def resolve_repo(raw, roots) -> Path:
    """A `repo` argument that is an existing directory inside an allowed root."""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        raise PathRefused("`repo` is required: give the path to the repository")
    if not isinstance(raw, str):
        raise PathRefused("`repo` must be a string path")
    problem = lexical_problem(raw, "repo")
    if problem:
        raise PathRefused(problem)
    accepted = []
    for entry in roots or []:
        root, _reason = validate_root(str(entry))
        if root is not None:
            accepted.append(root)
    if not accepted:
        raise PathRefused(NO_ROOTS)
    try:
        resolved = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        raise PathRefused(OUTSIDE)
    if is_filesystem_root(resolved) or resolved == home():
        raise PathRefused(TOO_WIDE)
    # Containment BEFORE existence, and one message for both, so the refusal
    # cannot be used to probe what exists outside the roots.
    if not any(within(resolved, root) for root in accepted):
        raise PathRefused(OUTSIDE)
    try:
        if not resolved.is_dir():
            raise PathRefused(OUTSIDE)
    except OSError:
        raise PathRefused(OUTSIDE)
    return resolved


def resolve_in_roots(raw, roots, what: str = "path", kind: str = "dir") -> Path:
    """Any absolute path argument (a run directory, a grade file) confined to the roots.

    The same rules as `resolve_repo` (lexical refusal first, containment after
    resolution, one message for "outside" and "missing"), for a directory
    (`kind="dir"`) or a regular file (`kind="file"`). `what` names the argument
    in the message; the caller's text is never echoed."""
    outside = (f"`{what}` is not an existing {'directory' if kind == 'dir' else 'file'} inside the "
               "allowed roots")
    if not isinstance(raw, str) or not raw.strip():
        raise PathRefused(f"`{what}` is required and must be a string path")
    problem = lexical_problem(raw, what)
    if problem:
        raise PathRefused(problem)
    accepted = []
    for entry in roots or []:
        root, _reason = validate_root(str(entry))
        if root is not None:
            accepted.append(root)
    if not accepted:
        raise PathRefused(NO_ROOTS)
    try:
        resolved = Path(raw).expanduser().resolve()
    except (OSError, RuntimeError, ValueError):
        raise PathRefused(outside)
    if not any(within(resolved, root) for root in accepted):
        raise PathRefused(outside)
    try:
        ok = resolved.is_dir() if kind == "dir" else resolved.is_file()
    except OSError:
        ok = False
    if not ok:
        raise PathRefused(outside)
    if kind == "file":
        refuse_hard_link(resolved, what)
    return resolved


def resolve_file_within(repo: Path, target) -> Path:
    """A `file` argument that is guaranteed to live inside `repo`.

    Rejects absolute paths, `..`, UNC and device paths, and anything whose REAL
    path (after following symlinks and junctions) is not inside the repository.
    A lexical check is not enough: a junction inside the repo can point anywhere.
    A regular file with more than one hard link is refused too (see the module
    docstring): its other name may be anywhere on the volume."""
    if not isinstance(target, str):
        raise PathRefused("`file` must be a string path inside the repository")
    problem = lexical_problem(target, "file")
    if problem:
        raise PathRefused(problem)
    candidate = Path(target)
    if candidate.is_absolute() or candidate.drive or candidate.root:
        raise PathRefused("`file` must be a path inside the repository, not an absolute path")
    if ".." in candidate.parts:
        raise PathRefused("`file` must not contain '..'")
    try:
        real = (repo / candidate).resolve()
        root = repo.resolve()
    except (OSError, ValueError, RuntimeError):
        raise PathRefused("`file` could not be resolved")
    if not within(real, root):
        raise PathRefused("`file` resolves outside the repository")
    refuse_hard_link(real, "file")
    return real
