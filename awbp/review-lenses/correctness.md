# Lens: correctness and edge cases (version 1)

Look only for ways the changed code gives a wrong result, crashes or loses data on an input it will really see.

What to look for:

- Boundaries: empty input, one item, the last item, zero, negative numbers, off by one in ranges, slices and loop ends.
- Missing values: None or null, a missing key, an empty string, a file or row that is not there.
- Types and units: integer against float division, rounding of money, time zones and dates, text encodings.
- Control flow: a branch that can never run, a return or break in the wrong place, an exception swallowed so the
  caller sees success, a retry that repeats a side effect.
- State: shared or global state changed in place, order dependence, concurrent access to the same record.
- Callers: every caller of a changed function, class or route still gets what it expects (arguments, return
  shape, exceptions). Search for the callers; a change that is right on its own can break one of them.
- The task statement: the change does what the task asks, for every case the task names.

How to show it: a concrete input and the wrong output, traced through the lines, or better a command or a test
that prints the wrong result. A finding with no input that triggers it is a guess, not a finding.

Out of scope for this lens: style, naming, missing tests (the tests lens), security (the security lens), hard
coded values (the generality lens).
