# Outside review requests

States: requested, findings posted, responded, closed, reopened. Maintained by the build lead; the protocol is in PROTOCOL.md.

| Request | Scope | State | Updated |
| --- | --- | --- | --- |
| RQ-001 | audit G3, G11, G6, G15 and their wiring before the rollout; generalization on repositories they were not tuned on | closed 2026-10-06: all 13 original findings closed within scope after promoted hook verification; inventory warning logging is a separate open follow up | 2026-10-06 |
| RQ-002 | audit the widened secret scan, placeholder and personal data defaults, and the SQL taint rules (history measurement gap fixes) | closed 2026-10-06: owner webhook confirmation and final F094 snapshot verified; all nine scoped findings closed | 2026-10-06 |
| RQ-003 | review the rollout pull requests (AI platform #8 and #9, GlobexBackend #6, FabrikamPortal #18, GlobexDataFlow #4, and the later drafts) before the owner merges any | closed 2026-10-10: GPT re-check closed G-003-01 and G-003-02 (repaired findings agree); all eight merged with owner permission | 2026-10-10 |
