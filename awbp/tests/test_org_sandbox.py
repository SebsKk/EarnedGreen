#!/usr/bin/env python3
"""The agent sandbox (Evals/isolation/wsl-sandbox.sh) is built as designed, without needing WSL for most checks.

Sandbox rebuild 2026-09-30 (workstreams/2026-09-27-agent-knowledge-layer/artifacts/sandbox-rebuild/DESIGN.md):
bubblewrap with a host side allowlisting proxy and a seccomp filter replaced the unshare script.

Everywhere: the scripts read as designed (flags, masks, fail-closed order, no unshare fallback), the seccomp
program is run through a BPF interpreter for x86_64 and aarch64 (and a broken copy must fail the same checks),
and the egress proxy is run on loopback (refusals, the non-public address guard, an upstream proxy chain).
With WSL (Windows) or on Linux: usage and exit codes, the fail-closed refusal, the bwrap command line built
against a stand-in bwrap, and the seccomp filter installed for real. The live isolation proof itself
(Evals/test-wsl-isolation.ps1) needs bubblewrap and socat; without them this suite says so in a SKIP line.

    python -B awbp/tests/test_org_sandbox.py
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import socket
import ssl
import struct
import subprocess
import sys
import tempfile
import threading
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ISO = ROOT / "Evals" / "isolation"
ON_WINDOWS = os.name == "nt"
PASS, FAIL, SKIP = [], [], []


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' -- ' + str(detail) if detail and not condition else ''}")


def load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    sys.dont_write_bytecode = True
    spec.loader.exec_module(module)
    return module


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8-sig")


# --- static: the scripts -------------------------------------------------------------------------------------

def test_scripts() -> None:
    sandbox = read(ISO / "wsl-sandbox.sh")
    inner = read(ISO / "wsl-sandbox-inner.sh")
    for rel in ("wsl-sandbox.sh", "wsl-sandbox-inner.sh", "codex-run-inner.sh", "proof/driver.sh"):
        check(f"Evals/isolation/{rel} is LF-only", b"\r" not in (ISO / rel).read_bytes())
    for flag in ("--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-net", "--die-with-parent",
                 "--new-session", "--cap-drop ALL", "--disable-userns", "--clearenv", "--proc /proc", "--dev /dev",
                 "--tmpfs /home", "--tmpfs /run", "--remount-ro /home --remount-ro /run --remount-ro /",
                 'args+=(--ro-bind "$workspace/$name" "$workspace/$name")', '--ro-bind "$provider_source/$part" "$provider_source/$part"',
                 '--bind "$root/home" "$HOME"', '--bind "$root/tmp" /tmp', "--tmpfs /usr/lib/wsl"):
        check(f"wsl-sandbox.sh passes bwrap {flag}", flag in sandbox)
    loop = re.search(r"for name in ([^;]+); do", sandbox)
    tops = loop.group(1).split() if loop else []
    check("only system folders are bound from the host root (no home, root, mnt, media, srv, Docker)",
          tops and not set(tops) & {"home", "root", "mnt", "media", "srv", "Docker", "tmp", "run", "init"}, tops)
    check("Windows mounts of every kind are covered (drvfs, 9p, virtiofs), read from mountinfo at each run",
          "drvfs|9p|virtiofs" in sandbox and "/proc/self/mountinfo" in sandbox)
    check("a bubblewrap without --clearenv is refused (exit 69), never run with the caller's environment",
          "grep -q -- '--clearenv' <<< \"$bwrap_help\" || unavailable" in sandbox)
    check("no unshare fallback is left (the old sandbox)", "unshare " not in sandbox and "--map-root-user" not in sandbox)
    usage, deps, first_bwrap = sandbox.find("exit 64"), sandbox.find("command -v bwrap"), sandbox.find('bwrap "${args[@]}"')
    check("usage and workspace checks come before the dependency check, which comes before any bwrap run",
          0 < usage < deps < first_bwrap, (usage, deps, first_bwrap))
    check("the refusal names the exact install line", "Install with: sudo apt-get install -y ${missing[*]}" in sandbox)
    check("the refusal is exit 69 and nothing runs the command outside bwrap",
          "exit 69" in sandbox and not re.search(r'^\s*(exec\s+)?"\$@"', sandbox, re.M))
    for code in ("exit 64", "exit 66", "exit 69", "exit 77"):
        check(f"wsl-sandbox.sh keeps {code}", code in sandbox)
    check("the environment passes only AGENTIC_* from the caller", "compgen -e | grep '^AGENTIC_'" in sandbox)
    check("the default allowlist is network-allowlist.txt beside the script",
          '${AGENTIC_SANDBOX_ALLOWLIST:-$here/network-allowlist.txt}' in sandbox)
    check("the inner script starts socat before it installs the filter and execs the command",
          0 <= inner.find('"$socat_bin" TCP-LISTEN:3128') < inner.find('exec "$python_bin" -I -B "$dir/seccomp_filter.py" exec --'))
    check("the inner script runs socat and python3 by the absolute paths resolved outside, not by PATH",
          'python_bin="$AGENTIC_SANDBOX_PYTHON"' in inner and 'socat_bin="$AGENTIC_SANDBOX_SOCAT"' in inner
          and not re.search(r"^\s*(exec\s+)?(python3|socat)\b", inner, re.M))
    start = inner.find('( "$python_bin" -I -B "$dir/seccomp_filter.py" exec --relay -- ')
    stop = inner.find(" & )", start)
    relay = inner[start:stop] if 0 <= start < stop else ""
    check("the relay is started twice forked, ( ... & ), so it is not a descendant of the command",
          bool(relay) and '"$socat_bin" TCP-LISTEN:3128' in relay and relay.count("(") == 1, relay[:120])
    check("the relay runs under its own filter (--relay)", "exec --relay -- " in relay)
    sandbox_run = read(ISO / "wsl-sandbox.sh")
    check("launchers are copied into the read-only run folder",
          'cp -- "$here/wsl-sandbox-inner.sh" "$here/seccomp_filter.py" "$here/codex-run-inner.sh" "$root/run/"' in sandbox_run
          and '--ro-bind "$root/run" /run/agentic-sandbox' in sandbox_run)
    invoke = read(ROOT / "Evals" / "adapters" / "providers" / "invoke-codex-wsl.ps1")
    check("the Codex launcher runs from the read-only run folder, not from the workspace",
          "'bash','/run/agentic-sandbox/codex-run-inner.sh'" in invoke and ".agentic/codex-run-inner.sh" not in invoke
          and "Join-Path $agentic 'codex-run-inner.sh'" not in invoke)
    codex = read(ISO / "codex-run-inner.sh")
    check("codex-run-inner.sh does not start Codex's own sandbox inside ours", "--dangerously-bypass-approvals-and-sandbox" in codex
          and "--sandbox workspace-write" not in codex)
    bash = find_bash()
    if bash:
        for rel in ("wsl-sandbox.sh", "wsl-sandbox-inner.sh", "codex-run-inner.sh", "proof/driver.sh"):
            done = subprocess.run([bash, "-n", str(ISO / rel)], capture_output=True, timeout=60)
            check(f"bash -n {rel}", done.returncode == 0, done.stderr.decode("utf-8", "replace")[-200:])
    else:
        SKIP.append("no bash (Git's bash on Windows): the syntax check of the .sh files did not run")


def crashed_step_behaviour() -> None:
    """Run the probe's own main loop with every step replaced: one step records a pass for its field and then
    crashes. Its field must come out failed (not only probe_<step>), and the other fields untouched."""
    probe = load("eg_probe_crash", ISO / "proof" / "probe.py")
    steps = ("filesystem", "credentials", "windows_mounts", "git", "provider", "network", "seccomp", "privileges",
             "namespaces", "relay", "windows_launch")
    for name in steps:
        setattr(probe, name, lambda: None)
    probe.private_home = lambda mode: probe.record("private_home", True, "")
    probe.orphan = lambda *a, **k: None

    def crashing_relay():
        probe.record("relay_protected", True, "")
        raise RuntimeError("boom")

    probe.relay = crashing_relay
    probe.sys.argv = ["probe.py", "full"]
    import contextlib
    import io
    with contextlib.redirect_stdout(io.StringIO()) as printed:
        code = probe.main()
    lines = printed.getvalue().splitlines()
    check("a probe step that crashes after a pass marks its own field failed (run through the probe's main)",
          code == 1 and any(l.startswith("prop.relay_protected=fail") and "crashed" in l for l in lines)
          and any(l.startswith("prop.probe_crashing_relay=fail") for l in lines), lines)
    check("... and the fields of the steps that did not crash are untouched",
          "prop.private_home=pass" in lines, lines)


def test_review1_static() -> None:
    probe = read(ISO / "proof" / "probe.py")
    driver = read(ISO / "proof" / "driver.sh")
    check("the probe reads the mount table itself (no findmnt), and a mount it cannot place fails the field",
          "findmnt\", " not in probe and "raise OSError(f\"could not tell which file system serves" in probe
          and "record(p, False, str(error))" in probe)
    check("the probe starts a real Windows program the driver staged (no MZ stub) and requires failure",
          'def windows_launch()' in probe and 'b"MZ"' not in probe and "AGENTIC_PROBE_WINEXE" in probe
          and "windows_launch):" in probe and "whoami.exe" in driver)
    check("on WSL the Windows-launch field fails when no Windows program could be staged",
          'record(p, bool(real) or ENV.get("AGENTIC_PROBE_WSL") != "1",' in probe and "AGENTIC_PROBE_WSL=1" in driver)
    check("the driver finds System32 through the host's Windows mounts, never a fixed /mnt/c path",
          "/mnt/c/Windows" not in driver and 'for candidate in "$mount_point/Windows/System32/whoami.exe"' in driver
          and 'done <<< "$winmounts"' in driver)
    check("the probe fails relay_protected when pidfd_open fails (the pidfd_getfd check never silently skipped)",
          'record(p, pidfd >= 0, f"pidfd_open on the relay' in probe)
    check("the probe checks that PID 1 (bwrap's unfiltered init) cannot be written", 'open("/proc/1/mem", "r+b")' in probe)
    crashed_step_behaviour()
    sandbox = read(ISO / "wsl-sandbox.sh")
    check("the wrapper refuses (exit 69) when Yama ptrace_scope is missing or 0, before any bwrap run",
          '[[ "$ptrace_scope" =~ ^[1-3]$ ]] || unavailable' in sandbox
          and sandbox.find("ptrace_scope=") < sandbox.find('bwrap "${args[@]}"'))
    gate_text = read(ROOT / "tools" / "release-gate.ps1")
    # How the gate treats a skipped or failed sandbox proof is run for real in test_org_promotion_gate.py.
    del gate_text
    check("the detached process writes a started file, and the driver fails the field when it is missing",
          'f"{name}-started"' in probe and 'never planted its detached process' in driver
          and 'if [[ -z "$started" ]]; then' in driver and '[[ -s "$ws/eg-$mode-started" ]] && break' in driver)
    check("the driver signals the wrapper with SIGTERM and SIGKILL and checks the tree and the proxy",
          "for sig in TERM KILL; do" in driver and 'after SIG$sig to the wrapper' in driver)
    ep = load("eg_egress_proxy_r1", ISO / "egress_proxy.py")
    import ipaddress
    for text, want in (("64:ff9b::7f00:1", False), ("2002:7f00:1::", False), ("::ffff:127.0.0.1", False),
                       ("64:ff9b:1::1", False), ("64:ff9b::808:808", True), ("104.18.32.47", True), ("10.0.0.1", False)):
        check(f"public address guard: {text} is {'public' if want else 'refused'}", ep.is_public(ipaddress.ip_address(text)) is want)
    setup = read(ROOT / "Setup" / "bootstrap" / "setup.ps1")
    gate = read(ROOT / "tools" / "release-gate.ps1")
    check("setup shows a skipped proof as INFO, never PASS",
          "if ($proof -and $proof.skipped) {" in setup and "'wsl-isolation' 'INFO' \"optional WSL isolation proof skipped" in setup
          and setup.find("$proof.skipped") < setup.find("elseif ($proof -and $proof.passed)"))
    check("the gate summary says skipped when the proof checked nothing", 'if($json.skipped -eq $true){$summary="skipped' in gate)


def test_proof_matches_properties() -> None:
    proof = read(ROOT / "Evals" / "test-wsl-isolation.ps1")
    names = re.findall(r"'([a-z_]+)'", proof[proof.find("$propertyNames = @("):proof.find(")", proof.find("$propertyNames = @("))])
    emitted = set(re.findall(r'p = "([a-z_]+)"', read(ISO / "proof" / "probe.py")))
    emitted |= set(re.findall(r"prop ([a-z_]+) ", read(ISO / "proof" / "driver.sh")))
    check("the proof lists seventeen properties", len(names) == 17, names)
    check("every property the proof reports is checked by the probe or the driver", set(names) <= emitted,
          sorted(set(names) - emitted))
    for word in ("failed_properties", "untested_properties", "missing_packages", "properties"):
        check(f"the proof report has {word}", f"{word} = " in proof)
    gate = read(ROOT / "tools" / "release-gate.ps1")
    check("the release gate row names failed and untested properties",
          "; failed: $(@($json.failed_properties) -join ', ')" in gate and "; untested: $(@($json.untested_properties) -join ', ')" in gate)
    setup = read(ROOT / "Setup" / "bootstrap" / "setup.ps1")
    check("setup records the new isolation type", "isolation = 'wsl-bubblewrap'" in setup)
    readme = read(ROOT / "Setup" / "README.md")
    check("Setup/README.md has the one-line install of bubblewrap and socat", "sudo apt-get install -y bubblewrap socat" in readme)


# --- static: the seccomp program -----------------------------------------------------------------------------

# What the design says the filter denies with EPERM, written here and not read from the module under test.
DENIED = ["io_uring_setup", "io_uring_enter", "io_uring_register", "ptrace", "process_vm_readv", "process_vm_writev",
          "unshare", "setns", "mount", "umount2", "pivot_root", "chroot", "open_tree", "move_mount", "fsopen", "fsconfig",
          "fsmount", "fspick", "mount_setattr", "open_tree_attr", "keyctl", "add_key", "request_key", "bpf", "userfaultfd",
          "perf_event_open", "kexec_load", "kexec_file_load", "init_module", "finit_module", "delete_module",
          "pidfd_getfd", "process_madvise", "syslog"]


def test_seccomp() -> None:
    sf = load("eg_seccomp_filter", ISO / "seccomp_filter.py")
    allow, eperm, enosys = sf.SECCOMP_RET_ALLOW, sf.SECCOMP_RET_ERRNO | 1, sf.SECCOMP_RET_ERRNO | 38

    def cases(arch: str) -> list[tuple[str, int, int, int, int]]:
        table = sf.ARCHES[arch]
        nr, audit = table["nr"], table["audit_arch"]
        read_nr = 0 if arch == "x86_64" else 63
        rows = [("read", read_nr, audit, 0, allow),
                ("socket(AF_UNIX)", nr["socket"], audit, 1, eperm), ("socket(AF_VSOCK)", nr["socket"], audit, 40, eperm),
                ("socket(AF_NETLINK)", nr["socket"], audit, 16, eperm), ("socket(AF_INET)", nr["socket"], audit, 2, allow),
                ("socket(AF_INET6)", nr["socket"], audit, 10, allow), ("socketpair(AF_UNIX)", nr["socketpair"], audit, 1, allow),
                ("socketpair(AF_INET)", nr["socketpair"], audit, 2, eperm),
                ("clone (fork flags)", nr["clone"], audit, 0x01200011, allow),
                ("clone (thread flags)", nr["clone"], audit, 0x003D0F00, allow),
                ("clone(CLONE_NEWUSER)", nr["clone"], audit, 0x10000011, eperm),
                ("clone(CLONE_NEWNET)", nr["clone"], audit, 0x40000011, eperm),
                ("clone(CLONE_NEWNS)", nr["clone"], audit, 0x00020011, eperm),
                ("clone3", nr["clone3"], audit, 0, enosys), ("another ABI (i386)", read_nr, 0x40000003, 0, eperm)]
        rows += [(name, nr[name], audit, 0, eperm) for name in DENIED]
        if table["x32"]:
            rows.append(("x32 syscall", 0x40000000, audit, 0, eperm))
        return rows

    for arch in ("x86_64", "aarch64"):
        program = sf.build(arch)
        wrong = [(name, hex(sf.simulate(program, n, a, arg))) for name, n, a, arg, want in cases(arch)
                 if sf.simulate(program, n, a, arg) != want]
        check(f"{arch}: every syscall case returns what the design says ({len(cases(arch))} cases)", not wrong, wrong)
        check(f"{arch}: the program fits in one sock_fprog", len(sf.pack(program)) == 8 * len(program) < 8 * 4096)
        # Control: a copy with the deny return turned into allow must fail the same cases (the check can fail).
        broken = [(c, jt, jf, allow if (c == sf.RET_K and k == eperm) else k) for c, jt, jf, k in program]
        caught = [name for name, n, a, arg, want in cases(arch) if want == eperm and sf.simulate(broken, n, a, arg) != want]
        check(f"{arch}: control, a filter that allows what it should deny is caught", len(caught) > 20, caught)
    for arch in ("x86_64", "aarch64"):
        table = sf.ARCHES[arch]
        relay = sf.build(arch, relay=True)
        got = {name: sf.simulate(relay, table["nr"][call], table["audit_arch"], arg) for name, call, arg in
               (("AF_UNIX", "socket", 1), ("AF_INET", "socket", 2), ("AF_VSOCK", "socket", 40), ("AF_NETLINK", "socket", 16),
                ("pidfd_getfd", "pidfd_getfd", 0), ("ptrace", "ptrace", 0), ("unshare", "unshare", 0))}
        want = {"AF_UNIX": allow, "AF_INET": allow, "AF_VSOCK": eperm, "AF_NETLINK": eperm, "pidfd_getfd": eperm,
                "ptrace": eperm, "unshare": eperm}
        check(f"{arch}: the relay's filter allows only the Unix socket beyond the command's filter", got == want,
              {k: hex(v) for k, v in got.items()})
    for arch, pins in (("x86_64", {"socket": 41, "clone": 56, "unshare": 272, "ptrace": 101, "io_uring_setup": 425, "pidfd_getfd": 438, "process_madvise": 440, "syslog": 103}),
                       ("aarch64", {"socket": 198, "clone": 220, "unshare": 97, "ptrace": 117, "io_uring_setup": 425, "pidfd_getfd": 438, "process_madvise": 440, "syslog": 116})):
        got = {k: sf.ARCHES[arch]["nr"][k] for k in pins}
        check(f"{arch}: syscall numbers match the kernel tables", got == pins, got)


# --- static: the egress proxy --------------------------------------------------------------------------------

def real_hello(server_name: str | None) -> bytes:
    """A real TLS ClientHello from Python's ssl module (records as sent on the wire)."""
    context = ssl.create_default_context()
    if server_name is None:
        context.check_hostname = False
        context.verify_mode = ssl.CERT_NONE
    incoming, outgoing = ssl.MemoryBIO(), ssl.MemoryBIO()
    tls = context.wrap_bio(incoming, outgoing, server_hostname=server_name)
    try:
        tls.do_handshake()
    except ssl.SSLWantReadError:
        pass
    return outgoing.read()


