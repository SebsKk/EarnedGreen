#!/usr/bin/env python3
"""Hermetic tests for sync_claude.py.

Builds fake machines on disk under one temp folder (fake ~/.claude, fake Claude desktop registry shaped
like the real one, fake repos, OneDrive-redirected Desktops), then runs the engine as a subprocess whose
HOME / USERPROFILE / APPDATA / LOCALAPPDATA / XDG_CONFIG_HOME / CLAUDE_SYNC_HOME / CLAUDE_SYNC_DESKTOP_ROOT
all point inside that temp folder. Nothing outside it is read or written.

  python -B test_sync_claude.py            # prints "N passed, M failed", exit 1 on any failure
  python -B test_sync_claude.py --keep     # keep the temp folder for inspection
  python -B test_sync_claude.py --only main,r,l,u   # only the main flow and these sections
  CLAUDE_SYNC_ENGINE=/path/to/other/sync_claude.py python -B test_sync_claude.py   # test another engine copy
Standard library only.
"""
import sys
sys.dont_write_bytecode = True
import base64, hashlib, json, os, platform, re, shutil, struct, subprocess, tempfile, time, traceback, zipfile
from datetime import datetime, timezone
from pathlib import Path

ENGINE = Path(os.environ.get("CLAUDE_SYNC_ENGINE") or Path(__file__).with_name("sync_claude.py")).resolve()
KEEP = "--keep" in sys.argv
T_START = time.time()
DAY = 86400.0

for _s in (sys.stdout, sys.stderr):
    try: _s.reconfigure(encoding="utf-8", errors="replace")
    except Exception: pass

# ---------------------------------------------------------------------------------------------------------
# tiny harness
RESULTS = []
def check(name, cond, detail=""):
    RESULTS.append((name, bool(cond), detail))
    print(("PASS " if cond else "FAIL ") + name + ("" if cond or not detail else f"  -- {detail}"))
    return bool(cond)

def iso(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")

def ep(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()

def ms(s):
    return int(ep(s) * 1000)

def slugify(p):
    """Test-side copy of Claude Code's folder-name rule (checked against SLUG_CASES before use)."""
    s = str(p)
    units = [int.from_bytes(s.encode("utf-16-le")[i:i + 2], "little") for i in range(0, len(s.encode("utf-16-le")), 2)]
    out = "".join(chr(u) if chr(u).isascii() and chr(u).isalnum() else "-" for u in units)
    if len(out) <= 200: return out
    h = 0
    for u in units: h = (h * 31 + u) % (1 << 32)
    h = abs(h - (1 << 32) if h >= 1 << 31 else h)
    digits = ""
    while True:
        h, r = divmod(h, 36); digits = "0123456789abcdefghijklmnopqrstuvwxyz"[r] + digits
        if not h: break
    return out[:200] + "-" + digits

def snapshot(root):
    """relpath -> (size, mtime_ns, sha1) for every file under root (empty dirs recorded too)."""
    out = {}
    root = Path(root)
    if not root.exists(): return out
    for dp, dirs, files in os.walk(root):
        rel_d = os.path.relpath(dp, root)
        if not dirs and not files: out[rel_d + "/"] = ("dir",)
        for f in files:
            p = Path(dp) / f
            st = p.stat()
            out[os.path.relpath(p, root)] = (st.st_size, st.st_mtime_ns, hashlib.sha1(p.read_bytes()).hexdigest())
    return out

def diff_snap(a, b):
    ch = [k for k in set(a) | set(b) if a.get(k) != b.get(k)]
    return sorted(ch)

def set_mtime(p, t):
    os.utime(p, (t, t))

# ---------------------------------------------------------------------------------------------------------
# fake machine
# The engine subprocess gets an ALLOWLISTED environment (never a filtered copy of ours: Windows upper-cases
# names, so a deny-list silently lets ONEDRIVE / USERPROFILE-style variables through). Everything that could
# name a user folder is then set to the fake machine's own sandbox folders.
KEEP_ENV = {"PATH", "PATHEXT", "SYSTEMROOT", "WINDIR", "COMSPEC"}
# Runs the engine as __main__ with the password database unavailable, the way Windows (no pwd module) or a container
# whose uid has no passwd entry is: getpass.getuser() then has nothing left to ask once the user-name variables are gone.
NO_PWD = ("import sys, runpy; sys.modules['pwd'] = None; e = sys.argv[1]; sys.argv = sys.argv[1:]; "
          "runpy.run_path(e, run_name='__main__')")
ONLY = set(sys.argv[sys.argv.index("--only") + 1].split(",")) if "--only" in sys.argv else None   # e.g. --only main,u

def _account_homes():
    """The real account's home from the OS account itself (not from the environment, which may already be a
    sandbox when the suite itself runs inside one), plus ~ as the environment sees it."""
    homes = {os.path.normcase(os.path.expanduser("~"))}
    try:
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes
            adv, ue, k32 = ctypes.WinDLL("advapi32"), ctypes.WinDLL("userenv"), ctypes.WinDLL("kernel32")
            adv.OpenProcessToken.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.POINTER(wintypes.HANDLE)]
            ue.GetUserProfileDirectoryW.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, ctypes.POINTER(wintypes.DWORD)]
            k32.GetCurrentProcess.restype = wintypes.HANDLE; k32.CloseHandle.argtypes = [wintypes.HANDLE]
            tok = wintypes.HANDLE()
            if adv.OpenProcessToken(k32.GetCurrentProcess(), 0x0008, ctypes.byref(tok)):
                n = wintypes.DWORD(1024); buf = ctypes.create_unicode_buffer(1024)
                if ue.GetUserProfileDirectoryW(tok, buf, ctypes.byref(n)): homes.add(os.path.normcase(buf.value))
                k32.CloseHandle(tok)
        else:
            import pwd
            homes.add(os.path.normcase(pwd.getpwuid(os.getuid()).pw_dir))
    except Exception:
        pass
    return {h for h in homes if h and len(h) > 3}

REAL_HOMES = _account_homes()
PROCS = []          # fake app processes started by the tests; always killed at the end

