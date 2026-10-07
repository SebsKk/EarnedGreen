# Research evidence assessment on 2026-10-06

Format: a multi page source assessment supporting the concise owner explanation.

## Answer and publication

Research was done. Five topic reports cover code review, test strength, application security, generalization and enforcement. The synthesis received five reviews. The source audit checked 139 rows: 129 confirmed, seven corrected and three not found. Rows repeated across reports are counted again. These are historical audit results, not 139 fresh checks today.

The research supports the design choices. It does not establish that the assembled Hermes workflow leads current alternatives or reliably produces secure code across all products. That needs measurement of our workflow and its actual rollout.

The owner approved committing and pushing the exact 51 file promotion package. Commit 7503370516eccfc7fa2972d345efbb818d4cdd5e is published on main at github.com/Hermes-Intelligence/EarnedGreen. The remote branch matches. The working tree was clean immediately after publication. Stable 0.7.5 includes the owner's recorded full release gate exception. No full gate pass is claimed.

## What the new source check establishes

This is a bounded check of public primary sources, dated 2026-10-06. Papers, official standards and a vendor implementation account were read. Benchmark cases, answer keys, sealed sets and exploit implementations were not read or run. No paid provider or search API calls were made. This is not an exhaustive comparison of every current product or model.

| Approach and source | Evidence supporting its use | Limit for Hermes |
|---|---|---|
| Repository context and execution: [OpenAI verification account](https://alignment.openai.com/scaling-code-verification/), December 2025 | Describes finding defects with repository context and execution, with precision as a usability priority. | Vendor experience supports the mechanism. A comment leading to a code change is not defect recall or proof of our review quality. |
| Detection followed by filtering: [BitsAI paper](https://arxiv.org/abs/2501.15134), January 2025 | Reports a RuleChecker and ReviewFilter pipeline, 75 percent precision and deployment use. | Its models, languages and adjudication differ from ours. Its precision cannot be transferred to our review command. |
| Multiple reviews and explicit missed defects: [SWRBench](https://arxiv.org/abs/2509.01494), revision June 2026 | Reports underperformance across review systems and benefit from aggregating review outputs on verified pull requests. | Additional reviewers can help, but shared blind spots remain. The paper is not a Hermes comparison. |
| Measure noise and recall together: [CRBench](https://arxiv.org/abs/2603.11078), March 2026 preprint | Preliminary experiments compare single pass and iterative review and describe their noise and recall tradeoff. | Preliminary results on two models are not a universal ranking of review strategies. |
| Compare model review and deterministic checks: [RealVuln](https://arxiv.org/abs/2604.13764), April 2026 preprint | Compares scanners and model reviewers. Rankings change with the chosen metric. | The Python repositories are intentionally vulnerable educational and CTF material. Their scores do not establish product performance. |
| Verify correctness and security separately: [BaxBench paper](https://arxiv.org/abs/2502.11844), May 2025 revision | Finds that functional correctness alone leaves substantial security failures. | Models and backend tasks are historical. These are not current GPT model failure rates or our platform's security results. |
| Independent test authority: [ImpossibleBench](https://arxiv.org/abs/2510.20270), October 2025 | Studies reward hacking under contradictory specifications and tests. | Supports protecting acceptance criteria. It does not measure the effectiveness of our planned acceptance controls. |
| Security throughout development: [NIST SSDF 1.1](https://csrc.nist.gov/pubs/sp/800/218/final) and [OWASP ASVS](https://owasp.org/projects/asvs) | Provide lifecycle practices and versioned application verification requirements. | Following a standard does not certify our implementation or establish a comparative performance result. |
| Historical security studies: [Fu et al.](https://arxiv.org/abs/2310.02059) and [Perry et al.](https://arxiv.org/abs/2211.03622) | Show security weaknesses in earlier assistant outputs and limits in user confidence. | Their assistant versions and sampling do not provide current incidence rates. |

NIST SP 800-218A concerns secure development of AI models and systems. It augments SSDF. It is not certification that ordinary application code written by AI is secure. [Official scope](https://csrc.nist.gov/pubs/sp/800/218/a/final).

BaxBench uses two different 62 percent statements. The current paper abstract reports 62 percent functional correctness for o1. The project site reports 62 percent incorrect or insecure for its best model result. Those denominators and metrics must remain separate. SRC-49 in Setup/review-and-security-sources.md already records this distinction. The site statement was confirmed again today. No correction to Stable is needed. [Project site](https://baxbench.com/).

The Anthropic code review article could not be fetched reliably in this check. Its earlier audit remains historical. No vendor rate from it is claimed as freshly verified.

## Alignment and remaining proof

Parsing, declared coverage gaps, source owned inventory, exact reasoned exemptions, independent review and public regression controls follow the research and owner rules. Scoped fixes and the installed hook were independently checked by the requested GPT 6.1 sol medium verifier. This is independent work by the same model family. Cross family verification remains unavailable.

No claim of zero manual hardcoding is justified. Closed schemas and provider formats need bounded values. Deprecated manual client inventories still warn. The dated suffix snapshot needs maintenance. Automatic copied facts detection remains planned.

The local controls are built and the original review scopes are closed. F103 inventory warning event logging remains open. The current full tree, real Semgrep and Bandit matching, large file performance, product rollout and measured review recall remain unverified. Source backing does not remove those gaps.

## Next evidence and decision rule

1. Fix F103 with a public failing regression, then obtain the separate verifier's check.
2. Finish AI platform inventory access and route markers. Update its Earned Green pin after its review. Record deployment effects before product merges.
3. Measure real scanner matching and large file completion on permitted code. A timeout remains unverified and cannot count as a clean result.
4. Roll out one repository at a time. Record useful catches, false alarms, skips and the installed configuration.
5. Before any small comparative check, freeze the baseline, permitted case selection, independent adjudicator and success criteria. Predeclare meaningful improvement thresholds and acceptable tradeoffs. Compare the existing and proposed workflows on the same public or newly invented cases. Report confirmed catches, misses, false alarms, review time, cost and checks that did not run. Security defects require independent adjudication. The builder cannot grade itself.

A new practice advances only if its named target improves without weakening existing secret controls or hiding incomplete checks. A small sample can justify a narrow decision. It cannot establish broad reliability. No broad measurement campaign or paid experiment is authorized by this note.

This assessment is a workstream reference. It adds no promoted card or Stable rule. New research based rules still require the existing candidate, source, review and owner process. No additional commit or push is authorized by the publication approval above.


Separate verification: the requested GPT 6.1 sol medium verifier confirmed the historical audit counts, five synthesis reviews, metric limits and decision rule. It raised one low attribution issue: RealVuln supports comparing tool classes, not the effectiveness of combining them. The row now says compare. No combined benefit is claimed. Source and scope review only; no new model experiment ran.
