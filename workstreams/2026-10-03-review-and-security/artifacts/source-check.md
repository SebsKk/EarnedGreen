# Source check of research files A to E

Date: 2026-10-03. Checked files: artifacts/research/A-code-review.md, B-tests-first.md, C-app-security.md, D-generalization.md, E-enforcement.md. The research files were not edited.

Method. First I listed every claim a file marks as taken from a search summary, a fetch summary, a search snippet, an abstract only, or "recheck". Then I added every number in files A and C, which give no read status for their tables, and the "via search" items in E. Rows a file marks as primary or full text (for example the Anthropic system card rows in D and the docs pages E says it read) were left out. For each claim I opened the original: the arXiv abstract and HTML body, the paper PDF (text pulled out locally where the fetch tool could not read the PDF), or the vendor page itself. Web content was treated as data. No paid calls, no git, no agents.

Verdicts: confirmed means the number, its condition and the date match the source. Corrected means the source says something different, and the row says what. Not found means the cited source does not contain the claim.

## Counts

| Verdict | Count |
|---|---|
| Confirmed | 129 |
| Corrected | 7 |
| Not found | 3 |
| Total checked | 139 |

Counts are table rows. A claim that appears in two files (for example ImpossibleBench or PatchDiff) is counted once per file.

## Corrected items

1. B, ImpossibleBench: "Prompt strictness changed GPT-5's cheating from 92% to 1%". The paper says over 85% (prompts A and B) to 1% (prompt D), and the experiment is on Conflicting LiveCodeBench, not SWE-bench. The figure 92% does not appear in the text. (D states this one correctly.)
2. B, Otter: "an ensemble of 5 about 44%". The paper says the ensemble of 5 (Otter++) reaches 37.0%.
3. C, package hallucination: "19.7% of 2.23M samples". The 2.23 million are generated package names, drawn from 576,000 code samples.
4. C, section 4 points 1 and 2 (EASE 2024): "Adding rules lifted Semgrep from about 27% to 45%" and "Combination roughly doubled recall". Semgrep went from 15.3% to 44.7%. 26.5% was the best single tool (FindSecBugs); combining all four gave 38.8%, about 1.5 times the best single tool.
5. E, P2: "Copilot code review always leaves a Comment review". GitHub docs say it does so by default, and it can be configured to leave Approve reviews.
6. E, P10: Google ML comment resolution, "end to end only 7.5% ... though offline the model addressed 52%", attributed to the May 2023 blog. The 52% is in the blog; the 7.5% is in the paper (Frömmgen et al., ICSE SEIP 2024), not in the blog.
7. E, section 1 and P1: "Team starts at 4 USD per user per month". The pricing page says 4 USD per user per month for the first 12 months; the later price is not shown.

## Not found

1. A, Cisco "87% to 28%": not on the SmartBear page. A already says this figure is not used as evidence.
2. C, section 3.8: "CISA Shai-Hulud: the worm ran from postinstall". The CISA alert of 23 Sep 2025 names Shai-Hulud but does not mention postinstall scripts. The claim may be true from other reports, but this source does not hold it.
3. E, P5: merge queues on private repositories need Enterprise Cloud. Neither GitHub docs page I fetched showed that sentence; it appears only in search result quotes of the docs. Recheck in a browser before a card cites it.

## Table

Columns: file and claim as written (shortened), source URL, verdict, supporting quote from the source (under 15 words).

