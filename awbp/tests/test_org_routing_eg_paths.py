#!/usr/bin/env python3
"""eg_paths: one way to find the Earned Green checkout and one runnable awbp command.

Before this module, six awbp files each carried their own copy of repo_root(),
all raising "AgenticWorkBestPractices root not found", a name the repository no
longer has. Agents were also told to run a bare `awbp`, which is not on PATH.

    python -B awbp/tests/test_org_routing_eg_paths.py
"""
from __future__ import annotations

import os
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

AWBP = Path(__file__).resolve().parents[1]
ROOT = AWBP.parent
sys.path.insert(0, str(AWBP))
sys.dont_write_bytecode = True
# The checks below parse and run the PLAIN form (cmd.exe, Git Bash, sh). When no one line runs in
# every shell, eg_paths prints the form of the shell that started this process (P2, 2026-09-28),
# so a run launched from PowerShell (the release gate's) got the PowerShell form and failed here.
# Pin the target shell; test_org_cli2_shells covers every form in its own shell.
os.environ["AWBP_SHELL"] = "cmd" if os.name == "nt" else "posix"

PASS, FAIL = [], []


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def split_command(line: str) -> list[str]:
    """Parse a command line the way the platform will (CommandLineToArgvW on Windows)."""
    if os.name == "nt":
        import ctypes
        from ctypes import wintypes
        argc = ctypes.c_int()
        fn = ctypes.windll.shell32.CommandLineToArgvW
        fn.restype = ctypes.POINTER(wintypes.LPWSTR)
        fn.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(ctypes.c_int)]
        argv = fn(line, ctypes.byref(argc))
        try:
            return [argv[i] for i in range(argc.value)]
        finally:
            ctypes.windll.kernel32.LocalFree(argv)
    return shlex.split(line)


def main() -> int:
    try:
        import eg_paths
    except ImportError as error:
        check("awbp/eg_paths.py is importable", False, str(error))
        return report()

    # --- find_root ---------------------------------------------------------------
    check("find_root() with no start finds this checkout", eg_paths.find_root() == ROOT, str(eg_paths.find_root()))
    check("find_root() walks up from a nested folder", eg_paths.find_root(AWBP / "tests") == ROOT)
    check("find_root() accepts a file as the start", eg_paths.find_root(Path(__file__)) == ROOT)
    check("find_root() accepts a str start", eg_paths.find_root(str(AWBP)) == ROOT)
    with tempfile.TemporaryDirectory(prefix="eg-paths-") as tmp:
        fake = Path(tmp) / "Some Clone"
        (fake / "Runtime" / "stable").mkdir(parents=True)
        (fake / "Runtime" / "stable" / "manifest.json").write_text("{}", encoding="utf-8")
        (fake / "a" / "b").mkdir(parents=True)
        check("find_root() finds a clone with any folder name", eg_paths.find_root(fake / "a" / "b") == fake.resolve())
        lone = Path(tmp) / "not-a-checkout" / "deeper"
        lone.mkdir(parents=True)
        try:
            eg_paths.find_root(lone)
            check("find_root() outside a checkout raises", False, "returned instead of raising")
        except RuntimeError as error:
            text = str(error)
            check("find_root() outside a checkout raises RuntimeError naming the manifest",
                  text.startswith("Earned Green checkout (Runtime/stable/manifest.json) not found above "), text)
            check("the error names the folder it searched from", str(lone.resolve()) in text, text)
            check("the old project name is gone from the error", "AgenticWorkBestPractices" not in text, text)

    # --- cli_command -------------------------------------------------------------
    command = eg_paths.cli_command()
    argv = split_command(command)
    script = ROOT / "awbp" / "awbp.py"
    # P2 N3: the interpreter is printed in a form every shell runs (forward slashes, an 8.3
    # short path or a bare python on PATH), so it is compared as a file, not as a string.
    check("cli_command() parses back to [interpreter, -B, awbp.py]",
          len(argv) == 3 and argv[1:] == ["-B", str(script)]
          and os.path.samefile(argv[0] if os.path.isabs(argv[0]) else (shutil.which(argv[0]) or argv[0]), sys.executable),
          f"{command!r} -> {argv}")
    check("cli_command() names an absolute awbp.py that exists", Path(argv[-1]).is_absolute() and Path(argv[-1]).is_file(),
          argv[-1] if argv else "")
    check("cli_command(*args) appends the subcommand", split_command(eg_paths.cli_command("task", "a b"))[-2:] == ["task", "a b"])

    # The quoting must survive the platform's own parser with spaces in every token.
    real = sys.executable
    try:
        sys.executable = r"C:\Program Files\Python 3\python.exe" if os.name == "nt" else "/opt/py thon/bin/python3"
        spaced = split_command(eg_paths.cli_command())
        check("an interpreter path with spaces stays one token", spaced[0] == sys.executable and spaced[1] == "-B", str(spaced))
    finally:
        sys.executable = real

    with tempfile.TemporaryDirectory(prefix="eg paths run ") as tmp:
        probe = Path(tmp) / "print argv.py"
        probe.write_text("import sys, json\nprint(json.dumps([sys.flags.dont_write_bytecode] + sys.argv[1:]))\n",
                         encoding="utf-8")
        line = eg_paths.join_command([sys.executable, "-B", str(probe), "one two", 'say "hi"'])
        if os.name == "nt":
            done = subprocess.run(line, capture_output=True, text=True, timeout=60)
        else:
            done = subprocess.run(line, shell=True, capture_output=True, text=True, timeout=60)
        check("join_command() runs as written: -B honoured, spaced and quoted args intact",
              done.stdout.strip() == '[1, "one two", "say \\"hi\\""]', f"{line!r} -> {done.stdout!r} {done.stderr[-200:]!r}")

    # --- standard library only ---------------------------------------------------
    src = (AWBP / "eg_paths.py").read_text(encoding="utf-8")
    imported = set(re.findall(r"^\s*(?:from|import)\s+([A-Za-z_][\w]*)", src, re.M))
    awbp_modules = {p.stem for p in AWBP.glob("*.py")} - {"eg_paths"}
    check("eg_paths imports no other awbp module", not (imported & awbp_modules), str(sorted(imported & awbp_modules)))
    return report()


def report() -> int:
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
