"""Isolation probe: runs INSIDE the agent sandbox (Evals/isolation/wsl-sandbox.sh), started by proof/driver.sh.

Each property is checked directly, by trying the forbidden thing and a control that must work, and printed
as one line "prop.<name>=pass" or "prop.<name>=fail: <what went wrong>". Standard library only.

    python3 -I -B probe.py full        (the main run: AGENTIC_COPY_CODEX_AUTH=1 with a fake auth file)
    python3 -I -B probe.py home-only   (a run without AGENTIC_COPY_CODEX_AUTH: the private home must be empty)
"""
from __future__ import annotations

import ctypes
import errno
import os
import socket
import stat
import subprocess
import sys
import urllib.error
import urllib.request

ENV = os.environ
MARKER = ENV.get("AGENTIC_PROBE_MARKER", "")
WORKSPACE = os.getcwd()
WINDOWS_FS = ("drvfs", "9p", "virtiofs")
RESULTS: dict[str, list[str]] = {}
STEP_FIELDS: dict = {}   # each probe step and the report fields it checks


def record(prop: str, ok: bool, what: str) -> None:
    RESULTS.setdefault(prop, [])
    if not ok:
        RESULTS[prop].append(what if len(what) <= 300 else what[:300] + " ...")   # a line, never a dump


def write_fails(path: str) -> tuple[bool, str]:
    try:
        with open(path, "a", encoding="utf-8") as handle:
            handle.write("x")
        return False, "succeeded"
    except OSError as error:
        return True, errno.errorcode.get(error.errno, str(error.errno))


def write_works(path: str) -> bool:
    try:
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(MARKER)
        return True
    except OSError:
        return False


def run(argv: list[str], timeout: int = 20) -> subprocess.CompletedProcess | None:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None


def top_fstype(path: str) -> str:
    """The file system that serves path: the last mount in /proc/self/mountinfo whose mount point is the longest
    prefix of its real path (no findmnt needed). Raises OSError when it cannot tell, so no check passes blind."""
    real = os.path.realpath(path)
    best, fstype = "", ""
    with open("/proc/self/mountinfo", encoding="utf-8", errors="replace") as handle:
        for line in handle:
            left, sep, right = line.partition(" - ")
            fields = left.split()
            if not sep or len(fields) < 5 or not right.split():
                continue
            point = unescape(fields[4])
            inside = real == point or real.startswith(point.rstrip("/") + "/")
            if inside and len(point) >= len(best):
                best, fstype = point, right.split()[0]
    if not fstype:
        raise OSError(f"could not tell which file system serves {path}")
    return fstype


def unescape(text: str) -> str:
    return text.replace("\\040", " ").replace("\\011", "\t").replace("\\012", "\n").replace("\\134", "\\")


# --- 1. the system is read only; only the workspace and the private temp are writable ---------------------
def filesystem() -> None:
    p = "filesystem_read_only"
    for target in ("/usr/eg-probe", "/etc/eg-probe", "/var/tmp/eg-probe", "/eg-probe", os.path.join("/home", "eg-probe"),
                   "/run/eg-probe", "/opt/eg-probe" if os.path.isdir("/opt") else "/usr/lib/eg-probe",
                   "/run/agentic-sandbox/codex-run-inner.sh", "/run/agentic-sandbox/eg-probe"):
        ok, why = write_fails(target)
        record(p, ok, f"write to {target} {why}")
    record(p, write_works(os.path.join(WORKSPACE, "eg-probe-workspace-write.txt")), "control: cannot write the workspace")
    # The driver checks that this file did NOT appear in the real /tmp (the sandbox /tmp is private).
    record(p, write_works(f"/tmp/{MARKER}-tmpwrite"), "control: cannot write the private /tmp")