def crafted_hello(extensions: list[tuple[int, bytes]]) -> bytes:
    """A minimal ClientHello with the given extensions, for cases ssl will not produce (ECH, two names)."""
    ext = b"".join(struct.pack(">HH", t, len(d)) + d for t, d in extensions)
    body = b"\x03\x03" + bytes(32) + b"\x00" + b"\x00\x02\x13\x01" + b"\x01\x00" + struct.pack(">H", len(ext)) + ext
    handshake = b"\x01" + len(body).to_bytes(3, "big") + body
    return b"\x16\x03\x01" + struct.pack(">H", len(handshake)) + handshake


def sni_ext(*names: str) -> tuple[int, bytes]:
    items = b"".join(b"\x00" + struct.pack(">H", len(n)) + n.encode() for n in names)
    return 0, struct.pack(">H", len(items)) + items


def tunnel(port: int, host: str, hello: bytes, together: bool = False) -> tuple[bytes, bytes]:
    """CONNECT host:443, then send the ClientHello; return the proxy's answer head and what came back after."""
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        request = f"CONNECT {host}:443 HTTP/1.1\r\nHost: {host}:443\r\n\r\n".encode()
        sock.sendall(request + hello if together else request)
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = sock.recv(1)
            if not chunk:
                break
            head += chunk
        if not together:
            sock.sendall(hello)
        rest = b""
        try:
            while True:
                chunk = sock.recv(4096)
                if not chunk:
                    break
                rest += chunk
        except OSError:
            pass
        return head, rest


