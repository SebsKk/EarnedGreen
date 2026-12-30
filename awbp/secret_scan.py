#!/usr/bin/env python3
"""One secret and personal data scan for Earned Green (synthesis items G1 and G17).

The patterns live in one data file, awbp/secret-patterns.json, beside this module. Everything
that scans for secrets reads it: this module's CLI (a pre-push hook, CI, or by hand, inside or
outside an awbp task), the pre-submit gate (awbp/pre_submit_gate.py imports this module), and
Evals/tools/check-secret-hygiene.ps1 once its draft is promoted. The high entropy rule cannot be
a regex, so it is code: shannon_entropy here, Get-ShannonEntropy in the PowerShell consumer, both
run against the same planted fakes in awbp/tests/test_secret_scan.py.

A value never leaves this module: a finding names the path, the line, the pattern and a masked
fingerprint (secret_fingerprint for a secret, personal_fingerprint for personal data).

Since RQ-002 (2026-10-06): spelling never clears a credential. Provider formats never take the placeholder
test, and in a password position only reference syntax and masks are not secrets; a fictional value is cleared
only by an allowlist entry with path, fingerprint and reason (--allow writes one). Files in the formats this
module parses (parsed_format: Python, JavaScript and TypeScript, JSON, YAML, .env, TOML, INI, Dockerfile, shell) are
parsed, and every credential context's value is reconstructed from parentheses at any depth, concatenation, joins and
line breaks before the same rules judge it; in a password position the parsed value itself is judged, spaces included
(RQ-002 re-check). Any other format, a file that does not parse, and a construct of literals a parser does not reduce
are reported as coverage limits. Names are matched by token (authored and monkey hold no secret word). A configured
client domain wins over every email exemption.

    python -B awbp/secret_scan.py --diff <base> [--head <rev>]   lines the commits after <base> add
    python -B awbp/secret_scan.py --staged                       lines staged for the next commit
    python -B awbp/secret_scan.py --files [PATH ...]             whole files (no PATH: every file git lists)
    python -B awbp/secret_scan.py --pre-push                     a git pre-push hook: refs on stdin
    python -B awbp/secret_scan.py --allow PATH:LINE --reason TEXT [--pattern NAME] [--fingerprint VALUE]
                                       one allowlist entry for the blocking finding the scan reports there
    python -B awbp/secret_scan.py --allow-file PATH --reason TEXT
                                       one third party file entry {path, sha256, reason} for a committed vendored
                                       file: every finding in that exact file is exempt while its whole content
                                       hashes the same (sha256 of the bytes, CRLF read as LF); change one byte and
                                       every finding comes back. No globs; a reason is required.

    options: --root DIR (default: the git top level of the current folder)
             --allowlist FILE (default: <root>/.agentic/secret-allowlist.json)
             --config FILE (default: <root>/.agentic/personal-data.json, optional)
             --only secrets|personal-data   --strict (warnings fail too)   --json
             --home-paths warn|block (default: EG_HOME_PATHS, else warn): a user home path on a line (0.7.9)
             --gate-policy FILE (CI only): ask gate_policy.decide about each blocking secret finding and each
                                blocking user home path; a report finding is printed as REPORT and no longer fails
                                the scan. Hooks and the pre-submit gate do not pass it. FILE missing: every finding
                                blocks. FILE malformed: exit 2.

A user home path (/home/<name>/, /Users/<name>/, /mnt/<drive>/Users/<name>/, C:\\Users\\<name>\\ or
C:/Users/<name>/) is the user-home-path finding, part of the personal data scan. With --home-paths block (CI sets
EG_HOME_PATHS=block, and the pre-submit gate does the same) it blocks in code and config files and warns in any other
file (docs, logs, notes); with warn (the pre-push hook, owner rule D6) it only warns. Placeholders are not a finding:
<user>, $HOME, %USERPROFILE%, ~, {user} and example names (user, username, alice, bob, jdoe, ...), and the shared
or service homes (Public, Shared, Default, runner, ubuntu, ...).

Exit 0: nothing blocks (warnings are printed). Exit 1: a secret, a personal data value in test
data, or a broken allowlist. Exit 2: the scan could not run (git failed, a bad pattern file, a gate policy that
cannot be trusted), or --allow
wrote nothing (no reason, no finding at that line, several findings without --pattern), or --allow-file wrote
nothing (no reason, not a file, the path already pinned to another hash).

Standard library only, and it imports no other awbp module. With --gate-policy, and only then, it loads
templates/ci/gate_policy.py from its own checkout by path: never from the scanned repository, whose change could
otherwise write its own bar.
"""
from __future__ import annotations

import argparse
import ast
import bisect
import fnmatch
import functools
import hashlib
import importlib.util
import json
import math
import os
import re
import subprocess
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Iterable

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
PATTERNS_FILE = HERE / "secret-patterns.json"
# The allowlist for known fakes, relative to the repository (or task workspace) root.
ALLOWLIST = ".agentic/secret-allowlist.json"
# The repository's own personal data settings (allowed test domains, test data folders, a client registry).
REPO_CONFIG = ".agentic/personal-data.json"
# The one bar for what stops a change. Loaded by path, and only for --gate-policy, so this module still imports no
# other awbp module in normal use.
GATE_POLICY_MODULE = HERE / "templates" / "ci" / "gate_policy.py"
# Bytes read per file; a larger file is scanned up to here and named as truncated.
MAX_BYTES = 4 * 1024 * 1024
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
ZERO_SHA = re.compile(r"^0+$")


class PatternsError(RuntimeError):
    """The pattern file is missing or malformed: no consumer may scan with a guessed list."""


@dataclass(frozen=True)
class ValueCheck:
    """What a captured value must have to count (a name rule's guard instead of a list of names)."""
    min_length: int
    min_entropy: float
    classes: tuple[str, ...]
    ignore: "re.Pattern[str] | None"


@dataclass(frozen=True)
class SecretPattern:
    name: str
    regex: "re.Pattern[str]"
    source: str
    placeholder_check: bool
    value_check: ValueCheck | None = None


@dataclass(frozen=True)
class PersonalPattern:
    kind: str
    regex: "re.Pattern[str]"
    check: str | None
    source: str


@dataclass(frozen=True)
class Patterns:
    path: Path
    secrets: tuple[SecretPattern, ...]
    placeholder: "re.Pattern[str]"
    credential_file_names: "re.Pattern[str]"
    entropy_name: str
    entropy_candidate: "re.Pattern[str]"
    entropy_min_length: int
    entropy_threshold: float
    entropy_classes: tuple[str, ...]
    entropy_ignore: "re.Pattern[str]"
    entropy_skip_paths: tuple[str, ...]
    personal: tuple[PersonalPattern, ...]
    block_kinds: frozenset[str]
    email_block: str
    allowed_email_domains: tuple[str, ...]
    not_tlds: frozenset[str]
    allowed_phone: tuple["re.Pattern[str]", ...]
    known_fakes: frozenset[str]
    test_data_paths: frozenset[str]
    test_data_names: tuple[str, ...]
    registry_paths: tuple[str, ...]
    registry_kind: str
    registry_min_length: int
    skip_folders: frozenset[str]
    binary_extensions: frozenset[str]
    published_fixtures: frozenset[tuple[str, str]] = frozenset()   # (pattern, sha256 of the exact value)
    credential_name_words: tuple[str, ...] = ()
    ignored_urls: tuple["re.Pattern[str]", ...] = ()     # chat webhook URLs, blanked before any rule (owner 2026-10-06)

    @property
    def secret_names(self) -> list[str]:
        return [row.name for row in self.secrets] + [self.entropy_name, "credential-file-name"]

    @property
    def personal_kinds(self) -> list[str]:
        return [row.kind for row in self.personal] + [self.registry_kind]


def _compile(where: str, pattern: Any, max_groups: int = 1) -> "re.Pattern[str]":
    if not isinstance(pattern, str) or not pattern:
        raise PatternsError(f"{where} must be a non-empty regex string")
    if "(?P" in pattern or "\\Z" in pattern or "\\A" in pattern:
        raise PatternsError(f"{where} uses syntax .NET reads differently ((?P, \\Z or \\A); see regex_rules")
    try:
        compiled = re.compile(pattern)
    except re.error as error:
        raise PatternsError(f"{where} does not compile: {error}") from None
    if compiled.groups > max_groups:
        raise PatternsError(f"{where} has {compiled.groups} capture groups; at most {max_groups} allowed (see "
                            "regex_rules)")
    return compiled


@functools.lru_cache(maxsize=8)
def _load_cached(path: str, stamp: float) -> Patterns:
    source = Path(path)
    try:
        data = json.loads(source.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        raise PatternsError(f"{source} is missing") from None
    except (OSError, ValueError) as error:
        raise PatternsError(f"{source} is unreadable: {type(error).__name__}: {error}") from None
    if not isinstance(data, dict) or data.get("schema_version") != 1:
        raise PatternsError(f"{source}: expected a JSON object with schema_version 1")
    try:
        secrets: list[SecretPattern] = []
        names: set[str] = set()
        for index, row in enumerate(data["secrets"]):
            name = row["name"]
            if not isinstance(name, str) or not name or name in names:
                raise PatternsError(f"{source}: secrets[{index}] needs a unique non-empty name")
            names.add(name)
            secrets.append(SecretPattern(name, _compile(f"secrets[{index}] ({name})", row["pattern"]),
                                         str(row.get("source", "")), bool(row.get("placeholder_check")),
                                         _value_check(f"{source}: secrets[{index}] ({name})", row.get("value_check"))))
        entropy = data["entropy"]
        personal = data["personal_data"]
        rows: list[PersonalPattern] = []
        for index, row in enumerate(personal["patterns"]):
            rows.append(PersonalPattern(row["kind"], _compile(f"personal_data.patterns[{index}]", row["pattern"], 2),
                                        row.get("check"), str(row.get("source", ""))))
        registry = personal["client_registry"]
        if not secrets:
            raise PatternsError(f"{source}: secrets is empty")
        return Patterns(
            path=source, secrets=tuple(secrets),
            placeholder=_compile("placeholder_value", data["placeholder_value"]),
            credential_file_names=_compile("credential_file_names", data["credential_file_names"]),
            entropy_name=str(entropy["name"]),
            entropy_candidate=_compile("entropy.candidate", entropy["candidate"]),
            entropy_min_length=int(entropy["min_length"]), entropy_threshold=float(entropy["threshold_bits"]),
            entropy_classes=tuple(entropy["needs_classes"]),
            entropy_ignore=_compile("entropy.ignore_value", entropy["ignore_value"]),
            entropy_skip_paths=tuple(entropy["skip_paths"]),
            personal=tuple(rows), block_kinds=frozenset(personal["block_kinds"]),
            email_block=_email_block_mode(str(personal["email_block"]), f"{source}: personal_data.email_block"),
            allowed_email_domains=tuple(d.lower() for d in personal["allowed_email_domains"]),
            not_tlds=frozenset(t.lower() for t in personal["not_top_level_domains"]),
            allowed_phone=tuple(_compile(f"allowed_phone[{i}]", p) for i, p in enumerate(personal["allowed_phone"])),
            known_fakes=frozenset(_compact(v) for v in personal["known_fakes"]),
            test_data_paths=frozenset(p.lower() for p in personal["test_data_paths"]),
            test_data_names=tuple(n.lower() for n in personal["test_data_names"]),
            registry_paths=tuple(registry["default_paths"]), registry_kind=str(registry["kind"]),
            registry_min_length=int(registry["min_length"]),
            skip_folders=frozenset(data["skip_folders"]),
            binary_extensions=frozenset(e.lower() for e in data["binary_extensions"]),
            published_fixtures=_published_fixtures(source, data.get("published_fixtures", []), names),
            credential_name_words=tuple(str(w).lower() for w in data.get("credential_name_words", [])),
            ignored_urls=tuple(_compile(f"ignored_urls[{i}] ({row['name']})", row["pattern"], 0)
                               for i, row in enumerate(data.get("ignored_urls", []))))
    except PatternsError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise PatternsError(f"{source} is malformed: {type(error).__name__}: {error}") from None


def _published_fixtures(source: Path, rows: Any, names: set[str]) -> frozenset[tuple[str, str]]:
    """(pattern, sha256) pairs of exact published example values; a malformed row is a PatternsError."""
    found: set[tuple[str, str]] = set()
    for index, row in enumerate(rows if isinstance(rows, list) else [None]):
        if not (isinstance(row, dict) and isinstance(row.get("sha256"), str) and re.fullmatch(r"[0-9a-f]{64}", row["sha256"])
                and row.get("pattern") in names and str(row.get("source", "")).strip()):
            raise PatternsError(f"{source}: published_fixtures[{index}] needs sha256 (64 hex digits), a pattern from "
                                "secrets and a source")
        found.add((row["pattern"], row["sha256"]))
    return frozenset(found)


EMAIL_BLOCK_MODES = ("listed", "any")
CLASS_TESTS = {"upper": str.isupper, "lower": str.islower, "digit": str.isdigit,
               "letter": lambda c: c.isascii() and c.isalpha()}


def _value_check(where: str, row: Any) -> ValueCheck | None:
    if row is None:
        return None
    if not isinstance(row, dict):
        raise PatternsError(f"{where}: value_check must be an object")
    classes = tuple(row.get("needs_classes", []))
    unknown = [c for c in classes if c not in CLASS_TESTS]
    if unknown:
        raise PatternsError(f"{where}: value_check.needs_classes has unknown {unknown}; known {sorted(CLASS_TESTS)}")
    ignore = row.get("ignore_value")
    return ValueCheck(int(row.get("min_length", 0)), float(row.get("min_entropy", 0.0)), classes,
                      _compile(f"{where} value_check.ignore_value", ignore) if ignore else None)


def value_passes(value: str, check: ValueCheck | None) -> bool:
    """Whether a captured value passes its pattern's value_check (always, when there is none)."""
    if check is None:
        return True
    return (len(value) >= check.min_length
            and all(any(CLASS_TESTS[name](char) for char in value) for name in check.classes)
            and shannon_entropy(value) >= check.min_entropy
            and not (check.ignore and check.ignore.search(value)))


def _email_block_mode(value: str, where: str) -> str:
    if value not in EMAIL_BLOCK_MODES:
        raise PatternsError(f"{where} must be one of {list(EMAIL_BLOCK_MODES)}, not {value!r}")
    return value


def load_patterns(path: str | Path | None = None) -> Patterns:
    """The validated pattern file (default: secret-patterns.json beside this module). Raises PatternsError."""
    source = Path(path) if path is not None else PATTERNS_FILE
    try:
        stamp = source.stat().st_mtime
    except OSError:
        stamp = -1.0
    return _load_cached(str(source), stamp)


# ── the one entropy function (PowerShell twin: Get-ShannonEntropy) ─────────────────

def shannon_entropy(value: str) -> float:
    """Shannon entropy of `value` in bits per character: -sum(p * log2 p) over its distinct characters."""
    if not value:
        return 0.0
    total = len(value)
    return -sum((count / total) * math.log2(count / total) for count in Counter(value).values())


def _has_classes(value: str, classes: Iterable[str]) -> bool:
    tests = {"upper": str.isupper, "lower": str.islower, "digit": str.isdigit}
    return all(any(tests[name](char) for char in value) for name in classes)


def is_high_entropy(value: str, patterns: Patterns | None = None) -> bool:
    """Whether a candidate token is a high entropy secret under the file's entropy rule."""
    patterns = patterns or load_patterns()
    core = value.rstrip("=")
    return (len(core) >= patterns.entropy_min_length and not patterns.entropy_ignore.search(value)
            and _has_classes(core, patterns.entropy_classes)
            and shannon_entropy(core) >= patterns.entropy_threshold)


# ── fingerprints: the only form a value leaves in ─────────────────────────────────

def secret_fingerprint(value: str) -> str:
    """The only form a secret leaves the scan in: its first 4 characters, its length and
    the first 12 hex digits of its sha256. Enough to recognise it again, not to use it."""
    digest = hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:12]
    return f"{value[:4]}:len={len(value)}:sha256={digest}"


def personal_fingerprint(kind: str, value: str) -> str:
    """A personal data value's only form: its kind, its length and 12 hex digits of its sha256, and for an
    email the domain (what a reviewer needs to judge it). No leading characters: they would carry part of
    a birth date or a name."""
    digest = hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()[:12]
    domain = "@" + value.rsplit("@", 1)[1].lower() if kind == "email" and "@" in value else ""
    return f"{kind}{domain}:len={len(value)}:sha256={digest}"


# ── checksums ───────────────────────────────────────────────────────────────────────

def _compact(value: str) -> str:
    return re.sub(r"[\s.-]", "", value).upper()


def pesel_valid(value: str) -> bool:
    """11 digits, the PESEL checksum, a real date (the month carries the century), not one repeated digit."""
    if not re.fullmatch(r"[0-9]{11}", value) or len(set(value)) == 1:
        return False
    digits = [int(c) for c in value]
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    if (10 - sum(d * w for d, w in zip(digits, weights)) % 10) % 10 != digits[10]:
        return False
    year, code, day = int(value[0:2]), int(value[2:4]), int(value[4:6])
    offset = (code // 20) * 20
    month = code - offset
    if not 1 <= month <= 12:
        return False
    full_year = {0: 1900, 20: 2000, 40: 2100, 60: 2200, 80: 1800}[offset] + year
    leap = (full_year % 4 == 0 and full_year % 100 != 0) or full_year % 400 == 0
    days = [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]
    return 1 <= day <= days[month - 1]


IBAN_LENGTHS = {
    "AD": 24, "AE": 23, "AL": 28, "AT": 20, "AZ": 28, "BA": 20, "BE": 16, "BG": 22, "BH": 22, "BR": 29, "BY": 28,
    "CH": 21, "CR": 22, "CY": 28, "CZ": 24, "DE": 22, "DK": 18, "DO": 28, "EE": 20, "EG": 29, "ES": 24, "FI": 18,
    "FO": 18, "FR": 27, "GB": 22, "GE": 22, "GI": 23, "GL": 18, "GR": 27, "GT": 28, "HR": 21, "HU": 28, "IE": 22,
    "IL": 23, "IQ": 23, "IS": 26, "IT": 27, "JO": 30, "KW": 30, "KZ": 20, "LB": 28, "LC": 32, "LI": 21, "LT": 20,
    "LU": 20, "LV": 21, "MC": 27, "MD": 24, "ME": 22, "MK": 19, "MR": 27, "MT": 31, "MU": 30, "NL": 18, "NO": 15,
    "PK": 24, "PL": 28, "PS": 29, "PT": 25, "QA": 29, "RO": 24, "RS": 22, "SA": 24, "SC": 31, "SE": 24, "SI": 19,
    "SK": 24, "SM": 27, "ST": 25, "SV": 28, "TL": 23, "TN": 24, "TR": 26, "UA": 29, "VA": 22, "VG": 24, "XK": 20,
}


def iban_valid(value: str) -> bool:
    """The country's IBAN length and the ISO 13616 mod 97 check."""
    iban = _compact(value)
    if IBAN_LENGTHS.get(iban[:2]) != len(iban) or not re.fullmatch(r"[A-Z]{2}[0-9]{2}[A-Z0-9]+", iban):
        return False
    moved = iban[4:] + iban[:4]
    return int("".join(str(int(c, 36)) for c in moved)) % 97 == 1


_CF_ODD = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                   [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8,
                    12, 14, 16, 10, 22, 25, 24, 23]))


