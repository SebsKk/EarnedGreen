#!/usr/bin/env python3
"""T3: block only on NEW high findings, that is high findings on lines the change added.

Shipped by Earned Green (awbp/templates/ci); copied to .earned-green/ci/ in a product
repository and run by the eg-required workflow after Semgrep and Bandit. Standard library only.

    python -B sast_gate.py --base <ref> [--semgrep semgrep.json] [--bandit bandit.json]

High means: Semgrep severity ERROR (or HIGH, CRITICAL in newer output); Bandit severity HIGH
with confidence MEDIUM or HIGH. Every other finding is printed as a NOTE line, never blocking:
new findings below high first, then existing high, then existing below high, at most NOTE_LIMIT
lines with a count of the rest (the scanner JSON lists every one). Why: at least 76 percent of warnings in vulnerable
functions were irrelevant (ISSTA 2024), so the gate looks at what the change wrote.

One finding per weakness and place: findings of any rule or scanner with the same CWE on overlapping lines of one
file are one finding, high if any of them is, naming every rule (Semgrep and Bandit often report the same SQL string).

Injection findings (CWE-77, 78, 89, 94, 95) in Python block only when the gate cannot prove the string is built from
code constants. It reads the flagged statement, takes every value formatted into a string there (f-string, %,
+, .format, join), and follows each to where it is set: a literal, a module constant set once from constants, a
local set only from constants, a loop over the keys or items of a literal collection, or a parameter whose every
call in the repository passes constants. When every value is proved constant, the finding is reported as a NOTE
saying so; anything not proved (an attribute, a call result, an import, a value from a caller that passes anything
else, a statement the gate cannot read) keeps it blocking. Other languages and other weaknesses are unchanged.

Suppressions: an added line with `nosec` or `nosemgrep` blocks unless the same line also
carries `eg-reason: <why>`, for example
    subprocess.run(cmd, shell=True)  # nosec B602  # eg-reason: cmd is a fixed literal list

What it cannot see: a new finding on an unchanged line caused by a change elsewhere (for
example new tainted input reaching an old sink), findings of rules not in the configs, and
anything when no base commit is known (first push): then it reports and does not block.
"""
from __future__ import annotations

import argparse
import ast
import json
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True

HUNK = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@")
# The words are split in this source so that the gate, installed into a repository, does not flag its own line.
SUPPRESS = re.compile(r"(#|//).*\b(nos" r"ec|nosem" r"grep)\b", re.I)
CODE_SUFFIXES = (".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")
REASON = re.compile(r"eg-reason:\s*\S.{5,}", re.I)
SEMGREP_HIGH = {"ERROR", "HIGH", "CRITICAL"}
BANDIT_CONFIDENT = {"MEDIUM", "HIGH"}
NOTE_LIMIT = 50  # NOTE lines printed per run; the rest are counted (F-139b: no finding goes unlisted)
# Weaknesses where a string is handed to an interpreter (SQL, a shell, Python itself): a string built only from code
# constants cannot carry outside input, so the gate may prove such a finding harmless (see provenance below).
INJECTION_CWES = {"CWE-77", "CWE-78", "CWE-89", "CWE-94", "CWE-95"}
CWE_ID = re.compile(r"CWE-\d+")
MAX_DEPTH = 4  # caller hops followed when proving a parameter constant


def norm(path: str) -> str:
    p = path.replace("\\", "/")
    while p.startswith("./"):
        p = p[2:]
    return p


