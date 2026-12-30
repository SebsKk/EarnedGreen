import shutil, subprocess, sys, re
from pathlib import Path
EG = Path(sys.argv[1]); S = Path(sys.argv[2])
MUT = [
 ("T2 auth match always true", "awbp/templates/security/eg_route_inventory.py", "return bool(info.dependency_tokens & wanted)", "return True"),
 ("T2 untyped check off", "awbp/templates/security/eg_route_inventory.py", "    if ann is None or ann is Any or ann is object or ann is dict or ann is list or ann is bytes:\n        return True", "    if ann is None:\n        return True"),
 ("T2 mounts not walked", "awbp/templates/security/eg_route_inventory.py", "            if sub_routes:\n                yield from iter_routes(route.app, prefix + route.path)", "            if False:\n                pass"),
 ("T4 accepts 200", "awbp/templates/security/test_cross_tenant.py", "DENIED = {403, 404}", "DENIED = {200, 403, 404}"),
 ("T4 coverage off", "awbp/templates/security/test_cross_tenant.py", "        if r.key not in covered and r.key not in cfg.NOT_TENANT_SCOPED:", "        if False:"),
 ("T18 drop_column ignored", "awbp/templates/ci/migration_check.py", '            elif method == "drop_column":', '            elif method == "drop_column_never":'),
 ("T18 narrowing says wider", "awbp/templates/ci/migration_check.py", '            return f"{on}({olen}) to {nn}({nlen})"', '            return ""'),
 ("T18 downgrade not checked", "awbp/templates/ci/migration_check.py", "        self._check_downgrade(funcs.get(\"downgrade\"))", "        pass"),
 ("T3 gate blocks old lines too", "awbp/templates/ci/sast_gate.py", 'if f["high"] and new and have_base:', 'if f["high"] and have_base:'),
 ("T3 gate ignores suppressions", "awbp/templates/ci/sast_gate.py", "SUPPRESS.search(content) and not REASON.search(content)", "False"),
 ("T1 verdict passes skipped", "awbp/templates/ci/eg-required.yml", 'if [ "$outcome" != "success" ]; then', 'if [ "$outcome" = "failure" ]; then'),
 ("installer overwrites", "awbp/ci_templates.py", "        if dest.exists():", "        if False:"),
]
for label, rel, old, new in MUT:
    root = S / re.sub(r"\W+", "_", label)
    for part in ("awbp/templates", "awbp/tests/fixtures/ci_templates"):
        shutil.copytree(EG / part, root / part)
    shutil.copy(EG / "awbp/ci_templates.py", root / "awbp/ci_templates.py")
    shutil.copy(EG / "awbp/tests/test_ci_templates.py", root / "awbp/tests/test_ci_templates.py")
    f = root / rel; t = f.read_text(encoding="utf-8"); assert old in t, label
    f.write_text(t.replace(old, new, 1), encoding="utf-8", newline="\n")
    out = subprocess.run([sys.executable, "-B", str(root / "awbp/tests/test_ci_templates.py")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    fails = [l for l in out.stdout.splitlines() if l.startswith("FAIL")]
    print(f"{'CAUGHT' if out.returncode == 1 and fails else 'MISSED'}  {label}: {len(fails)} failing checks; first: {fails[0][:110] if fails else '-'}")
