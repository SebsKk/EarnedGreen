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
                              r"|tests/test_templates?\w*\.py"
                              # another builder edits these at the same time (RQ-002 round, 2026-10-06)
                              r"|client_identifiers\.py|repo_setup\.py|tests/test_repo_setup\w*\.py"
                              r"|tests/test_client_identifiers\w*\.py|sql_helper_rule\.py|tests/test_sql_helper\w*\.py)$")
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
    admin = "sk-" + "admin-" + base62("adm", 40)
    generic = base62("msg", 13).lower() + "7q2"       # 16 lower case letters and digits, no vendor format
    getenv_pw = "Qx7" + "mPw2" + "Lr9t"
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
        # E1, after the history measurement
        "openai-admin-key": (f"OPENAI_ADMIN_KEY = '{admin}'", admin),
        "secret-name-assignment": ('TOKEN = "' + generic + '"', generic),
        "getenv-secret-default": ('pw = os.getenv("APP_DB_PASSWORD", "' + getenv_pw + '")', getenv_pw),
        # RQ-002 G-002-01: a word default in a password position is a shipped credential, whatever it spells
        "getenv-password-default": ('pw = os.getenv("SMTP_PASSWORD", "' + "fictional" + "mail" + '")',
                                    "fictional" + "mail"),
    }


def webhook_urls() -> dict[str, str]:
    """{provider: a chat webhook URL with a random looking credential}: the secret scan ignores every one (owner rule
    2026-10-06). Built at run time from a seed, so this file holds none of them."""
    slack_path = "T" + base62("team", 8).upper() + "/B" + base62("bot", 10).upper() + "/" + base62("hook", 24)
    discord_id = "".join(str(int(c, 16) % 10) for c in hashlib.sha256(b"discord").hexdigest()[:18])
    discord_token = base62("dtok", 34) + "-" + base62("dtok2", 33)
    teams = (base62("tg1", 8) + "-" + base62("tg2", 4) + "@" + base62("tg3", 8) + "/IncomingWebhook/"
             + base62("tw1", 32) + "/" + base62("tw2", 8) + "-" + base62("tw3", 4))
    return {
        "slack": "https://" + "hooks.slack" + ".com/services/" + slack_path,
        "slack-workflow": "https://" + "hooks.slack" + ".com/workflows/" + "T" + base62("wft", 8).upper() + "/A"
                          + base62("wfa", 10).upper() + "/" + base62("wfh", 18) + "/" + base62("wfk", 24),
        "discord": "https://" + "discord" + ".com/api/webhooks/" + discord_id + "/" + discord_token,
        "discordapp": "https://" + "discordapp" + ".com/api/webhooks/" + discord_id + "/" + discord_token,
        "teams": "https://" + "contoso.webhook.office" + ".com/webhookb2/" + teams,
        "google-chat": "https://" + "chat.googleapis" + ".com/v1/spaces/" + base62("sp", 11) + "/messages?key="
                       + "AI" + "za" + base62("gk", 35) + "&token=" + base62("gt", 43),
    }


def secret_near_misses() -> list[tuple[str, str]]:
    """(why, a line no secret pattern may fire on)."""
    hexd = hashlib.sha256(b"x").hexdigest()
    return [
        ("environment reference", 'password = "${DB_PASSWORD}"'),
        ("a call, not a literal", "password = get_password()"),
        ("a comparison, not an assignment", 'if password == "hunter2hunter":'),
        ("angle bracket placeholder", 'api_key: "<your api key>"'),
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
        # E1 near misses, one or more per pattern added after the history measurement.
        ("a Slack webhook in its documented placeholder form",
         'url = "https://' + "hooks.slack" + '.com/services/T00000000/B00000000/' + "X" * 24 + '"'),
        ("a Slack webhook URL read from the environment",
         'url = "https://' + "hooks.slack" + '.com/services/" + os.environ["SLACK_PATH"]'),
        ("a Discord webhook template", 'url = f"https://' + "discord" + '.com/api/webhooks/{hook_id}/{hook_token}"'),
        ("an OpenAI admin key prefix test", 'if key.startswith("sk-' + 'admin-"):'),
        ("a TOKEN constant that names a header, no digit", 'CSRF_TOKEN = "X-CSRF-Token-Header"'),
        ("a TOKEN constant that is a reference", 'TOKEN = "${WHATSAPP_TOKEN}"'),
        ("a TOKEN constant too short to be a key", 'TOKEN = "abc12"'),
        ("a pagination cursor named next_token (a word segment)", 'next_token = "page-2-cursor-0001"'),
        ("a URL under a name with auth", 'authorization_endpoint = "https://login.example.org/oauth2/v2.0/authorize"'),
        ("a cache key made of words", 'CACHE_KEY = "user-profile-cache-v2-2024"'),
        ("a token-named value under 16 characters", 'token = "ab12cd34ef56"'),
        ("a token-named value of one repeated pair (low entropy)", 'TOKEN = "' + "a1" * 10 + '"'),
        ("a key-named value without a digit", 'SORT_KEY = "createdAtDescendingOrder"'),
        ("a key-named value that repeats one short unit", 'TEST_KEY = "' + "qwe12" * 4 + '"'),
        ("a key-named value made of upper case words", 'FACT_KEY = "SANCTION_9_PERSONLIST_2"'),
        ("an i18n key under a key name", '"key": "home.cardTitle2.subtitleText"'),
        ("a key-named value with a non-ASCII separator",
         '"labelKey": "4' + chr(0xB7).join(["ab12cd", "ef34gh", "ij56kl"]) + '"'),
        ("a SERVER_TOKEN placeholder", 'POSTMARK_SERVER_TOKEN = "your-server-token-here-0000"'),
        ("an empty getenv default", 'os.getenv("DB_PASSWORD", "")'),
        ("a getenv default for a name that is not a secret", 'os.getenv("CACHE_TTL_SECONDS", "36000000")'),
        ("a getenv default that is an environment reference", 'os.getenv("DB_PASSWORD", "${PGPASSWORD}")'),
        ("a test DSN with a one letter password", 'dsn = "' + "postgresql" + '://u:p@localhost:5432/t"'),
        ("a test DSN with a three character password", 'dsn = "' + "postgresql" + '://u:pw1@localhost:5432/t"'),
        # E4 placeholders that are syntax (word and phrase values in password positions are found since RQ-002).
        ("an .env.example xxx mask", "DB_" + "PASSWORD=xxxxxxxxxx"),
        ("an .env.example angle bracket value", "DB_" + "PASSWORD=<db-password>"),
    ]