def codice_fiscale_valid(value: str) -> bool:
    """The Italian tax code's control letter (the 16th character)."""
    code = value.upper()
    if not re.fullmatch(r"[A-Z0-9]{16}", code):
        return False
    total = 0
    for index, char in enumerate(code[:15]):
        if index % 2 == 0:
            total += _CF_ODD[char]
        else:
            total += int(char) if char.isdigit() else ord(char) - ord("A")
    return chr(ord("A") + total % 26) == code[15]


def us_ssn_valid(value: str) -> bool:
    """Area not 000, 666 or 9xx; group not 00; serial not 0000."""
    area, group, serial = value.split("-")
    return area not in ("000", "666") and not area.startswith("9") and group != "00" and serial != "0000"


def _domain_allowed(domain: str, allowed: Iterable[str]) -> bool:
    domain = domain.lower()
    for rule in allowed:
        if rule.startswith("*."):
            if domain.endswith(rule[1:]) or domain == rule[2:]:
                return True
        elif domain == rule:
            return True
    return False


# ── the repository's own settings and the allowlist ──────────────────────────────

@dataclass
class RepoConfig:
    """What a repository adds: more allowed email domains and test data folders, how an email in test data is
    judged (email_block, email_block_domains), and its client names and client domains."""
    allowed_email_domains: tuple[str, ...] = ()
    test_data_paths: tuple[str, ...] = ()
    client_names: tuple[str, ...] = ()
    client_domains: tuple[str, ...] = ()
    email_block: str | None = None
    email_block_domains: tuple[str, ...] = ()
    problems: list[str] = field(default_factory=list)
    registry_path: str | None = None


def _registry_names(path: Path) -> list[str]:
    return _registry_rows(path)[0]


def _registry_rows(path: Path) -> tuple[list[str], list[str]]:
    """(client names, slugs and ids; client email domains) from a registry file. A text file has names only."""
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        rows = data.get("clients", []) if isinstance(data, dict) else data
        names: list[str] = []
        domains: list[str] = []
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, str):
                names.append(row)
            elif isinstance(row, dict):
                names += [str(row[key]) for key in ("name", "slug", "id") if isinstance(row.get(key), str)]
                listed = row.get("domains")
                if isinstance(listed, list):
                    domains += [d.strip().lower() for d in listed if isinstance(d, str) and d.strip()]
        return names, domains
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")], []


def load_repo_config(root: str | Path, path: str | Path | None = None,
                     patterns: Patterns | None = None) -> RepoConfig:
    """The repository's personal data settings (default <root>/.agentic/personal-data.json, optional) and
    its client registry: the file the settings name in client_registry, else the first default path present."""
    patterns = patterns or load_patterns()
    root = Path(root)
    config = RepoConfig()
    source = Path(path) if path is not None else root / REPO_CONFIG
    data: dict[str, Any] = {}
    if source.is_file():
        try:
            loaded = json.loads(source.read_text(encoding="utf-8-sig"))
            if not isinstance(loaded, dict):
                raise ValueError("expected a JSON object")
            data = loaded
        except (OSError, ValueError) as error:
            config.problems.append(f"{source.name} is unreadable ({type(error).__name__}: {error}); it adds nothing")
    config.allowed_email_domains = tuple(str(d).lower() for d in data.get("allowed_email_domains", []) or [])
    config.test_data_paths = tuple(str(p).strip("/").lower() for p in data.get("test_data_paths", []) or [])
    config.email_block_domains = tuple(str(d).lower() for d in data.get("email_block_domains", []) or [])
    if "email_block" in data:
        if data["email_block"] in EMAIL_BLOCK_MODES:
            config.email_block = data["email_block"]
        else:
            config.problems.append(f"{source.name}: email_block must be one of {list(EMAIL_BLOCK_MODES)}, not "
                                   f"{data['email_block']!r}; the default ({patterns.email_block}) applies")
    candidates = [data["client_registry"]] if isinstance(data.get("client_registry"), str) else list(
        patterns.registry_paths)
    for candidate in candidates:
        registry = root / candidate
        if registry.is_file():
            try:
                names, domains = _registry_rows(registry)
            except (OSError, ValueError) as error:
                config.problems.append(f"client registry {candidate} is unreadable ({type(error).__name__}); "
                                       "no client names were checked")
                break
            config.client_names = tuple(sorted({n.strip() for n in names
                                                if len(n.strip()) >= patterns.registry_min_length}))
            config.client_domains = tuple(sorted(set(domains)))
            config.registry_path = candidate
            break
        if isinstance(data.get("client_registry"), str):
            config.problems.append(f"client registry {candidate} named in {source.name} does not exist")
    return config


def content_sha256(data: bytes) -> str:
    """The sha256 a third party file entry pins: the whole file's bytes with CRLF read as LF, so a Windows checkout
    (core.autocrlf) and a CI checkout of the same commit give the same hash; any other byte changes it."""
    return hashlib.sha256(data.replace(b"\r\n", b"\n")).hexdigest()


def file_sha256(path: str | Path) -> str:
    """content_sha256 of a file on disk, read whole (never capped at MAX_BYTES)."""
    with open(path, "rb") as handle:
        return content_sha256(handle.read())


_SHA256 = re.compile(r"[0-9a-f]{64}")
_GLOB_CHARS = re.compile(r"[*?\[\]]")


@dataclass
class Allowlist:
    problems: list[str]
    exact: dict[tuple[str, str], str]
    globs: list[tuple[str, str, str]]       # (path glob, pattern or kind, reason)
    # third party or vendored files: {path: (sha256 of the whole content, reason)}; every finding in that exact file
    # is exempt while the content hashes the same, and none once it changes
    files: dict[str, tuple[str, str]] = field(default_factory=dict)
    root: Path | None = None
    _digests: dict[str, str | None] = field(default_factory=dict, repr=False)

    def file_digest(self, path: str) -> str | None:
        """The content hash of the file at path on disk under the allowlist's root (cached), None when unreadable."""
        if path not in self._digests:
            try:
                self._digests[path] = file_sha256(Path(self.root or ".") / path)
            except OSError:
                self._digests[path] = None
        return self._digests[path]

    def reason(self, path: str, pattern: str, fingerprint: str, digest: Any = None) -> str | None:
        """The entry's reason when (path, pattern, fingerprint) is allowlisted, else None. digest (path -> sha256
        or None) gives the content hash of the version being scanned (a commit, the index); without it the file on
        disk under root is hashed."""
        hit = self.exact.get((path, fingerprint))
        if hit is not None:
            return hit
        for glob, name, why in self.globs:
            if name == pattern and fnmatch.fnmatchcase(path, glob):
                return why
        pinned = self.files.get(path)
        if pinned is not None:
            actual = digest(path) if digest is not None else self.file_digest(path)
            if actual is not None and actual == pinned[0]:
                return pinned[1]
        return None


ALLOWLIST_SHAPE = ('{"entries": [{"path": "<file>", "fingerprint": "<as the scan printed it>", "reason": "<why it is '
                   'fake>"}]}; for high-entropy-string and personal data kinds an entry may instead give "pattern" '
                   'and a path glob, with a reason; for a committed third party or vendored file an entry may give '
                   '{"path": "<exact file, no glob>", "sha256": "<--allow-file prints it>", "reason": "<what the file '
                   'is and where it comes from>"}, which exempts every finding in that file while its content is '
                   'unchanged')


def load_allowlist(root: str | Path, path: str | Path | None = None,
                   patterns: Patterns | None = None) -> Allowlist:
    """The allowlist (default <root>/.agentic/secret-allowlist.json). An entry without a reason, or a malformed
    file, is a problem and allowlists nothing. A path glob entry is allowed only for the entropy rule and the
    personal data kinds: a provider key or a password needs its exact fingerprint."""
    patterns = patterns or load_patterns()
    source = Path(path) if path is not None else Path(root) / ALLOWLIST
    label = ALLOWLIST if path is None else str(path)
    empty = Allowlist([], {}, [], root=Path(root))
    if not source.is_file():
        return empty
    try:
        document = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        return Allowlist([f"{label} is unreadable ({type(error).__name__}: {error}); it must be {ALLOWLIST_SHAPE}"],
                         {}, [], root=Path(root))
    entries = document.get("entries") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        return Allowlist([f"{label} is malformed: it must be {ALLOWLIST_SHAPE}"], {}, [], root=Path(root))
    globbable = {patterns.entropy_name, *patterns.personal_kinds}
    result = Allowlist([], {}, [], root=Path(root))
    for index, entry in enumerate(entries):
        if isinstance(entry, dict) and "sha256" in entry:
            problem = _file_entry_problem(entry)
            if problem:
                result.problems.append(f"{label} entries[{index}] {problem}, so it allowlists nothing: a third party "
                                       'file entry is {"path", "sha256", "reason"} (--allow-file PATH --reason TEXT '
                                       "writes one)")
                continue
            result.files[entry["path"].replace("\\", "/")] = (entry["sha256"].lower(), entry["reason"].strip())
            continue
        if not (isinstance(entry, dict) and isinstance(entry.get("path"), str)
                and (isinstance(entry.get("fingerprint"), str) or isinstance(entry.get("pattern"), str))):
            result.problems.append(f"{label} entries[{index}] must be an object with path, fingerprint and reason, "
                                   f"as in {ALLOWLIST_SHAPE}; it allowlists nothing")
            continue
        reason = entry.get("reason")
        what = entry.get("fingerprint") or entry.get("pattern")
        if not isinstance(reason, str) or not reason.strip():
            result.problems.append(
                f"{label} entries[{index}] ({entry['path']}, {what}) gives no reason, so it allowlists nothing: "
                "say why the value is a fake (a test fixture placeholder, a documented example)")
            continue
        path_text = entry["path"].replace("\\", "/")
        if isinstance(entry.get("fingerprint"), str):
            result.exact[(path_text, entry["fingerprint"])] = reason.strip()
        elif entry["pattern"] in globbable:
            result.globs.append((path_text, entry["pattern"], reason.strip()))
        else:
            result.problems.append(
                f"{label} entries[{index}] allowlists every {entry['pattern']} in {path_text} without a "
                f"fingerprint; only {sorted(globbable)} may be allowlisted by path, so it allowlists nothing")
    return result


def _file_entry_problem(entry: dict[str, Any]) -> str | None:
    """Why a third party file entry {path, sha256, reason} is refused, or None when it is well formed."""
    path = entry.get("path")
    if not isinstance(path, str) or not path.strip():
        return "has a sha256 but no path"
    posix = path.replace("\\", "/")
    if _GLOB_CHARS.search(path):
        return f"({path}) names a glob; a third party file entry names one exact file"
    if posix.startswith("/") or re.match(r"[A-Za-z]:", posix) or ".." in PurePosixPath(posix).parts:
        return f"({path}) is not a path relative to the repository root"
    if not (isinstance(entry.get("sha256"), str) and _SHA256.fullmatch(entry["sha256"].lower())):
        return f"({path}) has a sha256 that is not 64 hex digits"
    if "fingerprint" in entry or "pattern" in entry:
        return f"({path}) mixes sha256 with fingerprint or pattern; give one kind per entry"
    reason = entry.get("reason")
    if not isinstance(reason, str) or not reason.strip():
        return f"({path}) gives no reason: say what the file is and where it comes from"
    return None


# ── matching ────────────────────────────────────────────────────────────────────────

def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _value(match: "re.Match[str]") -> str:
    return match.group(1) if match.groups() and match.group(1) else match.group(0)


def _path_skipped(path: str, globs: Iterable[str]) -> bool:
    name = PurePosixPath(path).name
    return any(fnmatch.fnmatchcase(name, glob) or fnmatch.fnmatchcase(path, glob) for glob in globs)


# ── the JavaScript and TypeScript tokenizer (shared with client_identifiers.py) ───────

_JS_REGEX_AFTER = frozenset("( , = : [ ! & | ? { } ; + - * % < > ~ ^ =>".split()) | {
    "return", "typeof", "case", "do", "else", "in", "of", "new", "delete", "void", "throw", "yield", "await",
    "instanceof", "==", "===", "!=", "!==", "&&", "||", "??", "+=", "-=", "*=", "/=", "<=", ">="}
_JS_PUNCT = re.compile(r"===|!==|=>|==|!=|<=|>=|&&|\|\||\?\?|\?\.|\+=|-=|\*=|/=|[{}()\[\];,.:?<>=!+\-*/%&|^~@#]")


def lex_js(text: str) -> list[tuple[str, int, int]]:
    """[(kind, start, end)] tokens of JavaScript or TypeScript: string, template, comment, regex, ident, number, punct.
    One tokenizer for Earned Green: client_identifiers.py (G3) uses it too."""
    tokens: list[tuple[str, int, int]] = []
    i, n = 0, len(text)
    last_sig = ""

    def scan_string(j: int, quote: str) -> int:
        j += 1
        while j < n:
            c = text[j]
            if c == "\\":
                j += 2
                continue
            if c == quote:
                return j + 1
            if c == "\n":           # an ordinary string never spans lines: stop the damage of a stray quote here
                return j
            j += 1
        return n

    def scan_template(j: int) -> int:
        j += 1
        depth = 0
        while j < n:
            c = text[j]
            if c == "\\":
                j += 2
                continue
            if depth == 0 and c == "`":
                return j + 1
            if c == "$" and j + 1 < n and text[j + 1] == "{":
                depth += 1
                j += 2
                continue
            if depth and c == "}":
                depth -= 1
            elif depth and c in "\"'":
                j = scan_string(j, c)
                continue
            elif depth and c == "`":
                j = scan_template(j)
                continue
            j += 1
        return n

    while i < n:
        c = text[i]
        if c in " \t\r\n\f\v":
            i += 1
            continue
        if text.startswith("//", i):
            end = text.find("\n", i)
            end = n if end < 0 else end
            tokens.append(("comment", i, end))
            i = end
            continue
        if text.startswith("/*", i):
            end = text.find("*/", i + 2)
            end = n if end < 0 else end + 2
            tokens.append(("comment", i, end))
            i = end
            continue
        if c in "\"'":
            end = scan_string(i, c)
            tokens.append(("string", i, end))
            last_sig = "string"
            i = end
            continue
        if c == "`":
            end = scan_template(i)
            tokens.append(("template", i, end))
            last_sig = "string"
            i = end
            continue
        if c == "/" and (last_sig == "" or last_sig in _JS_REGEX_AFTER):
            j = i + 1
            in_class = False
            while j < n and text[j] != "\n":
                if text[j] == "\\":
                    j += 2
                    continue
                if text[j] == "[":
                    in_class = True
                elif text[j] == "]":
                    in_class = False
                elif text[j] == "/" and not in_class:
                    break
                j += 1
            if j < n and text[j] == "/":
                j += 1
                while j < n and (text[j].isalnum() or text[j] == "_"):
                    j += 1
                tokens.append(("regex", i, j))
                last_sig = "regex"
                i = j
                continue
        if c.isalpha() or c in "_$":
            j = i + 1
            while j < n and (text[j].isalnum() or text[j] in "_$"):
                j += 1
            tokens.append(("ident", i, j))
            last_sig = text[i:j]
            i = j
            continue
        if c.isdigit():
            found = re.match(r"0[xXbBoO][0-9A-Fa-f_]+n?|\d[\d_]*(?:\.\d+)?(?:[eE][+-]?\d+)?n?", text[i:])
            j = i + (found.end() if found else 1)
            tokens.append(("number", i, j))
            last_sig = "number"
            i = j
            continue
        found = _JS_PUNCT.match(text, i)
        j = found.end() if found else i + 1
        tokens.append(("punct", i, j))
        last_sig = text[i:j]
        i = j
    return tokens


def _published(pattern: str, value: str, patterns: Patterns) -> bool:
    """Whether `value` is an exact published example value of `pattern` (published_fixtures: sha256 digests)."""
    if not patterns.published_fixtures:
        return False
    return (pattern, hashlib.sha256(value.encode("utf-8", "replace")).hexdigest()) in patterns.published_fixtures


def _regex_rows(text: str, patterns: Patterns, *, entropy: bool, path: str,
                entropy_rule: bool = True, skip: "frozenset[str]" = frozenset()) -> list[dict[str, Any]]:
    """The pattern file's rules over `text`: rows with line, pattern, fingerprint and the value's span (_start,
    _end). A value two patterns match is named once, by the earlier (more specific) pattern."""
    rows: list[dict[str, Any]] = []
    spans: list[tuple[int, int]] = []
    for row in patterns.secrets:
        if (not entropy and row.value_check is not None) or row.name in skip:
            continue
        for match in row.regex.finditer(text):
            value = _value(match)
            if row.placeholder_check and patterns.placeholder.search(value):
                continue
            if not value_passes(value, row.value_check) or _published(row.name, value, patterns):
                continue
            start, end = match.span(1) if match.groups() and match.group(1) else match.span()
            if any(start < b and a < end for a, b in spans):
                continue    # an earlier, more specific pattern already named this value
            spans.append((start, end))
            rows.append({"line": _line_of(text, match.start()), "pattern": row.name,
                         "fingerprint": secret_fingerprint(value), "_start": start, "_end": end,
                         "_spaced": any(char.isspace() for char in value)})
    if entropy and entropy_rule and not _path_skipped(path, patterns.entropy_skip_paths):
        for match in patterns.entropy_candidate.finditer(text):
            value = match.group(1)
            start, end = match.span(1)
            if any(start < b and a < end for a, b in spans) or not is_high_entropy(value, patterns):
                continue
            rows.append({"line": _line_of(text, start), "pattern": patterns.entropy_name,
                         "fingerprint": secret_fingerprint(value), "_start": start, "_end": end})
    return rows


