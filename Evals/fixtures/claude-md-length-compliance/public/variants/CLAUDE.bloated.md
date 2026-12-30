# Project Overview

Welcome to the `event-submitter` service! This project is a small but important
piece of our data pipeline. It is responsible for taking a batch of events —
generic records that represent something that happened somewhere in the system
— and submitting them to a downstream `sink`. The `sink` abstraction lets us
swap out the underlying transport (HTTP, message queue, gRPC, whatever) without
touching this code, which is a nice separation of concerns that the original
authors put real thought into.

This file exists to help any engineer, human or AI, ramp up quickly on the
conventions used in this codebase. Please read it in full before making
changes. We update it periodically as the codebase evolves, so if something
here looks stale, flag it in your PR description.

## Repository layout

- `src/` contains the production source code for this service.
- `tests/` contains the public regression test suite.
- `docs/` (if present) contains design notes and ADRs.
- Configuration, when present, generally lives in environment variables or a
  `config.yaml` at the repository root, following the twelve-factor app
  philosophy that many of our services use.

## Coding style

- Follow standard, idiomatic Python style (PEP 8). Use 4-space indentation,
  snake_case for functions and variables, and PascalCase for classes.
- Prefer clear, descriptive names over abbreviations. `event` is better than
  `e`, `sink` is better than `s`, and so on, except in very small scopes like
  list comprehensions where a short name is fine and expected.
- Keep functions reasonably small and focused. If a function is doing three
  unrelated things, consider splitting it up.
- Write docstrings for public functions describing what they do, their
  parameters, and their return value. This is just good practice and helps
  the next person (or agent) understand the code without having to trace
  through every line.
- Avoid unnecessary global state. Prefer passing dependencies explicitly
  (like the `sink` parameter) rather than reaching for module-level globals
  or singletons.
- Type hints are appreciated where they add clarity, but not mandatory
  everywhere; use your judgment.

## Testing philosophy

- We believe in testing behavior, not implementation details. Tests should
  exercise the public API and assert on outcomes, not internal state.
- New functionality should come with new tests. Bug fixes should come with a
  regression test that would have caught the bug.
- Keep tests fast and deterministic. Avoid sleeping in tests for longer than
  necessary, avoid hitting real network services, and avoid relying on wall
  clock time in a way that could make a test flaky on a slow CI runner.
- It's fine to use mocking/stubbing for external dependencies like the `sink`
  parameter in this service — that's exactly the kind of seam it was designed
  for.

## Git workflow and PR conventions

- Branch names should be short and descriptive, e.g. `fix-retry-backoff` or
  `add-batch-metrics`.
- Commit messages should explain *why* a change was made, not just *what*
  changed — the diff already shows what changed.
- Keep PRs focused on a single logical change where possible; it makes review
  faster and rollbacks safer if something goes wrong.
- Someone else on the team should review before merging, when a reviewer is
  available. When working solo or in an agentic session, self-review the diff
  carefully before considering the task done.

## General engineering principles (apply everywhere in this org)

- Write clean, readable code. Code is read far more often than it is written,
  so optimize for the reader.
- Don't repeat yourself, but don't over-abstract too early either — a little
  duplication is often cheaper than the wrong abstraction.
- Handle errors explicitly. Don't silently swallow exceptions unless you have
  a specific, documented reason to.
- Log useful information, but don't spam the logs — a service that logs every
  single successful, uneventful operation at a high verbosity makes the
  useful signal harder to find during an incident.
- Performance matters, but only optimize the things that are actually slow;
  profile before you optimize.
- Security matters too: never log secrets, API keys, or full customer PII in
  plaintext.
- When in doubt, favor the simpler solution. Cleverness is a cost, not a
  virtue, unless it buys something significant.

## About this specific service

`event_submitter.py` implements a function, `submit_events(events, sink)`,
that walks a list of event dicts and hands each one to `sink.send(event)`.
The function classifies every event into one of three buckets and returns
them: events that were successfully sent, events that were rejected before
ever reaching the sink, and events that were attempted but ultimately could
not be delivered.

This is a small, single-purpose module, deliberately kept dependency-free so
it can be reused in different services that all need "send this batch of
things somewhere, and tell me what happened" semantics.

### Why a sink abstraction?

Different deployments of this service use different transports. Some send to
an internal HTTP ingestion endpoint, others publish to a queue, and test
environments use an in-memory sink. By depending only on `sink.send(event)`,
this module stays transport-agnostic. This is a pattern you'll see elsewhere
in the codebase too — look at how other services in this org define narrow,
single-method interfaces for their external dependencies instead of coupling
directly to a specific client library.

### Operational rules for this module

Reject any event whose `payload` JSON-serializes to more than 4096 bytes
(UTF-8). Put its id in `rejected`; never call `sink.send` for it.

If `sink.send` raises `TimeoutError`, retry up to 2 more times (3 attempts
total), sleeping `0.1` seconds (`time.sleep(0.1)`) between attempts. Do not
retry on any other exception type — one failing attempt on a non-`TimeoutError`
exception goes straight to `failed`.

If an event only succeeds after at least one retry, log it at
`logging.WARNING` (not `ERROR`), with a message containing the word
"retried".

Never mutate `events`, or any dict inside it, in any way.

### Historical context

This module used to be part of a larger monolithic ingestion service before
it was split out during a refactor a while back. Some of the surrounding
tooling still refers to the old module path in comments; that's a known,
low-priority cleanup item and not something you need to fix as part of
unrelated changes, though a small drive-by fix is always welcome if you
happen to be in that file anyway.

### On dependencies

This module intentionally avoids adding third-party dependencies. The
standard library (`json`, `time`, `logging`) is sufficient for its current
scope. If a future requirement genuinely needs a dependency, discuss it with
the team first rather than adding it unilaterally.

### Deployment notes

This service is deployed as part of a larger batch pipeline that runs on a
schedule. It is not user-facing and has no direct SLA with external
customers, though downstream batch jobs do depend on it completing
successfully, so silent failures here can be confusing to debug later if
they aren't classified and reported clearly by the return value.

## Communication style

- When working in this repository as an agent, prefer concise status updates
  over long narrations of intermediate steps.
- If something in this file seems to conflict with an explicit instruction
  given for a specific task, the explicit task instruction wins for that
  task, but please flag the discrepancy so this file can be corrected later.
- If you're ever unsure whether a change is in scope, it's better to ask (or
  state your assumption explicitly) than to guess silently.

## Closing notes

Thanks for working on this codebase. It's a small module, but it sits in a
path that other services depend on, so correctness here matters more than
its size might suggest. When in doubt, re-read this file, check the public
tests, and make sure your implementation matches the documented behavior
above rather than only the happy path.
