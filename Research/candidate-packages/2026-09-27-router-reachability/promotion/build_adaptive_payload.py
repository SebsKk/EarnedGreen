"""Build the payload adaptive catalog = live catalog + two module entries. Nothing else changes."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
LIVE = ROOT / "Router/catalog/adaptive-modules.json"
OUT = Path(__file__).resolve().parent / "payload/Router/catalog/adaptive-modules.json"

WORKSTREAM = {
    "id": "workstream-logging",
    "path": "Core/policies/workstream-logging.md",
    "minimum_mode": "standard",
    "positive_phrases": [
        "workstream",
        "workstreams",
        "progress log",
        "work log"
    ],
    "topical_anchors": [
        "decisions",
        "open questions",
        "artifacts",
        "journal",
        "per repo",
        "files touched",
        "in progress",
        "what shipped",
        "handoff",
        "across repos",
        "multi-repo"
    ],
    "negative_phrases": [],
    "outcome_markers": [
        "done",
        "in progress",
        "left",
        "decision",
        "next action"
    ]
}

FRONTEND = {
    "id": "frontend-runtime",
    "path": "Core/knowledge-modules/frontend-runtime.md",
    "minimum_mode": "standard",
    "positive_phrases": [
        "frontend",
        "front-end",
        "react component",
        "react app",
        "responsive",
        "css",
        "browser",
        "screenshot",
        "screenshots",
        "accessibility",
        "screen reader",
        "keyboard focus",
        "dark mode",
        "visual regression",
        "user interface"
    ],
    "topical_anchors": [
        "component",
        "layout",
        "page",
        "form",
        "button",
        "modal",
        "styling",
        "ui",
        "ux",
        "viewport",
        "mobile",
        "keyboard"
    ],
    "negative_phrases": [],
    "outcome_markers": [
        "production build",
        "browser flow",
        "empty state",
        "error state",
        "screenshot"
    ]
}

catalog = json.loads(LIVE.read_text(encoding="utf-8-sig"))
# Both new entries yield the single free standard-mode slot to security: any phrase that makes
# security-boundaries a strong match is a negative phrase for them (measured: without this,
# 'Add authentication to the React component...' lost security-boundaries to frontend-runtime).
security = next(m for m in catalog['modules'] if m['id'] == 'security-boundaries')
WORKSTREAM['negative_phrases'] = list(security['positive_phrases'])
FRONTEND['negative_phrases'] = list(security['positive_phrases'])
ids = [m["id"] for m in catalog["modules"]]
assert "workstream-logging" not in ids and "frontend-runtime" not in ids, ids
modules = []
for m in catalog["modules"]:
    if m["id"] == "research-candidate":
        modules.append(FRONTEND)
    modules.append(m)
    if m["id"] == "session-handoff":
        modules.append(WORKSTREAM)
catalog["modules"] = modules
OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_bytes((json.dumps(catalog, indent=2, ensure_ascii=False) + "\n").replace("\n", "\r\n").encode("utf-8"))
print("wrote", OUT, [m["id"] for m in modules])