def blank_ignored_urls(text: str, patterns: Patterns) -> str:
    """text with every URL of the pattern file's ignored_urls (chat webhooks: owner rule 2026-10-06) turned into
    spaces of the same length, so no secret rule sees it and every other line and column stays where it was."""
    for regex in patterns.ignored_urls:
        text = regex.sub(lambda m: " " * len(m.group(0)), text)
    return text


# Digest metadata is an ambiguous classification, never proof of safe content.
_DIGEST_PROTECTED_WORDS = frozenset({'password', 'passphrase', 'passwd', 'pwd', 'token', 'apikey', 'api', 'key', 'auth', 'bearer', 'signature', 'credential', 'secret'})
_DIGEST_HEX64 = re.compile(r'[0-9A-Fa-f]{64}\Z')
_DIGEST_LITERAL = re.compile(r'''(?:[uUrR])?(["'])[0-9A-Fa-f]{64}\1\Z''')
# Earned Green's own setup manifest (awbp/repo_setup.py MANIFEST_PATH and manifest_content, 0.7.9): exactly
# {"schema_version": 1, "earned_green_release": str, "note": str, "files": {path: sha256}}. Its files keys are file
# paths, not credential names: a path holding a protected word (tests/security/test_route_auth_inventory.py) is still
# a path, so under that exact schema only, a 64 hex value under files is digest metadata whatever its path says.
_SETUP_MANIFEST_PARTS = ('.earned-green', 'setup-manifest.json')
_SETUP_MANIFEST_KEYS = frozenset({'schema_version', 'earned_green_release', 'note', 'files'})
_SETUP_MANIFEST_REQUIRED = frozenset({'schema_version', 'files'})
_FILE_PATH_KEY = re.compile(r'[\w@+.()\[\]/-]+')
_FILE_SUFFIX = re.compile(r'[A-Za-z0-9_-]{1,10}')
_YAML_DIGEST_ENTRY = re.compile(
    r'''^(?P<lead>[ \t]*(?:-[ \t]+)*)(?:"(?P<double>[^"\\]+)"|'(?P<single>[^']+)'|(?P<plain>[^\s"'#:][^\s"'#:]*))'''
    r'''[ \t]*:(?:[ \t]+(?P<value>.*?))?[ \t]*$''')
_YAML_DIGEST_VALUE = re.compile(r'''("[0-9A-Fa-f]{64}"|'[0-9A-Fa-f]{64}'|[0-9A-Fa-f]{64})[ \t]*(?:#.*)?\Z''')


def _names_a_file(key: Any) -> bool:
    """Whether a mapping key is a relative file path, by its shape alone: no list of file names or folders.

    A key with a folder is a path when its last part has a file suffix (tests/security/test_route_auth_inventory.py:
    a credential word in a file name is still a file name) or holds no credential word (.githooks/pre-push). A bare
    name needs both (README.md, not auth.token or client_secret.json). A credential word as the suffix itself reads
    as a settings key (config/db.password), and a credential word as the last part with no suffix reads as a vault
    or settings path (secrets/api_key), so neither is a file path."""
    if not isinstance(key, str) or not _FILE_PATH_KEY.fullmatch(key):
        return False
    pure = PurePosixPath(key)
    if not pure.name or pure.is_absolute() or '..' in pure.parts:
        return False
    suffix = pure.suffix[1:]
    has_suffix = bool(_FILE_SUFFIX.fullmatch(suffix)) and not name_has_signal(suffix, _DIGEST_PROTECTED_WORDS)
    plain_name = not name_has_signal(pure.name, _DIGEST_PROTECTED_WORDS)
    return (has_suffix or plain_name) if len(pure.parts) > 1 else (has_suffix and plain_name)


def _yaml_digest_descriptors(source: str) -> list[tuple]:
    """The YAML form of a digest under a file path key: one key and digest line of a block mapping or a list item,
    with no credential name on any enclosing key. A key line of any kind opens a scope for the deeper lines, so a block
    scalar under a credential name stays under it. Flow mappings, anchors and tags get no downgrade."""
    descriptors: list[tuple] = []
    enclosing: list[tuple[int, str]] = []
    offset = 0
    for number, raw in enumerate(source.split('\n'), 1):
        line_start, offset = offset, offset + len(raw) + 1
        line = raw.rstrip('\r')
        entry = _YAML_DIGEST_ENTRY.match(line)
        if entry is None or line.lstrip().startswith('#'):
            continue
        column = entry.end('lead')
        key = entry.group('double') or entry.group('single') or entry.group('plain')
        while enclosing and enclosing[-1][0] >= column:
            enclosing.pop()
        names = tuple(name for _, name in enclosing)
        digest = _YAML_DIGEST_VALUE.match(entry.group('value') or '')
        if digest and _names_a_file(key) and not any(name_has_signal(name, _DIGEST_PROTECTED_WORDS) for name in names):
            literal = digest.group(1)
            value = literal.strip('"\'')
            start = line_start + entry.start('value')
            if line.count(value) == 1:      # the same value twice on a line is ambiguous, as in the Python form
                descriptors.append((value, number, number, start, start + len(literal), names + (key,), True))
        enclosing.append((column, key))
    return descriptors


def _digest_metadata_descriptors(source: str, fmt: str | None, path: str = "") -> list[tuple]:
    """Local complete literal metadata shapes only. No files, imports or evaluation.

    Entries contain internal value/span/name provenance. Values never enter public
    classification or coverage metadata. Unknown scopes/shapes get no downgrade.
    A 64 hex value under a key that is a file path (_names_a_file) is a digest of that file, in JSON, YAML and
    Python, entry by entry, unless a key or name around it is a credential name. An entry's last element is True for
    a value keyed by its file path (and for a files value of the setup manifest): only those may be matched in a diff
    by an added line identical to the new file's line.
    """
    if fmt == 'yaml':
        return _yaml_digest_descriptors(source)
    if fmt not in ('python', 'json'):
        return []
    try:
        if fmt == 'json':
            json.loads(source)
        tree = ast.parse(source, mode='eval' if fmt == 'json' else 'exec')
    except (SyntaxError, ValueError, RecursionError):
        return []
    nodes = list(ast.walk(tree))
    if len(nodes) > 50000:
        return []
    parents = {child: node for node in nodes for child in ast.iter_child_nodes(node)}
    lines = source.splitlines(keepends=True)
    offsets = [0]
    for line in lines:
        offsets.append(offsets[-1] + len(line))

    def span(node):
        def point(line, byte_col):
            prefix = lines[line - 1].encode('utf-8')[:byte_col].decode('utf-8')
            return offsets[line - 1] + len(prefix)
        return point(node.lineno, node.col_offset), point(node.end_lineno, node.end_col_offset)

    def constant(node):
        return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None

    def protected(name):
        return name_has_signal(name, _DIGEST_PROTECTED_WORDS)

    def artifact_path(value):
        if not isinstance(value, str) or not value or '\\' in value or ':' in value:
            return False
        path = PurePosixPath(value)
        return (not path.is_absolute() and '..' not in path.parts and '.' not in path.parts
                and not value.startswith(('~', '$', '%', '<')) and bool(path.suffix)
                and not any(char.isspace() for char in value) and not protected(value))

    def ancestry(node):
        names = []
        current = node
        while current in parents:
            parent = parents[current]
            if isinstance(parent, (ast.ClassDef, ast.Call, ast.If, ast.IfExp, ast.For, ast.AsyncFor,
                                   ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Lambda, ast.DictComp)):
                return None
            if isinstance(parent, ast.Assign):
                if not all(isinstance(target, ast.Name) for target in parent.targets):
                    return None
                names.extend(target.id for target in parent.targets)
            elif isinstance(parent, ast.AnnAssign):
                if not isinstance(parent.target, ast.Name):
                    return None
                names.append(parent.target.id)
            elif isinstance(parent, ast.Dict):
                labels = [constant(key) for key in parent.keys]
                if any(label is None for label in labels) or len(set(labels)) != len(labels):
                    return None
                for key, value in zip(parent.keys, parent.values):
                    if value is current:
                        label = constant(key)
                        if label is None:
                            return None
                        names.append(label)
            current = parent
        if any(protected(name) for name in names):
            return None
        return names

    def path_key(value):
        # A setup manifest files key: a relative POSIX file path. No suffix is required (a hook file has none) and,
        # unlike artifact_path, a protected word in it does not disqualify it: it names a file, not a credential.
        if not isinstance(value, str) or not value or '\\' in value or ':' in value:
            return False
        parts = PurePosixPath(value).parts
        return (not PurePosixPath(value).is_absolute() and '..' not in parts and '.' not in parts
                and not value.startswith(('~', '$', '%', '<')) and not any(char.isspace() for char in value))

    def setup_manifest_files():
        # The files node of a document of exactly the setup manifest schema at its path, else None. Any other key,
        # value type or files entry and the whole file gets no setup manifest treatment.
        if fmt != 'json' or tuple(PurePosixPath(path.replace('\\', '/')).parts[-2:]) != _SETUP_MANIFEST_PARTS:
            return None
        root = tree.body if isinstance(tree, ast.Expression) else None
        if not isinstance(root, ast.Dict) or any(constant(key) is None for key in root.keys):
            return None
        top = dict(zip((constant(key) for key in root.keys), root.values))
        if (len(top) != len(root.keys) or not set(top) <= _SETUP_MANIFEST_KEYS
                or not _SETUP_MANIFEST_REQUIRED <= set(top)):
            return None
        version = top['schema_version']
        if not (isinstance(version, ast.Constant) and type(version.value) is int and version.value == 1):
            return None
        if any(name in top and constant(top[name]) is None for name in ('earned_green_release', 'note')):
            return None
        files = top['files']
        if not isinstance(files, ast.Dict) or not files.keys:
            return None
        keys = [constant(key) for key in files.keys]
        if any(key is None for key in keys) or len(set(keys)) != len(keys):
            return None
        if not all(path_key(key) and isinstance(constant(value), str) and _DIGEST_HEX64.fullmatch(constant(value))
                   for key, value in zip(keys, files.values)):
            return None
        return files

    manifest_files = setup_manifest_files()
    descriptors = []
    for node in nodes:
        if not isinstance(node, ast.Dict):
            continue
        if node is manifest_files:
            for key, value_node in zip((constant(key) for key in node.keys), node.values):
                literal = ast.get_source_segment(source, value_node)
                if not literal or not _DIGEST_LITERAL.fullmatch(literal):
                    continue
                start, end = span(value_node)
                descriptors.append((constant(value_node), value_node.lineno, value_node.end_lineno, start, end,
                                    ('files', key), True))
            continue
        names = ancestry(node)
        if names is None or any(key is None or constant(key) is None for key in node.keys):
            continue
        keys = [constant(key) for key in node.keys]
        if len(set(keys)) != len(keys):
            continue
        pairs = list(zip(keys, node.values))
        selected = [(key, value, tuple(names) + (key,), True) for key, value in pairs
                    if _names_a_file(key) and isinstance(constant(value), str) and _DIGEST_HEX64.fullmatch(constant(value))]
        paths = [(key, constant(value)) for key, value in pairs if key in ('path', 'source')]
        if (len(paths) == 1 and artifact_path(paths[0][1]) and all(isinstance(value, ast.Constant) and type(value.value) in (str, bytes, int, float, complex, bool, type(None)) for _, value in pairs)):
            for key, value in pairs:
                if (key == 'sha256' or re.fullmatch(r'.*_(?:source|artifact|content)_sha256', key)):
                    if not protected(key):
                        selected.append((key, value, tuple(names) + (key,), False))
        for key, value_node, allowed_names, path_keyed in selected:
            value = constant(value_node)
            literal = ast.get_source_segment(source, value_node)
            if value is None or not _DIGEST_HEX64.fullmatch(value) or not literal or not _DIGEST_LITERAL.fullmatch(literal):
                continue
            start, end = span(value_node)
            descriptors.append((value, value_node.lineno, value_node.end_lineno, start, end, allowed_names, path_keyed))

    # A same-line repeated value outside the selected metadata is ambiguous: no
    # fingerprint-only or line-only downgrade may affect a distinct credential.
    occurrences = {}
    for node in nodes:
        value = constant(node)
        if value is not None and _DIGEST_HEX64.fullmatch(value):
            occurrences.setdefault((node.lineno, value), set()).add(span(node))
    return [entry for entry in descriptors if len(occurrences.get((entry[1], entry[0]), ())) == 1]

def _aligned_span(row: dict, text: str | None, source: str) -> tuple[int, int] | None:
    """A diff row's span in the whole new file: added lines sit at their own line numbers in `text`, so a row on a
    line identical to the same line of `source` has the same column there. None when the lines differ."""
    if text is None or '_start' not in row:
        return None
    line = row['line']
    text_lines, source_lines = text.split('\n'), source.split('\n')
    if not (1 <= line <= len(text_lines) and line <= len(source_lines)) or text_lines[line - 1] != source_lines[line - 1]:
        return None
    column = row['_start'] - (text.rfind('\n', 0, row['_start']) + 1)
    origin = sum(len(item) + 1 for item in source_lines[:line - 1])
    return origin + column, origin + column + (row['_end'] - row['_start'])


def _classify_digest_metadata_rows(rows: list[dict], source: str, fmt: str | None,
                                   path: str, coverage: list | None, classify_raw: bool = True,
                                   text: str | None = None) -> None:
    descriptors = _digest_metadata_descriptors(source, fmt, path)
    # Preserve descriptor order and every eligibility check; hash each descriptor once.
    by_fingerprint = {}
    for descriptor in descriptors:
        by_fingerprint.setdefault(secret_fingerprint(descriptor[0]), []).append(descriptor)
    for row in rows:
        if row['pattern'] != 'secret-name-assignment':
            continue
        for value, first, last, start, end, names, path_keyed in by_fingerprint.get(row['fingerprint'], ()):
            if '_start' in row:
                # Added-text offsets are not full_text offsets. Preserve BLOCK in
                # diff mode unless a parsed Context supplies aligned provenance.
                # A value keyed by its file path only: an added line identical to the new file's line aligns by
                # line and column, so the row must sit inside that value's span there.
                aligned = _aligned_span(row, text, source) if path_keyed and not classify_raw else None
                eligible = ((classify_raw and start <= row['_start'] < row['_end'] <= end)
                            or (aligned is not None and start <= aligned[0] < aligned[1] <= end))
            else:
                eligible = (row.get('_context_name') in names and row.get('_first') == first
                            and row.get('_last') == last)
            if not eligible:
                continue
            row['classification'] = 'digest-metadata'
            row['status'] = 'UNVERIFIED'
            if coverage is not None:
                note = {'path': path, 'line': row['line'],
                        'reason': 'UNVERIFIED digest metadata: literal SHA256 shape in explicit artifact metadata; credential ambiguity remains'}
                if note not in coverage:
                    coverage.append(note)
            break


def find_secrets(text: str, path: str = "", *, entropy: bool = True, patterns: Patterns | None = None,
                 full_text: str | None = None, added: "set[int] | None" = None, structured: bool = True,
                 coverage: "list[dict[str, str]] | None" = None) -> list[dict[str, Any]]:
    """Every secret in `text`: [{line, pattern, fingerprint}], by line.

    Two layers. The pattern file's rules run over `text` as written (provider formats, database URLs, the name rules
    on one line, the entropy rule). Then, for a format this module parses (parsed_format), the file is parsed and every
    credential context (an assignment, a keyword argument, a mapping entry, a getenv default, a YAML or .env entry)
    whose value is a statically known string is judged by the same rules on that value, reconstructed from
    parentheses, concatenation and line breaks (RQ-002 G-002-02). A file this module cannot parse, and a format it has
    no parser for, is appended to `coverage` as {path, reason}: its name rules ran on single lines only. In a file that
    parsed, the parser is the authority on values with spaces: a one line match whose value holds a space (the word
    before a closing quote read as a name, as in a JSX ternary of two labels) is left to the parsed contexts.

    In a diff, `text` holds only the added lines (at their line numbers) and `full_text` the whole new file: the file is
    parsed whole and a context counts only when one of its lines is in `added`. `path` names the format and lets the
    entropy rule skip lock and minified files; entropy=False leaves out the rules that judge a value by its entropy,
    the entropy rule and every pattern with a value_check (the gate's run records: machine output, whose run tokens and
    digests sit under names like token and key); structured=False runs the pattern file's rules only (what the
    PowerShell consumer can do). Chat webhook URLs (ignored_urls) are blanked first: they are never a finding
    (owner rule 2026-10-06)."""
    patterns = patterns or load_patterns()
    text = blank_ignored_urls(text, patterns)
    if full_text is not None:
        full_text = blank_ignored_urls(full_text, patterns)
    rows = _regex_rows(text, patterns, entropy=entropy, path=path)
    if structured:
        source = text if full_text is None else full_text
        fmt = parsed_format(path)
        found: list[Context] = []
        limits: list[Limit] = []
        if fmt is None:
            if coverage is not None and path:
                coverage.append({"path": path, "reason": f"no parser for {_file_type(path)} files: the name rules ran on "
                                                         "single lines only"})
        else:
            try:
                found = contexts(source, fmt, limits)
            except ParseLimit as limit:
                if coverage is not None:
                    coverage.append({"path": path, "reason": f"{limit}: the name rules ran on single lines only"})
            else:
                rows = [row for row in rows if not row.get("_spaced")]
        if added is not None:
            found = [c for c in found if any(n in added for n in range(c.first_line, c.last_line + 1))]
            limits = [row for row in limits if row[0] in added]
        extras = _context_rows(found, patterns, entropy=entropy, path=path, limits=limits)
        if coverage is not None:
            for line, name, why in limits:
                if name is None or name_has_signal(name, patterns.credential_name_words) or password_position(
                        name, patterns):
                    coverage.append({"path": path, "line": line,
                                     "reason": (f"{why}: the general parsed value judgement is skipped"
                                                if why == CONTEXT_VALUE_LIMIT_REASON else
                                                f"{why}: only the one line rules read it")})
        for extra in extras:
            if any(other["fingerprint"] == extra["fingerprint"] and extra["_first"] <= other["line"] <= extra["_last"]
                   for other in rows):
                continue
            rows.append(extra)
    if structured:
        _classify_digest_metadata_rows(rows, source, fmt, path, coverage, classify_raw=full_text is None, text=text)
    return sorted(({k: v for k, v in row.items() if not k.startswith("_")} for row in rows),
                  key=lambda r: (r["line"], r["pattern"]))


