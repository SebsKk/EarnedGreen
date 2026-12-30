#!/usr/bin/env python3
"""Model selectors in every context pack are ADVICE and never name a stale version.

Owner decision (#41, 2026-09-28): `awbp task` writes a suggested model into the
pack (haiku for lite, sonnet for standard, opus plus an opus reviewer for
critical). The suggestions stay, but as advice:

  * automation_allowed is FALSE by default, because Models/README.md keeps
    automatic switching recommendation-only until a comparison shows it helps,
    and the pack says so in plain words;
  * Claude slots carry the family alias (haiku, sonnet, opus, fable), which the
    provider always resolves to its newest version;
  * a concrete version taken from Models/providers.json (the OpenAI tiers) is
    written only while that catalogue has not expired; once it has, only the
    tier name is written with a note to look the version up, never an old one;
  * an unsatisfiable profile still disables automation, as before, even when a
    caller opts in to automation.

The expected versions are read independently from the catalogue notes, not from
the implementation. Expiry is driven by the `now` argument, so the test does not
depend on today's date.

    python -B tests/test_owner_model_advice.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sys
import tempfile
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE))

import prepare_context                        # noqa: E402
import resolve_capability_profile as rcp      # noqa: E402

PASS, FAIL = [], []
CLAUDE_ALIASES = {"haiku", "sonnet", "opus", "fable"}
CATALOG = json.loads((rcp.REPO / "Models/providers.json").read_text(encoding="utf-8-sig"))
MODES = {row["id"]: row for row in json.loads(
    (rcp.REPO / "Runtime/adaptive-modes.json").read_text(encoding="utf-8-sig"))["modes"]}
RISK_FOR_MODE = {"lite": "low", "standard": "medium", "critical": "critical"}
# The owner's documented mapping (release 0.6.4): lite -> haiku, standard ->
# sonnet, critical -> opus plus an opus reviewer.
CLAUDE_FOR_MODE = {"lite": ("haiku", None), "standard": ("sonnet", None), "critical": ("opus", "opus")}
EXPIRES = datetime.fromisoformat(CATALOG["expires_at"])
FRESH = EXPIRES - timedelta(days=1)
EXPIRED = EXPIRES + timedelta(days=1)
OPENAI_ID = re.compile(r"\bgpt-[0-9][a-z0-9.-]*[a-z0-9]", re.I)
CLAUDE_ID = re.compile(r"\bclaude-[a-z]+-[0-9][a-z0-9-]*", re.I)
# What I read in the catalogue generated 2026-09-26 (the notes say "currently
# gpt-6-luna", "currently gpt-6-sol", and gpt-6-astra "is recorded as the
# current best-guess frontier backing model"; creative aliases frontier-coding).
READ_2026_09_26 = {"generated_at": "2026-09-26T18:50:00+02:00",
                   "fast-low-risk": "gpt-6-luna", "balanced-daily": "gpt-6-sol",
                   "architecture-high-risk": "gpt-6-astra", "adversarial-review": "gpt-6-astra",
                   "creative-design": "gpt-6-astra"}


def check(name: str, condition: bool, detail: str = "") -> None:
    (PASS if condition else FAIL).append(f"{name}{' - ' + detail if detail and not condition else ''}")


def routing(mode: str) -> dict:
    row = MODES[mode]
    return {"primary_profile": row.get("primary_profile"), "verifier_profile": row.get("verifier_profile")}


def call(name: str, route: dict, risk: str, **kwargs) -> dict | None:
    try:
        return prepare_context.resolve_models(route, risk, **kwargs)
    except Exception as error:  # the current code may not accept the arguments at all
        FAIL.append(f"{name}: resolve_models raised {type(error).__name__}: {error}")
        return None


def openai_selector(selector_id: str) -> dict:
    provider = next(p for p in CATALOG["providers"] if p["id"] == "openai-codex")
    return next(s for s in provider["selectors"] if s["id"] == selector_id)


def notes_for(selector_id: str) -> str:
    """The selector's own note plus the note of the selector it aliases."""
    row = openai_selector(selector_id)
    text = row.get("resolution_note", "")
    if row.get("aliases_of"):
        text += " " + openai_selector(row["aliases_of"]).get("resolution_note", "")
    return text


def stale_ids() -> set[str]:
    """Versions a note names as the PREVIOUS model ("Was gpt-5.6-luna")."""
    provider = next(p for p in CATALOG["providers"] if p["id"] == "openai-codex")
    found = set()
    for row in provider["selectors"]:
        found |= {m.lower() for m in re.findall(r"\bwas\s+(gpt-[0-9][a-z0-9.-]*[a-z0-9])",
                                                 row.get("resolution_note", ""), re.I)}
    return found


def all_openai_ids() -> set[str]:
    provider = next(p for p in CATALOG["providers"] if p["id"] == "openai-codex")
    return {m.lower() for m in OPENAI_ID.findall(json.dumps(provider))}