def http(port: int, request: bytes) -> bytes:
    with socket.create_connection(("127.0.0.1", port), timeout=10) as sock:
        sock.sendall(request)
        data = b""
        while b"\r\n\r\n" not in data:
            chunk = sock.recv(4096)
            if not chunk:
                break
            data += chunk
        return data


def test_proxy(work: Path) -> None:
    ep = load("eg_egress_proxy", ISO / "egress_proxy.py")
    entries = ep.load_allowlist(str(ISO / "network-allowlist.txt"))
    check("the default allowlist is exactly the three Codex hosts on 443",
          entries == [("api.openai.com", 443), ("chatgpt.com", 443), ("auth.openai.com", 443)], entries)
    rules = [("api.openai.com", 443), ("*.example.org", 443), ("git.example.net", 22), ("10.0.0.1", 443)]
    for host, port, want in (("api.openai.com", 443, True), ("API.OpenAI.com.", 443, True), ("api.openai.com", 80, False),
                             ("evil-api.openai.com", 443, False), ("a.example.org", 443, True), ("example.org", 443, False),
                             ("evilexample.org", 443, False),
                             ("x.a.example.org", 443, True), ("git.example.net", 22, True), ("git.example.net", 443, False),
                             ("10.0.0.1", 443, True), ("10.0.0.2", 443, False), ("chatgpt.com.evil.io", 443, False)):
        check(f"allowlist: {host}:{port} {'allowed' if want else 'refused'}", ep.allowed(rules, host, port) is want)
    for bad in ("a.*.com", "*", "http://x.com", "host:0", "host:99999", "::1"):
        path = work / "bad-allowlist.txt"
        path.write_text(bad + "\n", encoding="utf-8")
        try:
            ep.load_allowlist(str(path))
            check(f"allowlist entry {bad!r} is rejected", False)
        except ValueError:
            check(f"allowlist entry {bad!r} is rejected", True)

    # The ClientHello parser, on real hellos from Python's ssl and on crafted ones.
    check("SNI read from a real ClientHello", ep.hello_server_name(real_hello("allowed.example")) == "allowed.example")
    check("a real ClientHello without SNI reads as None", ep.hello_server_name(real_hello(None)) is None)
    for label, hello in (("Encrypted Client Hello", crafted_hello([sni_ext("allowed.example"), (0xFE0D, b"\x00")])),
                         ("two server names", crafted_hello([sni_ext("allowed.example", "evil.example")])),
                         ("a truncated hello", real_hello("allowed.example")[:60])):
        try:
            ep.hello_server_name(hello)
            check(f"a ClientHello with {label} is refused", False)
        except ep.HelloError:
            check(f"a ClientHello with {label} is refused", True)

    # Connect to the checked address, never by name: a resolver whose second answer differs (DNS rebinding).
    answers = [[(socket.AF_INET, ("203.0.113.7", 443))], [(socket.AF_INET, ("127.0.0.1", 443))]]
    asked, connected = [], []

    def resolver(host, port):
        asked.append(host)
        return answers[min(len(asked) - 1, 1)]

    def connector(family, sockaddr):
        connected.append(sockaddr)
        a, b = socket.socketpair()
        b.close()
        return a

    ep.connect_checked("allowed.example", 443, resolver, connector).close()
    check("the proxy resolves once and connects to exactly the address it checked",
          asked == ["allowed.example"] and connected == [("203.0.113.7", 443)], (asked, connected))

    # A fake upstream: answers CONNECT with 200 (as a chained proxy) or nothing (as a direct target), then echoes.
    upstream = socket.socket()
    upstream.bind(("127.0.0.1", 0))
    upstream.listen(5)
    seen = []

    def serve_upstream():
        while True:
            try:
                conn, _ = upstream.accept()
            except OSError:
                return
            head, rest = ep.read_head(conn)
            seen.append(head.split(b"\r\n", 1)[0])
            conn.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            data = rest or conn.recv(100)
            conn.sendall(b"echo:" + data[:5])
            conn.settimeout(0.5)
            try:
                while conn.recv(65536):
                    pass
            except OSError:
                pass
            conn.close()

    threading.Thread(target=serve_upstream, daemon=True).start()
    allowlist = work / "allow.txt"
    allowlist.write_text("allowed.example\nlocalhost\n", encoding="utf-8")
    direct = ep.make_server("tcp:127.0.0.1:0", ep.load_allowlist(str(allowlist)), None)
    chained = ep.make_server("tcp:127.0.0.1:0", ep.load_allowlist(str(allowlist)),
                             ("127.0.0.1", upstream.getsockname()[1], None))
    # The direct server's only way out is a stub: it records the checked address it was asked to connect to.
    direct_connects = []

    def direct_resolve(host, port):
        return [(socket.AF_INET, ("203.0.113.9", port))]

    def direct_connect(family, sockaddr):
        direct_connects.append(sockaddr)
        a, b = socket.socketpair()

        def echo():
            data = b.recv(5)
            b.sendall(b"echo:" + data)
            b.settimeout(0.5)   # read the rest of the hello before closing, so the close is not a reset
            try:
                while b.recv(65536):
                    pass
            except OSError:
                pass
            b.close()

        threading.Thread(target=echo, daemon=True).start()
        return a

    direct.resolve, direct.connect = direct_resolve, direct_connect
    for server in (direct, chained):
        threading.Thread(target=server.serve_forever, daemon=True).start()
    d_port, c_port = direct.server_address[1], chained.server_address[1]
    try:
        answer = http(d_port, b"CONNECT example.com:443 HTTP/1.1\r\nHost: example.com:443\r\n\r\n")
        check("a host not in the allowlist gets 403", answer.startswith(b"HTTP/1.1 403"), answer[:80])
        answer = http(d_port, b"GET http://allowed.example/ HTTP/1.1\r\nHost: allowed.example\r\n\r\n")
        check("plain HTTP is refused with 403 even for an allowed host", answer.startswith(b"HTTP/1.1 403"), answer[:80])
        # Domain fronting: CONNECT an allowed host, then a ClientHello for another one.
        before = len(direct_connects)
        head, rest = tunnel(d_port, "allowed.example", real_hello("evil.example"))
        check("a ClientHello whose SNI differs from the CONNECT host is refused (nothing leaves)",
              head.startswith(b"HTTP/1.1 200") and rest == b"" and len(direct_connects) == before, (head[:40], rest[:40]))
        head, rest = tunnel(d_port, "allowed.example", real_hello("localhost"))
        check("an SNI that is allowlisted but differs from the CONNECT host is refused (nothing leaves)",
              rest == b"" and len(direct_connects) == before, rest[:40])
        head, rest = tunnel(d_port, "allowed.example", real_hello(None))
        check("a ClientHello without SNI is refused (nothing leaves)", rest == b"" and len(direct_connects) == before,
              rest[:40])
        head, rest = tunnel(d_port, "allowed.example", b"GET / HTTP/1.1\r\nHost: evil.example\r\n\r\n")
        check("a tunnel that does not start with TLS is refused", rest == b"" and len(direct_connects) == before, rest[:40])
        head, rest = tunnel(d_port, "allowed.example", real_hello("allowed.example"))
        check("a matching SNI passes: the hello goes to the checked address and bytes come back",
              rest.startswith(b"echo:\x16\x03") and direct_connects[-1:] == [("203.0.113.9", 443)],
              (rest[:20], direct_connects[-1:]))
        head, rest = tunnel(d_port, "allowed.example", real_hello("allowed.example"), together=True)
        check("a ClientHello sent together with the CONNECT is kept and forwarded",
              rest.startswith(b"echo:\x16\x03"), rest[:20])
        seen_before = len(seen)
        head, rest = tunnel(c_port, "allowed.example", real_hello("evil.example"))
        check("through an upstream proxy a mismatched SNI is refused before the upstream is asked",
              rest == b"" and len(seen) == seen_before, (rest[:40], seen[seen_before:]))
        answer = http(c_port, b"CONNECT example.com:443 HTTP/1.1\r\n\r\n")
        check("through an upstream proxy the allowlist still applies first (403, upstream never asked)",
              answer.startswith(b"HTTP/1.1 403") and len(seen) == seen_before, answer[:80])
        head, rest = tunnel(c_port, "allowed.example", real_hello("allowed.example"))
        check("an allowed host with its own SNI is tunnelled through the upstream proxy",
              head.startswith(b"HTTP/1.1 200") and rest.startswith(b"echo:\x16\x03")
              and seen[-1:] == [b"CONNECT allowed.example:443 HTTP/1.1"], (head[:40], rest[:20], seen[-1:]))
    finally:
        for server in (direct, chained):
            server.shutdown()
            server.server_close()
        upstream.close()
    # The non-public guard, with the real resolver: localhost is allowlisted but resolves to this machine.
    real = ep.make_server("tcp:127.0.0.1:0", ep.load_allowlist(str(allowlist)), None)
    real.connect = direct_connect   # the real resolver and guard, a recording connector
    threading.Thread(target=real.serve_forever, daemon=True).start()
    try:
        before = len(direct_connects)
        head, rest = tunnel(real.server_address[1], "localhost", real_hello("localhost"))
        check("an allowlisted name that resolves to this machine is refused (non-public address)",
              rest == b"" and len(direct_connects) == before, (rest[:40], direct_connects[before:]))
    finally:
        real.shutdown()
        real.server_close()
    check("HTTPS_PROXY with credentials becomes a Basic Proxy-Authorization",
          ep.upstream_from_env({"HTTPS_PROXY": "http://u%40x:p@proxy.corp:8080"})
          == ("proxy.corp", 8080, "Basic dUB4OnA="))