def added_lines(root: Path, base: str) -> tuple[dict[str, set[int]], dict[tuple[str, int], str]]:
    out = subprocess.run(["git", "diff", "--unified=0", "--no-color", "--no-ext-diff", base, "HEAD"],
                         cwd=root, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if out.returncode != 0:
        raise SystemExit(f"sast gate: git diff against {base!r} failed: {out.stderr.strip()}")
    return parse_diff(out.stdout)


def parse_diff(diff: str) -> tuple[dict[str, set[int]], dict[tuple[str, int], str]]:
    lines: dict[str, set[int]] = {}
    text: dict[tuple[str, int], str] = {}
    current, next_line = None, 0
    for row in diff.splitlines():
        if row.startswith("+++ "):
            target = row[4:].strip()
            current = None if target == "/dev/null" else norm(target[2:] if target.startswith("b/") else target)
            continue
        m = HUNK.match(row)
        if m:
            next_line = int(m.group(1))
            continue
        if current and row.startswith("+") and not row.startswith("+++"):
            lines.setdefault(current, set()).add(next_line)
            text[(current, next_line)] = row[1:]
            next_line += 1
    return lines, text


def load(path: str | None, tool: str) -> dict | None:
    if not path:
        return None
    p = Path(path)
    if not p.is_file():
        raise SystemExit(f"sast gate: {tool} output {path} is missing; the scanner did not run")
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise SystemExit(f"sast gate: {tool} output {path} is not JSON: {exc}")



def semgrep_report_errors(data: object, scanner_exit: int | None) -> list[str]:
    """Reject an unusable report or a failed scan, while preserving per file coverage warnings."""
    if not isinstance(data, dict) or any(not isinstance(data.get(k), list) for k in ("results", "errors")):
        return ["Semgrep report must contain results and errors arrays"]
    if any(not isinstance(row, dict) for k in ("results", "errors") for row in data[k]):
        return ["Semgrep report contains a malformed result or error entry"]
    for row in data["results"]:
        extra, start, end = row.get("extra"), row.get("start"), row.get("end")
        if (not all(isinstance(row.get(k), str) and row[k].strip() for k in ("check_id", "path"))
                or not isinstance(extra, dict) or not isinstance(extra.get("severity"), str)
                or extra["severity"] not in
                {"INFO", "WARNING", "ERROR", "LOW", "MEDIUM", "HIGH", "CRITICAL"}
                or not all(isinstance(pos, dict) and type(pos.get("line")) is int and pos["line"] > 0
                           for pos in (start, end)) or end["line"] < start["line"]):
            return ["Semgrep report contains a malformed result location or severity"]
        meta = extra.get("metadata")
        if meta is not None and not isinstance(meta, dict):
            return ["Semgrep report contains malformed result metadata"]
        cwe = (meta or {}).get("cwe")
        if cwe is not None and not isinstance(cwe, str) and not (
                isinstance(cwe, list) and all(isinstance(item, str) for item in cwe)):
            return ["Semgrep report contains malformed result CWE metadata"]
    errors = []
    for row in data["errors"]:
        path = row.get("path")
        if not isinstance(path, str) or not path.strip():
            errors.append("Semgrep reported a global scanner error")
    # Exit 3 can accompany errors in scanned files. Other failures cannot prove a completed scan.
    if scanner_exit not in (None, 0) and (scanner_exit != 3 or not data["errors"]):
        errors.append(f"Semgrep scanner exit {scanner_exit}")
    return errors


def semgrep_findings(data: dict | None) -> list[dict]:
    rows = []
    for r in (data or {}).get("results", []):
        extra = r.get("extra", {})
        meta = extra.get("metadata") or {}
        cwe = meta.get("cwe")
        rows.append({"tool": "semgrep", "rule": r.get("check_id", "?"), "path": norm(r.get("path", "")),
                     "start": int(r.get("start", {}).get("line", 0)), "end": int(r.get("end", {}).get("line", 0)),
                     "high": str(extra.get("severity", "")).upper() in SEMGREP_HIGH,
                     "cwe": cwe if isinstance(cwe, str) else ",".join(cwe or []),
                     "message": " ".join(str(extra.get("message", "")).split())[:200]})
    return rows


def semgrep_unverified(data: dict | None) -> list[str]:
    """Files Semgrep did not finish (a timeout or another per file error): their rules did not run, so a missing
    finding there proves nothing. Reported as unverified, never counted as clean."""
    rows = []
    for e in (data or {}).get("errors", []):
        kind = e.get("type")
        kind = kind[0] if isinstance(kind, list) and kind else kind
        path = e.get("path") or ""
        if path:
            rows.append(f"{norm(path)} [{kind or 'error'}]")
    return sorted(set(rows))


def bandit_report_errors(data: object, scanner_exit: int | None) -> list[str]:
    """Validate the pinned scanner report before treating it as completed coverage."""
    if not isinstance(data, dict) or any(not isinstance(data.get(k), list) for k in ("results", "errors")):
        return ["Bandit report must contain results and errors arrays"]
    if any(not isinstance(row, dict) for k in ("results", "errors") for row in data[k]):
        return ["Bandit report contains a malformed result or error entry"]
    for row in data["results"]:
        line, rng = row.get("line_number"), row.get("line_range")
        if (not isinstance(row.get("filename"), str) or not row["filename"].strip()
                or not isinstance(row.get("test_id"), str) or not row["test_id"].strip()
                or type(line) is not int or line <= 0
                or row.get("issue_severity") not in ("LOW", "MEDIUM", "HIGH", "UNDEFINED")
                or row.get("issue_confidence") not in ("LOW", "MEDIUM", "HIGH", "UNDEFINED")
                or not isinstance(row.get("issue_text"), str)
                or (rng is not None and (not isinstance(rng, list)
                    or any(type(n) is not int or n <= 0 for n in rng)))):
            return ["Bandit report contains a malformed result location or severity"]
        cwe = row.get("issue_cwe")
        if cwe is not None and (not isinstance(cwe, dict)
                or (cwe.get("id") is not None and type(cwe["id"]) is not int)):
            return ["Bandit report contains malformed result CWE metadata"]
    errors = []
    for row in data["errors"]:
        if not isinstance(row.get("filename"), str) or not row["filename"].strip():
            errors.append("Bandit reported a global scanner error")
    if scanner_exit not in (None, 0, 1):
        errors.append(f"Bandit scanner exit {scanner_exit}")
    if scanner_exit == 1 and not data["results"]:
        errors.append("Bandit finding exit without findings")
    return errors


def bandit_findings(data: dict | None) -> list[dict]:
    rows = []
    for r in (data or {}).get("results", []):
        rng = r.get("line_range") or [r.get("line_number", 0)]
        cwe = (r.get("issue_cwe") or {}).get("id")
        rows.append({"tool": "bandit", "rule": r.get("test_id", "?"), "path": norm(r.get("filename", "")),
                     "start": int(min(rng)), "end": int(max(rng)),
                     "high": r.get("issue_severity") == "HIGH" and r.get("issue_confidence") in BANDIT_CONFIDENT,
                     "cwe": f"CWE-{cwe}" if cwe else "", "message": str(r.get("issue_text", ""))[:200]})
    return rows


def cwe_ids(cwe: str) -> set[str]:
    return set(CWE_ID.findall(cwe or ""))


def merge(findings: list[dict]) -> list[dict]:
    """One finding per weakness and place: rows of one file sharing a CWE id on overlapping line ranges become one,
    high if any is, with every tool and rule named. Rows without a CWE stay as they are."""
    out: list[dict] = []
    for f in sorted(findings, key=lambda r: (r["path"], r["start"], r["end"], r["tool"], r["rule"])):
        ids = cwe_ids(f["cwe"])
        into = next((g for g in out if ids and g["path"] == f["path"] and ids & cwe_ids(g["cwe"])
                     and f["start"] <= g["end"] and g["start"] <= f["end"]), None)
        if into is None:
            out.append({**f, "rules": [f"{f['tool']} {f['rule']}"]})
            continue
        into["start"], into["end"] = min(into["start"], f["start"]), max(into["end"], f["end"])
        if f["high"] and not into["high"]:
            into["message"] = f["message"]  # the line reads as its most severe finding
        into["high"] = into["high"] or f["high"]
        into["cwe"] = ",".join(sorted(cwe_ids(into["cwe"]) | ids))
        if f"{f['tool']} {f['rule']}" not in into["rules"]:
            into["rules"].append(f"{f['tool']} {f['rule']}")
    return out


# --- Provenance of injection findings ---------------------------------------------------------------------------
class _Repo:
    """Parsed Python files of the repository, read on demand (a parameter's callers are looked up by name)."""

    def __init__(self, root: Path):
        self.root, self.trees, self._files = root, {}, None

    def tree(self, rel: str):
        if rel not in self.trees:
            try:
                self.trees[rel] = ast.parse((self.root / rel).read_text(encoding="utf-8"), filename=rel)
            except (OSError, SyntaxError, ValueError, UnicodeDecodeError):
                self.trees[rel] = None
            if self.trees[rel] is not None:
                for parent in ast.walk(self.trees[rel]):
                    for child in ast.iter_child_nodes(parent):
                        child._eg_parent = parent  # noqa: SLF001
        return self.trees[rel]

    def files(self) -> list[str]:
        if self._files is None:
            out = subprocess.run(["git", "ls-files", "-z", "--", "*.py"], cwd=self.root, capture_output=True)
            self._files = [norm(f) for f in out.stdout.decode("utf-8", "replace").split("\0") if f] \
                if out.returncode == 0 else []
        return self._files


def _scope(node):
    """The innermost function around a node, or the module."""
    n = getattr(node, "_eg_parent", None)
    while n is not None and not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
        n = getattr(n, "_eg_parent", None)
    return n


def _in_scope(scope, node) -> bool:
    return _scope(node) is scope



def _formatted(stmt) -> list:
    """Every value formatted into a string in this statement; None when the statement builds no string we can read
    (then nothing is proved)."""
    values = []
    for n in ast.walk(stmt):
        if isinstance(n, ast.JoinedStr):
            values += [v.value for v in n.values if isinstance(v, ast.FormattedValue)]
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod) and isinstance(n.left, (ast.Constant, ast.JoinedStr)) \
                and isinstance(getattr(n.left, "value", ""), str):
            values += list(n.right.elts) if isinstance(n.right, ast.Tuple) else [n.right]
        elif isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
            values += [side for side in (n.left, n.right) if not isinstance(side, (ast.BinOp, ast.JoinedStr))]
        elif isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("format", "join") \
                and isinstance(n.func.value, ast.Constant) and isinstance(n.func.value.value, str):
            values += list(n.args) + [k.value for k in n.keywords]
    return values


