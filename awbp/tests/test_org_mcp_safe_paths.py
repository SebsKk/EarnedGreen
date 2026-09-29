#!/usr/bin/env python3
"""Org readiness, item 6: the POSIX system-directory denylist refuses system trees, not projects.

safe_paths refused /var and /usr wholesale, so on macOS every temp folder
(/var/folders -> /private/var/folders) was refused as an allowed root, and so were
Linux /var/www projects and Docker WORKDIR /usr/src/app. These checks demand:

  lexical      POSIX_SYSTEM_TREES refuses /etc, /usr/bin, /usr/lib, /System, /Library,
               /proc, /var/lib ... and allows /var/folders, /private/var/folders,
               /var/www, /var/tmp, /usr/src, /usr/local/src, /tmp, /opt, /srv
  live         on a POSIX host, validate_root accepts a real /var/tmp folder and refuses
               /etc and /usr/bin; on Windows the same runs under WSL when it is there
               (a SKIP line says so when it is not)
  home         mcp_capabilities has no home helper of its own: patching safe_paths.home
               changes what the redaction treats as the home folder
  unchanged    Windows keeps refusing System32, and every earlier root rule still holds

    python -B awbp/tests/test_org_mcp_safe_paths.py
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import mcp_capabilities as caps    # noqa: E402
import safe_paths                  # noqa: E402

PASS, FAIL, SKIP = [], [], []
REFUSED = ["/etc", "/etc/nginx", "/usr/bin", "/usr/bin/python3", "/usr/lib/x86_64-linux-gnu", "/usr/sbin",
           "/System", "/System/Library", "/Library", "/Library/Preferences", "/proc/1", "/sys/class", "/dev",
           "/boot", "/bin", "/sbin", "/var/lib/docker", "/var/log", "/private/etc", "/private/etc/ssh"]
ALLOWED = ["/var/folders/ab/cd/T/proj", "/private/var/folders/ab/cd/T/proj", "/var/www/app", "/var/tmp/proj",
           "/usr/src/app", "/usr/local/src/tool", "/tmp/proj", "/opt/proj", "/srv/site", "/private/tmp/proj"]


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail else ''}")


def test_lexical_trees() -> None:
    trees = getattr(safe_paths, "POSIX_SYSTEM_TREES", None)
    check("lexical: safe_paths names its POSIX system trees", isinstance(trees, tuple) and bool(trees))
    tree_of = getattr(safe_paths, "posix_system_tree", None)
    if not callable(tree_of):
        check("lexical: safe_paths.posix_system_tree exists", False)
        return
    for text in REFUSED:
        check(f"lexical: {text} is inside a system tree", tree_of(text) is not None, str(tree_of(text)))
    for text in ALLOWED:
        check(f"lexical: {text} is NOT inside a system tree", tree_of(text) is None, str(tree_of(text)))
    check("lexical: /var and /usr are no longer refused wholesale", "/var" not in trees and "/usr" not in trees)


PROBE = r"""
import sys, tempfile, os, shutil
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[1])
import safe_paths
base = tempfile.mkdtemp(prefix="eg-o2-", dir="/var/tmp")
try:
    ok, _ = safe_paths.validate_root(base)
    etc, why_etc = safe_paths.validate_root("/etc")
    usr, why_usr = safe_paths.validate_root("/usr/bin")
    print("VARTMP", "accepted" if ok is not None else "refused")
    print("ETC", "accepted" if etc is not None else "refused:" + why_etc)
    print("USRBIN", "accepted" if usr is not None else "refused:" + why_usr)
finally:
    shutil.rmtree(base, ignore_errors=True)
"""


def _wsl(*argv: str, timeout: int = 60) -> subprocess.CompletedProcess:
    """Run a program in WSL for any checkout path: `-e` runs it without the Linux shell,
    so a $ or ` in a path stays literal, and its output is UTF-8, not the Windows code
    page (read in the ANSI code page, a non-ASCII path came back as mojibake)."""
    return subprocess.run(["wsl", "-e", *argv], capture_output=True, text=True, encoding="utf-8",
                          errors="replace", timeout=timeout)


def _wsl_path(path: Path) -> str | None:
    try:
        done = _wsl("wslpath", "-a", path.as_posix())
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout.strip() if done.returncode == 0 and done.stdout.strip() else None


def test_live_posix() -> None:
    if os.name != "nt":
        command = [sys.executable, "-B", "-c", PROBE, str(ROOT)]
        where = "this POSIX host"
    else:
        if not shutil.which("wsl"):
            SKIP.append("live POSIX check: no POSIX host and no WSL here")
            return
        awbp = _wsl_path(ROOT)
        probe = _wsl("sh", "-c", "command -v python3")
        if not awbp or probe.returncode != 0:
            SKIP.append("live POSIX check: WSL has no python3 or cannot map this folder")
            return
        command = ["wsl", "-e", "python3", "-B", "-c", PROBE, awbp]
        where = "WSL"
    done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    out = done.stdout
    check(f"live ({where}): a real /var/tmp project folder is accepted as a root", "VARTMP accepted" in out,
          (out + done.stderr)[-300:])
    check(f"live ({where}): /etc is refused as a system directory", "ETC refused:" in out and "operating-system" in out,
          out[-300:])
    check(f"live ({where}): /usr/bin is refused as a system directory", "USRBIN refused:" in out, out[-300:])


def test_one_home_helper() -> None:
    check("home: mcp_capabilities has no home helper of its own", not hasattr(caps, "_home"))
    check("home: safe_paths exposes a public home()", callable(getattr(safe_paths, "home", None)))
    with tempfile.TemporaryDirectory() as raw:
        fake = Path(raw).resolve() / "someone"
        saved = getattr(safe_paths, "home", None)
        try:
            safe_paths.home = lambda: fake
            text = caps.redact(f"see {fake / 'notes.txt'}")
            check("home: patching safe_paths.home changes what the redaction calls ~",
                  str(fake) not in text and "~" in text, text)
        finally:
            if saved is not None:
                safe_paths.home = saved


def test_earlier_rules_still_hold() -> None:
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot")
    if os.name == "nt" and windir and Path(windir, "System32").is_dir():
        root, reason = safe_paths.validate_root(str(Path(windir, "System32")))
        check("unchanged: System32 is still refused", root is None and "operating-system" in reason, reason)
    root, reason = safe_paths.validate_root(Path(tempfile.gettempdir()).anchor or "/")
    check("unchanged: a drive or filesystem root is still refused", root is None, reason)
    with tempfile.TemporaryDirectory() as raw:
        fake_home = Path(raw).resolve()
        (fake_home / ".ssh" / "x").mkdir(parents=True)
        saved = safe_paths.home
        try:
            safe_paths.home = lambda: fake_home
            root, reason = safe_paths.validate_root(str(fake_home / ".ssh" / "x"))
            check("unchanged: a folder inside a hidden home folder is still refused", root is None, reason)
            root, reason = safe_paths.validate_root(str(fake_home))
            check("unchanged: home itself is still refused", root is None, reason)
        finally:
            safe_paths.home = saved


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    for test in (test_lexical_trees, test_live_posix, test_one_home_helper, test_earlier_rules_still_hold):
        try:
            test()
        except Exception as exc:                          # noqa: BLE001
            check(f"{test.__name__} ran to the end", False, f"{type(exc).__name__}: {exc}"[:300])
    for line in PASS:
        print(f"  ok    {line}")
    for line in FAIL:
        print(f"  FAIL  {line}")
    for line in SKIP:
        print(f"SKIP: {line}")                          # the form awbp/tests/run_all.py reads
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
