# The caller SQL rules, by version

`semgrep --test` with Semgrep 1.179.0 on each version's own rule and example files:

| Version | Result |
|---|---|
| a668398 (6 October) | 16 of 16 |
| 8f5d257 (0.7.7, 9 October) | 15 of 16: misses line 217, reports line 224 |
| 0.7.13 | 16 of 16, with five more shapes to report and one to leave alone |

23 hand written cases, reported by `hermes-sql-string-from-caller`:

| Case | 0.7.7 to 0.7.12 | 0.7.13 |
|---|---|---|
| `("where a = " + q)` | silent | reported |
| 6 full or leading SQL shapes | reported | reported |
| 8 lower-case SELECT shapes (explain, view, union, subquery, comment, joined strings) | see note | reported |
| "please select a plan", also "from the list" | reported | silent |
| "Tell me WHERE {x} lives", "You can select items from {x} at any time" | first one silent, second not run | silent |
| "Select a {x} from the list", "Message FROM {x} received" | reported | reported, a false alarm kept |

Note: an independent reviewer reported that the old rule caught the lower-case shapes and that a first version of this
fix lost them. The rule was changed and the shapes were run again on the final version.

Speed: the expression is matched from the start of the text. The slowest of five long strings built to be hard
(up to 42,000 characters) took 0.87 s in Python.
