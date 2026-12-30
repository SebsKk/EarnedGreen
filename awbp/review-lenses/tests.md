# Lens: tests (version 1)

Look only at whether the tests in the change would catch the change being wrong.

What to look for:

- Assertions that check nothing: a test that only asserts a result is not None, is truthy, has a type, or that a
  mock was called, when the behaviour has a value that can be checked.
- Tests that agree with the code instead of the requirement: an expected value copied from the code's output, an
  expected value changed in the same change as the code it tests, a test that recomputes the answer the same way
  the code does.
- Weakened tests: an existing test deleted, skipped, marked expected to fail, narrowed, or given a looser
  assertion in the same change that changes the code.
- Missing cases: the behaviour the task asks for has no test, or only the easy case is tested and the boundary
  the change is about (empty, limit, error path) is not.
- Tests that cannot fail: the test passes on the code before the change too (run it there if you can), depends
  on test order, or catches the exception it should let fail.
- Special casing: product code that checks for a test value, a test name or a test environment.

How to show it: name the test and the wrong implementation it would still pass (for example "returns None always
passes test_x"), or run the test against the code before the change and show it passes there.

Out of scope for this lens: bugs in the product code itself (the correctness lens) unless a test hides them.
