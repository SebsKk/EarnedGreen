#!/usr/bin/env python3
"""claude-sync: pack / unpack Claude Code state across machines (Windows, macOS, Linux; standard library only).

Bundles (allowlist; credentials and secret-looking files are never bundled):
  ~/.claude/CLAUDE.md, ~/.claude/settings.json, ~/.claude/{skills,agents,commands}
  ~/.claude/projects/*/          every conversation (*.jsonl), its side folder, and memory/
  every folder named "workstreams" under the synced cloud root and home
  meta/desktop.json              how the Claude desktop app lists each conversation (title, times, flags)
  meta/files.json                every file's modification time (zip extraction would reset it)
  meta/memory-base.json          the MEMORY.md copies this machine last received (so pruned lines stay pruned)

unpack:
  * refuses while the Claude desktop app runs (it rewrites what it holds in memory), and refuses unsafe or damaged zips,
  * remaps recorded paths to this machine (other username, OneDrive-redirected or localized Desktop, other repo root),
  * newer wins, file by file: identical content is skipped, a local file that the bundle's copy extends is replaced
    (and the other way round kept), then conversations by their last timestamp, memory by its "modified" field, the
    claude-sync skill by VERSION (the running copy is never replaced by an older one), everything else by time,
  * merges MEMORY.md line by line against the copies both machines last shared, restores modification times,
  * writes every file atomically (temp file, flush, rename), so a killed run leaves whole files and a re-run finishes,
  * backs up only what it will overwrite (plus the app records it may change), keeping the last N backups,
  * registers restored conversations with the desktop app the way the app registers them itself.

Usage:
  python sync_claude.py pack   [--out ZIP] [--no-sessions] [--days N] [--workstreams DIR ...] [--full-workstreams]
  python sync_claude.py unpack --zip ZIP (--dry-run | --yes) [--workstreams-dest DIR] [--remap "OLD=NEW" ...]
                               [--no-remap] [--no-register-desktop] [--force] [--keep-backups N] [--app-running-ok]
  python sync_claude.py register [--project DIR] [--dry-run] [--keep-backups N] [--app-running-ok]
  unpack --zip <a pre-unpack-*.zip backup> --yes puts back what that unpack overwrote.
  A dry run lists each conversation it would add to the desktop app's list or retitle (title, last activity, project).
Every command also takes --home DIR and --desktop-root DIR (or env CLAUDE_SYNC_HOME / CLAUDE_SYNC_DESKTOP_ROOT)
to point it at another home or desktop-app registry, e.g. for tests. CLAUDE_SYNC_SANDBOX=1 makes it refuse any
write outside those folders and look only at processes started inside that home.
"""
import sys
sys.dont_write_bytecode = True
import argparse, fnmatch, getpass, io, itertools, json, os, platform, re, shutil, subprocess, time, zipfile, zlib
from collections import deque
from datetime import datetime, timezone
from pathlib import Path

VERSION = "3.1.2"
FORMAT = 2
SELF_SKILL = "claude-sync"

for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

# =============================================================================================
# ENVIRONMENT: every location is derived here, once, and can be overridden for tests.
# =============================================================================================
def _env_path(name):
    v = os.environ.get(name)
    return Path(v).expanduser() if v else None

HOME = _env_path("CLAUDE_SYNC_HOME") or Path.home()
CLAUDE = (HOME / ".claude") if os.environ.get("CLAUDE_SYNC_HOME") else (_env_path("CLAUDE_CONFIG_DIR") or HOME / ".claude")
DESKTOP_OVERRIDE = os.environ.get("CLAUDE_SYNC_DESKTOP_ROOT")
SANDBOX = os.environ.get("CLAUDE_SYNC_SANDBOX") == "1"
NOW = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
_WRITE_ROOTS = []

def _apply_overrides(args):
    global HOME, CLAUDE, DESKTOP_OVERRIDE
    if getattr(args, "home", None):
        HOME = Path(args.home).expanduser().resolve(); CLAUDE = HOME / ".claude"
    if getattr(args, "desktop_root", None):
        DESKTOP_OVERRIDE = args.desktop_root
    _WRITE_ROOTS[:] = [HOME, CLAUDE] + desktop_roots(existing_only=False)

NEVER = {".credentials.json"}
JUNK = ["*.lock", "*.tmp", "*.pyc", "__pycache__", ".git", "node_modules", ".DS_Store", "*.log", "*.partial"]
MEDIA_EXT = {".docx", ".xlsx", ".pptx", ".pdf", ".zip", ".7z", ".rar", ".png", ".jpg", ".jpeg", ".gif", ".webp",
             ".mp4", ".mov", ".webm", ".ico", ".woff", ".woff2", ".ttf", ".otf", ".psd", ".ai", ".mp3", ".wav"}
REWRITE_EXT = {".jsonl", ".md", ".json", ".txt"}   # files whose CONTENT may hold remappable paths
MTIME_SLACK = 2.0                                  # zip timestamps have 2 s resolution
KEEP_BACKUPS = 3
TMP_PREFIX, TMP_SUFFIX = ".claude-sync-", ".partial"

# Secret-looking files never enter a bundle and are never restored from one. The .env rules (and the template names
# that stay allowed) are Earned Green's own secret filter (awbp/harness_checks.py is_secret_file); the rest are the
# usual key, certificate and credential file names. Matched case-insensitively on the file name.
SECRET_GLOBS = [".env*", "*.pem", "*.key", "*secret*", "*credential*", "id_rsa*", "id_dsa*", "id_ecdsa*", "id_ed25519*",
                "*.pfx", "*.p12", "auth.json", ".netrc", "_netrc", ".pgpass", ".pypirc", ".git-credentials", "*.kdbx",
                "*.keystore", "*.jks"]
SECRET_TEMPLATES = {".env.example", ".env.sample", ".env.template", ".env.dist"}
SECRET_DIRS = {".ssh", ".gnupg"}

def log(*a): print("[claude-sync]", *a)
def warn(*a): print("[claude-sync] WARNING:", *a)

def _user():
    """The OS user name, only as a label in a bundle's or backup's manifest. getpass.getuser() reads LOGNAME, USER,
    LNAME and USERNAME, then the password database, which Windows lacks (as does a container uid without a passwd
    entry); then the home folder's name is used rather than crash."""
    try:
        return getpass.getuser()
    except Exception:
        return Path(str(HOME)).name or "unknown"
def is_junk(rel): return any(fnmatch.fnmatch(p, g) for p in Path(rel).parts for g in JUNK) or Path(rel).name in NEVER

def is_secret(rel):
    parts = [p for p in re.split(r"[\\/]+", str(rel)) if p]
    if not parts: return False
    if any(p.lower() in SECRET_DIRS for p in parts[:-1]): return True
    n = parts[-1].lower()
    return n not in SECRET_TEMPLATES and any(fnmatch.fnmatchcase(n, g) for g in SECRET_GLOBS)

def _fmt_size(n):
    return f"{n / 1e6:.1f} MB" if n >= 1e6 else f"{n / 1e3:.1f} KB"

# --- filesystem helpers: long-path safe on Windows, atomic, and fenced when CLAUDE_SYNC_SANDBOX=1 -------------
def lp(p):
    s = str(p)
    if os.name == "nt":
        a = os.path.abspath(s)
        if len(a) >= 240 and not a.startswith("\\\\?\\"):
            return "\\\\?\\UNC\\" + a[2:] if a.startswith("\\\\") else "\\\\?\\" + a
    return s

def _inside(p, root):
    try:
        Path(os.path.abspath(str(p))).relative_to(os.path.abspath(str(root)))
        return True
    except ValueError:
        return False

def _guard(p):
    if SANDBOX and not any(_inside(p, r) for r in _WRITE_ROOTS):
        raise SystemExit(f"[claude-sync] sandbox: refusing to write outside {[str(r) for r in _WRITE_ROOTS]}: {p}")

def _mkdirs(p):
    _guard(p); os.makedirs(lp(p), exist_ok=True)

_TMP_SEQ = itertools.count(1)
def _tmp_name(folder):
    return Path(folder) / f"{TMP_PREFIX}{os.getpid()}-{next(_TMP_SEQ)}{TMP_SUFFIX}"

def _replace(src, dst):
    """os.replace, retried briefly: on Windows a virus scanner or indexer may hold the target for a moment."""
    for i in range(20):
        try:
            os.replace(lp(src), lp(dst)); return
        except PermissionError:
            if i == 19: raise
            time.sleep(0.05 * (i + 1))

def _fsync_dir(d):
    if os.name == "nt": return
    try:
        fd = os.open(lp(d), os.O_RDONLY)
        try: os.fsync(fd)
        finally: os.close(fd)
    except OSError: pass

def _atomic_write(p, data=None, chunks=None, mtime=None):
    """Write p all at once: a temp file in the same folder, flushed to disk, its time set, then renamed over p.
    A kill at any moment leaves either the old p or the complete new one (and at worst a temp file that the next
    run removes). The time is set again after the rename."""
    _guard(p); _mkdirs(Path(p).parent)
    tmp = _tmp_name(Path(p).parent)
    try:
        with open(lp(tmp), "wb") as fh:
            if data is not None: fh.write(data)
            for c in (chunks or ()): fh.write(c)
            fh.flush(); os.fsync(fh.fileno())
        if mtime is not None: os.utime(lp(tmp), (mtime, mtime))
        _replace(tmp, p)
    except BaseException:
        try: os.remove(lp(tmp))
        except OSError: pass
        raise
    if mtime is not None: _utime(p, mtime)
    _fsync_dir(Path(p).parent)

def _write_bytes(p, data, mtime=None):
    _atomic_write(p, data=data, mtime=mtime)

def _utime(p, t):
    _guard(p)
    try: os.utime(lp(p), (t, t))
    except OSError: pass

def _sweep_temps(folders):
    """Remove temp files a killed earlier run left behind (only this tool's own names)."""
    n = 0
    for d in folders:
        try: it = list(os.scandir(lp(d)))
        except OSError: continue
        for e in it:
            if e.name.startswith(TMP_PREFIX) and e.name.endswith(TMP_SUFFIX) and e.is_file():
                try: _guard(Path(d) / e.name); os.remove(e.path); n += 1
                except OSError: pass
    return n

def _exists(p): return os.path.exists(lp(p))
def _mtime(p):
    try: return os.stat(lp(p)).st_mtime
    except OSError: return None
def _read_bytes(p):
    with open(lp(p), "rb") as fh: return fh.read()

def _read_exact(f, n):
    out = b""
    while len(out) < n:
        c = f.read(n - len(out))
        if not c: break
        out += c
    return out

def compare_streams(fa, fb, n=1 << 20):
    """'same', 'a<b' (a is a proper prefix of b), 'b<a', or 'differ'. Reads both only as far as they agree."""
    while True:
        a, b = _read_exact(fa, n), _read_exact(fb, n)
        if a == b:
            if len(a) < n: return "same"
            continue
        k = min(len(a), len(b))
        if a[:k] != b[:k]: return "differ"
        return "a<b" if len(a) < len(b) else "b<a"

# =============================================================================================
# ARCHIVE SAFETY
# =============================================================================================
def unsafe_member(name):
    """Why an archive member name could write outside its folder (zip-slip), or None when it is safe."""
    if not name: return "empty name"
    if re.search(r"[\x00-\x1f]", name): return "control character"
    if name.startswith(("/", "\\")): return "absolute path"
    if re.match(r"^[A-Za-z]:", name): return "drive letter"
    for part in re.split(r"[\\/]", name[:-1] if name.endswith("/") else name):
        if part == "": return "empty path segment (absolute or network path)"
        if part.rstrip(" .") == "": return "'.' or '..' segment"
        if ":" in part: return "drive letter or stream name"
    return None

_DAMAGE = (zipfile.BadZipFile, zlib.error, EOFError, NotImplementedError)

def _damaged(zpath, err):
    log(f"the zip is incomplete or damaged: {zpath} ({type(err).__name__}: {err}).")
    log("If it is still syncing (OneDrive, Dropbox, iCloud), wait until it has fully downloaded (same size as on the"
        " machine that made it), then run this again. Nothing was changed.")
    return 2

# =============================================================================================
# THE CLAUDE DESKTOP APP: is it running?
# =============================================================================================
_APP_NAMES = {"claude.exe", "claude", "claude-desktop"}

def _win_processes():
    import ctypes
    from ctypes import wintypes
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    class PE(ctypes.Structure):
        _fields_ = [("dwSize", wintypes.DWORD), ("cntUsage", wintypes.DWORD), ("th32ProcessID", wintypes.DWORD),
                    ("th32DefaultHeapID", ctypes.c_size_t), ("th32ModuleID", wintypes.DWORD),
                    ("cntThreads", wintypes.DWORD), ("th32ParentProcessID", wintypes.DWORD),
                    ("pcPriClassBase", ctypes.c_long), ("dwFlags", wintypes.DWORD), ("szExeFile", ctypes.c_wchar * 260)]
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PE)]
    k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PE)]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    snap = k32.CreateToolhelp32Snapshot(0x2, 0)
    if not snap or snap == ctypes.c_void_p(-1).value:
        raise OSError("process list unavailable")
    out = []
    try:
        e = PE(); e.dwSize = ctypes.sizeof(PE)
        ok = k32.Process32FirstW(snap, ctypes.byref(e))
        while ok:
            if e.szExeFile.lower() in _APP_NAMES:
                path = None
                h = k32.OpenProcess(0x1000, False, e.th32ProcessID)      # PROCESS_QUERY_LIMITED_INFORMATION
                if h:
                    buf = ctypes.create_unicode_buffer(32768); n = wintypes.DWORD(32768)
                    if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)): path = buf.value
                    k32.CloseHandle(h)
                out.append((int(e.th32ProcessID), path))
            ok = k32.Process32NextW(snap, ctypes.byref(e))
    finally:
        k32.CloseHandle(snap)
    return out