# ── parsed credential contexts (RQ-002 G-002-02) ───────────────────────────────────
# The formats this module parses. The set is closed: it is the set of parsers this file has. Any other format, and a
# file of these formats that does not parse, is a coverage limit, reported, never a silent pass. Inside a parsed file a
# construct the parser recognises but cannot reduce to a known string (a literal repeated by *, a % format of
# literals, a YAML complex key, a flow collection that never closes, a shell line whose quotes do not close) is a
# coverage limit too, by line, when its name holds a signal word or is a password position (or it has no name).
#   python      .py .pyi           ast: assignments (also to attributes and string subscripts), annotated assignments,
#                                  keyword arguments (so dict(name=...) too), dict literal entries, parameter defaults,
#                                  getenv defaults (os.getenv, os.environ.get, os.environ.setdefault); both branches of
#                                  a conditional expression; every element of a list, tuple or set
#   js          .js .jsx .mjs .cjs .ts .tsx .mts .cts   lex_js tokens: name = value, obj.name = value,
#                                  obj['name'] = value, name: value (object entries), name: Type = value, class fields,
#                                  process.env.NAME ?? value and || value; the value an expression of string literals,
#                                  template literals without placeholders, +, parentheses at any depth, array literals,
#                                  [...].join(sep) and '...'.concat(...)
#   json        .json              key and string value pairs (the file must be valid JSON)
#   yaml        .yml .yaml         block mappings (plain, single and double quoted scalars, quoted and plain scalars
#                                  continued on following lines), block scalars (| and > with chomping and indentation
#                                  indicators), flow mappings and sequences at any depth and over lines, anchors and
#                                  tags before a value, environment list entries (- NAME=value) and name/value pairs
#                                  (- name: X with value: Y, as Kubernetes writes environment variables); a complex
#                                  key (?) is a coverage limit; aliases (*name) are references, not values
#   env         .env, .env.*, *.env   NAME=value lines, quoted or not
#   toml        .toml              tomllib (the standard library): every string, and every string in an array or inline
#                                  table, under its key
#   ini         .ini .cfg          configparser (the standard library, no interpolation): every option under its name
#   dockerfile  Dockerfile, Dockerfile.*, *.dockerfile, Containerfile   ENV NAME=value ..., ENV NAME value, ARG NAME=value
#   shell       .sh .bash .zsh .ksh   NAME=value words (after export, readonly, local, declare or typeset), read the way
#                                  the shell splits words (shlex)
# A value is statically known when it is a string literal, an f-string or template literal without placeholders, a
# + concatenation of those (in parentheses at any depth or not, over lines or not) or a join of literals.

JS_SUFFIXES = frozenset({".js", ".jsx", ".mjs", ".cjs", ".ts", ".tsx", ".mts", ".cts"})
SHELL_SUFFIXES = frozenset({".sh", ".bash", ".zsh", ".ksh"})
# The shortest literal in a password position that counts: the {8,} of password-assignment and getenv-password-default
# (the tests check the two agree). Length is not spelling: shorter test values (user:p@host) stay out, any spelling in.
PASSWORD_MIN_LENGTH = 8
# The existing parsed-value judgement cap; values beyond it report incomplete coverage.
MAX_CONTEXT_VALUE_CHARS = 4096
CONTEXT_VALUE_LIMIT_REASON = f"a parsed string exceeds the {MAX_CONTEXT_VALUE_CHARS} character judgement limit"
PASSWORD_PATTERNS = frozenset({"password-assignment", "getenv-password-default"})


class ParseLimit(Exception):
    """A file of a parsed format that this module could not parse."""


@dataclass(frozen=True)
class Context:
    name: str
    value: str
    first_line: int
    last_line: int
    kind: str           # "assign", "getenv", "env" or "item" (an element of a list, tuple, set or sequence)


# A construct inside a parsed file that the parser could not reduce: (line, the name it sits under or None, why).
Limit = tuple


def _file_type(path: str) -> str:
    pure = PurePosixPath(path.lower())
    return pure.suffix if pure.suffix else "extensionless"


def parsed_format(path: str) -> str | None:
    """The parser for `path` (python, js, json, yaml, env, toml, ini, dockerfile, shell), or None for a format this
    module does not parse."""
    pure = PurePosixPath(path.replace("\\", "/").lower())
    if pure.suffix in (".py", ".pyi"):
        return "python"
    if pure.suffix in JS_SUFFIXES:
        return "js"
    if pure.suffix == ".json":
        return "json"
    if pure.suffix in (".yml", ".yaml"):
        return "yaml"
    if pure.name == ".env" or pure.name.startswith(".env.") or pure.suffix == ".env":
        return "env"
    if pure.suffix == ".toml":
        return "toml"
    if pure.suffix in (".ini", ".cfg"):
        return "ini"
    if (pure.name in ("dockerfile", "containerfile") or pure.name.startswith(("dockerfile.", "containerfile."))
            or pure.suffix in (".dockerfile", ".containerfile")):
        return "dockerfile"
    if pure.suffix in SHELL_SUFFIXES:
        return "shell"
    return None


def contexts(text: str, fmt: str, limits: "list[Limit] | None" = None) -> list[Context]:
    """The credential contexts of `text` in format `fmt` whose value is a statically known string. ParseLimit when
    the file does not parse; constructs recognised but not reduced are appended to `limits` as (line, name, why)."""
    limits = limits if limits is not None else []
    parsers = {"python": _py_contexts, "js": _js_contexts, "json": _json_contexts, "yaml": _yaml_contexts,
               "env": _env_contexts, "toml": _toml_contexts, "ini": _ini_contexts, "dockerfile": _docker_contexts,
               "shell": _shell_contexts}
    if fmt not in parsers:
        raise ValueError(f"unknown format {fmt}")
    return parsers[fmt](text, limits)


def name_tokens(name: str) -> list[str]:
    """`name` split at separators, digits and camel case, lower cased: apiKey and API_KEY are [api, key]."""
    return [part.lower() for part in re.findall(r"[A-Z]+(?=[A-Z][a-z])|[A-Z]?[a-z]+|[A-Z]+|[0-9]+", name)]


def name_has_signal(name: str, words: Iterable[str]) -> bool:
    """Whether a token of `name` is a signal word or a compound made only of signal words (an optional plural s):
    the Python statement of what the name rules' regexes match (checked against them in the tests)."""
    vocabulary = tuple(words)

    def composed(token: str) -> bool:
        if not token:
            return True
        return any(token.startswith(word) and composed(token[len(word):]) for word in vocabulary)
    return any(composed(token) or (token.endswith("s") and composed(token[:-1]) and token[:-1])
               for token in name_tokens(name))


_SYNTH_NAME = re.compile(r"[^A-Za-z0-9_.-]+")
_POSITION_CACHE: dict[tuple[int, str], bool] = {}


def password_position(name: str, patterns: Patterns) -> bool:
    """Whether `name` is a password position: the name password-assignment reads as one (its last tokens a password word
    or a credential phrase). Asked of that pattern's own regex, so the pattern file stays the one statement of it."""
    key = (id(patterns), name)
    if key not in _POSITION_CACHE:
        synth = _SYNTH_NAME.sub("_", name).strip("_")
        row = next((r for r in patterns.secrets if r.name == "password-assignment"), None)
        _POSITION_CACHE[key] = bool(synth and row and row.regex.match(f'{synth} = "Aa1Bb2Cc3Dd4"'))
    return _POSITION_CACHE[key]


def _py_static(node: Any) -> str | None:
    if isinstance(node, ast.Constant):
        if isinstance(node.value, bytes):
            return node.value.decode("utf-8", "replace")
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        parts = [_py_static(value) for value in node.values]
        return "".join(parts) if all(isinstance(part, str) for part in parts) else None    # type: ignore[arg-type]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _py_static(node.left), _py_static(node.right)
        return left + right if left is not None and right is not None else None
    if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "join"
            and len(node.args) == 1 and not node.keywords and isinstance(node.args[0], (ast.List, ast.Tuple))):
        separator = _py_static(node.func.value)
        items = [_py_static(item) for item in node.args[0].elts]
        if separator is not None and all(isinstance(item, str) for item in items):
            return separator.join(items)    # type: ignore[arg-type]
    return None


def _py_literal_only(node: Any) -> bool:
    """Whether `node` is built from literals alone (no name, no plain call) and holds a string: a value fixed in the
    source that _py_static could not reduce is then a coverage limit, not a silent pass."""
    has_string = False
    for sub in ast.walk(node):
        if isinstance(sub, (ast.Name, ast.Lambda, ast.Await, ast.Yield, ast.YieldFrom, ast.NamedExpr, ast.Starred,
                            ast.ListComp, ast.SetComp, ast.DictComp, ast.GeneratorExp)):
            return False
        if isinstance(sub, ast.Call) and not isinstance(sub.func, ast.Attribute):
            return False
        if isinstance(sub, ast.Constant) and isinstance(sub.value, (str, bytes)):
            has_string = True
    return has_string


def _py_target(node: Any) -> str | None:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    if isinstance(node, ast.Subscript):
        return _py_static(node.slice)
    return None


def _py_getenv(call: ast.Call) -> tuple[str, Any] | None:
    func = call.func
    is_getenv = (isinstance(func, ast.Name) and func.id == "getenv") or (
        isinstance(func, ast.Attribute) and (func.attr == "getenv" or (
            func.attr in ("get", "setdefault") and (
                (isinstance(func.value, ast.Attribute) and func.value.attr == "environ")
                or (isinstance(func.value, ast.Name) and func.value.id == "environ")))))
    if not is_getenv or not call.args:
        return None
    name = _py_static(call.args[0])
    default = call.args[1] if len(call.args) > 1 else next((kw.value for kw in call.keywords if kw.arg == "default"), None)
    return (name, default) if name is not None and default is not None else None


def _py_adjacent_augmented(tree: Any) -> dict[int, tuple[str | None, int]]:
    """Resolve only an immediately preceding literal binding in the same statement block.

    No branch, loop, closure, alias, attribute, invocation or overloaded value inference.
    Numeric operations establish absence of string literals, not runtime success.
    """
    resolved: dict[int, tuple[str | None, int]] = {}
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    def block(statements: list[Any]) -> None:
        for index, statement in enumerate(statements):
            if not isinstance(statement, ast.AugAssign) or not isinstance(statement.target, ast.Name) or index == 0:
                continue
            previous = statements[index - 1]
            prior_value = None
            if (isinstance(previous, ast.Assign) and len(previous.targets) == 1
                    and isinstance(previous.targets[0], ast.Name)
                    and previous.targets[0].id == statement.target.id):
                prior_value = previous.value
            elif (isinstance(previous, ast.AnnAssign) and isinstance(previous.target, ast.Name)
                    and previous.target.id == statement.target.id and isinstance(previous.annotation, ast.Name)):
                prior_value = previous.value
            if prior_value is None:
                continue
            left, right = _py_static(prior_value), _py_static(statement.value)
            string_types_known = not any(isinstance(part, ast.Constant) and isinstance(part.value, bytes)
                    for operand in (prior_value, statement.value) for part in ast.walk(operand))
            if isinstance(statement.op, ast.Add) and string_types_known and left is not None and right is not None:
                resolved[id(statement)] = (left + right, previous.lineno)
            elif (isinstance(prior_value, ast.Constant) and type(prior_value.value) in (int, float, complex, bool)
                    and isinstance(statement.value, ast.Constant) and type(statement.value.value) in (int, float, complex, bool)
                    and isinstance(statement.op, (ast.Add, ast.Sub, ast.Mult, ast.Div, ast.FloorDiv, ast.Mod, ast.Pow))):
                resolved[id(statement)] = (None, previous.lineno)
    for parent in ast.walk(tree):
        scope = parent
        while not isinstance(scope, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)) and id(scope) in parents:
            scope = parents[id(scope)]
        if isinstance(scope, ast.ClassDef):
            continue
        for _, value in ast.iter_fields(parent):
            if isinstance(value, list) and value and all(isinstance(item, ast.stmt) for item in value):
                block(value)
    return resolved


def _py_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    try:
        tree = ast.parse(text)
    except (SyntaxError, ValueError) as error:
        raise ParseLimit(f"Python syntax this interpreter cannot parse (line {getattr(error, 'lineno', '?')})") from None
    out: list[Context] = []
    augmented = _py_adjacent_augmented(tree)
    parents = {id(child): parent for parent in ast.walk(tree) for child in ast.iter_child_nodes(parent)}
    previous = {}
    for parent in ast.walk(tree):
        for _, sequence in ast.iter_fields(parent):
            if isinstance(sequence, list) and sequence and all(isinstance(item, ast.stmt) for item in sequence):
                previous.update({id(item): sequence[index - 1] if index else None for index, item in enumerate(sequence)})

    def augmented_reason(node: Any) -> str:
        family = "unknown binding or operator"
        if isinstance(node.target, (ast.Attribute, ast.Subscript)):
            family = "attribute or alias"
        else:
            ancestor = parents.get(id(node))
            while ancestor is not None:
                if isinstance(ancestor, (ast.For, ast.AsyncFor, ast.While)):
                    family = "control flow"
                    break
                if isinstance(ancestor, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    if any(isinstance(item, (ast.Nonlocal, ast.Global)) and node.target.id in item.names
                            for item in ast.walk(ancestor)):
                        family = "closure binding"
                    break
                ancestor = parents.get(id(ancestor))
            if family == "unknown binding or operator":
                prior = previous.get(id(node))
                if isinstance(prior, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.Try, ast.With, ast.AsyncWith, ast.Match)):
                    family = "control flow"
                elif _py_static(node.value) is None and not isinstance(node.value, ast.Constant):
                    family = "unknown operand"
        return "a Python augmented assignment with " + family + " whose value needs data flow across statements"

    def mapping(names: tuple[tuple[str, str], ...], node: Any, kind: str) -> None:
        def unknown(where: Any, family: str) -> None:
            line = getattr(where, "lineno", getattr(node, "lineno", 1))
            for context_name in dict.fromkeys(name for name, _ in names):
                limits.append((line, context_name, "a Python mapping " + family + " whose value is unknown"))
        if isinstance(node, ast.DictComp):
            unknown(node, "comprehension")
            return
        if isinstance(node, ast.Dict):
            inherited = tuple((name, "item" if prior_kind == "assign" else prior_kind) for name, prior_kind in names)
            for key, item in zip(node.keys, node.values):
                if key is None:
                    unknown(item, "unpack")
                    continue
                key_name = _py_static(key)
                known_key = isinstance(key, ast.Constant) and type(key.value) in (str, bytes, int, float, complex, bool, type(None))
                if key_name is None and not known_key:
                    unknown(key, "key")
                mapping(inherited + (((key_name, kind),) if key_name else ()), item, kind)
            return
        if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
            inherited = tuple((name, "item" if prior_kind == "assign" else prior_kind) for name, prior_kind in names)
            for item in node.elts:
                mapping(inherited, item, kind)
            return
        value = _py_static(node)
        if value is not None:
            for context_name, context_kind in dict.fromkeys(names):
                out.append(Context(context_name, value, node.lineno, getattr(node, "end_lineno", node.lineno), context_kind))
        elif not (isinstance(node, ast.Constant) and type(node.value) in (int, float, complex, bool, type(None))):
            unknown(node, "value")

    def add(name: str | None, where: Any, value_node: Any, kind: str = "assign") -> None:
        if not name or value_node is None:
            return
        if isinstance(value_node, (ast.Dict, ast.DictComp)):
            mapping(((name, kind),), value_node, kind)
            return
        if isinstance(value_node, ast.IfExp):           # both branches are literals the code ships
            add(name, where, value_node.body, kind)
            add(name, where, value_node.orelse, kind)
            return
        if isinstance(value_node, (ast.List, ast.Tuple, ast.Set)):
            for item in value_node.elts:
                add(name, item, item, "item" if kind == "assign" else kind)
            return
        value = _py_static(value_node)
        lines = [n for n in (getattr(where, "lineno", None), getattr(value_node, "lineno", None)) if n]
        if value is not None:
            ends = [n for n in (getattr(where, "end_lineno", None), getattr(value_node, "end_lineno", None)) if n]
            out.append(Context(name, value, min(lines), max(ends + lines), kind))
        elif lines and _py_literal_only(value_node):
            limits.append((min(lines), name, "a Python string expression of literals this parser does not reduce"))
        elif lines and isinstance(value_node, (ast.Dict, ast.DictComp)):
            limits.append((min(lines), name, "a Python mapping whose complete value this parser does not reduce"))

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if (isinstance(target, (ast.Tuple, ast.List)) and isinstance(node.value, (ast.Tuple, ast.List))
                        and len(target.elts) == len(node.value.elts)):
                    for one, value in zip(target.elts, node.value.elts):
                        add(_py_target(one), one, value)
                else:
                    add(_py_target(target), target, node.value)
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            add(_py_target(node.target), node.target, node.value)
        elif isinstance(node, ast.NamedExpr):
            add(_py_target(node.target), node.target, node.value)
        elif isinstance(node, ast.AugAssign):
            name = _py_target(node.target)
            if name and id(node) in augmented:
                value, start_line = augmented[id(node)]
                if value is not None:
                    out.append(Context(name, value, start_line, node.end_lineno, "assign"))
            elif name:
                limits.append((node.lineno, name, augmented_reason(node)))
        elif isinstance(node, ast.Call):
            for keyword in node.keywords:
                if keyword.arg:
                    add(keyword.arg, keyword, keyword.value)
            func = node.func
            callee = func.attr if isinstance(func, ast.Attribute) else func.id if isinstance(func, ast.Name) else ""
            if isinstance(func, ast.Attribute) and callee in ("update", "__setitem__", "setdefault", "pop", "clear"):
                mutation_name = _py_target(func.value)
                if mutation_name:
                    limits.append((node.lineno, mutation_name, "a Python mapping mutation whose effect is unknown"))
            if callee == "setattr" and len(node.args) == 3:          # setattr(obj, "name", value)
                add(_py_static(node.args[1]), node, node.args[2])
            elif callee in ("putenv", "setdefault", "__setitem__") and len(node.args) == 2:
                add(_py_static(node.args[0]), node, node.args[1])    # os.putenv("NAME", value), d.setdefault(...)
            env = _py_getenv(node)
            if env:
                add(env[0], node, env[1], "getenv")
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if key is not None:
                    add(_py_static(key), key, value)
        elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            arguments = node.args
            positional = arguments.posonlyargs + arguments.args
            for arg, default in zip(positional[len(positional) - len(arguments.defaults):], arguments.defaults):
                add(arg.arg, arg, default)
            for arg, default in zip(arguments.kwonlyargs, arguments.kw_defaults):
                add(arg.arg, arg, default)
    return out


