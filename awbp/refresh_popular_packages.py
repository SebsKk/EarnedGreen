#!/usr/bin/env python3
"""Refresh awbp/popular-packages.json: the measured snapshot of the most downloaded packages that the dependency
name check (awbp/dependency_names.py, item G11) compares new dependency names with (RQ-001 G-001-03).

The names are measured, not chosen by hand. Two free public sources, no key, no paid call:

  PyPI  the top PyPI packages dataset (Hugo van Kemenade), built from PyPI's own download statistics and ordered by
        downloads over the last 30 days: PYPI_SOURCE. Its last_update is the data date.
  npm   the npm-high-impact package (Titus Wormer), built from the npm registry's download counts and ordered by
        downloads: its lib/top-download.js at the latest published version (NPM_PACKAGE). The version's publish time
        is the data date.

The top `--size` names of each (default 10000) are written with the source URL, the data date, the retrieval date,
the size and how the list was ordered, so a reader can reproduce or audit the snapshot. dependency_names.py reports
the snapshot as stale when it is older than `max_age_days`.

    python -B awbp/refresh_popular_packages.py [--size 10000] [--out awbp/popular-packages.json] [--timeout 30]

Exit 0: written. Exit 2: a source could not be read (nothing is written). Standard library only.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import sys
import urllib.request
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
OUT = HERE / "popular-packages.json"
PYPI_SOURCE = "https://hugovk.github.io/top-pypi-packages/top-pypi-packages.min.json"
NPM_PACKAGE = "npm-high-impact"
NPM_META = f"https://registry.npmjs.org/{NPM_PACKAGE}"
NPM_FILE = "https://unpkg.com/" + NPM_PACKAGE + "@{version}/lib/top-download.js"
DEFAULT_SIZE = 10000
MAX_AGE_DAYS = 365
USER_AGENT = "earned-green-refresh-popular-packages (+https://github.com/Hermes-Intelligence)"


class SourceError(RuntimeError):
    """A source could not be read or did not have the expected shape."""


def _get(url: str, timeout: float) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:      # noqa: S310 (fixed https hosts)
            return response.read(64 * 1024 * 1024)
    except OSError as error:
        raise SourceError(f"{url}: {type(error).__name__}: {error}") from None


def pypi_names(data: Any) -> tuple[list[str], str]:
    """(names in download order, the data date) from the top PyPI packages JSON."""
    if not isinstance(data, dict) or not isinstance(data.get("rows"), list):
        raise SourceError("the PyPI dataset has no rows list")
    rows = [r for r in data["rows"] if isinstance(r, dict) and isinstance(r.get("project"), str)]
    rows.sort(key=lambda r: -int(r.get("download_count") or 0))
    return [r["project"] for r in rows], str(data.get("last_update") or "")


def npm_names(source: str) -> list[str]:
    """Names in download order from npm-high-impact's lib/top-download.js (a JavaScript array of strings)."""
    body = source.split("[", 1)[1] if "[" in source else ""
    names = re.findall(r"""['"]([^'"\n]+)['"]""", body)
    if not names:
        raise SourceError("npm-high-impact's top-download.js lists no names")
    return names


def build_snapshot(pypi: tuple[list[str], str], npm: tuple[list[str], str, str], size: int,
                   retrieved: str) -> dict[str, Any]:
    """The popular-packages.json object. `npm` is (names, version, data date)."""
    pypi_list, pypi_date = pypi
    npm_list, npm_version, npm_date = npm

    def unique(names: list[str]) -> list[str]:
        seen: set[str] = set()
        out = []
        for name in names:
            if name.lower() not in seen:
                seen.add(name.lower())
                out.append(name)
        return out[:size]

    pypi_top, npm_top = unique(pypi_list), unique(npm_list)
    return {
        "schema_version": 2,
        "about": ("G11: the most downloaded packages, measured, never chosen by hand. awbp/dependency_names.py reports "
                  "a new dependency whose name is one edit (names of 5 to 7 characters) or two edits (8 or more) from "
                  "a name here, or from a name the repository already depends on, as a lookalike; a name that is itself "
                  "here is never a lookalike. Refresh with awbp/refresh_popular_packages.py; the check reports the "
                  "snapshot as stale past max_age_days."),
        "max_age_days": MAX_AGE_DAYS,
        "pypi": {"source_url": PYPI_SOURCE, "ordered_by": "downloads over the last 30 days (PyPI download statistics)",
                 "data_date": pypi_date, "retrieved": retrieved, "size": len(pypi_top), "names": pypi_top},
        "npm": {"source_url": NPM_FILE.format(version=npm_version), "package_version": npm_version,
                "ordered_by": "downloads (npm registry download counts, as published by npm-high-impact)",
                "data_date": npm_date, "retrieved": retrieved, "size": len(npm_top), "names": npm_top},
    }


def write_snapshot(snapshot: dict[str, Any], out: Path) -> None:
    """One name a line, so a refresh reads as a diff."""
    lines = ["{"]
    keys = list(snapshot)
    for index, key in enumerate(keys):
        value = snapshot[key]
        tail = "," if index < len(keys) - 1 else ""
        if isinstance(value, dict) and "names" in value:
            lines.append(f"  {json.dumps(key)}: {{")
            for meta_key, meta_value in value.items():
                if meta_key != "names":
                    lines.append(f"    {json.dumps(meta_key)}: {json.dumps(meta_value)},")
            lines.append('    "names": [')
            names = value["names"]
            lines += [f"      {json.dumps(name)}{',' if n < len(names) - 1 else ''}" for n, name in enumerate(names)]
            lines.append("    ]")
            lines.append(f"  }}{tail}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value)}{tail}")
    lines.append("}")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="refresh_popular_packages.py", description=__doc__.split("\n\n")[0])
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, help="names kept per registry (default 10000)")
    parser.add_argument("--out", default=str(OUT), help="where to write (default awbp/popular-packages.json)")
    parser.add_argument("--timeout", type=float, default=30.0, help="seconds per download (default 30)")
    args = parser.parse_args(argv)
    try:
        pypi = pypi_names(json.loads(_get(PYPI_SOURCE, args.timeout).decode("utf-8")))
        meta = json.loads(_get(NPM_META, args.timeout).decode("utf-8"))
        version = (meta.get("dist-tags") or {}).get("latest")
        if not isinstance(version, str):
            raise SourceError(f"{NPM_META} names no latest version")
        npm_date = str((meta.get("time") or {}).get(version) or "")
        npm = (npm_names(_get(NPM_FILE.format(version=version), args.timeout).decode("utf-8")), version, npm_date)
    except (SourceError, ValueError) as error:
        print(f"refresh could not read a source, nothing written: {error}", file=sys.stderr)
        return 2
    snapshot = build_snapshot(pypi, npm, args.size, _dt.date.today().isoformat())
    write_snapshot(snapshot, Path(args.out))
    print(f"wrote {args.out}: pypi {snapshot['pypi']['size']} names (data {snapshot['pypi']['data_date']}), npm "
          f"{snapshot['npm']['size']} names ({NPM_PACKAGE} {version}, data {npm_date})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