# --- WSL or Linux ---------------------------------------------------------------------------------------------

def find_bash() -> str | None:
    if ON_WINDOWS:
        for tool in ("sh", "git"):
            found = shutil.which(tool)
            if not found:
                continue
            for folder in list(Path(found).resolve().parents)[:3]:
                for candidate in (folder / "usr" / "bin" / "bash.exe", folder / "bin" / "bash.exe"):
                    if candidate.is_file() and "system32" not in str(candidate).lower():
                        return str(candidate)
        return None
    return shutil.which("bash")


def linux_runner():
    """A function running a bash script file in WSL (Windows) or here (Linux), or None with a reason."""
    if ON_WINDOWS:
        if not shutil.which("wsl"):
            return None, "wsl is not available"
        env = dict(os.environ, WSL_UTF8="1")
        try:
            probe = subprocess.run(["wsl", "-e", "printenv", "WSL_DISTRO_NAME"], capture_output=True, timeout=120,
                                   stdin=subprocess.DEVNULL, env=env)
        except (OSError, subprocess.SubprocessError) as error:
            return None, f"wsl did not answer: {error}"
        if probe.returncode != 0 or not probe.stdout.strip():
            return None, "no usable WSL distribution"

        def to_linux(path: Path) -> str:
            done = subprocess.run(["wsl", "-e", "wslpath", "-a", "-u", str(path)], capture_output=True, timeout=120,
                                  stdin=subprocess.DEVNULL, env=env)
            return done.stdout.decode("utf-8").strip()

        def run(script: Path, *args: str, timeout: int = 300):
            return subprocess.run(["wsl", "-e", "timeout", str(timeout), "bash", to_linux(script), *args],
                                  capture_output=True, timeout=timeout + 60, stdin=subprocess.DEVNULL, env=env)
        return (run, to_linux), ""
    if sys.platform.startswith("linux") and shutil.which("bash"):
        def run(script: Path, *args: str, timeout: int = 300):
            return subprocess.run(["timeout", str(timeout), "bash", str(script), *args], capture_output=True,
                                  timeout=timeout + 60, stdin=subprocess.DEVNULL)
        return (run, str), ""
    return None, "neither Windows with WSL nor Linux"


