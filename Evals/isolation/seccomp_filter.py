"""Seccomp filter for the Earned Green WSL/Linux agent sandbox (Evals/isolation/wsl-sandbox.sh).

Run inside the sandbox, after the network bridge has started:

    python3 -I -B seccomp_filter.py exec -- COMMAND [ARG...]

installs the filter on this process (no_new_privs first) and replaces the process with COMMAND, so the
command and every process it starts carry the filter; nothing can remove it. If the filter cannot be
installed the command is not started (exit 70).

    python3 -I -B seccomp_filter.py exec --relay -- socat ...

is the relay's variant: the same filter, except that it may also make AF_UNIX sockets (its one way to the proxy).

    python3 -I -B seccomp_filter.py check

only reports whether this kernel and architecture can take the filter (exit 0) or why not (exit 70).

What it blocks (EPERM unless noted), following what the two vendors document or ship:
  * socket() of any family except AF_INET and AF_INET6: no Unix domain sockets (Claude Code's
    sandbox-runtime blocks socket(AF_UNIX)), no AF_VSOCK (Codex: in WSL2 a VM socket reaches the
    Windows interop service even when /run/WSL is hidden), no netlink or packet sockets (Codex's
    proxy-routed mode allows only AF_INET and AF_INET6). The only way out is TCP to the loopback
    bridge, which leads to the allowlisting proxy.
  * socketpair() of any family except AF_UNIX (Codex): a connected pair reaches nothing outside.
  * io_uring_setup, io_uring_enter, io_uring_register (both vendors: io_uring can open sockets
    without the socket() syscall).
  * ptrace, process_vm_readv, process_vm_writev (Codex), and pidfd_getfd and process_madvise, the same
    reach into another process by another door. Writes to /proc/<pid>/mem cannot be told apart by a filter
    (open() sees no path); the relay is kept out of the command's process tree instead (see wsl-sandbox-inner.sh).
  * syslog (the kernel log).
  * unshare, setns, and clone() with any namespace flag; clone3 returns ENOSYS so libc falls back to
    clone(), whose flags a filter can read. No new user, mount, network or other namespace inside.
  * mount, umount2, pivot_root, chroot and the new mount API (open_tree, move_mount, fsopen, fsconfig,
    fsmount, fspick, mount_setattr, open_tree_attr).
  * keyctl, add_key, request_key: the kernel keyrings are per user, not per namespace, so they could
    hold the owner's secrets.
  * bpf, userfaultfd, perf_event_open, kexec_load, kexec_file_load, init_module, finit_module,
    delete_module.
  * any syscall of another ABI (32-bit x86 through int 0x80, x32), whose numbers differ.

Syscall numbers are from the Linux kernel's own tables (arch/x86/entry/syscalls/syscall_64.tbl and
include/uapi/asm-generic/unistd.h, read 2026-09-30). Python standard library only.
"""
from __future__ import annotations

import ctypes
import os
import platform
import struct
import sys

# --- constants --------------------------------------------------------------------------------------------

AF_UNIX, AF_INET, AF_INET6 = 1, 2, 10
EPERM, ENOSYS = 1, 38
SECCOMP_RET_KILL_PROCESS = 0x80000000
SECCOMP_RET_ERRNO = 0x00050000
SECCOMP_RET_ALLOW = 0x7FFF0000
SECCOMP_RET_DATA = 0x0000FFFF
PR_SET_NO_NEW_PRIVS, PR_GET_NO_NEW_PRIVS, PR_SET_SECCOMP, SECCOMP_MODE_FILTER = 38, 39, 22, 2
X32_SYSCALL_BIT = 0x40000000
# CLONE_NEWNS | CLONE_NEWCGROUP | CLONE_NEWUTS | CLONE_NEWIPC | CLONE_NEWUSER | CLONE_NEWPID | CLONE_NEWNET.
# (CLONE_NEWTIME, 0x80, shares its bit with the exit signal in clone() and only works through clone3 or unshare.)
CLONE_NAMESPACE_FLAGS = 0x7E020000

# struct seccomp_data: int nr; __u32 arch; __u64 instruction_pointer; __u64 args[6]. Little endian on both
# supported architectures, so the low 32 bits of args[0] are at offset 16.
OFF_NR, OFF_ARCH, OFF_ARG0_LO = 0, 4, 16

# Classic BPF opcodes.
LD_W_ABS = 0x20
JEQ_K, JGE_K, JSET_K = 0x15, 0x35, 0x45
RET_K = 0x06

