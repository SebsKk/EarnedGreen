# Warning event and scanner coverage candidate

Release 0.7.6 candidate. F103, F104 and F107. Stable remains 0.7.5.

The installed hook records unavailable or incomplete inventory even with no identifier findings. It also records malformed policy diagnostics while a fresh complete inventory exists. Events contain only a state or count and pushed ref. Owned severity tags and inventory states carry no hand written client list. No client value or token enters the event.

Public hook controls: 37 passed and zero failed. Restoring the original hook: 28 passed and nine named warning event failures. Removing only the diagnostic correction: 34 passed and three failures. Complete inventory stays quiet. Secret blocking and fail open behaviour remain intact.

The SAST gate now names files Bandit could not parse as unverified. Malformed reports and global scanner failures block. CI carries the real scanner exit into the gate. Per file failures remain informational, with explicit incomplete coverage. New high findings still block; existing findings report.

Bandit coverage controls: seven passed. Original gate: one passed and six named failures. Existing public SAST controls: 84 passed. Scanner availability skips on Windows remain recorded. Separate real Semgrep controls passed 16 rules; real Bandit controls passed through the gate. CI execution remains unverified.

The requested GPT 6.1 sol medium verifier checked the initial hook correction and two novel final scenarios. It checked 21 additional Bandit cases and five real scanner scenarios. This is same family verification. It did not rerun all 37 final hook assertions. Diagnostic, inventory and finding events must not be added as unique defects.

Promotion changes five files: the hook, SAST gate, CI workflow, release manifest and release notes. Three public test updates are staged for application after promotion. Recheck quoting cards and refresh changed citations after promotion.

The full release gate remains unverified because it loads forbidden evaluation sets. The earlier exception applied only to 0.7.5. Live platform integration, large file scanner completion, product rollout and comparative AI outcomes remain unverified. No promotion, commit or push permission is inferred.
