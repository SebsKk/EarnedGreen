# Sharing out a split card's `covers`

A card's `covers` lists the pieces of guidance (inventory items) the card states. When a card is split into
one card per idea, each piece it covered must now be listed on the card or cards that state it.

Each entry in covers.json is one split: `covers` (the ids the parent covered, each with its statement) and
`cards` (the resulting cards, full text). For each covers id, list the card or cards whose own text conveys
that guidance: the same advice or finding, even in different words, so an engineer reading that card would
act on it. Sharing a topic is not enough. Give every id to at least one card; give it to more than one only
when each of them states it. When no card states it plainly, give it to the card that comes closest and say
so in `notes`.

Write `{"map": {"<parent id>": {"<card id>": ["<covers id>", ...], ...}, ...}, "notes": ["..."]}` covering
every split and every card (an empty list for a card that states none).