class Machine:
    def __init__(self, root, user, repo_parts, onedrive=None):
        self.root = Path(root)
        self.user = user
        self.home = self.root / "Users" / user
        self.appdata = self.home / "AppData" / "Roaming"
        self.localappdata = self.home / "AppData" / "Local"
        self.claude = self.home / ".claude"
        self.repo = self.home.joinpath(*repo_parts)
        self.onedrive = self.home / onedrive if onedrive else None
        self.user_vars = True       # False: no USERNAME / USER / LOGNAME / LNAME (a POSIX-shaped environment)
        self.no_pwd = False         # True: the OS cannot name the user either (no pwd module / no passwd entry)
        for d in (self.appdata, self.localappdata, self.claude, self.repo):
            d.mkdir(parents=True, exist_ok=True)
        if self.onedrive: self.onedrive.mkdir(parents=True, exist_ok=True)

    @property
    def registry_base(self):
        s = platform.system()
        if s == "Windows": return self.appdata / "Claude" / "claude-code-sessions"
        if s == "Darwin": return self.home / "Library" / "Application Support" / "Claude" / "claude-code-sessions"
        return self.home / ".config" / "Claude" / "claude-code-sessions"

    ACCT, ORG = "0acc0000-0000-4000-8000-00000000acc1", "00a90000-0000-4000-8000-0000000000a9"

    def org_dir(self, create=True):
        d = self.registry_base / self.ACCT / self.ORG
        if create:
            d.mkdir(parents=True, exist_ok=True)
            cfg = self.registry_base.parent / "config.json"      # the app records the signed-in account here
            if not cfg.exists():
                cfg.write_text(json.dumps({"locale": "en-US", "lastKnownAccountUuid": self.ACCT}), encoding="utf-8")
        return d

    def env(self):
        e = {k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}
        tmp = self.root / "tmp"; tmp.mkdir(parents=True, exist_ok=True)
        e.update(HOME=str(self.home), USERPROFILE=str(self.home), APPDATA=str(self.appdata),
                 LOCALAPPDATA=str(self.localappdata), XDG_CONFIG_HOME=str(self.home / ".config"),
                 TEMP=str(tmp), TMP=str(tmp), TMPDIR=str(tmp),
                 CLAUDE_SYNC_HOME=str(self.home), CLAUDE_SYNC_DESKTOP_ROOT=str(self.registry_base),
                 CLAUDE_SYNC_SANDBOX="1", PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8", PYTHONUTF8="1")
        if self.user_vars: e.update(USERNAME=self.user, USER=self.user, LOGNAME=self.user)
        if self.onedrive: e["OneDrive"] = str(self.onedrive)
        return e

    def _cmd(self, engine, args):
        pre = ["-c", NO_PWD] if self.no_pwd else []
        return [sys.executable, "-B", *pre, str(engine or ENGINE), *[str(a) for a in args]]

    def preflight(self):
        """Refuse to run any engine unless its environment provably points only inside the sandbox."""
        root = os.path.normcase(str(self.root))
        bad = [k for k, v in self.env().items() if k.upper() != "PATH"
               for item in v.split(os.pathsep)
               if any(h in os.path.normcase(item) for h in REAL_HOMES) and not os.path.normcase(item).startswith(root)]
        probe = subprocess.run([sys.executable, "-B", "-c",
                                "import os,json;from pathlib import Path;print(json.dumps([str(Path.home()),"
                                "os.environ.get('APPDATA',''),os.environ.get('LOCALAPPDATA',''),"
                                "[v for k,v in os.environ.items() if k.upper().startswith('ONEDRIVE')]]))"],
                               env=self.env(), capture_output=True, text=True, timeout=60)
        home, appdata, local, onedrives = json.loads(probe.stdout)
        inside = all(os.path.normcase(p).startswith(root) for p in [home, appdata, local, *onedrives])
        if bad or not inside:
            raise SystemExit(f"ABORT: sandbox env leaks outside {self.root}: vars={bad} probe={probe.stdout}")

    def run(self, *args, engine=None, timeout=600):
        self.preflight()
        p = subprocess.run(self._cmd(engine, args), env=self.env(), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, cwd=str(self.home))
        return p.returncode, p.stdout + p.stderr

    def popen(self, *args, engine=None):
        """Start the engine without waiting (the interrupted-unpack test kills it mid-write)."""
        self.preflight()
        return subprocess.Popen(self._cmd(engine, args), env=self.env(), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                cwd=str(self.home))

    # --- content builders ------------------------------------------------------------------------------
    def project_dir(self, cwd):
        d = self.claude / "projects" / slugify(cwd)
        d.mkdir(parents=True, exist_ok=True)
        return d

    def write_conv(self, cli, cwd, t0, t1, first_prompt, ai_title=None, custom_title=None,
                   model="claude-transcript-model", mtime=None, extra=(), entrypoint="claude-desktop"):
        d = self.project_dir(cwd)
        cwd = str(cwd)
        base = {"isSidechain": False, "userType": "external", "cwd": cwd, "sessionId": cli, "version": "2.1.0",
                "gitBranch": "main", "entrypoint": entrypoint}
        lines = [
            {"type": "queue-operation", "operation": "enqueue", "timestamp": iso(t0), "sessionId": cli,
             "content": first_prompt},
            dict(base, parentUuid=None, type="user", uuid=cli[:8] + "-u1", timestamp=iso(t0), permissionMode="default",
                 message={"role": "user", "content": first_prompt}),
            dict(base, parentUuid=cli[:8] + "-u1", type="assistant", uuid=cli[:8] + "-a1", timestamp=iso(t0 + 60),
                 requestId="req_1", message={"model": model, "role": "assistant",
                                               "content": [{"type": "text", "text": "Looking at it."}]}),
            dict(base, parentUuid=cli[:8] + "-a1", type="user", uuid=cli[:8] + "-u2", timestamp=iso(t0 + 120),
                 message={"role": "user", "content": [{"type": "tool_result", "tool_use_id": "t1",
                          "content": "edited " + str(Path(cwd) / "src" / "auth.py")}]},
                 toolUseResult={"filePath": str(Path(cwd) / "src" / "auth.py")}),
        ]
        if ai_title: lines.append({"type": "ai-title", "aiTitle": ai_title, "sessionId": cli})
        if custom_title: lines.append({"type": "custom-title", "customTitle": custom_title, "sessionId": cli})
        lines.append(dict(base, parentUuid=cli[:8] + "-u2", type="assistant", uuid=cli[:8] + "-a2",
                          timestamp=iso(t1), requestId="req_2",
                          message={"model": model, "role": "assistant", "content": [{"type": "text", "text": "Done."}]}))
        lines.extend(extra)
        lines.append({"type": "last-prompt", "lastPrompt": first_prompt[:40], "leafUuid": cli[:8] + "-a2", "sessionId": cli})
        if ai_title: lines.append({"type": "ai-title", "aiTitle": ai_title, "sessionId": cli})
        if custom_title: lines.append({"type": "custom-title", "customTitle": custom_title, "sessionId": cli})
        p = d / f"{cli}.jsonl"
        p.write_text("".join(json.dumps(l) + "\n" for l in lines), encoding="utf-8")
        set_mtime(p, mtime if mtime is not None else t1 + 30)
        return p

    def write_reg(self, cli, cwd, title, title_source, created, last, focused=None, archived=False, starred=None,
                  model="claude-src-model", local_id=None, extra=None, org=None):
        o = {"sessionId": local_id or ("local_" + hashlib.md5(cli.encode()).hexdigest()[:8] + "-1111-4111-8111-111111111111"),
             "cliSessionId": cli, "cwd": str(cwd), "originCwd": str(cwd),
             "lastFocusedAt": int((focused or last) * 1000), "createdAt": int(created * 1000),
             "lastActivityAt": int(last * 1000), "model": model, "effort": "high", "isArchived": archived,
             "title": title, "titleSource": title_source, "permissionMode": "auto",
             "remoteMcpServersConfig": [{"url": "https://mcp.example.invalid/sse", "name": "x"}],
             "chromePermissionMode": "skip_all_permission_checks", "completedTurns": 7,
             "alwaysAllowedReasons": [], "sessionPermissionUpdates": [], "classifierSummaryEnabled": True,
             "reportFindingsCard": True, "spawnSeed": {}, "lastSpawnRootDetected": False}
        if starred is not None: o["isStarred"] = starred
        if extra: o.update(extra)
        p = (org or self.org_dir()) / (o["sessionId"] + ".json")
        p.write_text(json.dumps(o, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
        return p

    def tombstone(self, cli, when):
        (self.org_dir() / f"deleted_{cli}").write_text(str(int(when * 1000)), encoding="utf-8")

    def registry_entries(self):
        out = {}
        base = self.registry_base
        if not base.is_dir(): return out
        for f in base.glob("*/*/local_*.json"):
            o = json.loads(f.read_text(encoding="utf-8"))
            out.setdefault(o.get("cliSessionId"), []).append((f, o))
        return out

# ---------------------------------------------------------------------------------------------------------
# fixture: machine A (source) and the conversations it holds
C = {n: f"feedface-0000-4000-8000-{n:012d}" for n in range(1, 11)}
LONG_DIR = "zażółć-" + "gęślą-jaźń-" * 16   # non-ASCII, pushes the slug past 200
T = {  # (first timestamp, last timestamp) — all in 2025, far from "now"
    1: (ep("2025-03-01T10:00:00Z"), ep("2025-03-05T12:00:00Z")),
    2: (ep("2025-04-10T09:00:00Z"), ep("2025-04-12T18:00:00Z")),
    3: (ep("2025-02-01T08:00:00Z"), ep("2025-02-02T09:30:00Z")),
    4: (ep("2025-01-10T07:00:00Z"), ep("2025-01-11T16:45:00Z")),
    5: (ep("2025-05-01T10:00:00Z"), ep("2025-05-01T11:00:00Z")),
    6: (ep("2025-05-20T10:00:00Z"), ep("2025-05-21T11:00:00Z")),
    9: (ep("2024-12-01T10:00:00Z"), ep("2024-12-02T11:00:00Z")),
    10: (ep("2024-11-01T10:00:00Z"), ep("2024-11-02T11:00:00Z")),
}
C10_PROMPT = r"fix X:\work\alice\pay.py rounding, it drops cents on refunds sometimes"
BOB_NATIVE = "b0b00000-0000-4000-8000-0000000000b1"
BOB_NATIVE_T = (ep("2025-03-02T10:00:00Z"), ep("2025-03-03T10:00:00Z"))
C4_PROMPT = "Hi Claude, can you summarise the quarterly numbers for the board? Then draft an email to the team."
C3_PROMPT = "please look at the payment service and tell me what you would refactor first and why it matters"
SECRET_TOKEN = "tok-SECRET-oauth-value"
SECRET_ENV = "sk-test-SECRET123"
# c11: a NATIVE record whose app title is a short first prompt, word for word (the app wrote it back as a
# custom-title line); the conversation's AI title differs. It must not be mistaken for a claude-sync 2.x record.
C11 = "feedface-0000-4000-8000-000000000011"
C11_PROMPT = "Fix the flaky login test"
T11 = (ep("2025-06-10T10:00:00Z"), ep("2025-06-10T12:00:00Z"))

def engine_stub(version):
    return f'VERSION = "{version}"\n# stub engine used only as bundle payload in tests\n'

def build_A(S):
    A = Machine(S / "A", "alice", ("Desktop", "GithubRepos"))
    sub = A.repo / "subproj"; sub.mkdir(parents=True, exist_ok=True)
    now = time.time()
    A.write_conv(C[1], A.repo, *T[1], "hello claude, please fix the login bug in the auth module now.",
                 ai_title="Fix auth login bug", custom_title="Auth login fix", model="claude-transcript-model-1")
    A.write_conv(C[2], A.repo, *T[2], "draft the release notes for version two of the app please",
                 custom_title="My renamed chat", model="claude-transcript-model-2")
    A.write_conv(C[3], sub, *T[3], C3_PROMPT, ai_title="Refactor payment service", model="claude-transcript-model-3")
    A.write_conv(C[4], A.repo, *T[4], C4_PROMPT, model="claude-transcript-model-4")
    A.write_conv(C[5], A.repo, *T[5], "a conversation the user deleted on machine A", ai_title="Deleted on A")
    A.write_conv(C[6], A.repo, *T[6], "a conversation the user deleted on machine B", ai_title="Deleted on B")
    A.write_conv(C[7], A.repo, *T[6], "headless run from a script", ai_title="Headless run", entrypoint="sdk-cli")
    A.write_conv(C[8], A.repo / LONG_DIR, *T[6], "work in a deep folder", ai_title="Deep folder work")
    # a project folder holding only side artifacts (no conversation), named just under 200 here, over 200 on B
    pad = 196 - len(slugify(A.repo / "w"))
    side = A.claude / "projects" / slugify(A.repo / ("w" + "q" * pad)) / "0b0e0000-0000-4000-8000-000000000001" / "workflows" / "scripts"
    side.mkdir(parents=True, exist_ok=True)
    (side / "run.js").write_text("// side artifact\n", encoding="utf-8")
    # subagent side folder of c1
    sa = A.project_dir(A.repo) / C[1] / "subagents"; sa.mkdir(parents=True, exist_ok=True)
    (sa / "agent-a1.jsonl").write_text(json.dumps({"type": "user", "cwd": str(A.repo), "isSidechain": True,
                                                   "timestamp": iso(T[1][0] + 300)}) + "\n", encoding="utf-8")
    (sa / "agent-a1.meta.json").write_text(json.dumps({"agentType": "Explore", "description": "x", "spawnDepth": 1,
                                                       "toolUseId": "t9"}), encoding="utf-8")
    set_mtime(sa / "agent-a1.jsonl", T[1][0] + 400)
    # desktop registry on A (c3, c4 are CLI-only: no entry)
    A.write_reg(C[1], A.repo, "Auth login fix", "auto", T[1][0], T[1][1], starred=True, model="claude-src-model-1")
    # the app stamps lastActivityAt when a turn STARTS; the conversation's last line is an hour later
    A.write_reg(C[2], A.repo, "My renamed chat", "user", T[2][0], T[2][1] - 3600, archived=True, model="claude-src-model-2",
                extra={"permissionMode": "bypassPermissions"})
    A.write_reg(C[6], A.repo, "Deleted on B", "auto", T[6][0], T[6][1])
    # A's app still lists c3 under a legacy claude-sync <= 2.x record: first-prompt title, fixed model id
    A.write_reg(C[3], A.repo / "subproj", C3_PROMPT[:60], "auto", T[3][0], T[3][1] - 7 * DAY, model="claude-opus-4-8",
                local_id="local_0d1d0000-4444-4444-8444-444444444444", extra={"completedTurns": 0})   # stale times too
    # c10: listed on A under a 2.x record whose first-prompt title holds a path that the restore remaps
    # ... and the app wrote that 2.x title back into the conversation as a custom-title line (seen on real data)
    A.write_conv(C[10], A.repo, *T[10], C10_PROMPT, ai_title="Fix refund rounding", custom_title=C10_PROMPT[:60])
    A.write_reg(C[10], A.repo, C10_PROMPT[:60], "auto", T[10][0], T[10][1], model="claude-opus-4-8",
                local_id="local_0d1d0000-5555-4555-8555-555555555555", extra={"completedTurns": 0})
    # c9: the first line is bigger than any fixed-size head read (a pasted document)
    A.write_conv(C[9], A.repo, *T[9], "summarise this: " + "lorem ipsum " * 40000, custom_title="Big paste summary")
    A.write_conv(C11, A.repo, *T11, C11_PROMPT, custom_title=C11_PROMPT, ai_title="Stabilise login test timing")
    A.write_reg(C11, A.repo, C11_PROMPT, "auto", *T11, model="claude-src-model-11")
    A.tombstone(C[5], T[5][1] + 100)
    # memory (A's alpha is OLDER by content but has a NEWER file mtime; A's beta is NEWER by content, older mtime)
    mem = A.project_dir(A.repo) / "memory"; mem.mkdir(parents=True, exist_ok=True)
    (mem / "MEMORY.md").write_text("# Memory Index\n\n- [Alpha](alpha.md) — alpha from A\n- [Beta](beta.md) — beta from A\n", encoding="utf-8")
    (mem / "alpha.md").write_text("---\nname: alpha\nmetadata:\n  modified: 2025-06-01T00:00:00.000Z\n---\nalpha body from A (older)\n", encoding="utf-8")
    (mem / "beta.md").write_text("---\nname: beta\nmetadata:\n  modified: 2025-09-01T00:00:00.000Z\n---\nbeta body from A (newer)\n", encoding="utf-8")
    set_mtime(mem / "alpha.md", now - 3600)
    set_mtime(mem / "beta.md", now - 10 * DAY)
    set_mtime(mem / "MEMORY.md", now - 5 * DAY)
    # config + skills
    (A.claude / "CLAUDE.md").write_text(f"# Global\nAlways read {A.repo / 'notes.md'} first.\n"
                                        "Git Bash lives in C:\\Program Files\\Git\\bin\\bash.exe here.\n", encoding="utf-8")
    (A.claude / "settings.json").write_text(json.dumps({
        "hooks": {"Stop": [{"hooks": [{"type": "command", "command": f"python {A.home / 'hooks' / 'stop.py'}"}]}]},
        "env": {"MY_SERVICE_TOKEN": SECRET_ENV, "PLAIN_SETTING": "1"}}, indent=2), encoding="utf-8")
    (A.claude / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": SECRET_TOKEN}}), encoding="utf-8")
    sk = A.claude / "skills" / "claude-sync"; sk.mkdir(parents=True, exist_ok=True)
    (sk / "sync_claude.py").write_text(engine_stub("1.0.0"), encoding="utf-8")
    (sk / "SKILL.md").write_text("---\nname: claude-sync\n---\nold skill text from A\n", encoding="utf-8")
    set_mtime(sk / "sync_claude.py", now - 3600); set_mtime(sk / "SKILL.md", now - 3600)
    other = A.claude / "skills" / "other-skill"; other.mkdir(parents=True, exist_ok=True)
    (other / "SKILL.md").write_text("A version of other-skill\n", encoding="utf-8"); set_mtime(other / "SKILL.md", now - 10 * DAY)
    new = A.claude / "skills" / "new-skill"; new.mkdir(parents=True, exist_ok=True)
    (new / "SKILL.md").write_text("new skill only on A\n", encoding="utf-8")
    set_mtime(A.claude / "CLAUDE.md", now - 2 * DAY)
    # workstreams inside the repo
    ws = A.repo / "workstreams" / "feat-x"; ws.mkdir(parents=True, exist_ok=True)
    (ws / "feat-x.md").write_text("# feat-x\nlog from A\n", encoding="utf-8")
    return A

def build_B(S):
    """Different username, Desktop redirected into OneDrive under a localized name, desktop app in use."""
    B = Machine(S / "B", "bob", ("OneDrive", "Skrivebord", "GithubRepos"), onedrive="OneDrive")
    (B.repo / "subproj").mkdir(parents=True, exist_ok=True)
    now = time.time()
    # the app already knows the repo (a native conversation of bob's) -> project path is known + trusted
    B.write_conv(BOB_NATIVE, B.repo, *BOB_NATIVE_T, "bob's own work", custom_title="Bob's own chat")
    B.write_reg(BOB_NATIVE, B.repo, "Bob's own chat", "auto", *BOB_NATIVE_T)
    # the user deleted c6 on B earlier
    B.tombstone(C[6], now - 20 * DAY)
    # a legacy entry written by the OLD claude-sync for c3: random local id, first-prompt title, no activity info
    B.write_reg(C[3], B.repo / "subproj", C3_PROMPT[:60], "auto", T[3][0], T[3][1] - 10 * DAY, model="claude-opus-4-8",
                local_id="local_0d1d0000-2222-4222-8222-222222222222", extra={"completedTurns": 0})
    # memory: B's alpha is NEWER by content (older mtime); B's beta OLDER by content (newer mtime); gamma local-only
    mem = B.project_dir(B.repo) / "memory"; mem.mkdir(parents=True, exist_ok=True)
    (mem / "MEMORY.md").write_text("# Memory Index\n\n- [Alpha](alpha.md) — alpha from B\n- [Gamma](gamma.md) — local only on B\n", encoding="utf-8")
    (mem / "alpha.md").write_text("---\nname: alpha\nmetadata:\n  modified: 2025-08-15T00:00:00.000Z\n---\nalpha body from B (newer)\n", encoding="utf-8")
    (mem / "beta.md").write_text("---\nname: beta\nmetadata:\n  modified: 2025-05-01T00:00:00.000Z\n---\nbeta body from B (older)\n", encoding="utf-8")
    (mem / "gamma.md").write_text("---\nname: gamma\n---\ngamma only on B\n", encoding="utf-8")
    set_mtime(mem / "alpha.md", now - 30 * DAY)
    set_mtime(mem / "beta.md", now - DAY)
    set_mtime(mem / "MEMORY.md", now - 30 * DAY)
    # config: B's CLAUDE.md is old; B's credentials must survive untouched
    (B.claude / "CLAUDE.md").write_text("# B global (old)\n", encoding="utf-8"); set_mtime(B.claude / "CLAUDE.md", now - 20 * DAY)
    (B.claude / ".credentials.json").write_text(json.dumps({"claudeAiOauth": {"accessToken": "bob-token"}}), encoding="utf-8")
    # B runs the engine under test FROM its installed skill folder (the running skill must never be downgraded)
    sk = B.claude / "skills" / "claude-sync"; sk.mkdir(parents=True, exist_ok=True)
    shutil.copy2(ENGINE, sk / "sync_claude.py")
    (sk / "SKILL.md").write_text("---\nname: claude-sync\n---\nnewer skill text on B\n", encoding="utf-8")
    set_mtime(sk / "sync_claude.py", now - 10 * DAY); set_mtime(sk / "SKILL.md", now - 10 * DAY)
    other = B.claude / "skills" / "other-skill"; other.mkdir(parents=True, exist_ok=True)
    (other / "SKILL.md").write_text("B version of other-skill (newer)\n", encoding="utf-8"); set_mtime(other / "SKILL.md", now - DAY)
    return B

def build_C(S):
    """CLI-only machine (no desktop app), Desktop redirected under another localized name, OLDER claude-sync."""
    Cm = Machine(S / "C", "carol", ("OneDrive", "Escritorio", "GithubRepos"), onedrive="OneDrive")
    (Cm.repo / "subproj").mkdir(parents=True, exist_ok=True)
    sk = Cm.claude / "skills" / "claude-sync"; sk.mkdir(parents=True, exist_ok=True)
    (sk / "sync_claude.py").write_text(engine_stub("0.5.0"), encoding="utf-8")
    set_mtime(sk / "sync_claude.py", time.time() - 60)   # newest mtime, oldest content
    return Cm

def json_escaped(p):
    return json.dumps(str(p))[1:-1]

# Claude Code's own project-folder names for these paths, produced by the app's JS function (replace every UTF-16
# unit outside [a-zA-Z0-9] with '-', and past 200 characters cut to 200 plus '-' and a base-36 hash of the path).
SLUG_CASES = [
    ("C:\\Users\\alex\\Desktop\\GithubRepos", "C--Users-alex-Desktop-GithubRepos", None),
    ("C:\\Users\\\u0141ukasz\\Pulpit\\za\u017c\u00f3\u0142\u0107 g\u0119\u015bl\u0105", "C--Users--ukasz-Pulpit-za-----g--l-", None),
    ("C:\\Users\\alex\\" + "very-long-folder-name\\" * 12, "C--Users-alex-very-long-folder-name-very", "1z5pg5"),
    ("/home/j\u00f3zef/" + "x" * 250, "-home-j-zef-xxxxxxxx", "5nzbmq"),
    ("/Users/a/\U0001F600emoji/" + "deep/" * 50, "-Users-a---emoji-deep-", "wc0vcg"),
    ("C:\\" + "\u0105" * 300, "C------------", "hhx1i3"),
    ("/tmp/short", "-tmp-short", None),
]

def load_engine_module():
    import importlib.util
    spec = importlib.util.spec_from_file_location("sync_claude_under_test", str(ENGINE))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)          # import only: no I/O happens at import time
    return mod

# ---------------------------------------------------------------------------------------------------------
def order_key(o):
    return max(o.get("lastActivityAt") or 0, o.get("lastFocusedAt") or 0)

def main():
    S = Path(tempfile.mkdtemp(prefix="cst-", dir=os.environ.get("CLAUDE_SYNC_TEST_TMP")))
    print(f"engine: {ENGINE}\nsandbox: {S}")
    try:
        try:
            if ONLY is None or "main" in ONLY: run_all(S)
        except Exception:
            traceback.print_exc()
            check("suite ran to completion", False, "exception (see traceback)")
        for name, fn in SECTIONS:                # independent sections: one crashing never hides the others
            if ONLY is not None and name not in ONLY: continue
            try:
                fn(S / name)
            except Exception:
                traceback.print_exc()
                check(f"section {name} ran to completion", False, "exception (see traceback)")
    finally:
        for p in PROCS:
            try: p.kill(); p.wait(timeout=30)
            except Exception: pass
        if KEEP: print(f"kept sandbox: {S}")
        else: shutil.rmtree(S, ignore_errors=True)
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    print(f"{passed} passed, {failed} failed")
    return 1 if failed else 0

def run_all(S):
    mod = load_engine_module()
    def slug_ok(fn):
        bad = []
        for path, expect, suffix in SLUG_CASES:
            got = fn(path)
            ok = got == expect if suffix is None else (len(got) == 207 and got.startswith(expect) and got.endswith("-" + suffix))
            if not ok: bad.append((path[:24], got[-24:]))
        return bad
    if slug_ok(slugify):
        raise SystemExit(f"ABORT: the test's own slug helper disagrees with Claude Code: {slug_ok(slugify)}")
    check("project-folder names match Claude Code exactly (non-ASCII, emoji, > 200 chars)", not slug_ok(mod.slugify),
          repr(slug_ok(mod.slugify)))
    src, dst = "C:\\Users\\a\\repo", "C:\\Users\\a\\OneDrive\\C--Users-a-repo-old\\repo"
    text = json.dumps({"cwd": src, "file": src + "\\x.py"}) + "\nraw " + src + "\\y\nslug C--Users-a-repo-sub\n"
    want = json.dumps({"cwd": dst, "file": dst + "\\x.py"}) + "\nraw " + dst + "\\y\nslug " + slugify(dst) + "-sub\n"
    got = mod.rewrite_text(text, [(src, dst)])
    check("path rewrite is one pass (a destination that contains the source is not rewritten again)", got == want, repr(got))

    A = build_A(S)
    zdir = S / "zips"; zdir.mkdir()
    bundle = zdir / "bundle1.zip"
    a_mtimes = {c: (A.project_dir(A.repo if c != C[3] else A.repo / "subproj") / f"{c}.jsonl").stat().st_mtime for c in C.values()
                if (A.project_dir(A.repo if c != C[3] else A.repo / "subproj") / f"{c}.jsonl").exists()}
    a_sub_mtime = (A.project_dir(A.repo) / C[1] / "subagents" / "agent-a1.jsonl").stat().st_mtime

    # ---------------- PACK on A ----------------
    a_before = snapshot(A.home)
    rc, out = A.run("pack", "--out", bundle)
    check("pack exits 0", rc == 0, out[-800:])
    check("pack leaves machine A untouched", diff_snap(a_before, snapshot(A.home)) == [],
          str(diff_snap(a_before, snapshot(A.home))[:5]))
    names = zipfile.ZipFile(bundle).namelist() if bundle.exists() else []
    blob = b"".join(zipfile.ZipFile(bundle).read(n) for n in names) if names else b""
    check("no credentials in bundle", names and not any(n.endswith(".credentials.json") for n in names)
          and SECRET_TOKEN.encode() not in blob)
    check("pack warns: CLAUDE.md carries an absolute personal path",
          re.search(r"CLAUDE\.md.*absolute|absolute.*CLAUDE\.md", out, re.I | re.S) is not None and "notes.md" in out, out[-1500:])
    check("pack warns: settings.json carries an absolute personal path",
          re.search(r"settings\.json.*absolute|absolute.*settings\.json", out, re.I | re.S) is not None, out[-1500:])
    check("pack never prints secret values", SECRET_ENV not in out and SECRET_TOKEN not in out)
    check("pack does not warn about standard system paths", "Program Files" not in out)
    check("bundle ships no __pycache__", not any("__pycache__" in n for n in names))

    # ---------------- DRY-RUN on B ----------------
    B = build_B(S)
    b_engine = B.claude / "skills" / "claude-sync" / "sync_claude.py"
    b_engine_bytes = b_engine.read_bytes()
    b_before = snapshot(B.home)
    rc, out = B.run("unpack", "--zip", bundle, "--dry-run", engine=b_engine)
    check("dry-run exits 0", rc == 0, out[-800:])
    check("dry-run changes nothing on B", diff_snap(b_before, snapshot(B.home)) == [],
          str(diff_snap(b_before, snapshot(B.home))[:8]))

    # ---------------- UNPACK on B ----------------
    a_before = snapshot(A.home)
    rc, out = B.run("unpack", "--zip", bundle, "--yes", "--remap", r"X:\work\alice=X:\work\bob", engine=b_engine)
    check("unpack exits 0", rc == 0, out[-1500:])
    check("unpack on B writes nothing into machine A's folders", diff_snap(a_before, snapshot(A.home)) == [],
          str(diff_snap(a_before, snapshot(A.home))[:5]))

    reg = B.registry_entries()
    def entry(c):
        lst = reg.get(c) or []
        return lst[0][1] if len(lst) == 1 else None
    e = {n: entry(C[n]) for n in C}
    # --- titles as the app reads them
    check("title c1 = the app's own title (source registry / custom-title)", e[1] and e[1].get("title") == "Auth login fix",
          repr(e[1] and e[1].get("title")))
    check("title c2 = user rename, titleSource user kept", e[2] and e[2].get("title") == "My renamed chat"
          and e[2].get("titleSource") == "user", repr(e[2] and (e[2].get("title"), e[2].get("titleSource"))))
    check("title c3 = ai-title (legacy first-prompt title repaired, no duplicate)",
          e[3] and e[3].get("title") == "Refactor payment service" and len(reg.get(C[3]) or []) == 1,
          repr([o.get("title") for _, o in reg.get(C[3]) or []]))
    check("title c4 = cleaned first prompt (no greeting, first sentence)",
          e[4] and (e[4].get("title") or "").startswith("Summarise the quarterly numbers for the board")
          and len(e[4].get("title")) <= 81, repr(e[4] and e[4].get("title")))
    # --- times and order
    check("c1/c2 created+lastActivity carried from the source app",
          e[1] and e[2] and e[1].get("createdAt") == int(T[1][0] * 1000) and e[1].get("lastActivityAt") == int(T[1][1] * 1000)
          and e[2].get("createdAt") == int(T[2][0] * 1000) and e[2].get("lastActivityAt") == int((T[2][1] - 3600) * 1000),
          repr([(x or {}).get("createdAt") for x in (e[1], e[2])]))
    check("c4 created+lastActivity taken from the conversation itself",
          e[4] and e[4].get("createdAt") == int(T[4][0] * 1000) and e[4].get("lastActivityAt") == int(T[4][1] * 1000),
          repr(e[4] and (e[4].get("createdAt"), e[4].get("lastActivityAt"))))
    restored = [x for x in (e[1], e[2], e[3], e[4]) if x]
    check("no restored time is 'now'", len(restored) == 4 and all(
        max(x.get(k) or 0 for k in ("createdAt", "lastActivityAt", "lastFocusedAt")) < (T_START - DAY) * 1000 for x in restored))
    bob = entry(BOB_NATIVE)
    ordered = [c for c, o in sorted(((c, x) for c, x in ((C[1], e[1]), (C[2], e[2]), (C[3], e[3]), (C[4], e[4]), (BOB_NATIVE, bob)) if x),
                                    key=lambda t: -order_key(t[1]))]
    check("sidebar order (max(lastActivityAt,lastFocusedAt) desc) follows real activity",
          ordered == [C[2], C[1], BOB_NATIVE, C[3], C[4]], repr([o[-1] for o in ordered]))
    # --- file mtimes (zip extraction must not reset them)
    b_proj = B.claude / "projects" / slugify(B.repo)
    b_sub = B.claude / "projects" / slugify(B.repo / "subproj")
    got = {}
    for n in (1, 2, 3, 4):
        p = (b_sub if n == 3 else b_proj) / f"{C[n]}.jsonl"
        got[n] = p.stat().st_mtime if p.exists() else None
    check("restored conversation files keep their source mtimes",
          all(got[n] is not None and abs(got[n] - a_mtimes[C[n]]) < 2.1 for n in (1, 2, 3, 4)),
          repr({n: (got[n], a_mtimes[C[n]]) for n in (1, 2, 3, 4)}))
    sp = b_proj / C[1] / "subagents" / "agent-a1.jsonl"
    check("restored side-folder files keep their source mtimes", sp.exists() and abs(sp.stat().st_mtime - a_sub_mtime) < 2.1)
    # --- native-like entries
    ok_ids = all(x and x.get("sessionId") == "local_" + C[n] and (B.org_dir() / f"local_{C[n]}.json").exists()
                 for n, x in ((1, e[1]), (2, e[2]), (4, e[4])))
    check("new entries use the app's own id scheme local_<cliSessionId>", ok_ids)
    check("cwd/originCwd remapped to this machine",
          e[1] and e[1].get("cwd") == str(B.repo) and e[1].get("originCwd") == str(B.repo)
          and e[3] and e[3].get("cwd") == str(B.repo / "subproj"), repr(e[1] and e[1].get("cwd")))
    check("model from source app (c1) / from the conversation (c4), never a hard-coded id",
          e[1] and e[1].get("model") == "claude-src-model-1" and e[4] and e[4].get("model") == "claude-transcript-model-4",
          repr((e[1] and e[1].get("model"), e[4] and e[4].get("model"))))
    reg_blob = "".join(f.read_text(encoding="utf-8") for f in B.org_dir().glob("local_*.json") if "0d1d0000" not in f.name)
    check("no hard-coded model id in written entries", "claude-opus-4-8" not in reg_blob)
    check("archived / pinned flags carried", e[2] and e[2].get("isArchived") is True and e[1] and e[1].get("isStarred") is True)
    created = [x for x in (e[1], e[2], e[4]) if x]          # e[3] is a pre-existing record, only refreshed
    check("unsafe per-machine permissions not copied into new records", len(created) == 3 and all(
        "chromePermissionMode" not in x and "remoteMcpServersConfig" not in x
        and x.get("permissionMode") != "bypassPermissions" for x in created))
    check("tombstones respected (deleted on A, deleted on B)", not reg.get(C[5]) and not reg.get(C[6]),
          repr((bool(reg.get(C[5])), bool(reg.get(C[6])))))
    check("native entry untouched", bob and bob.get("title") == "Bob's own chat")
    check("legacy 2.x title is recognised on the source conversation even when remapping changes it",
          e[10] and e[10].get("title") == "Fix refund rounding", repr(e[10] and e[10].get("title")))
    check("a conversation whose first line is huge is still listed with its title",
          e[9] and e[9].get("title") == "Big paste summary" and e[9].get("cwd") == str(B.repo), repr(e[9] and e[9].get("title")))
    check("legacy source record with stale times: last activity taken from the conversation",
          e[3] and e[3].get("lastActivityAt") == int(T[3][1] * 1000), repr(e[3] and e[3].get("lastActivityAt")))
    check("headless SDK runs are not added to the sidebar", not reg.get(C[7]) and (b_proj / f"{C[7]}.jsonl").exists())
    side_hits = [p for p in (B.claude / "projects").glob("*/0b0e0000-0000-4000-8000-000000000001/workflows/scripts/run.js")]
    names_ok = all(len(p.name) <= 200 or re.fullmatch(r".{200}-[0-9a-z]+", p.name)
                   for p in (B.claude / "projects").iterdir())
    check("every project folder name has Claude Code's shape (<= 200, or 200 + '-' + hash)", names_ok,
          repr([len(p.name) for p in (B.claude / "projects").iterdir()]))
    side_src = [p.name for p in (A.claude / "projects").iterdir() if (p / "0b0e0000-0000-4000-8000-000000000001").is_dir()]
    check("side-artifact-only project restored (fixture: <= 200 on A, > 200 once remapped to B)",
          len(side_hits) == 1 and side_src and len(side_src[0]) <= 200
          and len(side_src[0]) + len(slugify(B.repo)) - len(slugify(A.repo)) > 200,
          f"source name length {[len(n) for n in side_src]}; if the sandbox path is too long, set CLAUDE_SYNC_TEST_TMP shorter")
    long_proj = B.claude / "projects" / slugify(str(B.repo / LONG_DIR))
    check("deep non-ASCII folder: restored under Claude Code's own folder name and listed",
          len(slugify(str(B.repo / LONG_DIR))) > 200 and (long_proj / f"{C[8]}.jsonl").exists()
          and e[8] and e[8].get("cwd") == str(B.repo / LONG_DIR),
          repr(sorted(p.name[-30:] for p in (B.claude / "projects").iterdir())))
    # --- path remap
    check("project folder slug remapped", b_proj.is_dir() and not (B.claude / "projects" / slugify(A.repo)).exists())
    c1_txt = (b_proj / f"{C[1]}.jsonl").read_text(encoding="utf-8") if (b_proj / f"{C[1]}.jsonl").exists() else ""
    check("in-file paths remapped (no source path left)", c1_txt and json_escaped(A.repo) not in c1_txt and str(A.home) not in c1_txt
          and json_escaped(B.repo) in c1_txt)
    claude_md = (B.claude / "CLAUDE.md").read_text(encoding="utf-8") if (B.claude / "CLAUDE.md").exists() else ""
    check("older local CLAUDE.md replaced and remapped", "Always read" in claude_md and str(B.repo) in claude_md)
    # --- memory
    mem = b_proj / "memory"
    idx = (mem / "MEMORY.md").read_text(encoding="utf-8")
    check("MEMORY.md merged (both machines' pointers kept)", all(s in idx for s in ("(alpha.md)", "(beta.md)", "(gamma.md)")), idx)
    check("memory newer-wins by content timestamp: newer local kept", "alpha body from B (newer)" in (mem / "alpha.md").read_text(encoding="utf-8"))
    check("memory newer-wins by content timestamp: newer bundle taken", "beta body from A (newer)" in (mem / "beta.md").read_text(encoding="utf-8"))
    check("local-only memory survives", (mem / "gamma.md").exists())
    # --- skills
    check("running claude-sync never downgraded", b_engine.read_bytes() == b_engine_bytes)
    check("newer local SKILL.md of claude-sync kept", "newer skill text on B" in (B.claude / "skills" / "claude-sync" / "SKILL.md").read_text(encoding="utf-8"))
    check("newer local skill kept", "B version" in (B.claude / "skills" / "other-skill" / "SKILL.md").read_text(encoding="utf-8"))
    check("skill missing locally restored", (B.claude / "skills" / "new-skill" / "SKILL.md").exists())
    # --- credentials, workstreams, backup
    check("local credentials untouched", json.loads((B.claude / ".credentials.json").read_text(encoding="utf-8"))["claudeAiOauth"]["accessToken"] == "bob-token")
    b_blob = b"".join(p.read_bytes() for p in B.home.rglob("*") if p.is_file() and p.suffix != ".zip")
    check("no source credentials anywhere on B", SECRET_TOKEN.encode() not in b_blob)
    check("workstreams restored under this machine's repo", (B.repo / "workstreams" / "feat-x" / "feat-x.md").exists())
    check("safety backup written", any((B.claude / "backups").glob("pre-unpack-*.zip")))
    unpack_out = out

    # ---- 3.1.0 checks on the first unpack --------------------------------------------------------------
    e11 = entry(C11)
    check("[fix10] a native record titled with a short first prompt keeps its title and model through a restore",
          e11 and e11.get("title") == C11_PROMPT and e11.get("model") == "claude-src-model-11",
          repr(e11 and (e11.get("title"), e11.get("model"))))
    b_after = snapshot(B.home)
    bk_rel = os.path.join(".claude", "backups")
    reg_rel = os.path.relpath(B.registry_base, B.home)
    overwritten = {k for k in b_before if k in b_after and b_after[k] != b_before[k] and not k.startswith(bk_rel)}
    needed = {b_before[k][2] for k in overwritten}
    allowed = needed | {v[2] for k, v in b_before.items() if k.startswith(reg_rel) and len(v) == 3}
    backups = sorted((B.claude / "backups").glob("pre-unpack-*.zip"))
    got, extra = set(), []
    if backups:
        with zipfile.ZipFile(backups[-1]) as z:
            for n in z.namelist():
                if n.endswith("/") or n in ("manifest.json", "README.txt", "sync_claude.py") or n.startswith("meta/"): continue
                h = hashlib.sha1(z.read(n)).hexdigest(); got.add(h)
                if h not in allowed: extra.append(n)
    check("[fix6] the backup holds the old copy of every file the unpack overwrote, and nothing else (records aside)",
          backups and overwritten and needed <= got and not extra,
          f"overwritten {len(overwritten)}, missing {len(needed - got)}, extra {len(extra)} e.g. {extra[:4]}")
    check("[fix6] unpack prints the backup's size",
          re.search(r"backup[^\n]*\(\s*\d+(\.\d+)?\s*(MB|KB|bytes)", unpack_out, re.I) is not None, unpack_out[-800:])
    litter = [str(p) for p in B.home.rglob("*") if p.is_file() and (p.name.endswith(".partial") or p.name.startswith(".claude-sync-"))]
    check("[fix1] a completed unpack leaves no temporary files", not litter, repr(litter[:3]))
    snap_b1 = snapshot(B.home)
    rc, out_again = B.run("unpack", "--zip", bundle, "--yes", "--remap", r"X:\work\alice=X:\work\bob", engine=b_engine)
    d_again = diff_snap(snap_b1, snapshot(B.home))
    check("[fix6] unpacking the same bundle again plans no writes, makes no backup and changes nothing",
          rc == 0 and not d_again and re.search(r"plan: write 0, merge 0", out_again) is not None,
          f"{d_again[:6]} {out_again[-600:]}")

    # ---------------- REGISTER is idempotent ----------------
    rc1, out1 = B.run("register")
    snap1 = snapshot(B.registry_base)
    rc2, out2 = B.run("register")
    snap2 = snapshot(B.registry_base)
    check("register twice: second run changes nothing", rc1 == 0 and rc2 == 0 and diff_snap(snap1, snap2) == [],
          str(diff_snap(snap1, snap2)[:5]) + out2[-400:])
    rc3, out3 = B.run("register", "--dry-run")
    check("register --dry-run changes nothing", rc3 == 0 and diff_snap(snap2, snapshot(B.registry_base)) == [])

    # ---------------- ping-pong: A continues c1, B continues c3, re-sync ----------------
    t_new = ep("2025-06-01T10:00:00Z")
    a_c1 = A.project_dir(A.repo) / f"{C[1]}.jsonl"
    with open(a_c1, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "user", "cwd": str(A.repo), "sessionId": C[1], "isSidechain": False,
                             "timestamp": iso(t_new), "message": {"role": "user", "content": "one more thing"}}) + "\n")
        fh.write(json.dumps({"type": "custom-title", "customTitle": "Auth login fix v2", "sessionId": C[1]}) + "\n")
    set_mtime(a_c1, t_new + 10)
    for f in A.org_dir().glob("local_*.json"):
        o = json.loads(f.read_text(encoding="utf-8"))
        if o["cliSessionId"] == C[1]:
            o.update(title="Auth login fix v2", lastActivityAt=int(t_new * 1000), lastFocusedAt=int(t_new * 1000))
            f.write_text(json.dumps(o, separators=(",", ":")), encoding="utf-8")
    b_c3 = b_sub / f"{C[3]}.jsonl"
    t_b3 = ep("2025-07-01T10:00:00Z")
    if b_c3.exists():
        with open(b_c3, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"type": "user", "cwd": str(B.repo / "subproj"), "sessionId": C[3], "isSidechain": False,
                                 "timestamp": iso(t_b3), "message": {"role": "user", "content": "continued on B"}}) + "\n")
        set_mtime(b_c3, t_b3 + 5)
    b_c3_bytes = b_c3.read_bytes() if b_c3.exists() else b""
    bundle2 = zdir / "bundle2.zip"
    rc, out = A.run("pack", "--out", bundle2)
    rc2, out2 = B.run("unpack", "--zip", bundle2, "--yes")
    check("second sync exits 0 and really ran", rc == 0 and rc2 == 0 and "restored" in out2, out2[-800:])
    reg = B.registry_entries()
    e1 = (reg.get(C[1]) or [(None, {})])[0][1]
    check("re-sync moves lastActivityAt forward and refreshes an auto title",
          e1.get("lastActivityAt") == int(t_new * 1000) and e1.get("title") == "Auth login fix v2" and len(reg.get(C[1])) == 1,
          repr((e1.get("lastActivityAt"), e1.get("title"))))
    check("conversation continued locally is not clobbered by an older copy", b_c3.exists() and b_c3.read_bytes() == b_c3_bytes)

    # ---------------- renames without a new message (fix 7), focus time (D8) ----------------
    t_ren = time.time()
    for f in A.org_dir().glob("local_*.json"):                     # renamed in A's app: record only
        o = json.loads(f.read_text(encoding="utf-8"))
        if o["cliSessionId"] == C[1]:
            o.update(title="Renamed on A only", titleSource="user", lastFocusedAt=int((t_new + 3600) * 1000))
            f.write_text(json.dumps(o, separators=(",", ":")), encoding="utf-8")
            set_mtime(f, t_ren + 120)
    a_c4 = A.project_dir(A.repo) / f"{C[4]}.jsonl"                   # renamed from the CLI: a custom-title line
    with open(a_c4, "a", encoding="utf-8") as fh:
        fh.write(json.dumps({"type": "custom-title", "customTitle": "CLI rename of c4", "sessionId": C[4]}) + "\n")
    for f in B.org_dir().glob("local_*.json"):                     # renamed on B, later than A's record
        o = json.loads(f.read_text(encoding="utf-8"))
        if o.get("cliSessionId") == C[2]:
            o.update(title="B's name for c2", titleSource="user")
            f.write_text(json.dumps(o, separators=(",", ":"), ensure_ascii=False), encoding="utf-8")
            set_mtime(f, t_ren + 600)
    bundle3 = zdir / "bundle3.zip"
    rc, out = A.run("pack", "--out", bundle3)
    rc2, out2 = B.run("unpack", "--zip", bundle3, "--yes")
    reg = B.registry_entries()
    r1, r2, r4 = ((reg.get(C[n]) or [(None, {})])[0][1] for n in (1, 2, 4))
    check("[fix7] a rename in the app with no new message reaches the other machine",
          rc == 0 and rc2 == 0 and r1.get("title") == "Renamed on A only" and r1.get("titleSource") == "user",
          repr((r1.get("title"), r1.get("titleSource"))) + out2[-400:])
    check("[fix7] a CLI rename (custom-title line, no new message) reaches the other machine",
          r4.get("title") == "CLI rename of c4", repr(r4.get("title")))
    check("[fix7] a later local rename is kept against an older source record", r2.get("title") == "B's name for c2",
          repr(r2.get("title")))
    check("[D8] the source's later focus time is carried, so the sidebar order matches the source",
          r1.get("lastFocusedAt") == int((t_new + 3600) * 1000), repr(r1.get("lastFocusedAt")))
    check("bypassPermissions is downgraded like the app does", e[2] and e[2].get("permissionMode") == "acceptEdits",
          repr(e[2] and e[2].get("permissionMode")))
    rc, out = B.run("unpack", "--zip", bundle, "--yes", "--force", engine=b_engine)
    check("--force still never replaces the running claude-sync with an older one",
          rc == 0 and b_engine.read_bytes() == b_engine_bytes, out[-600:])

    # ---------------- machine D restores an OLD-format bundle (claude-sync <= 2.x: no meta/) ----------------
    old = zdir / "old-format.zip"
    with zipfile.ZipFile(old, "w", zipfile.ZIP_DEFLATED) as zf:
        for p in A.claude.rglob("*"):
            if p.is_file() and "projects" in p.parts and p.suffix in (".jsonl", ".md", ".json"):
                zf.write(p, "home/" + p.relative_to(A.home).as_posix())
        zf.writestr("manifest.json", json.dumps({"tool": "claude-sync", "format": 1, "created_at": "20250101T000000Z",
                    "source": {"host": "old", "user": "alice", "os": platform.system(), "home": str(A.home)},
                    "workstreams": [], "counts": {}, "includes_sessions": True}))
    D = Machine(S / "D", "dave", ("Desktop", "GithubRepos"))
    (D.repo / "subproj").mkdir(parents=True, exist_ok=True)
    D.write_conv("d0d00000-0000-4000-8000-0000000000d1", D.repo, *BOB_NATIVE_T, "dave's chat", custom_title="Dave's chat")
    D.write_reg("d0d00000-0000-4000-8000-0000000000d1", D.repo, "Dave's chat", "auto", *BOB_NATIVE_T)
    rc, out = D.run("unpack", "--zip", old, "--yes")
    dreg = D.registry_entries()
    d1 = (dreg.get(C[1]) or [(None, {})])[0][1]
    d_c1 = D.claude / "projects" / slugify(D.repo) / f"{C[1]}.jsonl"
    check("old-format bundle: title read from the conversation", rc == 0 and d1.get("title") == "Auth login fix v2",
          repr(d1.get("title")) + out[-400:])
    # ---------------- machine E: records written by claude-sync <= 2.x get repaired by `register` ----------------
    E = Machine(S / "E", "erin", ("Desktop", "GithubRepos"))
    E.write_conv(C[1], E.repo, *T[1], "hello claude, please fix the login bug in the auth module now.",
                 ai_title="Fix auth login bug", custom_title="Auth login fix", model="claude-transcript-model-1")
    E.write_reg(C[1], E.repo, "hello claude, please fix the login bug in the auth module no", "auto", T[1][0], T[1][1],
                model="claude-opus-4-8", local_id="local_1e9a0000-3333-4333-8333-333333333333", extra={"completedTurns": 0})
    e_before = snapshot(E.registry_base)
    rc, out = E.run("register", "--dry-run")
    check("register --dry-run previews the repair and changes nothing",
          rc == 0 and "refresh 1" in out and diff_snap(e_before, snapshot(E.registry_base)) == [], out[-400:])
    rc, out = E.run("register")
    er = E.registry_entries().get(C[1]) or []
    check("register repairs a legacy first-prompt title and fixed model id in place",
          rc == 0 and len(er) == 1 and er[0][1].get("title") == "Auth login fix"
          and er[0][1].get("model") == "claude-transcript-model-1", repr([o for _, o in er])[:300])
    check("old-format bundle: times from the conversation, file mtime from the zip entry (not now)",
          d1.get("lastActivityAt") == int(t_new * 1000) and d_c1.exists()
          and abs(d_c1.stat().st_mtime - (t_new + 10)) < 2.1, repr((d1.get("lastActivityAt"), d_c1.exists() and d_c1.stat().st_mtime)))

    # ---------------- machine C: CLI-only, other localized Desktop, older claude-sync ----------------
    Cm = build_C(S)
    rc, out = Cm.run("unpack", "--zip", bundle, "--yes")
    check("unpack on a CLI-only machine exits 0", rc == 0, out[-800:])
    c_proj = Cm.claude / "projects" / slugify(Cm.repo)
    c1c = (c_proj / f"{C[1]}.jsonl")
    check("remap finds a OneDrive-redirected Desktop under any localized name",
          c1c.exists() and json_escaped(Cm.repo) in c1c.read_text(encoding="utf-8"), out[-800:])
    check("older installed claude-sync upgraded from a newer bundle version",
          (Cm.claude / "skills" / "claude-sync" / "sync_claude.py").read_text(encoding="utf-8") == engine_stub("1.0.0"))
    check("no desktop registry invented on a CLI-only machine", not Cm.registry_base.exists())
    check("restored mtimes on CLI-only machine too (resume picker order)",
          c1c.exists() and abs(c1c.stat().st_mtime - a_mtimes[C[1]]) < 2.1)