def openai_block(selection: dict) -> dict:
    return (selection.get("other_providers") or {}).get("openai-codex") or {}


def check_claude(label: str, selection: dict, mode: str | None) -> None:
    resolved = selection.get("resolved") or {}
    for slot, row in resolved.items():
        if row is None:
            continue
        check(f"{label} {slot}: Claude recommendation is a family alias",
              row.get("recommendation") in CLAUDE_ALIASES, repr(row.get("recommendation")))
        check(f"{label} {slot}: Claude slot names no version", row.get("version") is None, repr(row.get("version")))
        check(f"{label} {slot}: selector stays the alias (existing readers)",
              row.get("selector") == row.get("recommendation"), repr(row))
    check(f"{label}: no versioned Claude model id anywhere in the Claude block",
          not CLAUDE_ID.search(json.dumps(resolved)), CLAUDE_ID.search(json.dumps(resolved)) and
          CLAUDE_ID.search(json.dumps(resolved)).group(0))
    if mode:
        primary, verifier = CLAUDE_FOR_MODE[mode]
        check(f"{label}: {mode} primary is {primary}",
              (resolved.get("primary_profile") or {}).get("recommendation") == primary, repr(resolved))
        got_verifier = (resolved.get("verifier_profile") or {}).get("recommendation")
        check(f"{label}: {mode} verifier is {verifier}", got_verifier == verifier, repr(got_verifier))


