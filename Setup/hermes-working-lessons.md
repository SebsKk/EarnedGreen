# Working lessons from Hermes products

Lessons and owner rulings from Hermes product work in December 2026, in general words and without client data. Each is one team's experience: an incident or a ruling, not a controlled measurement. Cards quote this page.

## Changing and comparing

Owner ruling, 26 December 2026: set a baseline, change one thing, repeat, and compare on enough separate cases; when the data cannot tell, the answer is undecided, not refused.
On that day two changes were tested together, once, on five important events, and both were switched off.
Two equal versions differed by an event in 73 of 100 such tries.
Before a paid test, work out what size of gain it could show at all.
Owner ruling, 24 December 2026: results on made up cases do not count as progress; they only find faults of the mechanism.
The first full run on four days of real news scored far below the made up sets.
Owner ruling, 24 December 2026: what the product answers today is never the correct answer in a test set.
Working rule in a Hermes product session, 26 December 2026: an unfinished run must never count as a result.

## Replacing a live step

Owner ruling, 7 December 2026: a new version ships only when it is at least as good as the live one on every measure and better on at least one.
On 10 December 2026 a new relevance stage went live with the same columns as the old one but almost empty contents in two of them.
A later stage read those two columns, and 2,690 of 2,790 rows had no tags.
The columns had been compared by shape, not by content.

## Refusals and spending

In test runs of a proposal agent on 3 and 4 December 2026, most failures of one stage were code checks that refused the model without saying which item or why, and the model repeated itself until its time ran out.
Naming the refused item exposed the real fault: a tool offered references that the check never accepted.
On 13 December 2026 a cheap model's answer was cut off, the retry was refused, and the call fell back to a dearer model: USD 0.148 against an estimate of USD 0.011.
The guard had priced each attempt alone, not the whole chain.
On 25 December 2026 looking at a live page cost USD 1.23, because opening it started paid checks through GET requests.

## Databases

On 13 December 2026 a rehearsal of a schema change on production committed for real, because the SQL file carried its own COMMIT.

## Facts about our setup

On 26 December 2026 GitHub reported the Hermes-Intelligence organization on the Team plan.
On 26 December 2026 all 30 repositories of the organization were read: none had a ruleset and none had a protected default branch, so a red check still blocks no merge there.
This replaces the GitHub Free finding of 3 October 2026 and owner decision O1 in the release 0.7.4 notes, which kept that plan at the time.
AI Compass in the AI Space holds the models our tests picked for each kind of AI task inside a product, live chat and research included; its library runs a task on that model, and `python -m hermes_ai_compass guide` tells an agent how to use it.
Earned Green's own model catalogue, Models/providers.json, expired on 3 October 2026 and had not been refreshed by 26 December 2026.