def _posix_processes():
    out = []
    if sys.platform == "darwin":
        r = subprocess.run(["ps", "-axo", "pid=,comm="], capture_output=True, text=True, timeout=20)
        for line in r.stdout.splitlines():
            bits = line.strip().split(None, 1)
            if len(bits) == 2 and bits[0].isdigit() and os.path.basename(bits[1]).lower() in _APP_NAMES:
                out.append((int(bits[0]), bits[1]))
        return out
    for d in os.listdir("/proc"):
        if not d.isdigit(): continue
        try: exe = os.readlink(f"/proc/{d}/exe")
        except OSError: continue
        exe = exe[:-len(" (deleted)")] if exe.endswith(" (deleted)") else exe
        if os.path.basename(exe).lower() in _APP_NAMES: out.append((int(d), exe))
    return out

def running_desktop_app():
    """[(pid, executable)] of the running Claude desktop app. The app is Electron: its program folder holds
    resources/app.asar (Contents/Resources on macOS). The Claude Code CLI, also named claude, has none, so it does not
    count. Under CLAUDE_SYNC_SANDBOX=1 only processes started from inside the sandbox home count."""
    procs = _win_processes() if os.name == "nt" else _posix_processes()
    found = []
    for pid, exe in procs:
        if not exe: continue
        d = os.path.dirname(exe)
        if not (os.path.isfile(os.path.join(d, "resources", "app.asar"))
                or os.path.isfile(os.path.join(d, os.pardir, "Resources", "app.asar"))):
            continue
        if SANDBOX and not _inside(exe, HOME): continue
        found.append((pid, exe))
    return found

APP_RUNNING = ("the Claude desktop app is running{what}. It keeps conversations in memory and writes them back, which can"
               " undo what this command changes. Fully quit it first: right-click the Claude icon in the system tray"
               " (menu bar on macOS) and choose Quit; closing the window is not enough. Then run this command again"
               " from a terminal (PowerShell or Terminal), not from a Claude chat.")

def app_guard(args, dry):
    """None to go ahead, or an exit code. Dry runs only warn."""
    if getattr(args, "app_running_ok", False): return None
    try: procs = running_desktop_app()
    except Exception as e:
        log(f"could not check whether the Claude desktop app is running ({e}); make sure it is fully quit (tray icon too).")
        return None
    if not procs: return None
    what = f" ({len(procs)} process(es), e.g. {procs[0][1]})"
    if dry:
        warn(APP_RUNNING.format(what=what)); return None
    log(APP_RUNNING.format(what=what))
    log("Nothing was changed. (--app-running-ok skips this check; records the app holds may then be reverted.)")
    return 4

# =============================================================================================
# WHERE THINGS LIVE ON THIS MACHINE
# =============================================================================================
def detect_cloud_root():
    """The user's synced cloud folder (OneDrive / Dropbox / iCloud), from the environment."""
    for k in ("OneDrive", "OneDriveConsumer", "OneDriveCommercial"):
        v = os.environ.get(k)
        if v and Path(v).is_dir() and (not SANDBOX or _inside(v, HOME)):
            return Path(v)
    for c in [HOME / "OneDrive", *sorted(HOME.glob("OneDrive*")), HOME / "Dropbox",
              HOME / "Library" / "Mobile Documents" / "com~apple~CloudDocs", HOME / "iCloudDrive"]:
        if c.is_dir():
            return c
    return None

def _shell_folders():
    """Desktop / Documents as the OS reports them (Windows known folders, XDG user dirs). Only folders under HOME."""
    out = []
    if os.name == "nt" and not SANDBOX:
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                                r"Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders") as k:
                for name in ("Desktop", "Personal"):
                    try: out.append(Path(os.path.expandvars(winreg.QueryValueEx(k, name)[0])))
                    except OSError: pass
        except Exception: pass
    xdg = HOME / ".config" / "user-dirs.dirs"
    if xdg.is_file():
        for line in xdg.read_text(encoding="utf-8", errors="replace").splitlines():
            m = re.match(r'\s*XDG_(DESKTOP|DOCUMENTS)_DIR="(.+)"', line)
            if m: out.append(Path(m.group(2).replace("$HOME", str(HOME))))
    return [p for p in out if p.is_dir() and _inside(p, HOME)]

def known_folders():
    """Folders a repo root is likely to live in, most specific first: home, Desktop, Documents, the OS-reported
    Desktop/Documents, every cloud root, and every folder directly inside a cloud root (catches a Desktop
    redirected into OneDrive under ANY localized name)."""
    seen, out = set(), []
    clouds = [c for c in [HOME / "OneDrive", *sorted(HOME.glob("OneDrive*")), HOME / "Dropbox",
                          HOME / "Library" / "Mobile Documents" / "com~apple~CloudDocs", HOME / "iCloudDrive"] if c.is_dir()]
    cr = detect_cloud_root()
    if cr and cr not in clouds: clouds.insert(0, cr)
    cands = [HOME, HOME / "Desktop", HOME / "Documents", *_shell_folders(), *clouds]
    for c in clouds:
        try: cands.extend(sorted(d for d in c.iterdir() if d.is_dir() and not d.name.startswith(".")))
        except OSError: pass
    for c in cands:
        k = os.path.normcase(str(c))
        if c.is_dir() and k not in seen:
            seen.add(k); out.append(c)
    return out

def default_out():
    base = detect_cloud_root() or HOME
    return base / "claude-sync" / f"claude-{platform.node()}-{datetime.now().strftime('%Y%m%d')}.zip"

def detect_workstreams(extra):
    """Every folder literally named 'workstreams' under the cloud root and home (bounded depth, junk skipped)."""
    roots = [r for r in (detect_cloud_root(), HOME) if r]
    SKIP = {"node_modules", ".git", "AppData", "Library", ".cache", ".claude", ".vscode", "dist", "build",
            "__pycache__", ".next", "venv", ".venv"}
    found = []
    for root in roots:
        base_depth = len(root.parts)
        for dp, dirs, _ in os.walk(root):
            if len(Path(dp).parts) - base_depth >= 4:
                dirs[:] = []; continue
            dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
            for d in list(dirs):
                if d.lower() == "workstreams":
                    found.append(Path(dp) / d)
    seen, out = set(), []
    for c in found + [Path(p) for p in (extra or [])]:
        if not c.is_dir(): continue
        rc = os.path.normcase(str(c.resolve()))
        if rc not in seen and not _inside(c, CLAUDE):
            seen.add(rc); out.append(c)
    return out

def _backup_dir(): return CLAUDE / "backups"
def _meta_store(): return CLAUDE / "claude-sync" / "desktop-meta.json"
def _memory_base_store(): return CLAUDE / "claude-sync" / "memory-base.json"

def _rel_key(p):
    try: return Path(os.path.abspath(str(p))).relative_to(os.path.abspath(str(CLAUDE))).as_posix()
    except ValueError: return str(p)

def _load_json(p, default):
    try:
        v = json.loads(_read_bytes(p).decode("utf-8"))
        return v if isinstance(v, type(default)) else default
    except Exception:
        return default

# =============================================================================================
# PATHS AS TEXT (a bundle may come from another OS; never trust os.path with a foreign path)
# =============================================================================================
_SEP = re.compile(r"[\\/]+")

def split_path(p):
    parts = _SEP.split(str(p).strip())
    while len(parts) > 1 and parts[-1] == "": parts.pop()
    return parts

def is_win_path(p):
    p = str(p)
    return bool(re.match(r"^[A-Za-z]:([\\/]|$)", p)) or p.startswith("\\\\")

def _pkey(parts, win):
    return [x.lower() for x in parts] if win else list(parts)

def path_rel(p, root):
    """Parts of p below root, or None. Case-insensitive for Windows-style paths."""
    win = is_win_path(p) or is_win_path(root)
    a, b = _pkey(split_path(p), win), _pkey(split_path(root), win)
    if len(a) >= len(b) and a[:len(b)] == b:
        return split_path(p)[len(b):]
    return None

def same_path(a, b):
    r = path_rel(a, b)
    return r is not None and len(r) == 0

def join_like(root, parts):
    """Join parts onto root using root's own separator style."""
    if not parts: return str(root)
    sep = "\\" if is_win_path(root) else "/"
    return str(root).rstrip("\\/") + sep + sep.join(parts)

def norm_native(p):
    return os.path.normpath(p) if (is_win_path(p) == (os.name == "nt")) else p

_SLUG_MAX = 200

def _utf16_units(s):
    b = str(s).encode("utf-16-le")
    return [b[i] | (b[i + 1] << 8) for i in range(0, len(b), 2)]

def _js_hash36(s):
    """Math.abs(Java-style 32-bit string hash).toString(36), exactly as Claude Code computes it."""
    h = 0
    for u in _utf16_units(s): h = (h * 31 + u) & 0xFFFFFFFF
    h = abs(h - (1 << 32) if h >= (1 << 31) else h)
    out = ""
    while True:
        h, r = divmod(h, 36); out = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + out
        if not h: return out

def slugify(p):
    """Claude Code's project-folder name: every UTF-16 unit outside [a-zA-Z0-9] becomes '-'; past 200 characters
    the name is cut to 200 and '-<hash of the path>' is appended."""
    s = str(p)
    r = "".join(chr(u) if (48 <= u <= 57 or 65 <= u <= 90 or 97 <= u <= 122) else "-" for u in _utf16_units(s))
    return r if len(r) <= _SLUG_MAX else f"{r[:_SLUG_MAX]}-{_js_hash36(s)}"

def path_forms(src, dst):
    """(search, replace, kind) for every on-disk encoding of src: raw, JSON-escaped at depth 2/4/8, forward-slash,
    and the project-folder slug. Cross-OS: a Windows source mapped onto a POSIX target is written with '/'."""
    s, d = split_path(src), split_path(dst)
    sw, dw = is_win_path(src), is_win_path(dst)
    pairs = []
    if sw:
        for n in (8, 4, 2, 1):
            pairs.append((("\\" * n).join(s), ("\\" * n).join(d) if dw else "/".join(d), "path"))
    pairs.append(("/".join(s), "/".join(d), "path"))
    pairs.append((slugify(src.rstrip("\\/")), slugify(dst.rstrip("\\/")), "slug"))
    seen, out = set(), []
    for a, b, k in pairs:
        if a and a != b and a not in seen and len(a) > 3:
            seen.add(a); out.append((a, b, k))
    return out

_REMAP_CACHE = {}
def _compiled(remaps):
    key = tuple(remaps)
    if key not in _REMAP_CACHE:
        forms = [f for s, d in remaps for f in path_forms(s, d)]
        forms.sort(key=lambda f: -len(f[0]))
        _REMAP_CACHE[key] = [(re.compile(re.escape(a) + (r"(?![A-Za-z0-9])" if k == "slug" else r"(?![A-Za-z0-9_\-])")), b)
                             for a, b, k in forms]
    return _REMAP_CACHE[key]

def rewrite_text(text, remaps):
    """Single pass: every match is found in the ORIGINAL text (fast literal searches), overlaps go to the earliest
    and then longest match, and replaced text is never scanned again (a destination may contain a source form)."""
    spans = []
    for rx, b in _compiled(remaps):
        for m in rx.finditer(text):
            spans.append((m.start(), m.start() - m.end(), m.end(), b))
    if not spans: return text
    spans.sort()
    out, pos = [], 0
    for s, _, e, b in spans:
        if s < pos: continue
        out.append(text[pos:s]); out.append(b); pos = e
    out.append(text[pos:])
    return "".join(out)

def remap_path(p, remaps):
    """Map one absolute path through the remaps (longest source first). Returns p unchanged if none applies."""
    for s, d in sorted(remaps, key=lambda r: -len(r[0])):
        rel = path_rel(p, s)
        if rel is not None:
            return join_like(d, rel)
    return p

def remap_slug(slug, remaps):
    for s, d in sorted(remaps, key=lambda r: -len(r[0])):
        a, b = slugify(s.rstrip("\\/")), slugify(d.rstrip("\\/"))
        if slug == a or (slug.startswith(a) and not slug[len(a)].isalnum()):
            return b + slug[len(a):]
    return slug

# =============================================================================================
# TRANSCRIPTS: read titles and times exactly where the app reads them
# =============================================================================================
_MODEL_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,63}$")   # the app's own id filter for imported sessions
_GREETINGS = [re.compile(p, re.I) for p in (
    r"^(hi|hey|hello|good (morning|afternoon|evening))((\s*[,!]+\s*)|(\s+claude\b[,!:]+\s*))",
    r"^claude[,!:]+\s*", r"^(can|could|would|will) (you|we)( please)?[\s,]+", r"^please[\s,]+",
    r"^i('d| would)? (like|love|want|need) (you |us )?to[\s,]+")]
_SENTENCE = re.compile(r"^[^.!?]{8,79}[.!?](?=\s|$)")

def _ms(ts):
    if not isinstance(ts, str): return None
    try: return int(datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000)
    except Exception: return None

