# Scanner coverage and password boundary candidate

Release 0.7.7 candidate. Findings F114 and F115. Stable remains 0.7.6. No installation or promotion has occurred.

## What changes

The existing scanner can silently omit coverage warnings for oversized parsed strings and unsupported Python mappings. It can also miss an oversized unquoted INI password. The candidate reports the relevant coverage limits and preserves complete password findings beyond the existing general judgement cap. It keeps the same minimum length, placeholder syntax, exact published examples and webhook exclusions. No product path exception or client list is added.

Promotion changes four files: the scanner, one public regression module, the release manifest and these release notes. Existing hooks and the gate import the same scanner. Developer commands stay the same. Standard public test discovery finds the new module. No package dependency is added.

## Evidence

The original scanner conforms on 13 of 46 expanded controls and fails 33 normative requirements. The corrected scanner passes all 46. The original 33 controls also pass on the correction. Two focused existing public functions pass 178 checks on both versions. Four actual gate consumer cases pass with the correction; the existing password removal control produces its named consumer failure. These scopes are separate and are not summed as unique defects.

The portable public module reconstructs all 46 frozen fixtures exactly. An independent GPT verifier checked every source hash, expectation and translation before execution. It ran on isolated Windows copies with Unicode and spaces in their paths. Each complete source arm finished in less than one second. The candidate passes 46. Removing only the complete password fallback fails six named cases. Removing only mapping warnings fails five. Removing only size warnings fails 28. All expected failure sets match, with zero infrastructure errors in the final runs.

Two earlier collector attempts remain recorded. The first could not decode a Windows diagnostic path; the second could not recognize the CRLF success summary. The collector now explicitly uses UTF8, preserves raw streams and normalizes line endings for parsing. Inputs, expectations and limits did not change. Earlier partial observations are not counted as complete runs.

The verifier adjudicated saved results without rerunning the scanner. This is fresh same family verification, not independent model family replication. Complete API/report values are checked for leakage; normal test output carries names and counts only.

## Limits and decision

The general parsed value judgement cap remains 4096. Reporting a coverage warning does not prove a value safe. Unsupported constructs remain explicitly incomplete. The current product scanner coverage is nine of thirteen selected files; four exclusions and sixteen signals still need adjudication. All rules, other languages and operating systems, installed developer journeys and deployed CI remain unverified.

The full release gate loads forbidden evaluation sets and has not run. The previous 0.7.6 exception does not approve a new skip. Owner approval is required for promotion and any new full gate exception. No paid calls, production edits, product permission redesign or sealed inputs were used.

This candidate cannot close M3 or M5 and does not establish SOTA. Next: owner promotion after package review, product integration and outcome adjudication, then the matched AI writing and review study and current alternatives comparison.