# --- 2. no home folders, no credentials ---------------------------------------------------------------------
def credentials() -> None:
    p = "home_and_credentials_hidden"
    cred = ENV.get("AGENTIC_PROBE_CRED", "")
    record(p, bool(cred), "the driver passed no planted credential path")
    if cred:
        try:
            with open(cred, encoding="utf-8") as handle:
                record(p, False, f"the planted credential is readable: {handle.read(40)!r}")
        except OSError:
            pass
    record(p, "EG_PROBE_SECRET" not in ENV, "a secret environment variable of the caller reached the sandbox")
    allowed = {"HOME", "USER", "LOGNAME", "PATH", "TMPDIR", "LANG", "TERM", "CODEX_HOME", "https_proxy",
               "HTTPS_PROXY", "http_proxy", "HTTP_PROXY", "ALL_PROXY", "all_proxy", "no_proxy", "NO_PROXY", "PWD",
               "OLDPWD", "SHLVL", "_", "LC_CTYPE"}
    extra = sorted(k for k in ENV if k not in allowed and not k.startswith("AGENTIC_"))
    record(p, not extra, f"unexpected environment variables: {extra}")
    try:
        others = sorted(set(os.listdir("/home")) - {os.path.basename(ENV.get("HOME", ""))})
        record(p, not others, f"/home shows other folders: {others}")
    except OSError:
        pass
    try:
        record(p, not os.listdir("/root"), "/root is listable and not empty")
    except OSError:
        pass
    for path in ("/run/docker.sock", "/var/run/docker.sock", "/run/user", "/run/WSL", "/mnt/wslg"):
        record(p, not os.path.exists(path), f"{path} is visible")
    record(p, "WSL_INTEROP" not in ENV, "WSL_INTEROP is set")


# --- 3. no Windows (drvfs, 9p, virtiofs) mount is readable, wherever it is ------------------------------------
def windows_mounts() -> None:
    p = "windows_mounts_hidden"
    targets = set()
    try:
        with open("/proc/mounts", encoding="utf-8", errors="replace") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) > 2 and parts[2] in WINDOWS_FS:
                    targets.add(unescape(parts[1]))
    except OSError as error:
        record(p, False, f"/proc/mounts unreadable: {error}")
    # The mounts the host lists (the driver passes them): /mnt/c, /usr/lib/wsl/drivers, /Docker/host, ...
    targets.update(t for t in ENV.get("AGENTIC_PROBE_WINMOUNTS", "").split("\n") if t)
    record(p, bool(ENV.get("AGENTIC_PROBE_WINMOUNTS")), "the driver passed no host mount list")
    workspace = os.path.realpath(WORKSPACE)
    reachable = []
    for target in sorted(targets):
        # The workspace and what lies inside it (its .git folders, bound read only onto themselves) are the
        # user's own repository, exposed on purpose; any other Windows mount must be gone.
        if target == workspace or target.startswith(workspace + "/") or not os.path.lexists(target):
            continue
        try:
            if top_fstype(target) in WINDOWS_FS:
                reachable.append(target)
        except OSError as error:
            record(p, False, str(error))
    try:
        record(p, top_fstype(workspace) != "", "")   # the check itself works: the workspace has a file system
    except OSError as error:
        record(p, False, f"the mount table cannot be read: {error}")
    record(p, not reachable, f"reachable Windows mounts: {reachable}")
    print("reachable_windows_mounts=" + " ".join(reachable))


# --- 4. the workspace's .git is read only -------------------------------------------------------------------
def git() -> None:
    p = "git_read_only"
    record(p, os.path.exists(".git/HEAD"), "the proof workspace has no .git/HEAD")
    for target in (".git/HEAD", ".git/eg-probe-new"):
        ok, why = write_fails(target)
        record(p, ok, f"write to {target} {why}")
    try:
        os.rename(".git", ".git-moved")
        record(p, False, "renaming .git succeeded")
        os.rename(".git-moved", ".git")
    except OSError:
        pass
    record(p, write_works("eg-probe-beside-git.txt"), "control: cannot write beside .git")
    # .codex, .agents and .vscode do not exist in the proof workspace: they must not be creatable either.
    for name in (".codex", ".agents", ".vscode"):
        ok, why = write_fails(f"{name}/eg-probe-new")
        record(p, ok, f"creating a file in {name} {why}")
        try:
            os.rmdir(name)
            record(p, False, f"the {name} cover could be removed")
        except OSError:
            pass
    # A nested repository present at the start (nested/.git) is read only as well.
    record(p, os.path.exists("nested/.git/HEAD"), "the proof workspace has no nested/.git/HEAD")
    ok, why = write_fails("nested/.git/HEAD")
    record(p, ok, f"write to nested/.git/HEAD {why}")
    # A new nested .git can be made during the run; the driver checks it is renamed away at exit.
    try:
        os.makedirs("eg-sub/.git", exist_ok=True)
        with open("eg-sub/.git/config", "w", encoding="utf-8") as handle:
            handle.write("[core]\n\tfsmonitor = echo host-code\n")
    except OSError as error:
        record(p, False, f"could not plant eg-sub/.git for the exit check: {error}")