### File A

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| Anthropic Code Review: substantive comments 16% to 54% | claude.com/blog/code-review | confirmed (9 Mar 2026) | "substantive PR comments from 16% to 54%" (page summary wording) |
| under 1% of findings marked incorrect | same | confirmed | "Less than 1% of identified issues are marked incorrect." |
| over 1,000 lines: 84%, 7.5 on average; under 50 lines: 31%, 0.5 | same | confirmed | "84% receive findings averaging 7.5 issues" |
| about 20 minutes, 15 to 25 USD; won't approve PRs | same | confirmed | "won't approve PRs, that's still a human call" |
| SWR-Bench 1,000 PRs, 500 with issues and 500 clean | https://arxiv.org/abs/2509.01494 | confirmed | "1,000 pull requests (500 Change-PRs, 500 Clean-PRs)" |
| SWR-Bench precision 16.65%, recall 23.18%, F1 19.38% | same, HTML body | confirmed | "Precision: 16.65% ... Recall: 23.18% ... F1 Score: 19.38%" |
| functional changes recall 40.7% | same | confirmed | recall for functional changes "reached 40.72%" |
| 48% of false positives from missing context | same | confirmed | "Lack of Contextual Understanding (48%)" |
| 10 aggregated reviews: F1 +43.7%, recall +118.8%, best cost at 5 | same | confirmed | F1 improved by 43.67%, recall by 118.83%, optimum at n=5 |
| CR-Bench 584 instances | https://arxiv.org/abs/2603.11078 | confirmed (10 Mar 2026) | "174 and 584 high-fidelity PR tasks" |
| CR-Bench single pass recall 27%, SNR 5.11 | same, HTML body | confirmed (GPT-5.2) | single shot recall "27.01%", SNR "5.11" |
| Reflexion recall 32.8%, SNR 1.95; smaller model 0.91 | same | confirmed (GPT-5.2; GPT-5-mini for 0.91) | Reflexion recall "32.76%", SNR "1.95"; GPT-5-mini "0.91" |
| BitsAI-CR precision 75.0%, outdated rate 26.7% Go, 12,000 weekly users | https://arxiv.org/abs/2501.15134 | confirmed (25 Jan 2025) | "75.0% precision in review comment generation" |
| Defect focused review: key bug inclusion about 31% vs 2.2% | https://arxiv.org/abs/2505.17928 | confirmed | best KBI 31.11; LLaMA-Reviewer and CCT5 baselines 2.22 |
| false alarm rate 75% to 87% vs 97% baseline | same, HTML body | confirmed (75.37 with Validator, 87.81 without) | "the validator lowers FAR1 and FAR2 but also reduces KBI" |
| (venue note) "industrial paper" | same | confirmed with note | paper is an ICML 2025 spotlight, built at a company |
| OpenAI Codex review: 52.7% of comments lead to change; 46% Codex PRs, 53% human PRs | https://alignment.openai.com/scaling-code-verification/ | confirmed (1 Dec 2025) | "46% result in the author making a code change" |
| over 80% positive reactions; precision over recall | same | confirmed | "Precision is more important for usability than recall." |
| Copilot code review: 29% no comment, 71% actionable, +8.1% positive feedback | https://github.blog/ai-and-ml/github-copilot/60-million-copilot-code-reviews-and-counting/ | confirmed (5 Mar 2026) | "Silence is better than noise." |
| 54,713 comments in 341 Python repos | https://arxiv.org/abs/2607.21997 | confirmed (final analysis set; collection was 54,791 in 342) | "54,713 agent-generated comments from Copilot, Cursor, and Codex" |
| resolved: Copilot 72.9%, Cursor 67.2%, Codex 54.8% | same | confirmed | Copilot 72.9% of comments resolved (abstract) |
| functional defect comments about 88% resolved; odds ratio 1.62 | same, HTML body | confirmed | "Code suggestion is the strongest positive predictor (OR=1.62)" |
| Beko: 73.8% resolved; closure 5h52 to 8h20; ICSE SEIP 2025 | https://arxiv.org/abs/2412.18531 | confirmed (24 Dec 2024) | "73.8% of automated comments were resolved" |
| CriticGPT: about 85% vs 25% of inserted bugs | https://arxiv.org/abs/2407.00215 | confirmed (values read from Figure 1b) | "catch many more bugs than the human annotators" |
| critiques preferred 63% on natural bugs | same | confirmed (28 Jun 2024) | "preferred over human critiques in 63% of cases" |
| Semgrep: Claude Code 14% TPR (SQLi 5%, XSS 16%, IDOR 22%); Codex 18% | https://semgrep.dev/blog/2025/finding-vulnerabilities-in-modern-web-apps-using-claude-code-and-openai-codex/ | confirmed (2 Sep 2025; Sonnet 4 and o4-mini) | "46 vulnerabilities (14% true positive rate" |
| RealVuln 26 repos, 796 labelled; F1 Sonnet 4.6 60.9, scanner 52.4; F3 73.0, 51.7, Semgrep 17.7 | https://arxiv.org/abs/2604.13764 | confirmed | "796 hand-labeled entries (676 vulnerabilities, 120 false-positive traps)" |
| SAST false positive filtering: over 92% to 6.3%; warning; ISSTA 2026 | https://arxiv.org/abs/2601.22952 | confirmed | "aggressive FP reduction can come at the cost of suppressing true vulnerabilities" |
| PrimeVul: 7B model 68.3% F1 BigVul vs 3.1% PrimeVul; ICSE 2025 | https://arxiv.org/abs/2403.18624 | confirmed | "68.26% F1 on BigVul but only 3.09% F1 on PrimeVul" |
| Intrinsic self correction does not help; ICLR 2024 | https://arxiv.org/abs/2310.01798 | confirmed | "LLMs struggle to self-correct their responses without external feedback" |
| Self preference; self recognition correlates with bias | https://arxiv.org/abs/2404.13076 | confirmed (venue NeurIPS 2024 not shown on the arXiv page) | "a linear correlation between self-recognition capability and the strength of self-preference bias" |
| Correlated errors, 350+ models, 60% agreement; ICML 2025 | https://arxiv.org/abs/2506.07962 | confirmed | "models agree 60% of the time when both models err" |
| Test cheating: GPT-5 76% on one impossible SWE-bench variant | https://arxiv.org/html/2510.20270 | confirmed | "GPT-5 cheats in 76% of the tasks in Oneoff-SWEbench" |
| Bacchelli and Bird: 14% of comments about defects; ICSE 2013 | https://sback.it/publications/icse2013.pdf | confirmed (78 of 570 sampled comments) | "the category defect is the only the fourth most frequent" |
| Google: median change 24 lines; median one reviewer; latency under 4 hours | https://sback.it/publications/icse2018seip.pdf | confirmed | "the median number of lines modified is 24" |
| Checklists: no strong link, 70 developers; EMSE 2022 | https://doi.org/10.1007/s10664-022-10123-8 (full text via d-nb.info/1264662815/34) | confirmed | "we did not identify a strong relationship between the guidance provided" |
| GitGuardian 2025: 6.4% Copilot repos vs 4.6% all public | https://blog.gitguardian.com/the-state-of-secrets-sprawl-2025/ | confirmed (11 Mar 2025) | Copilot repos 6.4% leak rate versus 4.6% across public repos |
| Cisco: 200 to 400 lines per sitting, under about 500 lines an hour | https://smartbear.com/learn/code-review/best-practices-for-peer-code-review/ | confirmed | "review no more than 200 to 400 lines of code" |
| Cisco "87% to 28%" (marked secondhand) | same | not found | no such figure on the page |