DENIED = ["io_uring_setup", "io_uring_enter", "io_uring_register", "ptrace", "process_vm_readv",
          "process_vm_writev", "unshare", "setns", "mount", "umount2", "pivot_root", "chroot", "open_tree",
          "move_mount", "fsopen", "fsconfig", "fsmount", "fspick", "mount_setattr", "open_tree_attr", "keyctl",
          "add_key", "request_key", "bpf", "userfaultfd", "perf_event_open", "kexec_load", "kexec_file_load",
          "init_module", "finit_module", "delete_module", "pidfd_getfd", "process_madvise", "syslog"]

ARCHES = {
    "x86_64": {
        "audit_arch": 0xC000003E, "x32": True,
        "nr": {"socket": 41, "socketpair": 53, "clone": 56, "clone3": 435, "ptrace": 101, "process_vm_readv": 310,
               "process_vm_writev": 311, "io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427,
               "unshare": 272, "setns": 308, "mount": 165, "umount2": 166, "pivot_root": 155, "chroot": 161,
               "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsconfig": 431, "fsmount": 432, "fspick": 433,
               "mount_setattr": 442, "open_tree_attr": 467, "keyctl": 250, "add_key": 248, "request_key": 249,
               "bpf": 321, "userfaultfd": 323, "perf_event_open": 298, "kexec_load": 246, "kexec_file_load": 320,
               "init_module": 175, "finit_module": 313, "delete_module": 176, "pidfd_getfd": 438,
               "process_madvise": 440, "syslog": 103},
    },
    "aarch64": {
        "audit_arch": 0xC00000B7, "x32": False,
        "nr": {"socket": 198, "socketpair": 199, "clone": 220, "clone3": 435, "ptrace": 117, "process_vm_readv": 270,
               "process_vm_writev": 271, "io_uring_setup": 425, "io_uring_enter": 426, "io_uring_register": 427,
               "unshare": 97, "setns": 268, "mount": 40, "umount2": 39, "pivot_root": 41, "chroot": 51,
               "open_tree": 428, "move_mount": 429, "fsopen": 430, "fsconfig": 431, "fsmount": 432, "fspick": 433,
               "mount_setattr": 442, "open_tree_attr": 467, "keyctl": 219, "add_key": 217, "request_key": 218,
               "bpf": 280, "userfaultfd": 282, "perf_event_open": 241, "kexec_load": 104, "kexec_file_load": 294,
               "init_module": 105, "finit_module": 273, "delete_module": 106, "pidfd_getfd": 438,
               "process_madvise": 440, "syslog": 116},
    },
}
ARCH_ALIASES = {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64", "aarch64": "aarch64"}


class FilterError(Exception):
    pass


def native_arch() -> str:
    machine = platform.machine().lower()
    if machine not in ARCH_ALIASES:
        raise FilterError(f"unsupported CPU architecture {machine!r}: the sandbox filter exists for x86_64 and aarch64")
    return ARCH_ALIASES[machine]


# --- the program ------------------------------------------------------------------------------------------

def build(arch: str, relay: bool = False) -> list[tuple[int, int, int, int]]:
    """The filter as (code, jt, jf, k) instructions. Jumps are resolved from labels, so no offset is hand-written.

    relay=True is the filter of the in-sandbox socat relay: the same, except that socket() may also make the
    AF_UNIX socket the relay needs to reach the proxy (never AF_VSOCK, netlink or packet sockets)."""
    table = ARCHES[arch]
    nr = table["nr"]
    prog: list[tuple] = []   # (code, jt_label_or_0, jf_label_or_0, k) or ("label", name)

    def ins(code, k, jt=0, jf=0):
        prog.append((code, jt, jf, k))

    def label(name):
        prog.append(("label", name))

    ret_deny = SECCOMP_RET_ERRNO | EPERM
    ins(LD_W_ABS, OFF_ARCH)
    ins(JEQ_K, table["audit_arch"], 0, "deny")                  # another ABI: deny
    ins(LD_W_ABS, OFF_NR)
    if table["x32"]:
        ins(JGE_K, X32_SYSCALL_BIT, "deny", 0)                     # x32 numbers: deny
    for name in DENIED:
        ins(JEQ_K, nr[name], "deny", 0)
    ins(JEQ_K, nr["clone3"], "enosys", 0)
    ins(JEQ_K, nr["socket"], "socket", 0)
    ins(JEQ_K, nr["socketpair"], "socketpair", 0)
    ins(JEQ_K, nr["clone"], "clone", 0)
    ins(RET_K, SECCOMP_RET_ALLOW)
    label("socket")
    ins(LD_W_ABS, OFF_ARG0_LO)
    ins(JEQ_K, AF_INET, "allow", 0)
    if relay:
        ins(JEQ_K, AF_UNIX, "allow", 0)
    ins(JEQ_K, AF_INET6, "allow", "deny")
    label("socketpair")
    ins(LD_W_ABS, OFF_ARG0_LO)
    ins(JEQ_K, AF_UNIX, "allow", "deny")
    label("clone")
    ins(LD_W_ABS, OFF_ARG0_LO)
    ins(JSET_K, CLONE_NAMESPACE_FLAGS, "deny", "allow")
    label("allow")
    ins(RET_K, SECCOMP_RET_ALLOW)
    label("deny")
    ins(RET_K, ret_deny)
    label("enosys")
    ins(RET_K, SECCOMP_RET_ERRNO | ENOSYS)

    positions, index = {}, 0
    for item in prog:
        if item[0] == "label":
            positions[item[1]] = index
        else:
            index += 1
    out, index = [], 0
    for item in prog:
        if item[0] == "label":
            continue
        code, jt, jf, k = item

        def offset(target):
            if target == 0:
                return 0
            rel = positions[target] - index - 1
            if not 0 <= rel <= 255:
                raise FilterError(f"jump to {target} out of range ({rel})")
            return rel

        out.append((code, offset(jt), offset(jf), k))
        index += 1
    return out


def simulate(program: list[tuple[int, int, int, int]], nr: int, arch: int, arg0: int = 0) -> int:
    """Run the program on one seccomp_data (for tests): returns the SECCOMP_RET_* value."""
    data = struct.pack("<iIQ6Q", nr, arch, 0, arg0, 0, 0, 0, 0, 0)
    acc, pc = 0, 0
    while True:
        code, jt, jf, k = program[pc]
        if code == LD_W_ABS:
            acc = struct.unpack_from("<I", data, k)[0]
            pc += 1
        elif code in (JEQ_K, JGE_K, JSET_K):
            hit = acc == k if code == JEQ_K else acc >= k if code == JGE_K else bool(acc & k)
            pc += 1 + (jt if hit else jf)
        elif code == RET_K:
            return k
        else:
            raise FilterError(f"unknown opcode {code:#x}")


def pack(program: list[tuple[int, int, int, int]]) -> bytes:
    return b"".join(struct.pack("=HBBI", *instruction) for instruction in program)


# --- installing it ----------------------------------------------------------------------------------------

class SockFprog(ctypes.Structure):
    _fields_ = [("len", ctypes.c_ushort), ("filter", ctypes.c_void_p)]


def _libc():
    if not sys.platform.startswith("linux"):
        raise FilterError("seccomp exists only on Linux (run this inside WSL2 or Linux)")
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    return libc


def kernel_supports_filters() -> bool:
    try:
        with open("/proc/self/status", encoding="ascii", errors="replace") as handle:
            return any(line.startswith("Seccomp:") for line in handle)
    except OSError:
        return False


def install(arch: str, relay: bool = False) -> None:
    if not kernel_supports_filters():
        raise FilterError("this kernel has no seccomp filter support (CONFIG_SECCOMP_FILTER): /proc/self/status has no Seccomp line")
    libc = _libc()
    blob = pack(build(arch, relay))
    buffer = ctypes.create_string_buffer(blob, len(blob))
    fprog = SockFprog(len(blob) // 8, ctypes.cast(buffer, ctypes.c_void_p))
    if libc.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) != 0:
        raise FilterError(f"prctl(PR_SET_NO_NEW_PRIVS) failed: {os.strerror(ctypes.get_errno())}")
    if libc.prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, ctypes.addressof(fprog), 0, 0) != 0:
        raise FilterError(f"prctl(PR_SET_SECCOMP) failed: {os.strerror(ctypes.get_errno())}")


def main(argv: list[str]) -> int:
    if argv[:1] == ["check"]:
        try:
            arch = native_arch()
            _libc()
            if not kernel_supports_filters():
                raise FilterError("this kernel has no seccomp filter support (CONFIG_SECCOMP_FILTER)")
            build(arch)
        except FilterError as error:
            print(f"seccomp: {error}", file=sys.stderr)
            return 70
        print(f"seccomp: supported ({arch})")
        return 0
    relay = argv[1:2] == ["--relay"]
    if relay:
        argv = argv[:1] + argv[2:]
    if argv[:2] == ["exec", "--"] and len(argv) > 2:
        try:
            install(native_arch(), relay)
        except (FilterError, OSError) as error:
            print(f"sandbox: the seccomp filter could not be installed, so the command was not started: {error}",
                  file=sys.stderr)
            return 70
        try:
            os.execvp(argv[2], argv[2:])
        except OSError as error:
            print(f"sandbox: cannot run {argv[2]}: {error.strerror}", file=sys.stderr)
            return 127 if isinstance(error, FileNotFoundError) else 126
    print("usage: seccomp_filter.py check | exec [--relay] -- COMMAND [ARG...]", file=sys.stderr)
    return 64


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