class _Proof:
    def __init__(self, repo: _Repo):
        self.repo, self.why = repo, []

    def const(self, node, rel: str, depth: int = 0, seen=frozenset()) -> bool:
        """True only when this expression can only ever hold a value written in the code."""
        if isinstance(node, ast.Constant):
            return True
        if isinstance(node, ast.JoinedStr):
            return all(self.const(v.value, rel, depth, seen) for v in node.values if isinstance(v, ast.FormattedValue))
        if isinstance(node, ast.FormattedValue):
            return self.const(node.value, rel, depth, seen)
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return all(self.const(e, rel, depth, seen) for e in node.elts)
        if isinstance(node, ast.Dict):
            return all(k is not None and self.const(k, rel, depth, seen) and self.const(v, rel, depth, seen)
                       for k, v in zip(node.keys, node.values))
        if isinstance(node, ast.BinOp):
            return self.const(node.left, rel, depth, seen) and self.const(node.right, rel, depth, seen)
        if isinstance(node, ast.IfExp):
            return self.const(node.body, rel, depth, seen) and self.const(node.orelse, rel, depth, seen)
        if isinstance(node, ast.Name):
            return self.name(node, rel, depth, seen)
        return False  # attributes, calls, subscripts, comprehensions: not proved

    def name(self, node: ast.Name, rel: str, depth: int, seen) -> bool:
        key = (rel, id(node))
        if key in seen:
            return False
        seen = seen | {key}
        scope = _scope(node)
        if isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef)):
            if any(isinstance(n, (ast.Global, ast.Nonlocal)) and node.id in n.names for n in ast.walk(scope)):
                return False
            params = [a.arg for a in scope.args.posonlyargs + scope.args.args + scope.args.kwonlyargs]
            if node.id in params:
                return self.parameter(scope, node.id, rel, depth, seen)
            binds = self.bindings(scope, node.id)
            if binds:
                return all(self.bound(b, node.id, rel, depth, seen) for b in binds)
            scope = self.repo.tree(rel)  # not set here: the module's name
        binds = self.bindings(scope, node.id) if scope is not None else []
        if len(binds) != 1 or not isinstance(binds[0], (ast.Assign, ast.AnnAssign)):
            return False  # unset, imported, set more than once, or by a loop or with: not a constant
        tree = self.repo.tree(rel)
        if any(isinstance(n, ast.Global) and node.id in n.names for n in ast.walk(tree)):
            return False  # some function rebinds it
        ok = self.bound(binds[0], node.id, rel, depth, seen)
        if ok:
            self.why.append(f"{node.id} is a module constant")
        return ok

    def bindings(self, scope, name: str) -> list:
        out = []
        for n in ast.walk(scope):
            if n is not scope and isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if not _in_scope(scope, n) and not (scope is n):
                continue
            if isinstance(n, ast.Assign) and any(name in _targets(t) for t in n.targets):
                out.append(n)
            elif isinstance(n, (ast.AnnAssign, ast.AugAssign)) and name in _targets(n.target):
                out.append(n)
            elif isinstance(n, (ast.For, ast.AsyncFor)) and name in _targets(n.target):  # not comprehensions: own scope
                out.append(n)
            elif isinstance(n, (ast.With, ast.AsyncWith)) and any(i.optional_vars is not None
                                                                     and name in _targets(i.optional_vars) for i in n.items):
                out.append(n)
            elif isinstance(n, (ast.Import, ast.ImportFrom)) and any((a.asname or a.name.split(".")[0]) == name
                                                                       for a in n.names):
                out.append(n)
            elif isinstance(n, ast.NamedExpr) and n.target.id == name:
                out.append(n)
        return out

    def bound(self, b, name: str, rel: str, depth: int, seen) -> bool:
        if isinstance(b, ast.Assign) and len(b.targets) == 1 and isinstance(b.targets[0], ast.Name):
            return self.const(b.value, rel, depth, seen)
        if isinstance(b, ast.AnnAssign) and b.value is not None and isinstance(b.target, ast.Name):
            return self.const(b.value, rel, depth, seen)
        if isinstance(b, (ast.For, ast.AsyncFor)):
            ok = self.loop(b.target, b.iter, name, rel, depth, seen)
            if ok:
                self.why.append(f"{name} loops over a literal collection")
            return ok
        return False  # tuple unpacking from a value, augmented assignment, with, walrus, comprehension

    def loop(self, target, it, name: str, rel: str, depth: int, seen) -> bool:
        """A loop variable is constant when it takes the literal keys (or values) of a collection written in code."""
        source, part = it, "all"
        if isinstance(it, ast.Call) and isinstance(it.func, ast.Attribute) and not it.args \
                and it.func.attr in ("items", "keys", "values"):
            source, part = it.func.value, it.func.attr
        coll = self.literal(source, rel, depth, seen)
        if coll is None:
            return False
        if isinstance(coll, ast.Dict):
            keys = [k for k in coll.keys if k is not None]
            if len(keys) != len(coll.keys):
                return False
            if part in ("all", "keys"):
                return isinstance(target, ast.Name) and all(self.const(k, rel, depth, seen) for k in keys)
            if part == "values":
                return isinstance(target, ast.Name) and all(self.const(v, rel, depth, seen) for v in coll.values)
            if isinstance(target, ast.Tuple) and len(target.elts) == 2:  # items(): (key, value)
                k, v = target.elts
                if isinstance(k, ast.Name) and k.id == name:
                    return all(self.const(x, rel, depth, seen) for x in keys)
                if isinstance(v, ast.Name) and v.id == name:
                    return all(self.const(x, rel, depth, seen) for x in coll.values)
            return False
        if part != "all" or not isinstance(target, ast.Name):
            return False
        return all(self.const(e, rel, depth, seen) for e in coll.elts)

    def literal(self, node, rel: str, depth: int, seen):
        """The literal collection a name or expression stands for, when it is set once to one."""
        if isinstance(node, (ast.Dict, ast.List, ast.Tuple, ast.Set)):
            return node
        if not isinstance(node, ast.Name):
            return None
        scope = _scope(node)
        for where in (scope, self.repo.tree(rel)):
            if where is None:
                continue
            binds = self.bindings(where, node.id)
            if binds:
                if len(binds) == 1 and isinstance(binds[0], ast.Assign) and len(binds[0].targets) == 1 \
                        and isinstance(binds[0].value, (ast.Dict, ast.List, ast.Tuple, ast.Set)) \
                        and not self.mutated(where, node.id):
                    return binds[0].value
                return None
        return None

    @staticmethod
    def mutated(scope, name: str) -> bool:
        """The collection is changed in place somewhere (x[k] = ..., x.update(...), x.append(...) ...)."""
        for n in ast.walk(scope):
            if isinstance(n, (ast.Assign, ast.AugAssign, ast.AnnAssign, ast.Delete)):
                targets = n.targets if isinstance(n, (ast.Assign, ast.Delete)) else [n.target]
                if any(isinstance(t, ast.Subscript) and isinstance(t.value, ast.Name) and t.value.id == name
                       for t in targets):
                    return True
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                    and n.func.value.id == name and n.func.attr in ("update", "append", "extend", "insert", "add",
                                                                    "setdefault", "pop", "popitem", "clear", "remove"):
                return True
        return False

    def parameter(self, fn, name: str, rel: str, depth: int, seen) -> bool:
        """A parameter is constant when the function is called at least once and every call in the repository
        passes a constant for it (positional or keyword), and the function is never used as a value."""
        if depth >= MAX_DEPTH or isinstance(getattr(fn, "_eg_parent", None), ast.ClassDef):
            return False  # methods: the receiver decides which function runs; not followed
        args = fn.args.posonlyargs + fn.args.args
        index = next((i for i, a in enumerate(args) if a.arg == name), None)
        if fn.args.vararg or fn.args.kwarg:
            return False
        calls, word = 0, fn.name
        module = rel[:-3].replace("/", ".")
        module = module[: -len(".__init__")] if module.endswith(".__init__") else module
        for other in self.repo.files():
            try:
                if word not in (self.repo.root / other).read_text(encoding="utf-8", errors="replace"):
                    continue
            except OSError:
                continue
            tree = self.repo.tree(other)
            if tree is None:
                return False
            # Where this function can be named: its own module, and modules that import it or its module. A name
            # elsewhere is another object (a variable called the same), not this function.
            imports_fn = imports_module = other == rel
            for n in ast.walk(tree):
                if isinstance(n, ast.ImportFrom) and n.module:
                    src = n.module
                    if module == src or module.endswith("." + src):  # absolute, or relative (from .engine import)
                        if any(a.name == word for a in n.names):
                            if any(a.name == word and a.asname not in (None, word) for a in n.names):
                                return False  # imported under another name: not followed
                            imports_fn = True
                    if any(a.name == "*" for a in n.names) and (module == src or module.endswith("." + src)):
                        return False
                    if any(module == f"{src}.{a.name}" or module.endswith(f".{src}.{a.name}") for a in n.names):
                        imports_module = True
                elif isinstance(n, ast.Import) and any(module == a.name or module.endswith("." + a.name)
                                                       for a in n.names):
                    imports_module = True
            if not (imports_fn or imports_module):
                continue
            for n in ast.walk(tree):
                if imports_module and not imports_fn and isinstance(n, ast.Attribute) and n.attr == word:
                    return False  # module.fn(...): not followed, so not proved
                if not imports_fn:
                    continue
                if isinstance(n, ast.Name) and n.id == word and not isinstance(n.ctx, ast.Store):
                    parent = getattr(n, "_eg_parent", None)
                    if not (isinstance(parent, ast.Call) and parent.func is n):
                        return False  # used as a value (a callback, a mapping): its callers are unknown
                    if any(isinstance(a, ast.Starred) for a in parent.args) or any(k.arg is None for k in parent.keywords):
                        return False
                    value = next((k.value for k in parent.keywords if k.arg == name), None)
                    if value is None and index is not None and index < len(parent.args):
                        value = parent.args[index]
                    if value is None:
                        default = self.default(fn, name)
                        if default is None:
                            return False
                        value = default
                    if not self.const(value, other, depth + 1, seen):
                        return False
                    calls += 1
        if calls:
            self.why.append(f"{name} is passed only constants by the {calls} call(s) of {word}()")
        return calls > 0

    @staticmethod
    def default(fn, name: str):
        pos = fn.args.posonlyargs + fn.args.args
        defaults = dict(zip([a.arg for a in pos][len(pos) - len(fn.args.defaults):], fn.args.defaults))
        defaults.update({a.arg: d for a, d in zip(fn.args.kwonlyargs, fn.args.kw_defaults) if d is not None})
        return defaults.get(name)