def norm_title(s, limit=80):
    """The app's title normalisation: collapse whitespace, trim, cut at 80 characters with an ellipsis."""
    t = " ".join(str(s).split())
    if not t: return None
    return t if len(t) <= limit else t[:limit].rstrip() + "…"

def prompt_title(text):
    """The app's fallback title from a first prompt: drop tags, links and greetings, keep the first sentence."""
    e = str(text)[:4096]
    m = re.search(r'<scheduled-task[^>]*\bname="([^"]+)"', e)
    t = m.group(1) if m else e
    t = re.sub(r"<[^>]*>", " ", t); t = re.sub(r'@"[^"]*"', " ", t)
    t = re.sub(r"@(?:\.{0,2}/|~/)\S+", " ", t); t = re.sub(r"https?://\S+", " ", t)
    t = " ".join(t.split())
    while True:
        before = t
        for rx in _GREETINGS: t = rx.sub("", t)
        t = t.strip()
        if t == before: break
    if not t: return None
    m = _SENTENCE.match(t)
    t = norm_title(m.group(0) if m else t).rstrip(".:, ")
    return (t[:1].upper() + t[1:]) if t else None

def _msg_text(o):
    c = (o.get("message") or {}).get("content")
    if isinstance(c, str): return c
    if isinstance(c, list):
        for b in c:
            if isinstance(b, dict) and b.get("type") == "text" and b.get("text"): return b["text"]
    return ""

def _json_lines(text):
    for line in text.splitlines():
        line = line.strip()
        if not line or line[0] != "{": continue
        try: o = json.loads(line)
        except Exception: continue
        if isinstance(o, dict): yield o

def iter_head(fh, max_lines=200):
    """The first JSON objects of a conversation, line by line from a binary file object. Lines are read whole, so a
    first message bigger than any fixed-size head read (a pasted document) cannot hide the cwd or the times."""
    for _ in range(max_lines):
        raw = fh.readline()
        if not raw: return
        line = raw.decode("utf-8", "replace").strip()
        if not line or line[0] != "{": continue
        try: o = json.loads(line)
        except Exception: continue
        if isinstance(o, dict): yield o

def head_objs(path, max_lines=200):
    try:
        with open(lp(path), "rb") as fh: return list(iter_head(fh, max_lines))
    except OSError:
        return []

def _read_tail(path, n=1048576):
    with open(lp(path), "rb") as fh:
        fh.seek(0, 2); size = fh.tell(); fh.seek(max(0, size - n))
        data = fh.read().decode("utf-8", "replace")
    if size > n: data = data.split("\n", 1)[-1]
    return data

def last_timestamp_ms(path_or_bytes):
    text = path_or_bytes[-1048576:].decode("utf-8", "replace") if isinstance(path_or_bytes, bytes) else _read_tail(path_or_bytes)
    last = None
    for o in _json_lines(text):
        m = _ms(o.get("timestamp"))
        if m: last = m
    return last

def legacy_head(objs):
    """(title claude-sync <= 2.x wrote, whether it cut the prompt): the first real user message's first 60 characters."""
    for o in objs:
        if o.get("type") == "user" and not o.get("isSidechain"):
            txt = " ".join((_msg_text(o) or "").split())
            if txt and txt[0] != "<" and not txt.startswith("/") and not txt.startswith("Caveat"):
                return txt[:60], len(txt) > 60
    return "Restored session", True

def legacy_title(path=None, objs=None):
    return legacy_head(objs if objs is not None else head_objs(path))[0]

def _scan_title_lines(lines, info):
    """The last custom-title / ai-title and any relocation, from a conversation's lines (text)."""
    relocated = None
    for line in lines:
        if '"custom-title"' in line or '"ai-title"' in line or '"relocated"' in line:
            for o in _json_lines(line):
                t = o.get("type")
                if t == "custom-title" and isinstance(o.get("customTitle"), str):
                    info["custom_title"] = norm_title(o["customTitle"]) or info.get("custom_title")
                elif t == "ai-title" and isinstance(o.get("aiTitle"), str):
                    info["ai_title"] = norm_title(o["aiTitle"]) or info.get("ai_title")
                elif t == "relocated" and isinstance(o.get("relocatedCwd"), str) and o["relocatedCwd"]:
                    relocated = o["relocatedCwd"]
    return relocated

def _sidecar(raw):
    try:
        v = json.loads(raw.decode("utf-8")).get("customTitle")
        return norm_title(re.sub(r"[\x00-\x1f\x7f-\x9f]", " ", v)) if isinstance(v, str) else None
    except Exception:
        return None

def _blank_info():
    return {"cwd": None, "first_ms": None, "last_ms": None, "custom_title": None, "sidecar_title": None,
            "ai_title": None, "prompt_title": None, "model": None, "permission_mode": None, "mtime_ms": None}

def _take_head(info, head):
    info["legacy_title"], info["legacy_cut"] = legacy_head(head)
    for o in head:
        if info["first_ms"] is None: info["first_ms"] = _ms(o.get("timestamp"))
        if info["cwd"] is None and isinstance(o.get("cwd"), str) and o["cwd"]: info["cwd"] = o["cwd"]
        if (info["prompt_title"] is None and o.get("type") == "user" and not o.get("isSidechain")
                and not o.get("isMeta")):
            info["prompt_title"] = prompt_title(_msg_text(o) or "") or None

def _take_tail(info, text):
    for o in _json_lines(text):
        m = _ms(o.get("timestamp"))
        if m: info["last_ms"] = m
        if o.get("type") == "assistant":
            mdl = (o.get("message") or {}).get("model")
            if isinstance(mdl, str) and mdl and mdl != "<synthetic>": info["model"] = mdl
        if o.get("type") == "user" and isinstance(o.get("permissionMode"), str) and o["permissionMode"]:
            info["permission_mode"] = o["permissionMode"]

def analyze_transcript(path):
    """Everything the app derives from a conversation file: cwd, first/last activity, title, model, permission mode."""
    info = _blank_info()
    mt = _mtime(path)
    info["mtime_ms"] = int(mt * 1000) if mt else None
    try:
        _take_head(info, head_objs(path))
        with open(lp(path), "r", encoding="utf-8", errors="replace") as fh:
            relocated = _scan_title_lines(fh, info)
        if relocated: info["cwd"] = relocated
        _take_tail(info, _read_tail(path))
    except OSError:
        pass
    side = Path(path).parent / Path(path).stem / "custom-title.json"
    if _exists(side):
        info["sidecar_title"] = _sidecar(_read_bytes(side))
    if info["first_ms"] is None: info["first_ms"] = info["last_ms"]
    return info

TAIL_BYTES = 1048576

def analyze_stream(fh, remaps=None, mtime_ms=None, sidecar_raw=None):
    """analyze_transcript for a conversation read once, line by line, from a binary stream (a bundle entry), its
    paths remapped the way unpack writes them: the same fields from the same places (the first 200 lines, every
    title line, the last megabyte). Also '_head_cwd' and '_entrypoint', as _head_meta reads them from a file."""
    info = _blank_info()
    info["mtime_ms"] = mtime_ms
    head, tail, size = [], deque(), [0]
    def lines():
        for i, raw in enumerate(fh):
            text = raw.decode("utf-8", "replace")
            if remaps: text = rewrite_text(text, remaps)
            if i < 200: head.append(text)
            tail.append(text); size[0] += len(text)
            while size[0] > TAIL_BYTES and len(tail) > 1: size[0] -= len(tail.popleft())
            yield text
    relocated = _scan_title_lines(lines(), info)
    objs = []
    for line in head:
        line = line.strip()
        if not line or line[0] != "{": continue
        try: o = json.loads(line)
        except Exception: continue
        if isinstance(o, dict): objs.append(o)
    _take_head(info, objs)
    if relocated: info["cwd"] = relocated
    _take_tail(info, "".join(tail))
    if sidecar_raw is not None: info["sidecar_title"] = _sidecar(sidecar_raw)
    if info["first_ms"] is None: info["first_ms"] = info["last_ms"]
    info["_head_cwd"] = next((o["cwd"] for o in objs if isinstance(o.get("cwd"), str) and o["cwd"]), None)
    info["_entrypoint"] = next((o["entrypoint"] for o in objs if isinstance(o.get("entrypoint"), str)), None)
    return info

def app_title_pick(info):
    """The title the app itself shows from the conversation's own title records: renamed, rename file, AI title."""
    for k in ("custom_title", "sidecar_title", "ai_title"):
        if info.get(k): return info[k]
    return None

def is_legacy(title, title_source, lt, cut, info_fn):
    """A record that claude-sync <= 2.x wrote: its title is the first prompt's first 60 characters. When the prompt was
    longer (the title stops mid-sentence) that is decisive. When the whole prompt fits, the app may have chosen the
    same words itself, so it counts as 2.x only if the conversation carries a custom or AI title that the app would
    show instead of it."""
    if not title or title_source in ("user", "tool") or lt is None or title != lt: return False
    if cut: return True
    pick = app_title_pick(info_fn() or {})
    return bool(pick) and pick != title

def best_title(info):
    """Same order as Claude Code: in-file custom title, then the rename side file, then the AI title, then the prompt.
    A custom title identical to claude-sync 2.x's cut first-prompt title is that tool's artifact (the app writes a
    listed title back into the conversation), so it is skipped."""
    legacy = {info.get("legacy_title_src")} | ({info.get("legacy_title")} if info.get("legacy_cut") else set())
    legacy.discard(None)
    for k, strong in (("custom_title", True), ("sidecar_title", True), ("ai_title", True), ("prompt_title", False)):
        v = info.get(k)
        if v and not (k != "prompt_title" and v in legacy): return v, strong
    return None, False

# =============================================================================================
# DESKTOP APP REGISTRY  <root>/<account>/<org>/local_<id>.json, one compact JSON object per conversation.
# The app lists conversations from here, orders them by max(lastActivityAt, lastFocusedAt), shows "title",
# and never re-lists a conversation whose id has a deleted_<id> tombstone.
# =============================================================================================
SAFE_META = {"title": str, "titleSource": str, "previousTitles": list, "titleTurn": int, "createdAt": int,
             "lastActivityAt": int, "lastFocusedAt": int, "isArchived": bool, "isStarred": bool, "model": str,
             "effort": str, "permissionMode": str, "completedTurns": int}

def desktop_roots(existing_only=True):
    if DESKTOP_OVERRIDE:
        cands = [Path(x) for x in DESKTOP_OVERRIDE.split(os.pathsep) if x]
    else:
        cands = []
        ud = os.environ.get("CLAUDE_USER_DATA_DIR")
        if ud: cands.append(Path(ud) / "claude-code-sessions")
        s = platform.system()
        if s == "Windows":
            if os.environ.get("APPDATA"): cands.append(Path(os.environ["APPDATA"]) / "Claude" / "claude-code-sessions")
            la = os.environ.get("LOCALAPPDATA")
            if la:   # Microsoft Store (MSIX) installs keep app data in the package's private folder
                cands.extend(sorted((Path(la) / "Packages").glob("Claude_*/LocalCache/Roaming/Claude/claude-code-sessions")))
        elif s == "Darwin":
            cands.append(HOME / "Library" / "Application Support" / "Claude" / "claude-code-sessions")
        else:
            xdg = os.environ.get("XDG_CONFIG_HOME")
            cands.append((Path(xdg) if xdg else HOME / ".config") / "Claude" / "claude-code-sessions")
        if SANDBOX: cands = [c for c in cands if _inside(c, HOME)]
    if not existing_only: return cands
    out = []
    for c in cands:
        if c.is_dir() and not any(_samefile(c, o) for o in out):
            out.append(c)
    return out

def _samefile(a, b):
    try: return os.path.samefile(a, b)
    except OSError: return False

def org_dirs(root):
    out = []
    try:
        for acct in root.iterdir():
            if acct.is_dir():
                out.extend(d for d in acct.iterdir() if d.is_dir())
    except OSError: pass
    return out

_ID_RX = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")

def current_account(root):
    """The Claude account the desktop app is signed in to now, from its own config.json ('lastKnownAccountUuid',
    next to claude-code-sessions), or None. The registry's first folder level is that account id."""
    v = _load_json(Path(root).parent / "config.json", {}).get("lastKnownAccountUuid")
    return v if isinstance(v, str) and _ID_RX.match(v) else None

def describe_orgs(root, signed_in=None):
    lines = []
    for d in org_dirs(root):
        recs = list(d.glob("local_*.json"))
        newest = max((f.stat().st_mtime for f in recs), default=None)
        when = datetime.fromtimestamp(newest).strftime("%Y-%m-%d %H:%M") if newest else "never"
        mark = "  <- signed in now" if signed_in and d.parent.name == signed_in else ""
        lines.append(f"    --account {d.parent.name} --org {d.name}   ({len(recs)} conversation record(s), newest {when}){mark}")
    return lines or ["    (no account folders yet)"]