LIVE = r"""#!/usr/bin/env bash
set -u
iso="$1"; out="$2"
w="$(mktemp -d /tmp/eg-sandbox-suite.XXXXXX)"
trap 'rm -rf -- "$w"' EXIT
mkdir -p "$w/ws/.git" "$w/ws/nested/.git" "$w/fake" "$w/nodeps" "$w/h" "$w/prov/bin"
# The workspace guard: each of these must be refused with exit 64 before anything runs.
for case in "root:/" "home:$w/h" "above_home:$w" "mnt:/mnt" "drive:/mnt/c" "docker:/Docker/host" "provider:$w/prov"; do
  label="${case%%:*}"; target="${case#*:}"
  [ -d "$target" ] || { echo "guard_$label=absent"; continue; }
  HOME="$w/h" AGENTIC_PROVIDER_SOURCE="$w/prov" timeout 60 bash "$iso/wsl-sandbox.sh" "$target" true >/dev/null 2>&1
  echo "guard_$label=$?"
done
bash "$iso/wsl-sandbox.sh" >/dev/null 2>&1; echo "usage=$?"
bash "$iso/wsl-sandbox.sh" "$w/missing" true >/dev/null 2>&1; echo "missing_workspace=$?"
for tool in realpath dirname; do ln -s "$(command -v "$tool")" "$w/nodeps/$tool"; done
msg="$(env PATH="$w/nodeps" /bin/bash "$iso/wsl-sandbox.sh" "$w/ws" true 2>&1)"; echo "nodeps=$? $msg"
# A stand-in bwrap: answers the smoke run and --help, writes the real command line, exits 5.
cat > "$w/fake/bwrap" <<'X'
#!/bin/sh
[ "$1" = "--help" ] && { echo "  --disable-userns"; echo "  --clearenv"; exit 0; }
[ "$#" -lt 12 ] && exit 0
for a in "$@"; do printf '%s\n' "$a"; done > "$BWRAP_DUMP"
[ -n "${FAKE_MAKE_GIT:-}" ] && mkdir -p "$FAKE_MAKE_GIT"
exit 5
X
printf '#!/bin/sh\nexit 0\n' > "$w/fake/socat"
chmod 755 "$w/fake/bwrap" "$w/fake/socat"
stale="$(mktemp -d /tmp/agentic-sandbox.XXXXXX)"; echo 4194303 > "$stale/wrapper.pid"
alive="$(mktemp -d /tmp/agentic-sandbox.XXXXXX)"; echo $$ > "$alive/wrapper.pid"
BWRAP_DUMP="$out" FAKE_MAKE_GIT="$w/ws/sub/.git" PATH="$w/fake:$PATH" AGENTIC_MODEL=m1 AGENTIC_API_TOKEN=t EG_SUITE_SECRET=x bash "$iso/wsl-sandbox.sh" "$w/ws" echo hi >/dev/null 2>"$w/main.err"; echo "fake_exit=$?"
[ -e "$stale" ] && echo "stale_left=yes" || echo "stale_left=no"
[ -e "$alive" ] && echo "alive_kept=yes" || echo "alive_kept=no"
rm -rf -- "$stale" "$alive"
[ -e "$w/ws/sub/.git" ] && echo "sub_git=left" || echo "sub_git=gone"
[ -d "$w/ws/sub/.git.sandbox-created" ] && echo "sub_renamed=yes" || echo "sub_renamed=no"
echo "covers_left=$(ls -A "$w/ws" | grep -cE '^[.](codex|agents|vscode)$')"
echo "token_notice=$(grep -c 'not passing AGENTIC_API_TOKEN' "$w/main.err")"
mkdir -p "$w/gws"; printf 'gitdir: /nonexistent\n' > "$w/gws/.git"
BWRAP_DUMP="$out.gitfile" PATH="$w/fake:$PATH" bash "$iso/wsl-sandbox.sh" "$w/gws" true >/dev/null 2>&1; echo "gitfile_exit=$?"
echo "gitfile_ws=$w/gws"
# A socat shim under the home folder (as uv or pipx install them) must be refused, not run inside.
mkdir -p "$w/h/bin" "$w/prov/bin"; cp "$w/fake/socat" "$w/h/bin/socat"
msg="$(HOME="$w/h" AGENTIC_PROVIDER_SOURCE="$w/prov" BWRAP_DUMP="$w/shim-args" PATH="$w/h/bin:$w/fake:$PATH" timeout 60 bash "$iso/wsl-sandbox.sh" "$w/ws" true 2>&1)"; echo "homeshim=$? $msg"
run_tmp="$(grep -m1 '^/tmp/agentic-sandbox\.[^/]*/tmp$' "$out" 2>/dev/null)"
if [ -n "$run_tmp" ]; then [ -e "${run_tmp%/tmp}" ] && echo "run_folder_left=yes" || echo "run_folder_left=no"; fi
echo "workspace=$w/ws"; echo "home=$HOME"
winmounts="$(awk '$3=="drvfs"||$3=="9p"||$3=="virtiofs"{print $2}' /proc/mounts | tr '\n' ' ')"; echo "winmounts=$winmounts"
python3 -I -B "$iso/seccomp_filter.py" exec -- python3 -I -B -c '
import socket
def t(f):
    try: socket.socket(f, socket.SOCK_STREAM).close(); return "ok"
    except OSError as e: return str(e.errno)
print("seccomp_unix=" + t(1) + " seccomp_inet=" + t(2) + " status=" + [l.split()[1] for l in open("/proc/self/status") if l.startswith("Seccomp:")][0])
'
for t in bwrap socat; do command -v "$t" >/dev/null || echo "missing=$t"; done
"""


