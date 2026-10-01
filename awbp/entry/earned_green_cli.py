"""The `awbp` console command of an editable Earned Green install.

    uv tool install -e <clone>      or      pipx install -e <clone>

pyproject.toml ships this one module and puts only this folder on the tool
environment's sys.path. main() runs awbp/awbp.py of the checkout this file sits
in, exactly as `python -B <clone>/awbp/awbp.py` does, so the tool keeps reading
Knowledge/, Core/, Runtime/ and the rest of that checkout, and a `git pull` of
the clone updates the tool. Standard library only.
"""
from __future__ import annotations

import runpy
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "awbp" / "awbp.py"


def main() -> None:
    """Run awbp/awbp.py of this checkout as __main__ with the command line's arguments."""
    sys.dont_write_bytecode = True   # like -B for awbp's modules (this shim's own cache, git-ignored, is
                                     # written when the console script imports it, before this line runs)
    if not SCRIPT.is_file():
        raise SystemExit(f"awbp: {SCRIPT} is missing; this install points at a checkout that moved or was "
                         f"deleted. Reinstall from the clone: uv tool install -e <clone>")
    sys.argv = [str(SCRIPT), *sys.argv[1:]]
    runpy.run_path(str(SCRIPT), run_name="__main__")
