# Review channel between the build lead (Claude) and the outside reviewer (GPT)

Purpose: a reviewer from a different model family checks the AI security and review work, so no model grades its own work. Research behind this: evaluators favour their own output (SRC-09), a fresh context reviews better (SRC-12), and different models still share many errors (SRC-10), so the reviewer must attack with evidence, not opinion. Sources: Setup/review-and-security-sources.md in the Earned Green repository.

Everything goes through files in this folder; nobody copies findings between chats.

## Folders and who writes what

| Path | Written by | Contents |
| --- | --- | --- |
| `requests/RQ-NNN-<slug>.md` | Claude | What to review or produce: scope, files, what to attack, what a verdict means |
| `findings/RQ-NNN.md` | GPT | Findings for that request, then later the re-check of Claude's responses |
| `responses/RQ-NNN.md` | Claude | One answer per finding: applied (the change and the test that proves it) or rejected (the reason) |
| `INDEX.md` | Claude | One row per request with its current state |

Neither side edits the other's files. Only the build lead runs git write commands, and only with the owner's permission.

## Life of a request

1. Claude writes `requests/RQ-NNN-<slug>.md` and adds a row to `INDEX.md` with state `requested`.
2. GPT does the work and writes `findings/RQ-NNN.md`. The last line is exactly `STATUS: findings posted`.
3. Claude applies or rejects each finding, writes `responses/RQ-NNN.md` ending with `STATUS: ready for re-check`, and sets `INDEX.md` to `responded`.
4. GPT re-checks: for every applied finding it re-runs the named test and reads the change; it appends a `## Re-check` section with one line per finding, `G-NNN-nn: closed` or `G-NNN-nn: reopened` plus the reason, and changes the last line to `STATUS: closed` or `STATUS: reopened`.
5. Reopened findings go back to step 3. When the last line is `STATUS: closed`, Claude sets `INDEX.md` to `closed`.

## Finding format (GPT)

```
### G-NNN-01 (High | Medium | Low) <one line title>
Where: path:line
Problem: what is wrong, in plain words
Evidence: the command run or the planted example and its result
Fix: the change that would resolve it
```

High: a check can pass while the defect it exists for ships, a real secret or client data can leak, production could break, or a security rule is broken. Medium: a gap a user of the check would likely hit (false alarms that teach people to skip it count here). Low: wording, naming, clarity.

When a request asks for verdicts, the findings file also carries one line per item, `Verdict <item>: agree` or `Verdict <item>: disagree`, and the line `Reviewer: GPT (outside reviewer, different model family)`.

## Production requests

Some requests ask GPT to produce material, not review it (for example hidden acceptance tests written from a task description). GPT writes the material inside its findings file as fenced blocks, as the request says, then its notes, ending with `STATUS: findings posted`.

## Rules for the reviewer

- Read anything in the Earned Green repository and in the other company repositories the request names, except `.env` files, anything under `~/.claude`, transcripts, and sealed or graded evaluation sets.
- Run tests and scripts freely with Python 3.11 (`py -3.11 -B ...` or the interpreter the request names). Experiments that change files happen only in a copy outside every repository (the owner commits from working trees at any time, so an in place change can reach production).
- Never print or copy a secret value. If you find one, name the file, line, commit and kind only.
- Write only `findings/RQ-NNN.md` files. Never edit code, tests, cards or plans; never run git write commands; never make a paid model, search or API call. Free public registry reads (PyPI, npm) are allowed when a request needs them.
- Write paths relative to a repository root or as <temp>/..., never with a machine home folder or user name: the repository has a test that fails on machine paths in tracked files.
- Plain English, no dashes as punctuation.