def test_live(work: Path) -> None:
    runner, reason = linux_runner()
    if not runner:
        SKIP.append(f"{reason}: the WSL/Linux checks (exit codes, fail-closed refusal, the bwrap command line, the "
                    "seccomp filter installed for real) did not run")
        return
    run, to_linux = runner
    script = work / "live.sh"
    script.write_bytes(LIVE.encode("utf-8"))
    dump = work / "bwrap-args.txt"
    done = run(script, to_linux(ISO), to_linux(dump))
    out = done.stdout.decode("utf-8", "replace")
    values = dict(line.split("=", 1) for line in out.splitlines() if "=" in line and not line.startswith(" "))
    check("no arguments: usage, exit 64", values.get("usage") == "64", out[-300:])
    check("a missing workspace: exit 66", values.get("missing_workspace") == "66")
    for label in ("root", "home", "above_home", "mnt", "drive", "docker", "provider"):
        got = values.get(f"guard_{label}")
        if got == "absent":
            SKIP.append(f"workspace guard case {label}: its folder does not exist here")
            continue
        check(f"the workspace guard refuses {label} (exit 64)", got == "64", got)
    check("a stale run folder (its wrapper gone) is removed at the next start; a live one is kept",
          values.get("stale_left") == "no" and values.get("alive_kept") == "yes", (values.get("stale_left"), values.get("alive_kept")))
    check("a .git the command made in a subfolder is renamed away at exit",
          values.get("sub_git") == "gone" and values.get("sub_renamed") == "yes", (values.get("sub_git"), values.get("sub_renamed")))
    check("the .codex, .agents and .vscode covers are removed from the workspace at exit", values.get("covers_left") == "0",
          values.get("covers_left"))
    check("an AGENTIC_* variable named like a secret is not passed in, and that is said on stderr",
          values.get("token_notice") == "1", values.get("token_notice"))
    check("a socat shim under the home folder is refused (exit 69), never run inside",
          values.get("homeshim", "").startswith("69 ") and "socat" in values.get("homeshim", ""), values.get("homeshim"))
    check("bubblewrap, socat and python3 absent: exit 69 naming the install line",
          values.get("nodeps", "").startswith("69 ") and "sudo apt-get install -y bubblewrap" in values.get("nodeps", ""),
          values.get("nodeps"))
    check("the seccomp filter installs for real: Unix socket EPERM, TCP socket allowed, Seccomp 2",
          "seccomp_unix=1 seccomp_inet=ok status=2" in out, out[-400:])
    args = dump.read_text(encoding="utf-8").splitlines() if dump.exists() else []
    check("the stand-in bwrap got a command line and its exit code came back", values.get("fake_exit") == "5" and args,
          values.get("fake_exit"))
    check("the run's private folder is removed afterwards", values.get("run_folder_left") == "no", values.get("run_folder_left"))
    if args:
        for flag in ("--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-net", "--die-with-parent",
                     "--new-session", "--disable-userns", "--clearenv"):
            check(f"the bwrap command line has {flag}", flag in args)
        check("--cap-drop ALL is on the command line", ("--cap-drop", "ALL") in list(zip(args, args[1:])))
        pairs = list(zip(args, args[1:], args[2:]))
        binds = [(a, b, c) for a, b, c in pairs if a in ("--bind", "--ro-bind")]
        ws, home = values.get("workspace", "?"), values.get("home", "?")
        check("the workspace is bound read-write and its .git read-only",
              ("--bind", ws, ws) in binds and ("--ro-bind", f"{ws}/.git", f"{ws}/.git") in binds)
        rw = sorted({c for a, b, c in binds if a == "--bind"})
        check("read-write binds: only /tmp (private), the private home and the workspace", rw == sorted({"/tmp", home, ws}), rw)
        check("the private home comes from the run folder, not the real home",
              any(a == "--bind" and b.startswith("/tmp/agentic-sandbox.") and c == home for a, b, c in binds))
        check("nothing under the real home is bound except the provider's bin and lib",
              all(not b.startswith(home + "/") or re.search(r"/(bin|lib)$", b) for a, b, c in binds))
        wins = [m for m in values.get("winmounts", "").split() if m]
        exposed = [m for m in wins if any(b == m or b.startswith(m + "/") for a, b, c in binds) and m != ws]
        check("no Windows mount of the host is a bind source", not exposed, exposed)
        if ON_WINDOWS:
            check("/usr/lib/wsl is covered by an empty read-only tmpfs",
                  any(a == "--tmpfs" and b == "/usr/lib/wsl" for a, b in zip(args, args[1:]))
                  and any(a == "--remount-ro" and b == "/usr/lib/wsl" for a, b in zip(args, args[1:])))
        triples = list(zip(args, args[1:], args[2:]))
        for name in (".codex", ".agents", ".vscode"):
            cover = [(a, b, c) for a, b, c in triples if a == "--ro-bind" and c == f"{ws}/{name}"]
            check(f"a missing {name} gets a read-only cover (so it cannot be created)",
                  len(cover) == 1 and cover[0][1].endswith("/empty"), cover)
        check("an existing nested .git is bound read only", ("--ro-bind", f"{ws}/nested/.git", f"{ws}/nested/.git") in triples)
        check("host data under /var is hidden (/var/log, /var/lib)",
              ("--tmpfs", "/var/log") in list(zip(args, args[1:])) and ("--tmpfs", "/var/lib") in list(zip(args, args[1:])))
        setenv = {args[i + 1]: args[i + 2] for i, a in enumerate(args[:-2]) if a == "--setenv"}
        check("a variable named like a secret is not set inside", "AGENTIC_API_TOKEN" not in setenv)
        check("the environment is cleared and only AGENTIC_* passes from the caller",
              "--clearenv" in args and setenv.get("AGENTIC_MODEL") == "m1" and "EG_SUITE_SECRET" not in setenv)
        check("the proxy variables point at the in-sandbox relay", setenv.get("HTTPS_PROXY") == "http://127.0.0.1:3128")
        check("the command runs through the inner script (relay, then seccomp)",
              args[-4:] == ["bash", "/run/agentic-sandbox/wsl-sandbox-inner.sh", "echo", "hi"], args[-4:])
    gitfile = Path(str(dump) + ".gitfile")
    gargs = gitfile.read_text(encoding="utf-8").splitlines() if gitfile.exists() else []
    gws = values.get("gitfile_ws", "?")
    check("a .git that is a file (a worktree's gitdir pointer) is bound read only",
          ("--ro-bind", f"{gws}/.git", f"{gws}/.git") in list(zip(gargs, gargs[1:], gargs[2:])), gargs[-8:])
    missing = [line.split("=", 1)[1] for line in out.splitlines() if line.startswith("missing=")]
    if missing:
        SKIP.append(f"{' and '.join('bubblewrap' if m == 'bwrap' else m for m in missing)} not installed here: the live "
                    "isolation proof (Evals/test-wsl-isolation.ps1) cannot run; install with sudo apt-get install -y bubblewrap socat")


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    work = Path(tempfile.mkdtemp(prefix="eg-org-sandbox-"))
    try:
        test_scripts()
        test_proof_matches_properties()
        test_review1_static()
        test_seccomp()
        test_proxy(work)
        test_live(work)
    finally:
        shutil.rmtree(work, ignore_errors=True)
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for reason in SKIP:
        print(f"SKIP: {reason}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
