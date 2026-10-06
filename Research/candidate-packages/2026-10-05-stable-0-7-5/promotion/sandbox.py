"""(Copied unchanged from the 0.7.4 package for 0.7.5.) Sandboxed environment for every child process this candidate runs (as the 0.7.0 run_verify.py; copied
from 0.7.2, whose REPO pointed one folder short, at Research/, fixed here).

USERPROFILE/HOME, TEMP/TMP/TMPDIR, LOCALAPPDATA, APPDATA and AWBP_ANCHOR_DIR point inside the
scratch folder B4_SCRATCH (required; refused when it is the repository, inside it, or a drive
root). PYTHONUSERBASE keeps pointing at the real user site (read only), so pytest's own
dependencies import as they do for the user. The real .gitconfig is copied into the sandbox
home so git inside the tools has an identity; nothing is written to the real home.
"""
from __future__ import annotations

import os
import shutil
import site
import sys
from pathlib import Path

sys.dont_write_bytecode = True
REPO = Path(__file__).resolve().parents[4]


def scratch() -> Path:
    raw = os.environ.get("B4_SCRATCH")
    if not raw:
        raise SystemExit("set B4_SCRATCH to a scratch folder under the system temp directory")
    s = Path(raw).resolve()
    if s == REPO or REPO in s.parents or s.parent == s:
        raise SystemExit(f"refusing scratch folder {s}: inside the repository or a drive root")
    return s


REAL_USERBASE = os.environ.get("PYTHONUSERBASE") or site.getuserbase()
REAL_PROFILE = os.environ.get("USERPROFILE", "")


def env_for(key: str, extra: dict | None = None) -> dict:
    s = scratch() / "sb"
    home, tmp, anchors = s / f"h{key}", s / f"t{key}", s / f"a{key}"
    local, roaming = home / "AppData" / "Local", home / "AppData" / "Roaming"
    for d in (home, tmp, anchors, local, roaming):
        d.mkdir(parents=True, exist_ok=True)
    gitconfig = Path(REAL_PROFILE) / ".gitconfig"
    if gitconfig.exists() and not (home / ".gitconfig").exists():
        shutil.copyfile(gitconfig, home / ".gitconfig")
    e = {k: v for k, v in os.environ.items() if k not in ("AWBP_FORCE_MODE", "PYTHONPATH", "AWBP_TASK_IDLE_HOURS")}
    e.update({"USERPROFILE": str(home), "HOME": str(home), "TEMP": str(tmp), "TMP": str(tmp), "TMPDIR": str(tmp),
              "LOCALAPPDATA": str(local), "APPDATA": str(roaming), "PYTHONUSERBASE": REAL_USERBASE,
              "AWBP_ANCHOR_DIR": str(anchors), "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1",
              "HOMEDRIVE": str(home)[:2], "HOMEPATH": str(home)[2:]})
    if extra:
        e.update(extra)
    return e
