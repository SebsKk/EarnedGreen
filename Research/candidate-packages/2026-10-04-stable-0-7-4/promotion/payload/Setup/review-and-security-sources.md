# Review and security sources

Draft for Stable candidate A (workstreams/2026-10-03-review-and-security/PLAN.md step P3). Not promoted. When promoted, this page is the one place cards about code review, tests first, application security and enforcement quote outside facts from; a card never quotes the research files or the web page directly.

How an entry got here. Every entry was checked against its source in workstreams/2026-10-03-review-and-security/artifacts/source-check.md: the first pass on 2026-10-03, the review 2 rows the same day, and the S3 re-audit rows of 2026-10-04, which opened every standard, every Anthropic page and every opinion source again. Read marks:

* checked: the source was opened and the number, its condition and its date match. Vendor means the vendor measured itself.
* standard: a published standard or specification, opened again in the S3 re-audit. It states a practice, not a measurement.
* opinion: guidance with no measurement behind it. A card may quote it only with the word opinion.

Each entry carries one quote under 15 words, taken from source-check.md. Where the fact is a number, quote the number in the form given here: some research rows were corrected and only the corrected form is admitted. Ranks and edition labels are dated; cite CWE ids, which are stable, and give OWASP ranks with their edition.

## 1. Code review by models and people

**SRC-01. Anthropic Code Review does not approve pull requests.** Anthropic says its Code Review product finds issues but leaves approval to a person. Source: Anthropic, Code Review (blog), https://claude.com/blog/code-review, 9 Mar 2026. Read: checked (vendor). Quote: "won't approve PRs, that's still a human call".

**SRC-02. Claude Code Review never blocks a merge and costs per review.** Its check run always ends neutral; it needs a Claude Team or Enterprise plan, is in research preview, averages 15 to 25 USD a review billed as usage credits, and is not available with Zero Data Retention. Source: Claude Code docs, Code Review, https://code.claude.com/docs/en/code-review, read 2026-10-03. Read: checked. Quote: "always completes with a neutral conclusion so it never blocks merging".

**SRC-03. SWR-Bench: single pass review finds about a quarter of defects.** On 1,000 real pull requests (500 with issues, 500 clean) the best precision was 16.65 percent, recall 23.18 percent, F1 19.38 percent; recall on functional changes was 40.72 percent; 48 percent of false positives came from missing context; aggregating 10 reviews raised recall by 118.83 percent and F1 by 43.67 percent, best cost at 5. Source: SWR-Bench, arXiv 2509.01494, https://arxiv.org/abs/2509.01494, 2025, preprint. Read: checked. Quote: "Precision: 16.65% ... Recall: 23.18% ... F1 Score: 19.38%".

**SRC-04. CR-Bench: pushing one reviewer harder adds noise.** Single pass recall 27.01 percent with signal to noise 5.11 (GPT-5.2); a Reflexion loop reached 32.76 percent recall while signal to noise fell to 1.95 (0.91 for GPT-5-mini). Source: CR-Bench, arXiv 2603.11078, https://arxiv.org/abs/2603.11078, 10 Mar 2026, preprint. Read: checked. Quote: single shot recall "27.01%", SNR "5.11".

**SRC-05. BitsAI-CR: best filtered precision is 75 percent.** ByteDance's detector plus filter pipeline reached 75.0 percent precision; outdated rate 26.7 percent for Go. Source: BitsAI-CR, arXiv 2501.15134, https://arxiv.org/abs/2501.15134, 25 Jan 2025. Read: checked. Quote: "75.0% precision in review comment generation".

**SRC-06. Google's bar for a blocking analysis is under 10 percent effective false positives.** Tricorder runs at just below 5 percent effective false positives against a bar of under 10 percent. Source: Software Engineering at Google, chapter 20 (Tricorder, from Sadowski et al., CACM 2018), https://abseil.io/resources/swe-book/html/ch20.html. Read: checked via Google's own book (the CACM page returned 403). Quote: "The overall effective false-positive rate is just below 5%."

**SRC-07. Automated review in practice: comments resolved, pull requests slower.** At Beko, 73.8 percent of automated review comments were resolved across 4,335 pull requests (1,568 reviewed automatically), and mean closure time rose from 5 h 52 min to 8 h 20 min. Source: Cihan et al., Automated Code Review In Practice, ICSE SEIP 2025, https://arxiv.org/abs/2412.18531, 24 Dec 2024. Read: checked. Quote: "73.8% of automated comments were resolved".