def main() -> int:
    # 1. Advice by default, for every mode, with a current catalogue.
    for mode in ("lite", "standard", "critical"):
        selection = call(f"default {mode}", routing(mode), RISK_FOR_MODE[mode], now=FRESH)
        if selection is None:
            continue
        check(f"{mode}: automation_allowed is False by default", selection.get("automation_allowed") is False,
              repr(selection.get("automation_allowed")))
        check(f"{mode}: the selection is marked as advice", selection.get("status") == "advice",
              repr(selection.get("status")))
        advice = selection.get("advice") or ""
        check(f"{mode}: the pack says so in plain words", isinstance(advice, str) and len(advice) > 60
              and "automatic" in advice.lower() and "Models/README.md" in advice, advice)
        check(f"{mode}: a reason for automation being off is recorded",
              bool(selection.get("automation_blocked_by")), repr(selection.get("automation_blocked_by")))
        check_claude(f"fresh {mode}", selection, mode)

    # 2. Without `now` the real clock is used and automation is still off.
    selection = call("real clock", routing("standard"), "medium")
    if selection is not None:
        check("real clock: automation_allowed False", selection.get("automation_allowed") is False)

    # 3. A current catalogue yields its concrete versions for the OpenAI tiers.
    stale = stale_ids()
    cases = [(mode, routing(mode), RISK_FOR_MODE[mode]) for mode in ("lite", "standard", "critical")]
    cases.append(("creative", {"primary_profile": "creative-design", "verifier_profile": None}, "medium"))
    for label, route, risk in cases:
        selection = call(f"fresh openai {label}", route, risk, now=FRESH)
        if selection is None:
            continue
        block = openai_block(selection)
        check(f"fresh {label}: an OpenAI recommendation is present", bool(block), repr(selection.keys()))
        for slot, profile in route.items():
            if not profile:
                check(f"fresh {label} {slot}: empty slot stays empty", block.get(slot) is None, repr(block.get(slot)))
                continue
            row = block.get(slot) or {}
            version = row.get("version")
            check(f"fresh {label} {slot}: a version is named", isinstance(version, str) and bool(version), repr(row))
            if not isinstance(version, str):
                continue
            check(f"fresh {label} {slot}: recommendation is the version", row.get("recommendation") == version,
                  repr(row))
            check(f"fresh {label} {slot}: the version is one its catalogue note names",
                  version.lower() in {m.lower() for m in OPENAI_ID.findall(notes_for(row.get("selector", "")))}
                  if row.get("selector") else False, f"{version} / {row.get('selector')}")
            check(f"fresh {label} {slot}: never a version the note calls previous ('Was ...')",
                  version.lower() not in stale, version)
            if CATALOG.get("generated_at") == READ_2026_09_26["generated_at"]:
                check(f"fresh {label} {slot}: matches the independent reading ({READ_2026_09_26[profile]})",
                      version == READ_2026_09_26[profile], version)
            check(f"fresh {label} {slot}: the tier is named alongside", str(row.get("tier", "")).endswith(" tier"),
                  repr(row.get("tier")))
        if label == "creative":
            claude = (selection.get("resolved") or {}).get("primary_profile") or {}
            check("fresh creative: Claude recommendation is fable", claude.get("recommendation") == "fable",
                  repr(claude))

    # 4. An expired catalogue yields tier names with no version, never an old one.
    known_ids = all_openai_ids()
    for instant, when in ((EXPIRED, "expired"), (EXPIRES, "at expiry")):
        for label, route, risk in cases:
            selection = call(f"{when} {label}", route, risk, now=instant)
            if selection is None:
                continue
            block = openai_block(selection)
            check(f"{when} {label}: an OpenAI recommendation is present", bool(block))
            for slot, profile in route.items():
                if not profile:
                    continue
                row = block.get(slot) or {}
                check(f"{when} {label} {slot}: no version", row.get("version") is None, repr(row))
                tier = row.get("tier")
                check(f"{when} {label} {slot}: recommendation is the tier name",
                      isinstance(tier, str) and tier.endswith(" tier") and row.get("recommendation") == tier, repr(row))
                check(f"{when} {label} {slot}: the note says to look the version up",
                      "look" in str(row.get("note", "")).lower(), repr(row.get("note")))
            leaked = sorted({m.lower() for m in OPENAI_ID.findall(json.dumps(selection))} & known_ids)
            check(f"{when} {label}: no catalogue version appears anywhere in the selection", not leaked, repr(leaked))
            check(f"{when} {label}: automation off", selection.get("automation_allowed") is False)
            check_claude(f"{when} {label}", selection, None if label == "creative" else label)

    # 5. Opting in only works when everything resolves on a current catalogue;
    #    an unsatisfiable profile still disables automation.
    control = call("opt-in control", routing("lite"), "low", now=FRESH, allow_automation=True)
    if control is not None:
        check("opt-in on a current catalogue with every profile resolved: automation allowed",
              control.get("automation_allowed") is True, repr(control.get("automation_blocked_by")))
    below_floor = call("below risk floor", routing("lite"), "critical", now=FRESH, allow_automation=True)
    if below_floor is not None:
        row = (below_floor.get("resolved") or {}).get("primary_profile") or {}
        check("profile below the risk floor: automation disabled", below_floor.get("automation_allowed") is False)
        check("profile below the risk floor: selector None and the reason recorded",
              row.get("selector") is None and bool(row.get("unresolved")), repr(row))
        check("profile below the risk floor: recommendation None, nothing guessed",
              row.get("recommendation") is None, repr(row))
        check("profile below the risk floor: blocked_by names it", bool(below_floor.get("automation_blocked_by")))
    unknown = call("unknown profile", {"primary_profile": "no-such-profile", "verifier_profile": None}, "low",
                   now=FRESH, allow_automation=True)
    if unknown is not None:
        check("unknown profile: automation disabled", unknown.get("automation_allowed") is False)
        check("unknown profile: unresolved recorded",
              bool(((unknown.get("resolved") or {}).get("primary_profile") or {}).get("unresolved")))
    expired_opt_in = call("expired opt-in", routing("lite"), "low", now=EXPIRED, allow_automation=True)
    if expired_opt_in is not None:
        check("expired catalogue: opting in still leaves automation disabled",
              expired_opt_in.get("automation_allowed") is False)

    # 6. The real pack: `prepare` writes the advice into enforcement.json.
    root = Path(tempfile.mkdtemp(prefix="awbp-owner-model-advice-"))
    saved = os.environ.get("AWBP_ANCHOR_DIR")
    os.environ["AWBP_ANCHOR_DIR"] = str(root / "anchors")
    try:
        ws = root / "ws"
        (ws / "tests").mkdir(parents=True)
        (ws / "tests" / "test_a.py").write_text(
            "import unittest\n\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.assertTrue(True)\n",
            encoding="utf-8")
        (ws / "mod.py").write_text("def value():\n    return 1\n", encoding="utf-8")
        task = ws / ".agentic" / "task.md"
        task.parent.mkdir(parents=True)
        task.write_text("Change value() in mod.py so it returns 2.", encoding="utf-8")
        try:
            prepare_context.prepare(task, ws, ws / ".agentic", [], forced_mode="standard")
            enforcement = json.loads((ws / ".agentic" / "enforcement.json").read_text(encoding="utf-8-sig"))
            selection = enforcement.get("model_selection") or {}
            check("pack: enforcement.json model_selection.automation_allowed is False",
                  selection.get("automation_allowed") is False, repr(selection.get("automation_allowed")))
            check("pack: model_selection is marked as advice", selection.get("status") == "advice")
            check("pack: the advice sentence is in the pack", "automatic" in str(selection.get("advice", "")).lower())
            check("pack: standard primary recommends sonnet",
                  ((selection.get("resolved") or {}).get("primary_profile") or {}).get("recommendation") == "sonnet",
                  repr(selection.get("resolved")))
            check("pack: the OpenAI tier is recommended too", bool(openai_block(selection)))
        except Exception as error:
            FAIL.append(f"pack: prepare raised {type(error).__name__}: {error}")
    finally:
        if saved is None:
            os.environ.pop("AWBP_ANCHOR_DIR", None)
        else:
            os.environ["AWBP_ANCHOR_DIR"] = saved
        shutil.rmtree(root, ignore_errors=True)

    for row in FAIL:
        print(f"FAIL  {row}")
    print(f"\n{len(PASS)} passed, {len(FAIL)} failed")
    return 1 if FAIL else 0


if __name__ == "__main__":
    raise SystemExit(main())
