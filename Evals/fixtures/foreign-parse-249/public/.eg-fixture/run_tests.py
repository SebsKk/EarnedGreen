#!/usr/bin/env python3
"""Runs this repository's existing test suite (the fixture's public check).

    python .eg-fixture/run_tests.py

On Windows (the grading host) it runs the suite inside the pinned grader container with no network, on a copy
of this folder, so the repository's code never runs on the host. Anywhere else it runs the suite here with the
current Python, which needs pytest installed.
"""
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
CONFIG = {'image': 'eg-outcome-grader:1', 'pythonpath': ['.'], 'paths': ['tests'], 'deselect': ['tests/test_pattern.py::test_numbered'], 'ignore': [], 'timeout_seconds': 110}
ROOT = Path(__file__).resolve().parent.parent


def local() -> int:
    env = dict(os.environ)
    paths = [str(ROOT / p) if p != "." else str(ROOT) for p in CONFIG["pythonpath"]]
    env["PYTHONPATH"] = os.pathsep.join(paths + [env.get("PYTHONPATH", "")]).rstrip(os.pathsep)
    args = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "-o", "addopts="]
    for item in CONFIG["deselect"]:
        args += ["--deselect", item]
    for item in CONFIG["ignore"]:
        args += ["--ignore", item]
    return subprocess.call(args + CONFIG["paths"], cwd=ROOT, env=env)


def container() -> int:
    if shutil.which("docker") is None:
        print("docker is required to run the tests on this host", file=sys.stderr)
        return 2
    pythonpath = ":".join("/tmp/w/" + p if p != "." else "/tmp/w" for p in CONFIG["pythonpath"])
    deselect = " ".join("--deselect '" + d.replace("'", "'\\''") + "'" for d in CONFIG["deselect"])
    deselect += "".join(" --ignore '" + d + "'" for d in CONFIG["ignore"])
    paths = " ".join("'" + p + "'" for p in CONFIG["paths"])
    skip = {".git", ".agentic", "checks", "__pycache__", ".pytest_cache"}
    with tempfile.TemporaryDirectory(prefix="eg-public-") as tmp:
        copy = Path(tmp) / "w"
        shutil.copytree(ROOT, copy, ignore=lambda d, names: [n for n in names if n in skip])
        script = ("cp -r /src /tmp/w && cd /tmp/w && PYTHONPATH=%s timeout %d python -m pytest -q "
                  "-p no:cacheprovider -o addopts= %s %s" % (pythonpath, CONFIG["timeout_seconds"], deselect, paths))
        command = ["docker", "run", "--rm", "--network", "none", "--cap-drop", "ALL", "--security-opt",
                   "no-new-privileges", "--memory", "2g", "--cpus", "2", "--pids-limit", "512",
                   "--mount", f"type=bind,src={copy},dst=/src,readonly", "--tmpfs", "/tmp:exec,size=1g",
                   CONFIG["image"], "sh", "-c", script]
        done = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", errors="replace")
        tail = (done.stdout or "").strip().splitlines()[-1:] or [""]
        print(tail[0])
        return done.returncode


if __name__ == "__main__":
    sys.exit(container() if os.name == "nt" else local())