class _LineIndex:
    def __init__(self, text: str) -> None:
        self.starts = [0] + [m.end() for m in re.finditer("\n", text)]

    def line(self, offset: int) -> int:
        return bisect.bisect_right(self.starts, offset)


_JS_ESCAPE = re.compile(r"\\(x[0-9A-Fa-f]{2}|u\{[0-9A-Fa-f]+\}|u[0-9A-Fa-f]{4}|\r?\n|.)", re.S)
_JS_SIMPLE = {"n": "\n", "t": "\t", "r": "\r", "b": "\b", "f": "\f", "v": "\v", "0": "\0"}


def _js_unescape(body: str) -> str:
    def one(match: "re.Match[str]") -> str:
        code = match.group(1)
        if code[0] == "x" and len(code) == 3:
            return chr(int(code[1:], 16))
        if code[0] == "u" and len(code) > 1:
            return chr(int(code[2:-1] if code[1] == "{" else code[1:], 16))
        if code in ("\n", "\r\n"):
            return ""
        return _JS_SIMPLE.get(code, code)
    return _JS_ESCAPE.sub(one, body)


def _js_literal(token: str, kind: str) -> str | None:
    if len(token) < 2:
        return None
    if kind == "string" and token[0] in "\"'" and token[-1] == token[0]:
        return _js_unescape(token[1:-1])
    if kind == "template" and token[0] == "`" and token[-1] == "`" and "${" not in token:
        return _js_unescape(token[1:-1])
    return None


# After a value, a token that carries the expression on (a call, a member, an operator): the value is not the whole
# expression. An arithmetic operator after literals is literal only but not reduced (a coverage limit).
_JS_CONTINUES = frozenset({".", "[", "(", "?.", "?", "??", "||", "&&", "+", "-", "*", "/", "%", "instanceof", "in", "|", "&", "^",
                           "<", ">", "<=", ">=", "==", "===", "!=", "!=="})
_JS_ARITHMETIC = frozenset({"-", "*", "/", "%"})


def _js_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    tokens = [t for t in lex_js(text) if t[0] != "comment"]
    index = _LineIndex(text)
    count = len(tokens)

    def word(i: int) -> str:
        return text[tokens[i][1]:tokens[i][2]] if 0 <= i < count else ""

    def kind_of(i: int) -> str:
        return tokens[i][0] if 0 <= i < count else ""

    # An expression result: (kind, value, next token index); kind is "str" (value a string), "list" (a list of
    # results), "num", "unreduced" (literals only, not reduced) or "dynamic" (it reads something at run time).
    def items(j: int, closer: str) -> tuple[str, list, int]:
        found: list = []
        if word(j) == closer:
            return "ok", found, j + 1
        while j < count:
            kind, value, j = expr(j)
            if kind == "dynamic":
                return "dynamic", found, j
            found.append((kind, value))
            if word(j) == ",":
                j += 1
                if word(j) == closer:
                    return "ok", found, j + 1
                continue
            if word(j) == closer:
                return "ok", found, j + 1
            return "dynamic", found, j
        return "dynamic", found, j

    def primary(j: int) -> tuple[str, Any, int]:
        w, kind = word(j), kind_of(j)
        if w == "(":
            result = expr(j + 1)
            if result[0] == "dynamic" or word(result[2]) != ")":
                return "dynamic", None, result[2]
            result = (result[0], result[1], result[2] + 1)
        elif kind in ("string", "template"):
            literal = _js_literal(w, kind)
            if literal is None:
                return "dynamic", None, j + 1          # a template literal with a placeholder
            result = ("str", literal, j + 1)
        elif w == "[":
            state, found, k = items(j + 1, "]")
            if state == "dynamic":
                return "dynamic", None, k
            result = ("list", found, k)
        elif kind == "number":
            result = ("num", w, j + 1)
        else:
            return "dynamic", None, j + 1
        k = result[2]
        while word(k) in (".", "[") and result[0] != "dynamic":
            if word(k) == "[":                       # 'abc'[0], ['a', 'b'][1]: literals, not reduced
                inner = expr(k + 1)
                if inner[0] == "dynamic" or word(inner[2]) != "]":
                    return "dynamic", None, inner[2]
                result, k = ("unreduced", None, inner[2] + 1), inner[2] + 1
                continue
            if kind_of(k + 1) != "ident":
                return "dynamic", None, k
            method = word(k + 1)
            if word(k + 2) != "(":
                result, k = ("unreduced", None, k + 2), k + 2      # 'abc'.length
                continue
            state, args, k = items(k + 3, ")")
            if state == "dynamic":
                return "dynamic", None, k
            if (method == "join" and result[0] == "list" and all(a[0] == "str" for a in result[1])
                    and len(args) <= 1 and all(a[0] == "str" for a in args)):
                separator = args[0][1] if args else ","
                result = ("str", separator.join(a[1] for a in result[1]), k)
            elif method == "concat" and result[0] == "str" and all(a[0] == "str" for a in args):
                result = ("str", result[1] + "".join(a[1] for a in args), k)
            else:
                result = ("unreduced", None, k)
        return result

    def expr(j: int) -> tuple[str, Any, int]:
        result = primary(j)
        while result[0] != "dynamic" and word(result[2]) == "+":
            right = primary(result[2] + 1)
            if right[0] == "dynamic":
                return right
            if result[0] == "str" and right[0] == "str":
                result = ("str", result[1] + right[1], right[2])
            else:
                result = ("unreduced", None, right[2])
        if result[0] in ("str", "list", "num", "unreduced") and word(result[2]) in _JS_ARITHMETIC and not (
                word(result[2]) == "/" and word(result[2] + 1) == ">"):
            right = expr(result[2] + 1)
            return ("dynamic", None, right[2]) if right[0] == "dynamic" else ("unreduced", None, right[2])
        return result

    out: list[Context] = []

    def inside_jsx_tag(i: int) -> bool:
        depth = 0
        for k in range(i - 1, -1, -1):
            w = word(k)
            if w in (")", "]", "}"):
                depth += 1
            elif w in ("(", "[", "{"):
                depth -= 1
                if depth < 0:
                    break
            elif depth == 0:
                if w in (";", ">"):
                    break
                if w == "<":
                    return kind_of(k + 1) == "ident" and word(k - 1) in ("", "=", "(", "[", "{", "return", "=>", "?", ":", ">", "&&", "||")
        return False

    def has_conditional(j: int, jsx: bool = False) -> bool:
        """Recognise a conditional inside this value without claiming to evaluate its branches."""
        start = j
        stack: list[str] = []
        closers = {"(": ")", "[": "]", "{": "}"}
        while j < count:
            token = word(j)
            if not stack and jsx and token in (">", "/"):
                break
            # A line break may end a complete value even without a semicolon. Keep operators,
            # calls and member accesses attached, but do not borrow a later statement's ternary.
            if not stack and j > start and "\n" in text[tokens[j - 1][2]:tokens[j][1]]:
                previous = word(j - 1)
                prefix = {"await", "new", "typeof", "void", "delete", "yield", "throw"}
                complete = (kind_of(j - 1) in ("ident", "string", "template", "number", "regex")
                            and previous not in prefix) or previous in (")", "]", "}")
                # Postfix non-null assertions and increments finish a value, unlike unary !
                # or a binary + awaiting its right operand.
                operand = lambda k: kind_of(k) in ("ident", "string", "template", "number", "regex") or word(k) in (")", "]", "}")
                complete = complete or (previous == "!" and operand(j - 2)) or (
                    previous in ("+", "-") and word(j - 2) == previous and operand(j - 3))
                if complete and token not in _JS_CONTINUES and token not in (":", ")", "]", "}"):
                    break
            if not stack and j > start and kind_of(j) == "ident" and word(j + 1) == "=":
                break
            if token == "?":
                return True
            if token in closers:
                stack.append(closers[token])
            elif token in (")", "]", "}"):
                if not stack or stack.pop() != token:
                    break
            elif not stack and token in (";", ","):
                break
            j += 1
        return False

    def value_at(name: str, i: int, j: int, kind: str) -> None:
        # Conditional coverage is independent of whether the small literal reducer recognises
        # the condition's syntax, including TypeScript assertions.
        if has_conditional(j, inside_jsx_tag(i)):
            limits.append((index.line(tokens[i][1]), name, "a JavaScript conditional expression whose branches this parser does not reduce"))
            return
        try:
            result = expr(j)
        except RecursionError:
            limits.append((index.line(tokens[i][1]), name, "a JavaScript expression nested too deep to read"))
            return
        end = result[2]
        if result[0] == "dynamic" or (word(end) in _JS_CONTINUES and not (word(end) == "/" and word(end + 1) == ">")):
            return                                       # (a JSX attribute closes its tag with />)
        first, last = index.line(tokens[i][1]), index.line(tokens[max(j, end - 1)][2] - 1)
        if result[0] == "str":
            out.append(Context(name, result[1], first, last, kind))
        elif result[0] == "list":
            for item_kind, value in result[1]:
                if item_kind == "str":
                    out.append(Context(name, value, first, last, "item" if kind == "assign" else kind))
                elif item_kind == "unreduced":
                    limits.append((first, name, "a JavaScript string expression of literals this parser does not "
                                                "reduce"))
        elif result[0] == "unreduced":
            limits.append((first, name, "a JavaScript string expression of literals this parser does not reduce"))

    for i in range(count):
        kind = tokens[i][0]
        if kind not in ("ident", "string") or word(i - 1) in ("case", "?"):
            continue
        name = word(i) if kind == "ident" else _js_literal(word(i), "string")
        j = i + 1
        if kind == "string" and word(i - 1) == "[" and word(j) == "]":
            if word(j + 1) != "=":
                continue
            j += 1                                       # obj['name'] = value
        elif word(i - 1) in (".", "?."):
            if word(j) != "=":                           # obj.name = value; obj.name: is a ternary's branch
                continue
        elif word(j) == ":" and j + 1 < count and tokens[j + 1][0] == "ident" and word(j + 2) == "=":
            j += 2                                       # name: Type = value (TypeScript)
        if word(j) not in ("=", ":"):
            continue
        if name:
            value_at(name, i, j + 1, "assign")
    for i in range(count - 4):
        if not (word(i) == "process" and word(i + 1) == "." and word(i + 2) == "env"):
            continue
        if word(i + 3) == "." and tokens[i + 4][0] == "ident":
            name, k = word(i + 4), i + 5
        elif word(i + 3) == "[" and i + 5 < count and tokens[i + 4][0] == "string" and word(i + 5) == "]":
            name, k = _js_literal(word(i + 4), "string"), i + 6
        else:
            continue
        if word(k) in ("??", "||") and name:
            value_at(name, i, k + 1, "getenv")
    return out


_JSON_STRING = re.compile(r'"(?:[^"\\]|\\.)*"', re.S)


def _json_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    try:
        json.loads(text)
    except ValueError as error:
        raise ParseLimit(f"not valid JSON ({type(error).__name__} at line {getattr(error, 'lineno', '?')})") from None
    index = _LineIndex(text)
    strings = list(_JSON_STRING.finditer(text))
    out: list[Context] = []
    for key, value in zip(strings, strings[1:]):
        if text[key.end():value.start()].strip() != ":":
            continue
        try:
            name, literal = json.loads(key.group(0)), json.loads(value.group(0))
        except ValueError:
            continue
        out.append(Context(name, literal, index.line(key.start()), index.line(value.end() - 1), "assign"))
    return out


# ── YAML ──
_YAML_ENTRY = re.compile(r"""^([ \t]*(?:-[ \t]+)*)(?:"((?:[^"\\]|\\.)+)"|'((?:[^']|'')+)'|([A-Za-z0-9_$][A-Za-z0-9_.$ -]*?))"""
                         r"""[ \t]*:(?:[ \t]+(.*?))?[ \t]*$""")
_YAML_ENV_ITEM = re.compile(r"""^[ \t]*-[ \t]+(["']?)([A-Za-z_][A-Za-z0-9_]*)=(.*?)\1[ \t]*$""")
_YAML_BLOCK = re.compile(r"^([|>])([1-9]?)([+-]?)([1-9]?)[ \t]*(?:#.*)?$")
_YAML_PROPERTIES = re.compile(r"^(?:[&!][^ \t]*[ \t]+)+")


class _FlowError(ValueError):
    pass


def _yaml_quoted(raw: str) -> str | None:
    """A complete single or double quoted YAML scalar (an optional comment after it), else None."""
    if raw[:1] == '"':
        found = re.match(r'"((?:[^"\\]|\\.)*)"(?:[ \t]+#.*)?$', raw, re.S)
        if not found:
            return None
        try:
            return json.loads('"' + found.group(1).replace("\n", "\\n") + '"')
        except ValueError:
            return found.group(1)
    if raw[:1] == "'":
        found = re.match(r"'((?:[^']|'')*)'(?:[ \t]+#.*)?$", raw, re.S)
        return found.group(1).replace("''", "'") if found else None
    return None


def _yaml_fold(quoted: str) -> str:
    """A quoted YAML scalar written over lines as one line: in double quotes an escaped line break joins with nothing,
    and every other line break with the spaces around it becomes one space."""
    if quoted[:1] == '"':
        quoted = re.sub(r"\\\n[ \t]*", "", quoted)
    return re.sub(r"[ \t]*\n[ \t]*", " ", quoted)


def _yaml_scalar(raw: str | None) -> str | None:
    raw = _YAML_PROPERTIES.sub("", (raw or "").strip()).strip()
    if not raw:
        return None
    if raw[0] in "\"'":
        return _yaml_quoted(raw)
    if raw[0] in "*|>{[%@`#":
        return None
    return re.split(r"[ \t]+#", raw, maxsplit=1)[0].strip() or None


def _flow_parse(s: str, i: int) -> tuple[Any, int]:
    """One YAML flow node from s[i:]: ("map", [(key, value)]), ("seq", [node]) or ("str", text, offset); _FlowError when
    it does not close or is malformed."""
    n = len(s)

    def skip(k: int) -> int:
        while k < n and s[k] in " \t\r\n":
            k += 1
        if k < n and s[k] == "#" and (k == 0 or s[k - 1] in " \t\n"):
            end = s.find("\n", k)
            return skip(n if end < 0 else end)
        return k

    def node(k: int, stops: str) -> tuple[Any, int]:
        k = skip(k)
        if k >= n:
            raise _FlowError("the flow collection does not close")
        while s[k] in "&!":                                   # an anchor or a tag before the node
            end = k
            while end < n and s[end] not in " \t\r\n,]}":
                end += 1
            k = skip(end)
        c = s[k]
        if c in "{[":
            closer = "}" if c == "{" else "]"
            pairs: list = []
            k = skip(k + 1)
            while True:
                if k >= n:
                    raise _FlowError("the flow collection does not close")
                if s[k] == closer:
                    break
                first, k = node(k, ":,}]" if c == "{" else ",]")
                k = skip(k)
                if k < n and s[k] == ":":
                    second, k = node(k + 1, ",}]")
                    pairs.append((first, second))
                else:
                    pairs.append((first, None) if c == "{" else first)
                k = skip(k)
                if k < n and s[k] == ",":
                    k = skip(k + 1)
                elif k < n and s[k] != closer:
                    raise _FlowError(f"unexpected {s[k]!r} in a flow collection")
            return ("map" if c == "{" else "seq", pairs), k + 1
        if c in "\"'":
            j = k + 1
            while j < n:
                if c == '"' and s[j] == "\\":
                    j += 2
                    continue
                if s[j] == c:
                    if c == "'" and j + 1 < n and s[j + 1] == "'":
                        j += 2
                        continue
                    break
                j += 1
            if j >= n:
                raise _FlowError("a quoted scalar does not close")
            body = s[k:j + 1]
            value = _yaml_quoted(_yaml_fold(body))
            return ("str", value if value is not None else body[1:-1], k), j + 1
        if c == "*":
            j = k
            while j < n and s[j] not in ",]} \t\r\n":
                j += 1
            return ("alias", None, k), j
        j = k
        while j < n:
            if s[j] in ",]}" and s[j] in stops + ",]}":
                break
            if s[j] == ":" and ":" in stops and (j + 1 >= n or s[j + 1] in " \t\r\n,]}"):
                break
            if s[j] == "#" and s[j - 1] in " \t":
                break
            j += 1
        text = re.sub(r"[ \t]*\n[ \t]*", " ", s[k:j]).strip()
        return ("str", text, k), j

    return node(i, ",]}")


def _flow_contexts(node: Any, name: str | None, line_of: Any, out: list[Context], kind: str = "env") -> None:
    """Contexts from a flow node: key and scalar pairs, a name/value pair, and every scalar of a sequence under its key."""
    if node is None:
        return
    if node[0] == "str" and name and node[1]:
        out.append(Context(name, node[1], line_of(node[2]), line_of(node[2]), kind))
    elif node[0] == "seq":
        for item in node[1]:
            _flow_contexts(item, name, line_of, out, "item")
    elif node[0] == "map":
        scalars = {k[1]: v for k, v in node[1] if k and k[0] == "str" and v is not None and v[0] == "str"}
        if isinstance(scalars.get("name"), tuple) and isinstance(scalars.get("value"), tuple) and scalars["name"][1]:
            value = scalars["value"]
            if value[1]:
                out.append(Context(scalars["name"][1], value[1], line_of(value[2]), line_of(value[2]), "env"))
        for key, value in node[1]:
            if key and key[0] == "str" and key[1]:
                _flow_contexts(value, key[1], line_of, out)


