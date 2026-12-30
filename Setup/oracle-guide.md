# Oracle guide — mechanical checks for YOUR repository

You cloned this repo. Your code lives somewhere else. This page is the whole
path from there to working, admission-grade checks — no model calls, no
hand-written assertions.

## The one thing you write: a capture

A capture is any program that runs YOUR code over YOUR inputs and prints one
JSON object to stdout:

```json
{"input-1": ["observable", "piece", "by piece"], "input-2": ["..."]}
```

Each key is an input scenario; each value is the ordered list of what the code
OBSERVABLY DID for it — printed lines, emitted records, API calls your test
double recorded, rows written. Guidance measured the hard way, twice:

* Capture what the code **decided** (content, records, calls) — never layout,
  coordinates or timing: those belong to your test double, and predicates
  pinned to them measure the double, not the code.
* Take inputs from your repo's own documented examples and sample data.
  Invented variants outside the documented domain produce predicates that
  reject correct implementations.
* 10–30 inputs covering the behaviour's surface beats 3 clever ones.

A capture for a CLI tool is often 5 lines: run the tool on a few fixed inputs,
collect stdout lines, `json.dumps` the dict. Use `{python}` in the command for
a portable interpreter reference, written `"{python}"` with double quotes:
PowerShell reads a bare `{python}` as a script block and never passes it on as
that text. On a line like the `derive` and `guards` commands below it passes
`-encodedCommand <base64>` in its place and appends `-inputFormat xml -outputFormat`
(`xml` when the output is captured, `text` when it prints to the console) to the line, so oracle_cli tries to start
a program named `-encodedCommand` and the capture cannot start. When the line
also holds an argument PowerShell takes for its own `-Command` (the `-c` of a
`-c "..."` capture), it refuses to run the line (ParameterBindingException).
Reproduced in Windows PowerShell 5.1; there, and in cmd.exe and bash, the
double-quoted `"{python}"` reaches oracle_cli as the text `{python}`.
`derive` runs the capture inside a temporary checkout of each ref, so give the
capture's absolute path unless the capture file is committed at every ref.

## Layer 1 — predicates from your git history (`derive`)

Every fix commit in your history is a free oracle: the before/after pair is
real, and the shipped fix is the ground truth.

```
python -B <earned-green>/awbp/oracle_cli.py derive --repo <your-repo> --before-ref <fix>~1 --after-ref <fix> --valid-ref <valid> --output pins.json --capture "{python}" <capture.py>
```

`<earned-green>` is the absolute path of this clone (write `python3` where that is
the name of Python 3.11 or newer). `<fix>` is the fix commit and `<fix>~1` its
parent: `~1`, not `^`, because cmd.exe treats `^` as an escape. `<valid>` is another
commit whose behaviour is also correct. `<capture.py>` is your capture's path.

What you get: predicates that are red on the before-state, green on the after
state, and green on every `--valid-ref` — the over-constraint filter. **Give a
valid-ref whenever history has one.** Measured: with one valid variant, 40 of
70 candidates died as format-pinning on our first fixture; with none, nothing
protects you from pinning incidental choices (the pins file carries an explicit
warning in that case).

Validity domain, measured: derive shines on NARROW behavioural changes (our
benchmark: 9/9 defective solutions red, both valid implementations green). On a
WIDE rework, single-reference predicates over-constrain — split wide eras into
per-behaviour derives, or add `--relational` (release 0.6.1). It derives the
measured valid mid-level for wide reworks: the kinds the reference gained must
be a subset of the solution's, and each kind's count must move the same way as
the reference's (became-nonzero, became-zero, increased, decreased). That is
partial credit that still separates. Text dimensions with no countable
observable stay named unverified: relational predicates narrow the wide-rework
boundary, they do not close it.

## Layer 2 — guards for code with NO history (`guards`)

```
python -B <earned-green>/awbp/oracle_cli.py guards --tree <your-repo> --output guards.json --capture "{python}" <capture.py>
```

Runs your capture twice. Instability and crashes surface as FINDINGS (somewhere
to look right now, no oracle needed); everything stable is pinned as the
current envelope — future changes must not silently alter what today's code
says. Never demands more than the code already does, so it cannot reject a
correct implementation.

## Using the pins

```
python -B <earned-green>/awbp/oracle_cli.py evaluate --pins pins.json --tree <any-tree>
```

Exit 0 green / 1 red. The pins are self-describing (they carry the capture
command), so the verification-loop harness consumes them directly as a `derived`
check, with zero authoring calls.

## What the freeze pins

When `awbp task` freezes the check suite, it pins these files of each `derived`
check by path and sha256:

* the pins file, and the corpus when the check names one;
* every existing file inside your working copy that the capture command names:
  the script (relative or absolute path, quoted, with spaces), a module run with
  `-m` (`name.py`, or a package's `__main__.py` and `__init__.py`), a file given
  as `--flag=path`, and a file named in a quoted string inside an argument
  (inline code such as `runpy.run_path('capture.py')`).

A pinned file that is changed or deleted fails the check as tampering, and the
failure names the file. So an agent cannot empty the predicates, and cannot
rewrite a capture kept in your repository to print what the pins expect.

Not pinned, so keep the capture in one file that the command names:

* a capture outside the working copy: the agent working inside it cannot edit it;
* a command that names no file, such as `"{python}" -c "..."` that only imports
  your code;
* anything the capture reaches only through its own imports or file reads, or
  through a runner such as `npm run` or `make`.

Every file the command names must stay unchanged for the whole task, so never
name the code under test in the command: import it from the capture.

## What this measurably is NOT

* Not a correctness multiplier for new behaviour — measured null, twice.
  The one measured exception is scoped (release 0.6.2): on two measured-hard
  families, a verification loop held to a frozen suite of diff-derived
  predicates beat well-configured vanilla, 88.7 vs 33.3 and 71.3 vs 43.0.
  Easy tasks saturate, and it needs history with a before/after.
* Not valid for grading wide underspecified reworks from one reference —
  measured; `--relational` narrows this without closing it, and the coverage
  manifest names the remaining dimensions instead of letting a green claim them.
* Not a replacement for your judgement about WHICH commits and inputs matter —
  `awbp/commit_miner.py` ranks candidates, you choose. Run it as
  `python -B <earned-green>/awbp/commit_miner.py --repo <your-repo>`.
