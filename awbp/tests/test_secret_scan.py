#!/usr/bin/env python3
"""The one secret and personal data scan (synthesis items G1 and G17): awbp/secret-patterns.json read by
awbp/secret_scan.py, its CLI, the pre-submit gate, and the PowerShell Evals script.

  * every secret pattern in the pattern file fires on a planted fake, and a test fails when a pattern has
    no fake here; near misses (placeholders, environment references, digests, ids, test keys) do not fire;
  * the entropy rule: shannon_entropy has known values, a random 40 character key fires, a hex digest, a
    word id and a lock file do not;
  * personal data: a real domain email, a checksum valid PESEL, IBAN and codice fiscale, a valid SSN
    shape, an international phone number and a passport number fire; published test values, test
    domains and broken checksums do not; in test data the block kinds block, elsewhere they warn;
  * a client registry the repository provides adds its names as warnings;
  * the allowlist: an exact fingerprint, a path glob for the entropy rule and personal data only, and an
    entry without a reason allowlists nothing;
  * the CLI in a scratch git repository: --diff, --staged, --files, --pre-push, --json and --strict exit 1
    on a finding and 0 without one, exit 2 when the pattern file is broken, and never print a value;
  * the gate: new patterns, the entropy rule and personal data in a change, nothing from the entropy rule
    in a run record, and secret-scan-unavailable (fail closed) when secret_scan.py is not beside it;
  * the PowerShell consumer (the Stable Evals script once it reads the list, else its draft in
    workstreams/2026-10-03-review-and-security/stable-drafts) fires on the same fakes with the same
    fingerprints, and its patterns compile in .NET.

Sandboxed: every folder is a temp folder, HOME, USERPROFILE, TEMP, TMP, APPDATA, LOCALAPPDATA and the
anchor folder are private, the environment is an allowlist, nothing touches the network, and awbp/ is
byte-identical before and after (files other builders edit concurrently are left out of that comparison,
see CONCURRENT_EDITS). Every fake is assembled at run time, so this file holds no value any scan flags.

    python -B awbp/tests/test_secret_scan.py
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parents[1]
ROOT = AWBP.parent
GATE = AWBP / "pre_submit_gate.py"
CLI = AWBP / "secret_scan.py"
PASS: list[str] = []
FAIL: list[str] = []
SKIPPED: list[str] = []
CONCURRENT_EDITS = re.compile(r"^(knowledge\.py|mcp_server\.py|mcp_exclusions\.json|prepare_context\.py|test_integrity\.py"
                              r"|templates/.*|tests/fixtures/ci_templates/.*|tests/test_test_integrity\w*\.py"
                              r"|tests/test_catalogue\.py|tests/test_knowledge\w*\.py|tests/test_mcp\w*\.py"
                              r"|tests/test_templates?\w*\.py)$")
ENV_KEEP = ("SYSTEMROOT", "WINDIR", "COMSPEC", "PATH", "PATHEXT", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE",
            "OS", "LANG", "LC_ALL", "PSModulePath")
DRAFT_PS1 = ROOT / "workstreams" / "2026-10-03-review-and-security" / "stable-drafts" / "Evals" / "tools" / \
    "check-secret-hygiene.ps1"
STABLE_PS1 = ROOT / "Evals" / "tools" / "check-secret-hygiene.ps1"


def check(name: str, condition: bool, detail: object = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + str(detail)[:700] if detail != '' and not condition else ''}")


def repo_snapshot() -> dict[str, str]:
    rows = {}
    for path in sorted(AWBP.rglob("*")):
        rel = path.relative_to(AWBP).as_posix()
        if path.is_file() and "__pycache__" not in path.parts and not CONCURRENT_EDITS.match(rel):
            rows[rel] = hashlib.sha256(path.read_bytes()).hexdigest()
    return rows


def sandbox(root: Path) -> None:
    private = {}
    for name in ("HOME", "USERPROFILE", "TEMP", "TMP", "APPDATA", "LOCALAPPDATA", "AWBP_ANCHOR_DIR"):
        folder = root / "private" / name.lower()
        folder.mkdir(parents=True, exist_ok=True)
        private[name] = str(folder)
    # Windows PowerShell finds LocalApplicationData through the profile (USERPROFILE/AppData/Local), not the
    # LOCALAPPDATA variable, and gets "" when that folder is missing: its module analysis cache then lands in the
    # current folder. Give the private profile that folder and point the cache into the sandbox.
    (Path(private["USERPROFILE"]) / "AppData" / "Local").mkdir(parents=True, exist_ok=True)
    (Path(private["USERPROFILE"]) / "AppData" / "Roaming").mkdir(parents=True, exist_ok=True)
    kept = {key: os.environ[key] for key in ENV_KEEP if key in os.environ}
    os.environ.clear()
    os.environ.update(kept)
    os.environ.update(private)
    os.environ["PSModuleAnalysisCachePath"] = str(Path(private["TEMP"]) / "ps-module-cache")
    os.environ.update({"PYTHONDONTWRITEBYTECODE": "1", "PYTHONIOENCODING": "utf-8", "GIT_CONFIG_NOSYSTEM": "1",
                       "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.com", "GIT_COMMITTER_NAME": "t",
                       "GIT_COMMITTER_EMAIL": "t@example.com"})
    tempfile.tempdir = private["TEMP"]


# ── planted fakes, assembled at run time ────────────────────────────────────────────

def base62(seed: str, length: int) -> str:
    """A deterministic random looking key from the base62 alphabet."""
    alphabet = "".join(chr(c) for c in range(48, 58)) + "".join(chr(c) for c in range(65, 91)) + \
        "".join(chr(c) for c in range(97, 123))
    out, block = "", seed
    while len(out) < length:
        block = hashlib.sha256(block.encode()).hexdigest()
        out += "".join(alphabet[int(block[i:i + 2], 16) % 62] for i in range(0, 64, 2))
    return out[:length]


def secret_fakes() -> dict[str, tuple[str, str]]:
    """{pattern name: (a line holding the fake, the value its fingerprint is taken from)}."""
    k40 = base62("aws", 40)
    pw = "Tr0ub4dor" + "&3horse"
    jwt = ("ey" + "J" + base62("h", 18) + "." + "ey" + "J" + base62("p", 30) + "." + base62("s", 43))
    pem = ("-----BEGIN " + "OPENSSH PRIVATE KEY-----\n" + base62("pem", 64) + "\n-----END " + "OPENSSH PRIVATE KEY-----")
    dbpw = "Pg" + "s3cur3" + "Value9"
    env_val = "Zk2" + "pQ9xL" + "7vB"
    ent = base62("entropy", 40)
    return {
        "anthropic-api-key": (f"KEY = '{'sk-' + 'ant-' + 'api03-' + base62('a', 32)}'", 'sk-' + 'ant-' + 'api03-' + base62('a', 32)),
        "openai-project-key": (f"KEY = '{'sk-' + 'proj-' + base62('p', 30)}'", 'sk-' + 'proj-' + base62('p', 30)),
        "json-oauth-token": ('{"' + 'refreshToken": "' + base62("r", 30) + '"}', base62("r", 30)),
        "openai-api-key": (f"KEY = '{'sk-' + base62('o', 48)}'", 'sk-' + base62('o', 48)),
        "aws-access-key-id": ("id = " + "AK" + "IA" + base62("id", 16).upper(), "AK" + "IA" + base62("id", 16).upper()),
        "aws-secret-access-key": ("aws_secret_" + "access_key = " + k40, k40),
        "github-token": ("token: " + "gh" + "p_" + base62("g", 36), "gh" + "p_" + base62("g", 36)),
        "github-fine-grained-token": ("t = " + "github" + "_pat_" + base62("f", 40), "github" + "_pat_" + base62("f", 40)),
        "slack-token": ('S = "' + "xo" + "xb-" + base62("s", 24) + '"', "xo" + "xb-" + base62("s", 24)),
        "stripe-live-key": ("k = " + "sk" + "_live_" + base62("st", 24), "sk" + "_live_" + base62("st", 24)),
        "google-api-key": ("g = " + "AI" + "za" + base62("goo", 35), "AI" + "za" + base62("goo", 35)),
        "private-key-block": (pem, pem),
        "jwt": ("Authorization: Bearer " + jwt, jwt),
        "database-url-password": ('DATABASE_URL = "' + "postgresql" + "://app:" + dbpw + "@db.internal:5432/hermes" + '"',
                                  dbpw),
        "password-assignment": ('db_password = "' + pw + '"', pw),
        "env-file-secret": ("DB_" + "PASSWORD=" + env_val, env_val),
        "high-entropy-string": ('signing = "' + ent + '"', ent),
    }


def secret_near_misses() -> list[tuple[str, str]]:
    """(why, a line no secret pattern may fire on)."""
    hexd = hashlib.sha256(b"x").hexdigest()
    return [
        ("environment reference", 'password = "${DB_PASSWORD}"'),
        ("a call, not a literal", "password = get_password()"),
        ("a comparison, not an assignment", 'if password == "hunter2hunter":'),
        ("placeholder word", 'password = "changeme"'),
        ("angle bracket placeholder", 'api_key: "<your api key>"'),
        ("a fake marked as one", 'api_key = "' + "sk-" + 'test-not-a-real-key-123"'),
        ("a name that does not end in a credential word", 'password_hash_field = "argon2id_column_name"'),
        ("a database URL without a password", 'DATABASE_URL = "' + "postgresql" + '://app@localhost:5432/db"'),
        ("a database URL whose password is a reference", "postgresql" + "://app:${PGPASSWORD}@db/app"),
        ("an env line with a reference", "API_" + "TOKEN=${TOKEN}"),
        ("a lower case code assignment", "        token = self._next_token()"),
        ("a sha256 hex digest", 'digest = "' + hexd + '"'),
        ("an SRI integrity value", 'integrity="sha384-' + base62("sri", 64) + '"'),
        ("an alphabet constant", 'CHARS = "' + "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789" + '"'),
        ("a tool use id", '"tool_use_id": "' + "toolu_" + base62("tu", 24) + '"'),
        ("an id made of words", '"run_id": "s2-07-A-foreign-markdown-it-py-415-abc"'),
        ("a repeated low entropy string", 'x = "' + "Q7wE" * 10 + '"'),
        ("a single JWT segment", 'header = "' + "ey" + 'JhbGciOiJIUzI1NiJ9"'),
        ("a Stripe test key", "k = " + "sk" + "_test_" + base62("t", 24)),
        ("an access key id one character short", "id = " + "AK" + "IA" + base62("id", 15).upper()),
        ("an aws secret read from the environment", 'aws_secret_' + 'access_key = os.environ["AWS_SECRET"]'),
        ("a path in quotes", '"candidate_path": "Research/candidate-packages/2026-10-03-review/notes"'),
    ]


def pesel(prefix9: str) -> str:
    """A checksum valid PESEL from its first 10 digits minus one (yymmdd + 3 serial digits + sex digit)."""
    digits = [int(c) for c in prefix9]
    weights = (1, 3, 7, 9, 1, 3, 7, 9, 1, 3)
    return prefix9 + str((10 - sum(d * w for d, w in zip(digits, weights)) % 10) % 10)


def iban(country: str, bban: str) -> str:
    moved = bban + country + "00"
    check = 98 - int("".join(str(int(c, 36)) for c in moved)) % 97
    return f"{country}{check:02d}{bban}"


def codice_fiscale(first15: str) -> str:
    odd = dict(zip("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ",
                   [1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 1, 0, 5, 7, 9, 13, 15, 17, 19, 21, 2, 4, 18, 20, 11, 3, 6, 8,
                    12, 14, 16, 10, 22, 25, 24, 23]))
    total = sum(odd[c] if i % 2 == 0 else (int(c) if c.isdigit() else ord(c) - 65) for i, c in enumerate(first15))
    return first15 + chr(65 + total % 26)


def personal_fakes() -> dict[str, tuple[str, str]]:
    """{kind: (a line holding a real looking value, the value)} for every personal data kind but client-name."""
    email = "jan.kowal" + "ski" + "@" + "gmail" + ".com"
    p = pesel("9002150123")
    i = iban("PL", "1090" + "1014" + "0000" + "0712" + "1981" + "2875")
    cf = codice_fiscale("VRD" + "GPP" + "13R10" + "B293")
    return {
        "email": (f'contact = "{email}"', email),
        "pesel": (f"pesel: {p}", p),
        "iban": (f'"account": "{i}"', i),
        "codice-fiscale": (f"cf = '{cf}'", cf),
        "us-ssn": ("ssn = 536-" + "22-" + "8164", "536-" + "22-" + "8164"),
        "phone": ("tel: +48 601" + " 234 " + "567", "+48 601" + " 234 " + "567"),
        "passport": ("passport_no: " + "EK" + "4521873", "EK" + "4521873"),
    }


def personal_near_misses() -> list[tuple[str, str]]:
    bad_pesel = pesel("9002150123")[:-1] + str((int(pesel("9002150123")[-1]) + 1) % 10)
    good_iban = iban("PL", "1090" + "1014" + "0000" + "0712" + "1981" + "2875")
    bad_iban = good_iban[:-1] + str((int(good_iban[-1]) + 1) % 10)
    cf = codice_fiscale("VRD" + "GPP" + "13R10" + "B293")
    bad_cf = cf[:-1] + ("A" if cf[-1] != "A" else "B")
    return [
        ("an example.com address", 'email = "jan' + "@" + 'example.com"'),
        ("a .test address", "user" + "@" + "shop.test"),
        ("a git remote", "git" + "@" + "github.com:org/repo.git"),
        ("an image at 2x", "logo" + "@" + "2x.png"),
        ("a decorator in an escaped string", '"import pytest\\n\\n' + "@" + 'pytest.mark.parametrize(\\"x\\", [1])"'),
        ("a decorator call", "app" + "@" + "router.get('/x')"),
        ("a PESEL with a wrong checksum", "pesel: " + bad_pesel),
        ("the published example PESEL", "pesel: 440514" + "01359"),
        ("a PESEL whose date does not exist", "pesel: " + pesel("9013450123")),
        ("an IBAN with a wrong check", '"account": "' + bad_iban + '"'),
        ("the published example IBAN", "DE89" + "3704" + "0044" + "0532" + "0130" + "00"),
        ("a codice fiscale with a wrong control letter", "cf = '" + bad_cf + "'"),
        ("the published example codice fiscale", "RSS" + "MRA" + "85T10A562S"),
        ("an SSN with area 000", "000-" + "12-" + "3456"),
        ("the published example SSN", "123-" + "45-" + "6789"),
        ("a fictional NANP number", "+1 202 555 " + "0143"),
        ("a UK drama number", "+44 7700 900" + "123"),
        ("too few digits for a phone", "+48 12" + "34"),
        ("a date", "2026-10-04"),
        ("a timestamp in milliseconds", "1759571234567"),
    ]


def sp(module):
    return module.load_patterns()


# ── unit checks on the module ───────────────────────────────────────────────────────

def test_module(scan) -> None:
    patterns = sp(scan)
    fakes = secret_fakes()
    names = [row.name for row in patterns.secrets] + [patterns.entropy_name]
    check("every secret pattern in the pattern file has a planted fake here",
          sorted(set(names) - set(fakes)) == [], sorted(set(names) - set(fakes)))
    for name, (line, value) in fakes.items():
        rows = scan.find_secrets(line + "\n", "src/config.py", patterns=patterns)
        check(f"G1 fires: {name}", (1, name, scan.secret_fingerprint(value)) in
              [(r["line"], r["pattern"], r["fingerprint"]) for r in rows], rows)
    for why, line in secret_near_misses():
        rows = scan.find_secrets(line + "\n", "src/config.py", patterns=patterns)
        check(f"G1 near miss does not fire: {why}", rows == [], rows)
    check("a value two patterns match is named once, by the more specific pattern",
          [r["pattern"] for r in scan.find_secrets('{"' + 'accessToken": "' + base62("at", 30) + '"}', "a.json",
                                                   patterns=patterns)] == ["json-oauth-token"])

    check("entropy: 'aaaa' is 0 bits", scan.shannon_entropy("aaaa") == 0.0)
    check("entropy: 'ab' is 1 bit, 'abcd' 2 bits",
          abs(scan.shannon_entropy("ab") - 1) < 1e-9 and abs(scan.shannon_entropy("abcd") - 2) < 1e-9)
    check("entropy: a random 40 character base62 key is high entropy", scan.is_high_entropy(base62("k", 40), patterns))
    check("entropy: a 31 character key is under min_length", not scan.is_high_entropy(base62("k", 31), patterns))
    check("entropy: a hex digest is not high entropy",
          not scan.is_high_entropy(hashlib.sha256(b"y").hexdigest(), patterns))
    check("entropy: a key with no digit lacks a character class",
          not scan.is_high_entropy(re.sub(r"[0-9]", "q", base62("k", 40)), patterns))
    ent_line = secret_fakes()["high-entropy-string"][0]
    check("entropy: a lock file is not scanned by the entropy rule",
          scan.find_secrets(ent_line, "web/package-lock.json", patterns=patterns) == []
          and scan.find_secrets(ent_line, "web/app.json", patterns=patterns) != [])
    check("entropy: entropy=False leaves the rule out",
          scan.find_secrets(ent_line, "a.py", entropy=False, patterns=patterns) == [])

    for kind, (line, value) in personal_fakes().items():
        rows = scan.find_personal_data(line + "\n", "tests/fixtures/users.json", patterns=patterns)
        hit = [r for r in rows if r["pattern"] == kind]
        check(f"G17 fires: {kind}", [r["fingerprint"] for r in hit] == [scan.personal_fingerprint(kind, value)], rows)
        expected = "block" if kind in patterns.block_kinds else "warn"
        check(f"G17 severity in test data: {kind} is {expected}", [r["severity"] for r in hit] == [expected], hit)
        src = scan.find_personal_data(line + "\n", "app/service.py", patterns=patterns)
        check(f"G17 outside test data only warns: {kind}", [r["severity"] for r in src if r["pattern"] == kind]
              == ["warn"], src)
        check(f"G17 fingerprint holds no leading characters of the value: {kind}",
              all(value[:4] not in r["fingerprint"] for r in hit) or kind == "email", hit)
    for why, line in personal_near_misses():
        rows = scan.find_personal_data(line + "\n", "tests/fixtures/users.json", patterns=patterns)
        check(f"G17 near miss does not fire: {why}", rows == [], rows)
    check("G17 email fingerprint shows the domain, not the local part",
          scan.personal_fingerprint("email", "anna" + "@" + "corp.pl").startswith("email@corp.pl:")
          and "anna" not in scan.personal_fingerprint("email", "anna" + "@" + "corp.pl"))

    for path, expected in (("tests/fixtures/a.json", True), ("db/seeds/users.sql", True), ("src/seed_data.py", True),
                           ("app/__mocks__/api.ts", True), ("web/user.test.ts", True), ("pkg/conftest.py", True),
                           ("app/models/user.py", False), ("docs/guide.md", False), ("src/testimony.py", False)):
        check(f"test data path: {path} is {expected}", scan.is_test_data(path, patterns) is expected)

    check("checksums: PESEL, IBAN, codice fiscale and SSN accept their valid values",
          scan.pesel_valid(pesel("8512310456")) and scan.iban_valid(iban("DE", "370400440532013001"))
          and scan.codice_fiscale_valid(codice_fiscale("BNCLRA80A41F205")) and scan.us_ssn_valid("536-22-8164"))
    check("checksums: an IBAN of the wrong length for its country is rejected",
          not scan.iban_valid(iban("PL", "1090101400000712198128")))


def test_repo_config_and_allowlist(scan, root: Path) -> None:
    patterns = sp(scan)
    repo = root / "cfg-repo"
    (repo / ".agentic").mkdir(parents=True)
    names = ["Valdurasca" + " Comune", "Acme" + "Insure", "XY"]
    (repo / ".agentic" / "client-registry.json").write_text(json.dumps(
        {"clients": [{"id": "c1", "name": names[0], "slug": "valdurasca"}, {"name": names[1]}, {"name": names[2]}]}),
        encoding="utf-8")
    config = scan.load_repo_config(repo, patterns=patterns)
    check("client registry: names and slugs of at least min_length are read, a 2 letter name or id is not",
          sorted(config.client_names) == sorted([names[0], names[1], "valdurasca"]), config.client_names)
    rows = scan.find_personal_data("# for " + names[1].lower() + " only\n", "src/billing.py", patterns=patterns,
                                   config=config)
    check("client registry: a client name in code is a client-name warning, matched case blind",
          [(r["pattern"], r["severity"]) for r in rows] == [("client-name", "warn")], rows)
    check("client registry: none present, no client names",
          scan.load_repo_config(root / "nothing-here", patterns=patterns).client_names == ())
    (repo / ".agentic" / "personal-data.json").write_text(json.dumps(
        {"allowed_email_domains": ["corp-staging.pl"], "test_data_paths": ["qa/data"]}), encoding="utf-8")
    config = scan.load_repo_config(repo, patterns=patterns)
    check("repository config: an allowed test domain does not fire",
          scan.find_personal_data("a" + "@" + "corp-staging.pl\n", "tests/x.py", patterns=patterns, config=config) == [])
    check("repository config: a declared test data folder makes an email block",
          [r["severity"] for r in scan.find_personal_data("a" + "@" + "realco.pl\n", "qa/data/users.csv",
                                                          patterns=patterns, config=config)] == ["block"])

    fp = scan.secret_fingerprint(secret_fakes()["password-assignment"][1])
    (repo / ".agentic" / "secret-allowlist.json").write_text(json.dumps({"entries": [
        {"path": "tests/a.py", "fingerprint": fp, "reason": "a fixture placeholder"},
        {"path": "assets/*", "pattern": "high-entropy-string", "reason": "bundled public hashes"},
        {"path": "tests/fixtures/*", "pattern": "email", "reason": "generated addresses"},
        {"path": "src/*", "pattern": "github-token", "reason": "never allowed by glob"},
        {"path": "tests/b.py", "fingerprint": fp, "reason": " "}]}), encoding="utf-8")
    allow = scan.load_allowlist(repo, patterns=patterns)
    check("allowlist: an exact fingerprint with a reason is allowed",
          allow.reason("tests/a.py", "password-assignment", fp) == "a fixture placeholder")
    check("allowlist: a path glob works for the entropy rule and for a personal data kind",
          allow.reason("assets/x.json", "high-entropy-string", "z") == "bundled public hashes"
          and allow.reason("tests/fixtures/u.json", "email", "z") == "generated addresses")
    check("allowlist: a path glob for a provider pattern allowlists nothing and is a problem",
          allow.reason("src/x.py", "github-token", "z") is None
          and any("only" in p and "github-token" in p for p in allow.problems), allow.problems)
    check("allowlist: an entry with a blank reason allowlists nothing and is a problem",
          allow.reason("tests/b.py", "password-assignment", fp) is None
          and any("gives no reason" in p for p in allow.problems), allow.problems)
    (repo / ".agentic" / "secret-allowlist.json").write_text("{not json", encoding="utf-8")
    check("allowlist: an unreadable file is a problem",
          any("unreadable" in p for p in scan.load_allowlist(repo, patterns=patterns).problems))

    bad = root / "bad-patterns.json"
    data = json.loads((AWBP / "secret-patterns.json").read_text(encoding="utf-8"))
    data["secrets"][0]["pattern"] = "(?P<x>abc)"
    bad.write_text(json.dumps(data), encoding="utf-8")
    try:
        scan.load_patterns(bad)
        raised = ""
    except scan.PatternsError as error:
        raised = str(error)
    check("pattern file: a named group (which .NET reads differently) is refused", "(?P" in raised, raised)


# ── the CLI in a scratch git repository ─────────────────────────────────────────────

def git(repo: Path, *args: str, stdin: str | None = None) -> str:
    done = subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, input=stdin, timeout=60)
    if done.returncode != 0:
        raise RuntimeError(f"git {args} failed: {done.stderr}")
    return done.stdout.strip()


def cli(repo: Path, *args: str, stdin: str | None = None, script: Path = CLI) -> tuple[int, str]:
    done = subprocess.run([sys.executable, "-B", str(script), *args], cwd=repo, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", input=stdin, timeout=300)
    return done.returncode, done.stdout + done.stderr


def no_fragment(name: str, output: str, values: list[str], width: int = 12) -> None:
    leaked = [value[:3] for value in values for i in range(0, max(1, len(value) - width + 1))
              if len(value[i:i + width]) == width and value[i:i + width].strip() and value[i:i + width] in output]
    check(f"{name}: no {width} character fragment of a planted value in the output", not leaked, leaked[:3])


def test_cli(scan, root: Path) -> None:
    repo = root / "cli-repo"
    (repo / "src").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "src" / "app.py").write_text("def f():\n    return 1\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    code, out = cli(repo, "--diff", base)
    check("CLI --diff: no change, exit 0", code == 0 and "PASS" in out, out[-300:])

    values = [v for _, v in secret_fakes().values()] + [v for _, v in personal_fakes().values()]
    lines = "\n".join(line for line, _ in secret_fakes().values())
    (repo / "src" / "settings.py").write_text("# settings\n" + lines + "\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "secrets")
    code, out = cli(repo, "--diff", base, "--json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    found = {r["pattern"] for r in report.get("blocking", [])}
    check("CLI --diff --json: exit 1 and every secret pattern is found",
          code == 1 and report.get("verdict") == "FAIL" and set(secret_fakes()) <= found, sorted(set(secret_fakes()) - found))
    check("CLI --diff: a finding's line is its line in the new file",
          any(r["pattern"] == "anthropic-api-key" and r["line"] == 2 for r in report.get("blocking", [])),
          report.get("blocking", [])[:2])
    no_fragment("CLI --diff --json", out, values)
    code, out = cli(repo, "--diff", base)
    check("CLI --diff: exit 1, a BLOCK line naming path, line, pattern and fingerprint",
          code == 1 and "BLOCK src/settings.py: line 2: anthropic-api-key (" in out, out[:300])
    no_fragment("CLI --diff text", out, values)

    head = git(repo, "rev-parse", "HEAD")
    code, out = cli(repo, "--pre-push", stdin=f"refs/heads/main {head} refs/heads/main {base}\n")
    check("CLI --pre-push: the pushed range with a secret exits 1", code == 1 and "BLOCK" in out, out[-300:])
    code, out = cli(repo, "--pre-push", stdin=f"refs/heads/main {head} refs/heads/main {'0' * 40}\n")
    check("CLI --pre-push: a new branch on a remote with nothing is scanned from the empty tree",
          code == 1 and "BLOCK" in out, out[-300:])
    code, out = cli(repo, "--pre-push", stdin=f"(delete) {'0' * 40} refs/heads/old {head}\n")
    check("CLI --pre-push: deleting a branch pushes nothing to scan, exit 0", code == 0, out[-300:])

    fixture = "\n".join(line for line, _ in personal_fakes().values())
    (repo / "tests" / "fixtures").mkdir(parents=True)
    (repo / "tests" / "fixtures" / "users.json").write_text(fixture + "\n", encoding="utf-8")
    git(repo, "add", "tests/fixtures/users.json")
    code, out = cli(repo, "--staged")
    check("CLI --staged: personal data in a staged fixture blocks (exit 1)",
          code == 1 and "BLOCK tests/fixtures/users.json" in out and "pesel" in out and "iban" in out, out[-400:])
    no_fragment("CLI --staged", out, values)
    git(repo, "commit", "-q", "-m", "fixture")

    (repo / "docs").mkdir()
    (repo / "docs" / "contact.md").write_text("Call " + personal_fakes()["phone"][1] + "\n", encoding="utf-8")
    code, out = cli(repo, "--files", "docs")
    check("CLI --files: a phone number in docs only warns, exit 0", code == 0 and "WARN  docs/contact.md" in out,
          out[-300:])
    code, out = cli(repo, "--files", "docs", "--strict")
    check("CLI --strict: the same warning exits 1", code == 1, out[-300:])
    code, out = cli(repo, "--files", "docs", "--only", "secrets")
    check("CLI --only secrets: personal data is not scanned", code == 0 and "WARN" not in out, out[-300:])
    code, out = cli(repo, "--files")
    check("CLI --files with no path scans every file git lists", code == 1 and "src/settings.py" in out
          and "docs/contact.md" in out, out[-300:])

    rows = json.loads(cli(repo, "--files", "src/settings.py", "--json")[1])["blocking"]
    entries = [{"path": r["path"], "fingerprint": r["fingerprint"], "reason": "planted fakes for this test"}
               for r in rows]
    (repo / ".agentic").mkdir()
    (repo / ".agentic" / "secret-allowlist.json").write_text(json.dumps({"entries": entries}), encoding="utf-8")
    code, out = cli(repo, "--files", "src/settings.py")
    check("CLI: every finding allowlisted by fingerprint with a reason, exit 0, each listed as ALLOWED",
          code == 0 and out.count("ALLOWED ") == len(rows), out[-300:])
    (repo / ".agentic" / "secret-allowlist.json").write_text("[", encoding="utf-8")
    code, out = cli(repo, "--files", "src/settings.py")
    check("CLI: a broken allowlist exits 1", code == 1 and "unreadable" in out, out[-300:])

    bad = root / "broken-patterns.json"
    bad.write_text("{", encoding="utf-8")
    code, out = cli(repo, "--files", "docs", "--patterns", str(bad))
    check("CLI: a broken pattern file exits 2 and says the scan could not run",
          code == 2 and "could not run" in out, out[-300:])
    code, out = cli(root, "--diff", "HEAD")
    check("CLI: outside a git repository exits 2", code == 2, out[-300:])


# ── the gate ────────────────────────────────────────────────────────────────────────

LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "add discount(x).", "source_line": 1, "status": "pending",
                            "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
EVIDENCE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
            "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
            "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a test fixture"}]}


def workspace(root: Path, name: str) -> Path:
    ws = root / name
    (ws / "tests").mkdir(parents=True)
    (ws / "pricing.py").write_text("def name():\n    return 'p'\n", encoding="utf-8")
    agentic = ws / ".agentic"
    agentic.mkdir()
    (agentic / "objective-ledger.json").write_text(json.dumps(LEDGER), encoding="utf-8")
    (agentic / "evidence.json").write_text(json.dumps(EVIDENCE), encoding="utf-8")
    shutil.copytree(ws, agentic / "baseline-workspace", ignore=shutil.ignore_patterns(".agentic"))
    (agentic / "baseline-record.json").write_text(json.dumps(
        {"schema_version": 1, "snapshot": "complete", "path": "baseline-workspace", "inventory": {}}), encoding="utf-8")
    return ws


def gate(ws: Path, root: Path, gate_path: Path = GATE) -> tuple[dict, str]:
    out = root / f"{ws.name}-result.json"
    done = subprocess.run(
        [sys.executable, "-B", str(gate_path), "--ledger", str(ws / ".agentic" / "objective-ledger.json"),
         "--evidence", str(ws / ".agentic" / "evidence.json"), "--workspace", str(ws), "--no-reexecute",
         "--output", str(out)], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300,
        cwd=root)
    try:
        result = json.loads(done.stdout)
    except ValueError:
        result = {"unparsed": done.stdout[-400:] + done.stderr[-400:]}
    return result, done.stdout + "\n" + done.stderr + "\n" + (out.read_text(encoding="utf-8") if out.is_file() else "")


def ids(rows) -> list[str]:
    return [row.get("id") for row in rows or []]


def test_gate(scan, root: Path) -> None:
    values = [v for _, v in secret_fakes().values()] + [v for _, v in personal_fakes().values()]
    ws = workspace(root, "g1-new-patterns")
    wanted = ("database-url-password", "password-assignment", "jwt", "aws-secret-access-key", "high-entropy-string",
              "env-file-secret", "google-api-key", "stripe-live-key")
    (ws / "settings.py").write_text("\n".join(secret_fakes()[n][0] for n in wanted) + "\n", encoding="utf-8")
    result, output = gate(ws, root)
    found = {r.get("pattern") for r in (result.get("secret_scan") or {}).get("findings") or []}
    check("gate: every widened pattern in a change fails as secret-in-change",
          set(wanted) <= found and "secret-in-change" in ids(result.get("failures")) and result.get("verdict") == "FAIL",
          sorted(set(wanted) - found))
    check("gate: secret_scan names the pattern file and lists the widened patterns",
          (result.get("secret_scan") or {}).get("pattern_file") == "awbp/secret-patterns.json"
          and set(wanted) <= set((result.get("secret_scan") or {}).get("patterns") or []))
    no_fragment("gate widened patterns", output, values)

    ws = workspace(root, "g1-records")
    token = secret_fakes()["high-entropy-string"][1]
    (ws / ".agentic" / "loop-report.json").write_text(json.dumps({"signing": token}), encoding="utf-8")
    (ws / "keys.json").write_text(json.dumps({"signing": token}), encoding="utf-8")
    result, _ = gate(ws, root)
    rows = (result.get("secret_scan") or {}).get("findings") or []
    check("gate: the entropy rule fires on a changed file but not on the same value in a run record",
          [(r.get("path"), r.get("pattern")) for r in rows] == [("keys.json", "high-entropy-string")], rows)

    ws = workspace(root, "g17-fixture")
    (ws / "tests" / "fixtures").mkdir()
    (ws / "tests" / "fixtures" / "users.json").write_text(
        "\n".join(line for line, _ in personal_fakes().values()) + "\n", encoding="utf-8")
    result, output = gate(ws, root)
    pdata = result.get("personal_data") or {}
    blocked = {r.get("pattern") for r in pdata.get("findings") or []}
    check("gate: block kinds in a fixture fail as personal-data-in-change",
          {"email", "pesel", "iban", "codice-fiscale"} <= blocked and "personal-data-in-change" in ids(result.get("failures"))
          and result.get("verdict") == "FAIL", pdata)
    check("gate: phone, passport and SSN in a fixture only warn (personal-data-shape)",
          {"phone", "passport", "us-ssn"} <= {r.get("pattern") for r in pdata.get("warnings") or []}
          and "personal-data-shape" in ids(result.get("warnings")), pdata.get("warnings"))
    no_fragment("gate personal data", output, values)

    ws = workspace(root, "g17-src")
    (ws / "billing.py").write_text(personal_fakes()["iban"][0] + "\n" + personal_fakes()["email"][0] + "\n",
                                   encoding="utf-8")
    result, _ = gate(ws, root)
    check("gate: personal data outside test data warns and does not fail",
          "personal-data-in-change" not in ids(result.get("failures"))
          and "personal-data-shape" in ids(result.get("warnings")), result.get("failures"))

    (ws / ".agentic" / "secret-allowlist.json").write_text(json.dumps({"entries": [
        {"path": "billing.py", "pattern": "iban", "reason": "the company's own published account"},
        {"path": "billing.py", "pattern": "email", "reason": "the company's published contact"}]}), encoding="utf-8")
    result, _ = gate(ws, root)
    check("gate: allowlisted personal data is listed for a reviewer, not warned as a shape",
          "personal-data-allowlisted" in ids(result.get("warnings"))
          and "personal-data-shape" not in ids(result.get("warnings")), result.get("warnings"))

    # Fail closed: a gate without secret_scan.py beside it (a task pack written before the pack carried it).
    copy = root / "pack-without-scan"
    copy.mkdir()
    for module in AWBP.glob("*.py"):
        if module.name != "secret_scan.py":
            shutil.copyfile(module, copy / module.name)
    shutil.copytree(AWBP / "schemas", copy / "schemas")
    ws = workspace(root, "g1-unavailable")
    result, _ = gate(ws, root, copy / "pre_submit_gate.py")
    check("gate: without secret_scan.py the scan fails closed as secret-scan-unavailable",
          "secret-scan-unavailable" in ids(result.get("failures")) and result.get("verdict") == "FAIL"
          and (result.get("secret_scan") or {}).get("status") == "unavailable", result.get("failures") or result)


# ── the PowerShell consumer ────────────────────────────────────────────────────────

def test_powershell(scan, root: Path) -> None:
    shell = shutil.which("powershell") or shutil.which("pwsh")
    stable_reads = STABLE_PS1.is_file() and "secret-patterns.json" in STABLE_PS1.read_text(encoding="utf-8")
    script = STABLE_PS1 if stable_reads else DRAFT_PS1
    if not shell or not script.is_file():
        SKIPPED.append(f"PowerShell consumer not checked: {'no PowerShell' if not shell else 'no script reads the list'}")
        return
    repo = root / "ps-repo"
    (repo / "awbp").mkdir(parents=True)
    shutil.copyfile(AWBP / "secret-patterns.json", repo / "awbp" / "secret-patterns.json")
    git(repo, "init", "-q", "-b", "main")
    fakes = secret_fakes()
    (repo / "config.py").write_text("\n".join(line for line, _ in fakes.values()) + "\n", encoding="utf-8")
    (repo / "clean.py").write_text("\n".join(line for _, line in secret_near_misses()) + "\n", encoding="utf-8")
    done = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Root", str(repo),
                           "-Allowlist", str(repo / "none.json")], capture_output=True, text=True,
                          encoding="utf-8-sig", errors="replace", timeout=300, cwd=root)
    try:
        report = json.loads(done.stdout)
    except ValueError:
        report = {}
    rows = report.get("findings") or []
    got = {(r.get("pattern"), r.get("line"), r.get("fingerprint")) for r in rows}
    python_rows = scan.find_secrets((repo / "config.py").read_text(encoding="utf-8"), "config.py")
    want = {(r["pattern"], r["line"], r["fingerprint"]) for r in python_rows}
    check(f"PowerShell ({script.relative_to(ROOT).as_posix()}): its patterns compile in .NET and it exits 1",
          done.returncode == 1 and report.get("schema_version") == 2, (done.returncode, done.stdout[-300:], done.stderr[-300:]))
    check("PowerShell: every planted fake fires, with the same pattern, line and fingerprint as Python",
          {r[0] for r in got} >= set(fakes) and want <= got, sorted(want - got)[:4])
    check("PowerShell: no near miss fires (clean.py has no finding)",
          not any(r.get("path") == "clean.py" for r in rows), [r for r in rows if r.get("path") == "clean.py"][:3])
    no_fragment("PowerShell", done.stdout + done.stderr, [v for _, v in fakes.values()])


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass
    before = repo_snapshot()
    root = Path(tempfile.mkdtemp(prefix="awbp-secret-scan-"))
    sandbox(root)
    sys.path.insert(0, str(AWBP))
    import secret_scan  # noqa: E402
    try:
        test_module(secret_scan)
        test_repo_config_and_allowlist(secret_scan, root)
        test_cli(secret_scan, root)
        test_gate(secret_scan, root)
        test_powershell(secret_scan, root)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    after = repo_snapshot()
    changed = sorted(set(before.items()) ^ set(after.items()))
    check("awbp/ is byte-identical before and after this suite", not changed, [row[0] for row in changed][:10])
    for line in SKIPPED:
        print(f"SKIP: {line}")
    for line in FAIL:
        print(f"FAIL: {line}")
    print(f"{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
