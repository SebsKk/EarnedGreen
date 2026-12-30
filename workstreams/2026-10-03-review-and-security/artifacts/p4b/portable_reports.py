#!/usr/bin/env python3
"""P4b: rewrite this folder's JSON reports so they name no machine (the home folder becomes ~, the user name <user>).

    python -B portable_reports.py
"""
import getpass
import os
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
home = os.path.expanduser("~")
variants = {home, home.replace("\\", "/"), home.replace("\\", "\\\\")}
user = getpass.getuser()
for f in sorted(HERE.glob("*.json")):
    text = f.read_text(encoding="utf-8")
    new = text
    for v in sorted(variants, key=len, reverse=True):
        new = re.sub(re.escape(v), "~", new, flags=re.I)
    new = re.sub(re.escape(user), "<user>", new, flags=re.I)
    if new != text:
        f.write_text(new, encoding="utf-8", newline="\n")
        print("made portable:", f.name)
