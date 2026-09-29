#!/usr/bin/env python3
"""Batch D card generator: definition- cards and a few rule- cards.

Writes Knowledge/data/cards/<id>.json for every card below (never touching an
existing card of another batch), computes each claim's section_hash from its
located section, and refuses (exit 1) when a quote is not found verbatim there.
Also writes batch-D-accounting.json, batch-D-exclusions.json and
batch-D-issues.json beside this script. Run from the Earned Green root:

    python -B workstreams/2026-09-27-agent-knowledge-layer/artifacts/batch-D-cards.py
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(REPO / "awbp"))
import knowledge  # noqa: E402

M = "Runtime/stable/manifest.json"
EG = "<earned-green>"
D = "—"  # em dash, only inside verbatim quotes and locators
VL = "Core/knowledge-modules/verification-loop.md"
RD = "Core/knowledge-modules/risk-discovery.md"
RD_H = f"Risk discovery {D} failure modes that really happened"
AM = "Setup/adaptive-modes.md"
EGM = "Setup/earned-green.md"
EV = "Setup/evidence-and-external-corroboration.md"
VG_H = f"1. Vacuity gate {D} zero model calls"
NP_H = f"2. Necessity probe {D} zero model calls"
AR_H = f"3. Adversarial review {D} and the part that needed solving"

CARDS = []


def C(text, path, locator, quote):
    return {"text": text, "path": path, "locator": locator, "quote": quote}


def chk(text, kind="mechanical"):
    return {"text": text, "kind": kind}


def card(**kw):
    CARDS.append(kw)


# ---------------------------------------------------------------- definitions
card(
    id="definition-eg-check-kinds", type="definition",
    title="The five check kinds in an Earned Green check suite",
    summary=("An Earned Green suite mixes five check kinds: acceptance (a command that must exit 0), "
             "differential (undeclared output change against the baseline), symbol sweep (every file using a touched "
             "symbol changed or inspected), property (an invariant over real data) and finding (an open verifier finding)."),
    strength="mechanism",
    detail=("Kinds as named in the stable Core verification-loop module and Setup/adaptive-modes.md (the release 0.4.0 "
            "loop architecture, which the manifest notes keep authoritative). Loop value is scoped: release 0.6.0 "
            "retracted loop correctness claims on in-context tasks, and release 0.6.2 measured a lift only for a loop "
            "over frozen diff-derived predicates on two hard families (vextrum-era-v3-gen4, portal-insights-era-v1)."),
    tier="supporting", scope="portable",
    applies_when="declaring or reading the checks of an Earned Green suite, or deciding which kinds of check a change needs",
    concerns=["misjudging-checks", "regression-risk", "change-impact"],
    phases=["plan", "verify"],
    do=[
        "acceptance: a command that must exit 0, such as the repository's public tests or frozen spec acceptance tests.",
        "differential: the same command runs on the pre-change baseline and on the work; every output difference must "
        "be declared as expected, otherwise it is a silent regression.",
        "symbol-sweep: every file referencing a symbol you touched is changed, or recorded under consumer_inspections "
        "in evidence.json in the .agentic folder with a note of what you verified after reading it.",
        "property: an invariant over real data samples; when it fails, the requirement it encodes is real even if the "
        "task text never mentioned it.",
        "finding: an independent verifier's finding; it blocks until a proving command re-executes green or the owner "
        "waives it in writing, and prose never closes it.",
    ],
    check=[],
    limits=[
        "The guides name five kinds; harness_checks.py also runs e2e checks and derived checks (oracle_cli pins "
        "consumed as sha-pinned checks).",
        "At the pre-submit gate a suite holding only symbol-sweep checks counts as nothing executable, and a recorded "
        "verification command is then required.",
    ],
    claims=[
        C("Acceptance check, as defined in the stable Core.", VL, "Verification Loop",
          f"**acceptance** {D} a command that must exit 0 (frozen spec acceptance tests, public tests)."),
        C("Differential check, as defined in the stable Core.", VL, "Verification Loop",
          f"**differential** {D} the same command runs on the pre-change baseline and on your workspace; every output "
          "difference must be covered by the declared expected changes."),
        C("Symbol-sweep check, as defined in the stable Core.", VL, "Verification Loop",
          f"**symbol-sweep** {D} every file referencing a symbol you touched must be either changed by you or recorded "
          "in `.agentic/evidence.json` under `consumer_inspections`"),
        C("Property check: requirements that live in the data are requirements.", AM, "The five kinds of check",
          f"**property** {D} invariants over real data samples. **Requirements that live in the data are still requirements**"),
        C("Finding check: blocks until a proving command or a written waiver.", AM, "The five kinds of check",
          f"**finding** {D} an independent verifier's finding, blocking until a proving command re-executes green or a "
          "human waives it in writing. Prose never closes a finding."),
    ],
    related=["rule-unexpected-output-diff-is-regression", "rule-analyze-change-impact",
             "rule-failing-data-property-is-a-requirement", "rule-findings-close-by-proof-not-prose"],
    covers=["definition-acceptance-check", "definition-check-kind-acceptance", "definition-check-kind-differential",
            "definition-check-kind-symbol-sweep", "definition-check-kind-property", "definition-check-kind-finding"],
)

card(
    id="definition-eg-modes", type="definition",
    title="Earned Green's three modes: lite, standard and critical",
    summary=("Earned Green routes each task to one of three modes, chosen only by consequence: lite for advisory work "
             "and trivial edits, standard for other code changes (with the verification loop), critical for critical "
             "blast radius (adding a human scope gate and an independent verifier)."),
    strength="mechanism",
    detail=("Setup/adaptive-modes.md (the release 0.4.0 architecture, which the manifest notes keep authoritative); "
            "the machine-readable Runtime/adaptive-modes.json is itself marked candidate. The mode ladder measured "
            "zero correctness lift (release 0.6.3 lists mode ladders among the three mechanisms measured at exactly "
            "zero); per-family numbers are not published."),
    tier="reference", scope="earned-green-internal",
    applies_when="working on Earned Green's router, or reading which mode an Earned Green task or context pack was given",
    concerns=["process-overhead", "cost-control"],
    phases=["plan", "configure"],
    do=[
        "lite: advisory answers and trivial mechanical or documentation edits (at most 4 requirements and 2 files); "
        "minimal core, compact ledger and completion gate.",
        "standard: every other change that mutates code (features, parsers, public contracts, security-sensitive "
        "changes, wide refactors, multi-session work); precision context pack plus the verification loop.",
        "critical: only critical blast radius (deploys, credential rotation, production data rollouts, cross-system "
        "releases); standard plus a human scope gate and an independent verifier. Explaining, planning or dry-running "
        "a deploy is not a deploy.",
        "Two axes attach capabilities without changing the mode: clarity (an underspecified task gets spec synthesis "
        "with a frozen requirement ledger) and continuity (multi-session work gets durable checkpoints and handoff); "
        "breadth is recorded only.",
        f"See the routing for a task without writing anything: python {EG}/awbp/adaptive_router.py --task \"<task>\".",
    ],
    check=[],
    limits=[
        "Modes set cost and governance, not correctness: the mode ladder measured zero correctness lift.",
        "Spec synthesis under the clarity axis guards against silent scope shrink; it is not a quality claim, and "
        "spec-derived grading saturated when measured.",
    ],
    claims=[
        C("Modes are for cost and governance.", AM, "The three modes",
          f"Modes exist for **cost** and **governance**. They do not exist to make the model smarter {D} that job belongs to the loop."),
        C("The lite and critical rows of the mode table.", AM, "The three modes",
          "| **lite** | Advisory answers; trivial mechanical or doc edits (≤4 requirements, ≤2 files) | Minimal core, compact ledger, completion gate |"),
        C("The critical row of the mode table.", AM, "The three modes",
          "| **critical** | Only critical blast radius: deploys, credential rotation, production data rollouts, "
          "cross-system releases | standard + human scope gate + independent verifier |"),
        C("Only consequence selects a mode.", AM, "The three modes",
          "Only **consequence** selects a mode, and only critical consequence buys the human gate. Explaining, planning "
          "or dry-running a deploy is not a deploy."),
        C("Clarity and continuity attach capabilities without changing the mode.", AM, "The three modes",
          "Two axes attach capabilities without changing the mode: **clarity** (an underspecified task gets spec "
          "synthesis with a frozen requirement ledger"),
        C("Mode ladders measured at exactly zero.", M, "release_0_6_3_delta",
          "the three mechanisms this programme measured at exactly zero (mode ladders, agent-authored check "
          "ceremonies, notes-as-code) all tried to change model behaviour"),
    ],
    related=["deadend-mode-ladder-zero-lift", "tool-route-context-pack", "rule-human-approval-irreversible-actions"],
    covers=["definition-adaptive-mode-lite", "definition-adaptive-mode-standard", "definition-adaptive-mode-critical",
            "definition-clarity-continuity-axes", "guidance-consequence-selects-mode"],
)

card(
    id="definition-earned-green", type="definition",
    title="Earned green versus claimed green",
    summary=("In Earned Green a green result is earned only when its checks passed the vacuity gate (each fails on the "
             "pre-change code), the necessity probe (reverting any hunk turns some check red) and adversarial review "
             "(no divergent attack passes them); any other green is claimed, not certified."),
    strength="mechanism",
    detail=("Setup/earned-green.md (release 0.5.0 mechanics, which the manifest notes keep authoritative). The nets "
            "are wired but not measured as correctness levers: CAPABILITIES.md lists the necessity probe and the "
            "adversary as unmeasured, and admitted agent-authored checks measured zero lift (release 0.6.3)."),
    tier="reference", scope="earned-green-internal",
    applies_when="reading an awbp probe or adversary verdict, or explaining what Earned Green means by an earned green",
    concerns=["false-completion", "misjudging-checks"],
    phases=["verify", "report"],
    do=[
        f"Vacuity gate: python {EG}/awbp/awbp.py admit <reply-file> freezes only checks that discriminate on the "
        "pre-change snapshot (a check for new behaviour must fail there by an assertion).",
        f"Necessity probe: python {EG}/awbp/awbp.py probe reverts each hunk and reports EARNED or NOT EARNED.",
        f"Adversarial review: python {EG}/awbp/awbp.py adversary briefs an attack on the checks and judges it with a "
        "divergence witness.",
        "Call a green earned only for the nets that actually ran, and name those that did not.",
    ],
    check=[chk("The report names which of the three nets ran on this change.", "judgement")],
    limits=[
        "The probe's EARNED verdict speaks for the necessity probe alone; START-HERE.md makes the adversary step "
        "optional, so an EARNED probe does not by itself meet the all-three definition.",
        "Earned means the checks discriminate and reach the diff, not that they are correct or cover every requirement.",
    ],
    claims=[
        C("Earned only if all three hold; otherwise claimed.", EGM, "The mechanism",
          "A green result is **earned** only if all three hold. Anything else is **claimed** green, and the"),
        C("The adversary step is optional in the agent's instructions.", "START-HERE.md", "6. Prove the green was earned",
          "Optionally, for work you want to be sure about:"),
        C("The necessity probe is wired but unmeasured.", "CAPABILITIES.md", "C. Wired, unmeasured",
          f"**`necessity_probe`** {D} revert each hunk, demand a check notices"),
        C("Admitted agent-authored checks measured zero lift.", M, "release_0_6_3_delta",
          "agent-authored gate-admitted checks measured ZERO lift (9 runs, all 92)"),
    ],
    related=["definition-vacuity-gate", "definition-necessity-probe", "tool-awbp-probe", "tool-awbp-adversary"],
    covers=["definition-earned-vs-claimed-green"],
)

card(
    id="definition-vacuity-gate", type="definition",
    title="Vacuity gate: each proposed check must show its expected baseline result",
    summary=("Earned Green's vacuity gate runs each proposed check on the pre-change snapshot: a red-before-green-after "
             "check must fail there by an assertion, a green-before-green-after check must pass there, and a failure "
             "by import or collection error is suspicious-red and not admitted on its own."),
    strength="mechanism",
    detail=("Setup/earned-green.md (release 0.5.0 mechanics, kept authoritative by the manifest notes), implemented by "
            "awbp admit. Admission filters vacuous checks; admitted agent-authored checks still measured zero "
            "correctness lift (release 0.6.3: 9 runs, all 92 on a 0 to 100 scale)."),
    tier="reference", scope="earned-green-internal",
    applies_when="writing checks for, or reading the admission report of, Earned Green's admit step",
    concerns=["misjudging-checks"],
    phases=["implement", "verify"],
    do=[
        "Import the code under test inside the test body and assert on behaviour, so that on the pre-change code the "
        "failure is an assertion rather than an ImportError.",
        "Mark each check red-before-green-after (new behaviour: must fail on the baseline) or green-before-green-after "
        "(behaviour to preserve: must pass on the baseline).",
        f"Run python {EG}/awbp/awbp.py admit <reply-file>; rejected and suspicious-red checks are listed in "
        "admission-report.json in the .agentic folder.",
    ],
    check=[],
    limits=[
        "The gate proves a check discriminates, not that it is correct.",
        "A pure refactor has no red-before check; there the gate relies on differential checks and the necessity probe.",
    ],
    claims=[
        C("A red-before-green-after check that passes on the baseline is vacuous.", EGM, VG_H,
          "| `red-before-green-after` | **FAIL** | vacuous → rejected |"),
        C("A green-before-green-after check that fails on the baseline is rejected.", EGM, VG_H,
          "| `green-before-green-after` | **PASS** | asserts something already broken → rejected |"),
        C("Error-red is suspicious-red; authors import inside the test.", EGM, VG_H,
          "`suspicious-red`: not admitted on its own. Authors are briefed to import *inside* the test and"),
        C("Admitted agent-authored checks measured zero lift.", M, "release_0_6_3_delta",
          "agent-authored gate-admitted checks measured ZERO lift (9 runs, all 92)"),
    ],
    related=["lesson-check-must-be-seen-red", "tool-awbp-author-admit", "definition-earned-green"],
    covers=["definition-vacuity-gate-green-before", "definition-suspicious-red",
            "guidance-import-inside-test-assert-behaviour"],
)

card(
    id="definition-necessity-probe", type="definition",
    title="Necessity probe: hunk revert on the diff instead of mutation testing",
    summary=("Earned Green's necessity probe reverts each substantive hunk of the diff and requires some behavioural "
             "check to go red; working on the diff, not on a syntax tree as mutation testing does, makes it "
             "language-agnostic, dependency-free, deterministic and able to name the lines no check reaches."),
    strength="mechanism",
    detail=("Setup/earned-green.md (release 0.5.0 mechanics); implemented by awbp probe, which probes at most the "
            "first 40 substantive hunks. CAPABILITIES.md lists the probe as wired and unmeasured."),
    tier="reference", scope="earned-green-internal",
    applies_when="reading awbp probe output, or deciding how to test whether a change's checks reach every changed line",
    concerns=["misjudging-checks", "false-completion"],
    phases=["verify"],
    do=[
        f"After the suite is green, run python {EG}/awbp/awbp.py probe.",
        "For each hunk it names, delete the code or add a check that pins it, then rerun check and probe.",
    ],
    check=[],
    limits=[
        "It shows each probed hunk is needed by some check, not that the checks are right.",
        "Only the first 40 substantive hunks are probed; hunks_probed and truncated in necessity-report.json say how many.",
    ],
    claims=[
        C("Hunk revert is chosen deliberately over mutation testing.", EGM, NP_H,
          "Hunk-revert rather than classic mutation testing (PIT/Stryker/mutmut) is deliberate: it operates"),
        C("It works on the diff, so it is language-agnostic and deterministic.", EGM, NP_H,
          "on the diff, not on an AST, so it is language-agnostic, dependency-free, deterministic, and its"),
        C("The probe is wired but unmeasured.", "CAPABILITIES.md", "C. Wired, unmeasured",
          f"**`necessity_probe`** {D} revert each hunk, demand a check notices"),
    ],
    related=["tool-awbp-probe", "definition-earned-green"],
    covers=["definition-hunk-revert-vs-mutation"],
)

card(
    id="definition-adversary-verdicts", type="definition",
    title="Adversary verdicts: checks-held, suite-defeated, no-divergence, inconclusive",
    summary=("Earned Green's adversary step judges an attack on the frozen checks with one of four verdicts: "
             "checks-held (the attack failed a check), suite-defeated (the suite stays green while a witness shows "
             "different behaviour), no-divergence (green attack, nothing observable separates it) or inconclusive."),
    strength="mechanism",
    detail=("Setup/earned-green.md (release 0.5.0 mechanics). Inconclusive covers a nondeterministic or broken witness "
            "and an unusable response. In one end-to-end run an attack defeated a suite that was admitted and earned; "
            "CAPABILITIES.md lists the adversary as wired and unmeasured."),
    tier="reference", scope="earned-green-internal",
    applies_when="reading the verdict of Earned Green's adversary step",
    concerns=["misjudging-checks", "honest-reporting"],
    phases=["verify", "report"],
    do=[
        "suite-defeated: add a check that separates the two behaviours, rerun the suite, and send the question of "
        "which implementation is correct to a human.",
        "checks-held: read which checks caught the attack; one that died on something unrelated to the task proves little.",
        "no-divergence or inconclusive: report that the attack settled nothing; an attack that could not run is never "
        "reported as one the checks defeated.",
    ],
    check=[],
    limits=["checks-held bounds the suite for this one attack; it does not certify the suite."],
    claims=[
        C("The four verdicts.", EGM, AR_H,
          "Verdicts: `checks-held` · `suite-defeated` · `no-divergence` (green attack, nothing observable"),
        C("What inconclusive covers.", EGM, AR_H,
          "separates it) · `inconclusive` (nondeterministic witness, broken witness, unusable response). An"),
        C("An unrun attack is never a defeat.", EGM, AR_H,
          "attack that could not be run is never reported as an attack the checks defeated."),
    ],
    related=["tool-awbp-adversary", "lesson-attack-the-suite-with-a-witness"],
    covers=["definition-adversary-verdicts"],
)

card(
    id="definition-awbp-no-model-calls", type="definition",
    title="awbp makes no model or network calls; subagents are your spend",
    summary=("Earned Green's awbp harness never calls a model or the network: it writes briefs and judges replies, "
             "and the only model calls are the author and adversary subagents the driving agent chooses to spawn, so "
             "spend stays under that agent's approval."),
    strength="mechanism",
    detail="START-HERE.md and Setup/earned-green.md. A design property of the tool, not a measurement.",
    tier="reference", scope="portable",
    applies_when="planning cost, credentials or network access for a task that uses Earned Green's awbp harness",
    concerns=["cost-control", "security-boundary"],
    phases=["plan", "configure"],
    do=[
        "Run awbp without an API key or provider setup; budget and approve only the subagents you spawn for the "
        f"briefs that python {EG}/awbp/awbp.py author and adversary write.",
        "Treat the repository's own test suite, which awbp runs, as able to make whatever calls it makes; awbp does "
        "not sandbox it.",
    ],
    check=[],
    limits=["The no-network property covers awbp's own steps; init, task, check and probe run the repository's test "
            "suite, which may call the network or write files."],
    claims=[
        C("No step makes a network or model call.", "START-HERE.md", "If something breaks",
          "network call or a model call — the only model calls are the subagents *you* choose to spawn in"),
        C("No provider integration is required.", EGM, "Using it",
          "**No provider integration is required.** `awbp` never calls a model. It emits briefs and judges"),
    ],
    related=["procedure-locate-awbp", "lesson-running-a-suite-is-not-a-read"],
    covers=["definition-awbp-makes-no-model-calls", "definition-no-provider-integration"],
)

card(
    id="definition-capability-activation", type="definition",
    title="A capability counts only if something activates it",
    summary=("Earned Green's capability audit counts a mechanism as part of the environment only when something runs "
             "it without a human typing its name; one that activates only by name is a script shipped alongside, "
             "which is how the audit found its two measured-positive mechanisms called by nothing."),
    strength="operational-lesson",
    detail=("CAPABILITIES.md capability audit; the two mechanisms are oracle_cli derive and commit_miner, measured "
            "positive on vextrum-era-v3-gen4 and portal-insights-era-v1 (release 0.6.2). The activation rule is the "
            "audit's framing, not a measured result."),
    tier="reference", scope="earned-green-internal",
    applies_when="adding, auditing or reporting on a mechanism in Earned Green",
    concerns=["process-overhead", "research-governance"],
    phases=["research", "configure"],
    do=[
        "For each mechanism, record what triggers it without anyone typing its name (task start, the gate, every "
        "check), or mark it opt-in.",
        "Treat a measured-positive mechanism that nothing calls as unwired work, not as a shipped capability.",
    ],
    check=[],
    limits=["Whether wiring a mechanism changes outcomes has not been measured."],
    claims=[
        C("The activation column is the one that matters.", "CAPABILITIES.md", "Capability audit",
          "The last column is the one that matters. A capability that only activates when a"),
        C("Activation only by name makes it a shipped script.", "CAPABILITIES.md", "Capability audit",
          "human types its name is not part of the environment; it is a script that ships"),
        C("The two positive mechanisms are the ones nothing calls.", "CAPABILITIES.md",
          "The finding this audit exists to state",
          "**The two mechanisms that measured POSITIVE are the two that nothing calls.**"),
    ],
    related=["lesson-unmeasured-mechanism-ships-disabled", "lesson-keep-nulls-labelled"],
    covers=["guidance-capability-must-self-activate"],
)

# ---------------------------------------------------------------- capability profiles
PROFILES = [
    # index, id, description (verbatim), purpose sentence, needs, prefers, effort, max_risk, human_gate, concern2, extra limit
    (0, "fast-low-risk", "Bounded mechanical work with strong deterministic checks.",
     "bounded mechanical work that strong deterministic checks will verify", "tool use", "low latency and low cost",
     "low", "low", False, "cost-control", None),
    (1, "balanced-daily", "Normal implementation, investigation and documentation.",
     "normal implementation, investigation and documentation", "tool use and coding", "a balanced model",
     "medium", "medium", False, "cost-control", None),
    (2, "deep-implementation", "Cross-module implementation, difficult debugging and long-horizon work.",
     "cross-module implementation, difficult debugging and long-horizon work", "tool use, coding and strong reasoning",
     "agentic coding and long context", "high", "high", False, "long-running-work", None),
    (3, "architecture-high-risk", "Security, irreversible migrations, architecture and production-critical decisions.",
     "security, irreversible migrations, architecture and production-critical decisions",
     "coding and frontier reasoning", "highest reliability", "high", "critical", True,
     "irreversible-action", "Irreversible and outward-facing actions still need explicit human approval "
     "whichever model runs them."),
    (4, "creative-design", "Divergent product, UX and visual concept work followed by deterministic validation.",
     "divergent product, UX and visual concept work that deterministic validation follows", "creative reasoning",
     "multimodal input and frontier reasoning", "high", "medium", False, "user-facing-quality",
     "The profile assumes deterministic validation after the divergent work; it does not replace it."),
    (5, "adversarial-review", "Independent review using a different family when possible.",
     "independent review, using a different model family when possible", "strong reasoning",
     "an independent model family and critique", "high", "critical", True, "self-grading",
     "A reviewing model's approval is recorded as reviewed-unverified and never counts as coverage."),
    (6, "research-worker", "Parallel source retrieval, extraction and claim normalization.",
     "parallel source retrieval, extraction and claim normalization", "tool use", "low cost and high throughput",
     "medium", "low", False, "cost-control", None),
    (7, "research-synthesizer", "Cross-source synthesis, contradiction analysis and candidate preparation.",
     "cross-source synthesis, contradiction analysis and candidate preparation", "tool use and strong reasoning",
     "long context and citation discipline", "high", "high", False, "research-governance", None),
]
for idx, pid, desc, purpose, needs, prefers, effort, max_risk, gate, c2, extra in PROFILES:
    gate_txt = ", with a human gate" if gate else ""
    limits = ["Resolution reads the expiring catalogue in Models/providers.json; an expired catalogue sets "
              "automation_allowed to false instead of guessing a model."]
    if extra:
        limits.append(extra)
    related = ["procedure-model-decision-order", "tool-model-route"]
    if pid == "adversarial-review":
        related.append("deadend-model-review-not-certifying")
    if pid == "architecture-high-risk":
        related.append("rule-human-approval-irreversible-actions")
    card(
        id=f"definition-profile-{pid}", type="definition",
        title=f"Capability profile {pid}",
        summary=(f"{pid} is Earned Green's capability profile for {purpose}: it needs {needs}, prefers {prefers}, runs "
                 f"at {effort} effort and serves tasks up to {max_risk} risk{gate_txt}."),
        strength="mechanism",
        detail=("Models/profiles.json. Profiles name capabilities, never model ids; the expiring provider catalogue "
                "maps them to selectors. No profile has been measured against outcomes, and automatic model "
                "switching stays recommendation-only (Models/README.md)."),
        tier="reference", scope="earned-green-internal",
        applies_when="choosing or resolving a capability profile for an Earned Green task or subagent",
        concerns=["model-choice", c2],
        phases=["plan", "configure"],
        do=[
            f"python {EG}/awbp/resolve_capability_profile.py --provider <anthropic-claude-code|openai-codex> "
            f"--profile {pid} --risk <risk> resolves it to a current selector; " + (
                "it accepts every risk level up to critical." if max_risk == "critical" else
                f"a risk above {max_risk} is refused as below the task risk floor."),
            "An explicit user choice of model or effort still comes first.",
        ],
        check=[],
        limits=limits,
        claims=[
            C(f"The {pid} profile: purpose, capabilities, traits, effort and maximum risk.", "Models/profiles.json",
              f"profiles/{idx}", f'"description": "{desc}"'),
            C("Profiles, never model ids.", "Models/README.md", "Model Capability Router",
              "Stable policy selects a capability profile, never a volatile model ID."),
        ],
        related=related,
        covers=[f"profile-{pid}"],
    )

# ---------------------------------------------------------------- rules
RD_DETAIL = ("Seed example in the stable Core risk-discovery module, from one product postmortem (22 defects in one "
             "build); a prompt for thinking about this task's surfaces, not a checklist item.")

card(
    id="rule-fresh-deploy-from-zero", type="rule",
    title="Test a cold start from nothing as an acceptance check",
    summary=("Treat a deploy from zero (empty database, fresh environment, first start) as an acceptance test: in one "
             "real build a fresh deploy failed because no entrypoint applied the schema."),
    strength="stable-rule", detail=RD_DETAIL,
    tier="supporting", scope="portable",
    applies_when="the change touches schema, migrations, entrypoints, configuration or anything a new environment must set up",
    concerns=["environment-setup", "false-completion"],
    phases=["verify"],
    do=[
        "Stand the system up from nothing (empty database, clean environment, first start) and run its acceptance checks there.",
        "Check that some entrypoint applies every schema, migration and seed the system needs.",
    ],
    check=[chk("A run from an empty environment reached a working state and passed its acceptance checks.")],
    limits=["One real case from one postmortem; the risk-discovery list is a seed for thinking, not a rubric."],
    claims=[
        C("Fresh deploy as an acceptance test.", RD, RD_H,
          f"**fresh-deploy** {D} cold-start from zero as an acceptance test. Real case: a"),
        C("The real case.", RD, RD_H, "fresh deploy failed because NO entrypoint applied the schema."),
    ],
    related=["rule-derive-risks-from-real-surfaces", "rule-migration-compatibility-plan"],
    covers=["definition-fresh-deploy"],
)

card(
    id="rule-defer-ambiguous-values", type="rule",
    title="Flag a genuinely ambiguous value for review instead of guessing",
    summary=("When a source value is genuinely ambiguous (for example a dual rating such as 2,500 ekW with 2,250 "
             "standby), pin the behaviour as defer or flag for review, never a guess: in one real build guessing gave "
             "results that depended on the tier and were unstable."),
    strength="stable-rule", detail=RD_DETAIL,
    tier="supporting", scope="portable",
    applies_when="extracted or ingested values can be read more than one way (dual figures, conflicting units, unclear qualifiers)",
    concerns=["data-semantics", "spec-ambiguity"],
    phases=["plan", "implement"],
    do=[
        "Decide in advance which values count as genuinely ambiguous and route them to a flagged, reviewable state.",
        "Test that an ambiguous input is flagged, not resolved to one reading.",
    ],
    check=[chk("A test feeds a genuinely ambiguous value and asserts it is flagged for review.")],
    limits=["Applies to genuinely ambiguous values; a value a documented rule resolves should be resolved by that rule."],
    claims=[
        C("Ambiguity defer: the pinned behaviour is defer or flag.", RD, RD_H,
          f"**ambiguity-defer** {D} when a value is genuinely ambiguous (e.g. dual ratings"),
        C("Never guess.", RD, RD_H,
          '"2,500 ekW (2,250 standby)"), the pinned behavior is DEFER/flag for review,'),
        C("Guessing made results unstable.", RD, RD_H,
          "never guess; guessing produced tier-dependent, unstable results."),
    ],
    related=["rule-behaviour-changing-ambiguity-blocks-completion", "rule-settle-domain-invariants-up-front"],
    covers=["definition-ambiguity-defer"],
)

card(
    id="rule-single-writer-for-result-artifacts", type="rule",
    title="Give every result file a single writer",
    summary=("Make sure exactly one process writes each result artifact: in one real build a stray background process "
             "double-wrote a results file, leaving 353 lines against 198."),
    strength="stable-rule", detail=RD_DETAIL,
    tier="supporting", scope="portable",
    applies_when="a run, job or loop writes result files while other processes or earlier runs may still be active",
    concerns=["nondeterministic-output", "long-running-work"],
    phases=["implement", "verify"],
    do=[
        "Before a run, check that no other process (a leftover background job, a second loop) writes the same output "
        "path; stop it or give each run its own path.",
        "Check the written file's row or line count against what the run itself produced.",
    ],
    check=[chk("The result file's line count matches the count the run itself reported.")],
    limits=["One real case; the source names the requirement, not a locking method."],
    claims=[
        C("Result artifacts need a single writer.", RD, RD_H,
          f"**artifact-concurrency** {D} result artifacts need a single writer. Real case:"),
        C("The real case.", RD, RD_H, "a stray background process double-wrote a results file (353 vs 198 lines)."),
    ],
    related=["lesson-evidence-write-once"],
    covers=["definition-artifact-concurrency"],
)

card(
    id="rule-take-fixture-shape-from-producer", type="rule",
    title="Take fixture shapes from the real producer, not from your own code",
    summary=("When you write both an implementation and the fixtures that test it, the tests only certify your own "
             "consistency; take each fixture's shape from the real producer of that data and run the path for real."),
    strength="stable-rule",
    detail=("Setup/evidence-and-external-corroboration.md, from one Earned Green incident (a suite that certified the "
            "author's consistency, not the system's behaviour); the external support cited there is secondhand."),
    tier="supporting", scope="portable",
    applies_when="you write the fixtures, stubs or sample data for code you also wrote",
    concerns=["self-grading", "misjudging-checks"],
    phases=["implement", "verify"],
    do=[
        "Capture a real sample from the producing system (API response, file, query result) and build fixtures from "
        "it instead of from the shape your code expects.",
        "Run the path once against the real producer, or a recording of it, before trusting fixture-based tests.",
    ],
    check=[chk("Every fixture traces to a sample captured from its producer.", "judgement")],
    limits=["One recorded incident; how often self-shaped fixtures hide defects is not measured."],
    claims=[
        C("Writing both implementation and fixture certified only self-consistency.", EV,
          "2. Tests that agree with themselves prove nothing",
          "**Ours.** Writing both the implementation and its fixture produced a suite that"),
        C("The discipline: take the shape from the producer.", EV, "2. Tests that agree with themselves prove nothing",
          "came out of it is *take the shape from the producer and run it for real*."),
    ],
    related=["rule-independent-evaluation-fixtures", "lesson-test-double-invents-failures"],
    covers=["guidance-take-shape-from-producer"],
)

card(
    id="rule-canary-call-before-paid-comparison", type="rule",
    title="Spend one canary call before a paid comparison on an untried fixture",
    summary=("Before paying for a comparison on a fixture with no valid paid history, spend exactly one call on the "
             "cheapest arm, approve the main stage separately from that validated canary record, and never count "
             "the canary as a trial."),
    strength="stable-rule",
    detail=("Benchmark protocol in Setup/adaptive-modes.md (release 0.4.0). Applied in release 0.6.2: a bare canary "
            "of 100 stopped the vextrum-dataflow-era-v1 campaign under its saturation brake, and a gray-zone canary "
            "of 57 (0 to 100 scale) on portal-insights-era-v1 needed an explicit owner decision."),
    tier="supporting", scope="portable",
    applies_when="you are about to spend paid model calls comparing agents, models or setups on a new fixture",
    concerns=["evaluation-validity", "cost-control"],
    phases=["plan", "research"],
    do=[
        "Run one call on the cheapest arm of the new fixture and validate its record (it ran, the grader scored it, "
        "nothing leaked).",
        "Seek approval for the main stage with that record attached; the canary's own approval does not cover the main runs.",
        "Keep the canary out of trial counts and arm means.",
    ],
    check=[chk("The trial list excludes the canary, and the main-stage approval cites the canary record.")],
    limits=["A canary shows the fixture works and is not saturated; one call says nothing about which arm is better."],
    claims=[
        C("The canary rule.", AM, "Benchmark protocol",
          "- **The canary rule.** A fixture with no valid paid history gets exactly one call on the cheapest arm; the "
          "main stage needs separate approval built from a validated canary record. The canary is not a trial."),
        C("A canary at the ceiling stopped a campaign.", M, "release_0_6_2_delta",
          "a fresh bare-vanilla canary scored 100 and the registered saturation brake stopped the campaign"),
    ],
    related=["lesson-easy-tasks-cannot-show-lift", "procedure-preregister-comparisons"],
    covers=["guidance-canary-rule"],
)

card(
    id="rule-keep-checks-hidden-from-compared-arms", type="rule",
    title="Keep grading checks out of every compared arm's reach",
    summary=("When comparing agents or setups, keep the grading checks on the harness side where the arms cannot read "
             "them; a control arm that can read the checks measures the checks as context, a lesson Earned Green paid "
             "for by discarding 11 calls of one campaign."),
    strength="stable-rule",
    detail="Benchmark protocol in Setup/adaptive-modes.md (release 0.4.0): one contaminated campaign, 11 calls discarded.",
    tier="supporting", scope="portable",
    applies_when="you run a comparison, A/B test or benchmark between agents, prompts or setups",
    concerns=["evaluation-validity", "gaming-the-grader"],
    phases=["plan", "research"],
    do=[
        "Store grading checks, hidden oracles and expected outputs outside every arm's workspace and apply them only "
        "at grading time.",
        "Before the first run, list what each arm can read and confirm no grader, expected output or check script is in it.",
    ],
    check=[chk("No arm's workspace or prompt contains the grading checks or expected outputs.")],
    limits=["An arm designed to iterate against failing checks (a loop arm) gets them by design; the rule protects "
            "the arms that are not meant to see them."],
    claims=[
        C("Checks are harness-side.", AM, "Benchmark protocol",
          "- **Checks are harness-side.** If the control arm can read the checks, you are measuring the checks as "
          "context, not measuring the loop. We learned this by contaminating a campaign and discarding 11 calls."),
    ],
    related=["lesson-passing-your-own-target-is-not-evidence", "lesson-fixture-leak-inflates-score"],
    covers=["guidance-checks-harness-side"],
)

card(
    id="rule-empty-check-suite-is-not-evidence", type="rule",
    title="A check suite with nothing executable is not completion evidence",
    summary=("Do not accept completion on a check suite that contains nothing executable: require at least one "
             "runnable check or a recorded, re-runnable verification command, as Earned Green's pre-submit gate does "
             "instead of ever accepting nothing."),
    strength="stable-rule",
    detail=("Setup/adaptive-modes.md and awbp/pre_submit_gate.py, which counts acceptance, differential, property and "
            "finding checks as executable. A design rule of the gate, not a measured result."),
    tier="supporting", scope="portable",
    applies_when="accepting work whose check suite may hold only inspections, sweeps or nothing at all",
    concerns=["false-completion", "misjudging-checks"],
    phases=["verify"],
    do=[
        "Before accepting a green, count the checks that actually execute something (a command, a differential run, "
        "a data property, a finding's proving command).",
        "If none do, require a recorded verification command and re-run it; an inspection list alone is not execution.",
    ],
    check=[chk("At least one executable check or recorded verification command ran at acceptance time.")],
    limits=["In Earned Green a suite of only symbol-sweep checks counts as nothing executable."],
    claims=[
        C("The gate never accepts nothing.", AM, "Evidence is generated, not transcribed",
          f"If a suite contains nothing executable, the gate falls back to demanding recorded verification commands "
          f"{D} it never accepts nothing."),
        C("The gate's failure when nothing is executable.", "awbp/pre_submit_gate.py", "",
          "lean evidence requires an executable check in the suite or at least one recorded verification command"),
    ],
    related=["lesson-empty-result-is-not-a-pass", "tool-pre-submit-gate", "rule-reexecution-not-reported-green"],
    covers=["guidance-gate-never-accepts-nothing"],
)

card(
    id="rule-eg-model-mapping-changes-gated", type="rule",
    title="Earned Green: change profile-to-model mappings only after verification and evals",
    summary=("Earned Green's stable profile-to-model mappings change only after official-source verification, "
             "routing tests and outcome evals; weekly research may only propose a refreshed provider catalogue "
             "inside a candidate package."),
    strength="stable-rule",
    detail="Models/README.md, Refresh and promotion.",
    tier="reference", scope="earned-green-internal",
    applies_when="refreshing Earned Green's provider catalogue or changing which model a capability profile resolves to",
    concerns=["model-choice", "research-governance"],
    phases=["research", "configure"],
    do=[
        "Put a proposed catalogue refresh in a research candidate package, not directly into Models/providers.json.",
        "Before promotion, verify each model against the provider's official documentation and run the routing tests "
        "and outcome evals.",
    ],
    check=[],
    limits=["Promotion still goes through the human-approved promotion step for candidates."],
    claims=[
        C("Research may only propose a catalogue refresh.", "Models/README.md", "Refresh and promotion",
          "Weekly research may propose a refreshed provider catalog inside a candidate package."),
        C("Stable mappings change only after verification and evals.", "Models/README.md", "Refresh and promotion",
          "Stable mappings change only after official-source verification, routing tests and outcome evals."),
    ],
    related=["rule-research-promotion", "tool-model-route"],
    covers=["guidance-stable-mapping-change-gate"],
)

card(
    id="rule-model-switching-recommendation-only", type="rule",
    title="Keep automatic model switching a recommendation until evals back it",
    summary=("Let automation recommend a model, not switch it, until A/B evals on the repository's own tasks show "
             "better outcome quality after accounting for cost and latency; Earned Green holds its router to this, "
             "and its cost router is still unmeasured."),
    strength="stable-rule",
    detail="Models/README.md decision order; release 0.6.4 records the cost router as wired but unmeasured (n=1).",
    tier="reference", scope="portable",
    applies_when="building or configuring automation that picks a model or reasoning effort for a task",
    concerns=["model-choice", "process-overhead"],
    phases=["configure", "plan"],
    do=[
        "Present an automatic model or effort choice as a recommendation scoped to one session, task or subagent, "
        "keeping the user's explicit choice and default.",
        "Adopt automatic switching only after an A/B comparison on the repository's own tasks shows better outcomes "
        "net of cost and latency.",
    ],
    check=[],
    limits=["No such A/B evaluation exists yet in Earned Green."],
    claims=[
        C("Automatic switching stays recommendation-only.", "Models/README.md", "Decision order",
          "Automatic switching remains recommendation-only until repository A/B evals show better outcome quality "
          "after accounting for cost and latency."),
        C("The cost router is wired but unmeasured.", M, "release_0_6_4_delta",
          "the cost router is WIRED but UNMEASURED (n=1)"),
    ],
    related=["procedure-model-decision-order", "lesson-unmeasured-mechanism-ships-disabled"],
    covers=["guidance-auto-switching-recommendation-only"],
)


# ---------------------------------------------------------------- accounting
EXISTING = {
    "definition-candidate-package-contents": "rule-candidate-package-contents",
    "definition-capture-shape": "procedure-write-capture",
    "definition-claude-contract-not-law": "procedure-earned-green-startup",
    "definition-codex-contract-not-law": "procedure-earned-green-startup",
    "definition-operating-contracts-reference-only": "procedure-earned-green-startup",
    "definition-closed-world": "rule-classify-open-or-closed-world",
    "definition-open-world": "rule-classify-open-or-closed-world",
    "definition-suspicious-literal-lists": "rule-classify-open-or-closed-world",
    "definition-suspicious-no-unknown-behavior": "rule-classify-open-or-closed-world",
    "definition-suspicious-regex-alternations": "rule-classify-open-or-closed-world",
    "definition-suspicious-value-branches": "rule-classify-open-or-closed-world",
    "definition-differential-check": "rule-unexpected-output-diff-is-regression",
    "definition-distribution-coverage": "rule-measure-input-distribution-first",
    "definition-domain-invariants": "rule-settle-domain-invariants-up-front",
    "definition-fact-ledger": "tool-fact-ledger",
    "definition-finding-check": "rule-findings-close-by-proof-not-prose",
    "definition-frozen-suite-digest": "rule-eg-frozen-suite-add-only",
    "definition-importerror-check-is-vacuous": "lesson-check-must-be-seen-red",
    "definition-vacuity-gate-red-before": "lesson-check-must-be-seen-red",
    "definition-independent-check-suite": "rule-reexecution-not-reported-green",
    "definition-ledger-row-fields": "rule-requirement-ledger",
    "definition-oracle-plan-weak": "tool-oracle-plan",
    "definition-property-check": "rule-failing-data-property-is-a-requirement",
    "definition-provenance-rank-authored": "tool-coverage-manifest",
    "definition-provenance-rank-diff-derived": "tool-coverage-manifest",
    "definition-refuse-to-grade": "tool-calibration-gate",
    "guidance-calibration-refusal-only-stops-false": "tool-calibration-gate",
    "definition-risk-seeds-not-rubric": "rule-derive-risks-from-real-surfaces",
    "definition-silent-failure": "rule-make-io-failures-loud",
    "definition-suspicious-tests-mirror-production": "rule-independent-evaluation-fixtures",
    "definition-symbol-sweep-check": "rule-analyze-change-impact",
    "definition-verdicts": "rule-verdicts-need-evidence",
    "definition-verdict-values": "rule-verdicts-need-evidence",
    "definition-verifier-validity": "rule-validate-the-validator-first",
    "guidance-capture-10-to-30-inputs": "procedure-write-capture",
    "guidance-capture-decisions-not-layout": "procedure-write-capture",
    "guidance-capture-inputs-from-documented-examples": "procedure-write-capture",
    "guidance-commit-miner-you-choose": "tool-commit-miner",
    "guidance-declare-production-state-location": "lesson-ask-where-state-lives",
    "guidance-one-trial-per-arm-not-answer": "lesson-single-trial-not-verdict",
    "guidance-single-trial-not-verdict": "lesson-single-trial-not-verdict",
    "guidance-three-trials-per-arm": "lesson-single-trial-not-verdict",
    "definition-reviewed-unverified": "deadend-model-review-not-certifying",
    "definition-silent-defect-rate": "procedure-measure-silent-defect-rate",
    "definition-divergence-witness": "tool-awbp-adversary",
    "guidance-adversary-bounds-not-certifies": "tool-awbp-adversary",
    "guidance-read-which-check-caught-attack": "tool-awbp-adversary",
    "guidance-unrun-attack-not-defeat": "tool-awbp-adversary",
    "guidance-which-is-correct-goes-to-human": "tool-awbp-adversary",
    "definition-not-earned-hunk": "tool-awbp-probe",
    "definition-fix-commit-free-oracle": "tool-oracle-cli-derive",
    "guidance-fix-commits-are-free-oracles": "finding-diff-derived-predicates-narrow",
    "definition-envelope-pins": "tool-oracle-cli-guards",
    "definition-execution-strategies": "tool-execution-strategy",
    "definition-facts-store-rediscovery": "tool-facts-store",
    "guidance-pure-refactor-no-red-before": "tool-awbp-author-admit",
    "guidance-discriminates-not-correct": "tool-awbp-author-admit",
    "guidance-clean-context-avoids-shared-assumptions": "tool-awbp-author-admit",
    "guidance-rebrief-author-not-handwrite": "tool-awbp-author-admit",
    "guidance-no-test-command-tell-human": "tool-awbp-init",
    "guidance-red-baseline-refused": "tool-awbp-init",
    "guidance-read-agent-prompt-appendix": "tool-awbp-task",
    "guidance-stop-if-tool-missing": "procedure-locate-awbp",
    "guidance-give-valid-ref": "finding-valid-variant-kills-format-pinning",
    "guidance-loop-worth-quality-of-checks": "lesson-more-loops-cannot-find-unseen-defect",
    "guidance-guidance-travels-with-failures": "tool-awbp-check",
    "guidance-harness-writes-evidence": "deadend-agent-transcribed-evidence",
    "guidance-fixture-admission-gate": "tool-fixture-admission",
    "guidance-modes-for-cost-and-governance": "deadend-mode-ladder-zero-lift",
    "guidance-unmeasured-mechanism-ships-off": "lesson-unmeasured-mechanism-ships-disabled",
    "guidance-select-profile-not-model-id": "procedure-model-decision-order",
    "guidance-do-not-invent-model-id": "procedure-model-decision-order",
    "guidance-record-model-resolution": "procedure-model-decision-order",
    "guidance-record-actual-model-effort": "procedure-model-decision-order",
    "guidance-model-recommend-scoped": "procedure-model-decision-order",
}

CAND = ("candidate-only: Runtime/adaptive-modes.json has status candidate and design section 3 leaves its items "
        "uncarded by default")
EXCLUDED = {
    "definition-breadth-telemetry-only": CAND + "; the stable-guide statement (breadth predicts nothing) is in deadend-mode-ladder-zero-lift",
    "definition-capability-durable-checkpoints": CAND + "; the continuity axis is described from Setup/adaptive-modes.md in definition-eg-modes",
    "definition-capability-session-handoff-state": CAND + "; the continuity axis is described from Setup/adaptive-modes.md in definition-eg-modes",
    "definition-capability-spec-synthesis": CAND + "; the clarity axis is described from Setup/adaptive-modes.md in definition-eg-modes",
    "definition-clarity-axis": CAND + "; duplicate of definition-clarity-continuity-axes, carded in definition-eg-modes",
    "definition-continuity-axis": CAND + "; duplicate of definition-clarity-continuity-axes, carded in definition-eg-modes",
    "definition-consequence-axis": CAND + "; that only consequence selects a mode is carded from the stable guide in definition-eg-modes",
    "definition-critical-consequence-signals": CAND + " (router signal lists)",
    "definition-high-consequence-signals": CAND + " (router signal lists)",
    "definition-medium-consequence-signals": CAND + " (router signal lists)",
    "definition-critical-governance-additions": CAND + "; duplicate of definition-adaptive-mode-critical, carded in definition-eg-modes",
    "definition-mode-critical": CAND + "; duplicate of definition-adaptive-mode-critical, carded in definition-eg-modes",
    "definition-mode-lite": CAND + "; duplicate of definition-adaptive-mode-lite, carded in definition-eg-modes",
    "definition-mode-standard": CAND + "; duplicate of definition-adaptive-mode-standard, carded in definition-eg-modes",
    "definition-standard-quality-control-loop": CAND + "; also restates the 0.4.0 loop framing that release 0.6.0 scoped (see deadend-scaffolding-no-correctness-lift)",
    "definition-trivial-boundary": CAND + "; the lite-mode size limit (4 requirements, 2 files) is stated from the stable guide in definition-eg-modes",
    "definition-underspecified-signal": CAND + " (router signal lists)",
    "definition-well-specified-signal": CAND + " (router signal lists)",
    "definition-engineer-the-loop": CAND + "; as an unqualified principle it also predates the release 0.6.0 retraction (current position: deadend-scaffolding-no-correctness-lift, finding-forcing-loop-hard-families)",
    "definition-bootstrap-chain-stated-once": "not guidance: a note on where the bootstrap chain is written (AGENTS.md, not CLAUDE.md); the chain itself is carded in procedure-earned-green-startup",
    "definition-corpus-fakeable": "candidate-only: capture_adversary exists only in a Research candidate package (no awbp module), and Setup/evidence-and-external-corroboration.md says no automatic caller runs it",
    "guidance-capture-adversary-manual-only": "candidate-only: describes the scope of capture_adversary, which exists only in a Research candidate package",
    "definition-retroactive-calibration-triad": "candidate-only: oracle_bootstrap is listed as not promoted in release_0_6_3_delta",
    "definition-mcp-five-read-tools": "stale: README.md no longer says five tools; the MCP server now exposes eg_-prefixed knowledge and capability tools (awbp/mcp_server.py). The read-only design is carded in tool-mcp-server (see issue D-mcp-tool-rename)",
    "guidance-reviewer-must-return-predicates": "candidate-only: the tiered review gate (tiered_loop) remains candidate-only per release_0_6_3_delta and release_0_6_4_delta; the portable half (ask a reviewer for checkable predicates) is in deadend-model-review-not-certifying",
    "guidance-tiered-review-opt-in": "candidate-only: describes the opt-in scope of the tiered review gate, which remains candidate-only per the manifest",
    "guidance-council-agreement-not-evidence": "candidate-only: describes how the support council's invariants enter a suite; the council ships disabled and is candidate-only (release_0_6_3_delta)",
    "guidance-council-only-high-ambiguity-design": "not guidance: a research priority for benchmarking a disabled mechanism; also conflicts with BENCHMARKS.md, which records a council arm on one design task (see issue D-council-never-run)",
    "guidance-no-default-strategy": "stale: README.md says there is no default strategy, but awbp task now proposes one (low confidence, execution_strategy.propose); the durable part, no winning strategy, is in finding-strategy-comparison-n1-no-winner and tool-execution-strategy (see issue D-strategy-default)",
    "guidance-quality-from-frozen-suite": "stale: the release 0.4.0 one-sentence claim that quality comes from the frozen loop was scoped by release 0.6.0 (null on in-context tasks) and 0.6.2 (positive only on two hard families); current position in finding-forcing-loop-hard-families and deadend-scaffolding-no-correctness-lift",
    "guidance-protected-files-unknown-to-bare-arms": "not guidance: an open limitation of the release 0.4.0 benchmark protocol (three trials invalidated), listed under what is still unknown; no source turns it into a rule",
}

ISSUES = [
    {"id": "D-mcp-tool-rename",
     "title": "MCP tools were renamed with an eg_ prefix; README and several cards still use the old names and count",
     "detail": ("awbp/mcp_server.py exposes eg_oracle_plan, eg_host_rules, eg_check_calibration, eg_coverage_manifest "
                "and eg_demo (renamed from v1 with the eg_ prefix, behaviour unchanged), seven eg_ knowledge tools and "
                "further v2.1 capability tools. Inventory item definition-mcp-five-read-tools quotes 'Five tools: "
                "oracle_plan, ...', which README.md no longer contains. Existing cards still name the pre-rename tools: "
                "tool-calibration-gate ('Over MCP: check_calibration'), tool-oracle-plan ('the oracle_plan tool'), "
                "tool-host-rules ('MCP: host_rules'), tool-awbp-demo ('the demo tool'), and tool-mcp-server lists only "
                "the five v1 capability tools. For the curator: check whether the old names are still accepted."),
     "sources": ["awbp/mcp_server.py", "README.md", "CAPABILITIES.md"]},
    {"id": "D-earned-definition-vs-optional-adversary",
     "title": "'Earned only if all three hold' versus an optional adversary step and a probe-only EARNED verdict",
     "detail": ("Setup/earned-green.md defines a green as earned only if the vacuity gate, the necessity probe and "
                "adversarial review all hold. START-HERE.md makes the adversary step optional ('Optionally, for work "
                "you want to be sure about'), and awbp probe prints EARNED from the necessity probe alone. "
                "definition-earned-green states both and limits the probe verdict."),
     "sources": ["Setup/earned-green.md", "START-HERE.md"]},
    {"id": "D-adaptive-modes-status",
     "title": "Runtime/adaptive-modes.json is marked candidate while the manifest points to it and the router applies it",
     "detail": ("The stable manifest's adaptive_modes key names Runtime/adaptive-modes.json, CAPABILITIES.md says the "
                "mode ladder runs on every task, and Setup/adaptive-modes.md (0.4.0 architecture the manifest keeps "
                "authoritative) describes the modes; the file itself has status candidate and knowledge.py treats it "
                "as a candidate-only source. Batch D carded the modes from the Setup guide (definition-eg-modes) and "
                "excluded the JSON's items as candidate-only."),
     "sources": ["Runtime/adaptive-modes.json", "Runtime/stable/manifest.json", "Setup/adaptive-modes.md",
                 "CAPABILITIES.md", "awbp/knowledge.py"]},
    {"id": "D-check-kinds-count",
     "title": "Guides name five check kinds; the harness runs seven",
     "detail": ("Core/knowledge-modules/verification-loop.md and Setup/adaptive-modes.md list acceptance, differential, "
                "symbol-sweep, property and finding. awbp/harness_checks.py also runs e2e and derived checks (derived "
                "= oracle_cli pins, promoted in release 0.6.0 as 'the harness derived check kind')."),
     "sources": ["Core/knowledge-modules/verification-loop.md", "Setup/adaptive-modes.md", "awbp/harness_checks.py",
                 "Runtime/stable/manifest.json"]},
    {"id": "D-council-never-run",
     "title": "Support council 'never run' versus a council arm in the execution-strategy benchmark",
     "detail": ("CAPABILITIES.md (section D) and awbp/execution_strategy.py say the support council has never been run. "
                "BENCHMARKS.md records a cheap + reviewer + council arm on one design task (support roles as in-session "
                "subagents), which finding-council-beat-reviewer-not-solo cards. Either the benchmark arm is a different "
                "construct from the shipped council, or the 'never run' wording is stale."),
     "sources": ["CAPABILITIES.md", "awbp/execution_strategy.py", "BENCHMARKS.md"]},
    {"id": "D-strategy-default",
     "title": "README says there is no default strategy; awbp task proposes one",
     "detail": ("README.md: 'There is no winner, so there is no default.' Release 0.6.4 describes the strategy as "
                "DECLARED, not defaulted. awbp/execution_strategy.py now proposes a strategy at task start (confidence "
                "low, council and full never proposed), as tool-execution-strategy states. A proposal the user can "
                "override is close to a default; the README wording predates it."),
     "sources": ["README.md", "Runtime/stable/manifest.json", "awbp/execution_strategy.py"]},
    {"id": "D-covers-independent-check-suite",
     "title": "rule-eg-frozen-suite-add-only lists definition-independent-check-suite in covers without stating it",
     "detail": ("definition-independent-check-suite ('work is verified by an independent check suite, not by your own "
                "claims') is in the covers of rule-eg-frozen-suite-add-only, whose summary, do, check and limits speak "
                "only of the frozen, add-only suite. Batch D accounted the item to rule-reexecution-not-reported-green, "
                "which states it; the curator may want to drop it from the other card's covers."),
     "sources": ["Core/knowledge-modules/verification-loop.md"]},
]


def build_card(kw):
    out = {
        "id": kw["id"], "type": kw["type"], "title": kw["title"], "summary": kw["summary"], "status": "current",
        "evidence": {"strength": kw["strength"], "detail": kw["detail"]},
        "tier": kw["tier"], "scope": kw["scope"], "applies_when": kw["applies_when"], "concerns": kw["concerns"],
        "phases": kw["phases"], "do": kw["do"], "check": kw.get("check", []), "limits": kw.get("limits", []),
        "claims": [], "related": kw.get("related", []), "superseded_by": None, "covers": kw["covers"], "tool": None,
    }
    problems = []
    for c in kw["claims"]:
        try:
            section = knowledge.located_section(REPO, c["path"], c["locator"])
        except Exception as exc:  # noqa: BLE001
            problems.append(f"{kw['id']}: {c['path']} > {c['locator']}: {exc}")
            continue
        if c["quote"] not in section:
            problems.append(f"{kw['id']}: quote not found at {c['path']} > {c['locator']}: {c['quote'][:80]}")
            continue
        out["claims"].append({"text": c["text"],
                              "source": {"path": c["path"], "locator": c["locator"], "quote": c["quote"]},
                              "section_hash": knowledge.section_hash(section)})
    return out, problems


def main():
    gap = json.loads((HERE / "accounting-gap-after-ABC.json").read_text(encoding="utf-8-sig"))["unaccounted"]
    cards_dir = REPO / "Knowledge/data/cards"
    problems, accounting = [], {}
    new_ids = [kw["id"] for kw in CARDS]
    for kw in CARDS:
        if not (kw["id"].startswith("definition-") or kw["id"].startswith("rule-")):
            problems.append(f"{kw['id']}: prefix not owned by batch D")
        # Ids were checked against the other batches' cards before the first run; reruns overwrite only these.
        target = cards_dir / f"{kw['id']}.json"
        card_json, probs = build_card(kw)
        problems += probs
        for inv in kw["covers"]:
            if inv in accounting:
                problems.append(f"{inv} covered twice")
            accounting[inv] = kw["id"]
        if not probs:
            target.write_text(json.dumps(card_json, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    for inv, cid in EXISTING.items():
        if inv in accounting:
            problems.append(f"{inv} both new and existing")
        if not (cards_dir / f"{cid}.json").exists():
            problems.append(f"{inv}: existing card {cid} missing")
        accounting[inv] = cid
    for inv in EXCLUDED:
        if inv in accounting:
            problems.append(f"{inv} both excluded and carded")
        accounting[inv] = "excluded"
    missing = [i for i in gap if i not in accounting]
    extra = [i for i in accounting if i not in gap]
    if missing or extra:
        problems.append(f"accounting mismatch: missing {missing} extra {extra}")
    ordered = {i: accounting[i] for i in gap if i in accounting}
    (HERE / "batch-D-accounting.json").write_text(
        json.dumps({"batch": "D", "accounting": ordered}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "batch-D-exclusions.json").write_text(json.dumps(
        {"exclusions": [{"inventory_id": k, "reason": v} for k, v in EXCLUDED.items()]},
        indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    (HERE / "batch-D-issues.json").write_text(
        json.dumps({"issues": ISSUES}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for kw in CARDS:
        if len(kw["summary"]) > 300:
            problems.append(f"{kw['id']}: summary {len(kw['summary'])} chars")
        if len(kw["title"]) > 80:
            problems.append(f"{kw['id']}: title {len(kw['title'])} chars")
    counts = {}
    for v in ordered.values():
        k = "excluded" if v == "excluded" else ("new" if v in new_ids else "existing")
        counts[k] = counts.get(k, 0) + 1
    print(f"cards: {len(CARDS)}  accounting: {len(ordered)} of {len(gap)}  {counts}")
    for p in problems:
        print("PROBLEM:", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