# =========================================================================================================
# 3.1.0: one independent section per defect found by the independent verification of 3.0.0
# =========================================================================================================
SECTIONS = []
def section(name):
    def deco(fn):
        SECTIONS.append((name, fn)); return fn
    return deco

def cid(tag, n=1):
    return f"{(tag * 8)[:8]}-0000-4000-8000-{n:012d}"

def rec_of(m, cli):
    lst = m.registry_entries().get(cli) or []
    return (lst[0] if len(lst) == 1 else (None, {}))

def dump_lines(lines):
    return "".join(json.dumps(l) + "\n" for l in lines).encode("utf-8")

def big_conv_lines(cwd, cli, big, t0, t1):
    base = {"isSidechain": False, "userType": "external", "cwd": str(cwd), "sessionId": cli, "version": "2.1.0",
            "entrypoint": "claude-desktop"}
    return [   # a pasted document first: the head of the file is one huge line
        {"type": "queue-operation", "operation": "enqueue", "timestamp": iso(t0), "sessionId": cli, "content": "summarise: " + big},
        dict(base, type="user", uuid="u1", parentUuid=None, timestamp=iso(t0),
             message={"role": "user", "content": "summarise the pasted document"}),
        dict(base, type="assistant", uuid="a1", parentUuid="u1", timestamp=iso(t0 + 60),
             message={"model": "m-1", "role": "assistant", "content": [{"type": "text", "text": "Summary."}]}),
        dict(base, type="user", uuid="u2", parentUuid="a1", timestamp=iso(t1), message={"role": "user", "content": "one more"}),
        dict(base, type="assistant", uuid="a2", parentUuid="u2", timestamp=iso(t1 + 30),
             message={"model": "m-1", "role": "assistant", "content": [{"type": "text", "text": "Done."}]}),
    ]