def choose_org(root, account=None, org=None):
    """(org folder, None) or (None, message). The folder of the account the app is signed in to now (or the one the
    user names); never a guess: another account's folder is never used because it was touched more recently."""
    root = Path(root)
    for v in (account, org):
        if v is not None and not _ID_RX.match(v):
            return None, f"not an account or organisation id: {v!r}"
    signed = current_account(root)
    acct = account or signed
    if not acct:
        return None, "\n".join([f"cannot tell which Claude account the desktop app is signed in to (no lastKnownAccountUuid"
                                f" in {Path(root).parent / 'config.json'}). Choose the account folder to use:",
                                *describe_orgs(root), "and run the same command again with those two options."])
    adir = root / acct
    orgs = [d for d in adir.iterdir() if d.is_dir()] if adir.is_dir() else []
    if org:
        if (adir / org).is_dir(): return adir / org, None
        return None, "\n".join([f"no folder {acct}/{org} in {root}. The account folders here:", *describe_orgs(root, signed)])
    if orgs and not account:
        # cross-check the app's marker against where the app last wrote a record (claude-sync's own writes carry
        # the source record's time, so they never make an account look recent): if they disagree, ask
        newest = max(((f.stat().st_mtime, d) for d in org_dirs(root) for f in d.glob("local_*.json")),
                     key=lambda x: x[0], default=(None, None))[1]
        if newest is not None and newest.parent.name != acct:
            return None, "\n".join([
                f"the app's config names account {acct} as signed in, but the newest conversation record is in account"
                f" {newest.parent.name}. To be sure nothing is written into the wrong account, choose the folder:",
                *describe_orgs(root, signed), "and run the same command again with those two options."])
    if len(orgs) == 1: return orgs[0], None
    if not orgs:
        return None, "\n".join([
            f"the desktop app is signed in to account {acct}, which has no conversation folder here yet. Start Claude,"
            " open the Code tab in this account and start one conversation (that creates its folder), fully quit"
            " Claude (tray icon too), then run this again. Nothing is written into another account by guesswork;"
            " to choose a folder yourself, add one of:", *describe_orgs(root, signed)])
    return None, "\n".join([f"account {acct} has several organisation folders; choose one with --org:",
                            *describe_orgs(root, signed)])

def target_orgs(account=None, org=None):
    """([(root, org folder)], None) for every desktop registry here, or ([], message) when one can't be chosen."""
    out = []
    for root in desktop_roots():
        d, err = choose_org(root, account, org)
        if err: return [], err
        out.append((root, d))
    return out, None

def load_registry(org):
    by_cli, cwds, tomb = {}, [], set()
    for f in org.iterdir():
        n = f.name
        if n.startswith("deleted_"): tomb.add(n[len("deleted_"):]); continue
        if not (n.startswith("local_") and n.endswith(".json")): continue
        try: o = json.loads(f.read_text(encoding="utf-8"))
        except Exception: continue
        if not isinstance(o, dict): continue
        if isinstance(o.get("cliSessionId"), str): by_cli.setdefault(o["cliSessionId"], (f, o))
        if isinstance(o.get("cwd"), str): cwds.append(o["cwd"])
    return by_cli, cwds, tomb

def _mtime_ms(p):
    t = _mtime(p)
    return int(t * 1000) if t else None

def read_desktop_meta():
    """Pack side: the app's own view of every conversation (safe fields only, plus the record's own time) and the
    deletion tombstones."""
    sessions, tomb = {}, set()
    for root in desktop_roots():
        for org in org_dirs(root):
            by_cli, _, t = load_registry(org)
            tomb |= t
            for cli, (f, o) in by_cli.items():
                m = {k: o[k] for k, typ in SAFE_META.items() if isinstance(o.get(k), typ) and not (typ is int and isinstance(o.get(k), bool))}
                if "previousTitles" in m and not all(isinstance(x, str) for x in m["previousTitles"]): m.pop("previousTitles")
                rt = _mtime_ms(f)
                if rt: m["_recordMtime"] = rt
                old = sessions.get(cli)
                if old is None or m.get("lastActivityAt", 0) > old.get("lastActivityAt", 0):
                    sessions[cli] = m
    return {"sessions": sessions, "tombstones": sorted(tomb)}

def _trusted_paths():
    out = []
    for p in (HOME / ".claude.json", CLAUDE / ".claude.json"):
        try: o = json.loads(p.read_text(encoding="utf-8"))
        except Exception: continue
        for k, v in (o.get("projects") or {}).items():
            if isinstance(v, dict) and v.get("hasTrustDialogAccepted"): out.append(k)
    return out

def _last_activity(meta, info):
    """The source app's own lastActivityAt when it has a native record (it stamps a turn when the turn starts, so
    copying it reproduces the source app's order exactly); otherwise the conversation's last timestamp. A record
    claude-sync 2.x invented may be stale, so for it the later of the two wins."""
    meta = meta or {}
    if meta.get("lastActivityAt") and not meta.get("_legacy"):
        return int(meta["lastActivityAt"])
    return max(meta.get("lastActivityAt") or 0, info.get("last_ms") or 0) or None

def build_entry(cli, cwd, info, meta, now_ms):
    """A registry record shaped like the one the app writes when it adopts a CLI conversation itself."""
    meta = meta or {}
    e = {"sessionId": "local_" + cli, "cliSessionId": cli, "cwd": cwd, "originCwd": cwd}
    title, _ = best_title(info)
    if meta.get("title"):
        e["title"], e["titleSource"] = meta["title"], meta.get("titleSource") or "auto"
    elif title:
        e["title"], e["titleSource"] = title, "auto"
    for k in ("previousTitles", "titleTurn", "completedTurns"):
        if k in meta: e[k] = meta[k]
    created = meta.get("createdAt") or info.get("first_ms") or info.get("mtime_ms") or now_ms
    last = _last_activity(meta, info) or info.get("mtime_ms") or created
    e["createdAt"], e["lastActivityAt"] = int(created), int(last)
    e["lastFocusedAt"] = int(meta.get("lastFocusedAt") or last)
    e["indexedAt"] = now_ms
    e["isArchived"] = bool(meta.get("isArchived", False))
    if meta.get("isStarred"): e["isStarred"] = True
    model = meta.get("model") or info.get("model")
    if isinstance(model, str) and _MODEL_RX.match(model): e["model"] = model
    if isinstance(meta.get("effort"), str) and _MODEL_RX.match(meta["effort"]): e["effort"] = meta["effort"]
    pm = meta.get("permissionMode") or info.get("permission_mode")
    if isinstance(pm, str) and _MODEL_RX.match(pm):
        e["permissionMode"] = "acceptEdits" if pm == "bypassPermissions" else pm   # the app downgrades it too
    e["sessionPermissionUpdates"], e["alwaysAllowedReasons"] = [], []
    return e

def _pick_title(old, meta, local_t, base, restored):
    """(title, titleSource) to adopt from the source record, or (None, None) to keep the local one. Record level,
    newer wins: when only one side renamed since the last sync (base = the source title this machine last took in),
    that rename wins; otherwise the record written later wins (its own file time, carried in the bundle)."""
    lt, it = old.get("title"), meta.get("title")
    ls, is_ = old.get("titleSource") or "auto", meta.get("titleSource") or "auto"
    if not it or (lt, ls) == (it, is_): return None, None
    b = (base or {}).get("title") if not (base or {}).get("_legacy") else None
    if b is not None:
        if lt == b and it != b: return it, is_
        if it == b and lt != b: return None, None
    src_t = meta.get("_recordMtime")
    if src_t and local_t is not None:
        return (it, is_) if src_t > local_t + MTIME_SLACK * 1000 else (None, None)
    if restored and ls not in ("user", "tool"):          # an older bundle without record times
        return it, is_
    return None, None

def refresh_entry(old, cli, info_fn, meta, restored, legacy, local_t=None, base=None):
    """Changes for an existing record. Times only ever move forward; the title follows the newer record (see
    _pick_title); a record claude-sync <= 2.x wrote is repaired from the source app's or the conversation's title."""
    meta = meta or {}
    ch = {}
    if restored or legacy:
        new_last = _last_activity(meta, info_fn())
    else:
        new_last = meta.get("lastActivityAt")
    if new_last and new_last > (old.get("lastActivityAt") or 0): ch["lastActivityAt"] = int(new_last)
    f = meta.get("lastFocusedAt")
    if isinstance(f, int) and not isinstance(f, bool) and f > (old.get("lastFocusedAt") or 0): ch["lastFocusedAt"] = f
    if not isinstance(old.get("createdAt"), int):
        c = meta.get("createdAt") or info_fn().get("first_ms")
        if c: ch["createdAt"] = int(c)
    src_title = meta.get("title") if not meta.get("_legacy") else None
    t = s = None
    if legacy:
        if src_title: t, s = src_title, meta.get("titleSource") or "auto"
        else:
            t, strong = best_title(info_fn()); s = "auto"
            if not strong: t = None
    elif src_title:
        t, s = _pick_title(old, meta, local_t, base, restored)
    elif restored and old.get("titleSource") not in ("user", "tool"):
        t, strong = best_title(info_fn()); s = "auto"
        if not strong: t = None
    if t and (t != old.get("title") or s != old.get("titleSource", "auto")):
        ch["title"], ch["titleSource"] = t, s
        if src_title and t == src_title:
            for k in ("previousTitles", "titleTurn"):
                if k in meta and meta[k] != old.get(k): ch[k] = meta[k]
    src_t = meta.get("_recordMtime")
    if src_t and local_t is not None and src_t > local_t + MTIME_SLACK * 1000 and not meta.get("_legacy"):
        if "isArchived" in meta and bool(meta["isArchived"]) != bool(old.get("isArchived", False)):
            ch["isArchived"] = bool(meta["isArchived"])
        if bool(meta.get("isStarred")) != bool(old.get("isStarred", False)):
            ch["isStarred"] = bool(meta.get("isStarred"))
    if legacy and isinstance(old.get("model"), str) and not meta.get("model"):
        mdl = info_fn().get("model")
        if mdl and old["model"] != mdl: ch["model"] = mdl       # claude-sync <= 2.x wrote a fixed model id
    return ch

def _write_record(path, obj, mtime_ms=None):
    """Registry records are written atomically. Their file time is the time of the record they came from (never
    'now'), so a record claude-sync writes never looks newer than a later rename on the other machine."""
    _write_bytes(path, json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8"),
                 mtime=(mtime_ms / 1000.0) if mtime_ms else None)

def strip_legacy(m):
    """The source app lists this conversation under a record claude-sync <= 2.x invented: keep its times and flags,
    drop the invented title / model / effort / permission mode, and let the conversation's own times win."""
    m = {k: v for k, v in m.items() if k not in ("title", "titleSource", "model", "effort", "permissionMode")}
    m["_legacy"] = True
    return m

def _titles_in_zip(zf, arc):
    info = {}
    try:
        with zf.open(arc) as fh:
            _scan_title_lines(io.TextIOWrapper(fh, encoding="utf-8", errors="replace"), info)
    except Exception: pass
    side = arc[:-len(".jsonl")] + "/custom-title.json"
    try: info["sidecar_title"] = _sidecar(zf.read(side))
    except Exception: pass
    return info

def mark_legacy_in_bundle(zf, project_arcs, dmeta, remaps):
    """Recognise 2.x records against the bundle's ORIGINAL conversation: after a remap the restored text (and so
    its first 60 characters) can differ from what 2.x saw. A cut 2.x title, remapped like the conversation, is kept
    so a copy of it that the app wrote back into the conversation is recognised too."""
    sessions = dmeta.get("sessions") or {}
    for arc in project_arcs:
        if arc.count("/") != 4 or not arc.endswith(".jsonl"): continue
        cli = arc.split("/")[-1][:-6]
        m = sessions.get(cli)
        if not m or not m.get("title") or m.get("titleSource") in ("user", "tool") or m.get("_legacy"): continue
        try:
            with zf.open(arc) as fh: lt, cut = legacy_head(list(iter_head(fh)))
        except Exception: continue
        if not is_legacy(m["title"], m.get("titleSource"), lt, cut, lambda: _titles_in_zip(zf, arc)): continue
        sessions[cli] = strip_legacy(m)
        if cut: sessions[cli]["_legacy_title"] = rewrite_text(lt, remaps) if remaps else lt

def _info(jsonl, m):
    info = analyze_transcript(jsonl)
    if m and m.get("_legacy_title"): info["legacy_title_src"] = m["_legacy_title"]
    return info

def _lazy_info(jsonl, m):
    box = {}
    def get():
        if "v" not in box: box["v"] = _info(jsonl, m) if jsonl else {}
        return box["v"]
    return get

def _spec_info(sp, m):
    """The conversation's info for a spec: read from its file, or given (a dry run reads it from the bundle)."""
    pre = sp.get("info")
    if pre is None: return _lazy_info(sp.get("jsonl"), m)
    v = dict(pre)
    if m and m.get("_legacy_title"): v["legacy_title_src"] = m["_legacy_title"]
    return lambda: v

def _int(v):
    return v if isinstance(v, int) and not isinstance(v, bool) else None

def _order_ms(o):
    """Where the app lists a record: by the later of its last activity and last focus."""
    return max(_int(o.get("lastActivityAt")) or 0, _int(o.get("lastFocusedAt")) or 0)

