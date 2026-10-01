"""Put each bug back in a scratch COPY of the sandbox files and check test_org_sandbox.py catches it.

The real checkout is only read. Each mutation gets its own copy under <scratch>/sbx/mut/<id>.
"""
import concurrent.futures
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(sys.argv[1])
BASE = Path(__file__).resolve().parent / "mut"
FILES = ["awbp/tests/test_org_sandbox.py", "Evals/test-wsl-isolation.ps1", "tools/release-gate.ps1",
         "Setup/bootstrap/setup.ps1", "Setup/README.md",
         "Evals/adapters/providers/invoke-codex-wsl.ps1",
         "awbp/tests/test_org_promotion_gate.py", "tools/_python.ps1",
         "tools/promote-candidate.ps1", "tools/doctor.ps1"]
S, SC, EP, IN = "Evals/isolation/wsl-sandbox.sh", "Evals/isolation/seccomp_filter.py", "Evals/isolation/egress_proxy.py", "Evals/isolation/wsl-sandbox-inner.sh"
MUTATIONS_ALL = [
    ("no-unshare-net", S, "--unshare-uts --unshare-net ", "--unshare-uts ", "command line has --unshare-net"),
    ("git-writable", S, '[[ -e "$workspace/.git" ]] && args+=(--ro-bind "$workspace/.git" "$workspace/.git")', ":", "its .git read-only"),
    ("home-bound", S, "for name in usr etc opt var sys", "for name in home usr etc opt var sys", "only system folders"),
    ("no-fail-closed", S, 'unavailable "${missing[*]} not installed. Install with: sudo apt-get install -y ${missing[*]}"', ":", "absent: exit 69"),
    ("env-leak", S, "compgen -e | grep '^AGENTIC_'", "compgen -e | grep '^'", "only AGENTIC_* passes"),
    ("drvfs-only", S, "case \"$fstype\" in drvfs|9p|virtiofs) ;;", "case \"$fstype\" in drvfs) ;;", "Windows mounts of every kind"),
    ("no-wsl-mask", S, "if [[ -d /usr/lib/wsl ]]; then args+=(--tmpfs /usr/lib/wsl --remount-ro /usr/lib/wsl); masked+=(/usr/lib/wsl); fi", ":", "/usr/lib/wsl is covered"),
    ("real-home", S, 'args+=(--bind "$root/home" "$HOME"', 'args+=(--bind "$HOME" "$HOME"', "private home comes from the run folder"),
    ("unshare-fallback", S, "bwrap_help=", "unshare --user --map-root-user true; bwrap_help=", "no unshare fallback"),
    ("keep-run-folder", S, 'rm -rf -- "$root"', ":", "private folder is removed"),
    ("exit-zero", S, 'bwrap_pid=""\nexit "$status"\n', 'bwrap_pid=""\nexit 0\n', "exit code came back"),
    ("no-filter", IN, 'exec python3 -I -B "$dir/seccomp_filter.py" exec -- "$@"', 'exec "$@"', "starts socat before it installs the filter"),
    ("allow-unix", SC, 'ins(JEQ_K, AF_INET6, "allow", "deny")', 'ins(JEQ_K, AF_INET6, "allow", 0)\n    ins(JEQ_K, AF_UNIX, "allow", "deny")', "socket(AF_UNIX)"),
    ("allow-io-uring", SC, 'DENIED = ["io_uring_setup", ', "DENIED = [", "every syscall case"),
    ("no-arch-check", SC, 'ins(JEQ_K, table["audit_arch"], 0, "deny")', 'ins(JEQ_K, table["audit_arch"], 0, 0)', "every syscall case"),
    ("proxy-allow-all", EP, "    host = normalize_host(host)\n    for entry_host", "    return True\n    host = normalize_host(host)\n    for entry_host", "not in the allowlist gets 403"),
    ("proxy-private-ok", EP, "if not address.is_global:", "if False:", "resolves to this machine is refused"),
    ("proxy-plain-http", EP, 'parts[0].upper() != "CONNECT"', "False", "plain HTTP is refused"),
    ("allowlist-extra", "Evals/isolation/network-allowlist.txt", "auth.openai.com\n", "auth.openai.com\nexample.com\n", "exactly the three Codex hosts"),
    ("proof-drops-property", "Evals/test-wsl-isolation.ps1", ", 'exit_code_passthrough'", "", "fifteen properties"),
    ("gate-no-names", "tools/release-gate.ps1", "; failed: $(@($json.failed_properties)", "; failed: $(@($json.nothing)", "names failed and untested"),
    ("codex-own-sandbox", "Evals/isolation/codex-run-inner.sh", "  --dangerously-bypass-approvals-and-sandbox --json", "  --sandbox workspace-write --json", "does not start Codex's own sandbox"),
    ("readme-no-install", "Setup/README.md", "sudo apt-get install -y bubblewrap socat", "sudo apt install bubblewrap", "one-line install"),
    ("h1-sni-unchecked", EP, "if normalize_host(sni) != host:", "if False:", "SNI differs from the CONNECT host is refused"),
    ("h1-sni-missing-ok", EP, "sni = hello_server_name(hello)", "sni = hello_server_name(hello) or host", "without SNI is refused"),
    ("h1-ech-ok", EP, "if ext_type == ECH_EXTENSION:", "if False:", "Encrypted Client Hello is refused"),
    ("h1-connect-by-name", EP, "return connect(family, sockaddr)", "return connect(family, (host, port))", "connects to exactly the address it checked"),
    ("h1-resolve-twice", EP, "    for family, sockaddr in resolve(host, port):", "    resolve(host, port)\n    for family, sockaddr in resolve(host, port):", "resolves once"),
    ("h2-relay-descendant", IN, '( "$python_bin" -I -B "$dir/seccomp_filter.py" exec --relay -- ', '"$python_bin" -I -B "$dir/seccomp_filter.py" exec --relay -- ', "not a descendant"),
    ("h2-relay-unfiltered", IN, "exec --relay -- ", "exec -- ", "own filter (--relay)"),
    ("h2-pidfd-getfd", SC, '"pidfd_getfd", "process_madvise", "syslog"]', '"process_madvise", "syslog"]', "every syscall case"),
    ("h2-process-madvise", SC, '"pidfd_getfd", "process_madvise", "syslog"]', '"pidfd_getfd", "syslog"]', "every syscall case"),
    ("h2-relay-unix-in-command", SC, "    if relay:\n        ins(JEQ_K, AF_UNIX", "    if True:\n        ins(JEQ_K, AF_UNIX", "every syscall case"),
    ("h2-launcher-in-workspace", "Evals/adapters/providers/invoke-codex-wsl.ps1", "'bash','/run/agentic-sandbox/codex-run-inner.sh'", "'bash','.agentic/codex-run-inner.sh'", "runs from the read-only run folder"),
    ("h2-launcher-not-copied", S, '"$here/seccomp_filter.py" "$here/codex-run-inner.sh" "$root/run/"', '"$here/seccomp_filter.py" "$root/run/"', "copied into the read-only run folder"),
    ("h2-python-by-path", IN, 'exec "$python_bin" -I -B', "exec python3 -I -B", "absolute paths resolved outside"),
    ("h2-home-shim-ok", S, '  [[ -n "${HOME:-}" && "$found" == "$HOME"/* ]] && return 1\n', "", "shim under the home folder is refused"),
]
sys.path.insert(0, str(Path(__file__).resolve().parent))
from mutations_med import MED
MUTATIONS_ALL += MED
from mutations_r2 import R2
MUTATIONS_ALL += R2
from mutations_r3 import R3
MUTATIONS_ALL += R3
ONLY = sys.argv[2:]
MUTATIONS = [m for m in MUTATIONS_ALL if not ONLY or m[0] in ONLY]