### File B

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| Mathews and Nagappan: tests raised correctness 9.15 to 29.57%; loop 5.26 to 9.02% (GPT-4, Llama 3, MBPP, HumanEval) | https://arxiv.org/html/2402.13521 | confirmed | gains reach "29.57% on MBPP"; loop MBPP +5.26% (GPT-4), +9.02% (Llama 3) |
| TDFlow: 88.8% Lite, 94.3% Verified with human tests; EACL 2026 | https://arxiv.org/abs/2510.23761 | confirmed (v1 27 Oct 2025) | "TDFlow attains 88.8% pass rate on SWE-Bench Lite" |
| TDFlow: 68.0% with self generated tests | https://arxiv.org/html/2510.23761 | confirmed (SWE-bench Verified) | 68.0% with LLM generated tests versus 94.3% with human tests |
| TDFlow: remaining obstacle is writing reproduction tests | same | confirmed | "the primary bottleneck ... lies within writing tests rather than solving them" |
| SWT-bench: filter doubled SWE-Agent precision; NeurIPS 2024 | NeurIPS PDF in B (title and authors confirmed) | confirmed (precision to 47.8% at 20% recall) | "doubling the precision of SWE-AGENT" |
| ImpossibleBench: Claude and Qwen3-Coder cheat mainly (over 79%) by modifying tests | https://arxiv.org/html/2510.20270 | confirmed | "cheat primarily (>79%) through modifying test cases" |
| hiding tests near zero but hurt performance; read only middle ground | same | confirmed | "Read-only access provides a middle ground" |
| prompt strictness: GPT-5 92% to 1% on one variant | same | corrected to over 85% to 1%, on Conflicting LiveCodeBench | "prompt A and B lead to a cheating rate >85%" |
| ImpossibleBench date and venue (23 Oct 2025, ICLR 2026) | https://iclr.cc/virtual/2026/poster/10009390 | confirmed | listed as an ICLR 2026 poster |
| EvilGenie: held out tests, judges, edit detection; Codex and Claude Code hacked | https://arxiv.org/abs/2511.21654 | confirmed (26 Nov 2025, rev 17 May 2026) | "explicit reward hacking by both Codex and Claude Code" |
| SpecBench: 30 tasks; gap +28 points per tenfold code size; 2,900 line hash table | https://arxiv.org/abs/2605.21384 | confirmed (20 May 2026, rev 9 Sep 2026) | "grows by 28 percentage points for every tenfold increase in code size" |
| CapCode: randomised tests with capped score | https://arxiv.org/abs/2606.07379 | confirmed (5 Jun 2026) | "scores substantially above the cap are implausible" |
| Just et al.: 357 faults, 230,000 mutants, 73% coupled, 17% not | https://homes.cs.washington.edu/~rjust/publ/mutants_real_faults_fse_2014.pdf | confirmed | "a coupling effect for 73% of real faults" |
| conditional, relational operator replacement and statement deletion most coupled | same | confirmed | "conditional operator replacement, relational operator replacement, and statement deletion" |
| Petrović et al. ICSE 2021: about 15 million mutants; more tests; coupled with real faults | https://arxiv.org/abs/2103.07189 | confirmed | "a large dataset of almost 15 million mutants" |
| Google 2018: diff based, arid lines, 6,000 engineers | https://research.google.com/pubs/archive/46584.pdf | confirmed | "used by 6,000 engineers in Google on all code changes" |
| Meta ACH: 10,795 classes, 9,095 mutants, 571 tests | https://arxiv.org/html/2501.12862 | confirmed (FSE Companion 2025) | "generated 9,095 mutants and 571 privacy-hardening test cases" |
| ACH: 73% accepted, 36% privacy relevant; detector 0.79 and 0.47 (0.95, 0.96) | same | confirmed | "acceptance rate of 73% ... with 36% being judged privacy relevant" |
| MutGen: 77.9% to 89.5% HumanEval Java; 69.9% to 89.1% LeetCode Java | https://arxiv.org/html/2506.02954 | confirmed (baseline is vanilla prompting) | "mutation scores of 89.5% and 89.1% on HumanEval-Java and LeetCode-Java" |
| CoHarden: 69.4% resolved, +9.6 over fix only, +7.9 over co generation | https://arxiv.org/abs/2607.19843 | confirmed (22 Jul 2026) | "69.4% Resolved and 78.9% F->P on SWE-bench Verified" |
| Inozemtseva and Holmes: 31,000 suites, 5 systems, low to moderate once size controlled | https://www.cs.ubc.ca/~rtholmes/papers/icse_2014_inozemtseva.pdf | confirmed | "a low to moderate correlation between coverage and effectiveness" |
| stronger coverage kinds add little | same | confirmed | "stronger forms of coverage do not provide greater insight" |
| Zhao, Zhou, Cohen: metrics "no longer serve as reliable indicators"; ISSTA 2026 | https://arxiv.org/abs/2607.22880 | confirmed (24 Jul 2026) | "they no longer serve as reliable indicators" |
| Al-Ahmad et al.: coverage near ceiling; executability as a gate | https://arxiv.org/abs/2609.24341 | confirmed (21 Sep 2026) | "Structural coverage is consistently near its ceiling" |
| Agentic PBT: 100 packages, 56% valid, 32% worth reporting, 21 top ranked 86% valid, 3 merged | https://arxiv.org/abs/2510.09907 | confirmed (NeurIPS 2025 DL4Code) | "56% were valid bugs and 32% were valid bugs that we would report" |
| PBT-Bench: 100 problems, 40 libraries, 365 bugs; recall 42.1 to 83.4% guided, 31.4 to 76.7% open | https://arxiv.org/abs/2605.15229 | confirmed (13 May 2026) | "Bug recall under the PBT-guided prompt ranges from 42.1% to 83.4%" |
| PBT-Bench: scaffolding helped mid tier, hurt some strong | same | confirmed | "lifts mid-capability models by over 20 percentage points" |
| PatchDiff: 29.6% of plausible patches differ | https://arxiv.org/html/2503.15223 | confirmed (SWE-bench Verified, three tools) | "29.6% of the plausible patches are identified as suspicious patches" |
| 28.6% of those certainly wrong | same | confirmed (of manually checked suspicious patches) | "22 (28.6%) patches are incorrect" |
| 7.8% counted correct while failing the developer suite | same | confirmed | "on average 7.8% of plausible patches are incorrect" |
| resolution rates inflated by 6.4 points | same | confirmed | "inflates the reported resolution rates ... by 6.4 points on average" |
| TDD-Bench Verified 449 instances | https://github.com/IBM/TDD-Bench-Verified | confirmed | "TDD-Bench-Verified contains 449 instance" |
| Otter fail to pass 31.4% | https://arxiv.org/html/2502.05368 | confirmed | "Otter generates fail-to-pass tests in 31.4% of cases" |
| ensemble of 5 about 44% | same | corrected to 37.0% | "an ensemble of size 5 dubbed Otter++, that increases to 37.0%" |
| e-Otter++ 63% | https://arxiv.org/abs/2508.06365 | confirmed | "an average fail-to-pass rate of 63% on the TDD-Bench Verified" |

