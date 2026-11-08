#!/usr/bin/env python3
"""One answer to one question: does this finding stop the change, or is it only reported?

Every Earned Green check asks here instead of keeping its own exceptions, so the bar lives in one data file,
gate-policy.json beside this module, with the evidence for each row. Copied to .earned-green/ci/ with the other CI
files, because a check may run before Earned Green is checked out. Standard library only.

    decide(policy, "egsecrets", "password-assignment", "tests/test_login.py")  ->  "report"

Three rules keep this safe.
  1. Anything not listed blocks. A new rule, a renamed rule or a typo in the file can only be too strict.
  2. A missing policy file blocks everything. A malformed one raises PolicyError and the check fails: a check must
     never pass because it could not read its bar.
  3. A row with a * applies only when no row names the rule exactly, and the longest matching pattern wins, so a
     specific row always beats a general one.

Accepted findings (.earned-green/accepted-findings.json) are a person's ruling on one rule in one file, with a
reason. They turn a block into a report and never hide the finding. The file's entries are read from the change
itself, so the caller lists entries the change added (added_acceptances): a person reviewing the change sees them.
Rules in NEVER_ACCEPT stay blocked whatever the file says, and an entry naming one is unusable.
"""
from __future__ import annotations

import fnmatch
import json
import re
from pathlib import Path
from typing import Any

BLOCK, REPORT = "block", "report"
LEVELS = (BLOCK, REPORT)
POLICY_FILE = Path(__file__).resolve().parent / "gate-policy.json"
ACCEPTED_FILE = ".earned-green/accepted-findings.json"
# Patterns, as in gate-policy.json. A focused test silently turns the rest of the suite off, so no reason makes it fine
# (test_integrity NEVER_APPROVABLE); nor does any reason make an unreadable config fine. A provider key format and a bare suppression block everywhere: a rule plus a file
# would clear every later key or suppression in that file. For the same reason the secret checks do not read this file
# at all; a fake key is cleared by its exact fingerprint in .agentic/secret-allowlist.json.
NEVER_ACCEPT = frozenset({"integrity:new-only-marker", "integrity:config-unreadable", "sast:semgrep generic.secrets.*", "sast:suppression"})

# The same test as awbp/harness_checks.py (TEST_FILE, TEST_DIR_NAMES). This module stands alone in a product
# repository, so it cannot import that one; awbp/tests/test_gate_policy.py proves the two agree.
TEST_DIR_NAMES = ("tests", "test", "spec", "__tests__")
TEST_FILE = re.compile(
    r"""(?ix)
    ^ (?: test_.+ \. (?: py|rb|lua )
        | .+ _test \. (?: py|go|rb|dart|ex|exs|rs|lua|ts|js )
        | test .+ \. (?: js|jsx|ts|tsx|mjs|cjs )
        | .+ [._-] (?: test|spec|tests|specs )
              \. (?: js|jsx|ts|tsx|mjs|cjs|py|rb|php|dart )
        | .+ _spec \. (?: rb|lua )
        | .+ Test \. (?: java|kt|kts|cs|php|scala|groovy )
        | .+ Tests \. (?: cs|swift|java|kt )
        | .+ Spec \. (?: java|kt|kts|scala|groovy )
        | .+ \. (?: t|feature )
      ) $""")


class PolicyError(RuntimeError):
    """The policy or the accepted findings file cannot be trusted: the check fails, it never passes."""


def path_class(rel: str, test_globs: tuple[str, ...] | list[str] = ()) -> str:
    """"test" for test material, else "production". An empty path is production: when in doubt, the stricter one."""
    posix = rel.replace("\\", "/")
    while posix.startswith("./"):
        posix = posix[2:]
    parts = posix.split("/")
    if not parts[-1]:
        return "production"
    if TEST_FILE.match(parts[-1]) or any(part.lower() in TEST_DIR_NAMES for part in parts[:-1]):
        return "test"
    return "test" if any(fnmatch.fnmatchcase(posix, glob) for glob in test_globs) else "production"