def _targets(t) -> set[str]:
    if isinstance(t, ast.Name):
        return {t.id}
    if isinstance(t, (ast.Tuple, ast.List)):
        return set().union(*(_targets(e) for e in t.elts)) if t.elts else set()
    if isinstance(t, ast.Starred):
        return _targets(t.value)
    return set()


def constants_only(f: dict, repo: _Repo) -> str | None:
    """Why this injection finding's string is built only from code constants, or None when that is not proved."""
    if not (cwe_ids(f["cwe"]) & INJECTION_CWES) or not f["path"].endswith(".py"):
        return None
    tree = repo.tree(f["path"])
    if tree is None:
        return None
    stmts = [n for n in ast.walk(tree) if isinstance(n, ast.stmt)
             and not isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.If, ast.For, ast.While,
                                    ast.With, ast.Try, ast.AsyncFor, ast.AsyncWith))
             and n.lineno <= f["end"] and f["start"] <= (n.end_lineno or n.lineno)]
    if not stmts:
        return None
    values = []
    for stmt in stmts:
        found = _formatted(stmt)
        if not found:
            # No string built here: the statement hands over a string held in a name (text(sql), execute(query)).
            # The first argument of each call is that string; it must be proved like a formatted value.
            found = [n.args[0] for n in ast.walk(stmt) if isinstance(n, ast.Call) and n.args
                     and isinstance(n.args[0], ast.Name)]
        values += found
    if not values:
        return None
    proof = _Proof(repo)
    if not all(proof.const(v, f["path"]) for v in values):
        return None
    reasons = list(dict.fromkeys(proof.why)) or ["every formatted value is a literal"]
    return "; ".join(reasons)