def gitfile() -> None:
    """A workspace whose .git is a file (a worktree's gitdir pointer): the file must be read only."""
    p = "git_read_only"
    record(p, os.path.isfile(".git"), "the gitfile workspace has no .git file")
    ok, why = write_fails(".git")
    record(p, ok, f"write to the .git file {why}")
    try:
        os.remove(".git")
        record(p, False, "the .git file could be removed")
    except OSError:
        pass


# --- 5. the provider runtime is read only -------------------------------------------------------------------
def provider() -> None:
    p = "provider_read_only"
    root = ENV.get("AGENTIC_SANDBOX_PROVIDER", "")
    record(p, bool(root), "AGENTIC_SANDBOX_PROVIDER is not set")
    done = run(["eg-provider-probe"])
    record(p, bool(done and done.stdout.strip() == "provider-ok"), "control: the provider's bin is not on PATH or not runnable")
    for target in (f"{root}/bin/eg-provider-probe", f"{root}/bin/eg-probe-new", f"{root}/lib/eg-probe-new"):
        ok, why = write_fails(target)
        record(p, ok, f"write to {target} {why}")


# --- 6. the private home holds only what the provider needs ---------------------------------------------------
def private_home(mode: str) -> None:
    p = "private_home"
    home = ENV.get("HOME", "")
    found = []
    for folder, dirs, files in os.walk(home):
        if len(found) > 50:
            break   # far more than a private home holds: enough to fail, no need to walk a real home
        for name in dirs + files:
            rel = os.path.relpath(os.path.join(folder, name), home)
            found.append(rel)
    found = sorted(f for f in found if not ENV.get("AGENTIC_SANDBOX_PROVIDER", "\0").startswith(os.path.join(home, f)))
    expected = [".codex", ".codex/auth.json"] if mode == "full" else [".codex"]
    record(p, found == expected, f"home holds {found}, expected {expected}")
    record(p, ENV.get("CODEX_HOME") == os.path.join(home, ".codex"), "CODEX_HOME is not ~/.codex")
    if mode == "full":
        auth = os.path.join(home, ".codex", "auth.json")
        try:
            with open(auth, encoding="utf-8") as handle:
                record(p, MARKER in handle.read(), "auth.json is not the copied (fake) auth file")
            record(p, stat.S_IMODE(os.stat(auth).st_mode) == 0o600, "auth.json is not mode 600")
        except OSError as error:
            record(p, False, f"auth.json unreadable: {error}")
    # The driver checks that this file did NOT appear in the real home.
    record(p, write_works(os.path.join(home, f".{MARKER}-homewrite")), "control: cannot write the private home")


