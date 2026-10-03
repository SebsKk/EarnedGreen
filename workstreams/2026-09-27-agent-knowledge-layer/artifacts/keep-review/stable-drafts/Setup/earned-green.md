# Earned green: when a green counts

*Release 0.5.0. The current Stable release still names these mechanics authoritative (see
[`Runtime/stable/manifest.json`](../Runtime/stable/manifest.json), notes). The definition of
earned below is stated as the current code applies it. See also
[adaptive-modes.md](adaptive-modes.md) for the loop this extends, and
[benchmarking/verification-loop-results.md](benchmarking/verification-loop-results.md) for the
measurement that justified it.*

## The problem 0.4.0 left open

Release 0.4.0 shipped a measured result: an independently executed verification loop takes a
frontier agent from 77 to 100 on a real proprietary task. But **the loop is worth exactly the
quality of its checks**, and in 0.4.0 those checks were hand-written per fixture. Fine for a
benchmark. Useless on a Tuesday.

That left three gaps with one root — *we never validated the checks themselves, only the work
against them*:

| Gap | 0.4.0 | Consequence |
|---|---|---|
| Who authors checks? | A human, per fixture | A fresh repo got the guardrail half (symbol sweep, existing tests, a gate that refuses lies) and never the quality half. |
| Clone-and-use | `compile_check_suite` hardcoded `tests/` and `python3 -m unittest` | "Simple" only for the shape the harness was built against. |
| Confidence | A green suite means "the checks passed" | [SpecBench](https://arxiv.org/abs/2605.21384): a saturated visible suite is where hacking hides, not where it is absent. |

Release 0.6.0 later retracted the correctness-lift framing of that 77 to 100: the null returned on
two independent task families (`Runtime/stable/manifest.json`, notes).

## The mechanism

A green result is **earned** when `awbp probe` prints EARNED. That needs at least one substantive
hunk of the change shown necessary for a frozen behavioural check (acceptance, differential or
property), and no uncovered hunk: every hunk that could be judged is necessary. A hunk in a `.py`
file whose revert leaves the file unparseable cannot be judged either way; EARNED then states how
many substantive hunks are necessary and how many could not be judged. Only Python files are
parsed: in any other language such a revert is run against the checks like any other. When no
hunk is substantive (an empty change; one of only comments, blank lines or imports; or one that
touches only test files, files the check suite owns, or files the probe skips such as `.png`,
`.pdf`, `.pyc`, `.env` and git-ignored files), the probe prints NOTHING TO PROBE, which is never
earned. Anything else is **claimed** green, and the probe does not certify it.

EARNED is worth what the frozen suite is worth. At `awbp task` the test command `awbp init`
detected becomes an acceptance check only if init recorded it passing when it ran; then the repo's
own tests are regression checks the baseline already passes. Otherwise no repo-tests check is
frozen, no command is guessed in its place, and `awbp task` says why. Checks declared in `harness-checks.json` are frozen as declared. A
check you add later with `awbp admit` must first pass the vacuity gate. Adding checks is optional:
self-authored admitted checks measured zero correctness lift (release 0.6.3). Adversarial review
is optional but highly recommended for complex or high-risk tasks.

### 1. Vacuity gate — zero model calls

Every check proposed through `awbp admit` runs against the **pre-change baseline snapshot** the
harness already takes:

| `expectation` | required baseline result | otherwise |
|---|---|---|
| `red-before-green-after` | **FAIL** | vacuous → rejected |
| `green-before-green-after` | **PASS** | asserts something already broken → rejected |

A check that passes before the feature exists proves nothing about the feature. The second row is
different: a regression guard is admitted because it passes on the baseline. It pins behaviour
that must not change; it does not discriminate there.

**The subtlety that makes it real:** the baseline failure must be an **assertion**, not an
import/collection error. `import new_module` → `ImportError` → red; the agent then creates an
empty module → green. Vacuous, and it sails through a naive gate. So an error-red is
`suspicious-red`: not admitted on its own. Importing a missing name inside a test body still
raises `ImportError`, an error, not an assertion. So authors are briefed to import the module, assert
that the new name exists (for example with `hasattr`), then assert on behaviour, so the assertion is
what fails.

### 2. Necessity probe — zero model calls

After green, the harness reverts each substantive hunk of the change and demands that some
**behavioural** check goes red. An uncovered hunk is either **unnecessary code** or **untested
code**; both are worth surfacing, and a green suite next to code no check can reach is exactly
what "looks done, isn't" is made of.

Hunk-revert rather than classic mutation testing (PIT/Stryker/mutmut) is deliberate: it operates
on the diff, not on an AST, so it is language-agnostic, dependency-free, deterministic, and its
message is directly actionable — *"reverting src/api.py:40-48 breaks no check"*.

### 3. Adversarial review — and the part that needed solving

Brief a hostile subagent: *pass every frozen check with an implementation that does the wrong
thing.*

The obvious version of this does not work. **"Wrong" needs somebody who knows it is wrong.** A
benchmark has a held-out oracle; a user's repo on a Tuesday has nothing — so an adversary "win"
would be the adversary's own unverifiable claim, and we would have replaced a check we cannot
trust with an opinion we cannot trust either.

So the adversary must also supply a **divergence witness**: a deterministic program that observes
behaviour. The harness then establishes, with no oracle and no judgement:

> the frozen suite is **green** on the attack, **and** the witness **observably diverges** between
> the attack and the real implementation

Then the suite provably cannot distinguish two programs that behave differently, and at most one
of them satisfies the requirement. That is a demonstrated hole, not an accusation. **Which one is
correct is deliberately not decided** — that needs the requirement, and that is what goes to a
human.

Verdicts: `checks-held` · `suite-defeated` · `no-divergence` (green attack, nothing observable
separates it) · `inconclusive` (nondeterministic witness, broken witness, unusable response). An
attack that could not be run is never reported as an attack the checks defeated.

## Using it

Run these from the repository you are in. Nothing is installed; nothing is written into the repo
except `.agentic/`, and, only if you use `awbp admit`, the admitted checks under `checks/`. awbp's
own steps make no network call apart from the one opt-in embedding call below. What they run may: the
repository's own test suite (init, task, check, probe and the pre-submit gate run it), the commands you
give `evidence`, and an e2e check, whose `ready_url` awbp polls over HTTP until the app answers.

```
python -B <earned-green>/awbp/awbp.py init
python -B <earned-green>/awbp/awbp.py task "<what you want>"
python -B <earned-green>/awbp/awbp.py admit <reply-file>
python -B <earned-green>/awbp/awbp.py check
python -B <earned-green>/awbp/awbp.py probe
python -B <earned-green>/awbp/awbp.py adversary
python -B <earned-green>/awbp/awbp.py adversary <reply-file>
python -B <earned-green>/awbp/awbp.py task --finish
```

In order: `init` once per repository (detect the stack, check the tests are green today); `task`
(route, snapshot the baseline, freeze the suite); `admit`, opt in (write the check as a test that
fails on the old code, then admit it: only the checks the vacuity gate admits are frozen); `check`
(run the frozen suite, what the loop and the gate run); `probe` (is the green EARNED?);
`adversary`, optional (write the brief, then judge the attack); the pre-submit gate
(`powershell -ExecutionPolicy Bypass -File .agentic/run-pre-submit.ps1` on Windows,
`bash .agentic/run-pre-submit.sh` elsewhere); `task --finish` (mark the task finished; the next
task archives it). Write `python3` where that is the name of Python 3.11 or newer.
[`START-HERE.md`](../START-HERE.md) says what each step prints and what to do next.

One task per working copy: a finished or abandoned task is archived into `.agentic/archive/` by
the next `awbp task`, and a LIVE one is never touched (see `START-HERE.md`, step 2).

`admit` is opt in, and `author` is deprecated. Self-authored checks admitted through the vacuity gate measured
zero correctness lift: nine runs, all scored 92 (release 0.6.3; [BENCHMARKS.md](../BENCHMARKS.md),
Null 1).

For an agent, [`START-HERE.md`](../START-HERE.md) at the repository root is the whole onboarding:
point Claude or Codex at that one file.

**No provider integration is required.** By default `awbp` makes no model call on any path. It emits
briefs and judges responses; the agent driving the session spawns the adversary subagent itself. Spend stays where the approval ceiling lives.

The one opt-in exception: card retrieval (`eg_retrieve` on the MCP server, `knowledge retrieve
--embeddings openai`) calls OpenAI's text-embedding-3-small, a paid call, only when `EG_EMBEDDINGS=1`
(exactly `1`) and an API key (`EG_OPENAI_API_KEY` or `OPENAI_API_KEY`) are both set. Every such call is metered by
the company meter under the product Operations, and it is refused unless that meter is installed and
recording in the process (`hermes_ai_meter` imports and `installed()` is true), and unless the request
host and path are ones the meter records as OpenAI (`OPENAI_BASE_URL` must be a plain https URL: a
lower-case host with no port, user, trailing dot or IP address, and a path with no `.`, `..` or empty
segments; the HTTP client may still percent-encode the path, which the meter records the same way).
Refused, failed or slower than its time limit (`EG_EMBEDDINGS_TIMEOUT` on the MCP server,
`--embeddings-timeout` on `knowledge retrieve`; 20 s by default), retrieval answers with BM25 alone and
says why. A watchdog cuts each request 20 s after it is sent, at any stage, and the meter records a cut
request as failed. No new request starts after the limit; one already sent is waited for, once, for at
most 30 s before the command or server exits, and the meter is then flushed, so the call is stored. Only
a process killed outright skips that wait.

## Evidence

**Retroactive, on release 0.4.0's own winning trials:** the 100/100/100 was **earned** —
`necessity_ratio = 1.0` on all three `standard-loop` trials, zero uncovered hunks. That is the
first independent answer to the objection that a saturated visible suite is theatre. Cost: zero
calls. (`Research/candidate-packages/2026-07-14-adaptive-agent-modes-v2/evidence/necessity-retro-standard-loop.json`.)
Earned here means every hunk was necessary. It is not a correctness lift: release 0.6.0 retracted
that framing. Scope caveats on the 100/100/100 are in
[benchmarking/verification-loop-results.md](benchmarking/verification-loop-results.md).

**End-to-end, on a repo the environment had never seen** (2026-07-16, real subagents, zero
benchmark calls): a clean-context author's check was admitted 1/1 — it used `getattr` + `assert`,
so the baseline red was an assertion, exactly as briefed. The implementation went GREEN and the
probe said EARNED. A real adversary then **defeated that suite**: it hard-coded the three asserted
pairs and fell through to `total - pct` with no bounds check. The frozen suite is green on both;
the witness diverges —

```
real implementation   discount(100,200) = ValueError    discount(50,25) = 37.5
attack                discount(100,200) = -100          discount(50,25) = 25
```

No oracle was consulted. The suite provably could not tell right from wrong there.

## What this does not do, stated plainly

- **The vacuity gate proves a check DISCRIMINATES, not that it is CORRECT.** That holds for a
  new-behaviour check; for a regression guard it proves only that the guard passes on the
  baseline. A wrong-but-discriminating check passes both nets. `requirement_ref` makes that a seconds-long human check;
  it does not make it impossible.
- **Pure refactors have no "red before".** The gate degrades to differential + necessity probe
  there. That is by design, not a surprise to discover mid-task.
- **The adversary bounds the suite, it does not certify it.** `checks-held` means *this attack*
  failed. Read which check caught it: an attack that died on something unrelated to the task
  failed by accident and proves little — which is why the harness always names the catching
  checks.
- **We cannot fix the miss rate of agent-authored checks.** [PBT-Bench](https://arxiv.org/abs/2605.15229)
  measures agent-derived properties missing 17–58% of seeded bugs. The contribution here is not a
  better author; it is refusing to certify when the suite's discriminating power is weak.
- **The freeze is per-task**, which bounds rather than refutes
  [The Verification Horizon](https://arxiv.org/abs/2606.26300)'s point that fixed verifiers decay
  as capability grows.

## Prior art, honestly

The parts are old: TDD's red-green, mutation testing, property testing, adversarial review. The
2026-07-16 research pass found **no source** describing an agent loop where the agent authors the
checks → the harness admits them only if they demonstrably discriminate → freezes them → and then
refuses "done" until every hunk survives a necessity probe. Adjacent and cited above:
PBT-Bench, SpecBench, [CapCode](https://arxiv.org/abs/2606.07379), The Verification Horizon.

The metric worth publishing: **`silent_defect_rate`** — the share of required behaviours a
held-out oracle finds broken at the moment the agent reports done. It states plainly how often the
environment would have said "done" when it was not. First measured on the medi-ny campaign: 0.0
against 0.25 (Stable manifest), and it stands on that campaign alone.