@section("k")
def sec_interrupted_unpack(S):
    """Fix 1: an unpack killed mid-write leaves every file whole, and a plain re-run completes the restore."""
    # The machine restores its own newer bundle over an older local copy: no path remap, so the conversation is
    # copied in chunks (the case the verifier killed at 2 MB; one big write() call cannot be cut by a kill).
    L = Machine(S / "L", "lee", ("Desktop", "GithubRepos"))
    cli, t0, t1 = cid("c1"), ep("2025-08-01T10:00:00Z"), ep("2025-08-02T10:00:00Z")
    big = base64.b64encode(os.urandom(48 * 1024 * 1024)).decode("ascii")
    target = L.project_dir(L.repo) / f"{cli}.jsonl"
    full = dump_lines(big_conv_lines(L.repo, cli, big, t0, t1))               # what a restore must produce
    old = dump_lines(big_conv_lines(L.repo, cli, big, t0, t1)[:3])            # the older local copy
    target.write_bytes(full); set_mtime(target, t1 + 60)
    bundle = S / "k.zip"
    rc, out = L.run("pack", "--out", bundle)
    folder = target.parent

    def others():
        try: return [f.name for f in os.scandir(folder) if f.is_file() and f.name != target.name]
        except OSError: return []
    caught, after = False, None
    for attempt in range(4):
        for n in others(): os.remove(folder / n)
        target.write_bytes(old); set_mtime(target, t0 + 100)
        p = L.popen("unpack", "--zip", bundle, "--yes"); PROCS.append(p)
        t_end = time.time() + 300
        while time.time() < t_end and p.poll() is None:
            try: sz = os.stat(target).st_size
            except OSError: sz = -1
            if sz not in (len(old), len(full)) or others():            # the engine is writing this conversation now
                p.kill(); p.wait(); caught = True; break
        if caught: break
        p.wait()
    after = target.read_bytes() if target.exists() else b""
    check("[fix1] an unpack killed while writing leaves the old copy or the complete new one, never a half file",
          rc == 0 and caught and after in (old, full),
          f"pack rc {rc}, caught mid-write: {caught}, size after kill {len(after)} (old {len(old)}, new {len(full)})")
    rc, out = L.run("unpack", "--zip", bundle, "--yes")
    check("[fix1] re-running unpack after the kill completes the restore without --force",
          rc == 0 and target.read_bytes() == full, f"rc {rc} size {target.stat().st_size} " + out[-500:])
    check("[fix1] the re-run removes the killed run's temporary file", not others(), repr(others()))
    target.write_bytes(full[:2 * 1024 * 1024])        # a leftover of 3.0.0's in-place write: no complete line, fresh mtime
    rc, out = L.run("unpack", "--zip", bundle, "--yes")
    check("[fix1] a truncated leftover with a fresh mtime is not treated as a newer local file",
          rc == 0 and target.read_bytes() == full, f"size {target.stat().st_size} " + out[-500:])