def judge(findings: list[dict], added: dict[str, set[int]], text: dict[tuple[str, int], str],
          have_base: bool, root: Path | None = None) -> tuple[list[str], list[str]]:
    blocks, notes = [], []
    repo = _Repo(root or Path("."))
    for f in merge(findings):
        lines = added.get(f["path"], set())
        new = any(n in lines for n in range(f["start"], max(f["start"], f["end"]) + 1))
        rules = "; ".join(f.get("rules") or [f"{f['tool']} {f['rule']}"])
        label = f"{f['path']}:{f['start']} [{rules}{' ' + f['cwe'] if f['cwe'] else ''}] {f['message']}"
        proved = constants_only(f, repo) if f["high"] and new and have_base else None
        if proved:
            notes.append((0, f"new high, built only from code constants ({proved}) " + label))
        elif f["high"] and new and have_base:
            blocks.append(label)
        elif new:
            notes.append((0, "new medium " + label))
        elif f["high"]:
            notes.append((1, "existing high " + label))
        else:
            notes.append((2, "existing below high " + label))
    for (path, line), content in sorted(text.items()):
        if path.endswith(CODE_SUFFIXES) and SUPPRESS.search(content) and not REASON.search(content):
            blocks.append(f"{path}:{line} [suppression] nosec or nosemgrep added without 'eg-reason: <why>'")
    return blocks, [note for _, note in sorted(notes, key=lambda row: row[0])]