def run(mutation):
    ident, rel, old, new, expect, *rest = mutation
    test = rest[0] if rest else "awbp/tests/test_org_sandbox.py"
    work = BASE / ident
    if work.exists():
        shutil.rmtree(work)
    for f in FILES:
        (work / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(REPO / f, work / f)
    shutil.copytree(REPO / "Evals" / "isolation", work / "Evals" / "isolation",
                    ignore=shutil.ignore_patterns("__pycache__"))
    target = work / rel
    text = target.read_bytes().decode("utf-8")
    if text.count(old) != 1:
        return ident, "BAD-MUTATION", f"{old!r} found {text.count(old)} times", []
    target.write_bytes(text.replace(old, new).encode("utf-8"))
    done = subprocess.run([sys.executable, "-B", str(work / test)], capture_output=True,
                          timeout=900)
    out = done.stdout.decode("utf-8", "replace")
    fails = [l for l in out.splitlines() if l.startswith("  FAIL")]
    caught = any(expect in l for l in fails)
    return ident, "CAUGHT" if caught and done.returncode == 1 else "MISSED", expect, fails


def main():
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        results = list(pool.map(run, MUTATIONS))
    for ident, verdict, expect, fails in results:
        print(f"{verdict:13} {ident:22} expects '{expect}'  ({len(fails)} FAIL lines)")
    (BASE / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    return 0 if all(r[1] == "CAUGHT" for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