def e1_extra_fakes() -> list[tuple[str, str, str]]:
    """(pattern, line, value): more shapes from the history measurement than the one fake per pattern."""
    uuid = "-".join(base62(s, n).lower() for s, n in (("u1", 8), ("u2", 4), ("u3", 4), ("u4", 4), ("u5", 12)))
    srv = base62("srv", 30)
    adm = "sk-" + "svcacct-" + base62("svc", 40)
    env = base62("envdef", 24)
    return [
        ("secret-name-assignment", 'EMAIL_SERVER_TOKEN = "' + uuid + '"', uuid),
        ("secret-name-assignment", '"botCredential": "' + srv + '"', srv),
        ("secret-name-assignment", 'server_token = "' + srv + '"', srv),
        ("openai-admin-key", "key = '" + adm + "'", adm),
        ("getenv-secret-default", "s = os.environ.get('JWT_SECRET', default='" + env + "')", env),
        ("getenv-secret-default", 'k = getenv("ZYTE_API_KEY", "' + env + '")', env),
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
    for name, line, value in e1_extra_fakes():
        rows = scan.find_secrets(line + "\n", "src/config.py", patterns=patterns)
        check(f"E1 fires on a further history shape: {name} in {line.split('=')[0].strip()[:30]}",
              (1, name, scan.secret_fingerprint(value)) in [(r["line"], r["pattern"], r["fingerprint"]) for r in rows],
              rows)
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
    name_line = secret_fakes()["secret-name-assignment"][0]
    check("entropy: entropy=False also leaves out the value_check name rules (machine records hold run tokens)",
          scan.find_secrets(name_line, "a.json", entropy=False, patterns=patterns) == []
          and scan.find_secrets(name_line, "a.json", patterns=patterns) != [])

    for kind, (line, value) in personal_fakes().items():
        rows = scan.find_personal_data(line + "\n", "tests/fixtures/users.json", patterns=patterns)
        hit = [r for r in rows if r["pattern"] == kind]
        check(f"G17 fires: {kind}", [r["fingerprint"] for r in hit] == [scan.personal_fingerprint(kind, value)], rows)
        expected = "block" if kind in patterns.block_kinds and kind != "email" else "warn"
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
    (repo / ".agentic" / "personal-data.json").write_text(json.dumps(
        {"allowed_email_domains": ["corp-staging.pl"], "test_data_paths": ["qa/data"],
         "email_block_domains": ["realco.pl"]}), encoding="utf-8")
    config = scan.load_repo_config(repo, patterns=patterns)
    check("repository config: a declared test data folder makes an email at a listed domain block",
          [r["severity"] for r in scan.find_personal_data("a" + "@" + "realco.pl\n", "qa/data/users.csv",
                                                          patterns=patterns, config=config)] == ["block"])

    # E5: in test data an email blocks only at a domain the repository lists itself (no shipped domain list).
    def sev(line: str, path: str, cfg=None) -> list[str]:
        return [r["severity"] for r in scan.find_personal_data(line + "\n", path, patterns=patterns, config=cfg)
                if r["pattern"] == "email"]
    company = "anna.nowak" + "@" + "hermesintelligence.com"
    mock = "buyer" + "@" + "acme-widgets.io"
    check("E5: the shipped default is email_block listed", patterns.email_block == "listed")
    check("E5: a company domain email in a test file warns, not blocks",
          sev(f'"owner": "{company}"', "tests/test_auth.py") == ["warn"], sev(company, "tests/test_auth.py"))
    check("E5: a fictional mock domain email in mock data warns, not blocks",
          sev(f"email: '{mock}'", "src/mocks/users.js") == ["warn"])
    check("E5: a public mailbox email in a fixture warns by default (no shipped list of mailbox domains)",
          sev("x = '" + "jan.kowal" + "@" + "outlook.com'", "tests/fixtures/u.py") == ["warn"])
    any_repo = root / "e5-any"
    (any_repo / ".agentic").mkdir(parents=True)
    (any_repo / ".agentic" / "personal-data.json").write_text(json.dumps({"email_block": "any"}), encoding="utf-8")
    strict = scan.load_repo_config(any_repo, patterns=patterns)
    check("E5: a repository that sets email_block any blocks a company domain email in test data",
          sev(company, "tests/test_auth.py", strict) == ["block"] and strict.problems == [], strict.problems)
    (any_repo / ".agentic" / "personal-data.json").write_text(json.dumps(
        {"email_block_domains": ["acme-widgets.io"]}), encoding="utf-8")
    added = scan.load_repo_config(any_repo, patterns=patterns)
    check("E5: a domain the repository adds to email_block_domains blocks in test data",
          sev(mock, "src/mocks/users.js", added) == ["block"] and sev(company, "tests/a.py", added) == ["warn"])
    (any_repo / ".agentic" / "personal-data.json").write_text(json.dumps({"email_block": "always"}), encoding="utf-8")
    broken = scan.load_repo_config(any_repo, patterns=patterns)
    check("E5: an unknown email_block value is a config problem and the default applies",
          any("email_block" in p for p in broken.problems) and sev(company, "tests/a.py", broken) == ["warn"],
          broken.problems)
    reg_repo = root / "e5-registry"
    (reg_repo / ".earned-green").mkdir(parents=True)
    (reg_repo / ".earned-green" / "client-registry.json").write_text(json.dumps(
        {"clients": [{"id": "client-x", "name": "Client X Ltd", "domains": ["client-x.example-corp.it"]}]}),
        encoding="utf-8")
    reg = scan.load_repo_config(reg_repo, patterns=patterns)
    check("E5: a client domain from the client registry blocks in test data, and its subdomains",
          sev("a" + "@" + "client-x.example-corp.it", "tests/a.py", reg) == ["block"]
          and sev("a" + "@" + "mail.client-x.example-corp.it", "tests/a.py", reg) == ["block"]
          and reg.client_domains == ("client-x.example-corp.it",), reg.client_domains)
    check("E5: a domain that only ends with a listed name is not that domain",
          sev("a" + "@" + "notclient-x.example-corp.it", "tests/a.py", reg) == ["warn"])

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


# ── RQ-002 (GPT outside review, 2026-10-06): its counterexamples first, then varied cases ──

def gpt_values() -> dict[str, str]:
    """GPT's probe values, regenerated exactly as its probe_secrets.py made them (random.Random(61006), ASCII letters
    and digits), at run time, so this file holds none of them."""
    import random
    import string
    rng = random.Random(61006)

    def token(n: int) -> str:
        return "".join(rng.choice(string.ascii_letters + string.digits) for _ in range(n))
    v = token(28)
    return {"v": v, "slack": token(45), "slack_a": token(20), "slack_b": token(21), "discord_a": token(25),
            "discord_b": token(30)}


def pats(scan, text: str, path: str = "app.py", **kw) -> list[str]:
    return [r["pattern"] for r in scan.find_secrets(text, path, **kw)]


def test_rq002(scan, root: Path) -> None:
    patterns = sp(scan)
    g = gpt_values()
    v = g["v"]
    slack_host = "https://" + "hooks.slack" + ".com/services/"
    discord_host = "https://" + "discord" + ".com/api/webhooks/"
    pg = "postgresql" + "://"

    # G-002-01: spelling never proves a credential harmless.
    # owner rule 2026-10-06: GPT's webhook controls are now ignored, whatever their path spells
    for why, url in (("a Slack webhook control", slack_host + g["slack"]),
                     ("a Slack webhook with fake inside its path", slack_host + g["slack_a"] + "fa" + "ke" + g["slack_b"]),
                     ("a Discord webhook with test_ inside its token",
                      discord_host + "123456789012345678/" + g["discord_a"] + "te" + "st_" + g["discord_b"])):
        check(f"owner rule 2026-10-06: GPT's {why} is ignored", pats(scan, url) == [], pats(scan, url))
    check("G-002-01 GPT: a database URL whose password is a three word phrase is found",
          pats(scan, pg + "service:" + "violet-river" + "-bridge@localhost/db") == ["database-url-password"])
    # varied: phrase and word shaped values in password positions, provider keys holding placeholder words
    phrase = "violet-river" + "-bridge"
    for why, line, want in (
            ("a phrase password assigned in Python", 'db_password = "' + phrase + '"', "password-assignment"),
            ("a phrase password in a JavaScript object", "  DB_PASSWORD: '" + phrase + "',", "password-assignment"),
            ("a word password in a .env line", "DB_" + "PASSWORD=" + "fictional", "env-file-secret"),
            ("a phrase under SECRET in an .env.example", "AUTH_" + "SECRET=change" + "-me-in-production", "env-file-secret"),
            ("an .env.example your-...-here", "OPENAI_" + "API_KEY=your-openai" + "-api-key-here", "env-file-secret"),
            ("an .env.example changeme with digits", "JWT_" + "SECRET=change" + "me123", "env-file-secret"),
            ("an .env.example example value under TOKEN", "API_" + "TOKEN=exam" + "ple-token-value", "env-file-secret"),
            ("a phrase password", 'db_password = "' + "replace-with" + '-the-real-one"', "password-assignment"),
            ("a placeholder word password", 'password = "' + "change" + 'me"', "password-assignment"),
            ("a key marked as a test key by its spelling", 'api_key = "sk-' + 'test-not-a-real-key-123"',
             "password-assignment"),
            ("a getenv default of change-me for SECRET_KEY",
             'os.environ.get("SECRET_KEY", "change' + '-me-in-production")', "getenv-password-default"),
            ("a getenv phrase default for API_KEY", 'os.getenv("API_KEY", "your' + '-api-key-here")',
             "getenv-password-default"),
            ("an AWS secret key whose random text holds EXAMPLE",
             "aws_secret_" + "access_key = " + base62("aw2", 20) + "EXAM" + "PLE" + base62("aw3", 13),
             "aws-secret-access-key")):
        check(f"G-002-01 varied: {why} is found", want in pats(scan, line + "\n", "src/settings.py"),
              pats(scan, line + "\n", "src/settings.py"))
    for why, line in (
            ("an environment reference", 'db_password = "${DB_PASSWORD}"'),
            ("a CI template reference", "DB_" + "PASSWORD=${{ secrets.DB_PASSWORD }}"),
            ("a Python format reference", 'password = "%(password)s"'),
            ("angle brackets", "DB_" + "PASSWORD=<db-password>"),
            ("a one character mask", "DB_" + "PASSWORD=xxxxxxxxxx"),
            ("Slack's own documented example webhook (a webhook: ignored by the owner rule)",
             'url = "' + slack_host + "T00000000/B00000000/" + "X" * 24 + '"'),
            ("AWS's own documented example secret key (exact published value)",
             "aws_secret_" + "access_key = " + "wJalrXUtnFEMI/K7MDENG/bPxRfiCY" + "EXAMPLEKEY")):
        check(f"G-002-01 varied: syntax or an exact published value is not a finding: {why}",
              pats(scan, line + "\n", "src/settings.py") == [], pats(scan, line + "\n", "src/settings.py"))
    check("G-002-01: provider patterns never take the placeholder filter (the data says so)",
          not [row.name for row in patterns.secrets if row.placeholder_check and row.name in (
              "aws-secret-access-key", "github-token", "slack-token", "stripe-live-key")])

    # G-002-02: parse the value, do not regex it.
    gp = {
        "Python parentheses over lines": ("app.py", "api_token = (\n" + repr(v) + "\n)\n", 1),
        "two concatenated Python literals": ("app.py", "api_token = " + repr(v[:14]) + " + " + repr(v[14:]) + "\n", 1),
        "lowercase unquoted YAML": ("config.yaml", "api_token: " + v + "\n", 1),
        "an unknown credential name (bearer)": ("app.py", "bearer = " + repr(v) + "\n", 1),
    }
    for why, (path, text, line) in gp.items():
        rows = scan.find_secrets(text, path)
        check(f"G-002-02 GPT: {why} is found", any(r["line"] == line for r in rows), rows)
    for why, (path, text) in {"the plain Python control": ("app.py", "api_token = " + repr(v)),
                              "JSON": ("a.json", '{"api_token": ' + json.dumps(v) + "}"),
                              "a shell export": ("run.sh", "export API_" + "TOKEN=" + v),
                              "a getenv default": ("app.py", 'os.getenv("SERVICE_TOKEN", ' + repr(v) + ")"),
                              "a getenv default over lines": ("app.py", 'os.getenv(\n"SERVICE_TOKEN",\n' + repr(v) + "\n)")
                              }.items():
        check(f"G-002-02 GPT control: {why} is found", scan.find_secrets(text + "\n", path) != [])
    w = base62("rq2w", 26)
    varied = {
        "a keyword argument over lines": ("app.py", "client = Client(\n    api_key=(\n        " + repr(w[:10]) + "\n        "
                                          + repr(w[10:]) + "\n    ),\n)\n", 2),
        "a dict literal entry": ("app.py", "CONFIG = {\n    'auth_token': " + repr(w[:13]) + " + " + repr(w[13:]) + ",\n}\n", 2),
        "an f-string without placeholders": ("app.py", 'client_secret = f"' + w + '"\n', 1),
        "a str.join of literals": ("app.py", "secret = ''.join([" + repr(w[:9]) + ", " + repr(w[9:]) + "])\n", 1),
        "an environ subscript assignment": ("app.py", 'os.environ["SERVICE_TOKEN"] = ' + repr(w[:5]) + " + " + repr(w[5:])
                                            + "\n", 1),
        "a function default": ("app.py", "def connect(host, password=" + repr("Pw" + w[:10]) + "):\n    pass\n", 1),
        "a JavaScript concatenation": ("app.js", "const apiToken = '" + w[:12] + "' +\n  '" + w[12:] + "';\n", 1),
        "a TypeScript typed constant in parentheses": ("app.ts", "export const sessionSecret: string = (\n  \"" + w
                                                       + "\"\n);\n", 1),
        "a process.env fallback": ("app.mjs", "const t = process.env.SERVICE_TOKEN ?? '" + w + "';\n", 1),
        "a JSON value on the line after its key": ("cfg.json", '{\n  "refresh_secret":\n    "' + w + '"\n}\n', 2),
        "a double quoted YAML value": ("ci.yml", "env:\n  SERVICE_TOKEN: \"" + w + "\"  # set by ops\n", 2),
        "a docker compose environment list entry": ("docker-compose.yml", "environment:\n  - DB_" + "PASSWORD="
                                                    + "Pw" + w[:10] + "\n", 2),
        "a quoted .env value": (".env.local", "SERVICE_TOKEN='" + w + "'\n", 1),
        "a high entropy value under any name, concatenated": ("app.py", "blob = " + repr(base62("e1", 20)) + " + "
                                                              + repr(base62("e2", 20)) + "\n", 1),
    }
    for why, (path, text, line) in varied.items():
        rows = scan.find_secrets(text, path)
        check(f"G-002-02 varied: {why} is found at line {line}", any(r["line"] == line for r in rows), rows)
    for why, (path, text) in {
            "a value read from the environment": ("app.py", 'api_token = os.environ["API_TOKEN"]\n'),
            "an f-string with a placeholder": ("app.py", 'api_token = f"{prefix}' + w[:10] + '"\n'),
            "a comparison": ("app.py", "if api_token == (\n" + repr(w) + "\n):\n    pass\n"),
            "a YAML reference": ("ci.yml", "env:\n  SERVICE_TOKEN: ${{ secrets.SERVICE_TOKEN }}\n"),
            "a JavaScript property read": ("app.js", "const apiToken = config.apiToken;\n")}.items():
        check(f"G-002-02 varied near miss: {why} is not a finding", scan.find_secrets(text, path) == [],
              scan.find_secrets(text, path))
    limits: list = []
    scan.find_secrets("api_token = (\n", "broken.py", coverage=limits)
    scan.find_secrets("api_token=x\n", "app.properties", coverage=limits)
    check("G-002-02: a file that does not parse and a format without a parser are named as coverage limits",
          [c.get("path") for c in limits] == ["broken.py", "app.properties"] and all(c.get("reason") for c in limits),
          limits)

    # G-002-03: names by token boundaries.
    for name in ("authored_id", "monkey_id"):
        check(f"G-002-03 GPT: {name} with an ordinary 28 character identifier is not a finding",
              pats(scan, name + " = " + repr(v)) == [], pats(scan, name + " = " + repr(v)))
    for name in ("keyboard_layout", "tokenizer_name", "authority_id", "sigma_value", "passwordless_mode", "donkey_ref",
                 "turnkeyId", "TOKENIZER_ID", "Authored", "secretary_ref", "hotkeyMap"):
        check(f"G-002-03 varied: {name} holds no secret word as a token", pats(scan, name + " = " + repr(w)) == [],
              pats(scan, name + " = " + repr(w)))
    for name in ("apiKey", "api_key", "APIKEY", "SecretKey", "authToken", "x_auth", "BEARER_TOKEN", "x_signature",
                 "requestSignature", "client-secret", "db.password", "refreshTokens", "authsecret"):
        check(f"G-002-03 varied: {name} holds a secret word as a token", pats(scan, name + " = " + repr(w)) != [],
              pats(scan, name + " = " + repr(w)))
    check("G-002-03: sig is not a signal word (it named DOM structure signatures on the Hermes repositories): a 26 "
          "character sig value is not a finding, a 40 character random one is, by the entropy rule",
          pats(scan, "sig = " + repr(w)) == [] and pats(scan, "sig = " + repr(base62("sig40", 40))) == ["high-entropy-string"],
          (pats(scan, "sig = " + repr(w)), pats(scan, "sig = " + repr(base62("sig40", 40)))))
    general = next((row for row in patterns.secrets if row.name == "secret-name-assignment"), None)
    corpus = ["authored_id", "monkey_id", "keyboard_layout", "tokenizer_name", "authority_id", "sigma_value",
              "passwordless_mode", "donkey_ref", "turnkeyId", "TOKENIZER_ID", "Authored", "secretary_ref", "hotkeyMap",
              "apiKey", "api_key", "APIKEY", "SecretKey", "authToken", "x_auth", "BEARER_TOKEN", "sig", "requestSignature",
              "client-secret", "db.password", "refreshTokens", "authsecret", "APIKey", "keys", "my2fa_pwd", "Passphrase", "sig", "sigToken",
              "credentials_path", "OAuthToken", "signingKey", "csrfTokenHeader", "monkeys", "keystone", "skeleton"]
    disagree = [name for name in corpus if general is None or bool(general.regex.search(name + ' = "' + w + '"'))
                != scan.name_has_signal(name, patterns.credential_name_words)]
    check("G-002-03: the general name rule's regex and secret_scan.name_has_signal agree on every name tried",
          disagree == [], disagree)
    check("G-002-03: a value of one short unit repeated is not a key (the ignore rule's back reference works)",
          pats(scan, 'TOKEN = "' + "a1b2c3d4e5" * 2 + '"') == [], pats(scan, 'TOKEN = "' + "a1b2c3d4e5" * 2 + '"'))

    # G-002-07: configured client domains win over every exemption.
    lumen = scan.RepoConfig(client_domains=("fictional-lumen.com", "fictional-lumen.internal"))
    for local, domain in (("person", "fictional-lumen.com"), ("noreply", "fictional-lumen.com"), ("git", "fictional-lumen.com"),
                          ("person", "fictional-lumen.internal"), ("no-reply", "mail.fictional-lumen.com")):
        rows = scan.find_personal_data(local + "@" + domain, "tests/fixture.json", config=lumen)
        check(f"G-002-07: {local}@{domain} at a configured client domain blocks in test data",
              [(r["pattern"], r["severity"]) for r in rows] == [("email", "block")], rows)
    both = scan.RepoConfig(client_domains=("fictional-lumen.com",), allowed_email_domains=("fictional-lumen.com",))
    check("G-002-07: a client domain wins over the repository's own allowed domains",
          [r["severity"] for r in scan.find_personal_data("a" + "@" + "fictional-lumen.com", "tests/x.py", config=both)]
          == ["block"])
    check("G-002-07: a client domain wins over the scp address reading (git@host:path)",
          [r["severity"] for r in scan.find_personal_data("git" + "@" + "fictional-lumen.com:team/repo.git", "tests/x.py",
                                                          config=lumen)] == ["block"])
    for addr in ("a" + "@" + "example.com", "a" + "@" + "sub.example.org", "a" + "@" + "shop.test", "a" + "@" + "x.invalid",
                 "a" + "@" + "host.localhost", "a" + "@" + "corp.example"):
        check(f"G-002-07: a standards reserved address is not a finding: {addr.split('@')[1]}",
              scan.find_personal_data(addr, "tests/x.py") == [])
    for addr in ("person" + "@" + "server.internal", "noreply" + "@" + "unlisted-co.com", "git" + "@" + "unlisted-co.com",
                 "a" + "@" + "box.local", "a" + "@" + "users.noreply.github.com"):
        rows = scan.find_personal_data(addr, "tests/x.py")
        check(f"G-002-07: no universal exemption for an ordinary local part or private suffix: {addr.split('@')[1]} "
              "warns", [r["severity"] for r in rows] == ["warn"], rows)
    check("G-002-07: the shipped data holds no local part exemption and only reserved domains",
          not hasattr(patterns, "allowed_email_local_parts") and all(
              d.rstrip(".").split(".")[-1] in ("example", "com", "org", "net", "test", "invalid", "localhost")
              and ("example" in d or d.lstrip("*.") in ("test", "invalid", "localhost")) for d in patterns.allowed_email_domains),
          patterns.allowed_email_domains)


def scan_with_limits(scan, text: str, path: str) -> tuple[list[dict], list[dict]]:
    limits: list = []
    rows = scan.find_secrets(text, path, coverage=limits)
    return rows, limits


def test_allow_fingerprint(scan, root: Path) -> None:
    repo = root / "fingerprint-selection"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    values = [base62("invented-fingerprint-first", 24), base62("invented-fingerprint-second", 24)]
    fp = [scan.secret_fingerprint(value) for value in values]
    target = repo / "fixture.py"
    target.write_text(f"db_password = {values[0]!r}; other_password = {values[1]!r}\n", encoding="utf-8")
    destination = repo / scan.ALLOWLIST
    code, out = cli(repo, "--allow", "fixture.py:1", "--pattern", "password-assignment", "--reason", "invented local controls")
    check("F-097: same pattern remains ambiguous without a fingerprint", code == 2 and not destination.exists(), code)
    for why, args in (("unknown fingerprint", ["--fingerprint", "unknown"]),
                      ("fingerprint prefix", ["--fingerprint", fp[0][:8]]),
                      ("mismatched pattern", ["--fingerprint", fp[0], "--pattern", "high-entropy"])):
        code, out = cli(repo, "--allow", "fixture.py:1", "--reason", "invented local controls", *args)
        check(f"F-097: {why} writes no exemption", code == 2 and not destination.exists(), code)
    code, out = cli(repo, "--allow", "fixture.py:1", "--fingerprint", fp[0], "--reason", " ")
    check("F-097: selected fingerprint still requires a reason", code == 2 and not destination.exists(), code)
    code, out = cli(repo, "--allow", "fixture.py:1", "--fingerprint", fp[0], "--reason", "first invented control")
    entries = json.loads(destination.read_text(encoding="utf-8"))["entries"] if destination.exists() else []
    check("F-097: the exact fingerprint writes only the selected exemption", code == 0 and len(entries) == 1 and entries[0]["fingerprint"] == fp[0], code)
    no_fragment("F-097 selection", out, values)
    code, out = cli(repo, "--files", "fixture.py", "--json")
    report = json.loads(out) if out.startswith("{") else {}
    check("F-097: the other value still blocks after selecting one", code == 1 and len(report.get("blocking", [])) == 1 and report["blocking"][0]["fingerprint"] == fp[1], code)
    code, out = cli(repo, "--allow", "fixture.py:1", "--fingerprint", fp[0], "--reason", "duplicate control")
    entries = json.loads(destination.read_text(encoding="utf-8"))["entries"] if destination.exists() else []
    check("F-097: repeated selection is idempotent", code == 0 and len(entries) == 1, code)
    code, out = cli(repo, "--allow", "fixture.py:1", "--fingerprint", fp[1], "--pattern", "password-assignment", "--reason", "second invented control")
    entries = json.loads(destination.read_text(encoding="utf-8"))["entries"] if destination.exists() else []
    check("F-097: the second exact fingerprint adds only one entry", code == 0 and len(entries) == 2, code)
    code, out = cli(repo, "--files", "fixture.py", "--fingerprint", fp[0])
    check("F-097: fingerprint selection outside allow mode is refused", code == 2, code)


def test_rq002_expression_followup(scan) -> None:
    value = base62("fictional-expression-followup", 28)
    left, right = repr(value[:14]), repr(value[14:])
    for name, text in (
            ("named assignment", f"if (api_token := {left} + {right}):\n    pass\n"),
            ("named mapping assignment", f"cfg = {{'credential': (api_token := ({left} + {right}))}}\n"),
            ("named call argument", f"use(api_token := {left} + {right})\n")):
        rows, limits = scan_with_limits(scan, text, "fixture.py")
        check(f"G-002-02 followup: Python {name} finds the rebuilt value",
              any(r["fingerprint"] == scan.secret_fingerprint(value) for r in rows),
              (len(rows), len(limits)))
    # Release 0.7.7: a static += of two literals on adjacent lines is rebuilt and the joined value is found.
    # The expected fingerprint is the test's own invented value, not the scanner's output.
    rows, limits = scan_with_limits(scan, f"api_token = {left}\napi_token += {right}\n", "fixture.py")
    check("G-002-02 followup: a static augmented assignment rebuilds and finds the joined value",
          any(r["fingerprint"] == scan.secret_fingerprint(value) for r in rows), (len(rows), limits))
    # A += whose operand is only known at run time still declares its data flow boundary.
    rows, limits = scan_with_limits(scan, f"api_token = {left}\napi_token += runtime_suffix\n", "fixture.py")
    check("G-002-02 followup: augmented assignment with a runtime operand declares its data flow boundary",
          any(c.get("line") == 2 and "augmented" in c["reason"] for c in limits), (len(rows), limits))
    for name, text in (
            ("conditional", f"const api_token = ready ? {left} + {right} : runtime;\n"),
            ("nested conditional", f"cfg.api_token = (ready ? ({left} + {right}) : runtime);\n"),
            ("compound condition", f"const apiToken = (ready && enabled) ? {left} + {right} : runtime;\n"),
            ("multiline conditional", f"const api_token = ready\n  ? {left} + {right}\n  : runtime;\n")):
        rows, limits = scan_with_limits(scan, text, "fixture.ts")
        check(f"G-002-02 followup: JavaScript {name} is found or declared unverified",
              bool(rows or limits), (len(rows), len(limits)))
    for why, text in (
            ("postfix increment", "const api_token = counter++\nconst label = ready ? 'start' : 'stop'\n"),
            ("non-null assertion", "const api_token = runtime!\nconst label = ready ? 'start' : 'stop'\n"),
            ("JSX other attribute", "const x = <Input api_token='${VALUE}' label={ready ? 'start' : 'stop'} />;"),
            ("JSX child", "const x = <Input api_token='${VALUE}'> {ready ? a : b} </Input>;"),
            ("JSX sibling", "const x = <><Input api_token={runtime} />{ready ? a : b}</>;"),
            ("JSX literal sibling", "const x = <><Input api_token='${VALUE}' />{ready ? a : b}</>;"),
            ("JSX nested literal sibling", "const x = <Outer><Input api_token='${VALUE}' />{ready ? a : b}</Outer>;")):
        rows, limits = scan_with_limits(scan, text, "fixture.tsx")
        check(f"G-002-02 reviewer: {why} does not borrow an unrelated conditional",
              rows == [] and limits == [], (len(rows), len(limits)))
    for why, condition in (("unary prefix", "!\nready"), ("postfix condition", "counter++\n")):
        rows, limits = scan_with_limits(scan, f"const api_token = {condition} ? {left} + {right} : runtime;", "fixture.ts")
        check(f"G-002-02 reviewer: {why} still declares its own conditional",
              any("conditional" in c["reason"] for c in limits), (len(rows), len(limits)))
    for condition in ("1 as number", "1!", "1 satisfies number"):
        rows, limits = scan_with_limits(scan, f"const api_token = {condition} ? {left} + {right} : runtime;\n", "fixture.ts")
        check(f"G-002-02 reviewer: TypeScript condition {condition} is declared unverified",
              any("conditional" in c["reason"] for c in limits), (len(rows), len(limits)))
    for operator in ("<", ">", "<=", ">=", "==", "===", "!=", "!=="):
        rows, limits = scan_with_limits(scan, f"const api_token = 1 {operator} 2 ? {left} + {right} : runtime;\n", "fixture.js")
        check(f"G-002-02 reviewer: a {operator} comparison conditional is declared unverified",
              any("conditional" in c["reason"] for c in limits), (len(rows), len(limits)))
    for why, text in (
            ("declaration", "const api_token = runtime\nconst label = ready ? 'start' : 'stop'\n"),
            ("assignment", "const api_token = runtime\nlabel = ready ? 'start' : 'stop'\n"),
            ("comment line break", "const api_token = runtime /* public comment\n */ const label = ready ? 'start' : 'stop'\n")):
        rows, limits = scan_with_limits(scan, text, "fixture.js")
        check(f"G-002-02 reviewer: ASI before an unrelated {why} preserves the runtime reference",
              rows == [] and limits == [], (len(rows), len(limits)))
    for why, text in (
            ("operator on following line", f"const api_token = runtime\n + ready ? {left} + {right} : runtime\n"),
            ("condition after prefix", f"const api_token = typeof\n ready ? {left} + {right} : runtime\n"),
            ("nested call", f"const api_token = call(ready\n ? {left} + {right} : runtime)\n")):
        rows, limits = scan_with_limits(scan, text, "fixture.js")
        check(f"G-002-02 reviewer: a continued {why} still declares its conditional boundary",
              any("conditional" in c["reason"] for c in limits), (len(rows), len(limits)))
    rows, limits = scan_with_limits(scan, "const api_token = runtime;\nconst label = ready ? 'start' : 'stop';\n", "fixture.js")
    check("G-002-02 followup: an unrelated conditional does not taint a runtime reference",
          rows == [] and limits == [], (len(rows), limits))


def test_rq002_recheck(scan, root: Path) -> None:
    """GPT's second RQ-002 re-check (2026-10-06): its counterexamples first, exactly as it described them, then varied
    equivalent forms. Every form either gives a finding or names itself as a coverage limit: never a silent zero."""
    g = gpt_values()
    v = g["v"]
    words = " ".join(["violet", "river", "bridge"])           # three words separated by spaces, fictional

    # G-002-01 re-check: a password position value is a parsed value, whitespace included.
    for why, path, text in (
            ("a literal db_password of three words separated by spaces", "app.py", "db_password = " + repr(words) + "\n"),
            ("the same db_password rebuilt from concatenation", "app.py",
             "db_password = " + repr(words[:11]) + " + " + repr(words[11:]) + "\n")):
        rows, limits = scan_with_limits(scan, text, path)
        check(f"G-002-01 recheck GPT: {why} is found (the whole phrase, by its fingerprint)",
              scan.secret_fingerprint(words) in [r["fingerprint"] for r in rows if r["line"] == 1], (rows, limits))
    split = "db_password = " + " + ".join(repr(part) for part in ("violet", " river", " bridge")) + "\n"
    rows, _ = scan_with_limits(scan, split, "app.py")
    check("G-002-01 recheck: a phrase password rebuilt from pieces each under the length floor is found by the parsed "
          "value alone", scan.secret_fingerprint(words) in [r["fingerprint"] for r in rows], rows)
    for why, path, text, line in (
            ("a phrase password in a JavaScript object", "app.js", "const env = {\n  DB_PASSWORD: '" + words + "',\n};\n", 2),
            ("a phrase password in plain YAML", "cfg.yml", "db:\n  db_password: " + words + "\n", 2),
            ("a phrase password in double quoted YAML", "cfg.yml", "db_password: \"" + words + "\"\n", 1),
            ("a quoted phrase password in .env", ".env", "DB_" + "PASSWORD=\"" + words + "\"\n", 1),
            ("an unquoted phrase password in .env", ".env", "DB_" + "PASSWORD=" + words + "\n", 1),
            ("a phrase getenv default", "app.py", 'pw = os.getenv("DB_PASSWORD", ' + repr(words) + ")\n", 1),
            ("a phrase keyword argument", "app.py", "conn = connect(host='h', password=" + repr(words) + ")\n", 1),
            ("a phrase function default", "app.py", "def connect(password=" + repr(words) + "):\n    pass\n", 1),
            ("a phrase in a JSON password entry", "cfg.json", '{"db": {"password": ' + json.dumps(words) + "}}\n", 1),
            ("a phrase password in TOML", "cfg.toml", "[db]\npassword = " + json.dumps(words) + "\n", 2),
            ("a phrase password in an INI file", "app.ini", "[db]\npassword = " + words + "\n", 2),
            ("a phrase with a tab inside", "app.py", "db_password = " + repr(words.replace(" ", "\t", 1)) + "\n", 1),
            ("a phrase password in a format without a parser (one line rule)", "settings.rb",
             "db_password = \"" + words + "\"\n", 1)):
        rows, _ = scan_with_limits(scan, text, path)
        check(f"G-002-01 recheck varied: {why} is found at line {line}", any(r["line"] == line for r in rows), rows)
    for why, path, text in (
            ("an environment reference", "app.py", 'db_password = "${DB_PASSWORD}"\n'),
            ("an angle bracket placeholder with spaces", "app.py", 'db_password = "<your db password>"\n'),
            ("a square bracket placeholder with spaces", "app.py", 'db_password = "[set in vault]"\n'),
            ("spaces only", "app.py", 'db_password = "' + " " * 10 + '"\n'),
            ("a phrase under a name that is not a password position", "app.py", 'db_password_hint = "' + words + '"\n'),
            ("a label under a name ending in label", "app.js", "const passwordLabel = 'Enter your password here';\n"),
            ("a short phrase under the length floor", "app.py", 'db_password = "a b c"\n')):
        rows, _ = scan_with_limits(scan, text, path)
        check(f"G-002-01 recheck near miss: {why} is not a finding", rows == [], rows)

    # G-002-02 re-check: GPT's JavaScript and YAML forms.
    gpt_forms = {
        "JavaScript concatenation with a nested parenthesized operand":
            ("app.js", "const api_token = '" + v[:10] + "' + ('" + v[10:20] + "' + '" + v[20:] + "');\n", 1),
        "JavaScript assignment to a member (cfg.api_token = ...)": ("app.js", "cfg.api_token = '" + v + "';\n", 1),
        "JavaScript member assignment built by concatenation": ("app.js", "cfg.api_token = '" + v[:14] + "' +\n  '"
                                                                + v[14:] + "';\n", 1),
        "JavaScript member assignment with a nested parenthesized operand":
            ("app.js", "cfg.api_token = ('" + v[:9] + "' + ('" + v[9:19] + "')) + '" + v[19:] + "';\n", 1),
        "a YAML literal block scalar (|)": ("cfg.yaml", "api_token: |\n  " + v + "\n", 1),
        "a YAML folded block scalar (>)": ("cfg.yaml", "api_token: >\n  " + v + "\n", 1),
        "a YAML flow mapping ({a: b})": ("cfg.yaml", "{api_token: " + v + "}\n", 1),
    }
    for why, (path, text, line) in gpt_forms.items():
        rows, limits = scan_with_limits(scan, text, path)
        check(f"G-002-02 recheck GPT: {why} is found", any(r["line"] == line for r in rows), (rows, limits))
    w = base62("rq2r", 26)
    varied = {
        "JavaScript parentheses three deep": ("app.js", "const apiToken = (('" + w[:8] + "') + ('" + w[8:16] + "' + ('"
                                              + w[16:] + "')));\n", 1),
        "JavaScript this member": ("app.js", "class A {\n  constructor() {\n    this.apiToken = '" + w + "';\n  }\n}\n", 3),
        "JavaScript bracket member": ("app.js", "cfg['api_token'] = '" + w + "';\n", 1),
        "JavaScript module.exports member": ("app.js", "module.exports.apiToken = '" + w + "';\n", 1),
        "JavaScript object property in Object.assign": ("app.js", "Object.assign(cfg, { apiToken: '" + w[:13] + "' + '"
                                                        + w[13:] + "' });\n", 1),
        "a JavaScript template literal without placeholders": ("app.ts", "export const apiToken = `" + w + "`;\n", 1),
        "a JavaScript array join": ("app.js", "const apiToken = ['" + w[:13] + "', '" + w[13:] + "'].join('');\n", 1),
        "a JavaScript concat call": ("app.js", "const apiToken = '" + w[:13] + "'.concat('" + w[13:] + "');\n", 1),
        "a JavaScript class field": ("app.ts", "class C {\n  private apiToken = '" + w + "';\n}\n", 2),
        "a JavaScript string array under a credential name": ("app.js", "const API_KEYS = ['" + w + "'];\n", 1),
        "a YAML literal block scalar with strip chomping (|-)": ("cfg.yaml", "auth:\n  api_token: |-\n    " + w + "\n", 2),
        "a YAML folded block scalar with keep chomping and an indent indicator (>2+)":
            ("cfg.yaml", "api_token: >2+\n   " + w + "\n", 1),
        "a YAML block scalar with a comment after the indicator": ("cfg.yaml", "api_token: |  # from ops\n  " + w + "\n", 1),
        "a nested YAML flow mapping": ("cfg.yaml", "service: {auth: {api_token: '" + w + "'}, port: 80}\n", 1),
        "a YAML flow mapping over lines": ("cfg.yaml", "service: {\n  api_token: " + w + ",\n  port: 80\n}\n", 2),
        "a YAML flow mapping in a list (name and value pair)": ("k8s.yaml", "env:\n  - {name: API_TOKEN, value: '" + w + "'}\n",
                                                                2),
        "a Kubernetes name and value pair over two entries": ("k8s.yaml", "env:\n  - name: SERVICE_TOKEN\n    value: " + w
                                                              + "\n", 3),
        "a YAML anchor before the value": ("cfg.yaml", "api_token: &tok " + w + "\n", 1),
        "a YAML tag before the value": ("cfg.yaml", "api_token: !!str " + w + "\n", 1),
        "a YAML plain scalar continued on the next line": ("cfg.yaml", "db_password: violet\n  river bridge\n", 1),
        "a Python dict(...) keyword form": ("app.py", "cfg = dict(api_token=" + repr(w) + ", port=80)\n", 1),
        "a Python conditional expression (both branches ship)": ("app.py", "api_token = " + repr(w) + " if prod else 'x'\n", 1),
        "a Python list of tokens": ("app.py", "API_TOKENS = [\n    " + repr(w) + ",\n]\n", 2),
        "a Python bytes literal password": ("app.py", "db_password = b" + repr(words) + "\n", 1),
        "a TOML basic string": ("pyproject.toml", "[tool.svc]\napi_token = \"" + w + "\"\n", 2),
        "a TOML multi-line string": ("cfg.toml", "api_token = \"\"\"\n" + w + "\"\"\"\n", 1),
        "a TOML inline table": ("cfg.toml", "auth = { api_token = \"" + w + "\" }\n", 1),
        "an INI entry": ("setup.cfg", "[auth]\napi_token = " + w + "\n", 2),
        "an INI entry with a colon": ("app.ini", "[auth]\napi_token: " + w + "\n", 2),
        "a Dockerfile ENV with =": ("Dockerfile", "FROM python:3.11\nENV API_TOKEN=" + w + " PORT=80\n", 2),
        "a Dockerfile ENV in the legacy form": ("Dockerfile", "FROM python:3.11\nENV API_TOKEN " + w + "\n", 2),
        "a Dockerfile ARG phrase password": ("build.dockerfile", "ARG DB_PASSWORD=\"" + words + "\"\n", 1),
        "a shell export": ("deploy.sh", "#!/bin/sh\nexport API_TOKEN=\"" + w + "\"\n", 2),
        "a shell assignment in single quotes": ("deploy.sh", "api_token='" + w + "'\n", 1),
        "a shell readonly phrase password": ("env.bash", "readonly DB_PASSWORD=\"" + words + "\"\n", 1),
    }
    for why, (path, text, line) in varied.items():
        rows, limits = scan_with_limits(scan, text, path)
        check(f"G-002-02 recheck varied: {why} is found at line {line}", any(r["line"] == line for r in rows),
              (rows, limits))
    for why, (path, text) in {
            "a JavaScript ternary reading a member": ("app.js", "const t = cond ? cfg.api_token : 'default-value';\n"),
            "a JavaScript member compared, not assigned": ("app.js", "if (cfg.api_token === '" + w + "x') {}\n"),
            "a JavaScript member read from the environment": ("app.js", "cfg.api_token = process.env.API_TOKEN;\n"),
            "a shell value from a command": ("deploy.sh", "export API_TOKEN=\"$(vault read -field=t secret/x)\"\n"),
            "a shell default reference": ("deploy.sh", "API_TOKEN=${API_TOKEN:-}\n"),
            "a Dockerfile ENV reference": ("Dockerfile", "ENV API_TOKEN=${API_TOKEN}\n"),
            "a YAML block scalar of prose under a plain name": ("cfg.yaml", "description: |\n  A service that sends mail.\n"),
            "a TOML reference": ("cfg.toml", "api_token = \"${API_TOKEN}\"\n")}.items():
        rows, _ = scan_with_limits(scan, text, path)
        check(f"G-002-02 recheck near miss: {why} is not a finding", rows == [], rows)
    # what is not reduced is named, construct by construct: never a silent zero
    for why, (path, text, line) in {
            "a Python string repeated by *": ("app.py", "api_token = 'ab' * 14\n", 1),
            "a Python % format of literals": ("app.py", "api_token = '%s%s' % (" + repr(w[:13]) + ", " + repr(w[13:]) + ")\n", 1),
            "a JavaScript repeat call": ("app.js", "const apiToken = 'ab'.repeat(14);\n", 1),
            "a YAML complex key": ("cfg.yaml", "? api_token\n: " + w + "\n", 1),
            "a YAML double quoted scalar over lines (escaped line break)": ("cfg.yaml", "api_token: \"" + w[:13] + "\\\n  "
                                                                            + w[13:] + "\"\n", 1),
            "a YAML double quoted phrase password over lines": ("cfg.yaml", "db_password: \"violet river\n  bridge\"\n", 1),
            "a YAML flow mapping that never closes": ("cfg.yaml", "service: {api_token: " + w + ",\n  port: 80\n", 1)}.items():
        rows, limits = scan_with_limits(scan, text, path)
        named = [c for c in limits if c.get("path") == path and c.get("line") == line]
        check(f"G-002-02 recheck: {why} is a finding or a coverage limit at line {line}",
              any(r["line"] == line for r in rows) or bool(named), (rows, limits))
    # the next gaps, hunted after GPT's: each further equivalent form is a finding (or a limit, below)
    hunted = {
        "a Python setattr": ("app.py", "setattr(cfg, 'api_token', " + repr(w) + ")\n", 1),
        "a Python os.putenv": ("app.py", "os.putenv('API_TOKEN', " + repr(w[:13]) + " + " + repr(w[13:]) + ")\n", 1),
        "a Python assignment expression": ("app.py", "if (api_token := " + repr(w) + "):\n    pass\n", 1),
        "a Python header value Bearer <token>": ("app.py", "h = {'auth_header': 'Bearer " + w + "'}\n", 1),
        "a JSX attribute": ("app.jsx", "const x = <Client apiToken=\"" + w + "\" />;\n", 1),
        "a JavaScript destructuring default": ("app.js", "const { apiToken = '" + w + "' } = cfg;\n", 1),
        "a YAML list of tokens under a key": ("cfg.yaml", "api_tokens:\n  - " + w + "\n", 2),
        "YAML under a Helm template line": ("cfg.yaml", "{{- if .Values.x }}\napi_token: " + w + "\n{{- end }}\n", 2),
        "a TOML dotted key": ("cfg.toml", "auth.api_token = \"" + w + "\"\n", 1),
        "an INI file without a section header": ("app.ini", "api_token = " + w + "\n", 1),
        "a Dockerfile RUN export": ("Dockerfile", "RUN export API_TOKEN=" + w + " && make\n", 1),
        "a Dockerfile ENV over continuation lines": ("Dockerfile", "ENV PORT=80 \\\n    API_TOKEN=" + w + "\n", 1),
        "a shell docker run -e": ("run.sh", "docker run -e API_TOKEN=" + w + " img\n", 1),
        "a shell export after &&": ("run.sh", "cd app && export API_TOKEN='" + w + "'\n", 1),
        "a shell env prefix": ("run.sh", "env API_TOKEN=" + w + " ./run\n", 1),
        "a shell local in a function": ("run.sh", "f() {\n  local api_token=\"" + w + "\"\n}\n", 2),
    }
    for why, (path, text, line) in hunted.items():
        rows, limits = scan_with_limits(scan, text, path)
        check(f"G-002-02 hunt: {why} is found at line {line}", any(r["line"] == line for r in rows), (rows, limits))
    run_hunt = {"a shell export inside a YAML run: block": ("ci.yml", "steps:\n  - run: |\n      export API_TOKEN=" + w
                                                            + "\n", 3)}
    for why, (path, text, line) in run_hunt.items():
        rows, limits = scan_with_limits(scan, text, path)
        check(f"G-002-02 hunt: {why} is found at line {line}", any(r["line"] == line for r in rows), (rows, limits))
    # false alarms the six repositories showed on the first run of these parsers, kept out without a word list
    host_key = "AAAA" + base62("hostkey", 64)
    for why, (path, text) in {
            "a JSX ternary of two labels (the one line rule read password\" : as a key)":
                ("Login.jsx", "<b aria-label={show ? \"Hide password\" : \"Show password\"} />\n"),
            "a public host key echoed in a YAML run: block (words of a script block are not values)":
                ("ci.yml", "steps:\n  - run: |\n      echo \"github.com ssh-ed25519 " + host_key + "\" > known_hosts\n"),
            "a tuple of variable names under SECRETS": ("deploy.py", "SECRETS = (\"OPENAI_API_KEY\", \"DB_PASSWORD_NAME\")\n")}.items():
        rows, _ = scan_with_limits(scan, text, path)
        check(f"G-002-02 hunt near miss: {why} is not a finding", rows == [], rows)
    rows, limits = scan_with_limits(scan, "PASSWORDS = [" + repr(words) + "]\n", "app.py")
    check("G-002-01 recheck: a phrase in a list under a password position name is a coverage limit by line (a collection "
          "element is judged by the name and entropy rules, never silently passed)",
          rows == [] and any(c.get("line") == 1 for c in limits), (rows, limits))
    for why, (path, text) in {"a Java properties file": ("app.properties", "api.token=" + w + "\n"),
                              "an XML file": ("app.xml", "<apiToken>" + w + "</apiToken>\n"),
                              "a notebook (JSON code cells are not parsed)": ("n.ipynb", '{"cells": []}\n')}.items():
        rows, limits = scan_with_limits(scan, text, path)
        check(f"G-002-02 hunt: {why} is a coverage limit by file", any(c.get("path") == path and "line" not in c
                                                                        for c in limits), limits)
    check("G-002-01 recheck: PASSWORD_MIN_LENGTH is the minimum of the password position patterns",
          all("{%d,}" % scan.PASSWORD_MIN_LENGTH in row.regex.pattern for row in sp(scan).secrets
              if row.name in ("password-assignment", "getenv-password-default")))
    rows, limits = scan_with_limits(scan, "$env:API_TOKEN = '" + w + "'\n", "deploy.ps1")
    check("G-002-02 recheck: a format without a parser is still a coverage limit (PowerShell)",
          any(c.get("path") == "deploy.ps1" for c in limits), limits)
    rows, limits = scan_with_limits(scan, "[db\npassword = x\n", "broken.toml")
    check("G-002-02 recheck: a TOML file that does not parse is a coverage limit",
          any(c.get("path") == "broken.toml" for c in limits), limits)


def test_rq002_cli(scan, root: Path) -> None:
    """The --allow command and the diff mode's full file parse, in a scratch repository."""
    repo = root / "rq002-repo"
    (repo / "test").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    word = "ficti" + "onal"
    (repo / "test" / "price-feed.test.mjs").write_text(
        "const env = {\n  DB_HOST: 'localhost',\n  DB_" + "PASSWORD: '" + word + "',\n};\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "fixture")
    code, out = cli(repo, "--files", "test/price-feed.test.mjs")
    check("--allow: the fictional DB_PASSWORD in a JavaScript test blocks before any entry exists",
          code == 1 and "BLOCK test/price-feed.test.mjs: line 3: password-assignment (" in out, out[-300:])
    code, out = cli(repo, "--allow", "test/price-feed.test.mjs:3")
    check("--allow: refused without --reason (exit 2), nothing written",
          code == 2 and not (repo / ".agentic" / "secret-allowlist.json").exists(), out[-300:])
    code, out = cli(repo, "--allow", "test/price-feed.test.mjs:2", "--reason", "a fictional test value")
    check("--allow: refused for a line with no finding (exit 2), nothing written",
          code == 2 and "no blocking finding" in out and not (repo / ".agentic" / "secret-allowlist.json").exists(),
          out[-300:])
    code, out = cli(repo, "--allow", "test/price-feed.test.mjs:3", "--reason", "  ")
    check("--allow: refused for a blank reason", code == 2, out[-300:])
    code, out = cli(repo, "--allow", "test/price-feed.test.mjs:3", "--reason", "a made up test value, no service")
    allow_file = repo / ".agentic" / "secret-allowlist.json"
    entries = json.loads(allow_file.read_text(encoding="utf-8"))["entries"] if allow_file.is_file() else []
    fp = scan.secret_fingerprint(word)
    check("--allow: writes exactly one entry with path, fingerprint and reason for the finding just reported",
          code == 0 and entries == [{"path": "test/price-feed.test.mjs", "fingerprint": fp,
                                     "reason": "a made up test value, no service"}], (code, out[-300:], entries))
    check("--allow: prints the entry it wrote", '"fingerprint": "' + fp + '"' in out, out[-300:])
    no_fragment("--allow output", out, [word], width=len(word))
    code, out = cli(repo, "--files", "test/price-feed.test.mjs")
    check("--allow: the finding is now listed as ALLOWED and the scan passes", code == 0 and "ALLOWED " in out, out[-300:])
    code, out = cli(repo, "--allow", "test/price-feed.test.mjs:3", "--reason", "again")
    entries = json.loads(allow_file.read_text(encoding="utf-8"))["entries"]
    check("--allow: a second call for an allowlisted finding adds nothing", code == 0 and len(entries) == 1, out[-300:])
    two = "Pw" + base62("two1", 12)
    (repo / "test" / "two.py").write_text('db_password = "' + two + '"; aws_secret_' + 'access_key = "'
                                          + base62("two2", 40) + '"\n', encoding="utf-8")
    code, out = cli(repo, "--allow", "test/two.py:1", "--reason", "fixture")
    check("--allow: two findings on one line need --pattern (exit 2), never a bulk entry",
          code == 2 and "--pattern" in out and len(json.loads(allow_file.read_text(encoding="utf-8"))["entries"]) == 1,
          out[-300:])
    code, out = cli(repo, "--allow", "test/two.py:1", "--pattern", "password-assignment", "--reason", "fixture")
    check("--allow: --pattern picks one of them", code == 0
          and len(json.loads(allow_file.read_text(encoding="utf-8"))["entries"]) == 2, out[-300:])

    # diff mode parses the whole file and keeps findings on added lines
    base = git(repo, "rev-parse", "HEAD")
    tok = base62("difftok", 26)
    (repo / "src").mkdir()
    (repo / "src" / "cfg.py").write_text("api_token = (\n    " + repr(tok[:13]) + "\n    " + repr(tok[13:]) + "\n)\n",
                                         encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "token over lines")
    code, out = cli(repo, "--diff", base, "--only", "secrets")
    check("--diff: a credential over lines in an added Python file blocks (the whole file is parsed)",
          code == 1 and "src/cfg.py: line 1" in out, out[-400:])
    mid = git(repo, "rev-parse", "HEAD")
    (repo / "src" / "cfg.py").write_text((repo / "src" / "cfg.py").read_text(encoding="utf-8") + "TIMEOUT = 3\n",
                                         encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "unrelated line")
    code, out = cli(repo, "--diff", mid, "--only", "secrets")
    check("--diff: an unrelated added line does not blame the credential already there", code == 0, out[-400:])
    old_tok = "Short1"
    (repo / "src" / "edit.py").write_text("api_token = (\n    " + repr(old_tok) + "\n)\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "a short value")
    before_edit = git(repo, "rev-parse", "HEAD")
    (repo / "src" / "edit.py").write_text("api_token = (\n    " + repr(base62("edit", 26)) + "\n)\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "the value replaced inside the parentheses")
    code, out = cli(repo, "--diff", before_edit, "--only", "secrets")
    check("--diff: a value changed inside an existing construct blocks (the name is on an unchanged line; git show "
          "reads the whole file)", code == 1 and "src/edit.py: line 1" in out, out[-400:])
    (repo / "notes.properties").write_text("x = 1\n", encoding="utf-8")
    code, out = cli(repo, "--files", "notes.properties", "--json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    check("--files --json: a format without a parser is reported under coverage_limits",
          any(c.get("path") == "notes.properties" for c in (report.get("coverage_limits") or [])), out[-300:])


# ── the gate ────────────────────────────────────────────────────────────────────────

LEDGER = {"schema_version": 2, "ledger_profile": "compact", "task_sha256": "0" * 64,
          "requirements": [{"id": "REQ-1", "statement": "add discount(x).", "source_line": 1, "status": "pending",
                            "evidence_required": ["behavior"]}],
          "ambiguities": [], "completion_rule": "Every applicable requirement must be verified."}
EVIDENCE = {"schema_version": 4, "evidence_model": "harness-generated", "mode": "standard",
            "capabilities": ["harness-evidence"], "ambiguity_resolutions": [], "consumer_inspections": [],
            "requirements": [{"requirement_id": "REQ-1", "status": "not_applicable", "reason": "a test fixture"}]}


def test_webhooks_ignored(scan, root: Path) -> None:
    """Owner rule 2026-10-06: chat webhook URLs are never a finding, under any name, in any format, built by
    concatenation or not, and no other rule (entropy, name rules, parsed contexts) catches them instead; another
    secret on the same line or in the same file is still found."""
    patterns = sp(scan)
    hooks = webhook_urls()
    check("webhooks: the pattern file has no webhook pattern",
          not [row.name for row in patterns.secrets if "webhook" in row.name]
          and not [p for p, _ in patterns.published_fixtures if "webhook" in p], [r.name for r in patterns.secrets])
    check("webhooks: the pattern file lists the ignored webhook URL shapes",
          len(patterns.ignored_urls) >= 4 and all(r.groups == 0 for r in patterns.ignored_urls))
    tok = "gh" + "p_" + base62("hooktok", 36)
    for name, url in hooks.items():
        cases = {
            "app.py": f'SLACK_WEBHOOK_TOKEN = "{url}"\nWEBHOOK_SECRET = "{url}"\nsend(url="{url}")\n',
            "app.js": f"const webhookSecret = '{url}';\nconst cfg = {{ token: '{url}' }};\n",
            "conf.json": json.dumps({"webhook_token": url, "nested": {"secret": url}}),
            "conf.yaml": f"webhook_secret: {url}\nalerts:\n  token: '{url}'\n",
            ".env": f"WEBHOOK_SECRET={url}\nDISCORD_TOKEN={url}\n",
            "notes.md": f"Post to {url} when done.\n",
            "deploy.sh": f'curl -X POST "{url}" -d @payload.json\n',
        }
        for path, text in cases.items():
            got = pats(scan, text, path)
            check(f"webhooks: a {name} webhook URL in {path} under secret names is no finding", got == [], got)
        mixed = f'HOOK_SECRET = "{url}"; api_token = "{tok}"\n'
        got = pats(scan, mixed, "app.py")
        check(f"webhooks: a {name} webhook on the same line as a GitHub token: only the token is found",
              got == ["github-token"], got)
    cut = hooks["slack"].index("/services/") + len("/services/")
    split = f'u = ("{hooks["slack"][:cut]}"\n     "{hooks["slack"][cut:]}")\n'
    check("webhooks: a Slack webhook split over two concatenated literals is no finding", pats(scan, split, "app.py") == [],
          pats(scan, split, "app.py"))
    path_only = hooks["slack"][cut:]
    check("webhooks: the bare webhook path outside its URL is judged like any other value (the rule ignores URLs)",
          isinstance(pats(scan, f'x = "{path_only}"\n', "app.py"), list))
    entropy_seed = hooks["discord"].rsplit("/", 1)[1]
    check("webhooks: the Discord token alone after an assignment is still a high entropy value (control)",
          pats(scan, f'signing = "{entropy_seed}"\n', "app.py") != [], pats(scan, f'signing = "{entropy_seed}"\n', "app.py"))
    lookalike = "https://hooks.slack.com.evil.example/services/x?token=" + tok
    check("webhooks: a token inside a URL on another host is still found", "github-token" in pats(scan, lookalike))
    slack_bot = "xo" + "xb-" + base62("bot1", 12) + "-" + base62("bot2", 24)
    check("webhooks: a Slack bot token (not a webhook) is still found", pats(scan, f'T = "{slack_bot}"\n') == ["slack-token"])
    multi = "\n".join(f'hook_{i} = "{u}"' for i, u in enumerate(hooks.values())) + f'\nOTHER_TOKEN = "{tok}"\n'
    rows = scan.find_secrets(multi, "settings.py")
    check("webhooks: in a file of webhooks plus one token, the token alone is found, on its own line",
          [(r["pattern"], r["line"]) for r in rows] == [("github-token", len(hooks) + 1)], rows)
    # the CLI and the gate go through find_secrets: one end to end check each
    repo = root / "webhook-repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "notify.py").write_text("\n".join(f'URL_{i} = "{u}"' for i, u in enumerate(hooks.values())) + "\n",
                                    encoding="utf-8")
    code, out = cli(repo, "--files", "notify.py")
    check("webhooks: the CLI passes a file of webhook URLs", code == 0 and "0 blocking" in out, out[-300:])
    no_fragment("webhook CLI output", out, list(hooks.values()))
    ws = workspace(root, "webhooks-gate")
    (ws / "notify.py").write_text("\n".join(f'URL_{i} = "{u}"' for i, u in enumerate(hooks.values())) + "\n",
                                  encoding="utf-8")
    result, _ = gate(ws, root)
    check("webhooks: the pre-submit gate finds no secret in a change of webhook URLs",
          "secret-in-change" not in ids(result.get("failures"))
          and not (result.get("secret_scan") or {}).get("findings"), (result.get("secret_scan") or {}).get("findings"))


def test_third_party_file(scan, root: Path) -> None:
    """A committed third party file is exempt by {path, sha256, reason} while its whole content is unchanged; one byte
    changed brings every finding back; an entry without a reason, with a glob, or with a bad hash is refused."""
    repo = root / "vendored-repo"
    (repo / "static" / "js").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    key = "AKIA" + base62("vend", 16).upper()
    tok = "gh" + "p_" + base62("vendtok", 36)
    body = ("/*! vendor bundle v1 */\nvar cfg = {awsKey: '" + key + "'};\nvar t = '" + tok + "';\n")
    vendor = repo / "static" / "js" / "vendor.js"
    vendor.write_text(body, encoding="utf-8", newline="\n")
    (repo / "static" / "js" / "copy.js").write_text(body, encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "vendor")
    code, out = cli(repo, "--files", "static/js/vendor.js")
    before = out.count("BLOCK static/js/vendor.js")
    check("third party: the vendored file blocks before any entry exists", code == 1 and before >= 2, out[-300:])

    code, out = cli(repo, "--allow-file", "static/js/vendor.js")
    allow_path = repo / ".agentic" / "secret-allowlist.json"
    check("third party: --allow-file without --reason is refused (exit 2), nothing written",
          code == 2 and not allow_path.exists(), out[-300:])
    code, out = cli(repo, "--allow-file", "static/js/*.js", "--reason", "vendor bundle")
    check("third party: --allow-file on a glob is refused (exit 2), nothing written",
          code == 2 and not allow_path.exists(), out[-300:])
    code, out = cli(repo, "--allow-file", "static/js/vendor.js", "--reason", "vendor bundle v1, committed unmodified")
    digest = scan.file_sha256(vendor)
    entries = json.loads(allow_path.read_text(encoding="utf-8"))["entries"] if allow_path.is_file() else []
    check("third party: --allow-file writes exactly one entry {path, sha256, reason} pinned to the content",
          code == 0 and entries == [{"path": "static/js/vendor.js", "sha256": digest,
                                     "reason": "vendor bundle v1, committed unmodified"}], (code, out[-300:], entries))
    check("third party: the hash is sha256 of the whole content, CRLF read as LF",
          digest == hashlib.sha256(body.encode("utf-8")).hexdigest()
          and scan.content_sha256(body.replace("\n", "\r\n").encode("utf-8")) == digest)
    no_fragment("--allow-file output", out, [key, tok])

    code, out = cli(repo, "--files", "static/js/vendor.js", "static/js/copy.js")
    check("third party: every finding in the pinned file is ALLOWED while it is unchanged",
          "BLOCK static/js/vendor.js" not in out and out.count("ALLOWED static/js/vendor.js") == before, out[-400:])
    check("third party: the exemption is that exact file only (a byte-identical copy elsewhere still blocks)",
          code == 1 and out.count("BLOCK static/js/copy.js") == before, out[-400:])
    allow = scan.load_allowlist(repo)
    check("third party: Allowlist.reason without a digest hashes the file on disk (the gate's path)",
          allow.reason("static/js/vendor.js", "github-token", "any") == "vendor bundle v1, committed unmodified"
          and allow.reason("static/js/copy.js", "github-token", "any") is None)

    vendor.write_bytes(body.replace("v1 */", "v2 */").encode("utf-8"))
    code, out = cli(repo, "--files", "static/js/vendor.js")
    check("third party: one byte changed brings every finding back",
          code == 1 and out.count("BLOCK static/js/vendor.js") == before and "ALLOWED" not in out, out[-400:])
    check("third party: Allowlist.reason refuses the changed file",
          scan.load_allowlist(repo).reason("static/js/vendor.js", "github-token", "any") is None)
    code, out = cli(repo, "--allow-file", "static/js/vendor.js", "--reason", "re-pin")
    check("third party: --allow-file will not silently re-pin a changed file (exit 2)",
          code == 2 and "another sha256" in out and len(json.loads(allow_path.read_text(encoding="utf-8"))["entries"]) == 1,
          out[-300:])

    # diff and staged modes hash the scanned version (the commit, the index), not the working tree
    vendor.write_text(body, encoding="utf-8", newline="\n")
    git(repo, "add", ".agentic/secret-allowlist.json")
    git(repo, "commit", "-q", "-m", "allowlist")
    base = git(repo, "rev-parse", "HEAD")
    tok2 = "gh" + "p_" + base62("vendtok2", 36)
    edited = body + "var t2 = '" + tok2 + "';\n"
    vendor.write_text(edited, encoding="utf-8", newline="\n")
    git(repo, "add", "static/js/vendor.js")
    vendor.write_text(body, encoding="utf-8", newline="\n")      # the working tree matches the pin, the index does not
    code, out = cli(repo, "--staged")
    check("third party: --staged hashes the index, so a staged edit to the pinned file blocks its added token",
          code == 1 and "BLOCK static/js/vendor.js" in out and "ALLOWED" not in out, out[-400:])
    git(repo, "commit", "-q", "-m", "token into the vendored file")
    code, out = cli(repo, "--diff", base)
    check("third party: --diff hashes the commit, not the working tree, so the edited pinned file blocks",
          code == 1 and "BLOCK static/js/vendor.js" in out and "ALLOWED" not in out, out[-400:])
    vendor.write_text(edited, encoding="utf-8", newline="\n")    # as committed
    base2 = git(repo, "rev-parse", "HEAD")
    lib = repo / "static" / "js" / "lib.js"
    lib.write_text("/*! lib */\nvar k = '" + tok + "';\n", encoding="utf-8", newline="\n")
    code, out = cli(repo, "--allow-file", "static/js/lib.js", "--reason", "lib v1, committed unmodified")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "new vendored lib with its pin")
    code, out = cli(repo, "--diff", base2)
    check("third party: --diff allows a newly committed vendored file pinned in the same change",
          code == 0 and "ALLOWED static/js/lib.js" in out and "BLOCK" not in out, out[-400:])

    bad = [{"path": "static/js/vendor.js", "sha256": digest},
           {"path": "static/js/*.js", "sha256": digest, "reason": "glob"},
           {"path": "static/js/vendor.js", "sha256": "abc", "reason": "short hash"},
           {"path": "../outside.js", "sha256": digest, "reason": "outside"},
           {"path": "static/js/vendor.js", "sha256": digest, "fingerprint": "x", "reason": "mixed"}]
    allow_path.write_text(json.dumps({"entries": bad}), encoding="utf-8")
    allow = scan.load_allowlist(repo)
    check("third party: a missing reason, a glob, a bad hash, a path outside the root and a mixed entry are each a "
          "problem and allowlist nothing",
          not allow.files and len(allow.problems) == 5 and "gives no reason" in allow.problems[0]
          and "glob" in allow.problems[1] and "64 hex" in allow.problems[2], allow.problems)
    code, out = cli(repo, "--files", "static/js/vendor.js")
    check("third party: a refused entry fails the scan and the findings stay blocking",
          code == 1 and "BLOCK static/js/vendor.js" in out and "gives no reason" in out, out[-400:])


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
              "env-file-secret", "google-api-key", "stripe-live-key", "openai-admin-key",
              "secret-name-assignment", "getenv-secret-default")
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
    (ws / ".agentic" / "personal-data.json").write_text(json.dumps({"email_block": "any"}), encoding="utf-8")
    (ws / "tests" / "fixtures").mkdir()
    (ws / "tests" / "fixtures" / "users.json").write_text(
        "\n".join(line for line, _ in personal_fakes().values()) + "\n", encoding="utf-8")
    result, output = gate(ws, root)
    pdata = result.get("personal_data") or {}
    blocked = {r.get("pattern") for r in pdata.get("findings") or []}
    check("gate: block kinds in a fixture fail as personal-data-in-change (email under email_block any)",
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
    stable_text = STABLE_PS1.read_text(encoding="utf-8") if STABLE_PS1.is_file() else ""
    stable_reads = "secret-patterns.json" in stable_text
    uses_value_check = '"value_check"' in (AWBP / "secret-patterns.json").read_text(encoding="utf-8")
    # A pattern file field the Stable script does not read yet (value_check, history measurement E1) is checked
    # against the draft, which carries it until the next Stable release; the lag is printed, not hidden.
    stable_lags = stable_reads and uses_value_check and "value_check" not in stable_text
    if stable_lags:
        SKIPPED.append("Stable Evals/tools/check-secret-hygiene.ps1 does not read value_check yet: it over-reports the "
                       "name rules until the stable-drafts version is promoted; parity checked on the draft")
    script = STABLE_PS1 if stable_reads and not stable_lags else DRAFT_PS1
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
    if script == DRAFT_PS1:
        # the third party file entry: the same hash (CRLF read as LF) exempts config.py, a changed byte does not
        (repo / "config.py").write_bytes((repo / "config.py").read_bytes().replace(b"\n", b"\r\n"))
        pin = repo / "pin.json"
        pin.write_text(json.dumps({"entries": [{"path": "config.py", "sha256": scan.file_sha256(repo / "config.py"),
                                                "reason": "vendored fixture"}]}), encoding="utf-8")

        def ps_rows(allowlist: Path) -> list[dict]:
            run = subprocess.run([shell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), "-Root",
                                  str(repo), "-Allowlist", str(allowlist)], capture_output=True, text=True,
                                 encoding="utf-8-sig", errors="replace", timeout=300, cwd=root)
            try:
                return [r for r in json.loads(run.stdout).get("findings") or [] if r.get("path") == "config.py"]
            except ValueError:
                return [{"error": run.stderr[-300:]}]
        check("PowerShell: a third party file entry with the Python hash (CRLF file) exempts every finding there",
              ps_rows(pin) == [])
        with open(repo / "config.py", "ab") as handle:
            handle.write(b"# one more line\r\n")
        unpinned = len(ps_rows(repo / "none.json"))
        back = ps_rows(pin)
        check("PowerShell: one changed byte brings every finding back", unpinned > 0 and len(back) == unpinned,
              (unpinned, len(back)))
        # owner rule 2026-10-06: webhook URLs are blanked before any rule, as in Python; a token beside them is found
        tok = "gh" + "p_" + base62("pshook", 36)
        (repo / "config.py").write_text("\n".join(f'HOOK_SECRET_{i} = "{u}"' for i, u in enumerate(webhook_urls().values()))
                                        + f'\nOTHER = "{tok}"\n', encoding="utf-8")
        hooks_rows = ps_rows(repo / "none.json")
        check("PowerShell: webhook URLs are no finding; the token in the same file is",
              [(r.get("pattern"), r.get("line")) for r in hooks_rows] == [("github-token", len(webhook_urls()) + 1)],
              hooks_rows)


def test_email_suffix_corrections(scan):
    # Newly invented addresses exercise the four wrong exemptions confirmed for F094.
    for suffix in ("py", "md", "zip", "map"):
        value = "invented-review" + "@" + "synthetic-domain." + suffix
        for path in ("docs/invented.txt", "tests/fixtures/invented.json"):
            rows = scan.find_personal_data(value, path)
            check(f"email suffix {suffix}: detected in {path}",
                  any(row["pattern"] == "email" and row["severity"] == "warn" for row in rows))
    for path in ("docs/invented.txt", "tests/fixtures/invented.json"):
        rows = scan.find_personal_data("invented-review" + "@" + "synthetic-domain.newlyinventedroot", path)
        check(f"unlisted email suffix is not silently exempted in {path}",
              any(row["pattern"] == "email" and row["severity"] == "warn" for row in rows))
    check("email suffix correction preserves reserved example exemption",
          scan.find_personal_data("invented-review" + "@" + "example.com", "tests/fixtures/invented.json") == [])
    check("email suffix correction preserves file reference near miss",
          scan.find_personal_data("invented-review" + "@" + "file.png", "docs/invented.txt") == [])


def test_public_ui_policy(scan, root: Path) -> None:
    repo = root / "public-ui-policy"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    public_copy = "Enter your password to continue."
    passphrase = "maple river violet"
    target = repo / "labels.ts"
    source = f'const labels = {{password: {public_copy!r}}};\nconst db_password = {passphrase!r};\n'
    target.write_text(source, encoding="utf-8")
    public_fp = scan.secret_fingerprint(public_copy)
    secret_fp = scan.secret_fingerprint(passphrase)

    def report(path: str) -> tuple[int, dict, str]:
        code, output = cli(repo, "--files", path, "--json")
        return code, json.loads(output), output

    code, data, output = report("labels.ts")
    check("G00209: public text is not automatically exempt", code == 1 and
            {row["fingerprint"] for row in data["blocking"]} >= {public_fp, secret_fp})
    code, output = cli(repo, "--allow", "labels.ts:1", "--fingerprint", public_fp, "--reason", " ")
    check("G00209: a public copy exemption still needs a reason", code == 2 and not (repo / scan.ALLOWLIST).exists())
    reason = "Newly invented interface label, verified as public copy in this policy fixture."
    code, output = cli(repo, "--allow", "labels.ts:1", "--fingerprint", public_fp, "--reason", reason)
    check("G00209: explicit verified public copy can be exempted", code == 0)
    entries = json.loads((repo / scan.ALLOWLIST).read_text(encoding="utf-8"))["entries"]
    check("G00209: exemption pins path, exact value and provenance reason", len(entries) == 1 and
            entries[0]["path"] == "labels.ts" and entries[0]["fingerprint"] == public_fp and entries[0]["reason"] == reason)
    code, data, output = report("labels.ts")
    check("G00209: approved copy is visible as one reasoned exemption", len(data["allowlisted"]) == 1 and
            data["allowlisted"][0]["fingerprint"] == public_fp and data["allowlisted"][0]["reason"] == reason)
    check("G00209: adjacent human word passphrase still blocks", code == 1 and
            {row["fingerprint"] for row in data["blocking"]} == {secret_fp})
    no_fragment("G00209", output, [passphrase])
    target.write_text(f'const labels = {{password: {public_copy!r}}};\n', encoding="utf-8")
    code, data, output = report("labels.ts")
    check("G00209: only approved public copy can pass", code == 0 and not data["blocking"] and len(data["allowlisted"]) == 1)
    target.write_text(f'const labels = {{password: {(public_copy + " Please sign in.")!r}}};\n', encoding="utf-8")
    code, data, output = report("labels.ts")
    check("G00209: changed copy requires fresh review", code == 1 and len(data["blocking"]) == 1 and not data["allowlisted"])
    target.write_text(f'const labels = {{password: {public_copy!r}}};\n', encoding="utf-8")
    target.rename(repo / "moved-labels.ts")
    code, data, output = report("moved-labels.ts")
    check("G00209: an unapproved path is not exempt", code == 1 and len(data["blocking"]) == 1 and not data["allowlisted"])



def test_home_paths(scan, root: Path) -> None:
    """0.7.9: a user home path in a tracked file (about 200 files in 8 product repositories held the owner's): found by
    shape, never by a user name. Block in code and config files with --home-paths block (CI, the gate); warn in docs
    and logs, and everywhere with the default warn (the pre-push hook, D6). Fictional names only."""
    b = "\\"
    names = ("mkowalska", "tjenkins", "rnakamura")
    shapes = {
        "posix home": f"DATA = '/home/{names[0]}/projects/app/data.csv'",
        "mac home": f"ROOT = \"/Users/{names[2]}/dev/app\"",
        "windows backslash": f"p = r'C:{b}Users{b}{names[1]}{b}Desktop{b}repo'",
        "windows doubled backslash (JSON or an escaped string)": f'"C:{b * 2}Users{b * 2}{names[1]}{b * 2}x"',
        "windows forward slash": f"require('C:/Users/{names[1]}/repo/lib.js')",
        "wsl mount": f"cd /mnt/c/Users/{names[1]}/repo && make",
        "lower case drive": f"open('d:/Users/{names[2]}/notes.txt')",
    }
    for label, line in shapes.items():
        rows = scan.find_home_paths(line + "\n", "app/settings.py", mode="block")
        check(f"H1: {label} in a code file blocks under block", [r["severity"] for r in rows] == ["block"]
              and rows[0]["pattern"] == "user-home-path", rows)
        out = json.dumps(rows)
        check(f"H1: {label}: the name is not in the finding", not any(name in out for name in names), out)
    line = shapes["posix home"] + "\n"
    check("H2: the same path in a doc or log warns under block",
          all([r["severity"] for r in scan.find_home_paths(line, p, mode="block")] == ["warn"]
              for p in ("docs/setup.md", "notes.txt", "run.log", "review/RQ-1.md")))
    check("H2: and in config files it blocks (yml, json, toml, .env, Dockerfile, ps1, Makefile)",
          all([r["severity"] for r in scan.find_home_paths(line, p, mode="block")] == ["block"]
              for p in ("ci.yml", "a.json", "pyproject.toml", ".env", "Dockerfile", "run.ps1", "Makefile", "x.sh")))
    check("H2: under warn (the default, the pre-push hook) it only warns, in code too",
          [r["severity"] for r in scan.find_home_paths(line, "app.py")] == ["warn"])
    # Built at run time, so this file holds no home folder literal (test_org_machine_agnostic reads every file).
    home, users = "/" + "home", "/" + "Users"
    placeholders = [f"{home}/<user>/x", f"{home}/$USER/x", f"{home}/{{user}}/x", "$HOME/projects/x", "~/projects/x",
                    f"%USERPROFILE%{b}repo", f"C:{b}Users{b}<you>{b}repo", f"{home}/user/x", f"{home}/alice/x",
                    f"{users}/bob/x", f"C:{b}Users{b}Public{b}x", f"{home}/runner/work/app", f"{users}/Shared/x",
                    f"https://example.com/home/{names[0]}/x", f"/srv/home/{names[0]}/x", f"/opt/app/Users/{names[0]}/x",
                    f"cd /home/{names[0]}", f"C:{b}Users{b}%USERNAME%{b}x"]
    found = {p: scan.find_home_paths(p + "\n", "app.py", mode="block") for p in placeholders}
    check("H3: placeholders, example names, shared homes, URLs and longer paths are not a finding",
          not any(found.values()), {k: v for k, v in found.items() if v})
    check("H3: and the home path rule is a personal data kind, not a secret pattern",
          "user-home-path" not in scan.load_patterns().secret_names)

    # The CLI on a git diff, as CI, the hook and a developer run it: only added lines count.
    repo = root / "home-path-repo"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    (repo / "config.py").write_text(f"OLD = '/home/{names[2]}/legacy'\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / "config.py").write_text(f"OLD = '/home/{names[2]}/legacy'\nNEW = 'C:/Users/{names[1]}/data'\n",
                                    encoding="utf-8")
    (repo / "README.md").write_text(f"Run it from /home/{names[0]}/app.\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "home paths")

    def run_cli(*args: str, env_mode: str | None = None) -> tuple[int, dict, str]:
        env = {key: value for key, value in os.environ.items() if key != "EG_HOME_PATHS"}
        if env_mode:
            env["EG_HOME_PATHS"] = env_mode
        done = subprocess.run([sys.executable, "-B", str(CLI), "--diff", base, "--json", *args], cwd=repo,
                              capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300, env=env)
        try:
            report = json.loads(done.stdout)
        except ValueError:
            report = {}
        return done.returncode, report, done.stdout + done.stderr

    def where(rows: list) -> list:
        return sorted((r["path"], r["line"]) for r in rows if r.get("pattern") == "user-home-path")

    code, report, out = run_cli()
    check("H4: CLI --diff with no setting (the pre-push hook): the added home paths warn, exit 0",
          code == 0 and where(report.get("warnings", [])) == [("README.md", 1), ("config.py", 2)]
          and not where(report.get("blocking", [])), (code, out[-600:]))
    code, report, out = run_cli("--home-paths", "block")
    check("H4: CLI --diff --home-paths block: the code file blocks (exit 1), the doc warns, the old line is not judged",
          code == 1 and where(report.get("blocking", [])) == [("config.py", 2)]
          and where(report.get("warnings", [])) == [("README.md", 1)], (code, out[-600:]))
    code, report, out = run_cli(env_mode="block")
    check("H4: EG_HOME_PATHS=block (what CI sets) blocks the same way", code == 1
          and where(report.get("blocking", [])) == [("config.py", 2)], (code, out[-600:]))
    no_fragment("H4: CLI output", out, list(names), width=6)
    hook = (ROOT / "Claude" / "templates" / "pre-push").read_text(encoding="utf-8")
    check("H5: the pre-push hook passes no --home-paths and sets no EG_HOME_PATHS, so it only warns (D6)",
          "--home-paths" not in hook and "EG_HOME_PATHS" not in hook)
    template = (ROOT / "awbp" / "templates" / "ci" / "eg-required.yml").read_text(encoding="utf-8")
    check("H5: the CI secret scan step sets EG_HOME_PATHS: block",
          "          EG_HOME_PATHS: block\n" in template.split("id: egsecrets", 1)[-1].split("- name:", 1)[0])

    ws = workspace(root, "home-path-gate")
    (ws / "settings.py").write_text(f"DATA = '/home/{names[0]}/data'\n", encoding="utf-8")
    (ws / "NOTES.md").write_text(f"Copied from C:{b}Users{b}{names[1]}{b}repo.\n", encoding="utf-8")
    result, output = gate(ws, root)
    pdata = result.get("personal_data") or {}
    check("H6: the gate fails a home path in a code file as home-path-in-change and warns on the doc",
          "home-path-in-change" in ids(result.get("failures")) and result.get("verdict") == "FAIL"
          and [r.get("path") for r in pdata.get("findings") or [] if r.get("pattern") == "user-home-path"] == ["settings.py"]
          and [r.get("path") for r in pdata.get("warnings") or [] if r.get("pattern") == "user-home-path"] == ["NOTES.md"],
          (result.get("failures"), pdata))
    no_fragment("H6: gate output", output, list(names), width=6)


def test_setup_manifest(scan, root: Path) -> None:
    """0.7.9: Earned Green's own setup manifest (.earned-green/setup-manifest.json, written by repo_setup) maps file
    paths to sha256 hashes. A path holding a protected word (auth) is still a path: under that exact schema a 64 hex
    value under files is digest metadata, a warning, never a block, in a whole file scan and in a diff (HermesPortal
    PR 18 had to allowlist it). Anything else in the file is judged as before. Since R6 the same goes for any digest
    under a file path key, in any file (test_secret_gate_policy.py): what stays special about this exact schema is a
    files key with no suffix and a credential word. The manifest text comes from the writer itself
    (repo_setup.manifest_content)."""
    import repo_setup
    auth_path = "tests/security/test_route_auth_inventory.py"

    def digest(seed: str) -> str:
        return hashlib.sha256(seed.encode("utf-8")).hexdigest()

    def manifest(records: dict[str, str], release: str = "0.7.8") -> str:
        return repo_setup.manifest_content(release, records).decode("utf-8")

    base_records = {".github/workflows/eg-ci.yml": digest("ci"), "app/main.py": digest("main")}
    head_records = {**base_records, auth_path: digest("auth"), ".githooks/pre-push": digest("hook"),
                    "Claude/hooks/token_guard.py": digest("guard")}
    text = manifest(head_records)
    data = json.loads(text)
    check("M0: the writer's manifest has exactly the schema the exemption reads",
          set(data) == {"schema_version", "earned_green_release", "note", "files"} and data["schema_version"] == 1
          and repo_setup.MANIFEST_PATH == ".earned-green/setup-manifest.json", sorted(data))
    path = repo_setup.MANIFEST_PATH
    old = [r for r in scan.find_secrets(text, ".earned-green/setup-manifest.txt")
           if r["pattern"] == "secret-name-assignment" and not r.get("classification")]
    check("M0: the hashes under the auth and token paths are flagged by the name rule (the false block reproduced)",
          len(old) >= 2, old)
    coverage: list = []
    rows = scan.find_secrets(text, path, coverage=coverage)
    named = [r for r in rows if r["pattern"] == "secret-name-assignment"]
    check("M1: whole file: every hash under files is digest metadata, UNVERIFIED, none unclassified",
          named and all(r.get("classification") == "digest-metadata" and r.get("status") == "UNVERIFIED" for r in named),
          rows)
    check("M1: each one has its UNVERIFIED digest metadata coverage note",
          {r["line"] for r in named} <= {c.get("line") for c in coverage
                                         if str(c.get("reason", "")).startswith("UNVERIFIED digest metadata:")}, coverage)
    result = scan.scan_texts([(path, text)], root=root, allowlist=scan.Allowlist([], {}, []), config=scan.RepoConfig())
    check("M1: scan_texts: no block, the hashes are warnings", not result.blocking and len(result.warnings) >= 2,
          (result.blocking, result.warnings))

    # The CLI in a diff, as CI runs it: a manifest edited (partial diff) and a manifest added whole.
    repo = root / "setup-manifest-repo"
    (repo / ".earned-green").mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / path).write_text(manifest(base_records), encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    (repo / path).write_text(text, encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "setup adds the auth test")
    code, out = cli(repo, "--diff", base, "--json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    check("M2: CLI --diff on an edited manifest: exit 0, nothing blocks, the hashes are warnings",
          code == 0 and report.get("verdict") == "PASS" and not report.get("blocking")
          and any(r.get("classification") == "digest-metadata" for r in report.get("warnings", [])),
          (code, out[-600:]))
    empty = git(repo, "hash-object", "-t", "tree", "--stdin", stdin="")
    code, out = cli(repo, "--diff", empty, "--json")
    report = json.loads(out) if out.strip().startswith("{") else {}
    check("M2: CLI --diff on a newly added manifest: exit 0, nothing blocks",
          code == 0 and not report.get("blocking"), (code, out[-600:]))

    # A real secret anywhere else in the file still blocks; any other shape, path or version gets no exemption.
    key_line, key_value = secret_fakes()["anthropic-api-key"]
    planted = json.loads(text)
    planted["note"] = planted["note"] + " " + key_value
    planted_text = json.dumps(planted, indent=1) + "\n"
    rows = scan.find_secrets(planted_text, path)
    check("M3: a provider key in the note still blocks while the hashes stay digest metadata",
          any(r["pattern"] == "anthropic-api-key" and not r.get("classification") for r in rows)
          and all(r.get("classification") == "digest-metadata" for r in rows if r["pattern"] == "secret-name-assignment"),
          rows)
    (repo / path).write_text(planted_text, encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "planted")
    code, out = cli(repo, "--diff", base)
    check("M3: CLI --diff: the planted key blocks (exit 1, BLOCK anthropic-api-key)",
          code == 1 and "anthropic-api-key" in out and "BLOCK" in out, out[-500:])
    no_fragment("M3: CLI --diff", out, [key_value])

    auth_print = scan.secret_fingerprint(digest("auth"))

    def unclassified(doc_text: str, doc_path: str = path) -> list:
        # The hash under the auth path read as a credential again (a block): what no exemption looks like.
        return [r for r in scan.find_secrets(doc_text, doc_path)
                if r["pattern"] == "secret-name-assignment" and not r.get("classification")
                and r["fingerprint"] == auth_print]

    def judged(doc_text: str, doc_path: str = path) -> list:
        return [r for r in scan.find_secrets(doc_text, doc_path) if not r.get("classification")]

    # R6: each entry is judged by its own key, so leaving the exact schema no longer brings back a false block.
    extra = dict(json.loads(text), deploy_token=digest("t"))
    extra_text = json.dumps(extra, indent=1) + "\n"
    check("M4: an extra top level key (deploy_token): that value blocks, the hash under the auth path stays metadata",
          not unclassified(extra_text)
          and any(r["fingerprint"] == scan.secret_fingerprint(digest("t")) for r in judged(extra_text)))
    v2 = dict(json.loads(text), schema_version=2)
    check("M4: schema_version 2: a path key is still a path key", not unclassified(json.dumps(v2, indent=1) + "\n"))
    bad = json.loads(text)
    bad["files"]["config/secret_key.txt"] = base62("sk", 40)
    bad_text = json.dumps(bad, indent=1) + "\n"
    check("M4: a files value that is not a 64 hex digest blocks, the other entries stay metadata",
          not unclassified(bad_text) and any(r["pattern"] == "secret-name-assignment" for r in judged(bad_text)))
    nested = json.loads(text)
    nested["files"] = {"nested": nested["files"]}
    check("M4: a digest under a path key one level deeper is still metadata",
          not unclassified(json.dumps(nested, indent=1) + "\n"))
    check("M5: the same document at another path: a path key is still a path key",
          not unclassified(text, "config/setup-manifest.json") and not unclassified(text, "setup-manifest.json"))
    bare = json.loads(text)
    bare["files"]["scripts/token"] = digest("bare")
    bare_text = json.dumps(bare, indent=1) + "\n"
    bare_print = scan.secret_fingerprint(digest("bare"))
    check("M6: a files key with no suffix and a credential word: metadata only under the exact schema at its path",
          not [r for r in judged(bare_text) if r["fingerprint"] == bare_print]
          and [r for r in judged(bare_text, "config/setup-manifest.json") if r["fingerprint"] == bare_print])
    check("M5: the same document as YAML-free plain text (no parser): no exemption",
          unclassified(text, ".earned-green/setup-manifest.txt"))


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
        test_email_suffix_corrections(secret_scan)
        test_repo_config_and_allowlist(secret_scan, root)
        test_cli(secret_scan, root)
        test_rq002(secret_scan, root)
        test_rq002_expression_followup(secret_scan)
        test_allow_fingerprint(secret_scan, root)
        test_public_ui_policy(secret_scan, root)
        test_rq002_recheck(secret_scan, root)
        test_rq002_cli(secret_scan, root)
        test_third_party_file(secret_scan, root)
        test_webhooks_ignored(secret_scan, root)
        test_setup_manifest(secret_scan, root)
        test_home_paths(secret_scan, root)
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