def _with_sibling(m, o, o_mtime, o_legacy):
    """The meta to create a record from when another account on this machine already lists the conversation (the
    app signed in to a new account on the same PC): that record's own created, last activity and last focus times
    and its archived and pinned flags, so the new account lists the conversation where and how the old one does.
    A source record (from a bundle or an earlier sync) still wins where it is newer: times only move forward past
    it, and its flags win when it was written later. A name the user (or a tool) gave there is taken with its
    titleSource: as 'auto' the app may replace it with an AI title later, and a name kept only in the app's record
    was lost (verify-3.1.1 N1); a newer source record's own, different title still wins. A 2.x record's times count
    the way a 2.x source record's do (a later last message in the conversation wins), and its title is never taken."""
    m = dict(m or {})
    c = _int(o.get("createdAt"))
    if c: m["createdAt"] = c
    la, ma = _int(o.get("lastActivityAt")), _int(m.get("lastActivityAt"))
    if la and (ma is None or la >= ma):
        m["lastActivityAt"] = la
        if o_legacy: m["_legacy"] = True
        else: m.pop("_legacy", None)
    lf, mf = _int(o.get("lastFocusedAt")), _int(m.get("lastFocusedAt"))
    if lf and (mf is None or lf > mf): m["lastFocusedAt"] = lf
    src_t = m.get("_recordMtime")
    newer = bool(src_t and o_mtime and src_t > o_mtime + MTIME_SLACK * 1000)
    if not newer:
        for k in ("isArchived", "isStarred"):
            if isinstance(o.get(k), bool): m[k] = o[k]
    t = o.get("title")
    if (not o_legacy and isinstance(t, str) and t and o.get("titleSource") in ("user", "tool")
            and (not newer or not m.get("title") or m.get("title") == t)):
        m["title"], m["titleSource"] = t, o["titleSource"]
    return m

def register_desktop(specs, meta=None, dry=False, restored=frozenset(), base=None, account=None, org=None, listing=False):
    """specs: [{cli, cwd, jsonl}] (or 'info' instead of 'jsonl'). Creates missing records, refreshes existing ones
    (restored or legacy conversations, and records the source machine changed later), skips tombstoned ones, all in
    the account the app is signed in to (or --account/--org). A record created for a conversation that another
    account on this machine already lists takes that record's times and flags (_with_sibling). Returns a stats dict
    (stats['app'] False when no desktop app; stats['touched'] the existing record files it changes; stats['error']
    when no account folder can be chosen; with listing, stats['list'] what it adds or retitles, for a dry run)."""
    meta = meta or {"sessions": {}, "tombstones": []}
    base_s = (base or {}).get("sessions") or {}
    src_tomb = set(meta.get("tombstones") or [])
    st = {"app": False, "created": 0, "refreshed": 0, "deleted_skipped": 0, "programmatic": 0, "unknown": set(),
          "no_org": False, "touched": [], "error": None, "list": []}
    if not desktop_roots(): return st
    st["app"] = True
    targets, err = target_orgs(account, org)
    if err:
        st["error"] = err; return st
    now_ms = int(time.time() * 1000)
    trusted = _trusted_paths()
    for root, org in targets:
        by_cli, cwds, tomb = load_registry(org)
        others = {}                             # cli -> (order, record file, record) in the other accounts here
        for other in org_dirs(root):            # a conversation deleted in any account here stays deleted
            if other == org: continue
            o_by_cli, _, o_tomb = load_registry(other)
            tomb |= o_tomb
            for c, (f, o) in o_by_cli.items():
                k = (_order_ms(o), _mtime_ms(f) or 0)
                if c not in others or k > others[c][0]: others[c] = (k, f, o)
        known = cwds + trusted
        for sp in specs:
            cli, cwd, jsonl, pre = sp["cli"], sp.get("cwd"), sp.get("jsonl"), sp.get("info")
            if not cwd: continue
            if cli in tomb or cli in src_tomb:
                st["deleted_skipped"] += 1; continue
            m = (meta.get("sessions") or {}).get(cli)
            if pre is not None: lt, cut = pre.get("legacy_title"), bool(pre.get("legacy_cut"))
            else: lt, cut = legacy_head(head_objs(jsonl)) if jsonl else (None, False)
            plain_fn = (lambda: pre) if pre is not None else _lazy_info(jsonl, None)
            if m and (jsonl or pre is not None) and not m.get("_legacy") and is_legacy(m.get("title"), m.get("titleSource"), lt, cut, plain_fn):
                m = strip_legacy(m)
            info_fn = _spec_info(sp, m)
            if cli in by_cli:
                f, old = by_cli[cli]
                local_t = _mtime_ms(f)
                if not jsonl and pre is None:                        # dry run from a bundle without its content
                    src_t = (m or {}).get("_recordMtime")
                    if cli in restored or (src_t and local_t and src_t > local_t + MTIME_SLACK * 1000): st["refreshed"] += 1
                    continue
                legacy = is_legacy(old.get("title"), old.get("titleSource"), lt, cut, info_fn)
                ch = refresh_entry(old, cli, info_fn, m, cli in restored, legacy, local_t, base_s.get(cli))
                if ch:
                    if listing and "title" in ch:
                        st["list"].append(("retitle", ch["title"], old.get("cwd") or cwd,
                                           ch.get("lastActivityAt") or _int(old.get("lastActivityAt")), _order_ms(dict(old, **ch))))
                    if not dry:
                        old.update(ch)
                        _write_record(f, old, max(local_t or 0, (m or {}).get("_recordMtime") or 0) or None)
                    st["refreshed"] += 1; st["touched"].append(f)
                continue
            if str(sp.get("entrypoint") or "").startswith("sdk"):    # headless / programmatic runs stay out
                st["programmatic"] += 1; continue
            if not any(path_rel(cwd, k) is not None for k in known):
                st["unknown"].add(cwd); continue
            if cli in others:                   # the same conversation as another account here lists it
                _, sf, so = others[cli]
                m = _with_sibling(m, so, _mtime_ms(sf), is_legacy(so.get("title"), so.get("titleSource"), lt, cut, plain_fn))
            if not dry or listing:
                e = build_entry(cli, norm_native(cwd), info_fn(), m, now_ms)
                if listing: st["list"].append(("add", e.get("title"), e["cwd"], e["lastActivityAt"], _order_ms(e)))
            if not dry:
                p = org / (e["sessionId"] + ".json")
                _write_record(p, e, (m or {}).get("_recordMtime") or e["lastActivityAt"])
                by_cli[cli] = (p, e)
            st["created"] += 1
    return st

LIST_MAX = 500

def _fmt_list(st):
    """What a dry run would add to the app's list or retitle, newest first as the app lists them: last activity
    (local time), title and project folder. Never any message content."""
    rows = sorted(st.get("list") or [], key=lambda r: -(r[4] or 0))
    if not rows: return []
    out = [f"conversations it would add or retitle ({len(rows)}), newest first:"]
    for kind, title, cwd, last, _ in rows[:LIST_MAX]:
        try: when = datetime.fromtimestamp(last / 1000).strftime("%Y-%m-%d %H:%M") if last else "time unknown"
        except (OverflowError, OSError, ValueError): when = "time unknown"
        t = " ".join(str(title).split()) if title else "(untitled)"
        out.append(f"   {kind:<7}  {when}  {t}  [{cwd}]")
    if len(rows) > LIST_MAX: out.append(f"   ... +{len(rows) - LIST_MAX} more")
    return out

def _fmt_register(st, dry):
    if not st["app"]:
        return "desktop app not detected on this machine; nothing to register"
    if st.get("error"):
        return st["error"]
    v = "would " if dry else ""
    msg = (f"{v}register {st['created']} new conversation(s), {v}refresh {st['refreshed']}, "
           f"skip {st['deleted_skipped']} deleted in the app, {st['programmatic']} headless (SDK) run(s)")
    if st["no_org"]:
        msg += "; the app has no Code conversation yet: open the Code tab once, then run: python sync_claude.py register"
    if st["unknown"]:
        msg += (f"; {len(st['unknown'])} folder(s) the app has not opened yet [{', '.join(sorted(st['unknown']))}]"
                " - open each once in the desktop app, then run: python sync_claude.py register")
    return msg

