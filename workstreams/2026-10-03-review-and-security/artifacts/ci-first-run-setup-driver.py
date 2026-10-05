"""Run Earned Green's repo setup on a monorepo whose Python stack sits below the root.

repo_setup.py's CLI has no stack override and reads only root manifests, so for ArtificialIntelligence (backend/)
it planned no T2, T3 or T4. This drives the same functions in process with the description's documented `stack`
field, the tests folder under backend/, and no hooks (a worktree's pre-push hook lives in the main clone's shared
.git/hooks, which other worktrees use too).

    python -B ci-first-run-setup-driver.py <earned-green-checkout> <target> plan|apply
"""
import json
import sys
from pathlib import Path

eg, target, mode = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
sys.path.insert(0, str(eg / "awbp"))
sys.dont_write_bytecode = True
import repo_setup as rs  # noqa: E402

desc = rs.describe(target, rs.norm_path(str(eg)), "backend/tests/security", target_path=str(target))
desc["stack"] = {"python": True, "fastapi": True, "alembic": False}
result = rs.plan(desc, [eg], no_hooks=True)
out = rs.public_plan(result, with_content=False)
if mode == "apply":
    out["written"], out["skipped"] = rs.apply(result, target)
print(json.dumps(out, indent=1))
