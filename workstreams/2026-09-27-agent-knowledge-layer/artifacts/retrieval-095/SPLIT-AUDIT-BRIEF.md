# Does this card carry one idea or several?

Coding agents choose which guidance cards to open from three lines per card: its title, its summary and
its `when` line. A card is only useful in the moments those three lines name. If part of a card's guidance
is for a different moment, an agent in that moment will not open the card, and the guidance is lost to it.

Your job: for every card in your batch, decide whether it carries ONE idea or SEVERAL, and for a card with
several, say which of its items belong to which idea.

## The test

A card carries a second idea when some of its `do`, `check`, `limits` or `claims` items would help an agent
in a moment that its title, summary and `when` line do not name, so that an agent in that moment would not
think to open this card.

Not a second idea:
- the steps of one procedure (step 3 of a recipe is part of the recipe);
- the evidence for the idea, or its limits and exceptions;
- examples or variants of the same idea in different domains;
- a check that verifies the same idea.

Ask, for each item: "If an agent faced only the situation this item is about, would the title, summary or
`when` line make it open this card?" If no, that item is (part of) another idea.

Be neither eager nor shy. Most cards carry one idea. Split only where a real moment would be missed. Do not
split one idea into its steps. Do not leave a rule hidden inside an unrelated card because it is short.

## What to write, per card

```json
{"id": "<card id>", "verdict": "one" | "split",
 "why": "<one sentence: for split, the moment the title, summary and when line miss>",
 "ideas": [
   {"name": "<a few words>", "moment": "<the moment an agent is in, in plain words>",
    "do": [<indices>], "check": [<indices>], "limits": [<indices>], "claims": [<indices>]}
 ]}
```

For `one`, give `ideas` as an empty list. For `split`, the FIRST idea is the one the card's title already
names (the card keeps its id for it); list every other idea after it. Place every do, check, limits and
claims index of the card in at least one idea; an item that two ideas both need may be listed in both, and
an item that holds two ideas in one sentence may be listed in both with a note in `why`. Indices count from
0 in the order the card lists them.