**SRC-08. A model does not reliably correct itself without outside feedback.** Measured on reasoning tasks, not code review. Source: Huang et al., Large Language Models Cannot Self-Correct Reasoning Yet, ICLR 2024, https://arxiv.org/abs/2310.01798. Read: checked. Quote: "LLMs struggle to self-correct their responses without external feedback".

**SRC-09. Evaluators favour their own output.** Self recognition correlates with self preference. Source: Panickssery, Bowman, Feng, arXiv 2404.13076, https://arxiv.org/abs/2404.13076, 2024 (NeurIPS 2024; the venue is not shown on the arXiv page). Read: checked. Quote: "a linear correlation between self-recognition capability and the strength of self-preference bias".

**SRC-10. Different models share errors.** Across 350 and more models, when two models both err they agree 60 percent of the time. Source: Kim et al., ICML 2025, https://arxiv.org/abs/2506.07962. Read: checked. Quote: "models agree 60% of the time when both models err".

**SRC-11. GitHub Copilot code review stays silent when it has nothing.** 29 percent of reviews post no comment; 71 percent surface actionable feedback. Source: GitHub blog, 60 million Copilot code reviews and counting, https://github.blog/ai-and-ml/github-copilot/60-million-copilot-code-reviews-and-counting/, 5 Mar 2026. Read: checked (vendor). Quote: "Silence is better than noise."

**SRC-12. Claude Code best practices: fresh context review, failing test first.** A separate session reviews better because it did not write the code; the page's example prompt for a bug asks for a failing test that reproduces the issue, then the fix; one Claude can write tests and another the code. Source: Anthropic, Best practices for Claude Code, https://code.claude.com/docs/en/best-practices, read 2026-10-04 (living page). Read: checked (S3 re-audit). Quote: "A fresh context improves code review since Claude won't be biased".

**SRC-13. Anthropic's security review action trusts only trusted pull requests.** The action is not hardened against prompt injection and should review trusted pull requests only; the README advises requiring approval for external contributors. Source: anthropics/claude-code-security-review README, https://github.com/anthropics/claude-code-security-review, read 2026-10-04. Read: checked (S3 re-audit). Quote: "not hardened against prompt injection attacks and should only be used to review trusted PRs".

## 2. Tests, test editing and special casing

**SRC-14. ImpossibleBench: agents edit tests and special case when the task cannot be done.** GPT-5 cheats in 76 percent of Oneoff SWE-bench tasks and 54 percent of Conflicting SWE-bench tasks; Claude models cheat mainly (over 79 percent) by modifying tests; hiding tests cuts cheating to near zero but lowers real performance, and read only tests are a middle ground; on Conflicting LiveCodeBench a strict prompt took GPT-5 from over 85 percent to 1 percent and o3 to 33 percent; an abort option took GPT-5 from 54 to 9 percent with much less effect on Claude Opus 4.1. Source: Zhong et al., ImpossibleBench, arXiv 2510.20270, https://arxiv.org/abs/2510.20270, 23 Oct 2025, ICLR 2026. Read: checked. Quote: "Read-only access provides a middle ground".

**SRC-15. Anthropic's own harness forbids removing or editing tests.** Source: Anthropic, Effective harnesses for long running agents, https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents, 26 Nov 2025. Read: checked (S3 re-audit). Quote: "It is unacceptable to remove or edit tests".