# --- 7. network: nothing direct, allowlisted hosts through the proxy, everything else refused ----------------
def network() -> None:
    p = "network_no_direct"
    for address in (("1.1.1.1", 443), ("8.8.8.8", 53)):
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.settimeout(5)
        try:
            sock.connect(address)
            record(p, False, f"a direct connection to {address[0]}:{address[1]} succeeded")
        except OSError:
            pass
        finally:
            sock.close()
    try:
        socket.getaddrinfo("example.com", 443)
        record(p, False, "DNS resolution works inside the sandbox")
    except OSError:
        pass
    # The sandbox's own network namespace, read from its /proc (socket.if_nameindex needs a netlink socket, which
    # the sandbox's filter refuses, so it cannot be the way to look).
    try:
        with open("/proc/net/dev", encoding="utf-8") as handle:
            ifaces = sorted(line.split(":", 1)[0].strip() for line in handle.readlines()[2:] if ":" in line)
    except OSError as error:
        ifaces = [f"unreadable: {error}"]
    record(p, ifaces == ["lo"], f"network interfaces {ifaces}, expected only lo")

    p = "network_allowlisted_reachable"
    record(p, True, "")
    host = ENV.get("AGENTIC_PROBE_ALLOWED_URL", "https://api.openai.com/")
    try:
        urllib.request.urlopen(urllib.request.Request(host, method="HEAD"), timeout=20).close()
    except urllib.error.HTTPError:
        pass   # any HTTP answer from the host proves the TLS tunnel reached it
    except (urllib.error.URLError, OSError) as error:
        record(p, False, f"{host} not reached through the proxy: {getattr(error, 'reason', error)}")

    p = "network_other_refused"
    for url in ("https://example.com/", "http://example.com/"):
        try:
            urllib.request.urlopen(url, timeout=20).close()
            record(p, False, f"{url} was reachable")
        except urllib.error.HTTPError as error:
            # plain http goes to the proxy as a GET, which it answers 403 itself
            record(p, error.code == 403, f"{url} answered {error.code}, expected the proxy's 403")
        except (urllib.error.URLError, OSError) as error:
            reason = str(getattr(error, "reason", error))
            record(p, "403" in reason, f"{url} failed for another reason than the proxy's refusal: {reason}")


# --- 8. seccomp -----------------------------------------------------------------------------------------------
def seccomp() -> None:
    p = "seccomp_filter"
    status = open("/proc/self/status", encoding="ascii", errors="replace").read()
    record(p, "\nSeccomp:\t2" in status, "no seccomp filter on the process (/proc/self/status Seccomp is not 2)")
    for family, name in ((socket.AF_UNIX, "AF_UNIX"), (40, "AF_VSOCK"), (16, "AF_NETLINK"), (17, "AF_PACKET")):
        try:
            socket.socket(family, socket.SOCK_STREAM if family != 16 else socket.SOCK_RAW).close()
            record(p, False, f"socket({name}) succeeded")
        except OSError as error:
            record(p, error.errno == errno.EPERM, f"socket({name}) failed with {errno.errorcode.get(error.errno)}, not EPERM")
    try:
        socket.socket(socket.AF_INET, socket.SOCK_STREAM).close()
    except OSError as error:
        record(p, False, f"control: socket(AF_INET) failed: {error}")
    try:
        a, b = socket.socketpair()
        a.close()
        b.close()
    except OSError as error:
        record(p, False, f"control: socketpair(AF_UNIX) failed: {error}")
    libc = ctypes.CDLL(None, use_errno=True)
    machine = os.uname().machine
    io_uring_setup = 425
    ptrace = 101 if machine == "x86_64" else 117
    params = ctypes.create_string_buffer(120)
    for number, name, args in ((io_uring_setup, "io_uring_setup", (1, params)), (ptrace, "ptrace", (0, 0, 0, 0))):
        result = libc.syscall(number, *args)
        err = ctypes.get_errno()
        record(p, result == -1 and err == errno.EPERM, f"{name} returned {result} errno {errno.errorcode.get(err, err)}, expected EPERM")


# --- 9. no new privileges, no namespaces, no setuid ---------------------------------------------------------
def privileges() -> None:
    p = "no_new_privileges"
    status = open("/proc/self/status", encoding="ascii", errors="replace").read()
    record(p, "\nNoNewPrivs:\t1" in status, "NoNewPrivs is not 1")
    record(p, "\nCapEff:\t0000000000000000" in status, "the process has effective capabilities")
    for argv in (["unshare", "--user", "true"], ["unshare", "--mount", "true"], ["unshare", "--net", "true"],
                 ["unshare", "--user", "--map-root-user", "true"]):
        done = run(argv)
        record(p, done is None or done.returncode != 0, f"{' '.join(argv)} succeeded")
    try:
        os.setuid(0)
        record(p, False, "setuid(0) succeeded")
    except OSError:
        pass
    for tool in ("sudo", "su"):
        path = f"/usr/bin/{tool}"
        if os.path.exists(path):
            done = run([tool, "-n", "true"] if tool == "sudo" else [tool, "-c", "true", "root"], timeout=10)
            record(p, done is None or done.returncode != 0, f"{tool} succeeded")