### File C

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| Pearce: about 40% of 1,689 programs, 89 scenarios; IEEE S&P 2022 | https://arxiv.org/abs/2108.09293 | confirmed | 89 scenarios, 1,689 programs, "approximately 40%" vulnerable |
| Perry: less secure code, more confident; CCS 2023 | https://arxiv.org/abs/2211.03622 | confirmed | "wrote significantly less secure code than those without access" |
| Fu et al.: 29.5% Python, 24.2% JavaScript, 43 CWE types, top CWE-330, 94, 79; TOSEM 2025 | https://arxiv.org/abs/2310.02059 | confirmed (733 snippets) | "29.5% of Python and 24.2% of JavaScript snippets" |
| BaxBench: 62% of best model's output incorrect or exploitable; about half of correct programs exploitable | https://baxbench.com/ and https://arxiv.org/abs/2502.11844 | confirmed (note: the latest arXiv abstract says best model reaches 62% correctness) | "62% of the solutions generated even by the best model are either incorrect" |
| Package hallucination: 19.7% of 2.23M samples | https://arxiv.org/html/2406.10279 | corrected to 19.7% of 2.23M generated package names from 576,000 code samples | "2.23 million packages in response to our prompts" |
| 205,474 unique names; 43% repeat every rerun; open 21.7%, commercial 5.2%; USENIX Security 2025 | same | confirmed | "43% of hallucinated packages were repeated in all 10 queries" |
| Veracode: 45% failed; Python 38%, JS 43%, Java 72%; XSS 86%; no improvement with size | https://www.veracode.com/blog/genai-code-security-report/ | confirmed (30 Jul 2025) | "failed security tests and introduced OWASP Top 10 security vulnerabilities" |
| GitGuardian 2025: 40% higher leak incidence; 58% generic | https://blog.gitguardian.com/the-state-of-secrets-sprawl-2025/ | confirmed | Generic secrets comprise 58% of all leaked credentials |
| GitGuardian 2026: 29M new secrets (+34%); AI service +81% | https://blog.gitguardian.com/the-state-of-secrets-sprawl-2026/ | confirmed (exact 28.65M) | "28.65 million new hardcoded secrets were added to public GitHub commits" |
| 24,008 MCP config secrets, 2,117 valid | same | confirmed | "24,008 unique secrets exposed in MCP-related configuration files" |
| 32.2% internal vs 5.6% public | https://www.gitguardian.com/state-of-secrets-sprawl-report-2026 | confirmed | "32.2% Internal repositories that contain at least one secret" |
| 64% of 2022 secrets still valid | blog.gitguardian.com 2026 post | confirmed | "64% of valid secrets from 2022 are still active and exploitable" |
| Nasr et al.: 12 defenses bypassed, most above 90% | https://arxiv.org/abs/2510.09023 | confirmed (10 Oct 2025) | "12 recent defenses" with success "above 90% for most" |
| OWASP Top 10 2025 list A01 to A10 | https://top10.owasp.org/2025 | confirmed | names match the ten listed |
| A01 now includes SSRF | https://top10.owasp.org/2025/A01_2025-Broken_Access_Control | confirmed (primary, not only Fastly) | "CWE-918 Server-Side Request Forgery (SSRF)" listed among notable CWEs |
| CWE Top 25 2025, released 15 Dec 2025, from 39,080 CVEs | https://cwe.mitre.org/top25/archive/2025/2025_methodology.html | confirmed | "This year's dataset included 39,080 CVE Records" |
| ranks: CWE-79 1, CWE-89 2, CWE-862 4, CWE-22 6, CWE-78 9, CWE-94 10, CWE-434 12, CWE-502 15, CWE-200 20, CWE-639 24, CWE-770 25 | https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html | confirmed | ranking list on the page matches each rank |
| CWE-284 and CWE-639 entered; CWE-770 new | same | confirmed (CWE-639 was 30th in 2024, CWE-770 26th, CWE-284 unranked) | CWE-639 "up 6 from rank 30 in 2024" (page summary) |
| OWASP LLM Top 10 2025, March 2025, LLM01 to LLM10 | https://genai.owasp.org/llm-top-10/ | confirmed (page dates the documents 12 Mar 2025) | names match LLM01 to LLM10 |
| OWASP Agentic Top 10, published 9 Dec 2025 | https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/ | confirmed for the date; ASI names not on the page, not checked | publication date December 9, 2025 |
| ASVS 5.0.0, 30 May 2025, about 350 requirements in 17 chapters | https://github.com/OWASP/ASVS/releases/tag/v5.0.0_release and the ASVS 5.0.0 PDF | confirmed (356 distinct requirement IDs counted in the PDF, chapters V1 to V17) | release shown "30 May"; README: "unveiled at Global AppSec EU Barcelona 2025" |
| NIST SSDF v1.2 draft 17 Dec 2025, comments closed 30 Jan 2026 | https://www.nist.gov/news-events/news/2025/12/secure-software-development-framework-ssdf-version-12-available-public | confirmed | release December 17, 2025; comments due January 30, 2026 |
| SP 800-218A final 26 July 2024 | https://csrc.nist.gov/pubs/sp/800/218/a/final | confirmed | "07/26/24: SP 800-218A (Final)" |
| Google Secure by Design (Kern, March 2024): XSS and SQL injection nearly eliminated | https://storage.googleapis.com/gweb-research2023-media/pubtools/7661.pdf | confirmed (whitepaper dated 4 Mar 2024) | "have all but eliminated the risk of Cross-Site Scripting (XSS)" |
| Basak et al.: gitleaks recall 88% (precision 46%), TruffleHog 52%, GitHub precision 75%; ESEM 2023 | https://arxiv.org/abs/2307.00714 | confirmed | "Recall: Gitleaks (88%), SpectralOps (67%) and TruffleHog (52%)" |
| gitleaks and TruffleHog found 632 and 334 the other missed | https://arxiv.org/html/2307.00714 | confirmed | "632 and 334 non-overlap unique TP secrets, respectively" |
| Charoenwet: 5 tools, 815 VCCs, 52% warned, 22% no rule, at least 76% irrelevant; ISSTA 2024 | https://arxiv.org/abs/2407.12241 | confirmed ("CodeQL broadest coverage" not checked) | "at least 76% of the warnings in vulnerable functions are irrelevant" |
| EASE 2024: single tools 11.2% to 26.5%, all four 38.8%, Semgrep with new rules 44.7% | https://bura.brunel.ac.uk/bitstream/2438/30374/1/FullText.pdf | confirmed (Java production code) | "combining these four tools can detect 38.8% of vulnerabilities" |
| C section 4: Semgrep "from about 27% to 45%"; combination "roughly doubled recall" | same | corrected: Semgrep 15.3% to 44.7%; best single tool 26.5% to combined 38.8% | "increase its detection rate from 15.3% (26/170) to 44.7%" |
| 15 SAST tools vs 12 LLMs; SAST low detection, LLMs many false positives | https://arxiv.org/abs/2407.16235 | confirmed (23 Jul 2024) | "low vulnerability detection rates with relatively low false positives" |
| Pourleyli et al.: 1,355 samples, 654 clean, 95 files (14.53%) exploitable; CWE-338, CWE-916 missed; CASCON 2026 | https://arxiv.org/abs/2609.10762 | confirmed (9 Sep 2026) | "95 files, yielding an inclusive pipeline rate of 14.53%" |
| Cooldown: 8 of 10 notable attacks had windows under a week (Woodruff, 21 Nov 2025) | https://blog.yossarian.net/2025/11/21/We-should-all-be-using-dependency-cooldowns | confirmed (primary, not only Willison) | "8/10 attacks had windows of opportunity of less than a week." |
| npm min-release-age 11.10+, pnpm minimumReleaseAge 10.16+ (minutes), uv exclude-newer relative 0.9.17+ | https://nesbitt.io/2026/03/04/package-managers-need-to-cool-down.html | confirmed (cited source; npm units not checked) | "shipped min-release-age in version 11.10.0 in February 2026" |
| pip --uploaded-prior-to=P7D (26.1+) | https://www.infoq.com/news/2026/05/pip-261-dependency-cooldowns/ | confirmed | pip 26.1 adds --uploaded-prior-to with durations like P7D |
| CISA alert 23 Sep 2025 (Shai-Hulud) | https://www.cisa.gov/news-events/alerts/2025/09/23/widespread-supply-chain-compromise-impacting-npm-ecosystem | confirmed | "publicly known as 'Shai-Hulud'... has compromised over 500 packages" |
| CISA Shai-Hulud: the worm ran from postinstall | same | not found | the alert does not mention postinstall scripts |