# =============================================================================================
# BACKUPS: a restore point holds the current copy of exactly the files a command is about to change
# =============================================================================================
def write_backup(kind, paths):
    """(zip, files, bytes) or (None, 0, 0) when there is nothing to save. Raises OSError if a file can't be read,
    before anything was changed."""
    seen, todo = set(), []
    for p in paths:
        k = os.path.normcase(os.path.abspath(str(p)))
        if k not in seen and _exists(p) and os.path.isfile(lp(p)):
            seen.add(k); todo.append(Path(p))
    if not todo: return None, 0, 0
    bdir = _backup_dir(); _mkdirs(bdir)
    out = bdir / f"pre-{kind}-{NOW}.zip"
    i = 2
    while _exists(out): out = bdir / f"pre-{kind}-{NOW}-{i}.zip"; i += 1
    tmp = _tmp_name(bdir); _guard(tmp); _guard(out)
    restores = []
    try:
        with zipfile.ZipFile(lp(tmp), "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
            for n, p in enumerate(todo, 1):
                arc = f"files/{n:06d}"
                zf.write(lp(p), arc)
                restores.append({"arc": arc, "path": str(p), "mtime": _mtime(p)})
            zf.writestr("manifest.json", json.dumps({
                "tool": "claude-sync", "kind": "backup", "made_by": kind, "version": VERSION, "format": FORMAT,
                "created_at": NOW, "source": {"host": platform.node(), "user": _user(),
                                              "os": platform.system(), "home": str(HOME)},
                "restores": restores}, indent=1, ensure_ascii=False))
            zf.writestr("README.txt",
                "claude-sync restore point: the files a claude-sync command was about to change, as they were before.\n"
                "  python sync_claude.py unpack --zip <this-file>.zip --dry-run   # preview\n"
                "  python sync_claude.py unpack --zip <this-file>.zip --yes       # put them back\n"
                "Files that command added are left in place.\n")
        with open(lp(tmp), "rb+") as fh: os.fsync(fh.fileno())
        _replace(tmp, out)
    except BaseException:
        try: os.remove(lp(tmp))
        except OSError: pass
        raise
    return out, len(restores), os.path.getsize(lp(out))

def prune_backups(kind, keep):
    """Keep the newest `keep` restore points of this kind; returns (removed, bytes). Nothing else is touched."""
    bdir = _backup_dir()
    try: files = [p for p in bdir.glob(f"pre-{kind}-*.zip") if p.is_file()]
    except OSError: return 0, 0
    files.sort(key=lambda p: (p.stat().st_mtime, p.name))
    removed = size = 0
    for p in files[:-keep] if keep > 0 else []:
        try:
            s = p.stat().st_size; _guard(p); os.remove(lp(p)); removed += 1; size += s
        except OSError: pass
    return removed, size

def _log_backup(res, what):
    out, n, size = res
    if out: log(f"backup of the {n} file(s) {what} -> {out} ({_fmt_size(size)})")
    else: log(f"backup: nothing to save ({what}: none exist yet)")

def _log_prune(kind, keep):
    removed, size = prune_backups(kind, keep)
    if removed: log(f"kept the last {keep} {kind} backup(s); removed {removed} older ({_fmt_size(size)})")

# =============================================================================================
# PACK
# =============================================================================================
_PATH_RX = re.compile(r"""(?:[A-Za-z]:(?:\\\\|\\|/)Users(?:\\\\|\\|/)|(?<![\w.])/(?:Users|home)/)[^\s"'`<>|,;)]+""", re.I)
_SECRET_RX = re.compile(r"(KEY|TOKEN|SECRET|PASSW|CREDENTIAL|AUTH)", re.I)

def scan_leaks(name, text):
    """Absolute personal paths in a synced config file: they dangle (or point at someone else) on another machine."""
    out = []
    home_forms = {str(HOME), str(HOME).replace("\\", "/"), str(HOME).replace("\\", "\\\\")}
    for i, line in enumerate(text.splitlines(), 1):
        hits = [m.group(0) for m in _PATH_RX.finditer(line)]
        hits += [h for h in home_forms if h and h in line and not any(h in x for x in hits)]
        for h in hits:
            out.append(f"{name} line {i} has an absolute personal path that will not exist on other machines: {h}")
    return out

def scan_secrets(settings_text):
    try: env = (json.loads(settings_text) or {}).get("env") or {}
    except Exception: return []
    return [f"settings.json env {k} looks like a secret; it rides along in the bundle (value not shown)"
            for k in env if _SECRET_RX.search(str(k))]

def add_tree(zf, src, arc_base, files_meta, since_ts=None, only_ext=None, cap_bytes=None, skip_ext=None, stats=None,
             secrets=None):
    n = 0
    if not src.exists(): return 0
    for root, dirs, files in os.walk(src):
        keep = []
        for d in dirs:
            if is_junk(d): continue
            if d.lower() in SECRET_DIRS:
                if secrets is not None: secrets.append(str(Path(root) / d) + os.sep)
                continue
            keep.append(d)
        dirs[:] = keep
        for f in files:
            fp = Path(root) / f
            rel = fp.relative_to(src)
            if is_junk(str(rel)): continue
            if is_secret(rel):
                if secrets is not None: secrets.append(str(fp))
                continue
            try: st = os.stat(lp(fp))
            except OSError: continue
            suf = fp.suffix.lower()
            if only_ext and suf not in only_ext and "memory" not in rel.parts: continue
            if since_ts and st.st_mtime < since_ts and suf == ".jsonl": continue
            if skip_ext and suf in skip_ext:
                if stats is not None: stats["skipped"] = stats.get("skipped", 0) + 1
                continue
            if cap_bytes and st.st_size > cap_bytes:
                if stats is not None: stats["skipped"] = stats.get("skipped", 0) + 1
                continue
            arc = f"{arc_base}/{rel.as_posix()}"
            try: zf.write(lp(fp), arc)
            except OSError as e: log(f"skip {fp}: {e}"); continue
            files_meta[arc] = st.st_mtime
            n += 1
    return n

def cmd_pack(args):
    out = Path(args.out).expanduser().resolve() if getattr(args, "out", None) else default_out().resolve()
    _WRITE_ROOTS.append(out.parent)
    _mkdirs(out.parent)
    log(f"output -> {out}")
    try:
        if running_desktop_app():
            log("note: the Claude desktop app is running. Packing works, but a conversation it has not saved yet is not"
                " included; for a complete bundle quit it first (tray icon too).")
    except Exception: pass
    ws_dirs = detect_workstreams(getattr(args, "workstreams", None))
    since_ts = time.time() - args.days * 86400 if getattr(args, "days", None) else None
    sessions = getattr(args, "sessions", True)
    only_ext = None if sessions else {".md", ".json"}
    warnings, secrets = [], []
    manifest = {"tool": "claude-sync", "version": VERSION, "format": FORMAT, "created_at": NOW,
                "source": {"host": platform.node(), "user": _user(), "os": platform.system(),
                           "home": str(HOME), "claude": str(CLAUDE)},
                "workstreams": [], "counts": {}, "includes_sessions": bool(sessions)}
    counts = {"config": 0, "projects": 0, "sessions": 0, "memory_files": 0, "workstreams_files": 0}
    files_meta = {}
    tmp = out.with_name(out.name + ".partial")
    _guard(tmp)
    with zipfile.ZipFile(lp(tmp), "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
        for name in ("CLAUDE.md", "settings.json"):
            fp = CLAUDE / name
            if fp.is_file():
                arc = f"home/.claude/{name}"
                zf.write(lp(fp), arc); files_meta[arc] = fp.stat().st_mtime; counts["config"] += 1
                text = fp.read_text(encoding="utf-8", errors="replace")
                warnings += scan_leaks(name, text)
                if name == "settings.json": warnings += scan_secrets(text)
        for d in ("skills", "agents", "commands"):
            counts["config"] += add_tree(zf, CLAUDE / d, f"home/.claude/{d}", files_meta, secrets=secrets)
        pj = CLAUDE / "projects"
        if pj.is_dir():
            for proj in sorted(p for p in pj.iterdir() if p.is_dir()):
                counts["projects"] += 1
                n_before = len(files_meta)
                add_tree(zf, proj, f"home/.claude/projects/{proj.name}", files_meta, since_ts=since_ts, only_ext=only_ext,
                         secrets=secrets)
                new = list(files_meta)[n_before:]
                counts["sessions"] += sum(1 for a in new if a.count("/") == 4 and a.endswith(".jsonl"))
                counts["memory_files"] += sum(1 for a in new if "/memory/" in a)
        ws_stats = {"skipped": 0}
        used = set()
        for w in ws_dirs:
            key = w.parent.name + "__" + w.name
            k, i = key, 2
            while k in used: k, i = f"{key}-{i}", i + 1
            used.add(k)
            manifest["workstreams"].append({"name": k, "abs": str(w)})
            counts["workstreams_files"] += add_tree(
                zf, w, f"ws/{k}", files_meta, cap_bytes=None if args.full_workstreams else int(args.max_ws_mb * 1e6),
                skip_ext=None if args.full_workstreams else MEDIA_EXT, stats=ws_stats, secrets=secrets)
        counts["workstreams_skipped_heavy"] = ws_stats["skipped"]
        counts["secret_files_skipped"] = len(secrets)
        manifest["counts"] = counts
        manifest["warnings"] = warnings
        mem_base = _load_json(_memory_base_store(), {})
        bases = {f"home/.claude/{rel}": txt for rel, txt in mem_base.items()
                 if isinstance(txt, str) and f"home/.claude/{rel}" in files_meta}
        zf.writestr("meta/files.json", json.dumps(files_meta))
        zf.writestr("meta/desktop.json", json.dumps(read_desktop_meta(), ensure_ascii=False))
        zf.writestr("meta/memory-base.json", json.dumps(bases, ensure_ascii=False))
        zf.writestr("manifest.json", json.dumps(manifest, indent=2))
        me = Path(__file__)
        if me.is_file(): zf.write(lp(me), "sync_claude.py")
        zf.writestr("README.txt",
            "claude-sync bundle. To restore it on this machine (quit the Claude desktop app first, tray icon too):\n"
            "  python sync_claude.py unpack --zip <this-file>.zip --dry-run   # preview\n"
            "  python sync_claude.py unpack --zip <this-file>.zip --yes       # apply (backs up what it changes first)\n"
            "Never contains credentials or secret-looking files. Newer files on this machine are kept. Paths are\n"
            "remapped to this machine and restored conversations are registered with the Claude desktop app.\n")
    os.replace(lp(tmp), lp(out))
    log(f"packed -> {out} ({out.stat().st_size / 1e6:.1f} MB)")
    log(f"  config: {counts['config']} | projects: {counts['projects']} | conversations: {counts['sessions']} | "
        f"memory: {counts['memory_files']} | workstream files: {counts['workstreams_files']} "
        f"(skipped {counts['workstreams_skipped_heavy']} heavy; --full-workstreams includes them)")
    log(f"  workstreams: {', '.join(w['abs'] for w in manifest['workstreams']) or '(none found)'}")
    if secrets:
        log(f"  skipped {len(secrets)} secret-looking file(s); they are never packed:")
        for s in secrets[:40]: log(f"    {s}")
        if len(secrets) > 40: log(f"    ... +{len(secrets) - 40} more")
    for w in warnings: warn(w)
    if any("absolute personal path" in w for w in warnings):
        log("  fix: make such instructions skip silently when the path is absent, and make hook commands relative"
            " (for example $CLAUDE_PROJECT_DIR) with an existence check.")
    return 0

# =============================================================================================
# UNPACK
# =============================================================================================
def _head_meta(fh):
    """(cwd, entrypoint) from the first lines of a conversation (binary file object, read line by line)."""
    cwd = ep = None
    for o in iter_head(fh):
        if cwd is None and isinstance(o.get("cwd"), str) and o["cwd"]: cwd = o["cwd"]
        if ep is None and isinstance(o.get("entrypoint"), str): ep = o["entrypoint"]
        if cwd and ep: break
    return cwd, ep

def _first_cwd(fh):
    return _head_meta(fh)[0]

def sample_source_roots(zf, project_arcs):
    """Distinct cwd roots recorded in the bundle (heads of a few conversations per project)."""
    cwds, per = set(), {}
    for arc in project_arcs:
        if not arc.endswith(".jsonl") or arc.count("/") != 4: continue
        proj = arc.split("/")[3]
        if per.get(proj, 0) >= 3: continue
        per[proj] = per.get(proj, 0) + 1
        try:
            with zf.open(arc) as fh: c = _first_cwd(fh)
        except Exception: c = None
        if c: cwds.add(c)
    roots = []
    for c in sorted(cwds, key=len):
        if not any(path_rel(c, r) is not None for r in roots): roots.append(c)
    return roots

def resolve_target(root, src_home):
    """A source folder that does not exist here -> its equivalent on this machine, or None.
    Tries the path relative to the source home under this home and every known folder, then with its first one or
    two segments dropped (Desktop, OneDrive\\<localized Desktop>), then the folder name alone."""
    rel = path_rel(root, src_home) if src_home else None
    bases = known_folders()
    cands = []
    if rel:
        for k in range(0, min(3, len(rel))):
            tail = rel[k:]
            for b in bases: cands.append(b.joinpath(*tail))
    name = split_path(root)[-1]
    for b in bases: cands.append(b / name)
    for c in cands:
        if c.is_dir() and not same_path(str(c), root): return str(c)
    return None

def registered_project_cwds():
    cwds = set()
    for root in desktop_roots():
        for org in org_dirs(root):
            cwds.update(load_registry(org)[1])
    by_base = {}
    for c in cwds: by_base.setdefault(split_path(c)[-1].lower(), set()).add(os.path.normpath(c))
    return cwds, {b: next(iter(s)) for b, s in by_base.items() if len(s) == 1}

def build_remaps(zf, project_arcs, explicit, manifest, auto):
    remaps = []
    for r in (explicit or []):
        s, _, d = r.partition("=")
        if s.strip() and d.strip(): remaps.append((s.strip(), d.strip()))
    if not auto: return remaps
    src_home = (manifest.get("source") or {}).get("home")
    reg_cwds, reg_by_base = registered_project_cwds()
    for root in sample_source_roots(zf, project_arcs):
        if any(path_rel(root, s) is not None for s, _ in remaps): continue
        if any(same_path(root, c) for c in reg_cwds): continue            # already the app's own path here
        tgt = reg_by_base.get(split_path(root)[-1].lower())                 # prefer the path the app uses
        if tgt and not same_path(tgt, root):
            remaps.append((root, tgt)); continue
        other_home = bool(src_home) and not same_path(src_home, str(HOME)) and path_rel(root, src_home) is not None
        valid_here = is_win_path(root) == (os.name == "nt") and Path(root).is_dir()
        if valid_here and not other_home: continue                           # same path on this machine
        tgt = resolve_target(root, src_home)                                # this user's own copy wins
        if tgt: remaps.append((root, tgt))
    # last resort for everything else under the old home (memory, CLAUDE.md): old home -> this home
    if src_home and not same_path(src_home, str(HOME)) and is_win_path(src_home) == is_win_path(str(HOME)) \
            and not any(same_path(s, src_home) for s, _ in remaps):
        remaps.append((src_home, str(HOME)))
    return remaps

_PTR_RX = re.compile(r"^\s*[-*+]\s+\[[^\]]*\]\(([^)\s]+)\)")

def _mem_key(line):
    s = line.strip()
    if not s: return None
    m = _PTR_RX.match(s)
    return ("ref", m.group(1)) if m else ("text", s)

def merge_memory_index(local, incoming, bases=(), local_newer=False):
    """Three-way line merge of a MEMORY.md index. An entry is a pointer line (keyed by the file it points to) or any
    other non-blank line (keyed by its text). bases: the copies this machine and the other one last received, so
    known to both. An entry that one side still has but the other side dropped since a base is a deletion and goes;
    an entry only one side has and no base knows is new there and stays (machine-local lines survive); an entry both
    sides changed goes to the newer side. Local order is kept; new entries are appended."""
    if local == incoming: return local
    L, I = local.splitlines(), incoming.splitlines()
    base = {}
    for b in bases:
        for line in (b or "").splitlines():
            k = _mem_key(line)
            if k: base.setdefault(k, set()).add(line.strip())
    def first(lines):
        d = {}
        for line in lines:
            k = _mem_key(line)
            if k and k not in d: d[k] = line
        return d
    Lm, Im = first(L), first(I)
    def pick(k):
        l, i, bk = Lm.get(k), Im.get(k), base.get(k, set())
        if l is not None and i is not None:
            if l.strip() == i.strip(): return l
            if l.strip() in bk and i.strip() not in bk: return i
            if i.strip() in bk and l.strip() not in bk: return l
            return l if local_newer else i
        if l is not None: return None if l.strip() in bk else l
        return None if i.strip() in bk else i
    out, done = [], set()
    for line in L:
        k = _mem_key(line)
        if k is None:
            out.append(line); continue
        if k[0] == "ref":
            if k in done: continue
            done.add(k)
            v = pick(k)
        else:
            v = line if pick(k) is not None else None
        if v is not None: out.append(v)
    extra = []
    for line in I:
        k = _mem_key(line)
        if k is None or k in Lm or k in done: continue
        done.add(k)
        v = pick(k)
        if v is not None: extra.append(v)
    while out and not out[-1].strip(): out.pop()
    return "\n".join(out + extra) + "\n"

def _version(text):
    m = re.search(r'^VERSION\s*=\s*["\']([0-9][0-9.]*)["\']', text or "", re.M)
    return tuple(int(x) for x in m.group(1).split(".") if x.isdigit()) if m else (0,)

def _modified_field(text):
    m = re.search(r"^\s*modified:\s*['\"]?([0-9][0-9T:.\-+Z]+)", (text or "")[:4000], re.M)
    return _ms(m.group(1)) if m else None

def project_slug_map(zf, project_arcs, remaps):
    """Old project-folder name -> name on this machine. Computed from the remapped cwd of the folder's own
    conversations (a name over 200 characters ends in a hash of the path, so it cannot be string-replaced)."""
    out, seen = {}, set()
    for arc in project_arcs:
        parts = arc.split("/")
        slug = parts[3]
        if slug in out: continue
        if len(parts) == 5 and arc.endswith(".jsonl") and slug not in seen:
            seen.add(slug)
            try:
                with zf.open(arc) as fh: cwd = _first_cwd(fh)
            except Exception: cwd = None
            if cwd and slugify(cwd) == slug:
                out[slug] = slugify(remap_path(cwd, remaps)) if remaps else slug
    for arc in project_arcs:
        slug = arc.split("/")[3]
        if slug not in out:              # no conversation to read the path from (side artifacts only)
            new = remap_slug(slug, remaps) if remaps and len(slug) <= _SLUG_MAX else slug
            out[slug] = new if len(new) <= _SLUG_MAX else f"{new[:_SLUG_MAX]}-{_js_hash36(new)}"
    return out

def _ws_root(key, manifest, ws_dest, remaps):
    """Where a bundled workstreams folder lands here: its recorded path remapped, but only inside this user's own
    folders (home or cloud root) and only if the parent exists; otherwise ~/claude-sync-restore/workstreams/<key>."""
    if ws_dest: return Path(ws_dest) / key
    fallback = HOME / "claude-sync-restore" / "workstreams" / key
    rec = next((w for w in manifest.get("workstreams", []) if isinstance(w, dict) and w.get("name") == key), None)
    if not rec or not isinstance(rec.get("abs"), str): return fallback
    mapped = remap_path(rec["abs"], remaps) if remaps else rec["abs"]
    if is_win_path(mapped) != (os.name == "nt") or not os.path.isabs(mapped) or not Path(mapped).parent.is_dir():
        return fallback                                     # never create a folder for a repo this machine lacks
    cloud = detect_cloud_root()
    if not (_inside(mapped, HOME) or (cloud and _inside(mapped, cloud))):
        return fallback
    return Path(mapped)

def _target_for(arc, manifest, ws_dest, remaps, slug_map=None):
    """(target path, the folder it must stay inside), or (None, None) for entries that are not restored."""
    if arc.startswith("home/.claude/"):
        rest = arc[len("home/.claude/"):].split("/")
        if rest[0] == "projects" and len(rest) > 1:
            rest[1] = (slug_map or {}).get(rest[1]) or (remap_slug(rest[1], remaps) if remaps else rest[1])
        return CLAUDE.joinpath(*rest), CLAUDE
    if arc.startswith("ws/"):
        _, key, *rest = arc.split("/")
        root = _ws_root(key, manifest, ws_dest, remaps)
        return root.joinpath(*rest), root
    return None, None

class Decider:
    """Newer wins, file by file. Returns 'write', 'merge', 'keep' (local is newer) or 'same'."""
    def __init__(self, zf, files_meta, force, remaps=(), mem_bundle=None, mem_local=None):
        self.zf, self.meta, self.force, self.remaps = zf, files_meta, force, list(remaps or ())
        self.mem_bundle, self.mem_local = mem_bundle or {}, mem_local or {}
        self.running = Path(__file__).resolve()
        self._ver, self._merged, self.mem_incoming = {}, {}, {}

    def bundle_mtime(self, arc):
        t = self.meta.get(arc)
        if t: return float(t)
        return time.mktime(self.zf.getinfo(arc).date_time + (0, 0, -1))

    def rewrites(self, tgt):
        return bool(self.remaps) and Path(tgt).suffix.lower() in REWRITE_EXT

    def incoming(self, arc, tgt):
        """The bytes this entry would be written as (paths remapped)."""
        data = self.zf.read(arc)
        if self.rewrites(tgt):
            try: data = rewrite_text(data.decode("utf-8"), self.remaps).encode("utf-8")
            except UnicodeDecodeError: pass
        return data

    def open_incoming(self, arc, tgt):
        return io.BytesIO(self.incoming(arc, tgt)) if self.rewrites(tgt) else self.zf.open(arc)

    def relation(self, arc, tgt):
        """How the local file relates to the bundle's copy: 'same', 'a<b' (the local file is a proper prefix of the
        bundle's: an older or cut-off copy of it), 'b<a' (the local file continues the bundle's), or 'differ'."""
        with open(lp(tgt), "rb") as fa, self.open_incoming(arc, tgt) as fb:
            return compare_streams(fa, fb)

    def content_time(self, arc):
        """What 'newer' means for this entry, for choosing between two bundle entries that land on one file."""
        t = None
        try:
            if arc.endswith(".jsonl"): t = last_timestamp_ms(self.zf.read(arc))
            elif arc.endswith(".md") and "/memory/" in arc:
                t = _modified_field(self.zf.read(arc)[:4000].decode("utf-8", "replace"))
        except Exception: t = None
        return (t or 0, self.bundle_mtime(arc), self.zf.getinfo(arc).file_size, arc)

    def _skill_versions(self, tgt_dir, arc_dir):
        if arc_dir not in self._ver:
            try: b = _version(self.zf.read(arc_dir + "/sync_claude.py").decode("utf-8", "replace"))
            except KeyError: b = None
            p = tgt_dir / "sync_claude.py"
            l = _version(_read_bytes(p).decode("utf-8", "replace")) if _exists(p) else None
            if tgt_dir.resolve() == self.running.parent: l = max(l or (0,), _version(f'VERSION = "{VERSION}"'))
            self._ver[arc_dir] = (b, l)
        return self._ver[arc_dir]

    def memory_merge(self, arc, tgt):
        """(merged text, new mtime) for a MEMORY.md index."""
        if arc not in self._merged:
            incoming = self.incoming(arc, tgt).decode("utf-8", "replace")
            self.mem_incoming[_rel_key(tgt)] = incoming
            local = _read_bytes(tgt).decode("utf-8", "replace")
            bb = self.mem_bundle.get(arc)
            bases = [self.mem_local.get(_rel_key(tgt)),
                     (rewrite_text(bb, self.remaps) if self.remaps else bb) if isinstance(bb, str) else None]
            lm, bm = _mtime(tgt) or 0, self.bundle_mtime(arc)
            self._merged[arc] = (merge_memory_index(local, incoming, bases, local_newer=lm > bm + MTIME_SLACK), max(lm, bm), local)
        return self._merged[arc]

    def decide(self, arc, tgt):
        is_index = tgt.name == "MEMORY.md" and "memory" in tgt.parts
        if not _exists(tgt):
            if is_index: self.mem_incoming[_rel_key(tgt)] = self.incoming(arc, tgt).decode("utf-8", "replace")
            return "write"
        parts = arc.split("/")
        if parts[:4] == ["home", ".claude", "skills", SELF_SKILL]:
            b, l = self._skill_versions(tgt.parent if len(parts) == 5 else CLAUDE / "skills" / SELF_SKILL,
                                        "/".join(parts[:4]))
            running = Path(os.path.abspath(str(tgt))) == self.running
            if b is not None and l is not None and b != l:
                return "write" if b > l else "keep"            # version decides, even against --force
            if running: return "keep" if not (b and l and b > l) else "write"
        if is_index:
            merged, _, local = self.memory_merge(arc, tgt)
            return "same" if merged == local else "merge"
        rel = self.relation(arc, tgt)
        if rel == "same": return "same"
        if self.force: return "write"
        if rel == "a<b": return "write"        # the local file is an older or cut-off copy of this one
        if rel == "b<a": return "keep"         # the local file continues this one
        if tgt.suffix == ".jsonl":
            lt = last_timestamp_ms(tgt)
            bt = last_timestamp_ms(self.zf.read(arc))
            if lt and bt and lt != bt:
                return "keep" if lt > bt else "write"
        if tgt.suffix == ".md" and "memory" in tgt.parts:
            lt = _modified_field(_read_bytes(tgt).decode("utf-8", "replace"))
            bt = _modified_field(self.zf.read(arc).decode("utf-8", "replace"))
            if lt and bt: return "keep" if lt >= bt else "write"
        lm, bm = _mtime(tgt), self.bundle_mtime(arc)
        if lm is not None and lm > bm + MTIME_SLACK: return "keep"
        return "write"

def _project_root_of(path):
    try:
        rel = Path(path).relative_to(CLAUDE / "projects")
        return CLAUDE / "projects" / rel.parts[0]
    except (ValueError, IndexError):
        return None

def _specs_for_projects(projects):
    specs = []
    for proj in projects:
        for f in sorted(proj.glob("*.jsonl")):
            try:
                with open(lp(f), "rb") as fh: cwd, ep = _head_meta(fh)
            except OSError: continue
            if cwd: specs.append({"cli": f.stem, "cwd": cwd, "jsonl": f, "entrypoint": ep})
    return specs

def _dry_specs(zf, plan, projects, dec):
    """For a dry run: the conversations the real unpack registers (every conversation in the project folders it
    touches, as _specs_for_projects finds them afterwards), as they will be. One the unpack writes is read from the
    bundle with its paths remapped, any other from this machine. Nothing is written."""
    key = lambda p: os.path.normcase(os.path.abspath(str(p)))
    by_tgt = {key(t): (a, t, d) for a, t, d in plan}
    specs = []
    for proj in projects:
        files = {key(f): f for f in (proj.glob("*.jsonl") if proj.is_dir() else [])}
        for k, (a, t, d) in by_tgt.items():
            if d == "write" and a.count("/") == 4 and a.endswith(".jsonl") and key(Path(t).parent) == key(proj):
                files[k] = Path(t)
        for k in sorted(files, key=lambda x: str(files[x])):
            f = files[k]
            a, t, d = by_tgt.get(k, (None, None, None))
            if d == "write":
                side_t = f.parent / f.stem / "custom-title.json"
                side = by_tgt.get(key(side_t))
                raw = dec.incoming(side[0], side[1]) if side and side[2] == "write" else (
                    _read_bytes(side_t) if _exists(side_t) else None)
                with zf.open(a) as fh:
                    info = analyze_stream(fh, dec.remaps if dec.rewrites(f) else None, int(dec.bundle_mtime(a) * 1000), raw)
                if info["_head_cwd"]:
                    specs.append({"cli": f.stem, "cwd": info["_head_cwd"], "jsonl": None, "info": info,
                                  "entrypoint": info["_entrypoint"]})
                continue
            try:
                with open(lp(f), "rb") as fh: cwd, ep = _head_meta(fh)
            except OSError: continue
            if cwd: specs.append({"cli": f.stem, "cwd": cwd, "jsonl": f, "entrypoint": ep})
    return specs

def _merged_meta(meta):
    """The stored source meta after taking in `meta` (newer record, then newer activity, wins per conversation)."""
    cur = _load_json(_meta_store(), {"sessions": {}, "tombstones": []})
    cur.setdefault("sessions", {}); cur.setdefault("tombstones", [])
    key = lambda m: (m.get("_recordMtime") or 0, m.get("lastActivityAt") or 0)
    for cli, m in (meta.get("sessions") or {}).items():
        old = cur["sessions"].get(cli)
        if old is None or key(m) >= key(old): cur["sessions"][cli] = m
    cur["tombstones"] = sorted(set(cur.get("tombstones") or []) | set(meta.get("tombstones") or []))
    return cur

def _load_meta():
    return _load_json(_meta_store(), {"sessions": {}, "tombstones": []})

def _json_bytes(o):
    return json.dumps(o, ensure_ascii=False, sort_keys=True).encode("utf-8")

def _changed_store(path, obj):
    """The bytes to write for a claude-sync state file, or None when it already holds exactly that."""
    data = _json_bytes(obj)
    try:
        if _read_bytes(path) == data: return None
    except OSError: pass
    return data

def _registry_files_for(clis, targets):
    out = []
    for _, org in targets:
        by_cli = load_registry(org)[0]
        out.extend(by_cli[c][0] for c in clis if c in by_cli)
    return out

ACCOUNT_STOP = ("Nothing was changed. (To restore the files without touching the app's list, add --no-register-desktop;"
                " run register later.)")

def cmd_unpack(args):
    zpath = Path(args.zip).expanduser().resolve()
    if not zpath.is_file(): log(f"no such zip: {zpath}"); return 2
    if args.workstreams_dest: _WRITE_ROOTS.append(Path(args.workstreams_dest).expanduser().resolve())
    try:
        zf = zipfile.ZipFile(lp(zpath))
    except _DAMAGE + (OSError, ValueError) as e:
        return _damaged(zpath, e)
    with zf:
        try:
            return _unpack(zf, zpath, args)
        except _DAMAGE as e:
            return _damaged(zpath, e)

def _check_zip(zf, zpath):
    """None when the zip is safe and whole, else an exit code (after saying why). Reads every entry once."""
    bad = [(n, why) for n in zf.namelist() for why in [unsafe_member(n)] if why]
    if bad:
        log(f"refusing this zip: {len(bad)} unsafe entr{'y' if len(bad) == 1 else 'ies'} would write outside"
            " the folder they belong to:")
        for n, why in bad[:10]: log(f"    {n!r}: {why}")
        log("Nothing was changed. Only unpack zips that claude-sync made on your own machines.")
        return 2
    first_bad = zf.testzip()
    if first_bad: raise zipfile.BadZipFile(f"entry {first_bad!r} fails its checksum")
    return None

def _unpack(zf, zpath, args):
    try: manifest = json.loads(zf.read("manifest.json"))
    except KeyError: log("not a claude-sync bundle (no manifest.json)"); return 2
    except ValueError: log("not a claude-sync bundle (manifest.json is unreadable)"); return 2
    if not isinstance(manifest, dict): log("not a claude-sync bundle (manifest.json is unreadable)"); return 2
    rc = _check_zip(zf, zpath)
    if rc is not None: return rc
    if manifest.get("kind") == "backup":
        return _restore_backup(zf, manifest, args)

    def _json(name, default):
        try:
            v = json.loads(zf.read(name))
            return v if isinstance(v, type(default)) else default
        except (KeyError, ValueError): return default
    files_meta = _json("meta/files.json", {})
    dmeta = _json("meta/desktop.json", {"sessions": {}, "tombstones": []})
    mem_bundle = _json("meta/memory-base.json", {})
    src = manifest.get("source") or {}
    names = [n for n in zf.namelist() if not n.endswith("/") and not n.startswith("meta/")
             and n not in ("manifest.json", "sync_claude.py", "README.txt") and n.split("/")[-1] not in NEVER
             and not is_junk(n)]
    secret_names = [n for n in names if is_secret(n)]
    names = [n for n in names if not is_secret(n)]
    log(f"bundle from {src.get('host')} ({src.get('user')}, {src.get('os')}) @ {manifest.get('created_at')}, "
        f"claude-sync {manifest.get('version', '<= 2')}: {len(names)} files")
    if secret_names:
        log(f"skipping {len(secret_names)} secret-looking file(s) in this bundle; they are never restored:")
        for n in secret_names[:20]: log(f"    {n}")

    project_arcs = [n for n in names if n.startswith("home/.claude/projects/")]
    remaps = build_remaps(zf, project_arcs, args.remap, manifest, auto=args.auto_remap)
    mark_legacy_in_bundle(zf, project_arcs, dmeta, remaps)
    if remaps:
        log("path remaps (folder names and file contents):")
        for s, d in remaps: log(f"    {s}  ->  {d}")
    else:
        log("path remaps: none (recorded paths already valid here)")

    dec = Decider(zf, files_meta, args.force, remaps, mem_bundle, _load_json(_memory_base_store(), {}))
    slug_map = project_slug_map(zf, project_arcs, remaps)
    groups, escapes = {}, []
    for arc in names:
        tgt, root = _target_for(arc, manifest, args.workstreams_dest, remaps, slug_map)
        if tgt is None: continue
        if not _inside(tgt, root): escapes.append(arc); continue
        groups.setdefault(os.path.normcase(os.path.abspath(str(tgt))), []).append((arc, tgt))
    if escapes:
        log(f"refusing this zip: {len(escapes)} entr{'y' if len(escapes) == 1 else 'ies'} would land outside"
            f" their folder, e.g. {escapes[0]!r}. Nothing was changed.")
        return 2
    plan, doubles = [], 0
    for items in groups.values():
        if len(items) > 1:                  # two source folders land on one file here: the newer copy is the one
            doubles += 1
            items = [max(items, key=lambda it: dec.content_time(it[0]))]
        arc, tgt = items[0]
        plan.append((arc, tgt, dec.decide(arc, tgt)))
    for _, t, d in plan:
        if d in ("write", "merge"): _guard(t)                           # fail before the first write, not midway
    tally = {}
    for _, _, d in plan: tally[d] = tally.get(d, 0) + 1
    kept = [(a, t) for a, t, d in plan if d == "keep"]
    log(f"plan: write {tally.get('write', 0)}, merge {tally.get('merge', 0)}, "
        f"keep {tally.get('keep', 0)} newer local, skip {tally.get('same', 0)} identical")
    if doubles:
        log(f"   {doubles} file(s) arrive from two source folders that land in the same place here; the newer copy of each is used")
    for a, t in kept[:10]: log(f"   keep newer local: {t}")
    if len(kept) > 10: log(f"   ... +{len(kept) - 10} more newer local files kept")
    restored_cli = {Path(t).stem for a, t, d in plan if d == "write" and a.count("/") == 4 and a.endswith(".jsonl")}
    projects = sorted({pr for _, t, _ in plan if (pr := _project_root_of(t))}, key=str)
    bundle_clis = {a.split("/")[-1][:-6] for a in project_arcs if a.count("/") == 4 and a.endswith(".jsonl")}

    rc = app_guard(args, args.dry_run)
    if rc is not None: return rc
    targets = []
    if args.register_desktop and desktop_roots():
        targets, err = target_orgs(args.account, args.org)
        if err:
            log(err); log(ACCOUNT_STOP); return 5
        for root, org in targets: log(f"desktop app account folder: {org.parent.name}/{org.name}")
    if args.dry_run:
        for a, t, d in [p for p in plan if p[2] in ("write", "merge")][:12]: log(f"   {d}: {a} -> {t}")
        if args.register_desktop:
            specs = _dry_specs(zf, plan, projects, dec) if desktop_roots() else []
            st = register_desktop(specs, dmeta, dry=True, restored=restored_cli, base=_load_meta(),
                                  account=args.account, org=args.org, listing=True)
            log("desktop app: " + _fmt_register(st, True))
            for line in _fmt_list(st): log(line)
        log("dry run: nothing was changed")
        return 0

    if not args.yes:
        log("refusing to change anything without --yes (use --dry-run to preview)"); return 3

    # claude-sync's own state files, written only if they change
    prior_meta = _load_meta()
    new_meta = _changed_store(_meta_store(), _merged_meta(dmeta)) if (dmeta.get("sessions") or dmeta.get("tombstones")) else None
    mem_store = _load_json(_memory_base_store(), {})
    mem_new = dict(mem_store); mem_new.update(dec.mem_incoming)
    new_mem = _changed_store(_memory_base_store(), mem_new) if dec.mem_incoming else None

    to_write = [(a, t, d) for a, t, d in plan if d in ("write", "merge")]
    save = [t for _, t, _ in to_write if _exists(t)]
    if args.register_desktop: save += _registry_files_for(bundle_clis, targets)
    if new_meta is not None: save.append(_meta_store())
    if new_mem is not None: save.append(_memory_base_store())
    backup = None
    if to_write or new_meta is not None or new_mem is not None:
        try:
            res = write_backup("unpack", save)
        except OSError as e:
            log(f"could not back up the files this unpack would change ({e}). Nothing was changed."); return 1
        backup = res[0]
        _log_backup(res, "this unpack changes")

    swept = _sweep_temps(sorted({str(Path(t).parent) for _, t, _ in plan}))
    if swept: log(f"removed {swept} temporary file(s) left by an interrupted earlier run")
    applied = 0
    try:
        for arc, tgt, d in to_write:
            bm = dec.bundle_mtime(arc)
            if d == "merge":
                merged, mt, _ = dec.memory_merge(arc, tgt)
                _write_bytes(tgt, merged.encode("utf-8"), mtime=mt)
            elif dec.rewrites(tgt):
                _write_bytes(tgt, dec.incoming(arc, tgt), mtime=bm)
            else:
                with zf.open(arc) as s:
                    _atomic_write(tgt, chunks=iter(lambda: s.read(1 << 20), b""), mtime=bm)
            applied += 1
    except (OSError,) + _DAMAGE as e:
        log(f"stopped after {applied} of {len(to_write)} files: {type(e).__name__}: {e}")
        log("Every file written so far is complete. Fix the cause (a file open in another program?) and run the same"
            " command again; it finishes the rest." + (f" Backup: {backup}" if backup else ""))
        return 1
    log(f"restored {applied} files, kept {tally.get('keep', 0)} newer local files"
        + (" (--force overwrites them)." if tally.get("keep") else "."))
    if new_meta is not None: _write_bytes(_meta_store(), new_meta)
    if new_mem is not None: _write_bytes(_memory_base_store(), new_mem)

    if args.register_desktop:
        st = register_desktop(_specs_for_projects(projects), dmeta, restored=restored_cli, base=prior_meta,
                              account=args.account, org=args.org)
        log("desktop app: " + _fmt_register(st, False))
    if backup: _log_prune("unpack", args.keep_backups)
    log("Now start Claude again (it reloads config, memory and conversations when it starts).")
    return 0

def _restore_backup(zf, manifest, args):
    """Put back the files a claude-sync command saved before changing them (a pre-unpack / pre-register backup)."""
    src = manifest.get("source") or {}
    if not src.get("home") or not same_path(src["home"], str(HOME)):
        log(f"this backup was made for another home ({src.get('home')}); it only restores where it was made."
            " Nothing was changed."); return 2
    roots = [HOME, CLAUDE] + desktop_roots()
    if detect_cloud_root(): roots.append(detect_cloud_root())
    if args.workstreams_dest: roots.append(Path(args.workstreams_dest).expanduser().resolve())
    names = set(zf.namelist())
    plan, skipped = [], []
    for r in manifest.get("restores") or []:
        arc, p, mt = (r or {}).get("arc"), (r or {}).get("path"), (r or {}).get("mtime")
        if not (isinstance(arc, str) and arc in names and isinstance(p, str) and os.path.isabs(p)
                and any(_inside(p, x) for x in roots)):
            skipped.append(str(p)); continue
        tgt = Path(p)
        same = False
        if _exists(tgt):
            with open(lp(tgt), "rb") as fa, zf.open(arc) as fb: same = compare_streams(fa, fb) == "same"
        plan.append((arc, tgt, mt if isinstance(mt, (int, float)) else None, "same" if same else "write"))
    todo = [p for p in plan if p[3] == "write"]
    log(f"backup made by claude-sync {manifest.get('version')} ({manifest.get('made_by', 'unpack')}) @ {manifest.get('created_at')}:"
        f" put back {len(todo)} file(s), {len(plan) - len(todo)} already as saved")
    for s in skipped[:10]: log(f"   not restored (outside this user's folders): {s}")
    rc = app_guard(args, args.dry_run)
    if rc is not None: return rc
    if args.dry_run:
        for a, t, _, _ in todo[:12]: log(f"   put back: {t}")
        log("dry run: nothing was changed"); return 0
    if not args.yes:
        log("refusing to change anything without --yes (use --dry-run to preview)"); return 3
    for _, t, _, _ in todo: _guard(t)
    if todo:
        try: res = write_backup("restore", [t for _, t, _, _ in todo])
        except OSError as e:
            log(f"could not back up the current files ({e}). Nothing was changed."); return 1
        _log_backup(res, "this restore replaces")
    for arc, tgt, mt, _ in todo:
        with zf.open(arc) as s:
            _atomic_write(tgt, chunks=iter(lambda: s.read(1 << 20), b""), mtime=mt)
    log(f"put back {len(todo)} file(s). Files the original command added are left in place.")
    if todo: _log_prune("restore", args.keep_backups)
    log("Now start Claude again.")
    return 0

def cmd_register(args):
    """Link conversations already in ~/.claude/projects into the desktop app (idempotent)."""
    pj = CLAUDE / "projects"
    projects = sorted(p for p in pj.iterdir() if p.is_dir()) if pj.is_dir() else []
    specs = _specs_for_projects(projects)
    if args.project:
        specs = [s for s in specs if same_path(s["cwd"], args.project)]
    if not specs:
        log("no conversations found" + (f" for {args.project}" if args.project else "")); return 0
    rc = app_guard(args, args.dry_run)
    if rc is not None: return rc
    if desktop_roots():
        targets, err = target_orgs(args.account, args.org)
        if err:
            log(err); log("Nothing was changed."); return 5
        for root, org in targets: log(f"desktop app account folder: {org.parent.name}/{org.name}")
    meta = _load_meta()
    kw = dict(base=meta, account=args.account, org=args.org)
    if args.dry_run:
        st = register_desktop(specs, meta, dry=True, listing=True, **kw)
        log(_fmt_register(st, True))
        for line in _fmt_list(st): log(line)
        return 0
    plan = register_desktop(specs, meta, dry=True, **kw)
    if plan["touched"]:
        try: res = write_backup("register", plan["touched"])
        except OSError as e:
            log(f"could not back up the app records this would change ({e}). Nothing was changed."); return 1
        _log_backup(res, "this register changes")
    st = register_desktop(specs, meta, **kw)
    log(_fmt_register(st, False))
    if plan["touched"]: _log_prune("register", args.keep_backups)
    return 0

def _positive(v):
    n = int(v)
    if n < 1: raise argparse.ArgumentTypeError("must be 1 or more")
    return n

def main(argv=None):
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--home", default=None, help="treat this folder as the user's home (tests, other profiles)")
    common.add_argument("--desktop-root", default=None, help="the desktop app's claude-code-sessions folder")
    changes = argparse.ArgumentParser(add_help=False)
    changes.add_argument("--keep-backups", type=_positive, default=KEEP_BACKUPS,
                         help=f"how many backups of this kind to keep (default {KEEP_BACKUPS})")
    changes.add_argument("--app-running-ok", action="store_true",
                         help="do not refuse while the Claude desktop app is running (it may revert records it holds)")
    changes.add_argument("--account", default=None,
                         help="the desktop app account folder to register into (default: the account the app is signed in to)")
    changes.add_argument("--org", default=None, help="the organisation folder inside that account (needed if it has several)")
    ap = argparse.ArgumentParser(prog="sync_claude", description="Sync Claude Code conversations, memory, config and workstreams across machines")
    ap.add_argument("--version", action="version", version=f"claude-sync {VERSION}")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("pack", parents=[common])
    p.add_argument("--out", default=None, help="zip path (default: <cloud folder>/claude-sync/claude-<host>-<date>.zip)")
    p.add_argument("--no-sessions", dest="sessions", action="store_false"); p.set_defaults(sessions=True)
    p.add_argument("--days", type=int, default=None, help="only conversations modified in the last N days")
    p.add_argument("--workstreams", nargs="*", default=[])
    p.add_argument("--full-workstreams", action="store_true", help="include heavy workstream artifacts too")
    p.add_argument("--max-ws-mb", type=float, default=3.0, help="per-file cap for workstream artifacts (default 3 MB)")
    u = sub.add_parser("unpack", parents=[common, changes])
    u.add_argument("--zip", required=True); u.add_argument("--dry-run", action="store_true"); u.add_argument("--yes", action="store_true")
    u.add_argument("--workstreams-dest", default=None)
    u.add_argument("--remap", action="append", default=[], help='force a path remap "OLD=NEW" (repeatable)')
    u.add_argument("--no-remap", dest="auto_remap", action="store_false")
    u.add_argument("--no-register-desktop", dest="register_desktop", action="store_false")
    u.add_argument("--force", "--force-config", dest="force", action="store_true",
                   help="overwrite newer local files too (never replaces the running claude-sync with an older version)")
    u.set_defaults(auto_remap=True, register_desktop=True)
    r = sub.add_parser("register", parents=[common, changes], help="link conversations in ~/.claude/projects into the desktop app")
    r.add_argument("--project", default=None, help="only this project folder"); r.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    _apply_overrides(args)
    return {"pack": cmd_pack, "unpack": cmd_unpack, "register": cmd_register}[args.cmd](args)

if __name__ == "__main__":
    sys.exit(main())