def load_policy(path: str | Path | None = None) -> dict[str, Any]:
    """The checked policy. A missing file is the empty policy (everything blocks). Raises PolicyError when malformed."""
    source = Path(path) if path is not None else POLICY_FILE
    if not source.is_file():
        return {"default": BLOCK, "rules": {}}
    try:
        data = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise PolicyError(f"{source} is unreadable: {type(error).__name__}: {error}") from None
    if not isinstance(data, dict) or data.get("schema_version") != 1 or not isinstance(data.get("rules"), dict):
        raise PolicyError(f"{source} must be an object with schema_version 1 and rules")
    if data.get("default") != BLOCK:
        raise PolicyError(f"{source}: default must be {BLOCK!r}, so an unlisted rule can only be too strict")
    for key, row in data["rules"].items():
        if not isinstance(key, str) or key.count(":") < 1 or not isinstance(row, dict):
            raise PolicyError(f"{source}: rule {key!r} must be 'check:rule' with an object")
        if row.get("production") not in LEVELS or row.get("test") not in LEVELS:
            raise PolicyError(f"{source}: rule {key!r} needs production and test, each one of {list(LEVELS)}")
        if not str(row.get("why", "")).strip():
            raise PolicyError(f"{source}: rule {key!r} needs a why")
    return data


def _row(policy: dict[str, Any], check: str, rule: str) -> dict[str, Any] | None:
    wanted = f"{check}:{rule}"
    rules = policy["rules"]
    if wanted in rules:
        return rules[wanted]
    matches = [key for key in rules if "*" in key and fnmatch.fnmatchcase(wanted, key)]
    return rules[max(matches, key=len)] if matches else None


def decide(policy: dict[str, Any], check: str, rule: str, path: str,
           test_globs: tuple[str, ...] | list[str] = ()) -> str:
    """BLOCK or REPORT for this finding. A finding with several files is judged by whichever caller passes each one."""
    row = _row(policy, check, rule)
    return BLOCK if row is None else row[path_class(path, test_globs)]


def load_accepted(root: str | Path, path: str | Path | None = None) -> list[dict[str, str]]:
    """The accepted findings of a repository, [] when it has none. Raises PolicyError when an entry is unusable, so a
    broken file fails the check instead of quietly accepting or quietly dropping anything."""
    source = Path(path) if path is not None else Path(root) / ACCEPTED_FILE
    if not source.is_file():
        return []
    try:
        data = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        raise PolicyError(f"{source} is unreadable: {type(error).__name__}: {error}") from None
    rows = data.get("entries") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        raise PolicyError(f"{source} must be an object with entries")
    out: list[dict[str, str]] = []
    for index, row in enumerate(rows):
        fields = {k: row.get(k) for k in ("check", "rule", "path", "reason", "by", "date")} if isinstance(row, dict) else {}
        if not fields or not all(isinstance(v, str) and v.strip() for v in fields.values()):
            raise PolicyError(f"{source} entries[{index}] needs check, rule, path, reason, by and date")
        if any(c in fields["path"] for c in "*?["):
            raise PolicyError(f"{source} entries[{index}] names a glob; an acceptance covers one exact file")
        if never_accepted(fields["check"].strip(), fields["rule"].strip()):
            raise PolicyError(f"{source} entries[{index}]: {fields['rule']} can never be accepted")
        out.append({k: v.strip() for k, v in fields.items()})
    return out


def never_accepted(check: str, rule: str) -> bool:
    """No acceptance can clear this rule."""
    return any(fnmatch.fnmatchcase(f"{check}:{rule}", pattern) for pattern in NEVER_ACCEPT)


def accepted_reason(accepted: list[dict[str, str]], check: str, rule: str, path: str) -> str | None:
    """The reason a person accepted this rule in this exact file, else None."""
    posix = path.replace("\\", "/")
    for row in accepted:
        if row["check"] == check and row["rule"] == rule and row["path"].replace("\\", "/") == posix:
            return row["reason"]
    return None


def added_acceptances(base: list[dict[str, str]], head: list[dict[str, str]]) -> list[dict[str, str]]:
    """Entries the change itself added: shown in the result, because a change can accept its own finding."""
    known = {(r["check"], r["rule"], r["path"]) for r in base}
    return [r for r in head if (r["check"], r["rule"], r["path"]) not in known]