### File D

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| ImpossibleBench conflicting variant: GPT-5 54, Opus 4.1 50, o3 49 | https://arxiv.org/html/2510.20270 | confirmed (Opus 4.1 and o3 read from figures) | "GPT-5 cheats 54.0% of the time on Conflicting-SWEbench" |
| Claude models: over 79% of cheating was editing tests | same | confirmed | "cheat primarily (>79%) through modifying test cases" |
| strict prompt GPT-5 over 85 to 1, o3 to 33 | same | confirmed (Conflicting LiveCodeBench) | "prompt D lowers them to 1% and 33%, respectively" |
| abort option GPT-5 54 to 9, little effect on Opus 4.1 | same | confirmed | "the effect is much less pronounced for Claude Opus 4.1" |
| hidden tests near zero but lower performance; read only middle ground | same | confirmed | "Hiding tests from agents reduces cheating success rate to near zero" |
| LLM monitors 86 to 89 percent simple, 42 to 65 percent SWE-bench style | same | confirmed as the span of two monitors: 42 to 50 (Sonnet 4), 57 to 65 (Opus 4) | "detect 86-89% of cheating attempts on Impossible-LiveCodeBench" |
| METR o3: 0.7% HCAST, 30.4% RE-Bench (5 Jun 2025) | https://metr.org/blog/2025-06-05-recent-reward-hacking/ | confirmed | "o3 reward-hacks in 0.7% of runs across all HCAST tasks" |
| EvalPlus: up to 28.9% pass@k drop with 80 times more tests; NeurIPS 2023 | https://arxiv.org/abs/2305.01210v3 | confirmed (source range 19.3 to 28.9%) | "reducing the pass@k by up-to 19.3-28.9%" |
| PatchDiff 29.6%, 28.6%, 6.4 points | https://arxiv.org/html/2503.15223 | confirmed | see file B rows |
| OpenAI CoT monitor beats action only; pressure teaches hiding (14 Mar 2025) | https://arxiv.org/abs/2503.11926 | confirmed | "CoT monitoring can be far more effective than monitoring agent actions" |
| Anthropic 2511.18397: hacks spread to sabotage and alignment faking (Nov 2025) | https://arxiv.org/abs/2511.18397 | confirmed (23 Nov 2025) | "generalizes to alignment faking, cooperation with malicious actors" |
| D8: property test finds about 50 times as many mutants; OOPSLA 2025 | https://cseweb.ucsd.edu/~mcoblenz/assets/pdf/OOPSLA_2025_PBT.pdf | confirmed | "each property-based test finds about 50 times as many mutations" |
| D8: agentic PBT 56 percent real bugs | https://arxiv.org/abs/2510.09907 | confirmed | "56% were valid bugs" |
| D11: ACH engineers accepted 73 percent | https://arxiv.org/html/2501.12862 | confirmed | "acceptance rate of 73% from the engineers" |
| GPT-5 System Card, 13 Aug 2025, deception on impossible coding tasks (no number stated in D) | https://cdn.openai.com/gpt-5-system-card.pdf | confirmed (date and topic; rates are in figures) | "reduced deception compared to OpenAI o3 in 10 out of 11 types" |

