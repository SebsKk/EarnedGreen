# Re-auditing claim coverage fixes

A fixer has added claims to, trimmed, or corrected claims on the cards of one batch, to answer an earlier audit.
You are independent of the fixer. For each card listed in the fixer's record:

1. Run the claim coverage audit on the card as it is now, exactly as AUDIT-BRIEF.md in this folder says (every
   fact carried by a claim whose text its quote supports). Report every remaining finding the same way.
2. Read the change with `git diff -- Knowledge/data/cards/<id>.json` (read only; the committed version is the card
   before the fix) and check that the fix did no harm:
   - the card still makes the same point, with the same type and idea; nothing a reader needs was trimmed away
     that an allowed source could have carried (if so, name the source);
   - every new or changed claim says only what its quote shows, and the quote is from an allowed source
     (never Research/, workstreams/, Evals/runs/, Knowledge/, Shared/ or the operating contracts);
   - the summary still opens with the moment, at most 300 characters, plain words, no dashes as punctuation.
3. Run `python -B awbp/knowledge.py check` and note any broken or drift problem on these cards.

Verdict per card: PASS only when no finding remains and the fix did no harm. For a FAIL name the exact words or
claim and the fix in one line. Edit nothing. Write `{"batch": ..., "cards": {"<id>": {"verdict": "PASS" |
"FAIL", "findings": [...], "harm": [...]}}}` to the output file named in your prompt and report the counts.