@section("w")
def sec_workstreams_collision(S):
    """Fix 2: two source workstreams folders that land on one target folder resolve per file, newer wins,
    whatever the zip order, and a second unpack flips nothing."""
    W = Machine(S / "W", "wendy", ("Desktop", "GithubRepos"), onedrive="OneDrive")
    now = time.time()
    W.write_conv(cid("d1"), W.repo, ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"), "workstream owner chat",
                 custom_title="WS chat")
    d1 = W.repo / "workstreams"; d2 = W.onedrive / "Skrivebord" / "GithubRepos" / "workstreams"
    for d in (d1, d2): d.mkdir(parents=True, exist_ok=True)
    files = {(d1, "README.md"): ("DESKTOP-OLDER", now - 5 * DAY), (d2, "README.md"): ("OD-NEWER", now - 1 * DAY),
             (d1, "notes.md"): ("DESKTOP-NEWER", now - 1 * DAY), (d2, "notes.md"): ("OD-OLDER", now - 4 * DAY),
             (d1, "only-desktop.md"): ("D", now - 2 * DAY), (d2, "only-od.md"): ("O", now - 2 * DAY)}
    for (d, n), (txt, t) in files.items():
        (d / n).write_text(txt, encoding="utf-8"); set_mtime(d / n, t)
    bundle = S / "w.zip"
    rc, out = W.run("pack", "--out", bundle)
    rev = S / "w-rev.zip"
    with zipfile.ZipFile(bundle) as zi, zipfile.ZipFile(rev, "w", zipfile.ZIP_DEFLATED) as zo:
        for info in reversed(zi.infolist()): zo.writestr(info, zi.read(info.filename))
    want = {"README.md": "OD-NEWER", "notes.md": "DESKTOP-NEWER", "only-desktop.md": "D", "only-od.md": "O"}
    for tag, bz in (("X1", bundle), ("X2", rev)):
        X = Machine(S / tag, "xena", ("OneDrive", "Skrivebord", "GithubRepos"), onedrive="OneDrive")
        rc1, out1 = X.run("unpack", "--zip", bz, "--yes")
        ws = X.repo / "workstreams"
        got = {n: (ws / n).read_text(encoding="utf-8") if (ws / n).exists() else None for n in want}
        order = "zip order as packed" if tag == "X1" else "zip order reversed"
        check(f"[fix2] two source workstreams folders on one target: newer file wins per file ({order})",
              rc == 0 and rc1 == 0 and got == want, repr(got) + out1[-300:])
        before = snapshot(ws)
        rc2, out2 = X.run("unpack", "--zip", bz, "--yes")
        check(f"[fix2] a second unpack flips nothing ({order})", rc2 == 0 and diff_snap(before, snapshot(ws)) == [],
              repr(diff_snap(before, snapshot(ws))) + out2[-300:])

def fake_app(home, desktop=True):
    """A harmless long-running process laid out like the Claude desktop app (its folder holds resources/app.asar)
    or like the Claude Code CLI (no app.asar next to it). Started inside the sandbox home."""
    if os.name == "nt":
        d = home / "AppData" / "Local" / ("AnthropicClaude/app-9.9.9" if desktop else "cli-bin")
        exe = d / "claude.exe"
        src = Path(os.environ.get("SYSTEMROOT") or os.environ.get("WINDIR") or r"C:\Windows") / "System32" / "PING.EXE"
        args = ["-n", "600", "127.0.0.1"]
        res = d / "resources"
    else:
        if sys.platform == "darwin" and desktop:
            d = home / "Applications" / "Claude.app" / "Contents" / "MacOS"; exe = d / "Claude"; res = d.parent / "Resources"
        else:
            d = home / ("opt/Claude" if desktop else ".local/bin"); exe = d / ("claude-desktop" if desktop else "claude")
            res = d / "resources"
        src = Path(shutil.which("sleep") or "/bin/sleep"); args = ["600"]
    d.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, exe)
    if desktop:
        res.mkdir(parents=True, exist_ok=True); (res / "app.asar").write_bytes(b"not a real asar")
    p = subprocess.Popen([str(exe), *args], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         env={k: v for k, v in os.environ.items() if k.upper() in KEEP_ENV}, cwd=str(home))
    PROCS.append(p)
    time.sleep(0.5)
    return p