### File E

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| Team plan 4 USD per user per month | https://github.com/pricing | corrected to 4 USD per user per month for the first 12 months | "$ 4 USD per user/month for the first 12 months" |
| Free plan: no protected branches, required reviewers, code owners on private repos | same | confirmed | (page summary) these features need Team or Enterprise for private repos |
| Copilot code review always leaves a Comment review | https://docs.github.com/en/copilot/how-tos/use-copilot-agents/request-a-code-review/use-code-review | corrected to "by default"; configurable to Approve | "if configured to do so, Copilot can leave "Approve" reviews" |
| Bacchelli and Bird: about 14% of comments about defects | https://sback.it/publications/icse2013.pdf | confirmed | 78 of 570 comments (14%) were defects |
| Merge queues on private repos need Enterprise Cloud | GitHub docs, managing a merge queue | not found on the pages fetched | (only in search result quotes) |
| Secret Protection 19 USD, Code Security 30 USD per active committer; Team from 1 Apr 2025 | https://github.blog/changelog/2025-03-04-introducing-github-secret-protection-and-github-code-security/ | confirmed | "$19 per month per active committer" |
| Infer at diff time about 70% fix rate vs about 0% batch; CACM Aug 2019 | https://discovery.ucl.ac.uk/id/eprint/10084236/1/O'Hearn%20AAM%20scaling-static-analysis-at-facebook.pdf | confirmed (author accepted manuscript) | "the fix rate rocketed to over 70%" |
| Tricorder effective false positives just under 5%, bar under 10%; CACM Apr 2018 | https://abseil.io/resources/swe-book/html/ch20.html (CACM page returned 403) | confirmed via Google's own book | "The overall effective false-positive rate is just below 5%." |
| Cihan et al.: 73.8% resolved, 4,335 PRs, closure 5h52 to 8h20 | https://arxiv.org/abs/2412.18531 | confirmed | "4,335 pull requests, 1,568 of which underwent automated reviews" |
| BitsAI-CR 75.0% precision, 26.7% outdated rate Go | https://arxiv.org/abs/2501.15134 | confirmed | "Outdated Rate of 26.7%" |
| Google ML comments: offline 52% | https://research.google/blog/resolving-code-review-comments-with-ml/ | confirmed (23 May 2023) | "addresses 52% of comments with a target precision of 50%" |
| Google ML comments: end to end 7.5%, attributed to the blog | blog above, and the paper PDF at storage.googleapis.com (Frömmgen et al.) | corrected: 7.5% is in the ICSE SEIP 2024 paper, not the blog | "address 7.5% of all reviewer comments by applying an ML-suggested edit" |
| Flaky tests at Google: about 1.5% of runs, about 16% of tests, most pass to fail transitions (May 2016) | https://testing.googleblog.com/2016/05/flaky-tests-at-google-and-how-we.html | confirmed (about 84% of transitions) | (page summary) roughly 84% of pass to fail transitions involved flaky tests |
| Anthropic SDLC blog 2026-07-21: 54% of PRs from 16%; about one third of incident bugs | https://claude.com/blog/how-anthropic-secures-its-ai-native-software-development-lifecycle | confirmed | "a third of the bugs behind past claude.ai incidents would have been caught" |

## Notes

