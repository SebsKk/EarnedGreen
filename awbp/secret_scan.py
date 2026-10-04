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

    python -B awbp/secret_scan.py --diff <base> [--head <rev>]   lines the commits after <base> add
    python -B awbp/secret_scan.py --staged                       lines staged for the next commit
    python -B awbp/secret_scan.py --files [PATH ...]             whole files (no PATH: every file git lists)
    python -B awbp/secret_scan.py --pre-push                     a git pre-push hook: refs on stdin

    options: --root DIR (default: the git top level of the current folder)
             --allowlist FILE (default: <root>/.agentic/secret-allowlist.json)
             --config FILE (default: <root>/.agentic/personal-data.json, optional)
             --only secrets|personal-data   --strict (warnings fail too)   --json

Exit 0: nothing blocks (warnings are printed). Exit 1: a secret, a personal data value in test
data, or a broken allowlist. Exit 2: the scan could not run (git failed, a bad pattern file).

Standard library only, and it imports no other awbp module.
"""
from __future__ import annotations

import argparse
import fnmatch
import functools
import hashlib
import json
import math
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
# Bytes read per file; a larger file is scanned up to here and named as truncated.
MAX_BYTES = 4 * 1024 * 1024
EMPTY_TREE = "4b825dc642cb6eb9a060e54bf8d69288fbee4904"
ZERO_SHA = re.compile(r"^0+$")


class PatternsError(RuntimeError):
    """The pattern file is missing or malformed: no consumer may scan with a guessed list."""


@dataclass(frozen=True)
class SecretPattern:
    name: str
    regex: "re.Pattern[str]"
    source: str
    placeholder_check: bool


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
    allowed_email_domains: tuple[str, ...]
    allowed_email_local_parts: frozenset[str]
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
                                         str(row.get("source", "")), bool(row.get("placeholder_check"))))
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
            allowed_email_domains=tuple(d.lower() for d in personal["allowed_email_domains"]),
            allowed_email_local_parts=frozenset(p.lower() for p in personal["allowed_email_local_parts"]),
            not_tlds=frozenset(t.lower() for t in personal["not_top_level_domains"]),
            allowed_phone=tuple(_compile(f"allowed_phone[{i}]", p) for i, p in enumerate(personal["allowed_phone"])),
            known_fakes=frozenset(_compact(v) for v in personal["known_fakes"]),
            test_data_paths=frozenset(p.lower() for p in personal["test_data_paths"]),
            test_data_names=tuple(n.lower() for n in personal["test_data_names"]),
            registry_paths=tuple(registry["default_paths"]), registry_kind=str(registry["kind"]),
            registry_min_length=int(registry["min_length"]),
            skip_folders=frozenset(data["skip_folders"]),
            binary_extensions=frozenset(e.lower() for e in data["binary_extensions"]))
    except PatternsError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError) as error:
        raise PatternsError(f"{source} is malformed: {type(error).__name__}: {error}") from None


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
    """What a repository adds: more allowed email domains and test data folders, and its client names."""
    allowed_email_domains: tuple[str, ...] = ()
    test_data_paths: tuple[str, ...] = ()
    client_names: tuple[str, ...] = ()
    problems: list[str] = field(default_factory=list)
    registry_path: str | None = None


def _registry_names(path: Path) -> list[str]:
    text = path.read_text(encoding="utf-8-sig")
    if path.suffix.lower() == ".json":
        data = json.loads(text)
        rows = data.get("clients", []) if isinstance(data, dict) else data
        names: list[str] = []
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, str):
                names.append(row)
            elif isinstance(row, dict):
                names += [str(row[key]) for key in ("name", "slug", "id") if isinstance(row.get(key), str)]
        return names
    return [line.strip() for line in text.splitlines() if line.strip() and not line.lstrip().startswith("#")]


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
    candidates = [data["client_registry"]] if isinstance(data.get("client_registry"), str) else list(
        patterns.registry_paths)
    for candidate in candidates:
        registry = root / candidate
        if registry.is_file():
            try:
                names = _registry_names(registry)
            except (OSError, ValueError) as error:
                config.problems.append(f"client registry {candidate} is unreadable ({type(error).__name__}); "
                                       "no client names were checked")
                break
            config.client_names = tuple(sorted({n.strip() for n in names
                                                if len(n.strip()) >= patterns.registry_min_length}))
            config.registry_path = candidate
            break
        if isinstance(data.get("client_registry"), str):
            config.problems.append(f"client registry {candidate} named in {source.name} does not exist")
    return config


@dataclass
class Allowlist:
    problems: list[str]
    exact: dict[tuple[str, str], str]
    globs: list[tuple[str, str, str]]       # (path glob, pattern or kind, reason)

    def reason(self, path: str, pattern: str, fingerprint: str) -> str | None:
        hit = self.exact.get((path, fingerprint))
        if hit is not None:
            return hit
        for glob, name, why in self.globs:
            if name == pattern and fnmatch.fnmatchcase(path, glob):
                return why
        return None


ALLOWLIST_SHAPE = ('{"entries": [{"path": "<file>", "fingerprint": "<as the scan printed it>", "reason": "<why it is '
                   'fake>"}]}; for high-entropy-string and personal data kinds an entry may instead give "pattern" '
                   'and a path glob, with a reason')


def load_allowlist(root: str | Path, path: str | Path | None = None,
                   patterns: Patterns | None = None) -> Allowlist:
    """The allowlist (default <root>/.agentic/secret-allowlist.json). An entry without a reason, or a malformed
    file, is a problem and allowlists nothing. A path glob entry is allowed only for the entropy rule and the
    personal data kinds: a provider key or a password needs its exact fingerprint."""
    patterns = patterns or load_patterns()
    source = Path(path) if path is not None else Path(root) / ALLOWLIST
    label = ALLOWLIST if path is None else str(path)
    empty = Allowlist([], {}, [])
    if not source.is_file():
        return empty
    try:
        document = json.loads(source.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as error:
        return Allowlist([f"{label} is unreadable ({type(error).__name__}: {error}); it must be {ALLOWLIST_SHAPE}"],
                         {}, [])
    entries = document.get("entries") if isinstance(document, dict) else None
    if not isinstance(entries, list):
        return Allowlist([f"{label} is malformed: it must be {ALLOWLIST_SHAPE}"], {}, [])
    globbable = {patterns.entropy_name, *patterns.personal_kinds}
    result = Allowlist([], {}, [])
    for index, entry in enumerate(entries):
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


# ── matching ────────────────────────────────────────────────────────────────────────

def _line_of(text: str, offset: int) -> int:
    return text.count("\n", 0, offset) + 1


def _value(match: "re.Match[str]") -> str:
    return match.group(1) if match.groups() and match.group(1) else match.group(0)


def _path_skipped(path: str, globs: Iterable[str]) -> bool:
    name = PurePosixPath(path).name
    return any(fnmatch.fnmatchcase(name, glob) or fnmatch.fnmatchcase(path, glob) for glob in globs)


def find_secrets(text: str, path: str = "", *, entropy: bool = True,
                 patterns: Patterns | None = None) -> list[dict[str, Any]]:
    """Every secret in `text`: [{line, pattern, fingerprint}], by line. `path` lets the entropy rule skip lock
    and minified files; entropy=False leaves the rule out (the gate's run records: machine output)."""
    patterns = patterns or load_patterns()
    rows: list[dict[str, Any]] = []
    spans: list[tuple[int, int]] = []
    for row in patterns.secrets:
        for match in row.regex.finditer(text):
            value = _value(match)
            if row.placeholder_check and patterns.placeholder.search(value):
                continue
            start, end = match.span(1) if match.groups() and match.group(1) else match.span()
            if any(start < b and a < end for a, b in spans):
                continue    # an earlier, more specific pattern already named this value
            spans.append((start, end))
            rows.append({"line": _line_of(text, match.start()), "pattern": row.name,
                         "fingerprint": secret_fingerprint(value)})
    if entropy and not _path_skipped(path, patterns.entropy_skip_paths):
        for match in patterns.entropy_candidate.finditer(text):
            value = match.group(1)
            start, end = match.span(1)
            if any(start < b and a < end for a, b in spans) or not is_high_entropy(value, patterns):
                continue
            rows.append({"line": _line_of(text, start), "pattern": patterns.entropy_name,
                         "fingerprint": secret_fingerprint(value)})
    return sorted(rows, key=lambda r: (r["line"], r["pattern"]))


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
    """Whether a personal data shape is a real looking value (True) rather than a fake or noise."""
    if _compact(value) in patterns.known_fakes:
        return False
    if check == "email-domain":
        local, domain = match.group(1), match.group(2)
        tld = domain.rsplit(".", 1)[-1].lower()
        allowed = patterns.allowed_email_domains + (config.allowed_email_domains if config else ())
        return not (tld in patterns.not_tlds or local.lower() in patterns.allowed_email_local_parts
                    or _domain_allowed(domain, allowed))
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


def find_personal_data(text: str, path: str = "", *, patterns: Patterns | None = None,
                       config: RepoConfig | None = None) -> list[dict[str, Any]]:
    """Every personal data value in `text`: [{line, pattern, fingerprint, severity}], by line. severity is
    "block" for a block_kinds value in a test data file, else "warn"."""
    patterns = patterns or load_patterns()
    test_data = is_test_data(path, patterns, config)
    rows: list[dict[str, Any]] = []
    for row in patterns.personal:
        for match in row.regex.finditer(text):
            value = _value(match) if row.kind != "email" else match.group(0)
            if not _personal_ok(row.kind, row.check, match, value, patterns, config):
                continue
            rows.append({"line": _line_of(text, match.start()), "pattern": row.kind,
                         "fingerprint": personal_fingerprint(row.kind, value),
                         "severity": "block" if test_data and row.kind in patterns.block_kinds else "warn"})
    for name in (config.client_names if config else ()):
        for match in re.finditer(r"(?<![A-Za-z0-9_])" + re.escape(name) + r"(?![A-Za-z0-9_])", text, re.I):
            rows.append({"line": _line_of(text, match.start()), "pattern": patterns.registry_kind,
                         "fingerprint": personal_fingerprint(patterns.registry_kind, name), "severity": "warn"})
    return sorted(rows, key=lambda r: (r["line"], r["pattern"]))


def redact(text: str, patterns: Patterns | None = None) -> str:
    """`text` with every secret pattern match replaced by its fingerprint (placeholders too: redacting a
    harmless value costs nothing)."""
    patterns = patterns or load_patterns()
    for row in patterns.secrets:
        def mask(match: "re.Match[str]") -> str:
            secret = _value(match)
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
    problems: list[str] = field(default_factory=list)
    truncated: list[str] = field(default_factory=list)


def scan_texts(items: Iterable[tuple[str, str]], *, root: Path, allowlist: Allowlist, config: RepoConfig,
               secrets: bool = True, personal: bool = True, patterns: Patterns | None = None) -> ScanResult:
    """Scan (path, text) pairs: secrets block, personal data blocks or warns by its severity, allowlisted
    rows are listed with their reason."""
    patterns = patterns or load_patterns()
    result = ScanResult(problems=list(allowlist.problems) + list(config.problems))
    for path, text in items:
        result.files_scanned += 1
        rows: list[dict[str, Any]] = []
        if secrets:
            rows += [dict(r, kind="secret", severity="block") for r in find_secrets(text, path, patterns=patterns)]
            if patterns.credential_file_names.search(path):
                rows.insert(0, {"line": 0, "pattern": "credential-file-name", "kind": "secret", "severity": "block",
                                "fingerprint": secret_fingerprint(text)})
        if personal:
            rows += [dict(r, kind="personal-data") for r in find_personal_data(text, path, patterns=patterns,
                                                                               config=config)]
        for row in rows:
            row = {"path": path, **row}
            why = allowlist.reason(path, row["pattern"], row["fingerprint"])
            if why is not None:
                result.allowlisted.append(dict(row, reason=why))
            elif row["severity"] == "block":
                result.blocking.append(row)
            else:
                result.warnings.append(row)
    return result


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


def _unquote(path: str) -> str:
    if len(path) >= 2 and path[0] == '"' and path[-1] == '"':
        raw = path[1:-1].encode("latin-1", "backslashreplace").decode("unicode_escape")
        return raw.encode("latin-1", "replace").decode("utf-8", "replace")
    return path


def added_lines(diff: str) -> dict[str, str]:
    """{path: text} from a `git diff -U0` output: each file's added lines at their own line numbers, every
    other line empty, so a finding's line is the line in the new file."""
    files: dict[str, dict[int, str]] = {}
    current: str | None = None
    line_no = 0
    for raw in diff.split("\n"):
        if raw.startswith("+++ "):
            target = raw[4:].rstrip("\r")
            current = None if target == "/dev/null" else _unquote(target)
            if current is not None and current.startswith("b/"):
                current = current[2:]
            if current is not None:
                files.setdefault(current, {})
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
    texts: dict[str, str] = {}
    for path, lines in files.items():
        if lines:
            last = max(lines)
            texts[path] = "\n".join(lines.get(i, "") for i in range(1, last + 1))
    return texts


def diff_texts(root: Path, base: str, head: str | None = "HEAD", staged: bool = False) -> dict[str, str]:
    args = ["diff", "--no-color", "--no-ext-diff", "--no-renames", "-U0", "--diff-filter=ACMRT"]
    if staged:
        args.append("--cached")
        if base:
            args.append(base)
    else:
        args += [base, head or "HEAD"]
    return added_lines(_git(root, *args))


def pre_push_texts(root: Path, stdin: str) -> dict[str, str]:
    """The lines a push adds, from the refs git hands a pre-push hook on stdin
    (`<local ref> <local sha> <remote ref> <remote sha>` per line). A new branch is compared with what the
    remote already has (`--not --remotes`), or with the empty tree when the remote has nothing."""
    texts: dict[str, str] = {}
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
        for path, text in diff_texts(root, base, local).items():
            texts[path] = text if path not in texts else texts[path] + "\n" + text
    return texts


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
    parser.add_argument("--head", default="HEAD", help="the last commit for --diff (default HEAD)")
    parser.add_argument("--root", help="the repository root (default: the git top level of this folder)")
    parser.add_argument("--allowlist", help=f"the allowlist file (default <root>/{ALLOWLIST})")
    parser.add_argument("--config", help=f"personal data settings (default <root>/{REPO_CONFIG}, optional)")
    parser.add_argument("--patterns", help="the pattern file (default: secret-patterns.json beside this script)")
    parser.add_argument("--only", choices=("secrets", "personal-data"), help="run one of the two scans")
    parser.add_argument("--strict", action="store_true", help="warnings fail too")
    parser.add_argument("--json", action="store_true", help="print one JSON report instead of lines")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    try:
        patterns = load_patterns(args.patterns)
        if args.root:
            root = Path(args.root).resolve()
        else:
            root = Path(_git(Path.cwd(), "rev-parse", "--show-toplevel").strip()).resolve()
        truncated: list[str] = []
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
                mode_name, texts = "pre-push", pre_push_texts(root, sys.stdin.read())
            elif args.staged:
                mode_name, texts = "staged", diff_texts(root, "", staged=True)
            else:
                mode_name, texts = "diff", diff_texts(root, args.diff, args.head)
            items = [(path, text) for path, text in sorted(texts.items()) if not is_binary(path, text, patterns)]
        allowlist = load_allowlist(root, args.allowlist, patterns)
        config = load_repo_config(root, args.config, patterns)
        result = scan_texts(items, root=root, allowlist=allowlist, config=config,
                            secrets=args.only != "personal-data", personal=args.only != "secrets",
                            patterns=patterns)
        result.truncated = truncated
    except (PatternsError, GitError) as error:
        message = f"secret scan could not run: {error}"
        print(json.dumps({"schema_version": 1, "verdict": "ERROR", "reason": message}) if args.json else message,
              file=sys.stdout if args.json else sys.stderr)
        return 2
    allow_problems = [p for p in result.problems if p in allowlist.problems]
    failed = bool(result.blocking or allow_problems or (args.strict and result.warnings))
    if args.json:
        print(json.dumps({
            "schema_version": 1, "mode": mode_name, "root": str(root), "files_scanned": result.files_scanned,
            "verdict": "FAIL" if failed else "PASS", "blocking": result.blocking, "warnings": result.warnings,
            "allowlisted": result.allowlisted, "problems": result.problems, "truncated": result.truncated,
            "patterns": patterns.secret_names, "personal_data_kinds": patterns.personal_kinds,
            "rule": "a secret blocks; a personal data value in test data blocks, elsewhere it warns; only a "
                    "fingerprint is ever shown; an allowlist entry needs a reason"}, indent=2))
    else:
        for row in result.blocking:
            print(f"BLOCK {_row_text(row)}")
        for row in result.warnings:
            print(f"WARN  {_row_text(row)}")
        for row in result.allowlisted:
            print(f"ALLOWED {_row_text(row)}: {row['reason']}")
        for problem in result.problems:
            print(f"{'BLOCK' if problem in allow_problems else 'WARN '} {problem}")
        for rel in result.truncated:
            print(f"WARN  {rel}: scanned only the first {MAX_BYTES} bytes")
        print(f"secret scan ({mode_name}): {result.files_scanned} files, {len(result.blocking)} blocking, "
              f"{len(result.warnings)} warnings, {len(result.allowlisted)} allowlisted: "
              f"{'FAIL' if failed else 'PASS'}")
        if result.blocking:
            print("Remove each blocking value (rotate a secret if it was real), or, for a known fake, add an entry "
                  f"with path, fingerprint and reason to {ALLOWLIST}.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
