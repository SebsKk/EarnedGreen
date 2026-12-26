# Proposed changes: Stable 0.7.13

Release files (the payload):

- `Runtime/stable/manifest.json`: release 0.7.13, with what changes and what is not claimed.
- `Runtime/stable/release-notes/0.7.13.md`: the release notes.
- `Knowledge/`: five claims on `tool-promote-and-rollback` that cover the notes, and the rebuilt index files.

Already on the branch as ordinary commits, because they are not Stable files:

- `Knowledge/` and two `Setup/` pages: the card refresh.
- `awbp/templates/sast/`: the two caller SQL rules and their examples.
- `awbp/mcp_exclusions.json`: two CI tools of 0.7.12.1 that were never declared.
- `awbp/tests/`: five suites that failed on a Windows laptop for reasons in the tests.

`SHARED_WORKFLOW_SHA` does not move: the shared workflow did not change.