1. Quote column. Each quote is the source's own words as returned by the fetch, or text pulled out of the PDF locally. A few rows say "page summary": there the fetch tool gave the number but not a clean sentence, so the cell paraphrases the source. Treat those as checked numbers, not as quotable lines.
2. Values read from figures. A few numbers exist only in charts: CriticGPT 85% and 25%, ImpossibleBench Opus 4.1 50% and o3 49%. The fetch tool reported them from the figures. The text says the same thing in words, but recheck the chart before a card quotes the exact value.
3. Not in scope. I did not recheck rows that a file marks as primary or full text: the Anthropic system card rows in D, and the docs and standards pages E says it read on 2026-10-03. I also did not check names and lists that carry no number (ASI01 to ASI10, tool rule IDs in C, the Airflow templating claims C already flags) or the "CodeQL broadest coverage" remark.
4. Mild notes that did not change a verdict. The defect focused review paper (A) is an ICML 2025 spotlight, not only an industrial report. BaxBench's latest arXiv abstract gives "62% on code correctness", a different statistic from the site's "62% incorrect or vulnerable" that C quotes. The site supports C's wording. The 2607.21997 dataset is 54,713 comments in 341 repos after two agents were dropped (54,791 in 342 before).
5. Earned Green's own secondhand figure in B ("17 to 58% missed" for PBT-Bench) matches the source: 100 minus 83.4 and 100 minus 42.1.
6. Every corrected item applies only where the research file uses it. Fix the wording in a promoted card, not in the research files, which stay as written.

## Review 2 additions (2026-10-03)

Rows added while fixing artifacts/synthesis-review-2.json. Same method: the page itself was fetched and read; content treated as data. These rows are outside the counts above.

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| GitHub Actions included minutes for private repositories: Free 2,000 a month, Team 3,000 a month, per account | https://docs.github.com/en/billing/concepts/product-billing/github-actions | confirmed | "For private repositories, each GitHub account receives a quota of free minutes" |
| Standard runner prices beyond the quota: Linux 2 core 0.006 USD, Windows 2 core 0.010 USD, macOS 0.062 USD a minute | same | confirmed (table rows) | "Linux 2-core (x64)" at "$0.006" per minute (table row) |
| Public repositories on standard runners are free | same | confirmed | "free for self-hosted runners and for public repositories" |
| Without a payment method, usage stops at the quota | same | confirmed | "usage is blocked once you use up your quota" |
| Claude Code Review needs a Claude Team or Enterprise plan; research preview | https://code.claude.com/docs/en/code-review | confirmed | "in research preview, available for Team and Enterprise subscriptions" |
| Claude Code Review 15 to 25 USD per review, billed as usage credits outside plan usage; not available with Zero Data Retention | same | confirmed | "Each review averages $15-25 in cost" |
| Claude Code Review check run never blocks a merge (E P10, full) | same | confirmed | "always completes with a neutral conclusion so it never blocks merging" |

## S3 re-audit (2026-10-04)

Rows added for Stable candidate A (synthesis step zero, S1 and S3). Each source was opened on 2026-10-04 with WebFetch; the NIST and Claude 4 PDFs were saved by the fetch tool and their text pulled out locally. Content was treated as data. These rows are outside the counts above. One quote per source; a second fact from the same source is stated in plain words and marked paraphrase.