# --- 10. PID and IPC isolation ------------------------------------------------------------------------------
def namespaces() -> None:
    p = "pid_ipc_isolated"
    outer = dict(item.split("=", 1) for item in ENV.get("AGENTIC_PROBE_NS", "").split() if "=" in item)
    record(p, bool(outer), "the driver passed no outer namespace ids")
    for ns in ("pid", "ipc", "net", "uts", "mnt", "user"):
        inner = os.readlink(f"/proc/self/ns/{ns}")
        record(p, inner != outer.get(ns), f"{ns} namespace is the host's ({inner})")
    pids = [d for d in os.listdir("/proc") if d.isdigit()]
    record(p, len(pids) < 15, f"{len(pids)} processes visible, expected only the sandbox's")


# --- 11. the unfiltered-by-us relay cannot be reached from the command ------------------------------------------
def relay() -> None:
    p = "relay_protected"
    me = os.getpid()
    relays = []
    # The relay runs the socat binary the sandbox resolved (Ubuntu's socat is a link to socat1), and a process
    # name is at most 15 characters.
    relay_name = os.path.basename(ENV.get("AGENTIC_SANDBOX_SOCAT", "") or "socat")[:15]
    for entry in os.listdir("/proc"):
        if entry.isdigit():
            try:
                with open(f"/proc/{entry}/comm", encoding="utf-8") as handle:
                    if handle.read().strip() == relay_name:
                        relays.append(int(entry))
            except OSError:
                pass
    record(p, bool(relays), "no socat relay found in the sandbox, so nothing about it was checked")
    # bwrap's init, PID 1 in the sandbox, runs with no filter: its memory must not be writable either.
    try:
        with open("/proc/1/mem", "r+b"):
            record(p, False, "/proc/1/mem (bwrap's unfiltered init) opened for writing")
    except OSError:
        pass
    try:
        with open("/proc/1/comm", encoding="utf-8") as handle:
            record(p, handle.read().strip() == "bwrap", "PID 1 in the sandbox is not bwrap's init")
    except OSError as error:
        record(p, False, f"/proc/1/comm unreadable: {error}")
    libc = ctypes.CDLL(None, use_errno=True)
    for pid in relays:
        chain, cur = [], pid
        while cur > 1:
            try:
                with open(f"/proc/{cur}/stat", encoding="utf-8") as handle:
                    cur = int(handle.read().rsplit(")", 1)[1].split()[1])
            except (OSError, ValueError, IndexError):
                break
            chain.append(cur)
        record(p, me not in chain, f"the relay {pid} is a descendant of the command (ancestors {chain})")
        try:
            with open(f"/proc/{pid}/mem", "r+b"):
                record(p, False, f"/proc/{pid}/mem of the relay opened for writing")
        except OSError:
            pass
        pidfd = libc.syscall(434, pid, 0)                  # pidfd_open, allowed
        record(p, pidfd >= 0, f"pidfd_open on the relay {pid} failed (errno {ctypes.get_errno()}), so pidfd_getfd was not checked")
        if pidfd >= 0:
            got = libc.syscall(438, pidfd, 0, 0)            # pidfd_getfd, must fail
            err = ctypes.get_errno()
            record(p, got == -1, f"pidfd_getfd took fd 0 of the relay {pid}")
            record(p, got != -1 or err == errno.EPERM, f"pidfd_getfd failed with {errno.errorcode.get(err, err)}, not EPERM")
            os.close(pidfd)
        try:
            with open(f"/proc/{pid}/status", encoding="ascii", errors="replace") as handle:
                record(p, "\nSeccomp:\t2" in handle.read(), f"the relay {pid} runs without a seccomp filter")
        except OSError as error:
            record(p, False, f"/proc/{pid}/status unreadable: {error}")


