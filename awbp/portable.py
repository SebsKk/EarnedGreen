#!/usr/bin/env python3
"""Machine paths in portable forms, the one Python place for it.

Anything Earned Green writes that can end up tracked (reports, records, round files, logs) names no
machine: the checkout is <earned-green>, the temp folder <temp>, the home folder ~ (a Claude project
slug of it <home-slug>), never the user name (CONTRIBUTING.md). The PowerShell twin is
ConvertTo-EGPortableText in tools/_python.ps1; test_org_machine_agnostic.py holds both to one sample.
"""
from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path


def _path_pattern(path: str) -> str | None:
    """A regex for `path` in any spelling: backslashes (JSON-escaped too) or slashes, and a
    Windows drive also as /c/ or /mnt/c/; never a bare drive or root."""
    parts = [p for p in re.split(r"[\\/]+", (path or "").strip()) if p]
    sep = r"(?:\\+|/)"
    guard = r"(?:(?<![\w.$}-])|(?<=\\[nrt]))"
    drive = re.fullmatch(r"([A-Za-z]):", parts[0]) if parts else None
    if drive:
        if len(parts) < 2:
            return None
        d = drive.group(1)
        head, parts = f"(?:[{d.lower()}{d.upper()}]:|{guard}/mnt/{d.lower()}|{guard}/{d.lower()})", parts[1:]
    elif path.strip().startswith(("/", "\\")) and parts:
        head = guard
    else:
        return None
    return head + "".join(sep + re.escape(p) for p in parts) + r"(?![\w-])"


def portable_text(text: str, root=None) -> str:
    """`text` with the checkout (<earned-green>), the temp folder (<temp>) and the home folder (~, a
    Claude project slug of it <home-slug>) in portable forms: a round folder can be kept in the
    repository as a record, and records name no machine (CONTRIBUTING.md). Same rules as
    ConvertTo-EGPortableText in tools/_python.ps1 (test_org_machine_agnostic.py holds both to one sample)."""
    env = os.environ
    user = env.get("USERNAME") or env.get("USER") or ""
    groups = [("<earned-green>", [str(root)] if root else []),
              ("<temp>", [tempfile.gettempdir(), env.get("TEMP", ""), env.get("TMP", ""), env.get("TMPDIR", "")]),
              ("~", [env.get("USERPROFILE", ""), env.get("HOME", "")] + ([f"/home/{user}"] if user else []))]
    flags = re.IGNORECASE if os.name == "nt" else 0
    for token, paths in groups:
        variants = set()
        for p in paths:
            if p:
                variants.add(p)
                try:
                    variants.add(str(Path(p).resolve()))
                except OSError:
                    pass
        for p in sorted(variants, key=len, reverse=True):
            pattern = _path_pattern(p)
            if pattern:
                text = re.sub(pattern, lambda _m: token, text, flags=flags)
    slugs = {re.sub(r"[^A-Za-z0-9]", "-", h) for h in (env.get("USERPROFILE", ""), env.get("HOME", "")) if len(h) > 4}
    slugs |= {f"-home-{user}"} if user else set()
    for slug in sorted(slugs, key=len, reverse=True):
        text = re.sub(r"(?<![\w-])" + re.escape(slug) + r"(?![A-Za-z0-9])", lambda _m: "<home-slug>", text, flags=flags)
    return text