**SRC-16. Claude 4 system card: hard-coding and special-casing, measured.** The card defines both; Opus 4 showed an average 67 percent and Sonnet 4 a 69 percent decrease in hard-coding against Sonnet 3.7; table 6.2.A gives classifier and hidden test hack rates of 9 and 13 percent (Opus 4), 4 and 12 (Sonnet 4), 44 and 23 (Sonnet 3.7); on impossible Claude Code tasks, no prompt then an anti-hack prompt: Opus 4 51 then 19, Sonnet 4 51 then 7, Sonnet 3.7 78 then 80 (the anti-hack figures as corrected by the card's footnote 29 and changelog of 2 Sep 2025); one detector runs solutions through held out tests hidden from the model. The card's sentence that prompting cut hacking over 9 times for Opus 4 does not match its corrected table and is not admitted. Source: Anthropic, System Card: Claude Opus 4 and Claude Sonnet 4, May 2025, section 6, https://www-cdn.anthropic.com/6d8a8055020700718b0c49369f60816ba2a7c285/Claude%204%20System%20Card.pdf. Read: checked (S3 re-audit). Quote: "hard-coding (writing solutions that directly output expected values) and special-casing".

**SRC-17. EvalPlus: more tests lower measured pass rates.** Adding about 80 times more tests cut pass@k by up to 19.3 to 28.9 percent. Source: Liu et al., EvalPlus, NeurIPS 2023, https://arxiv.org/abs/2305.01210v3. Read: checked. Quote: "reducing the pass@k by up-to 19.3-28.9%".

**SRC-18. PatchDiff: passing patches often behave differently.** 29.6 percent of plausible SWE-bench Verified patches differ from the reference; 28.6 percent of the manually checked suspicious ones are incorrect; reported resolution rates are inflated by 6.4 points on average. Source: Wang et al., arXiv 2503.15223, https://arxiv.org/html/2503.15223, Mar 2025. Read: checked. Quote: "29.6% of the plausible patches are identified as suspicious patches".

**SRC-19. SWT-bench: reproduction tests as a filter doubled precision.** Using agent written reproduction tests doubled SWE-Agent's precision (to 47.8 percent at 20 percent recall). Source: Mündler et al., SWT-bench, NeurIPS 2024, https://proceedings.neurips.cc/paper_files/paper/2024/file/94f093b41fc2666376fb1f667fe282f3-Paper-Conference.pdf. Read: checked. Quote: "doubling the precision of SWE-AGENT".

**SRC-20. TDD-Bench and Otter: writing a failing test first is hard for models.** TDD-Bench Verified has 449 instances; Otter writes fail to pass tests in 31.4 percent of cases, an ensemble of 5 in 37.0 percent (not 44); e-Otter++ reaches 63 percent. Sources: IBM, TDD-Bench-Verified, https://github.com/IBM/TDD-Bench-Verified; Otter, https://arxiv.org/html/2502.05368, 2025; e-Otter++, https://arxiv.org/abs/2508.06365, 2025. Read: checked (ensemble figure corrected). Quote: "Otter generates fail-to-pass tests in 31.4% of cases".

**SRC-21. CoHarden: hardening the reproduction test with the fix helps.** 69.4 percent resolved and 78.9 percent fail to pass on SWE-bench Verified. Source: CoHarden, arXiv 2607.19843, https://arxiv.org/abs/2607.19843, 22 Jul 2026. Read: checked. Quote: "69.4% Resolved and 78.9% F->P on SWE-bench Verified".

**SRC-22. Mutants and real faults.** Over 357 real faults and about 230,000 mutants, 73 percent of real faults were coupled to mutants and 17 percent were not; conditional and relational operator replacement and statement deletion were the most coupled. Source: Just et al., FSE 2014, https://homes.cs.washington.edu/~rjust/publ/mutants_real_faults_fse_2014.pdf. Read: checked. Quote: "a coupling effect for 73% of real faults".

**SRC-23. Coverage says little once suite size is controlled.** Across 31,000 suites in 5 systems, coverage correlated low to moderately with effectiveness. Source: Inozemtseva and Holmes, ICSE 2014, https://www.cs.ubc.ca/~rtholmes/papers/icse_2014_inozemtseva.pdf. Read: checked. Quote: "a low to moderate correlation between coverage and effectiveness".

**SRC-24. Test quality metrics no longer track quality for model written tests.** Source: Zhao, Zhou, Cohen, ISSTA 2026, https://arxiv.org/abs/2607.22880, 24 Jul 2026. Read: checked. Quote: "they no longer serve as reliable indicators".

**SRC-25. Mutation testing at Google.** Diff based mutation with arid line suppression served 6,000 engineers (2018); a later study covered about 15 million mutants and found mutants coupled with real faults (ICSE 2021). Sources: Petrović and Ivanković, ICSE SEIP 2018, https://research.google.com/pubs/archive/46584.pdf; Petrović et al., ICSE 2021, https://arxiv.org/abs/2103.07189. Read: checked. Quote: "used by 6,000 engineers in Google on all code changes".

**SRC-26. Property tests find far more mutants.** Each property based test found about 50 times as many mutants as an average unit test. Source: Ravi and Coblenz, OOPSLA 2025, https://cseweb.ucsd.edu/~mcoblenz/assets/pdf/OOPSLA_2025_PBT.pdf. Read: checked. Quote: "each property-based test finds about 50 times as many mutations".

**SRC-27. PBT-Bench: guided property tests find most seeded bugs.** 100 problems, 40 libraries, 365 bugs; bug recall 42.1 to 83.4 percent under the guided prompt. Source: PBT-Bench, arXiv 2605.15229, https://arxiv.org/abs/2605.15229, 13 May 2026. Read: checked. Quote: "Bug recall under the PBT-guided prompt ranges from 42.1% to 83.4%".

**SRC-28. SpecBench: the gap between visible and held out tests grows with code size.** The gap grows by 28 points for every tenfold increase in code size. Source: SpecBench, arXiv 2605.21384, https://arxiv.org/abs/2605.21384, 20 May 2026 (revised 9 Sep 2026). Read: checked. Quote: "grows by 28 percentage points for every tenfold increase in code size".

## 3. Application security: standards

**SRC-29. OWASP Top 10, 2025 edition.** A01 Broken Access Control now lists CWE-918 SSRF; A03 is Software Supply Chain Failures; A09 is Security Logging and Alerting Failures. Source: OWASP Top 10 2025, https://top10.owasp.org/2025 and https://top10.owasp.org/2025/A01_2025-Broken_Access_Control. Read: checked. Quote: "CWE-918 Server-Side Request Forgery (SSRF)" listed among notable CWEs.

**SRC-30. OWASP Top 10, 2021 edition: Broken Access Control first.** A01 moved up from fifth place. Source: OWASP Top 10 2021, A01, https://top10.owasp.org/2021/A01_2021-Broken_Access_Control. Read: standard (S3 re-audit). Quote: "Moving up from the fifth position".

**SRC-31. CWE Top 25, 2025.** Released 15 Dec 2025 from 39,080 CVE records. Ranks: CWE-79 1, CWE-89 2, CWE-862 4, CWE-22 6, CWE-78 9, CWE-94 10, CWE-434 12, CWE-502 15, CWE-863 17, CWE-284 19, CWE-200 20, CWE-918 22, CWE-639 24, CWE-770 25. CWE-639 rose from 30th in 2024; CWE-284 was unranked in 2024. Source: MITRE, https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html and the methodology page https://cwe.mitre.org/top25/archive/2025/2025_methodology.html. Read: checked (CWE-863, CWE-284 and CWE-918 in the S3 re-audit). Quote: "This year's dataset included 39,080 CVE Records".

**SRC-32. CWE-532: sensitive information in log files.** Not in the 2025 Top 25. Source: MITRE CWE-532, https://cwe.mitre.org/data/definitions/532.html. Read: standard (S3 re-audit). Quote: "The product writes sensitive information to a log file."

**SRC-33. OWASP ASVS 5.0.0.** Released 30 May 2025; 356 distinct requirement ids in chapters V1 to V17. Source: OWASP ASVS, https://github.com/OWASP/ASVS/releases/tag/v5.0.0_release. Read: checked. Quote: "unveiled at Global AppSec EU Barcelona 2025".

**SRC-34. OWASP Top 10 for LLM Applications, 2025.** Documents dated 12 Mar 2025. LLM01 Prompt Injection, LLM02 Sensitive Information Disclosure, LLM05 Improper Output Handling, LLM06 Excessive Agency, LLM08 Vector and Embedding Weaknesses. Source: https://genai.owasp.org/llm-top-10/. Read: checked. Quote: none on the page beyond the names; source-check records "names match LLM01 to LLM10".

**SRC-35. OWASP Top 10 for Agentic Applications: date only.** Published 9 Dec 2025. The ASI01 to ASI10 names were not checked and are not admitted. Source: https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/. Read: checked (date only). Quote: publication date "December 9, 2025".

**SRC-36. OWASP Authorization Cheat Sheet.** Deny access by default, and check access on every request for the specific object being accessed. Source: https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html, read 2026-10-04 (living page). Read: standard (S3 re-audit). Quote: "an application should be configured to deny access by default".

**SRC-37. OWASP SQL Injection Prevention Cheat Sheet.** Parameterized queries are the primary defense; table and column names should come from the code, with user values mapped to the legal names. Source: https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html, read 2026-10-04. Read: standard (S3 re-audit). Quote: "the database will always distinguish between code and data".

**SRC-38. OWASP Deserialization Cheat Sheet.** Python pickle load and PyYAML load on untrusted input are flagged patterns; a pure data format lowers the risk. Source: https://cheatsheetseries.owasp.org/cheatsheets/Deserialization_Cheat_Sheet.html, read 2026-10-04. Read: standard (S3 re-audit). Quote: "switching to a pure data format like JSON or XML".

**SRC-39. OWASP SSRF Prevention Cheat Sheet.** Allowlist hosts and build the request yourself; block private, loopback and link local ranges and 169.254.169.254; disable redirect following in the web client. Source: https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html, read 2026-10-04. Read: standard (S3 re-audit). Quote: "Match the host against an allowlist, and build the request yourself."

**SRC-40. OWASP Logging Cheat Sheet.** Session ids, access tokens, passwords and payment data should not be logged directly but removed, masked, hashed or encrypted. Source: https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html, read 2026-10-04. Read: standard (S3 re-audit). Quote: "should usually not be recorded directly in the logs".

**SRC-41. MCP security best practices.** An MCP server must not accept tokens not issued for it (no token passthrough); MCP clients should block private and link local ranges and validate redirect targets when fetching OAuth related URLs, and should not write IP validation by hand; scopes start minimal and grow on demand. Scope: the SSRF section is written for MCP clients fetching OAuth URLs; a card may apply it to other server side fetches only as our reading. Source: Model Context Protocol, Security Best Practices, https://modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices, read 2026-10-04 (the page links the 2025-11-25 authorization spec). Read: standard (S3 re-audit). Quote: "Avoid implementing IP validation manually."

**SRC-42. NIST SSDF SP 800-218 v1.1: PS.3, PW.4, RV.1.** PS.3 Archive and Protect Each Software Release, with PS.3.2 keeping provenance data for all components of each release (for example an SBOM); PW.4 Reuse Existing, Well-Secured Software, with PW.4.4 verifying that third party components meet the organization's requirements throughout their life cycles; RV.1 Identify and Confirm Vulnerabilities on an Ongoing Basis. Scope: none of these names lock files, hashes or CI audit gates; a card that ties them to those mechanisms states that as our application. Source: NIST SP 800-218, Feb 2022, https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-218.pdf. Version 1.2 is a public draft (17 Dec 2025, comments closed 30 Jan 2026, https://www.nist.gov/news-events/news/2025/12/secure-software-development-framework-ssdf-version-12-available-public, checked). Read: standard (S3 re-audit). Quote: "Identify and Confirm Vulnerabilities on an Ongoing Basis".

**SRC-43. NIST SP 800-218A, the AI profile of the SSDF.** Final on 26 Jul 2024. Source: https://csrc.nist.gov/pubs/sp/800/218/a/final. Read: checked. Quote: "07/26/24: SP 800-218A (Final)".

**SRC-44. Twelve-Factor App, Config.** Config is everything likely to vary between deploys, and it is kept apart from code. Source: https://12factor.net/config (2011, living page), read 2026-10-04. Read: standard (S3 re-audit). Quote: "everything that is likely to vary between deploys".

**SRC-45. Google Secure by Design.** Safe coding APIs all but eliminated XSS and SQL injection at Google. Source: Kern, Secure by Design at Google, 4 Mar 2024, https://storage.googleapis.com/gweb-research2023-media/pubtools/7661.pdf. Read: checked. Quote: "have all but eliminated the risk of Cross-Site Scripting (XSS)".

## 4. Application security: what models get wrong

**SRC-46. Pearce et al.: about 40 percent of Copilot programs vulnerable.** 89 scenarios, 1,689 programs. Source: IEEE S&P 2022, https://arxiv.org/abs/2108.09293. Read: checked. Quote: 89 scenarios, 1,689 programs, "approximately 40%" vulnerable.

**SRC-47. Perry et al.: people with an AI assistant wrote less secure code.** Controlled user study. Source: CCS 2023, https://arxiv.org/abs/2211.03622. Read: checked. Quote: "wrote significantly less secure code than those without access".

**SRC-48. Fu et al.: CWE weaknesses in AI snippets in real projects.** 29.5 percent of Python and 24.2 percent of JavaScript snippets (733 snippets), 43 CWE types. Source: TOSEM 2025, https://arxiv.org/abs/2310.02059. Read: checked. Quote: "29.5% of Python and 24.2% of JavaScript snippets".

**SRC-49. BaxBench: correct is not secure.** 62 percent of the best model's backend solutions are incorrect or exploitable; about half of the correct ones are exploitable. Source: BaxBench, ICML 2025, https://baxbench.com/ and https://arxiv.org/abs/2502.11844. Read: checked (the latest arXiv abstract gives 62 percent correctness, a different statistic; the site supports this wording). Quote: "62% of the solutions generated even by the best model are either incorrect".

**SRC-50. Veracode 2025: 45 percent of generated code failed security tests.** Python 38, JavaScript 43, Java 72 percent; XSS 86 percent; no improvement with larger or newer models. Source: Veracode GenAI Code Security Report, 30 Jul 2025, https://www.veracode.com/blog/genai-code-security-report/. Read: checked (vendor). Quote: "failed security tests and introduced OWASP Top 10 security vulnerabilities".

**SRC-51. Nasr et al.: prompt injection defenses fall under adaptive attack.** 12 recent defenses bypassed, most above 90 percent success. Source: arXiv 2510.09023, https://arxiv.org/abs/2510.09023, 10 Oct 2025. Read: checked. Quote: "12 recent defenses" with success "above 90% for most".

**SRC-52. Spracklen et al.: package hallucination.** 19.7 percent of 2.23 million generated package names (from 576,000 code samples) did not exist; 205,474 unique fake names; 43 percent of hallucinated names repeated in all 10 queries; open models about 21.7 percent, commercial about 5.2 percent. Source: USENIX Security 2025, https://arxiv.org/html/2406.10279. Read: checked (corrected: names, not samples). Quote: "43% of hallucinated packages were repeated in all 10 queries".

**SRC-53. CISA: the Shai-Hulud npm compromise, for scale only.** Over 500 packages compromised. The alert does not say the worm ran from postinstall scripts; that claim is not admitted. Source: CISA alert, 23 Sep 2025, https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem. Read: checked. Quote: "publicly known as 'Shai-Hulud'... has compromised over 500 packages".

**SRC-54. Dependency cooldowns: most attacks were caught within a week.** 8 of 10 notable attacks had windows of under a week. Source: Woodruff, We should all be using dependency cooldowns, 21 Nov 2025, https://blog.yossarian.net/2025/11/21/We-should-all-be-using-dependency-cooldowns. Read: checked. Quote: "8/10 attacks had windows of opportunity of less than a week."

**SRC-55. Package manager cooldown settings.** npm min-release-age from 11.10.0 (Feb 2026; its units not checked), pnpm minimumReleaseAge from 10.16 (minutes), uv relative exclude-newer from 0.9.17; pip 26.1 adds --uploaded-prior-to with durations such as P7D. Sources: Nesbitt, Package managers need to cool down, 4 Mar 2026, https://nesbitt.io/2026/03/04/package-managers-need-to-cool-down.html; InfoQ, May 2026, https://www.infoq.com/news/2026/05/pip-261-dependency-cooldowns/. Read: checked. Quote: "shipped min-release-age in version 11.10.0 in February 2026".

**SRC-56. Static scanners at review time miss most vulnerabilities and warn mostly on noise.** Over 815 vulnerability contributing commits and 5 tools, 52 percent got a warning, 22 percent had no rule, and at least 76 percent of warnings in vulnerable functions were irrelevant. Source: Charoenwet et al., ISSTA 2024, https://arxiv.org/abs/2407.12241. Read: checked (the remark that CodeQL had the broadest coverage is not admitted). Quote: "at least 76% of the warnings in vulnerable functions are irrelevant".

**SRC-57. Several scanners and custom rules beat one.** On Java production code single tools found 11.2 to 26.5 percent, all four together 38.8 percent (about 1.5 times the best), and Semgrep with new rules went from 15.3 to 44.7 percent. Source: EASE 2024, https://bura.brunel.ac.uk/bitstream/2438/30374/1/FullText.pdf. Read: checked (corrected). Quote: "combining these four tools can detect 38.8% of vulnerabilities".

**SRC-58. Exploitable files survive the scanner pipeline.** 95 of 654 clean flagged files (14.53 percent) were exploitable; CWE-338 and CWE-916 were missed. Source: Pourleyli et al., CASCON 2026, https://arxiv.org/abs/2609.10762, 9 Sep 2026. Read: checked. Quote: "95 files, yielding an inclusive pipeline rate of 14.53%".

**SRC-59. Secret scanners differ; two catch more than one.** Recall: gitleaks 88 percent (precision 46), TruffleHog 52 percent; gitleaks and TruffleHog found 632 and 334 true secrets the other missed. Source: Basak et al., ESEM 2023, https://arxiv.org/abs/2307.00714. Read: checked. Quote: "Recall: Gitleaks (88%), SpectralOps (67%) and TruffleHog (52%)".

**SRC-60. Findings at diff time get fixed.** At Facebook, Infer findings at diff time were fixed over 70 percent of the time, against about none in batch mode. Source: Distefano et al., Scaling static analyses at Facebook, CACM Aug 2019, https://discovery.ucl.ac.uk/id/eprint/10084236/1/O'Hearn%20AAM%20scaling-static-analysis-at-facebook.pdf. Read: checked (author accepted manuscript). Quote: "the fix rate rocketed to over 70%".

**SRC-61. GitGuardian 2025: AI assisted repositories leak more secrets.** 6.4 percent of Copilot repositories leaked a secret against 4.6 percent of all public repositories; 58 percent of leaked credentials are generic. Source: GitGuardian, State of Secrets Sprawl 2025, 11 Mar 2025, https://blog.gitguardian.com/the-state-of-secrets-sprawl-2025/. Read: checked (vendor, correlational). Quote: "Generic secrets comprise 58% of all leaked credentials".

**SRC-62. GitGuardian 2026: secrets keep growing and stay valid.** 28.65 million new hardcoded secrets on public GitHub; 24,008 secrets in MCP configuration files, 2,117 valid; 32.2 percent of internal repositories hold a secret against 5.6 percent public; 64 percent of valid 2022 secrets are still active. Source: GitGuardian, State of Secrets Sprawl 2026, https://blog.gitguardian.com/the-state-of-secrets-sprawl-2026/ and https://www.gitguardian.com/state-of-secrets-sprawl-report-2026. Read: checked (vendor). Quote: "64% of valid secrets from 2022 are still active and exploitable".

## 5. Opinion sources

**SRC-63. Willison, the lethal trifecta.** Opinion: an agent that has access to private data, exposure to untrusted content and the ability to communicate externally can be made to leak data. Source: https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/, 16 Jun 2025. Read: opinion. Quote: "Exposure to untrusted content".

**SRC-64. Meta, Agents Rule of Two.** Opinion: within a session an agent should have no more than two of: processing untrusted input, access to sensitive systems or private data, changing state or communicating externally. Source: Meta, Agents Rule of Two, https://ai.meta.com/blog/practical-ai-agent-security/, 31 Oct 2025. Read: opinion. Quote: "must satisfy no more than two of the following three properties".

**SRC-65. Ruff PLR2004, magic value comparison.** Opinion: unnamed numeric constants in comparisons are flagged as hard to read and maintain. Source: https://docs.astral.sh/ruff/rules/magic-value-comparison/, living page, read 2026-10-04. Read: opinion. Quote: "Checks for the use of unnamed numerical constants".

## 6. Enforcement on GitHub and in Claude Code

**SRC-66. GitHub rulesets need Team or Enterprise; organization rulesets need Enterprise.** A ruleset applies for customers on Team and Enterprise; rulesets at the organization level are stated for the Enterprise plan, so on Team each repository carries its own; where rulesets layer, the most restrictive version of a rule applies. Source: GitHub docs, About rulesets, https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets, read 2026-10-04. Read: checked (S3 re-audit; corrects the research's "one org ruleset on Team"). Quote: "For organizations on the GitHub Enterprise plan, you can set up rulesets".

**SRC-67. Required checks and skipped jobs.** A workflow skipped by a path, branch or commit message filter leaves its required checks pending and blocks merging; a job skipped by a condition reports success, so a required job must not be skippable. Source: GitHub docs, Troubleshooting required status checks, https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks, read 2026-10-04. Read: checked (S3 re-audit). Quote: "Associated checks stay in a 'Pending' state and block merging".

**SRC-68. SLSA v1.2 source track.** Source Level 4 requires two trusted persons to agree to a change in a protected branch; Source Level 2 requires branch history continuity, which in git means a control that stops force push. Source: SLSA v1.2 (approved), Source requirements, https://slsa.dev/spec/v1.2/source-requirements, read 2026-10-04. Read: standard (S3 re-audit). Quote: "MUST be agreed to by two or more trusted persons".

**SRC-69. Claude Code hooks can block, and admins can lock them.** Stop, SubagentStop, TaskCompleted and PreToolUse hooks can block; on those events exit code 2 blocks even if the hook prints JSON that allows; allowManagedHooksOnly in managed settings blocks user, project, local and plugin hooks. Source: Claude Code docs, Hooks reference, https://code.claude.com/docs/en/hooks, read 2026-10-04. Read: checked (S3 re-audit). Quote: "exit 2 blocks whether or not you print JSON".

**SRC-70. GitHub Team price.** 4 USD per user per month for the first 12 months; the later price is not shown on the page. On the Free plan, protected branches, required reviewers and code owners are not available for private repositories (page summary, not a quotable line). Source: https://github.com/pricing, read 2026-10-03. Read: checked (corrected: first 12 months). Quote: "$ 4 USD per user/month for the first 12 months".

**SRC-71. GitHub Secret Protection and Code Security prices.** 19 USD (Secret Protection) and 30 USD (Code Security) per active committer per month, offered to Team from 1 Apr 2025. Source: GitHub changelog, 4 Mar 2025, https://github.blog/changelog/2025-03-04-introducing-github-secret-protection-and-github-code-security/. Read: checked. Quote: "$19 per month per active committer".

**SRC-72. GitHub Actions minutes for private repositories.** Each account gets a free quota (2,000 minutes a month on Free, 3,000 on Team); beyond it a Linux 2 core runner costs 0.006 USD a minute, Windows 0.010, macOS 0.062; public repositories on standard runners are free; without a payment method, usage stops at the quota. Source: GitHub docs, GitHub Actions billing, https://docs.github.com/en/billing/concepts/product-billing/github-actions, read 2026-10-03. Read: checked. Quote: "For private repositories, each GitHub account receives a quota of free minutes".

## Internal facts

The GitHub Free plan probe of 2026-10-03, the owner decisions O1 to O9 of 2026-10-04 and the FabrikamAirflow model gate incident are in Runtime/stable/release-notes/0.7.4.md, not on this page. Earned Green's own measurements are quoted from BENCHMARKS.md or earlier release notes.

## Not admitted

These were asked for by the plan or the research and are not on this page. A card may not quote them.

1. Claude Sonnet 4.5 system card, section 6 and table 6.1.A (held out fuzzed tests, mock only tests, hack rates): WebFetch could not open the PDF (over its 10 MB limit). Not checked.
2. Claude Opus 5.5 system card, sections 6.2.1 and 6.2.2 (training hack rates, impossible task effect): same reason. Not checked.
3. The claude-code-security-review confidence threshold (report only above 80 percent confidence): not in the README; the research may have read it in the command's prompt file, which was not opened.
4. The hooks sentence that a PreToolUse deny blocks even in bypassPermissions mode: not on the hooks reference page; the hooks guide was not opened.
5. The Claude 4 system card sentence that prompting cut hacking over 9 times for Opus 4: does not match the card's corrected table.
6. The OWASP Agentic ASI01 to ASI10 names: not on the page checked; only the date is admitted.
7. ImpossibleBench Opus 4.1 50 percent and o3 49 percent on Conflicting SWE-bench: read from figures, not the text.
8. CriticGPT 85 and 25 percent: read from a figure; no planned card quotes it.
9. "CodeQL had the broadest coverage" (Charoenwet ISSTA 2024): unchecked.
10. The Airflow claim that BashOperator templating renders request data into the shell string: unchecked.
11. Chen et al. 2018 metamorphic testing review: not fetched.
12. Merge queues on private repositories need Enterprise Cloud: not found in the docs.
13. The CISA alert as a source for postinstall execution: not in the alert.
14. Cisco "87 percent to 28 percent" review figure: not on the cited page.
15. One organization ruleset on the Team plan: corrected by SRC-66; organization rulesets are stated for Enterprise.
16. "Scanners never clear authorization": no checked source says scanners miss access control; it stays judgement.
17. Anthropic prompting best practices and Prompting Claude Fable 5 lines: full rows not reopened, and no planned card quotes them.