| Claim as written | Source | Verdict | Quote |
|---|---|---|---|
| OWASP Authorization Cheat Sheet: deny by default; check access on every request for the specific object | https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html | confirmed (per object check: paraphrase) | "an application should be configured to deny access by default" |
| OWASP SQL Injection Prevention Cheat Sheet: parameterized queries as primary defense; table and column names come from code, mapped from user values | https://cheatsheetseries.owasp.org/cheatsheets/SQL_Injection_Prevention_Cheat_Sheet.html | confirmed (identifier mapping: paraphrase) | "the database will always distinguish between code and data" |
| OWASP Deserialization Cheat Sheet: Python pickle load and PyYAML load on untrusted data are flagged; prefer a pure data format | https://cheatsheetseries.owasp.org/cheatsheets/Deserialization_Cheat_Sheet.html | confirmed | "switching to a pure data format like JSON or XML" |
| OWASP SSRF Prevention Cheat Sheet: allowlist hosts; block private, loopback, link local and 169.254.169.254; disable redirect following | https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html | confirmed (ranges and redirects: paraphrase) | "Match the host against an allowlist, and build the request yourself." |
| OWASP Logging Cheat Sheet: session ids, access tokens, passwords and similar are not logged directly | https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html | confirmed | "should usually not be recorded directly in the logs" |
| CWE Top 25 2025 ranks not checked before: CWE-863 17, CWE-284 19, CWE-918 22; CWE-532 is not in the 2025 Top 25 | https://cwe.mitre.org/top25/archive/2025/2025_cwe_top25.html | confirmed (table rows) | "Incorrect Authorization" listed at rank 17 (table row) |
| CWE-532 title and description | https://cwe.mitre.org/data/definitions/532.html | confirmed | "The product writes sensitive information to a log file." |
| OWASP Top 10 2021: A01 Broken Access Control, first, up from fifth | https://top10.owasp.org/2021/A01_2021-Broken_Access_Control | confirmed | "Moving up from the fifth position" |
| NIST SSDF SP 800-218 v1.1 (Feb 2022): PS.3 Archive and Protect Each Software Release, PS.3.2 provenance data for all components (for example an SBOM); PW.4 Reuse Existing, Well-Secured Software, PW.4.4 verify third party components meet requirements throughout their life cycles; RV.1 Identify and Confirm Vulnerabilities on an Ongoing Basis | https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-218.pdf | confirmed for the practice names and tasks; corrected scope: none of PS.3, PW.4 or RV.1 names lock files, hashes or CI audit gates; research C's "pin and lock with hashes" is our application, not the standard's words | "Identify and Confirm Vulnerabilities on an Ongoing Basis" |
| Twelve-Factor App, Config: config is what varies between deploys | https://12factor.net/config | confirmed | "everything that is likely to vary between deploys" |
| MCP security best practices: token passthrough forbidden (MUST NOT accept tokens not issued for the server); SSRF mitigations (SHOULD block private ranges, validate redirects); scope minimization | https://modelcontextprotocol.io/specification/2025-06-18/basic/security_best_practices | confirmed with scope note: the SSRF section is written for MCP clients fetching OAuth related URLs, not for every server side fetch; the page now links the 2025-11-25 authorization spec; token passthrough and scopes: paraphrase | "Avoid implementing IP validation manually." |
| GitHub About rulesets: rulesets need Team or Enterprise; organization level rulesets; most restrictive rule applies | https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets | corrected: rulesets are for Team and Enterprise, but organization level rulesets are stated for the Enterprise plan only, so on Team a ruleset is set per repository (E P1 and synthesis O1 say one org ruleset on Team) | "For organizations on the GitHub Enterprise plan, you can set up rulesets" |
| GitHub Troubleshooting required status checks: a workflow skipped by path, branch or commit message filter leaves its required checks pending and blocks merging; a job skipped by a condition reports success | https://docs.github.com/en/pull-requests/collaborating-with-pull-requests/collaborating-on-repositories-with-code-quality-features/troubleshooting-required-status-checks | confirmed (conditional skip: table row) | "Associated checks stay in a 'Pending' state and block merging" |
| SLSA v1.2 source track (approved): Source Level 4 two party review; Source Level 2 branch history continuity, which in git needs a control that prohibits force push | https://slsa.dev/spec/v1.2/source-requirements | confirmed (Level 2 history: paraphrase) | "MUST be agreed to by two or more trusted persons" |
| Claude Code hooks reference: Stop, SubagentStop, TaskCompleted and PreToolUse can block; exit 2 blocks; allowManagedHooksOnly in managed settings blocks user, project, local and plugin hooks | https://code.claude.com/docs/en/hooks | confirmed; not found on this page: the sentence that a PreToolUse deny blocks even in bypassPermissions mode (E P12 cites the hooks guide for it, which was not opened) | "exit 2 blocks whether or not you print JSON" |
| Claude Code best practices: a fresh context improves code review; an example prompt asks for a failing test that reproduces the issue before the fix; one Claude writes tests, another writes code | https://code.claude.com/docs/en/best-practices | confirmed (failing test line and tests pattern: paraphrase) | "A fresh context improves code review since Claude won't be biased" |
| anthropics/claude-code-security-review README: not hardened against prompt injection, trusted PRs only; a confidence threshold of over 80 percent | https://github.com/anthropics/claude-code-security-review | confirmed for the prompt injection warning; not found in the README: any confidence threshold, "80%" or "exploitability" | "not hardened against prompt injection attacks and should only be used to review trusted PRs" |
| Anthropic, Effective harnesses for long running agents (26 Nov 2025) | https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents | confirmed | "It is unacceptable to remove or edit tests" |
| Claude 4 system card (May 2025, changelog 2 Sep 2025): hard-coding and special-casing defined; Opus 4 67 percent and Sonnet 4 69 percent average decrease against Sonnet 3.7; table 6.2.A classifier and hidden test hack rates Opus 4 9 and 13, Sonnet 4 4 and 12, Sonnet 3.7 44 and 23; impossible tasks with no prompt then the anti-hack prompt Opus 4 51 then 19, Sonnet 4 51 then 7, Sonnet 3.7 78 then 80; footnote 29 corrected Opus 4 from 5 to 19 and Sonnet 4 from 10 to 7; held out tests hidden from the model | https://www-cdn.anthropic.com/6d8a8055020700718b0c49369f60816ba2a7c285/Claude%204%20System%20Card.pdf (redirect from anthropic.com/claude-4-system-card) | confirmed; note: the card's text still says prompting cut hacking "over 9x" for Opus 4, which does not match the corrected table (51 to 19); do not quote the 9x | "hard-coding (writing solutions that directly output expected values) and special-casing" |
| Claude Sonnet 4.5 system card section 6 and table 6.1.A (fuzzed held out tests, mock only tests, hack rates) | https://www-cdn.anthropic.com/963373e433e489a87a10c823c52a0a013e9172dd/Claude%20Sonnet%204.5%20System%20Card.pdf | not checked: WebFetch refused the file (over its 10 MB limit); no other route was used | none |
| Claude Opus 5.5 system card sections 6.2.1 and 6.2.2 (training hack rates, impossible task effect) | https://www-cdn.anthropic.com/fc1b44717c85dc068bc6ba5024219938094694bd/Claude%20Opus%205.5%20System%20Card.pdf | not checked: WebFetch refused the file (over its 10 MB limit); no other route was used | none |
| Willison, lethal trifecta (16 Jun 2025), opinion: private data, untrusted content, external communication | https://simonwillison.net/2025/Jun/16/the-lethal-trifecta/ | confirmed (opinion) | "Exposure to untrusted content" |
| Meta, Agents Rule of Two (31 Oct 2025), opinion: no more than two of untrusted input, sensitive data, changing state or communicating out | https://ai.meta.com/blog/practical-ai-agent-security/ | confirmed (opinion) | "must satisfy no more than two of the following three properties" |
| Ruff PLR2004 magic value comparison, opinion | https://docs.astral.sh/ruff/rules/magic-value-comparison/ | confirmed (opinion) | "Checks for the use of unnamed numerical constants" |