def _flow_region(lines: list[str], start: int, column: int) -> tuple[str, int] | None:
    """The text of a flow collection that opens at lines[start][column], up to the line where it closes (quotes and
    comments respected), and that line's index; None when it never closes."""
    depth, quote = 0, ""
    for number in range(start, len(lines)):
        line = lines[number]
        k = column if number == start else 0
        while k < len(line):
            c = line[k]
            if quote:
                if quote == '"' and c == "\\":
                    k += 2
                    continue
                if c == quote:
                    quote = ""
            elif c in "\"'" and (k == 0 or line[k - 1] in " \t,[{:"):
                quote = c
            elif c == "#" and (k == 0 or line[k - 1] in " \t"):
                break
            elif c in "{[":
                depth += 1
            elif c in "}]":
                depth -= 1
                if depth == 0:
                    return "\n".join([lines[start][column:]] + lines[start + 1:number + 1]), number
            k += 1
    return None


def _yaml_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    lines = text.split("\n")
    out: list[Context] = []
    pending: dict[int, tuple[str, int]] = {}      # key column of a list item -> (its name: value, line)
    parents: list[tuple[int, str]] = []           # (column, name) of each open key whose value is a nested block
    i = 0

    def indent(line: str) -> int:
        return len(line) - len(line.lstrip(" \t"))

    def flow(start: int, column: int, name: str | None) -> int:
        region = _flow_region(lines, start, column)
        if region is None:
            limits.append((start + 1, None, "a YAML flow collection that does not close"))
            return start + 1
        body, end = region
        local = _LineIndex(body)
        try:
            node, _ = _flow_parse(body, 0)
        except _FlowError as error:
            limits.append((start + 1, None, f"a YAML flow collection this parser cannot read ({error})"))
            return end + 1
        _flow_contexts(node, name, lambda offset: start + local.line(offset), out)
        return end + 1

    while i < len(lines):
        line = lines[i]
        number = i + 1
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped in ("---", "...") or stripped.startswith("%"):
            i += 1
            continue
        for column in [c for c in pending if c > indent(line)]:
            del pending[column]
        body = re.sub(r"^(?:-[ \t]+)+", "", stripped)
        if body.startswith("?"):
            limits.append((number, None, "a YAML complex key (?): its value is not read"))
            i += 1
            continue
        item = _YAML_ENV_ITEM.match(line)
        if item and item.group(3):
            out.append(Context(item.group(2), item.group(3), number, number, "env"))
            i += 1
            continue
        if body.startswith("{{"):                        # a template expression (Helm, Jinja): reference syntax
            i += 1
            continue
        if body.startswith(("{", "[")):
            i = flow(i, line.index(body[0], indent(line)), None)
            continue
        entry = _YAML_ENTRY.match(line)
        if not entry:
            if stripped.startswith("- ") and parents:     # a scalar list item: a value of the key that holds the list
                dash = indent(line)
                owner = next((key for col, key in reversed(parents) if col <= dash), None)
                value = _yaml_scalar(body)
                if owner and value:
                    out.append(Context(owner, value, number, number, "item"))
            i += 1
            continue
        name = entry.group(2) or (entry.group(3) or "").replace("''", "'") or entry.group(4)
        column = entry.start(2) if entry.group(2) else entry.start(3) if entry.group(3) else entry.start(4)
        if entry.group(2) or entry.group(3):
            column -= 1                                 # the opening quote
        raw = entry.group(5) or ""
        while parents and parents[-1][0] >= column:
            parents.pop()
        if not raw.strip() and name:
            parents.append((column, name))
        props = _YAML_PROPERTIES.match(raw + " ") if raw.startswith(("&", "!")) else None
        if props:
            raw = (raw + " ")[props.end():].strip()
        block = _YAML_BLOCK.match(raw)
        if block:
            explicit = block.group(2) or block.group(4)
            end = i + 1
            while end < len(lines) and (not lines[end].strip() or indent(lines[end]) > column):
                end += 1
            while end > i + 1 and not lines[end - 1].strip():
                end -= 1
            body_lines = lines[i + 1:end]
            present = [indent(x) for x in body_lines if x.strip()]
            cut = (column + int(explicit)) if explicit and present else (min(present) if present else 0)
            content = [x[cut:] if len(x) >= cut else x.strip() for x in body_lines]
            if block.group(1) == "|":
                value = "\n".join(content)
            else:
                value = re.sub(r"(?<!\n)\n(?!\n)", " ", "\n".join(c.strip() if c[:1] not in " \t" else c
                                                                  for c in content))
            value = value.strip("\n") + "\n"          # a block keeps its line break: judged line by line
            if name and value.strip():
                out.append(Context(name, value, number, max(number, end), "env"))
                for offset, body_line in enumerate(body_lines, number + 1):      # NAME=value words in a script block
                    if "=" in body_line:
                        try:
                            _shell_assignments(body_line, offset, out)
                        except ValueError:
                            pass
            i = max(end, i + 1)
            continue
        if raw.startswith(("{", "[")) and not raw.startswith("{{"):
            i = flow(i, line.index(raw[0], entry.end(4) if entry.group(4) else column), name)
            continue
        if raw.startswith(("\"", "'")) and _yaml_quoted(raw) is None:
            end = i + 1                                  # a quoted scalar continued on following lines
            joined = raw
            while end < len(lines) and _yaml_quoted(joined) is None and end - i < 200:
                joined += "\n" + lines[end]
                end += 1
            value = _yaml_quoted(_yaml_fold(joined)) if _yaml_quoted(joined) is not None else None
            if value is None:
                limits.append((number, None, "a YAML quoted scalar that does not close"))
                i += 1
                continue
            if name and value:
                out.append(Context(name, value, number, end, "env"))
            i = end
            continue
        value = _yaml_scalar(raw)
        end = i + 1
        if value is not None and raw[:1] not in "\"'*":
            while (end < len(lines) and lines[end].strip() and indent(lines[end]) > column
                   and not lines[end].strip().startswith(("#", "- ")) and not _YAML_ENTRY.match(lines[end])):
                value += " " + re.split(r"[ \t]+#", lines[end].strip(), maxsplit=1)[0].strip()
                end += 1
        if name and value is not None:
            out.append(Context(name, value, number, end, "env"))
            if entry.group(1).strip() and name == "name":
                pending[column] = (value, number)
            elif name == "value" and column in pending:
                other, _first = pending.pop(column)
                out.append(Context(other, value, number, end, "env"))
        elif entry.group(1).strip():
            pending.pop(column, None)
        i = end
    return out


_ENV_LINE = re.compile(r"^[ \t]*(?:export[ \t]+)?([A-Za-z_][A-Za-z0-9_.-]*)[ \t]*=[ \t]*(.*?)[ \t]*$")


def _env_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    out: list[Context] = []
    for number, line in enumerate(text.split("\n"), 1):
        entry = _ENV_LINE.match(line)
        if not entry or line.lstrip().startswith("#"):
            continue
        raw = entry.group(2)
        if raw[:1] in ("'", '"'):
            end = raw.find(raw[0], 1)
            value = raw[1:end] if end > 0 else None
            if value is None:
                limits.append((number, entry.group(1), "a quoted .env value that does not close on its line"))
        else:
            value = re.split(r"[ \t]+#", raw, maxsplit=1)[0].strip()
        if value:
            out.append(Context(entry.group(1), value, number, number, "env"))
    return out


def _key_lines(text: str) -> Any:
    """A finder for the line of a key in a TOML or INI file, searched in document order from the last key found."""
    lines = text.split("\n")
    cursor = [0]

    def find(key: str, pattern: str) -> int:
        regex = re.compile(pattern.format(re.escape(key)), re.I)
        for start in (cursor[0], 0):
            for number in range(start, len(lines)):
                if regex.search(lines[number]):
                    cursor[0] = number
                    return number + 1
        return cursor[0] + 1
    return find


def _toml_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    try:
        import tomllib
    except ImportError:                                   # Python before 3.11
        raise ParseLimit("this Python has no tomllib (3.11 or later reads TOML)") from None
    try:
        data = tomllib.loads(text)
    except (tomllib.TOMLDecodeError, ValueError) as error:
        raise ParseLimit(f"not valid TOML ({error})") from None
    find = _key_lines(text)
    out: list[Context] = []

    def walk(node: Any, name: str | None) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, (str, list)):
                    line = find(key, r"""(?:^|[{{,.])[ \t]*(?:"{0}"|'{0}'|{0})[ \t]*=""")
                    for one in (value if isinstance(value, list) else [value]):
                        if isinstance(one, str) and one:
                            out.append(Context(key, one, line, line + one.count("\n"),
                                               "item" if isinstance(value, list) else "env"))
                        elif isinstance(one, dict):
                            walk(one, key)
                elif isinstance(value, dict):
                    walk(value, key)
    walk(data, None)
    return out


def _ini_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    import configparser
    parser = configparser.ConfigParser(interpolation=None, strict=False, allow_no_value=True,
                                       default_section="\x00default")
    parser.optionxform = str        # type: ignore[assignment,method-assign]
    try:
        try:
            parser.read_string(text)
        except configparser.MissingSectionHeaderError:
            parser.read_string("[\x00top]\n" + text)
    except configparser.Error as error:
        raise ParseLimit(f"not a file configparser reads ({type(error).__name__})") from None
    find = _key_lines(text)
    out: list[Context] = []
    for section in parser.sections():
        for key, value in parser.items(section, raw=True):
            if isinstance(value, str) and value.strip():
                value = value.strip()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                line = find(key, r"^[ \t]*{0}[ \t]*[=:]")
                out.append(Context(key, value, line, line + value.count("\n"), "env"))
    return out


def _logical_lines(text: str, comment: str = "#") -> list[tuple[int, str]]:
    """(first line number, the line with backslash continuations joined) for a Dockerfile or a shell script."""
    out: list[tuple[int, str]] = []
    lines = text.split("\n")
    i = 0
    while i < len(lines):
        first, joined = i + 1, lines[i]
        while joined.rstrip().endswith("\\") and i + 1 < len(lines):
            i += 1
            joined = joined.rstrip()[:-1] + " " + lines[i].strip()
        out.append((first, joined))
        i += 1
    return out


_SHELL_ASSIGNMENT = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)=(.*)$", re.S)


def _shell_words(command: str) -> list[str]:
    """The words of one shell command line as the shell splits them (quotes removed, comments dropped), with ;, &&,
    ||, | and parentheses as words of their own. ValueError when a quote does not close."""
    import shlex
    lexer = shlex.shlex(command, posix=True, punctuation_chars=";&|()")
    lexer.whitespace_split = True
    lexer.commenters = "#"
    return list(lexer)


def _shell_assignments(command: str, number: int, out: list[Context]) -> None:
    """Every NAME=value word of a shell command line, wherever it stands: before a command, after export, readonly,
    local, declare or typeset, after env, or as an option's argument (docker run -e NAME=value, --build-arg
    NAME=value). A value read at run time ($(...), `...`, ${...}) is reference syntax, so the rules pass it."""
    for word in _shell_words(command):
        pair = _SHELL_ASSIGNMENT.match(word)
        if pair and pair.group(2) and not pair.group(2).startswith("`"):
            out.append(Context(pair.group(1), pair.group(2), number, number, "env"))


def _docker_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    import shlex
    out: list[Context] = []
    for number, line in _logical_lines(text):
        found = re.match(r"^[ \t]*(ENV|ARG|RUN)[ \t]+(.*)$", line, re.I)
        if not found:
            continue
        instruction, rest = found.group(1).upper(), found.group(2).strip()
        try:
            if instruction == "RUN":
                if not rest.startswith("["):                 # the exec form is JSON, read by the one line rules
                    _shell_assignments(rest, number, out)
                continue
            words = shlex.split(rest, posix=True)
        except ValueError:
            limits.append((number, None, f"a Dockerfile {instruction} whose quotes do not close"))
            continue
        if instruction == "ENV" and words and "=" not in words[0]:
            value = rest[len(rest.split(None, 1)[0]):].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            if value:
                out.append(Context(words[0], value, number, number, "env"))
            continue
        for word in words:
            pair = re.match(r"^([A-Za-z_][A-Za-z0-9_.-]*)=(.*)$", word, re.S)
            if pair and pair.group(2):
                out.append(Context(pair.group(1), pair.group(2), number, number, "env"))
    return out


def _shell_contexts(text: str, limits: "list[Limit]") -> list[Context]:
    out: list[Context] = []
    for number, line in _logical_lines(text):
        if not line.strip() or line.lstrip().startswith("#") or "=" not in line:
            continue
        try:
            _shell_assignments(line, number, out)
        except ValueError:
            first = re.search(r"(?<![A-Za-z0-9_])([A-Za-z_][A-Za-z0-9_]*)=", line)
            limits.append((number, first.group(1) if first else None,
                           "a shell line whose quotes do not close on it (a string over lines)"))
    return out


def _context_rows(found: list[Context], patterns: Patterns, *, entropy: bool, path: str,
                  limits: "list[Limit] | None" = None) -> list[dict[str, Any]]:
    """Judge each context's value by the pattern file's own rules: the context is written out as the one line form
    those rules read (NAME = "value", and NAME=value for a YAML or .env entry, os.getenv("NAME", "value") for a getenv
    default), so a parsed value and a one line value meet the same name words, value checks and placeholder test. In a
    password position the parsed value itself is judged, whitespace and quotes included: anything but reference syntax,
    a mask or an exact published value, of at least PASSWORD_MIN_LENGTH characters, is a finding (RQ-002 G-002-01). A
    value under any name that passes the entropy rule is a finding too: the name words are a signal, never the only way
    in (RQ-002 G-002-02). Under any other name a value of one line with spaces is judged word by word (Bearer <token>)
    and a value over several lines line by line. An element of a collection (a list, tuple, set or sequence) is judged
    by the name and entropy rules; under a password position name it is not taken for the password itself (SECRETS =
    ("API_KEY", ...) names variables), and when those rules pass it while the password position rule would not, it is
    listed in `limits` (a coverage limit), never silently passed."""
    rows: list[dict[str, Any]] = []
    entropy_ok = entropy and not _path_skipped(path, patterns.entropy_skip_paths)

    def judge(context: Context, value: str) -> tuple[str, str] | None:
        name = _SYNTH_NAME.sub("_", context.name).strip("_") or "value"
        if not any(char in value for char in "\"'") and not any(char.isspace() for char in value):
            forms = [f'{name} = "{value}"']
            if context.kind == "getenv":
                forms.insert(0, f'os.getenv("{name}", "{value}")')
            elif context.kind == "env":
                forms.insert(0, f"{name}={value}")
            for form in forms:
                start = form.rindex(value)
                skip = PASSWORD_PATTERNS if context.kind == "item" else frozenset()   # an element is not the password
                for row in _regex_rows(form, patterns, entropy=entropy, path=path, entropy_rule=False, skip=skip):
                    if start <= row["_start"] and row["_end"] <= start + len(value):
                        return row["pattern"], row["fingerprint"]
        if entropy_ok and re.fullmatch(r"[A-Za-z0-9_-]+={0,2}", value) and is_high_entropy(value, patterns):
            return patterns.entropy_name, secret_fingerprint(value)
        return None

    for context in found:
        value = blank_ignored_urls(context.value, patterns)     # a webhook built by concatenation, too
        if not value.strip():
            continue
        if len(value) > MAX_CONTEXT_VALUE_CHARS:
            if limits is not None:
                label = context.name if (name_has_signal(context.name, patterns.credential_name_words)
                                         or password_position(context.name, patterns)) else None
                limits.append((context.first_line, label, CONTEXT_VALUE_LIMIT_REASON))
            # A complete password position has the same direct fallback regardless of size.
            # General regex and entropy judgement retains the existing size bound.
            if context.kind != "item" and password_position(context.name, patterns):
                pattern = "getenv-password-default" if context.kind == "getenv" else "password-assignment"
                if (len(value.strip()) >= PASSWORD_MIN_LENGTH and not patterns.placeholder.search(value)
                        and not patterns.placeholder.search(value.strip()) and not _published(pattern, value, patterns)):
                    rows.append({"line": context.first_line, "pattern": pattern,
                                 "fingerprint": secret_fingerprint(value),
                                 "_first": context.first_line, "_last": context.last_line, "_context_name": context.name})
            continue
        hit: tuple[str, str] | None = None
        if context.kind == "item" and password_position(context.name, patterns):
            hit = judge(context, value.strip()) if not any(char.isspace() for char in value.strip()) else None
            if (hit is None and limits is not None and len(value.strip()) >= PASSWORD_MIN_LENGTH
                    and not patterns.placeholder.search(value.strip())):
                limits.append((context.first_line, context.name, "an element of a collection under a password "
                                                                 "position name, judged by the name and entropy rules only"))
        elif password_position(context.name, patterns):
            pattern = "getenv-password-default" if context.kind == "getenv" else "password-assignment"
            if ("\n" not in value and not any(char.isspace() for char in value)
                    and not any(char in value for char in "\"'")):
                hit = judge(context, value)
            if (hit is None and len(value.strip()) >= PASSWORD_MIN_LENGTH and not patterns.placeholder.search(value)
                    and not patterns.placeholder.search(value.strip()) and not _published(pattern, value, patterns)):
                hit = (pattern, secret_fingerprint(value))
        elif patterns.placeholder.search(value.strip()):
            continue                                    # the whole value is a reference: ${{ ... }}, $(command ...)
        elif "\n" in value.rstrip(" \t"):                 # a block of lines: each line whole
            for part in value.split("\n"):
                if part.strip():
                    hit = judge(context, part.strip())
                    if hit:
                        break
        elif any(char.isspace() for char in value.strip()):
            for part in value.split():                  # one line of words ("Bearer <token>"): each word
                hit = judge(context, part.strip("\"'"))
                if hit:
                    break
        else:
            hit = judge(context, value.strip())
        if hit:
            rows.append({"line": context.first_line, "pattern": hit[0], "fingerprint": hit[1],
                         "_first": context.first_line, "_last": context.last_line, "_context_name": context.name})
    return rows


