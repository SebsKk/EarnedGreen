"""Run the AI platform's free (no paid call) checks for the Earned Green registry entry; write ai-platform-checks.txt."""
import os
import subprocess
import sys
import time
from pathlib import Path

SCRATCH = Path(__file__).resolve().parent
BACKEND = Path(sys.argv[1]).resolve()          # <repo>/backend
OUT = SCRATCH / "ai-platform-checks.txt"
TMP = SCRATCH / "pytest-tmp"
VENV = BACKEND / ".venv" / "Scripts" / "python.exe"
PY = str(VENV) if VENV.exists() else sys.executable   # the repo's own backend venv has its requirements

env = dict(os.environ)
for k in ("TEST_POSTGRES_DSN", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "AGENT_HUB_EMBEDDINGS", "AGENT_HUB_SUGGESTIONS"):
    env.pop(k, None)                            # belt and braces: nothing paid can be reached even by mistake
env["PYTHONDONTWRITEBYTECODE"] = "1"
env["TEMP"] = env["TMP"] = env["TMPDIR"] = str(SCRATCH / "tmp")
(SCRATCH / "tmp").mkdir(exist_ok=True)
TMP.mkdir(exist_ok=True)

EG_EVAL = r"""
from app.space.registry import load
from app.space.search import Index
from app.space import searcheval
spec = searcheval.questions()
reg = load()
mine = [q for q in spec['questions'] if any(e == '/tool/earned-green' or e.startswith('/tool/earned-green/') or e.startswith('/tool/earned-green?') for e in q['expect'])]
print('search-eval questions expecting earned-green pages:', len(mine), 'of', len(spec['questions']))
print('per tool question counts:', searcheval.per_tool(spec, reg))
r = searcheval.evaluate(Index(reg), {'min_top3': spec.get('min_top3', 0.9), 'questions': mine})
print(f"earned-green only: top3 {r['top3']:.0%}, MRR {r['mrr']:.3f}, misses {len(r['misses'])}")
for m in r['misses']:
    print('  MISS', repr(m['q']), 'expected', m['expected'], 'got', m['got'])
idx = Index(reg)
for q in mine:
    hits = [h['href'] for h in idx.search(q['q'])['hits']][:3]
    print('  Q', repr(q['q']), '->', hits)
"""

CHECKS = [
    ("Admission, whole registry (CI form without a base)", [PY, "-B", "-m", "app.space.admission"]),
    ("Admission with change checks against origin/master (local refs only, read only git: merge-base, diff, ls-files)",
     [PY, "-B", "-m", "app.space.admission", "--base", "origin/master"]),
    ("Search eval, keyword mode only (the --full embedding mode is paid and was NOT run)",
     [PY, "-B", "-m", "app.space.searcheval"]),
    ("Search eval restricted to Earned Green questions (scratch snippet calling searcheval.evaluate, keyword mode)",
     [PY, "-B", "-c", EG_EVAL]),
    ("Admission unit tests (tests/test_admission.py, includes the real registry admission and R12 json-tools checks)",
     [PY, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(TMP / "admission"),
      "tests/test_admission.py"]),
    ("Registry and search unit tests (tests/test_space.py, fake embedders and fake model calls only)",
     [PY, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(TMP / "space"),
      "tests/test_space.py"]),
    ("Space MCP gateway test with a fictional eg_ json-tools service (local pgserver Postgres in <scratch>/tmp, local node "
     "engine fixture with EVALUATIONS_ALLOW_LIVE=false; loopback only)",
     [PY, "-B", "-m", "pytest", "-q", "-p", "no:cacheprovider", "--basetemp", str(TMP / "portal"),
      "tests/test_portal_integration.py::test_one_space_connection_serves_every_tool_behind_one_sign_in"]),
]

lines = [f"AI platform checks for the earned-green registry entry, recorded {time.strftime('%Y-%m-%d %H:%M:%S')}",
         "cwd for every command: <repo>/backend; interpreter: the repo's own backend/.venv python 3.11 (has requirements.txt), with -B so no bytecode is written into the repo",
         "Env for every command: TEST_POSTGRES_DSN, OPENAI_API_KEY, ANTHROPIC_API_KEY, AGENT_HUB_EMBEDDINGS, "
         "AGENT_HUB_SUGGESTIONS removed; TEMP pointed at <scratch>/tmp.", ""]
for title, cmd in CHECKS:
    start = time.perf_counter()
    p = subprocess.run(cmd, cwd=BACKEND, env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
    secs = time.perf_counter() - start
    shown = " ".join("<inline snippet, see run_ai_checks.py>" if "\n" in c else c for c in cmd)
    lines += ["=" * 100, f"CHECK   {title}", f"COMMAND {shown}", f"EXIT    {p.returncode}   ({secs:.1f}s)", "OUTPUT:",
              (p.stdout + ("\n[stderr]\n" + p.stderr if p.stderr.strip() else "")).rstrip(), ""]
    print(f"{p.returncode}  {title}")

lines += ["=" * 100, "NOT RUN",
          "- python -m app.space.searcheval --full: uses OpenAI embeddings (paid, about 40 calls). Not run by rule.",
          "- .github/workflows/agent-hub-server.yml live-check: runs on the production server over SSH. Not run.", ""]
OUT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