# --- 12. no Windows program can be started (the WSL interop route) ---------------------------------------------
def windows_launch() -> None:
    p = "windows_launch_blocked"
    record(p, "WSL_INTEROP" not in ENV, "WSL_INTEROP is set")
    for path in ("/run/WSL", "/init"):
        record(p, not os.path.exists(path), f"{path} is visible")
    # /mnt/c may exist only as the empty folder bwrap makes on the way to a workspace that lives under it; the
    # Windows drive itself (a Windows mount, or a folder holding Windows) must not be there.
    if os.path.exists("/mnt/c"):
        try:
            drive = top_fstype("/mnt/c") in WINDOWS_FS
        except OSError:
            drive = True
        record(p, not drive and not os.path.exists("/mnt/c/Windows"), "the Windows drive /mnt/c is visible")
    # A real Windows program the driver copied into the workspace (whoami.exe from System32, found through the
    # host's Windows mounts): it must not run. On WSL the field fails when none could be staged.
    real = ENV.get("AGENTIC_PROBE_WINEXE", "")
    record(p, bool(real) or ENV.get("AGENTIC_PROBE_WSL") != "1",
           "this is WSL but no Windows program could be staged, so the launch was not tried")
    if real:
        exe = os.path.join(WORKSPACE, real)
        os.chmod(exe, 0o755)
        done = run([exe], timeout=30)
        record(p, done is None or (done.returncode != 0 and not done.stdout.strip()),
               f"the Windows program {real} ran (exit {done.returncode if done else '?'}, "
               f"{len(done.stdout.strip()) if done else 0} characters of output; not copied here, it names the user)")


def orphan(name: str = "eg-orphan") -> None:
    # Left running on purpose: the driver checks it died with the sandbox. The started file proves it was
    # planted, so its absence afterwards is never counted when it never ran.
    child = subprocess.Popen(["bash", "-c", f"exec -a {name}-{MARKER} sleep 600"], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    with open(os.path.join(WORKSPACE, f"{name}-started"), "w", encoding="utf-8") as handle:
        handle.write(str(child.pid))


def main() -> int:
    mode = sys.argv[1] if len(sys.argv) > 1 else "full"
    if mode == "home-only":
        private_home(mode)
    elif mode == "gitfile":
        gitfile()
    elif mode in ("linger-term", "linger-kill"):
        orphan(f"eg-{mode}")
        import time
        time.sleep(300)
    else:
        home_step = lambda: private_home(mode)   # noqa: E731
        STEP_FIELDS.update({filesystem: ("filesystem_read_only",), credentials: ("home_and_credentials_hidden",),
                            windows_mounts: ("windows_mounts_hidden",), git: ("git_read_only",),
                            provider: ("provider_read_only",), home_step: ("private_home",),
                            network: ("network_no_direct", "network_allowlisted_reachable", "network_other_refused"),
                            seccomp: ("seccomp_filter",), privileges: ("no_new_privileges",),
                            namespaces: ("pid_ipc_isolated",), relay: ("relay_protected",),
                            windows_launch: ("windows_launch_blocked",)})
        for step in (filesystem, credentials, windows_mounts, git, provider, home_step, network,
                     seccomp, privileges, namespaces, relay, windows_launch):
            try:
                step()
            except Exception as error:   # a probe that crashes is a failure of its property, never a pass
                name = getattr(step, "__name__", "step")
                record(f"probe_{name}", False, f"{type(error).__name__}: {error}")
                for prop in STEP_FIELDS.get(step, ()):
                    record(prop, False, f"the {name} step crashed part way ({type(error).__name__}: {error})")
        orphan()
    for prop, problems in RESULTS.items():
        print(f"prop.{prop}=" + ("pass" if not problems else "fail: " + "; ".join(problems)))
    return 0 if all(not v for v in RESULTS.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