def is_test_data(path: str, patterns: Patterns | None = None, config: RepoConfig | None = None) -> bool:
    """Whether `path` is test data: a folder in test_data_paths (or the repository's own), or a name like a
    fixture, seed, mock or test file."""
    patterns = patterns or load_patterns()
    pure = PurePosixPath(path.replace("\\", "/").lower())
    folders = set(patterns.test_data_paths) | set(config.test_data_paths if config else ())
    parts = pure.parts[:-1]
    if any(part in folders for part in parts):
        return True
    joined = "/".join(pure.parts)
    if any(joined.startswith(folder.rstrip("/") + "/") for folder in folders if "/" in folder):
        return True
    return any(fnmatch.fnmatchcase(pure.name, glob) for glob in patterns.test_data_names)


def _personal_ok(kind: str, check: str | None, match: "re.Match[str]", value: str, patterns: Patterns,
                 config: RepoConfig | None) -> bool:
    """Whether a personal data shape is a real looking value (True) rather than a fake or noise. An email at a
    configured client domain is always real: it is judged before every exemption (RQ-002 G-002-07)."""
    if check == "email-domain":
        domain = match.group(2)
        if client_domain(domain, config):
            return True
        if _compact(value) in patterns.known_fakes:
            return False
        if match.string[match.end():match.end() + 1] == ":" and re.match(r"[A-Za-z0-9_~./-]", match.string[
                match.end() + 1:match.end() + 2]):
            return False        # user@host:path, an scp or git remote: an address, not an email
        tld = domain.rsplit(".", 1)[-1].lower()
        allowed = patterns.allowed_email_domains + (config.allowed_email_domains if config else ())
        return not (tld in patterns.not_tlds or _domain_allowed(domain, allowed))
    if _compact(value) in patterns.known_fakes:
        return False
    if check == "pesel":
        return pesel_valid(value)
    if check == "iban":
        return iban_valid(value)
    if check == "codice-fiscale":
        return codice_fiscale_valid(value)
    if check == "us-ssn":
        return us_ssn_valid(value)
    if check == "phone":
        digits = re.sub(r"[^0-9]", "", value)
        return 8 <= len(digits) <= 15 and not any(rule.search(value) for rule in patterns.allowed_phone)
    return True


def client_domain(domain: str, config: RepoConfig | None) -> bool:
    """Whether `domain` is a domain the repository configures as a client's (its client registry's domains, or
    email_block_domains in its personal data settings), or a subdomain of one."""
    if config is None:
        return False
    domain = domain.lower().rstrip(".")
    listed = (r.lower().lstrip("*.").rstrip(".") for r in config.email_block_domains + config.client_domains)
    return any(rule and (domain == rule or domain.endswith("." + rule)) for rule in listed)


def email_blocks(domain: str, patterns: Patterns | None = None, config: RepoConfig | None = None) -> bool:
    """Whether an email at `domain` in test data blocks: always under email_block "any"; under the default
    "listed" only for a domain the repository lists itself (email_block_domains in its personal data settings,
    a client's domains in its client registry) or a subdomain of one. Every other address warns: the
    company's own domain, a made up mock domain and a public mailbox alike (no shipped list of domains)."""
    patterns = patterns or load_patterns()
    mode = (config.email_block if config and config.email_block else None) or patterns.email_block
    if mode == "any":
        return True
    return client_domain(domain, config)


def find_personal_data(text: str, path: str = "", *, patterns: Patterns | None = None,
                       config: RepoConfig | None = None) -> list[dict[str, Any]]:
    """Every personal data value in `text`: [{line, pattern, fingerprint, severity}], by line. severity is
    "block" for a block_kinds value in a test data file (an email only when email_blocks says so), else
    "warn"."""
    patterns = patterns or load_patterns()
    test_data = is_test_data(path, patterns, config)
    rows: list[dict[str, Any]] = []
    for row in patterns.personal:
        for match in row.regex.finditer(text):
            value = _value(match) if row.kind != "email" else match.group(0)
            if not _personal_ok(row.kind, row.check, match, value, patterns, config):
                continue
            block = test_data and row.kind in patterns.block_kinds and (
                row.kind != "email" or email_blocks(match.group(2), patterns, config))
            rows.append({"line": _line_of(text, match.start()), "pattern": row.kind,
                         "fingerprint": personal_fingerprint(row.kind, value),
                         "severity": "block" if block else "warn"})
    for name in (config.client_names if config else ()):
        for match in re.finditer(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text, re.I):
            rows.append({"line": _line_of(text, match.start()), "pattern": patterns.registry_kind,
                         "fingerprint": personal_fingerprint(patterns.registry_kind, name), "severity": "warn"})
    return sorted(rows, key=lambda r: (r["line"], r["pattern"]))


# ── user home paths (0.7.9) ─────────────────────────────────────────────────────────
# A machine's own home folder written into a tracked file: /home/<name>/, /Users/<name>/ (and /mnt/<drive>/Users/
# <name>/ under WSL), C:\Users\<name>\ and C:/Users/<name>/ (a JSON or escaped string doubles the backslash). Judged
# by shape, never by a list of real user names. A name holding a placeholder character (<user>, $USER, %USERNAME%,
# {user}) does not match; neither does ~ or $HOME. A path inside a URL or a longer path (example.com/home/x/,
# /srv/home/x/) is not a home folder.
HOME_PATH_KIND = "user-home-path"
_HOME_NAME = r"([^\s/\\<>\"'`$%{}()\[\]:*?|,;=]{1,64})"
HOME_PATH = re.compile(
    r"(?<![\w.~$%/\\-])(?:/mnt/[A-Za-z])?/(?:home|Users)/" + _HOME_NAME + r"/"
    r"|(?<![\w.])[A-Za-z]:(?:\\{1,2}|/)Users(?:\\{1,2}|/)" + _HOME_NAME + r"(?:\\|/)")
# Example names (the RFC habit of alice and bob, user, you, jdoe) and shared or service homes, never a person's own.
HOME_PATH_PLACEHOLDERS = frozenset({
    "user", "username", "user-name", "user_name", "yourname", "your-name", "your_name", "yourusername", "you", "me",
    "name", "someone", "somebody", "example", "example-user", "foo", "bar", "baz", "alice", "bob", "carol", "dave",
    "eve", "mallory", "jdoe", "john", "jane", "johndoe", "janedoe", "john.doe", "jane.doe", "test", "tester",
    "testuser", "demo", "x", "xxx", "public", "shared", "default", "default user", "defaultuser0", "all users",
    "runner", "ubuntu", "ec2-user", "vscode", "codespace", "node", "root", "admin", "administrator", "app", "docker",
    "jovyan", "circleci", "travis", "builder", "build", "ci", "gitpod", "vagrant", "pi", "nobody", "guest"})
# Code and config files, where a home path is a hard coded default that breaks on every other machine: a block
# with --home-paths block. Every other file (docs, logs, notes, review files) warns.
_HOME_BLOCK_SUFFIXES = frozenset({
    ".ps1", ".psm1", ".psd1", ".bat", ".cmd", ".go", ".rs", ".java", ".kt", ".kts", ".scala", ".rb", ".php", ".cs",
    ".swift", ".c", ".h", ".cc", ".cpp", ".hpp", ".m", ".sql", ".tf", ".tfvars", ".hcl", ".html", ".htm", ".vue",
    ".svelte", ".r", ".lua", ".pl", ".pm", ".gradle", ".properties", ".xml", ".conf", ".csproj", ".plist", ".ipynb",
    ".service", ".desktop", ".fish", ".mk", ".cmake", ".jsonc", ".json5", ".lock"})
_HOME_BLOCK_NAMES = frozenset({"makefile", "gnumakefile", "justfile", "procfile", "gemfile", "rakefile", "vagrantfile",
                               "jenkinsfile", "crontab", ".npmrc", ".pypirc", ".bashrc", ".zshrc", ".profile"})


def home_path_blocks_in(path: str) -> bool:
    """Whether `path` is a code or config file, where a user home path blocks under --home-paths block."""
    name = PurePosixPath(path.replace("\\", "/")).name.lower()
    return (parsed_format(path) is not None or PurePosixPath(name).suffix in _HOME_BLOCK_SUFFIXES
            or name in _HOME_BLOCK_NAMES)


def find_home_paths(text: str, path: str = "", *, mode: str = "warn") -> list[dict[str, Any]]:
    """Every user home path in `text`: [{line, pattern, fingerprint, severity}], by line. mode "block" gives
    severity block in a code or config file and warn elsewhere; mode "warn" gives warn everywhere. The fingerprint
    is of the folder prefix (the name is personal data, so none of it is shown)."""
    block = mode == "block" and home_path_blocks_in(path)
    rows = []
    for match in HOME_PATH.finditer(text):
        name = next(group for group in match.groups() if group is not None)
        if name.strip().lower() in HOME_PATH_PLACEHOLDERS or not name.strip(" ."):
            continue
        rows.append({"line": _line_of(text, match.start()), "pattern": HOME_PATH_KIND,
                     "fingerprint": personal_fingerprint(HOME_PATH_KIND, match.group(0)),
                     "severity": "block" if block else "warn"})
    return rows


def home_path_mode(value: str | None = None) -> str:
    """block or warn: the given value, else EG_HOME_PATHS, else warn (the pre-push hook passes nothing: D6)."""
    chosen = (value or os.environ.get("EG_HOME_PATHS") or "warn").strip().lower()
    return "block" if chosen == "block" else "warn"


def redact(text: str, patterns: Patterns | None = None) -> str:
    """`text` with every secret pattern match replaced by its fingerprint (placeholders too: redacting a
    harmless value costs nothing)."""
    patterns = patterns or load_patterns()
    for row in patterns.secrets:
        def mask(match: "re.Match[str]") -> str:
            secret = _value(match)
            if "[secret " in secret:        # already redacted by an earlier pattern (a password value may hold spaces)
                return match.group(0)
            return match.group(0).replace(secret, f"[secret {secret_fingerprint(secret)}]")
        text = row.regex.sub(mask, text)
    return text


def read_capped(path: Path, limit: int | None = None) -> tuple[str, bool]:
    """(the file's text up to MAX_BYTES, whether it was cut there). CRLF is read as LF, so a fingerprint
    (and an allowlist entry) is the same in a CRLF checkout."""
    limit = MAX_BYTES if limit is None else limit
    with open(path, "rb") as handle:
        data = handle.read(limit + 1)
    text = data[:limit].decode("utf-8", "replace").replace("\r\n", "\n")
    return text, len(data) > limit


# ── one scan over a set of texts (the CLI and any caller outside the gate) ─────────

@dataclass
class ScanResult:
    files_scanned: int = 0
    blocking: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[dict[str, Any]] = field(default_factory=list)
    allowlisted: list[dict[str, Any]] = field(default_factory=list)
    reported: list[dict[str, Any]] = field(default_factory=list)    # stopped blocking under --gate-policy, still shown
    problems: list[str] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)
    coverage: list[dict[str, str]] = field(default_factory=list)    # files read by single line patterns only


def scan_texts(items: Iterable[tuple], *, root: Path, allowlist: Allowlist, config: RepoConfig,
               secrets: bool = True, personal: bool = True, patterns: Patterns | None = None,
               digest: Any = None, home_paths: str = "warn") -> ScanResult:
    """Scan (path, text) pairs, or (path, added text, whole new file, added line numbers) from a diff: secrets block,
    personal data blocks or warns by its severity, allowlisted rows are listed with their reason, and files the
    secret scan could not parse are listed under coverage. digest (path -> sha256 or None) hashes the scanned version
    of a file for a third party file entry; without it the file on disk is hashed (right for --files)."""
    patterns = patterns or load_patterns()
    result = ScanResult(problems=list(allowlist.problems) + list(config.problems))
    for item in items:
        path, text = item[0], item[1]
        full = item[2] if len(item) > 2 else None
        added = item[3] if len(item) > 3 and full is not None else None
        result.files_scanned += 1
        rows: list[dict[str, Any]] = []
        if secrets:
            rows += [dict(r, kind="secret", severity="warn" if r.get("classification") == "digest-metadata" else "block") for r in find_secrets(
                text, path, patterns=patterns, full_text=full, added=added, coverage=result.coverage)]
            if patterns.credential_file_names.search(path):
                rows.insert(0, {"line": 0, "pattern": "credential-file-name", "kind": "secret", "severity": "block",
                                "fingerprint": secret_fingerprint(text)})
        if personal:
            rows += [dict(r, kind="personal-data") for r in find_personal_data(text, path, patterns=patterns,
                                                                               config=config)]
            rows += [dict(r, kind="personal-data") for r in find_home_paths(text, path, mode=home_paths)]
        for row in rows:
            row = {"path": path, **row}
            why = allowlist.reason(path, row["pattern"], row["fingerprint"], digest)
            if why is not None:
                result.allowlisted.append(dict(row, reason=why))
            elif row["severity"] == "block":
                result.blocking.append(row)
            else:
                result.warnings.append(row)
    return result


class GatePolicyError(RuntimeError):
    """The gate policy cannot be trusted or the code that reads it cannot run: the scan fails, it never passes."""


def load_gate_policy(path: str) -> tuple[Any, dict[str, Any]]:
    """(the gate_policy module of this checkout, the checked policy in `path`). A missing file is gate_policy's own
    empty policy, under which everything blocks. Anything else that goes wrong is GatePolicyError."""
    try:
        spec = importlib.util.spec_from_file_location("eg_gate_policy", GATE_POLICY_MODULE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    except Exception as error:                  # a broken module is any exception; a check must not pass because of it
        raise GatePolicyError(f"{GATE_POLICY_MODULE} could not be loaded: {type(error).__name__}: {error}") from None
    try:
        return module, module.load_policy(path)
    except module.PolicyError as error:
        raise GatePolicyError(str(error)) from None


def apply_gate_policy(result: ScanResult, module: Any, policy: dict[str, Any],
                      test_globs: tuple[str, ...] = ()) -> None:
    """Move each blocking finding the policy reports from `blocking` to `reported`, the one place the bar is applied.
    Secret findings and user-home-path are asked; other personal data keeps its own logic. Allowlist problems are not
    findings and are never asked. A repository's own test_globs are not passed: a change can edit that file, so it
    could call its own production file a test, and gitleaks' path rule cannot read them either."""
    kept = []
    for row in result.blocking:
        asked = row.get("kind") == "secret" or row["pattern"] == HOME_PATH_KIND
        if asked and module.decide(policy, "egsecrets", row["pattern"], row["path"], test_globs) == module.REPORT:
            result.reported.append(dict(row, severity="report"))
        else:
            kept.append(row)
    result.blocking = kept


# ── git ─────────────────────────────────────────────────────────────────────────────

class GitError(RuntimeError):
    pass


def _git(root: Path, *args: str, stdin: str | None = None) -> str:
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True,
                              input=stdin.encode("utf-8") if stdin is not None else None, timeout=300)
    except (OSError, subprocess.TimeoutExpired) as error:
        raise GitError(f"git {args[0]} could not run: {error}") from None
    if done.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])} failed (exit {done.returncode}): "
                       f"{done.stderr.decode('utf-8', 'replace').strip()[:300]}")
    return done.stdout.decode("utf-8", "replace")