@section("a")
def sec_running_app(S):
    """Fix 3: unpack and register refuse while the desktop app runs (it would rewrite records from memory)."""
    Ps = Machine(S / "Ps", "pat", ("Desktop", "GithubRepos"))
    Pd = Machine(S / "Pd", "pam", ("Desktop", "GithubRepos"))
    cli = cid("e1")
    Ps.write_conv(cli, Ps.repo, ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"), "app check chat", custom_title="App check")
    Pd.write_conv(cid("e2"), Pd.repo, ep("2025-08-02T10:00:00Z"), ep("2025-08-02T11:00:00Z"), "pam's chat", custom_title="Pam")
    Pd.write_reg(cid("e2"), Pd.repo, "Pam", "auto", ep("2025-08-02T10:00:00Z"), ep("2025-08-02T11:00:00Z"))
    bundle = S / "p.zip"
    rc, out = Ps.run("pack", "--out", bundle)
    app = fake_app(Pd.home)
    alive = app.poll() is None
    before = snapshot(Pd.home)
    rc, out = Pd.run("unpack", "--zip", bundle, "--yes")
    check("[fix3] unpack refuses while the desktop app runs: says quit (tray too), run from a terminal; nothing changed",
          alive and rc != 0 and all(re.search(w, out, re.I) for w in ("quit", "tray", "terminal"))
          and diff_snap(before, snapshot(Pd.home)) == [], out[-600:])
    rc, out = Pd.run("register")
    check("[fix3] register refuses while the desktop app runs; nothing changed",
          rc != 0 and re.search("quit", out, re.I) and diff_snap(before, snapshot(Pd.home)) == [], out[-400:])
    rc, out = Pd.run("unpack", "--zip", bundle, "--dry-run")
    check("[fix3] a dry run still works while the app runs and warns about it",
          rc == 0 and re.search(r"running", out, re.I) and diff_snap(before, snapshot(Pd.home)) == [], out[-400:])
    rc, out = Pd.run("unpack", "--zip", bundle, "--yes", "--app-running-ok")
    check("[fix3] --app-running-ok proceeds", rc == 0 and rec_of(Pd, cli)[0] is not None, out[-400:])
    app.kill(); app.wait()
    cli_proc = fake_app(Pd.home, desktop=False)
    rc, out = Pd.run("register")
    check("[fix3] a running Claude Code CLI (not the desktop app) does not block", cli_proc.poll() is None and rc == 0, out[-400:])
    cli_proc.kill(); cli_proc.wait()

@section("z")
def sec_zip_slip(S):
    """Fix 4: members whose target escapes its destination are refused before anything is written."""
    Zs = Machine(S / "Zs", "zed", ("Desktop", "GithubRepos"))
    Zs.write_conv(cid("f1"), Zs.repo, ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"), "zip base chat", custom_title="Base")
    good = S / "zgood.zip"
    Zs.run("pack", "--out", good)
    Zd = Machine(S / "Zd", "zack", ("Desktop", "GithubRepos"))
    evil = ["home/.claude/../escaped-1.txt", "home/.claude/projects/../../escaped-2.txt", "ws/../escaped-3.txt",
            "home/.claude/C:/escaped-4.txt", "home/.claude/skills/x/..\\..\\..\\escaped-5.txt", "/escaped-6.txt",
            "home/.claude/\\\\evil-host.invalid\\share\\escaped-7.txt", "home/.claude/skills/.. /escaped-8.txt"]
    for i, name in enumerate(evil, 1):
        ez = S / f"evil{i}.zip"
        shutil.copy2(good, ez)
        with zipfile.ZipFile(ez, "a") as z:
            zi = zipfile.ZipInfo("placeholder"); zi.filename = name; zi.orig_filename = name
            z.writestr(zi, b"pwned")
        Zd.env()                                   # (creates the machine's tmp folder before the snapshot)
        before = snapshot(Zd.root)
        rc, out = Zd.run("unpack", "--zip", ez, "--yes")
        escaped = [str(p) for p in list(Zd.root.rglob("escaped-*")) + list(S.rglob("escaped-*"))]
        check(f"[fix4] zip-slip member {name!r} is refused with a clear message and nothing is written",
              rc != 0 and re.search(r"unsafe", out, re.I) and "Traceback" not in out
              and diff_snap(before, snapshot(Zd.root)) == [] and not escaped,
              f"rc {rc} escaped {escaped} changed {diff_snap(before, snapshot(Zd.root))[:3]} " + out[-300:])

@section("s")
def sec_secrets(S):
    """Fix 5: secret-looking files are never packed (nor restored), and pack says what it skipped."""
    Q = Machine(S / "Q", "quinn", ("Desktop", "GithubRepos"))
    Q.write_conv(cid("a2"), Q.repo, ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"), "secrets chat", custom_title="S")
    ws = Q.repo / "workstreams" / "feat-s"; ws.mkdir(parents=True, exist_ok=True)
    secret_files = {ws / ".env": "API_KEY=sekrit-env", ws / ".env.local": "X=sekrit-envlocal", ws / "server.pem": "sekrit-pem",
                    ws / "tls.key": "sekrit-key", ws / "census" / "secrets.csv": "sekrit-csv", ws / "aws-credentials.txt": "sekrit-cred",
                    ws / "id_rsa": "sekrit-rsa", ws / "cert.pfx": "sekrit-pfx", ws / "auth.json": '{"t": "sekrit-auth"}',
                    ws / ".ssh" / "config": "sekrit-ssh", Q.claude / "skills" / "tool" / ".env": "sekrit-skill",
                    Q.project_dir(Q.repo) / cid("a2") / "tool-results" / "client_secret.json": "sekrit-tool"}
    for p, txt in secret_files.items():
        p.parent.mkdir(parents=True, exist_ok=True); p.write_text(txt, encoding="utf-8")
    (ws / ".env.example").write_text("API_KEY=<fill me in>", encoding="utf-8")
    (ws / "notes.md").write_text("plain notes", encoding="utf-8")
    (Q.claude / "skills" / "tool" / "SKILL.md").write_text("tool skill", encoding="utf-8")
    bundle = S / "s.zip"
    rc, out = Q.run("pack", "--out", bundle)
    names = zipfile.ZipFile(bundle).namelist() if bundle.exists() else []
    blob = b"".join(zipfile.ZipFile(bundle).read(n) for n in names) if names else b""
    leaked = [n for n in names if n.split("/")[-1] in {p.name for p in secret_files} or "/.ssh/" in n]
    check("[fix5] no secret-looking file is packed (workstreams, skills, conversation side folders)",
          rc == 0 and names and not leaked and b"sekrit" not in blob, repr(leaked))
    check("[fix5] templates and ordinary files are still packed",
          any(n.endswith("feat-s/.env.example") for n in names) and any(n.endswith("feat-s/notes.md") for n in names)
          and any(n.endswith("skills/tool/SKILL.md") for n in names))
    check("[fix5] pack says which secret-looking files it skipped",
          re.search(r"skip\w*[^\n]*secret", out, re.I) is not None and all(n in out for n in ("secrets.csv", ".env", "id_rsa", "server.pem")),
          out[-900:])
    # an older bundle that still carries secrets: unpack must not restore them
    old = S / "s-old.zip"
    shutil.copy2(bundle, old)
    key = next((n.split("/")[1] for n in names if n.startswith("ws/")), "GithubRepos__workstreams")
    with zipfile.ZipFile(old, "a") as z:
        z.writestr(f"ws/{key}/feat-s/leaked-secrets.csv", "sekrit-old-bundle")
        z.writestr("home/.claude/skills/tool/.env", "sekrit-old-skill")
    Qd = Machine(S / "Qd", "quentin", ("Desktop", "GithubRepos"))
    rc, out = Qd.run("unpack", "--zip", old, "--yes")
    found = [str(p) for p in Qd.home.rglob("*") if p.is_file() and p.name in ("leaked-secrets.csv", ".env")]
    check("[fix5] unpack never restores secret-looking files from an older bundle, and says so",
          rc == 0 and not found and re.search(r"secret", out, re.I) is not None, repr(found) + out[-400:])

@section("b")
def sec_backups(S):
    """Fix 6: the backup holds only what the unpack overwrites (and app records), restores it, and only the last N
    backups are kept."""
    Rs = Machine(S / "Rs", "rita", ("Desktop", "GithubRepos"))
    cli, t0, t1 = cid("b1"), ep("2025-08-01T10:00:00Z"), ep("2025-08-03T11:00:00Z")
    now = time.time()
    Rs.write_conv(cli, Rs.repo, t0, t1, "backup test chat", custom_title="Backup chat")
    Rs.write_reg(cli, Rs.repo, "Backup chat", "auto", t0, t1)
    (Rs.claude / "CLAUDE.md").write_text("# rita global\n", encoding="utf-8"); set_mtime(Rs.claude / "CLAUDE.md", now - 3600)
    bundle = S / "r.zip"
    Rs.run("pack", "--out", bundle)
    Rd = Machine(S / "Rd", "rick", ("Desktop", "GithubRepos"))
    conv = Rd.write_conv(cli, Rd.repo, t0, t0 + 3600, "backup test chat")               # an older copy
    rec = Rd.write_reg(cli, Rd.repo, "backup test chat", "auto", t0, t0 + 3600, model="claude-opus-4-8",
                       local_id="local_0d1d0000-7777-4777-8777-777777777777", extra={"completedTurns": 0})
    md = Rd.claude / "CLAUDE.md"; md.write_text("# rick local v0\n", encoding="utf-8"); set_mtime(md, now - 10 * DAY)
    bdir = Rd.claude / "backups"; (bdir / "claude-sync-skill-2.x-keep").mkdir(parents=True)
    (bdir / "claude-sync-skill-2.x-keep" / "SKILL.md").write_text("keep me", encoding="utf-8")
    (bdir / "notes.txt").write_text("keep me too", encoding="utf-8")
    snap0 = {p: (p.read_bytes(), p.stat().st_mtime) for p in (conv, rec, md)}
    rc, out = Rd.run("unpack", "--zip", bundle, "--yes")
    changed = all(p.read_bytes() != snap0[p][0] for p in (conv, rec, md))
    bks = sorted(bdir.glob("pre-unpack-*.zip"), key=lambda p: p.stat().st_mtime)
    rc2, out2 = Rd.run("unpack", "--zip", bks[-1], "--dry-run") if bks else (None, "")
    rc3, out3 = Rd.run("unpack", "--zip", bks[-1], "--yes") if bks else (None, "")
    back = all(p.read_bytes() == snap0[p][0] and abs(p.stat().st_mtime - snap0[p][1]) < 2.1 for p in (conv, rec, md))
    check("[fix6] unpacking the backup puts back every file the unpack overwrote and the app record (content and time)",
          rc == 0 and changed and rc2 == 0 and rc3 == 0 and back, f"changed {changed} rc {rc2},{rc3} " + out3[-500:])
    for i in range(1, 5):
        md.write_text(f"# rick local v{i}\n", encoding="utf-8"); set_mtime(md, now - 10 * DAY)
        rc, out = Rd.run("unpack", "--zip", bundle, "--yes")
    bks = sorted(bdir.glob("pre-unpack-*.zip"), key=lambda p: p.stat().st_mtime)
    newest_has_v4 = bool(bks) and any(b"# rick local v4" in zipfile.ZipFile(bks[-1]).read(n) for n in zipfile.ZipFile(bks[-1]).namelist())
    keep_ok = (bdir / "claude-sync-skill-2.x-keep" / "SKILL.md").exists() and (bdir / "notes.txt").exists()
    check("[fix6] only the last 3 backups are kept by default, and other files in the backups folder are untouched",
          len(bks) == 3 and newest_has_v4 and keep_ok, f"{len(bks)} backups, newest has v4: {newest_has_v4}, others kept: {keep_ok}")
    md.write_text("# rick local v5\n", encoding="utf-8"); set_mtime(md, now - 10 * DAY)
    rc, out = Rd.run("unpack", "--zip", bundle, "--yes", "--keep-backups", "1")
    bks = sorted(bdir.glob("pre-unpack-*.zip"))
    check("[fix6] --keep-backups 1 keeps only the newest backup",
          rc == 0 and len(bks) == 1 and any(b"# rick local v5" in zipfile.ZipFile(bks[0]).read(n) for n in zipfile.ZipFile(bks[0]).namelist()),
          f"{len(bks)} backups " + out[-300:])

def mem_index(entries):
    return "# Memory Index\n\n" + "".join(f"- [{t}]({f}) — {d}\n" for t, f, d in entries)

def mem_refs(text):
    return re.findall(r"^- \[[^\]]*\]\(([^)]+)\)\s*—\s*(.*)$", text, re.M)

@section("m")
def sec_memory_merge(S):
    """Fix 8: MEMORY.md merges by line against a base, so pruned lines stay pruned both ways, machine-local lines
    survive, additions arrive and a conflicting edit resolves to the newer side."""
    Ma = Machine(S / "Ma", "mia", ("Desktop", "GithubRepos"))
    Mb = Machine(S / "Mb", "max", ("Desktop", "GithubRepos"))
    Ma.write_conv(cid("a3"), Ma.repo, ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"), "memory chat", custom_title="M")
    ma = Ma.project_dir(Ma.repo) / "memory"; mb = Mb.project_dir(Mb.repo) / "memory"
    for d in (ma, mb): d.mkdir(parents=True, exist_ok=True)
    now = time.time()
    def put(d, entries, t):
        (d / "MEMORY.md").write_text(mem_index(entries), encoding="utf-8"); set_mtime(d / "MEMORY.md", t)
    def refs(d): return dict(mem_refs((d / "MEMORY.md").read_text(encoding="utf-8")))
    def sync(src, dst, name):
        z = S / f"{name}.zip"
        rc1, o1 = src.run("pack", "--out", z)
        rc2, o2 = dst.run("unpack", "--zip", z, "--yes")
        return rc1 == 0 and rc2 == 0, z, o2
    A_, B_, C_, D_, G_ = ("A", "a.md", "alpha"), ("B", "b.md", "beta"), ("C", "c.md", "gamma"), ("D", "d.md", "delta"), ("G", "g.md", "local on max")
    put(ma, [A_, B_, C_], now - 5 * DAY); put(mb, [A_, G_], now - 6 * DAY)
    ok1, _, o = sync(Ma, Mb, "m1")
    r = refs(mb)
    check("[fix8] first sync: both machines' lines kept", ok1 and set(r) == {"a.md", "b.md", "c.md", "g.md"}, repr(r) + o[-300:])
    put(ma, [A_, C_, D_], now - 4 * DAY)                                        # mia prunes b, adds d
    put(mb, [x for x in [A_, B_, G_]], now - 4.5 * DAY)                           # max prunes c
    ok2, _, o = sync(Ma, Mb, "m2")
    r = refs(mb)
    check("[fix8] a line pruned on the source stays pruned", ok2 and "b.md" not in r, repr(r))
    check("[fix8] a line pruned on the target stays pruned", "c.md" not in r, repr(r))
    check("[fix8] additions arrive and machine-local lines are kept", "d.md" in r and "g.md" in r, repr(r))
    put(ma, [("A", "a.md", "alpha edited on mia"), C_, D_], now - 3 * DAY)          # conflict, max newer
    put(mb, [("A", "a.md", "alpha edited on max"), G_, D_], now - 2 * DAY)
    ok3, _, o = sync(Ma, Mb, "m3")
    t = (mb / "MEMORY.md").read_text(encoding="utf-8")
    check("[fix8] conflicting edits of one line: the newer side wins, one line only (target newer)",
          ok3 and t.count("(a.md)") == 1 and "alpha edited on max" in t, t)
    put(ma, [("A", "a.md", "alpha edited on mia"), C_, ("D", "d.md", "delta edited on mia")], now - 1 * DAY)   # mia newer
    t_mb = (mb / "MEMORY.md").read_text(encoding="utf-8").replace("— delta", "— delta edited on max")
    (mb / "MEMORY.md").write_text(t_mb, encoding="utf-8"); set_mtime(mb / "MEMORY.md", now - 1.5 * DAY)
    ok4, _, o = sync(Ma, Mb, "m4")
    t = (mb / "MEMORY.md").read_text(encoding="utf-8")
    check("[fix8] conflicting edits of one line: the newer side wins, one line only (source newer)",
          ok4 and t.count("(d.md)") == 1 and "delta edited on mia" in t and "alpha edited on max" in t, t)
    ok5, z5, o = sync(Mb, Ma, "m5")                                                  # the way back
    r = refs(ma)
    check("[fix8] the way back: pruned lines stay pruned on both, local lines arrive, one line per entry",
          ok5 and "b.md" not in r and "c.md" not in r and "g.md" in r and r.get("a.md") == "alpha edited on max"
          and r.get("d.md") == "delta edited on mia", repr(r) + o[-300:])
    before = snapshot(ma)
    rc, o = Ma.run("unpack", "--zip", z5, "--yes")
    check("[fix8] merging the same bundle again changes nothing", rc == 0 and diff_snap(before, snapshot(ma)) == [],
          repr(diff_snap(before, snapshot(ma))))

@section("c")
def sec_corrupt_zip(S):
    """Fix 9: a half-synced or damaged zip gives a clear message, a non-zero exit, no traceback, and changes nothing."""
    Ys = Machine(S / "Ys", "yara", ("Desktop", "GithubRepos"))
    Ys.write_conv(cid("a4"), Ys.repo, ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"), "corrupt zip chat", custom_title="Y")
    ws = Ys.repo / "workstreams" / "feat-y"; ws.mkdir(parents=True, exist_ok=True)
    (ws / "log.md").write_text("workstream log line\n" * 400, encoding="utf-8")
    good = S / "y.zip"
    Ys.run("pack", "--out", good)
    Yd = Machine(S / "Yd", "yuri", ("Desktop", "GithubRepos"))
    half = S / "y-half.zip"
    data = good.read_bytes(); half.write_bytes(data[:len(data) // 2])
    for mode in ("--dry-run", "--yes"):
        before = snapshot(Yd.home)
        rc, out = Yd.run("unpack", "--zip", half, mode)
        check(f"[fix9] half-synced zip ({mode}): clear message, non-zero exit, no traceback, nothing changed",
              rc != 0 and "Traceback" not in out and re.search(r"incomplete|damaged", out, re.I) is not None
              and diff_snap(before, snapshot(Yd.home)) == [], f"rc {rc} " + out[-500:])
    bad = S / "y-bad.zip"
    raw = bytearray(data)
    with zipfile.ZipFile(good) as z:
        info = next(i for i in z.infolist() if i.filename.endswith("feat-y/log.md"))
    n, m = struct.unpack("<HH", raw[info.header_offset + 26:info.header_offset + 30])
    start = info.header_offset + 30 + n + m
    for i in range(start + 2, start + info.compress_size - 2): raw[i] ^= 0x5A
    bad.write_bytes(bytes(raw))
    before = snapshot(Yd.home)
    rc, out = Yd.run("unpack", "--zip", bad, "--yes")
    check("[fix9] a zip with a damaged member: clear message, non-zero exit, no traceback, nothing changed",
          rc != 0 and "Traceback" not in out and re.search(r"incomplete|damaged", out, re.I) is not None
          and diff_snap(before, snapshot(Yd.home)) == [], f"rc {rc} " + out[-500:])

@section("e")
def sec_legacy_heuristic(S):
    """Fix 10: a native record whose title is a short first prompt is not taken for a claude-sync 2.x record unless
    the conversation has a custom or AI title (the one the app would show) that differs."""
    E2 = Machine(S / "E2", "eve", ("Desktop", "GithubRepos"))
    n1, n2 = cid("e3", 1), cid("e3", 2)
    t = (ep("2025-07-01T10:00:00Z"), ep("2025-07-01T12:00:00Z"))
    E2.write_conv(n1, E2.repo, *t, "Fix the flaky login test", custom_title="Fix the flaky login test",
                  ai_title="Stabilise login test timing", model="claude-transcript-model-n1")
    E2.write_reg(n1, E2.repo, "Fix the flaky login test", "auto", *t, model="claude-model-x")
    E2.write_conv(n2, E2.repo, *t, "Update the changelog", ai_title="Changelog update for v2", model="claude-transcript-model-n2")
    E2.write_reg(n2, E2.repo, "Update the changelog", "auto", *t, model="claude-opus-4-8",
                 local_id="local_0d1d0000-8888-4888-8888-888888888888", extra={"completedTurns": 0})
    rc, out = E2.run("register")
    r1, r2 = rec_of(E2, n1)[1], rec_of(E2, n2)[1]
    check("[fix10] native record titled with a short first prompt (custom title agrees) is not retitled",
          rc == 0 and r1.get("title") == "Fix the flaky login test" and r1.get("model") == "claude-model-x",
          repr((r1.get("title"), r1.get("model"))))
    check("[fix10] a 2.x record with a short first prompt is still repaired when the AI title differs",
          r2.get("title") == "Changelog update for v2" and r2.get("model") == "claude-transcript-model-n2",
          repr((r2.get("title"), r2.get("model"))))

@section("n")
def sec_account_switch(S):
    """Fix 11: same PC, same OS user, the desktop app signed in to ANOTHER Claude account. register (and unpack) must
    write into the signed-in account (from the app's own config.json, or chosen with --account/--org), stop when that
    account has no folder yet, and never write into the old account by accident."""
    N = Machine(S / "N", "nora", ("Desktop", "GithubRepos"))
    t = (ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z"))
    c1, c2, c3, c4, c5 = (cid("f7", i) for i in range(1, 6))
    for c in (c1, c2, c5): N.write_conv(c, N.repo, *t, f"chat {c[-1]}", custom_title=f"Chat {c[-1]}")
    N.write_reg(c1, N.repo, "Chat 1", "auto", *t)                          # the old account knows chat 1
    N.tombstone(c5, t[1] + 60)                                              # ... and the user deleted chat 5 there
    old_org = N.org_dir()
    NEW_ACCT, NEW_ORG = "0acc0000-0000-4000-8000-00000000acc2", "00a90000-0000-4000-8000-0000000000b2"
    cfg = N.registry_base.parent / "config.json"
    cfg.write_text(json.dumps({"locale": "en-US", "lastKnownAccountUuid": NEW_ACCT}), encoding="utf-8")   # signed in anew
    bundle = S / "n.zip"
    N.run("pack", "--out", bundle)
    before = snapshot(N.home)
    rc, out = N.run("register")
    check("[fix11] signed in to a new account with no folder yet: register stops, says to open one conversation there"
          " first (or pass --account), and writes nothing", rc != 0 and re.search(r"open", out, re.I)
          and re.search(r"conversation", out, re.I) and "--account" in out and diff_snap(before, snapshot(N.home)) == [],
          out[-700:])
    rc, out = N.run("unpack", "--zip", bundle, "--yes")
    check("[fix11] unpack stops the same way before changing anything", rc != 0 and "--account" in out
          and diff_snap(before, snapshot(N.home)) == [], out[-500:])
    new_org = N.registry_base / NEW_ACCT / NEW_ORG                          # the user opens one conversation there
    new_org.mkdir(parents=True)
    N.write_conv(c3, N.repo, *t, "chat 3 in the new account", custom_title="Chat 3")
    N.write_reg(c3, N.repo, "Chat 3", "auto", *t, org=new_org)
    set_mtime(new_org / os.listdir(new_org)[0], time.time() - 3600)
    for f in old_org.glob("local_*.json"): set_mtime(f, time.time() - 2 * DAY)
    old_before = snapshot(old_org)
    # a stale marker (the config still names the old account) while the newest activity is in the new one: stop
    cfg.write_text(json.dumps({"locale": "en-US", "lastKnownAccountUuid": N.ACCT}), encoding="utf-8")
    before = snapshot(N.registry_base)
    rc, out = N.run("register")
    check("[fix11] the app's account marker disagrees with where the newest activity is: stop and ask for --account",
          rc != 0 and "--account" in out and NEW_ACCT in out and diff_snap(before, snapshot(N.registry_base)) == [],
          out[-600:])
    cfg.write_text(json.dumps({"locale": "en-US", "lastKnownAccountUuid": NEW_ACCT}), encoding="utf-8")
    rc, out = N.run("register")
    new_clis = {json.loads(f.read_text(encoding="utf-8")).get("cliSessionId") for f in new_org.glob("local_*.json")}
    check("[fix11] register writes into the signed-in account (detected from the app's config) and never the old one",
          rc == 0 and {c1, c2, c3} <= new_clis and diff_snap(old_before, snapshot(old_org)) == [],
          f"new account holds {sorted(x[-2:] for x in new_clis if x)}; old changed {diff_snap(old_before, snapshot(old_org))[:3]} " + out[-300:])
    check("[fix11] a conversation deleted in the old account is not listed again in the new one", c5 not in new_clis,
          repr(sorted(x[-2:] for x in new_clis if x)))
    cfg.unlink()                                                             # no marker: the choice is the user's
    N.write_conv(c4, N.repo, *t, "chat 4", custom_title="Chat 4")
    before = snapshot(N.registry_base)
    rc, out = N.run("register")
    check("[fix11] when the signed-in account cannot be told, register lists the account folders and asks for --account",
          rc != 0 and NEW_ACCT in out and N.ACCT in out and "--account" in out and diff_snap(before, snapshot(N.registry_base)) == [],
          out[-600:])
    rc, out = N.run("register", "--account", NEW_ACCT, "--org", NEW_ORG)
    new_clis = {json.loads(f.read_text(encoding="utf-8")).get("cliSessionId") for f in new_org.glob("local_*.json")}
    check("[fix11] --account/--org chooses the folder explicitly; the old account stays untouched",
          rc == 0 and c4 in new_clis and diff_snap(old_before, snapshot(old_org)) == [], out[-400:])

# =========================================================================================================
# 3.1.1: the three defects the independent verification of 3.1.0 found (verify-3.1.0.json D1, D2, D3)
# =========================================================================================================
def records_in(org):
    out = {}
    for f in Path(org).glob("local_*.json"):
        o = json.loads(f.read_text(encoding="utf-8"))
        out[o.get("cliSessionId")] = o
    return out

def fmt_ms(v):
    """How a dry run prints a time: local time to the minute."""
    return datetime.fromtimestamp(v / 1000).strftime("%Y-%m-%d %H:%M")

def listed_line(out, kind, title, cwd, last_ms):
    """The dry run's line for one conversation: its kind (add / retitle), title, project folder and last activity."""
    return next((l for l in out.splitlines() if re.search(rf"\b{kind}\b", l) and title in l and str(cwd) in l
                 and fmt_ms(last_ms) in l), None)

@section("r")
def sec_same_pc_times(S):
    """D1: the app signed in to a new account on the same PC. register takes each conversation's created, last
    activity and last focus times and its archived / pinned flags from the old account's own record when there is
    one, so the new account's list has the old one's order and flags; with no such record the conversation's own
    times are used (the other-machine case). A newer source record (unpack) still wins."""
    R = Machine(S / "R", "rosa", ("Desktop", "GithubRepos"))
    c = {i: cid("a7", i) for i in range(1, 7)}
    conv = {1: (ep("2025-03-01T10:00:00Z"), ep("2025-03-02T10:00:00Z")),
            2: (ep("2025-04-01T10:00:00Z"), ep("2025-04-03T10:00:00Z")),
            3: (ep("2025-05-01T10:00:00Z"), ep("2025-05-05T10:00:00Z")),
            4: (ep("2025-06-01T10:00:00Z"), ep("2025-06-02T10:00:00Z")),       # the old account never listed it
            5: (ep("2025-02-01T10:00:00Z"), ep("2025-07-01T10:00:00Z"))}       # listed there under a stale 2.x record
    p5 = "please go through the release checklist and tell me which steps are still missing for us"
    for i in (1, 2, 3, 4):
        R.write_conv(c[i], R.repo, *conv[i], f"chat number {i} about the list order", custom_title=f"Order chat {i}")
    R.write_conv(c[5], R.repo, *conv[5], p5, ai_title="Legacy chat repaired")
    old = R.org_dir()
    # the old account's records differ from the conversations on purpose: a later created time (a fork), a turn
    # stamped at its start, a recent focus that moved chat 1 to the top, archived / pinned flags
    rec = {1: (ep("2025-03-01T12:00:00Z"), ep("2025-03-02T09:00:00Z"), ep("2025-08-10T10:00:00Z"), False, True),
           2: (conv[2][0], conv[2][1] - 1800, None, True, None),
           3: (conv[3][0] + 60, conv[3][1] - 600, ep("2025-05-06T10:00:00Z"), False, False)}
    # N1 (verify-3.1.1): a name the user gave in the old account must arrive as the user's (titleSource user), or the
    # app may replace it with an AI title later: chat 2 renamed only in the app, chat 3 renamed to the same text
    # the conversation carries; chat 1 keeps an app-generated (auto) title
    names = {1: ("Order chat 1", "auto"), 2: ("Renamed only in the app", "user"), 3: ("Order chat 3", "user")}
    for i, (cr, la, fo, ar, stv) in rec.items():
        R.write_reg(c[i], R.repo, names[i][0], names[i][1], cr, la, focused=fo, archived=ar, starred=stv)
    R.write_reg(c[5], R.repo, p5[:60], "auto", conv[5][0], ep("2025-06-15T10:00:00Z"), model="claude-opus-4-8",
                local_id="local_0d1d0000-7777-4777-8777-777777777777", extra={"completedTurns": 0})
    NEW_ACCT, NEW_ORG = "0acc0000-0000-4000-8000-00000000acc3", "00a90000-0000-4000-8000-0000000000b3"
    new_org = R.registry_base / NEW_ACCT / NEW_ORG
    new_org.mkdir(parents=True)
    fresh = cid("a7", 9)                          # the one conversation the user started in the new account
    R.write_conv(fresh, R.repo, ep("2025-09-01T10:00:00Z"), ep("2025-09-01T11:00:00Z"), "first chat in the new account",
                 custom_title="New account chat")
    R.write_reg(fresh, R.repo, "New account chat", "auto", ep("2025-09-01T10:00:00Z"), ep("2025-09-01T11:00:00Z"), org=new_org)
    now = time.time()
    for f in old.glob("local_*.json"): set_mtime(f, now - 2 * DAY)
    for f in new_org.glob("local_*.json"): set_mtime(f, now - 600)
    (R.registry_base.parent / "config.json").write_text(json.dumps({"locale": "en-US", "lastKnownAccountUuid": NEW_ACCT}),
                                                       encoding="utf-8")
    old_before = snapshot(old)
    rc, out = R.run("register")
    new, oldr = records_in(new_org), records_in(old)
    keys = ("createdAt", "lastActivityAt", "lastFocusedAt")
    got = {i: [(new.get(c[i]) or {}).get(k) for k in keys] for i in (1, 2, 3)}
    want = {i: [oldr[c[i]].get(k) for k in keys] for i in (1, 2, 3)}
    check("[D1] same PC, new account: register takes created, last activity and last focus times from the old account's record",
          rc == 0 and got == want, f"got {got} want {want} " + out[-300:])
    n1, n2, n3 = (new.get(c[i]) or {} for i in (1, 2, 3))
    check("[D1] archived and pinned flags come from the old account's record",
          n1.get("isStarred") is True and n1.get("isArchived") is False and n2.get("isArchived") is True
          and not n3.get("isStarred") and n3.get("isArchived") is False,
          repr([(x.get("isArchived"), x.get("isStarred")) for x in (n1, n2, n3)]))
    got_names = {i: ((new.get(c[i]) or {}).get("title"), (new.get(c[i]) or {}).get("titleSource")) for i in (1, 2, 3)}
    check("[N1] a name the user gave in the old account arrives as the user's (title and titleSource user); an auto "
          "title stays auto", got_names == names, f"got {got_names} want {names}")
    o_order = [i for i in sorted((1, 2, 3, 5), key=lambda i: -order_key(oldr[c[i]]))]
    n_order = [i for i in sorted((1, 2, 3, 5), key=lambda i: -order_key(new.get(c[i]) or {}))]
    check("[D1] the new account lists them in the old account's order", rc == 0 and n_order == o_order,
          f"old {o_order} new {n_order}")
    n4 = new.get(c[4]) or {}
    check("[D1] a conversation the old account never listed gets its own times (the other-machine case)",
          n4.get("createdAt") == int(conv[4][0] * 1000) and n4.get("lastActivityAt") == int(conv[4][1] * 1000),
          repr((n4.get("createdAt"), n4.get("lastActivityAt"))))
    n5 = new.get(c[5]) or {}
    check("[D1] a stale 2.x record in the old account does not pull a conversation back, and its title is not copied",
          n5.get("lastActivityAt") == int(conv[5][1] * 1000) and n5.get("title") == "Legacy chat repaired",
          repr((n5.get("lastActivityAt"), n5.get("title"))))
    check("[D1] the old account's records are untouched", diff_snap(old_before, snapshot(old)) == [],
          repr(diff_snap(old_before, snapshot(old))[:3]))
    snap_new = snapshot(new_org)
    rc2, out2 = R.run("register")
    check("[D1] a second register changes nothing", rc2 == 0 and diff_snap(snap_new, snapshot(new_org)) == [],
          repr(diff_snap(snap_new, snapshot(new_org))[:3]) + out2[-300:])
    # unpack into the new account: the conversation continued on another machine, whose record is newer than the
    # old account's here; that source record still wins (times only move forward, its later-written flags win)
    X = Machine(S / "X", "xavi", ("Desktop", "GithubRepos"))
    c6, t6, t6x = c[6], (ep("2025-04-20T10:00:00Z"), ep("2025-04-21T10:00:00Z")), ep("2025-08-20T10:00:00Z")
    R.write_conv(c6, R.repo, *t6, "chat six, synced between machines", custom_title="Chat six")
    set_mtime(R.write_reg(c6, R.repo, "Chat six", "auto", t6[0], t6[1] - 60, archived=True, starred=False, org=old),
              now - 2 * DAY)
    X.write_conv(c6, X.repo, t6[0], t6x, "chat six, synced between machines", custom_title="Chat six")
    set_mtime(X.write_reg(c6, X.repo, "Chat six", "auto", t6[0], t6x - 60, archived=False, starred=True), now - 3600)
    bundle = S / "x.zip"
    X.run("pack", "--out", bundle)
    rc, out = R.run("unpack", "--zip", bundle, "--yes")
    r6 = records_in(new_org).get(c6) or {}
    check("[D1] unpack into the new account: a newer source record still wins over the old account's (times, flags)",
          rc == 0 and r6.get("lastActivityAt") == int((t6x - 60) * 1000) and r6.get("createdAt") == int(t6[0] * 1000)
          and r6.get("isArchived") is False and r6.get("isStarred") is True,
          repr({k: r6.get(k) for k in ("createdAt", "lastActivityAt", "isArchived", "isStarred")}) + out[-300:])

MARK = "CONTENT-MARKER-7Q2"       # in every message of the dry-run fixtures: must never be printed

@section("l")
def sec_dry_run_lists(S):
    """D2: register --dry-run and unpack --dry-run list each conversation they would add or retitle (title, project
    folder, last activity; never content), plus the counts; the listing is what the real run then writes."""
    L = Machine(S / "L", "lena", ("Desktop", "GithubRepos"))
    sub = L.repo / "sub"; sub.mkdir(parents=True, exist_ok=True)
    n = {i: cid("b2", i) for i in range(1, 7)}
    tt = {1: (ep("2025-08-01T10:00:00Z"), ep("2025-08-01T12:00:00Z")), 2: (ep("2025-08-03T10:00:00Z"), ep("2025-08-03T15:30:00Z")),
          3: (ep("2025-07-01T10:00:00Z"), ep("2025-07-01T12:45:00Z")), 4: (ep("2025-06-01T10:00:00Z"), ep("2025-06-01T12:00:00Z")),
          5: (ep("2025-05-01T10:00:00Z"), ep("2025-05-01T12:00:00Z")), 6: (ep("2025-04-01T10:00:00Z"), ep("2025-04-01T12:00:00Z"))}
    p3 = f"{MARK} please compare the two migration plans and tell me which one is safer for the data"
    L.write_conv(n[1], L.repo, *tt[1], f"{MARK} first chat", custom_title="Alpha listing chat")
    L.write_conv(n[2], sub, *tt[2], f"{MARK} second chat", ai_title="Beta listing chat")
    L.write_conv(n[3], L.repo, *tt[3], p3, ai_title="Gamma repaired title")
    L.write_reg(n[3], L.repo, p3[:60], "auto", *tt[3], model="claude-opus-4-8",       # a claude-sync 2.x record
                local_id="local_0d1d0000-9999-4999-8999-999999999999", extra={"completedTurns": 0})
    L.write_conv(n[4], L.repo, *tt[4], f"{MARK} fourth chat", custom_title="Delta already listed")
    L.write_reg(n[4], L.repo, "Delta already listed", "auto", *tt[4])
    L.write_conv(n[5], L.repo, *tt[5], f"{MARK} headless", ai_title="Headless run here", entrypoint="sdk-cli")
    L.write_conv(n[6], L.repo, *tt[6], f"{MARK} deleted", ai_title="Deleted in the app")
    L.tombstone(n[6], tt[6][1] + 60)
    before = snapshot(L.home)
    rc, out = L.run("register", "--dry-run")
    a1 = listed_line(out, "add", "Alpha listing chat", L.repo, tt[1][1] * 1000)
    a2 = listed_line(out, "add", "Beta listing chat", sub, tt[2][1] * 1000)
    r3 = listed_line(out, "retitle", "Gamma repaired title", L.repo, tt[3][1] * 1000)
    check("[D2] register --dry-run lists each conversation it would add: title, project folder, last activity",
          rc == 0 and a1 and a2, out[-900:])
    check("[D2] register --dry-run lists each record it would retitle (a 2.x title repaired)", r3 is not None, out[-900:])
    check("[D2] and nothing else: not one the app lists already, not one deleted in the app, not a headless run",
          not any(t in out for t in ("Delta already listed", "Deleted in the app", "Headless run here")), out[-900:])
    check("[D2] register --dry-run still prints the counts",
          re.search(r"would register 2 new conversation\(s\), would refresh 1\b", out) is not None, out[-600:])
    check("[D2] the listing shows no conversation content", MARK not in out, out[-600:])
    check("[D2] register --dry-run changes nothing", diff_snap(before, snapshot(L.home)) == [],
          repr(diff_snap(before, snapshot(L.home))[:4]))
    rc, _ = L.run("register")
    recs = {k: v[0][1] for k, v in L.registry_entries().items()}
    real = [(kind, recs.get(n[i], {})) for kind, i in (("add", 1), ("add", 2), ("retitle", 3))]
    check("[D2] what register --dry-run listed is what register then wrote (titles, projects, times)",
          rc == 0 and all(o and listed_line(out, kind, o.get("title") or "?", o.get("cwd") or "?", o.get("lastActivityAt") or 0)
                          for kind, o in real), repr([(o.get("title"), o.get("lastActivityAt")) for _, o in real]))
    # unpack --dry-run: a bundle from U onto V (other user, Desktop in OneDrive, own app list)
    U = Machine(S / "U", "ugo", ("Desktop", "GithubRepos"))
    u = {i: cid("b3", i) for i in range(1, 4)}
    tu = {1: (ep("2025-08-05T10:00:00Z"), ep("2025-08-05T18:00:00Z")), 2: (ep("2025-07-20T10:00:00Z"), ep("2025-07-20T11:10:00Z")),
          3: (ep("2025-06-10T10:00:00Z"), ep("2025-06-10T11:20:00Z"))}
    pu3 = f"{MARK} walk me through the failing deploy and list every step that could have caused the outage"
    U.write_conv(u[1], U.repo, *tu[1], f"{MARK} echo", custom_title="Echo from the bundle")
    U.write_reg(u[1], U.repo, "Echo from the bundle", "auto", tu[1][0], tu[1][1] - 120, focused=tu[1][1] + 3600)
    U.write_conv(u[2], U.repo, *tu[2], f"{MARK} foxtrot", ai_title="Foxtrot CLI only")
    U.write_conv(u[3], U.repo, *tu[3], pu3, ai_title="Golf repaired on restore")
    ub = S / "u-l.zip"
    U.run("pack", "--out", ub)
    V = Machine(S / "V", "vera", ("OneDrive", "Skrivebord", "GithubRepos"), onedrive="OneDrive")
    vn = cid("b4", 1)
    V.write_conv(vn, V.repo, ep("2025-03-01T10:00:00Z"), ep("2025-03-01T11:00:00Z"), "vera's own", custom_title="Vera's own chat")
    V.write_reg(vn, V.repo, "Vera's own chat", "auto", ep("2025-03-01T10:00:00Z"), ep("2025-03-01T11:00:00Z"))
    V.write_conv(u[3], V.repo, *tu[3], pu3, ai_title="Golf repaired on restore")         # already here, under a 2.x record
    V.write_reg(u[3], V.repo, pu3[:60], "auto", *tu[3], model="claude-opus-4-8",
                local_id="local_0d1d0000-aaaa-4aaa-8aaa-aaaaaaaaaaaa", extra={"completedTurns": 0})
    before = snapshot(V.home)
    rc, out = V.run("unpack", "--zip", ub, "--dry-run")
    lines = [listed_line(out, "add", "Echo from the bundle", V.repo, (tu[1][1] - 120) * 1000),
             listed_line(out, "add", "Foxtrot CLI only", V.repo, tu[2][1] * 1000),
             listed_line(out, "retitle", "Golf repaired on restore", V.repo, tu[3][1] * 1000)]
    check("[D2] unpack --dry-run lists each conversation it would add or retitle (paths as on this machine)",
          rc == 0 and all(lines), repr(lines) + out[-900:])
    check("[D2] unpack --dry-run prints the counts, no content, and changes nothing",
          re.search(r"would register 2 new conversation\(s\), would refresh 1\b", out) is not None and MARK not in out
          and "Vera's own chat" not in out and diff_snap(before, snapshot(V.home)) == [], out[-600:])
    rc, out2 = V.run("unpack", "--zip", ub, "--yes")
    recs = {k: v[0][1] for k, v in V.registry_entries().items()}
    real = [(kind, recs.get(u[i], {})) for kind, i in (("add", 1), ("add", 2), ("retitle", 3))]
    check("[D2] what unpack --dry-run listed is what unpack then wrote (titles, projects, times)",
          rc == 0 and all(o and listed_line(out, kind, o.get("title") or "?", o.get("cwd") or "?", o.get("lastActivityAt") or 0)
                          for kind, o in real), repr([(o.get("title"), o.get("cwd"), o.get("lastActivityAt")) for _, o in real]))

@section("u")
def sec_no_user_name(S):
    """D3: pack, unpack and register run end to end with no user-name variable (USERNAME, USER, LOGNAME, LNAME all
    unset) and the OS unable to name the user (no pwd module, as on Windows, or a container uid without a passwd
    entry). 3.1.0's pack crashed there with a traceback from getpass.getuser()."""
    P = Machine(S / "P", "posy", ("Desktop", "GithubRepos"))
    Q = Machine(S / "Q", "quin", ("Desktop", "GithubRepos"))
    for m in (P, Q): m.user_vars, m.no_pwd = False, True
    p1, p2, q1, q2 = cid("c5", 1), cid("c5", 2), cid("c6", 1), cid("c6", 2)
    t1, t2 = (ep("2025-08-01T10:00:00Z"), ep("2025-08-01T11:00:00Z")), (ep("2025-08-02T10:00:00Z"), ep("2025-08-02T12:00:00Z"))
    P.write_conv(p1, P.repo, *t1, "posix chat one", custom_title="Posix chat one")
    P.write_reg(p1, P.repo, "Posix chat one", "auto", *t1, starred=True)
    P.write_conv(p2, P.repo, *t2, "posix chat two", ai_title="Posix chat two")
    bundle = S / "posix.zip"
    rc, out = P.run("pack", "--out", bundle)
    user = None
    if bundle.is_file():
        user = (json.loads(zipfile.ZipFile(bundle).read("manifest.json")).get("source") or {}).get("user")
    check("[D3] pack runs with no user-name variable and no password database: exit 0, no traceback, the bundle names a user",
          rc == 0 and "Traceback" not in out and isinstance(user, str) and user != "", f"rc {rc} user {user!r} " + out[-700:])
    # Q: its app lists its own chat (so the repo is known), holds an older copy of p2 (so unpack backs it up) and a
    # claude-sync 2.x record for q2 in another project folder, which the unpack does not touch (so register repairs
    # it and backs it up)
    tq = (ep("2025-07-01T10:00:00Z"), ep("2025-07-01T11:00:00Z"))
    Q.write_conv(q1, Q.repo, *tq, "quin's own", custom_title="Quin's own chat")
    Q.write_reg(q1, Q.repo, "Quin's own chat", "auto", *tq)
    Q.write_conv(p2, Q.repo, t2[0], t2[0] + 600, "posix chat two", ai_title="Posix chat two")
    qo = Q.repo / "other"; qo.mkdir(parents=True, exist_ok=True)
    pq = "please check the backup rotation settings and tell me whether the oldest copies are removed"
    Q.write_conv(q2, qo, *tq, pq, ai_title="Backup rotation check")
    Q.write_reg(q2, qo, pq[:60], "auto", *tq, model="claude-opus-4-8",
                local_id="local_0d1d0000-bbbb-4bbb-8bbb-bbbbbbbbbbbb", extra={"completedTurns": 0})
    rc, out = Q.run("unpack", "--zip", bundle, "--yes")
    reg = Q.registry_entries()
    bks = sorted((Q.claude / "backups").glob("pre-unpack-*.zip"))
    bu = (json.loads(zipfile.ZipFile(bks[-1]).read("manifest.json")).get("source") or {}).get("user") if bks else None
    got = Q.project_dir(Q.repo) / f"{p2}.jsonl"
    check("[D3] unpack of that bundle runs end to end in the same environment: restored, listed, backup made",
          rc == 0 and "Traceback" not in out and last_ts(got) == int(t2[1] * 1000) and reg.get(p1) and reg.get(p2)
          and isinstance(bu, str) and bu != "", f"rc {rc} backup user {bu!r} " + out[-700:])
    rc, out = Q.run("register")
    q2r = (Q.registry_entries().get(q2) or [(None, {})])[0][1]
    check("[D3] register repairs a record and backs it up in the same environment",
          rc == 0 and "Traceback" not in out and q2r.get("title") == "Backup rotation check"
          and any((Q.claude / "backups").glob("pre-register-*.zip")), f"rc {rc} " + out[-700:])

def last_ts(p):
    last = None
    try:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            try: t = json.loads(line).get("timestamp")
            except ValueError: continue
            if t: last = int(ep(t) * 1000)
    except OSError:
        return None
    return last

if __name__ == "__main__":
    sys.exit(main())
