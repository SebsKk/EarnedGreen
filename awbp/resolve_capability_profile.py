#!/usr/bin/env python3
"""Resolve a stable capability profile through the expiring provider catalog."""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

if __name__ == "__main__":
    sys.dont_write_bytecode = True   # run as a script, it writes no __pycache__ into the checkout
from eg_paths import find_root  # noqa: E402

HERE = Path(__file__).resolve().parent
REPO = find_root(HERE)
RISK = {"low": 0, "medium": 1, "high": 2, "critical": 3}
# The risk levels in rank order, for argparse choices and PowerShell ValidateSet.
RISK_LEVELS = tuple(sorted(RISK, key=RISK.__getitem__))

# `automation_allowed` is the permission to act on a resolved selector without
# asking, which is automatic model switching. Models/README.md keeps that
# recommendation-only until repository A/B evals show it helps, and none has
# (owner decision #41, 2026-09-28), so it is False unless a caller opts in; an
# expired catalogue blocks it even then. prepare_context (the pack) and
# execution_strategy give this same sentence.
UNMEASURED_SWITCHING = ("automatic model switching is unmeasured, so it stays recommendation-only "
                        "(Models/README.md)")


def resolve(provider: str, profile: str, risk: str, explicit_selector: str | None = None, now: datetime | None = None,
            *, allow_automation: bool = False) -> dict:
    profiles = json.loads((REPO / "Models/profiles.json").read_text(encoding="utf-8-sig"))
    catalog = json.loads((REPO / "Models/providers.json").read_text(encoding="utf-8-sig"))
    profile_def = next((row for row in profiles["profiles"] if row["id"] == profile), None)
    provider_def = next((row for row in catalog["providers"] if row["id"] == provider), None)
    # The messages carry tools/model-route.ps1's wording too (Evals/model-routing-cases.json
    # checks it), so either implementation can answer those cases.
    if not profile_def:
        raise ValueError(f"unknown capability profile {profile!r}")
    if not provider_def:
        raise ValueError(f"unknown provider {provider!r}")
    if RISK[risk] > RISK[profile_def["max_risk"]]:
        raise ValueError(f"capability profile {profile!r} is below the task risk floor: it is not permitted for risk "
                         f"{risk!r}; select a profile with an adequate risk floor")
    eligible = [row for row in provider_def["selectors"] if profile in row["profiles"]]
    if explicit_selector:
        selected = next((row for row in provider_def["selectors"] if row["id"] == explicit_selector), None)
        if not selected:
            raise ValueError(f"explicit selector {explicit_selector!r} is not present in the current provider catalog")
        if profile not in selected["profiles"]:
            raise ValueError(f"explicit selector {explicit_selector!r} does not satisfy capability profile {profile!r}")
        source = "explicit-user-selector"
    else:
        selected = eligible[0] if eligible else None
        source = "current-catalog"
    if not selected:
        raise ValueError("no current selector satisfies the capability profile")
    now = now or datetime.now(timezone.utc)
    expires = datetime.fromisoformat(catalog["expires_at"])
    expired = now >= expires
    blocked = [] if allow_automation else [UNMEASURED_SWITCHING]
    if expired:
        blocked.append(f"the model catalogue expired on {catalog['expires_at']}; refresh it")
    return {
        "schema_version": 2,
        "provider": provider,
        "capability_profile": profile,
        "risk": risk,
        "selector": selected["id"],
        "selector_kind": selected["kind"],
        "effort": profile_def["effort"],
        "human_gate": bool(profile_def.get("human_gate")),
        "catalog_generated_at": catalog["generated_at"],
        "catalog_expires_at": catalog["expires_at"],
        "catalog_expired": expired,
        "automation_allowed": not blocked,
        "automation_blocked_by": blocked,
        # tools/model-route.ps1's name for the same fact.
        "recommendation_only": bool(blocked),
        "selection_source": source,
        "actual_model_must_be_logged_after_execution": True,
        "next_action": "create a model-catalog research candidate; do not mutate Stable" if expired else "execute only within the approved task/campaign scope",
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--provider", required=True)
    parser.add_argument("--profile", required=True)
    parser.add_argument("--risk", choices=RISK_LEVELS, required=True)
    parser.add_argument("--explicit-selector")
    args = parser.parse_args()
    try:
        decision = resolve(args.provider, args.profile, args.risk, args.explicit_selector)
    except ValueError as error:
        print(f"resolve_capability_profile: {error}", file=sys.stderr)
        raise SystemExit(1) from None
    print(json.dumps(decision, indent=2))


if __name__ == "__main__":
    main()