def _git_bytes(root: Path, *args: str) -> bytes | None:
    """git's raw stdout, or None when git fails (a path absent at that revision)."""
    try:
        done = subprocess.run(["git", "-c", "core.quotepath=off", *args], cwd=root, capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return done.stdout if done.returncode == 0 else None


def revision_digest(root: Path, revisions: list[str]) -> Any:
    """A digest resolver for scan_texts: the content hash of a path at every one of revisions (":" + nothing is the
    index), and None when they differ or the path cannot be read, so a third party file entry exempts a file only
    when every scanned version of it is the pinned content."""
    cache: dict[str, str | None] = {}

    def digest(path: str) -> str | None:
        if path not in cache:
            hashes = set()
            for rev in revisions:
                data = _git_bytes(root, "show", f"{rev}:{path}")
                if data is None:
                    continue
                hashes.add(content_sha256(data))
            cache[path] = hashes.pop() if len(hashes) == 1 else None
        return cache[path]
    return digest


def pre_push_revisions(stdin: str) -> list[str]:
    """The local commits a pre-push hook is pushing (one per ref line that is not a deletion)."""
    return [parts[1] for parts in (line.split() for line in stdin.splitlines())
            if len(parts) == 4 and not ZERO_SHA.match(parts[1])]


def _unquote(path: str) -> str:
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        raw = path[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
        return raw.encode("latin-1", "replace").decode("utf-8", "replace")
    return path


def added_lines(diff: str) -> dict[str, str]:
    """{path: text} from a `git diff -U0` output: each file's added lines at their own line numbers, every
    other line empty, so a finding's line is the line in the new file."""
    return {path: text for path, (text, _lines, _new) in _added_map(diff).items()}


def _added_map(diff: str) -> dict[str, tuple[str, set[int], bool]]:
    """{path: (added text as in added_lines, the added line numbers, whether the file is new)}."""
    files: dict[str, dict[int, str]] = {}
    new_files: set[str] = set()
    current: str | None = None
    line_no = 0
    was_absent = False
    for raw in diff.split("\n"):
        if raw.startswith("--- "):
            was_absent = raw.rstrip("\r") == "--- /dev/null"
            continue
        if raw.startswith("+++ "):
            target = raw[4:].rstrip("\r")
            current = None if target == "/dev/null" else _unquote(target)
            if current is not None and current.startswith("b/"):
                current = current[2:]
            if current is not None:
                files.setdefault(current, {})
                if was_absent:
                    new_files.add(current)
            continue
        if raw.startswith("@@"):
            found = re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", raw)
            line_no = int(found.group(1)) if found else 0
            continue
        if current is None:
            continue
        if raw.startswith("+"):
            files[current][line_no] = raw[1:].rstrip("\r")
            line_no += 1
        elif raw.startswith(" "):
            line_no += 1
    out: dict[str, tuple[str, set[int], bool]] = {}
    for path, lines in files.items():
        if lines:
            last = max(lines)
            out[path] = ("\n".join(lines.get(i, "") for i in range(1, last + 1)), set(lines), path in new_files)
    return out


def _diff_raw(root: Path, base: str, head: str | None = "HEAD", staged: bool = False) -> str:
    args = ["diff", "--no-color", "--no-ext-diff", "--no-renames", "-U0", "--diff-filter=ACMRT"]
    if staged:
        args.append("--cached")
        if base:
            args.append(base)
    else:
        args += [base, head or "HEAD"]
    return _git(root, *args)


def diff_texts(root: Path, base: str, head: str | None = "HEAD", staged: bool = False) -> dict[str, str]:
    return added_lines(_diff_raw(root, base, head, staged))


def diff_items(root: Path, base: str, head: str | None = "HEAD",
               staged: bool = False) -> list[tuple[str, str, str | None, set[int]]]:
    """[(path, added text, whole new file or None, added line numbers)] for scan_texts. The whole file is read (git
    show) only for a format the secret scan parses, so a credential written over several lines, or a line added
    inside one, is judged on the whole construct (RQ-002 G-002-02); a new file's added text is the whole file."""
    items: list[tuple[str, str, str | None, set[int]]] = []
    for path, (text, lines, new) in sorted(_added_map(_diff_raw(root, base, head, staged)).items()):
        full: str | None = None
        if parsed_format(path):
            if new:
                full = text
            else:
                try:
                    full = _git(root, "show", f":{path}" if staged else f"{head or 'HEAD'}:{path}").replace("\r\n", "\n")
                except GitError:
                    full = None
        items.append((path, text, full, lines))
    return items


def pre_push_texts(root: Path, stdin: str) -> dict[str, str]:
    """The lines a push adds, {path: added text}, from the refs git hands a pre-push hook on stdin."""
    return {item[0]: item[1] for item in pre_push_items(root, stdin)}


def pre_push_items(root: Path, stdin: str) -> list[tuple[str, str, str | None, set[int]]]:
    """The lines a push adds, as diff_items, from the refs git hands a pre-push hook on stdin
    (`<local ref> <local sha> <remote ref> <remote sha>` per line). A new branch is compared with what the
    remote already has (`--not --remotes`), or with the empty tree when the remote has nothing. A path two refs
    both change is scanned on its added lines only (no whole file parse)."""
    found: dict[str, tuple[str, str | None, set[int]]] = {}
    for line in stdin.splitlines():
        parts = line.split()
        if len(parts) != 4 or ZERO_SHA.match(parts[1]):
            continue
        local, remote = parts[1], parts[3]
        if ZERO_SHA.match(remote):
            known = _git(root, "rev-list", "--reverse", local, "--not", "--remotes").split()
            if not known:
                continue
            parent = _git(root, "rev-list", "--parents", "-n", "1", known[0]).split()
            base = parent[1] if len(parent) > 1 else EMPTY_TREE
        else:
            base = remote
        for path, text, full, lines in diff_items(root, base, local):
            found[path] = (text, full, lines) if path not in found else (found[path][0] + "\n" + text, None, set())
    return [(path, text, full, lines) for path, (text, full, lines) in sorted(found.items())]


def listed_files(root: Path, paths: list[str], skip: Iterable[str] = ()) -> list[str]:
    """The files to scan whole: each PATH (a folder is walked), or every file git lists when none is given;
    files inside a folder named in `skip` (vendored code, caches) are left out of both."""
    skip = set(skip)
    return [p for p in _listed_files(root, paths) if not skip.intersection(PurePosixPath(p).parts[:-1])]


def _listed_files(root: Path, paths: list[str]) -> list[str]:
    if not paths:
        raw = _git(root, "ls-files", "-z", "--cached", "--others", "--exclude-standard")
        return sorted({p for p in raw.split("\0") if p and (root / p).is_file()})
    found: list[str] = []
    for item in paths:
        target = (root / item) if not Path(item).is_absolute() else Path(item)
        if target.is_dir():
            found += [p.relative_to(root).as_posix() if _inside(p, root) else p.as_posix()
                      for p in sorted(target.rglob("*")) if p.is_file() and ".git" not in p.parts]
        elif target.is_file():
            found.append(target.resolve().relative_to(root.resolve()).as_posix() if _inside(target, root)
                         else target.as_posix())
        else:
            raise GitError(f"{item} is not a file or folder")
    return found


def _inside(path: Path, root: Path) -> bool:
    try:
        path.resolve().relative_to(root.resolve())
        return True
    except ValueError:
        return False


def is_binary(path: str, text: str, patterns: Patterns | None = None) -> bool:
    """A file not to scan: a binary extension in the pattern file, or a NUL byte in its first 8 KiB."""
    patterns = patterns or load_patterns()
    return PurePosixPath(path).suffix.lower() in patterns.binary_extensions or "\x00" in text[:8192]


# ── CLI ─────────────────────────────────────────────────────────────────────────────

def coverage_note(coverage: list[dict[str, str]]) -> str:
    """One line on what the secret scan could not parse: files of a format without a parser, by type, and files that
    did not parse (their name rules ran on single lines only)."""
    if not coverage:
        return ""
    by_type = Counter(_file_type(row["path"]) for row in coverage if row["reason"].startswith("no parser"))
    broken = [row["path"] for row in coverage if not row["reason"].startswith("no parser") and "line" not in row]
    constructs = [f"{row['path']}:{row['line']}" for row in coverage if "line" in row]
    parts = []
    if by_type:
        parts.append(f"{sum(by_type.values())} files of a format without a parser ("
                     + ", ".join(f"{kind} {count}" for kind, count in by_type.most_common(8))
                     + (", ..." if len(by_type) > 8 else "") + ")")
    if broken:
        parts.append(f"{len(broken)} files that did not parse (" + ", ".join(broken[:5])
                     + (", ..." if len(broken) > 5 else "") + ")")
    if constructs:
        parts.append(f"{len(constructs)} constructs the parsers did not reduce (" + ", ".join(constructs[:5])
                     + (", ..." if len(constructs) > 5 else "") + ")")
    return "coverage: " + "; ".join(parts) + ": the name rules read them line by line only (--json lists each)"


def allow_finding(root: Path, spec: str, reason: str | None, pattern: str | None, allowlist_path: str | None,
                  config_path: str | None, patterns: Patterns, *, fingerprint: str | None = None) -> int:
    """--allow PATH:LINE --reason TEXT: scan PATH now and, when exactly one blocking finding sits on LINE (or one of
    --pattern or --fingerprint), add one entry {path, fingerprint, reason} to the allowlist. Never more than one entry per call, never
    without a reason, never for a line the scan does not flag. Exit 0 when written or already there, 2 otherwise."""
    found = re.fullmatch(r"(.+):(\d+)", spec.strip().replace("\\", "/"))
    if not found:
        print(f"--allow takes PATH:LINE as the scan printed them, not {spec!r}; nothing written")
        return 2
    path, line = found.group(1), int(found.group(2))
    why = (reason or "").strip()
    if not why:
        print("--allow needs --reason \"<why the value is fictional>\": an entry without a reason allowlists nothing; "
              "nothing written")
        return 2
    target = root / path
    if not target.is_file():
        print(f"{path} is not a file under {root}; nothing written")
        return 2
    text, _cut = read_capped(target)
    config = load_repo_config(root, config_path, patterns)
    result = scan_texts([(path, text)], root=root, allowlist=Allowlist([], {}, []), config=config, patterns=patterns)
    rows = [r for r in result.blocking if r["line"] == line and (pattern is None or r["pattern"] == pattern)
            and (fingerprint is None or r["fingerprint"] == fingerprint)]
    if not rows:
        print(f"no blocking finding at {path}:{line}{' for ' + pattern if pattern else ''}; nothing written")
        return 2
    if len(rows) > 1:
        print(f"{len(rows)} blocking findings at {path}:{line}: "
              + ", ".join(f"{r['pattern']} ({r['fingerprint']})" for r in rows)
              + "; name one with --pattern or --fingerprint; nothing written")
        return 2
    row = rows[0]
    destination = Path(allowlist_path) if allowlist_path else root / ALLOWLIST
    document: Any = {"entries": []}
    if destination.is_file():
        try:
            document = json.loads(destination.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            print(f"{destination} is unreadable ({type(error).__name__}); fix it first; nothing written")
            return 2
        if not (isinstance(document, dict) and isinstance(document.get("entries"), list)):
            print(f"{destination} is malformed: it must be {ALLOWLIST_SHAPE}; nothing written")
            return 2
    current = load_allowlist(root, destination, patterns)
    if current.reason(path, row["pattern"], row["fingerprint"]) is not None:
        print(f"already allowlisted: {row['pattern']} at {path}:{line} ({row['fingerprint']}); nothing written")
        return 0
    entry = {"path": path, "fingerprint": row["fingerprint"], "reason": why}
    document["entries"].append(entry)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"ALLOWLIST ENTRY added to {destination}: {row['pattern']} at {path}:{line}")
    print(json.dumps(entry, indent=2, ensure_ascii=False))
    return 0


def allow_file(root: Path, path_text: str, reason: str | None, allowlist_path: str | None,
               patterns: Patterns) -> int:
    """--allow-file PATH --reason TEXT: add one third party file entry {path, sha256, reason} for a committed
    vendored file, pinned to its current content. Never a glob, never without a reason. Exit 0 when written or
    already there with this hash, 2 otherwise."""
    rel = path_text.strip().replace("\\", "/")
    why = (reason or "").strip()
    if not why:
        print("--allow-file needs --reason \"<what the file is and where it comes from>\": an entry without a reason "
              "allowlists nothing; nothing written")
        return 2
    target = root / rel
    if not target.is_file():
        print(f"{rel} is not a file under {root}; nothing written")
        return 2
    entry = {"path": rel, "sha256": file_sha256(target), "reason": why}
    problem = _file_entry_problem(entry)
    if problem:
        print(f"--allow-file: the entry {problem}; nothing written")
        return 2
    destination = Path(allowlist_path) if allowlist_path else root / ALLOWLIST
    document: Any = {"entries": []}
    if destination.is_file():
        try:
            document = json.loads(destination.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError) as error:
            print(f"{destination} is unreadable ({type(error).__name__}); fix it first; nothing written")
            return 2
        if not (isinstance(document, dict) and isinstance(document.get("entries"), list)):
            print(f"{destination} is malformed: it must be {ALLOWLIST_SHAPE}; nothing written")
            return 2
    current = load_allowlist(root, destination, patterns)
    if current.files.get(rel, ("",))[0] == entry["sha256"]:
        print(f"already allowlisted: {rel} at sha256 {entry['sha256']}; nothing written")
        return 0
    stale = [e for e in document["entries"] if isinstance(e, dict) and "sha256" in e
             and str(e.get("path", "")).replace("\\", "/") == rel]
    if stale:
        print(f"{destination} already pins {rel} to another sha256; the file changed since that entry was written. "
              "Review the change, then edit or remove the old entry by hand; nothing written")
        return 2
    document["entries"].append(entry)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(json.dumps(document, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"ALLOWLIST ENTRY added to {destination}: every finding in {rel} is exempt while its content is unchanged")
    print(json.dumps(entry, indent=2, ensure_ascii=False))
    return 0


def _row_text(row: dict[str, Any]) -> str:
    where = "credential store by its name" if row["pattern"] == "credential-file-name" else f"line {row['line']}"
    return f"{row['path']}: {where}: {row['pattern']} ({row['fingerprint']})"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="secret_scan.py", description=__doc__.split("\n\n")[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--diff", metavar="BASE", help="scan the lines the commits after BASE add (to --head)")
    mode.add_argument("--staged", action="store_true", help="scan the lines staged for the next commit")
    mode.add_argument("--files", nargs="*", metavar="PATH", help="scan whole files (none: every file git lists)")
    mode.add_argument("--pre-push", action="store_true", help="a git pre-push hook: read the refs on stdin")
    mode.add_argument("--allow", metavar="PATH:LINE",
                      help="write one allowlist entry (path, fingerprint, reason) for the blocking finding the scan "
                           "reports at PATH:LINE, as it printed them; needs --reason")
    mode.add_argument("--allow-file", metavar="PATH",
                      help="write one third party file entry (path, sha256, reason) for a committed vendored file: "
                           "every finding in that exact file is exempt while its whole content hashes the same "
                           "(CRLF read as LF), and every finding comes back once one byte changes; no globs; needs "
                           "--reason")
    parser.add_argument("--head", default="HEAD", help="the last commit for --diff (default HEAD)")
    parser.add_argument("--root", help="the repository root (default: the git top level of this folder)")
    parser.add_argument("--allowlist", help=f"the allowlist file (default <root>/{ALLOWLIST}): {ALLOWLIST_SHAPE}")
    parser.add_argument("--config", help=f"personal data settings (default <root>/{REPO_CONFIG}, optional)")
    parser.add_argument("--patterns", help="the pattern file (default: secret-patterns.json beside this script)")
    parser.add_argument("--only", choices=("secrets", "personal-data"), help="run one of the two scans")
    parser.add_argument("--strict", action="store_true", help="warnings fail too")
    parser.add_argument("--home-paths", choices=("warn", "block"),
                        help="a user home path blocks in code and config files (block) or only warns (warn, the "
                             "default; EG_HOME_PATHS sets it too)")
    parser.add_argument("--gate-policy", metavar="FILE",
                        help="CI: a gate-policy.json; each blocking secret and user home path finding is asked "
                             "gate_policy.decide, and a report finding is printed as REPORT and does not fail the scan")
    parser.add_argument("--json", action="store_true", help="print one JSON report instead of lines")
    parser.add_argument("--reason", help="with --allow: why the value is fictional; with --allow-file: what the file "
                                         "is and where it comes from (it goes into the entry)")
    parser.add_argument("--pattern", help="with --allow: the pattern, when one line has several findings")
    parser.add_argument("--fingerprint", help="with --allow: the exact fingerprint printed for the selected finding")
    args = parser.parse_args(argv)
    if args.fingerprint is not None and args.allow is None:
        parser.error("--fingerprint is only used with --allow")
    if args.gate_policy is not None and (args.allow is not None or args.allow_file is not None):
        parser.error("--gate-policy is only used with a scan")
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        gate = load_gate_policy(args.gate_policy) if args.gate_policy is not None else None
        patterns = load_patterns(args.patterns)
        if args.root:
            root = Path(args.root).resolve()
        else:
            root = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip()).resolve()
        truncated: list[str] = []
        if args.allow is not None:
            return allow_finding(root, args.allow, args.reason, args.pattern, args.allowlist, args.config, patterns,
                                 fingerprint=args.fingerprint)
        if args.allow_file is not None:
            return allow_file(root, args.allow_file, args.reason, args.allowlist, patterns)
        digest = None
        if args.files is not None:
            mode_name = "files"
            items: list[tuple[str, str]] = []
            for rel in listed_files(root, args.files, patterns.skip_folders):
                target = root / rel if not Path(rel).is_absolute() else Path(rel)
                try:
                    text, cut = read_capped(target)
                except OSError:
                    continue
                if is_binary(rel, text, patterns):
                    continue
                if cut:
                    truncated.append(rel)
                items.append((rel, text))
        else:
            if args.pre_push:
                refs = sys.stdin.read()
                mode_name, changed = "pre-push", pre_push_items(root, refs)
                digest = revision_digest(root, pre_push_revisions(refs))
            elif args.staged:
                mode_name, changed = "staged", diff_items(root, "", staged=True)
                digest = revision_digest(root, [""])
            else:
                mode_name, changed = "diff", diff_items(root, args.diff, args.head)
                digest = revision_digest(root, [args.head or "HEAD"])
            items = [item for item in changed if not is_binary(item[0], item[1], patterns)]
        allowlist = load_allowlist(root, args.allowlist, patterns)
        config = load_repo_config(root, args.config, patterns)
        result = scan_texts(items, root=root, allowlist=allowlist, config=config,
                            secrets=args.only != "personal-data", personal=args.only != "secrets",
                            patterns=patterns, digest=digest, home_paths=home_path_mode(args.home_paths))
        result.truncated = truncated
        if gate is not None:
            apply_gate_policy(result, *gate)
    except (PatternsError, GitError, GatePolicyError) as error:
        message = f"secret scan could not run: {error}"
        print(json.dumps({"schema_version": 1, "verdict": "ERROR", "reason": message}) if args.json else message,
              file=sys.stdout if args.json else sys.stderr)
        return 2
    allow_problems = [p for p in result.problems if p in allowlist.problems]
    failed = bool(result.blocking or allow_problems or (args.strict and result.warnings))
    gate_note = None
    if args.gate_policy is not None and not Path(args.gate_policy).is_file():
        gate_note = f"gate policy {args.gate_policy} not found: every finding blocks"
    if args.json:
        print(json.dumps({
            "schema_version": 1, "mode": mode_name, "root": str(root), "files_scanned": result.files_scanned,
            "verdict": "FAIL" if failed else "PASS", "blocking": result.blocking, "warnings": result.warnings,
            **({} if gate is None else {"reported": result.reported, "gate_policy": {
                "path": args.gate_policy, "found": gate_note is None}}),
            "allowlisted": result.allowlisted, "problems": result.problems, "truncated": result.truncated,
            "coverage_limits": result.coverage,
            "patterns": patterns.secret_names, "personal_data_kinds": patterns.personal_kinds,
            "rule": "a secret blocks; a personal data value in test data blocks, elsewhere it warns; only a "
                    "fingerprint is ever shown; an allowlist entry needs a reason"}, indent=2))
    else:
        for row in result.blocking:
            print(f"BLOCK {_row_text(row)}")
        for row in result.warnings:
            print(f"WARN  {_row_text(row)}")
        for row in result.reported:
            print(f"REPORT {_row_text(row)}")
        for row in result.allowlisted:
            print(f"ALLOWED {_row_text(row)}: {row['reason']}")
        for problem in result.problems:
            print(f"{'BLOCK' if problem in allow_problems else 'WARN '} {problem}")
        for rel in result.truncated:
            print(f"WARN  {rel}: scanned only the first {MAX_BYTES} bytes")
        note = coverage_note(result.coverage)
        if note:
            print(f"NOTE  {note}")
        if gate_note:
            print(f"NOTE  {gate_note}")
        print(f"secret scan ({mode_name}): {result.files_scanned} files, {len(result.blocking)} blocking, "
              f"{len(result.warnings)} warnings, "
              + ("" if gate is None else f"{len(result.reported)} reported, ")
              + f"{len(result.allowlisted)} allowlisted: {'FAIL' if failed else 'PASS'}")
        if result.blocking:
            print("Remove each blocking value (rotate a secret if it was real), or, for a fictional value, record why: "
                  "python -B awbp/secret_scan.py --allow PATH:LINE --reason \"<why it is fictional>\" writes one entry "
                  f"with path, fingerprint and reason to {ALLOWLIST}.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
