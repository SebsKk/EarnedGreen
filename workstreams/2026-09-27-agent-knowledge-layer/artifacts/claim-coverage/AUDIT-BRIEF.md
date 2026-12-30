# Claim coverage audit

Every current Earned Green card must carry its facts on claims. A claim is `{text, source: {path, locator,
quote}, section_hash}`; `knowledge check` already proves mechanically that each quote is still in its source
section. You judge what a machine cannot: whether the card's own words say more than its claims support.

For each card in your batch, read the whole card file (`Knowledge/data/cards/<id>.json`): title, summary,
applies_when, do, check, limits, evidence (strength and detail) and every claim with its quote. Ignore
`situations` (retrieval index, not reading material), `covers`, `related` and `tool` blocks.

A **fact** is any statement that could be true or false about the world: a number, a count, a rate, a
measured result, a date, a release, a name of a run or fixture, what a command, file or piece of code does or
refuses, what happened in a recorded run. Advice ("check X before Y"), definitions of the card's own terms and
plain reasoning that follows from stated facts are not facts that need a claim.

For every fact, decide whether at least one claim on this card carries it: the claim's text states it and the
claim's quote supports that text. Report each fact that fails as one finding:

- `unsourced`: no claim on the card states it.
- `overstated`: a claim touches it but the card says more (a stronger word, a wider scope, a different
  number, sometimes to always, a candidate made settled).
- `claim-unsupported`: a claim's own text says more than its quote shows (name the claim index).

For each finding give the field and the exact words, the kind, and the fix you propose in one line: either
`add claim: <where the source most likely is, a path in the repository if you can find it by search>` or
`trim: <the corrected wording>`. Search the repository read-only to locate sources if it helps (never under
`workstreams/`, `Research/`, `sealed/` or `graded/`; claims may not quote those). Never edit any file.

Be strict and specific: a finding without the exact words is useless; a vague "could be better sourced" is not
a finding. A card with no finding passes.

Write your batch's result to the output file named in your prompt as JSON:
`{"batch": "<B..>", "cards": {"<id>": {"verdict": "PASS" | "FAIL", "findings": [{"field": "summary",
"words": "...", "kind": "unsourced", "fix": "..."}]}}}` covering every card in the batch, then report the
counts of PASS and FAIL and the number of findings by kind.
