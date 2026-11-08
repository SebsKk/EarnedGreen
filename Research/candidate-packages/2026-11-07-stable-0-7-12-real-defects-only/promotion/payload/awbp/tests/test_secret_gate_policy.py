#!/usr/bin/env python3
"""The CI bar on secrets: --gate-policy in awbp/secret_scan.py, a digest under a file path key (R6), and gitleaks'
two generic-api-key exceptions in the workflow. Every shape comes from a real CI finding; every value is fictional
and built at run time, so this file holds nothing a scanner could read as a secret.

    python -B awbp/tests/test_secret_gate_policy.py

Temporary git repositories only. No network.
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
import tomllib
from pathlib import Path

sys.dont_write_bytecode = True
AWBP = Path(__file__).resolve().parent.parent
CI = AWBP / "templates" / "ci"
sys.path.insert(0, str(AWBP))
sys.path.insert(0, str(CI))

import gate_policy as gp  # noqa: E402
import secret_scan as scan  # noqa: E402

SCRIPT = AWBP / "secret_scan.py"
POLICY = CI / "gate-policy.json"
PASSED, FAILED = 0, 0


def check(name: str, condition: object, detail: object = "") -> None:
    global PASSED, FAILED
    if condition:
        PASSED += 1
    else:
        FAILED += 1
        print(f"FAIL {name} {detail}")


# Fictional values. A hash of a marked seed cannot be anyone's key, and the provider prefixes are joined at run time.
def digest(seed: str) -> str:
    return hashlib.sha256(f"fictional digest {seed}".encode()).hexdigest()


def mixed(seed: str, size: int = 32) -> str:
    """Letters and digits of both cases, as a generic key looks to the name rule."""
    raw = hashlib.sha512(f"fictional value {seed}".encode()).hexdigest()
    return "".join(c.upper() if i % 3 == 0 else c for i, c in enumerate(raw))[:size]


def base62(seed: str, size: int = 40) -> str:
    """A key shape with no name around it, for the entropy rule: the hash mapped onto letters and digits."""
    alphabet = "aZ3bY4cX5dW6eV7fU8gT9hS2iR3jQ4kP5mN6nM7pL8qK9rJ2sH3tG4uF5vE6wD7xC8yB9z"
    return "".join(alphabet[byte % len(alphabet)] for byte in hashlib.sha512(f"fictional {seed}".encode()).digest())[:size]


def anthropic_key(seed: str) -> str:
    return "sk-" + "ant-" + mixed(seed, 40)


def telegram_token(seed: str) -> str:
    return "1234567890:" + "A" + mixed(seed, 34)


def pixabay_key(seed: str) -> str:
    return "12345678-" + digest(seed)[:25]


def run(*args: str, cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-B", str(SCRIPT), *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(["git", "-c", "user.email=a@example.invalid", "-c", "user.name=t", "-c", "core.autocrlf=false",
                           *args], cwd=repo, capture_output=True, text=True, encoding="utf-8")
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


def repo_with(root: Path, name: str, files: dict[str, str]) -> tuple[Path, str]:
    """(a repository whose last commit adds `files`, the commit before it)."""
    repo = root / name
    repo.mkdir(parents=True)
    git(repo, "init", "-q", "-b", "main")
    (repo / "README.md").write_text("base\n", encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    for rel, body in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(body.encode("utf-8"))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "change")
    return repo, base


def values_absent(name: str, output: str, values: list[str]) -> None:
    check(f"{name}: no value in the output", not any(value in output for value in values))


def findings(text: str, path: str) -> tuple[list, list]:
    """(rows that would block, rows classified as digest metadata) in a whole file scan."""
    rows = scan.find_secrets(text, path)
    return ([r for r in rows if not r.get("classification")], [r for r in rows if r.get("classification")])


def test_digest_under_a_file_path() -> None:
    # The three real findings: path keys whose words the name rule reads as credentials.
    api, keys, token = digest("api"), digest("keys"), digest("token")
    json_text = json.dumps({"files": {"capabilities/public/lib/api.mjs": api, "app/auth/keys.py": keys,
                                      "tests/security/test_route_auth_inventory.py": token}}, indent=2) + "\n"
    yaml_text = (f"files:\n  capabilities/public/lib/api.mjs: {api}\n  \"app/auth/keys.py\": \"{keys}\"\n"
                 f"  'tests/security/test_route_auth_inventory.py': '{token}'  # reviewed\n")
    py_text = (f'DIGESTS = {{\n    "capabilities/public/lib/api.mjs": "{api}",\n    "app/auth/keys.py": "{keys}",\n'
               f'    "tests/security/test_route_auth_inventory.py": "{token}",\n}}\n')
    for name, text, path in (("JSON", json_text, "verification/reviewed-source.json"),
                             ("YAML", yaml_text, "verification/reviewed-source.yaml"),
                             ("Python", py_text, "verification/reviewed_source.py")):
        blocking, metadata = findings(text, path)
        check(f"R6 {name}: a digest under a file path key does not block", not blocking, blocking)
        check(f"R6 {name}: it is still listed, as UNVERIFIED metadata", metadata
              and all(r.get("status") == "UNVERIFIED" for r in metadata), metadata)
        unparsed = findings(text, path + ".txt")[0]
        check(f"R6 {name}: the reproduction, the same text with no parser still blocks", unparsed, path)
    crlf = yaml_text.replace("\n", "\r\n")
    check("R6 YAML with CRLF line ends", not findings(crlf, "a/b.yml")[0])
    dash = f"- app/auth/keys.py: {keys}\n- nested:\n    app/api/token.py: \"{api}\"\n"
    check("R6 YAML: list items", not findings(dash, "a/b.yml")[0], findings(dash, "a/b.yml"))

    # Each entry by its own key: the credential beside a digest still blocks.
    mixed_doc = json.dumps({"app/auth/keys.py": keys, "deploy_token": token}, indent=2) + "\n"
    blocking, metadata = findings(mixed_doc, "a/m.json")
    check("R6: a credential beside a digest still blocks, the digest does not",
          [r["fingerprint"] for r in blocking] == [scan.secret_fingerprint(token)] and len(metadata) == 1, blocking)

    # Under a credential name, or not a path: no downgrade. Each of these keys holds the digest shape.
    for key in ("api_key", "auth.token", "token", "client_secret.json", "config/db.password", "secrets/api_key",
                "config/app.token", "https://example.invalid/auth.py", "/etc/app/auth.py", "../shared/auth.py",
                "$HOME/app/auth.py", "app/auth key.py"):
        doc = json.dumps({key: keys}, indent=2) + "\n"
        check(f"R6: {key!r} is a credential name or not a relative path: it blocks", findings(doc, "a/c.json")[0],
              findings(doc, "a/c.json"))
    for name, text, path in (
            ("JSON parent", json.dumps({"api_keys": {"app/auth/keys.py": keys}}, indent=2) + "\n", "a/p.json"),
            ("JSON grandparent", json.dumps({"token": {"x": {"app/auth/keys.py": keys}}}, indent=2) + "\n", "a/p.json"),
            ("JSON secret parent", json.dumps({"secrets": {"app/auth/keys.py": keys}}, indent=2) + "\n", "a/p.json"),
            ("Python name", f'API_KEYS = {{"app/auth/keys.py": "{keys}"}}\n', "a/p.py"),
            ("YAML parent", f"tokens:\n  app/auth/keys.py: \"{keys}\"\n", "a/p.yaml"),
            ("YAML grandparent", f"auth:\n  files:\n    app/auth/keys.py: \"{keys}\"\n", "a/p.yaml"),
            ("YAML block scalar under a credential name", f"password: |\n  app/auth/keys.py: \"{keys}\"\n", "a/p.yaml")):
        check(f"R6: {name} is a credential name: it blocks", findings(text, path)[0], findings(text, path))
    sibling = f"files:\n  deep:\n    app/auth/keys.py: \"{keys}\"\ntokens:\n  a: b\n"
    check("R6 YAML: a later credential name is not an enclosing one", not findings(sibling, "a/p.yaml")[0])

    # Not the digest shape: no downgrade.
    for label, value in (("63 hex", keys[:63]), ("a generic key of 64", mixed("g", 63) + "z")):
        doc = json.dumps({"app/auth/keys.py": value}, indent=2) + "\n"
        check(f"R6: {label} under a path key blocks", findings(doc, "a/d.json")[0], label)
    twice = f'A = {{"app/auth/keys.py": "{keys}", "deploy_token": "{keys}"}}\n'
    check("R6 Python: the same value twice on a line is ambiguous: it blocks", findings(twice, "a/t.py")[0])
    yaml_flow = f"files: {{\"app/auth/keys.py\": \"{keys}\"}}\n"
    check("R6 YAML: a flow mapping gets no downgrade", findings(yaml_flow, "a/f.yaml")[0], findings(yaml_flow, "a/f.yaml"))
    anchor = f"files:\n  \"app/auth/keys.py\": &d \"{keys}\"\n"
    check("R6 YAML: an anchor gets no downgrade", findings(anchor, "a/f.yaml")[0], findings(anchor, "a/f.yaml"))

    for key, want in (("README.md", True), ("a/b.py", True), (".githooks/pre-push", True), ("app/(auth)/[id].tsx", True),
                      ("./app/main.py", True), (".github/workflows/eg-ci.yml", True), ("Claude/hooks/token_guard.py", True),
                      ("a/b/token", False), ("auth.token", False), ("", False), (None, False), (".", False),
                      ("noext", False), ("a b/c.py", False), ("C:/x/y.py", False), ("a\\b.py", False)):
        check(f"_names_a_file({key!r}) is {want}", scan._names_a_file(key) is want)


def test_digest_in_a_diff(root: Path) -> None:
    """CI runs --diff, where a row carries offsets into the added text: the case the old code left blocking."""
    files = {
        "verification/reviewed-source.json": json.dumps({"files": {"capabilities/public/lib/api.mjs": digest("a"),
                                                                   "app/auth/keys.py": digest("b")}}, indent=2) + "\n",
        "verification/digests.yaml": f"files:\n  app/api/token.py: \"{digest('c')}\"\n",
        "verification/digests.py": f'D = {{\n    "app/api/key.py": "{digest("d")}",\n}}\n',
    }
    repo, base = repo_with(root, "diff-new", files)
    done = run("--diff", base, "--json", cwd=repo)
    report = json.loads(done.stdout)
    check("R6 --diff, added files: exit 0, nothing blocks", done.returncode == 0 and not report["blocking"], done.stdout[-500:])
    # api.mjs holds no credential word, so the name rule never read that one as a credential.
    check("R6 --diff: the three digests the name rule read stay visible as warnings",
          len([r for r in report["warnings"] if r.get("classification") == "digest-metadata"]) == 3, report["warnings"])

    # A partial diff: one line added to a digest map that is already on the base, beside an untouched credential.
    repo = root / "diff-edit"
    repo.mkdir()
    git(repo, "init", "-q", "-b", "main")
    first = {"files": {"app/a.py": digest("e")}}
    (repo / "d.json").write_text(json.dumps(first, indent=2) + "\n", encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "base")
    base = git(repo, "rev-parse", "HEAD")
    first["files"]["app/auth/keys.py"] = digest("f")
    first["deploy_token"] = digest("g")
    (repo / "d.json").write_text(json.dumps(first, indent=2) + "\n", encoding="utf-8", newline="\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "edit")
    report = json.loads(run("--diff", base, "--json", cwd=repo).stdout)
    check("R6 --diff, edited map: the added digest warns, the added credential blocks",
          [r["fingerprint"] for r in report["blocking"]] == [scan.secret_fingerprint(digest("g"))]
          and [r["fingerprint"] for r in report["warnings"]] == [scan.secret_fingerprint(digest("f"))], report)


def test_gate_policy_cli(root: Path) -> None:
    telegram, pixabay, spider = telegram_token("t"), pixabay_key("p"), mixed("s", 18)
    provider, generic, password = anthropic_key("a"), mixed("g"), mixed("w", 14)
    files = {
        # The three real secrets, in production paths: nothing about them may change.
        "pipeline/messaging/telegram.py": f'TELEGRAM_BOT_TOKEN = "{telegram}"\n',
        "pipeline/media/images.py": f'PIXABAY_API_KEY = "{pixabay}"\n',
        "pipeline/spiders/spider.py": f'class S:\n    password = "{spider}"\n',
    }
    repo, base = repo_with(root, "real-secrets", files)
    done = run("--diff", base, "--gate-policy", str(POLICY), cwd=repo)
    check("the three real secret shapes block in production under the policy",
          done.returncode == 1 and all(f"BLOCK {path}" in done.stdout for path in files) and "REPORT" not in done.stdout,
          done.stdout)
    values_absent("real shapes", done.stdout + done.stderr, [telegram, pixabay, spider])

    files = {
        "tests/test_login.py": f'password = "{password}"\n',                              # production: blocks
        "web/fake-provider.test.mjs": f'const password = "{password}x";\n',
        "backend/tests/fixture.py": 'import os\nKEY = os.getenv("DB_PASSWORD", "fixture-only-value")\n',
        "tests/unit/test_dsn.py": 'DSN = "postgresql://svc:' + mixed("d", 12) + '@db.example.invalid/x"\n',
        "tests/test_token.py": f'api_token = "{generic}"\n',
        "tests/test_life.py": 'UNIT = "' + base62("e") + '"\n',
        "tests/ci/ci.yml": ('env:\n  DB: "postgresql://svc:' + mixed("h", 12) + '@localhost/x"\n'
                            "  POSTGRES_PASSWORD: fixtureonly\n"),
        "deployment/storage.yaml": 'Sid: "' + base62("i") + '"\n',
    }
    leaks = {".github/workflows/ci.yml": files["tests/ci/ci.yml"]}
    repo, base = repo_with(root, "leak-shapes", leaks)
    done = run("--diff", base, "--gate-policy", str(POLICY), cwd=repo)
    check("a database URL password and an env file secret block outside tests",
          done.returncode == 1 and "database-url-password" in done.stdout and "env-file-secret" in done.stdout, done.stdout)
    repo, base = repo_with(root, "report-only", files)
    plain = run("--diff", base, cwd=repo)
    check("without the option every one of these blocks, as today", plain.returncode == 1 and "REPORT" not in plain.stdout
          and "reported" not in plain.stdout, plain.stdout)
    done = run("--diff", base, "--gate-policy", str(POLICY), cwd=repo)
    check("all report: exit 0, PASS", done.returncode == 0 and ": PASS" in done.stdout, done.stdout)
    rows = [line for line in done.stdout.splitlines() if line.startswith("REPORT ")]
    check("nothing lost: one REPORT row per finding the plain run blocked",
          len(rows) == len([line for line in plain.stdout.splitlines() if line.startswith("BLOCK ")]) and len(rows) >= 7,
          done.stdout)
    check("every report only rule of the table is in that list", {"high-entropy-string", "database-url-password",
          "getenv-password-default", "env-file-secret", "password-assignment", "secret-name-assignment"}
          <= {row.split(": ")[2].split(" ")[0] for row in rows}, rows)
    check("a REPORT row names file, line, rule and fingerprint", any(
        re.fullmatch(r"REPORT tests/test_login\.py: line 1: password-assignment \([^()]+:len=\d+:sha256=[0-9a-f]+\)", row)
        for row in rows), rows)
    check("the summary counts them", f"{len(rows)} reported" in done.stdout, done.stdout[-200:])
    values_absent("report rows", done.stdout, [password, generic])
    report = json.loads(run("--diff", base, "--gate-policy", str(POLICY), "--json", cwd=repo).stdout)
    check("--json: the same rows under reported, none blocking, verdict PASS",
          report["verdict"] == "PASS" and not report["blocking"] and len(report["reported"]) == len(rows)
          and all(r["severity"] == "report" and r["line"] >= 1 and r["fingerprint"] and r["path"] for r in report["reported"]),
          report)
    check("--json: says which policy was read", report["gate_policy"] == {"path": str(POLICY), "found": True}, report)
    check("--json without the option: no new keys", not {"reported", "gate_policy"} & set(
        json.loads(run("--diff", base, "--json", cwd=repo).stdout)))

    files = {
        "tests/test_keys.py": f'CLIENT = "{provider}"\n',
        "src/settings.py": f'password = "{password}"\n',
        "src/client.py": f'api_token = "{generic}"\n',
    }
    repo, base = repo_with(root, "still-blocks", files)
    report = json.loads(run("--diff", base, "--gate-policy", str(POLICY), "--json", cwd=repo).stdout)
    got = {(r["path"], r["pattern"]) for r in report["blocking"]}
    check("a provider format blocks in a test path, generic rules block in production", got == {
        ("tests/test_keys.py", "anthropic-api-key"), ("src/settings.py", "password-assignment"),
        ("src/client.py", "secret-name-assignment")} and report["verdict"] == "FAIL", got)
    check("exit 1 with a blocker", run("--diff", base, "--gate-policy", str(POLICY), cwd=repo).returncode == 1)

    name = "alice" + "smith"
    home = "/" + f"home/{name}/project/data.csv"
    repo, base = repo_with(root, "home", {"dags/health.py": f'P = "{home}"\n'})
    env_args = ("--diff", base, "--home-paths", "block")
    check("user-home-path blocks without the policy", run(*env_args, cwd=repo).returncode == 1)
    done = run(*env_args, "--gate-policy", str(POLICY), cwd=repo)
    check("user-home-path is a REPORT with the policy", done.returncode == 0 and "REPORT dags/health.py: line 1: user-home-path"
          in done.stdout, done.stdout)
    check("a home name is not printed", name not in done.stdout)

    # A rule gate-policy.json does not name blocks, in a test path too: getenv-secret-default, the sibling of the
    # listed getenv-password-default, is what an alphanumeric getenv default fires.
    repo, base = repo_with(root, "unlisted", {"tests/test_env.py": f'import os\nK = os.getenv("API_TOKEN", "{generic}")\n'})
    done = run("--diff", base, "--gate-policy", str(POLICY), cwd=repo)
    check("an unlisted name rule blocks in a test path", done.returncode == 1 and "BLOCK tests/test_env.py" in done.stdout,
          done.stdout)

    # Unlisted rule, by file name: blocks. A credential store's row has no line, and no entry in the policy.
    repo, base = repo_with(root, "store", {"tests/.netrc": "machine example.invalid\n"})
    plain = run("--diff", base, cwd=repo)
    done = run("--diff", base, "--gate-policy", str(POLICY), cwd=repo)
    check("a rule the policy does not name blocks in a test path", plain.returncode == done.returncode
          and plain.stdout.count("BLOCK") == done.stdout.count("BLOCK"), (plain.stdout, done.stdout))

    # Fail closed.
    repo, base = repo_with(root, "closed", {"tests/test_login.py": f'password = "{password}"\n', "README2.md": "x\n"})
    done = run("--diff", base, "--gate-policy", str(root / "absent.json"), cwd=repo)
    check("a missing policy file blocks", done.returncode == 1 and "BLOCK tests/test_login.py" in done.stdout, done.stdout)
    check("a missing policy file is said out loud", "absent.json not found: every finding blocks" in done.stdout, done.stdout)
    report = json.loads(run("--diff", base, "--gate-policy", str(root / "absent.json"), "--json", cwd=repo).stdout)
    check("--json: a missing policy file is found false", report["gate_policy"]["found"] is False and report["blocking"])

    broken = {"not json": "{", "wrong schema": json.dumps({"rules": {}}),
              "default report": json.dumps({"schema_version": 1, "default": "report", "rules": {}}),
              "bad level": json.dumps({"schema_version": 1, "default": "block", "rules": {
                  "egsecrets:x": {"production": "ignore", "test": "report", "why": "x"}}})}
    for name, body in broken.items():
        path = root / "policy-bad.json"
        path.write_text(body, encoding="utf-8")
        done = run("--diff", base, "--gate-policy", str(path), cwd=repo)
        check(f"a malformed policy exits 2 ({name})", done.returncode == 2 and "could not run" in done.stderr,
              (done.returncode, done.stdout, done.stderr))
        done = run("--diff", base, "--gate-policy", str(path), "--json", cwd=repo)
        check(f"--json: a malformed policy is verdict ERROR ({name})", done.returncode == 2
              and json.loads(done.stdout)["verdict"] == "ERROR", done.stdout)
    clean, base2 = repo_with(root, "clean", {"docs.md": "nothing here\n"})
    done = run("--diff", base2, "--gate-policy", str(path), cwd=clean)
    check("a malformed policy exits 2 even with no finding", done.returncode == 2, done.stdout)
    done = run("--allow", "a.py:1", "--reason", "x", "--gate-policy", str(POLICY), cwd=repo)
    check("--gate-policy with --allow is a usage error", done.returncode == 2 and "only used with a scan" in done.stderr)

    # gate_policy.py is this checkout's own file. A broken or missing one is exit 2.
    copy = root / "copy" / "awbp"
    (copy / "templates" / "ci").mkdir(parents=True)
    shutil.copy2(SCRIPT, copy / "secret_scan.py")
    shutil.copy2(AWBP / "secret-patterns.json", copy / "secret-patterns.json")

    def copied(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-B", str(copy / "secret_scan.py"), *args], cwd=repo, capture_output=True,
                              text=True, encoding="utf-8", errors="replace")
    done = copied("--diff", base, "--gate-policy", str(POLICY))
    check("a missing gate_policy.py exits 2", done.returncode == 2, (done.returncode, done.stdout, done.stderr))
    (copy / "templates" / "ci" / "gate_policy.py").write_text("raise SystemError('broken')\n", encoding="utf-8")
    done = copied("--diff", base, "--gate-policy", str(POLICY))
    check("a gate_policy.py that raises exits 2", done.returncode == 2 and "could not be loaded" in done.stderr, done.stderr)
    done = copied("--diff", base)
    check("without the option a broken gate_policy.py is never read", done.returncode == 1, done.stdout)
    planted = repo / "templates" / "ci"
    planted.mkdir(parents=True)
    (planted / "gate_policy.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    done = run("--diff", base, "--gate-policy", str(POLICY), cwd=repo)
    check("a gate_policy.py in the scanned repository is not the one loaded", "REPORT tests/test_login.py" in done.stdout,
          done.stdout)
    probe = subprocess.run([sys.executable, "-B", "-c", "import sys; sys.path.insert(0, r'" + str(AWBP) + "'); "
                            "import secret_scan; print('eg_gate_policy' in sys.modules, 'gate_policy' in sys.modules)"],
                           capture_output=True, text=True)
    check("importing the module loads no other awbp module", probe.stdout.strip() == "False False", probe.stdout)


def test_apply_gate_policy() -> None:
    """The one place the bar is applied: only the rows it should ask about, and the row stays whole."""
    policy = {"schema_version": 1, "default": "block", "rules": {
        "egsecrets:*": {"production": "report", "test": "report", "why": "a fictional wide row"}}}
    rows = [{"path": "src/a.py", "line": 1, "pattern": "secret-name-assignment", "kind": "secret", "severity": "block",
             "fingerprint": "f"},
            {"path": "tests/data.csv", "line": 2, "pattern": "pesel", "kind": "personal-data", "severity": "block",
             "fingerprint": "g"},
            {"path": "src/b.py", "line": 3, "pattern": "user-home-path", "kind": "personal-data", "severity": "block",
             "fingerprint": "h"}]
    result = scan.ScanResult(blocking=[dict(r) for r in rows], problems=["an allowlist problem"])
    scan.apply_gate_policy(result, gp, policy)
    check("personal data keeps its own logic even under a wide policy row",
          [r["pattern"] for r in result.blocking] == ["pesel"], result.blocking)
    check("secrets and user-home-path are asked", [r["pattern"] for r in result.reported]
          == ["secret-name-assignment", "user-home-path"], result.reported)
    check("a reported row keeps path, line and fingerprint", result.reported[0]["fingerprint"] == "f"
          and result.reported[0]["line"] == 1 and result.reported[0]["severity"] == "report")
    check("problems are not touched", result.problems == ["an allowlist problem"])
    empty = scan.ScanResult(blocking=[dict(rows[0])])
    scan.apply_gate_policy(empty, gp, {"default": "block", "rules": {}})
    check("the empty policy moves nothing", len(empty.blocking) == 1 and not empty.reported)


def toml_block() -> dict:
    text = (CI / "eg-required.yml").read_text(encoding="utf-8")
    body = text.split("<<'TOML'\n", 1)[1].split("TOML\n", 1)[0]
    return tomllib.loads("\n".join(line[10:] for line in body.splitlines()))


def expand(pattern: str) -> list[str]:
    """The tokens of a regex, so two statements of one rule can be compared, not only sampled."""
    return re.findall(r"\(\?:|\[[^\]]+\]|\\.|\.\+|\||\)|[^()|\[\\.]+", pattern)


def test_gitleaks_regexes() -> None:
    config = toml_block()
    test_rule, digest_rule = config["allowlists"]
    check("both exceptions act on generic-api-key alone", test_rule["targetRules"] == digest_rule["targetRules"]
          == ["generic-api-key"])
    regex = test_rule["paths"][0]
    compiled = re.compile(regex)

    # The same statement: TEST_FILE's tokens, with .+ written [^/]+ because the regex reads a whole path.
    flat = re.sub(r"\s+", "", gp.TEST_FILE.pattern).replace("(?ix)", "")
    flat = flat[flat.index("^") + 1:flat.rindex("$")]
    inside = regex[regex.index("|(?:") + 1:regex.rindex("$)")]
    check("the regex states TEST_FILE, token for token", expand(flat) == expand(inside.replace("[^/]+", ".+")),
          (expand(flat), expand(inside)))
    check("no part of the regex can cross a folder", ".+" not in regex and ".*" not in regex, regex[:60])
    check("the regex names exactly TEST_DIR_NAMES",
          re.search(r"\(\?:\(\?:([^()]+)\)/", regex).group(1).split("|") == list(gp.TEST_DIR_NAMES), regex[:60])

    # Agreement on a corpus: every real test path shape, and production paths that look like tests.
    corpus = ["backend/tests/skill_library_fixture.py", "backend/tests/test_universe_attribution.py",
              "capabilities/evaluations/test/amend.test.mjs", "capabilities/evaluations/test/fixtures/phase0/build.mjs",
              "tests/unit/plan/fixtures/pl1/regen-02.json", "tests/unit/kernel/test_api_intents.py",
              "tests/signal_chat/test_systemd_lifecycle.py", "src/latest.py", "contest/a.py", "attest/a.py", "src/test.py",
              "src/testing.py", "src/a.test.go", "src/FooTest.py", "testdata/a.py", "specs/a.rb", "tests.py", "a.feature.md",
              "src/test_a.go", "src/a_test.java", "src/spec.rb", "__tests__.js", "tester/a.py", "src/a.t.txt", "./tests/a.py",
              "hermes_intelligence/data_integration/acled/spider.py", ".github/workflows/eg-ci.yml", "Tests/A.PY",
              "testing/a.js", "src/test_helpers/a.ts", "test_utils/x/a.py", "a_test/b.go", "a.test/b.js", "FooTest/b.java"]
    for name in ("test_a", "a_test", "testa", "a.test", "a-spec", "a_tests", "a.specs", "a_spec", "FooTest", "FooTests",
                 "FooSpec", "foo", "attest", "latest", "Test_A", "A_TEST"):
        for suffix in ("py", "rb", "lua", "go", "dart", "ex", "exs", "rs", "ts", "js", "jsx", "tsx", "mjs", "cjs", "php",
                       "java", "kt", "kts", "cs", "scala", "groovy", "swift", "t", "feature", "json", "md", "PY", "Go"):
            corpus += [f"{name}.{suffix}", f"src/deep/{name}.{suffix}"]
    for folder in (*gp.TEST_DIR_NAMES, "TESTS", "Spec", "src/tests", "a/__tests__/b", "testing", "mytests", "tests2"):
        corpus += [f"{folder}/a.py", f"{folder}/data.json", f"{folder}/noext"]
    disagree = [p for p in corpus if bool(compiled.search(p)) != (gp.path_class(p) == "test")]
    check(f"the regex and path_class agree on {len(corpus)} paths", not disagree and len(corpus) > 900, disagree[:10])
    both = {bool(compiled.search(p)) for p in corpus}
    check("the corpus holds both classes", both == {True, False})

    line = re.compile(digest_rule["regexes"][0])
    value = digest("line")
    for text in (f'  "capabilities/public/lib/api.mjs": "{value}"', f'  "app/auth/keys.py": "{value}",',
                 f"  app/api/token.py: {value}", f"  'app/api/key.py': '{value}'", f'"a/(auth)/[id].tsx": "{value}"'):
        check(f"the line rule clears a digest under a path: {text[:24]}", line.search(text))
    for text in (f'"api_key": "{value}"', f'"auth.token": "{value}"', f'"secrets/api_key": "{value}"', f"token: {value}",
                 f'"README.md": "{value}"', f'"app/auth/keys.py": "{value[:63]}"', f'"a/b.py": "{mixed("n", 63)}z"',
                 f'x = "a/b.py"; api_key = "{value}"', f'"a/b.py": "{value}", "api_key": "{value}"',
                 f'{{"token": "x", "a/b.py": "{value}",'):
        check(f"the line rule leaves it to gitleaks: {text[:24]}", not line.search(text))
    # The only keys the line rule clears and the Earned Green scan does not: a credential word as the suffix. That
    # scan still blocks them, which is why this one is safe to leave to it.
    check("a credential word as a suffix passes gitleaks' line rule and still blocks in Earned Green's scan",
          line.search(f'"config/db.password": "{value}"')
          and findings(json.dumps({"config/db.password": value}), "a/s.json")[0])


def workflow_step(step: str, until: str) -> str:
    text = (CI / "eg-required.yml").read_text(encoding="utf-8")
    start = text.index(step)
    return text[start:text.index(until, start)]


def test_workflow() -> None:
    template = (CI / "eg-required.yml").read_bytes()
    check("the repository's own workflow is the template",
          (AWBP.parent / ".github" / "workflows" / "eg-required.yml").read_bytes() == template)
    step = workflow_step("id: egsecrets", "name: Test integrity")
    check("EGSECRETS passes the policy from Earned Green's own checkout", "--gate-policy .eg/awbp/templates/ci/gate-policy.json"
          in step and '"${policy[@]}"' in step)
    check("EGSECRETS only passes it when that checkout has gate_policy.py",
          "if [ -f .eg/awbp/templates/ci/gate_policy.py ]; then policy=(" in step)
    check("the policy never comes from the change", ".earned-green/ci/gate-policy" not in step)
    step = workflow_step("name: Secret scan (gitleaks", "# The dependency audit")
    check("the gate result is the exit code, not the visible pass", step.rstrip().endswith('exit "$code"')
          and step.count("|| code=$?") == 2 and step.count("--exit-code 0") == 2)
    check("the visible pass redacts too", step.count("--redact --no-banner --log-level error --exit-code 0") == 2)

    # The REPORT printer, as written in the workflow, on the two report files.
    script = step.split("<<'PY'", 1)[1].split("\n", 1)[1].split("PY\n", 1)[0]
    script = "\n".join(line[10:] for line in script.splitlines())
    with tempfile.TemporaryDirectory() as temp:
        gate, seen = Path(temp) / "gate.json", Path(temp) / "all.json"
        blocker = {"Fingerprint": "c:src/a.py:generic-api-key:1", "File": "src/a.py", "StartLine": 1, "RuleID": "generic-api-key"}
        demoted = {"Fingerprint": "c:tests/a.py:generic-api-key:4", "File": "tests/a.py", "StartLine": 4, "RuleID": "generic-api-key"}
        gate.write_text(json.dumps([blocker]), encoding="utf-8")
        seen.write_text(json.dumps([blocker, demoted]), encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", "-c", script, str(gate), str(seen)], capture_output=True, text=True)
        check("a finding only the visible pass has is a REPORT row, a blocker is not repeated",
              done.stdout.strip() == "REPORT tests/a.py: line 4: generic-api-key (c:tests/a.py:generic-api-key:4)",
              (done.stdout, done.stderr))
        gate.write_text("null", encoding="utf-8")
        seen.write_text("[]", encoding="utf-8")
        done = subprocess.run([sys.executable, "-B", "-c", script, str(gate), str(seen)], capture_output=True, text=True)
        check("an empty report prints nothing and does not fail", done.returncode == 0 and not done.stdout, done.stderr)


def main() -> int:
    root = Path(tempfile.mkdtemp(prefix="awbp-secret-gate-"))
    for name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "EG_HOME_PATHS"):
        os.environ.pop(name, None)
    try:
        test_digest_under_a_file_path()
        test_digest_in_a_diff(root)
        test_gate_policy_cli(root)
        test_apply_gate_policy()
        test_gitleaks_regexes()
        test_workflow()
    finally:
        shutil.rmtree(root, ignore_errors=True)
    print(f"{PASSED} passed, {FAILED} failed")
    return 1 if FAILED else 0


if __name__ == "__main__":
    raise SystemExit(main())