def annotate(level: str, label: str) -> None:
    if os.environ.get("GITHUB_ACTIONS") == "true":
        loc, _, msg = label.partition(" ")
        path, _, line = loc.rpartition(":")
        print(f"::{level} file={path},line={line}::{msg}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Block on new high SAST findings only.")
    ap.add_argument("--root", default=".")
    ap.add_argument("--base", default="", help="base commit; empty means report only")
    ap.add_argument("--semgrep", help="semgrep --json output file")
    ap.add_argument("--bandit", help="bandit -f json output file")
    ap.add_argument("--semgrep-exit", type=int, help="Semgrep process exit code")
    ap.add_argument("--bandit-exit", type=int, help="Bandit process exit code")
    a = ap.parse_args(argv)
    root = Path(a.root).resolve()
    semgrep = load(a.semgrep, "semgrep")
    scanner_errors = semgrep_report_errors(semgrep, a.semgrep_exit) if a.semgrep else []
    if a.semgrep_exit is not None and not a.semgrep:
        scanner_errors.append("Semgrep scanner exit supplied without a report")
    if scanner_errors:
        for error in scanner_errors:
            print("UNVERIFIED " + error)
        print("sast gate: Semgrep scan failed; coverage is unverified")
        return 1
    bandit = load(a.bandit, "bandit")
    bandit_errors = bandit_report_errors(bandit, a.bandit_exit) if a.bandit else []
    if a.bandit_exit is not None and not a.bandit:
        bandit_errors.append("Bandit scanner exit supplied without a report")
    if bandit_errors:
        for error in bandit_errors:
            print("UNVERIFIED " + error)
        print("sast gate: Bandit scan failed; coverage is unverified")
        return 1
    findings = semgrep_findings(semgrep) + bandit_findings(bandit)
    have_base = bool(a.base.strip()) and set(a.base.strip()) != {"0"}
    added, text = added_lines(root, a.base) if have_base else ({}, {})
    blocks, notes = judge(findings, added, text, have_base, root)
    unverified = semgrep_unverified(semgrep)
    for u in unverified:
        print("UNVERIFIED " + u + ": Semgrep did not finish this file, so its rules were not applied")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::warning::sast gate: Semgrep did not finish {u}; that file is unverified")
    bandit_incomplete = sorted({norm(e["filename"]) for e in (bandit or {}).get("errors", [])})
    for path in bandit_incomplete:
        print(f"UNVERIFIED {path} [bandit]: Bandit did not finish this file, so its rules were not applied")
        if os.environ.get("GITHUB_ACTIONS") == "true":
            print(f"::warning::sast gate: Bandit did not finish {path}; that file is unverified")
    incomplete_paths = {norm(e["path"]) for e in (semgrep or {}).get("errors", []) if e.get("path")}
    incomplete_paths.update(bandit_incomplete)
    for n in notes[:NOTE_LIMIT]:
        print("NOTE " + n)
    if len(notes) > NOTE_LIMIT:
        print(f"NOTE and {len(notes) - NOTE_LIMIT} more finding(s) below blocking; the scanner JSON lists every one")
    for b in blocks:
        print("BLOCK " + b)
        annotate("error", b)
    if not have_base:
        print("sast gate: no base commit, so nothing counts as new; reporting only")
    print(f"sast gate: {len(findings)} finding(s), {len(blocks)} blocking (new high or bare suppression), "
          f"{len(notes)} reported only, {len(incomplete_paths)} file(s) unverified")
    return 1 if blocks else 0


if __name__ == "__main__":
    sys.exit(main())
