# Email suffix audit on 2026-10-06

F094 is locally verified against the current authoritative namespace. Future delegations and non DNS email conventions remain unverified.

The free [IANA root zone list](https://data.iana.org/TLD/tlds-alpha-by-domain.txt), version 2026100600, contains 1,437 entries. Its SHA256 is 1ba454ada32b7b9ae6a1240f1d1ce882c14106ec70593d167848a0414ae10ebe. The separate verifier independently downloaded the same bytes.

The earlier bounded fix removed py, md and zip. Auditing every remaining exemption found map was also a delegated suffix. Two newly invented addresses, in documentation and test fixture paths, were missed before removing it. Both are detected after the correction. This was a further reproduced defect, not a clean audit of the initial tree.

After all four corrections, each of the 19 remaining exemptions has zero collisions with the 1,437 current registry entries. Unlisted suffixes still warn by default. Reserved example domains and file reference near misses remain quiet; a configured client domain still wins over an exemption. The namespace is open and this dated snapshot is not a permanent statement that these suffixes can never be delegated.

The public suffix selection passes 12 checks and the independently invented controls pass 34 checks. The current public scanner suite passes 568 checks with zero failures. Stable value_check parity is skipped; draft parity is checked. The public gate suite passes 58 checks with zero failures. Knowledge check passes 251 cards with zero problems. Full current tree regression and real scanner matching are not certified.

Evidence: artifacts/suffix-registry-audit-20261006.json, <temp>/eg-review-followup-20261006/map-before.json, map-after.json and secret-after-registry-audit.json; independent <temp>/eg-sol-f094-registry-20261006/registry_probe.py. The metadata omission of map from corrected_real_suffixes was identified by the reviewer and corrected before this record was saved.

Inspected SHA256: secret-patterns.json c163206c6dc6a05aabad9983ae953efe4bbb876661213bd72668766f2fc424a5; test_secret_scan.py 944680a308a36f3cdee81965b5650d85cd50b2db84268fc046e265a42dfb1b24. Scanner implementation is unchanged at 703d14164463dda796e417db04181b1707fe2ede42d633fb7de93a86371b803a.

Maintenance: compare every proposed suffix exemption against the then current authoritative registry. Recheck the current set before a later release after namespace changes. Unknown suffixes must remain detectable; no downloaded registry is required at scan time and no network dependency was introduced into the scanner.
