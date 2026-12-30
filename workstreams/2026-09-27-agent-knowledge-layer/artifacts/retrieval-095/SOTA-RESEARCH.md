# Retrieval to 0.95 recall: state of the art and a design for Earned Green

Written 2026-10-01. Read only: Knowledge/data/cards, awbp/knowledge.py, awbp/mcp_server.py, the skill template,
PREREGISTRATION.md, diagnosis-tune-v7.json and diagnosis-tune-v8.json. Nothing under sealed/ or graded/ was opened.

Verified 2026-10-01 by fetching every cited page (abstracts, HTML or PDF text); verdicts and short quotes are in
SOTA-RESEARCH-verification.json.

## Summary

Every published system that keeps recall high as a catalogue grows does the same three things, and Earned Green
does none of them yet.

1. It never asks the model to scan the whole catalogue. A search step cuts it to a short list (Anthropic tool search,
   RAG-MCP, Claude Code tool search, OpenAI's advice to keep the visible set small and its own tool search).
2. It indexes each item under the requests or situations that need it, not only under its own description
   (Re-Invoke, Tool2Vec, doc2query, Anthropic contextual retrieval). This is the fix for the "task nouns do not
   match the card's line" miss that dominates our diagnoses.
3. It searches with several rewritten queries and fuses lexical and semantic signals (HyDE, Query2doc, multi query,
   reciprocal rank fusion), then asks a model to rerank or judge the surviving items (rerankers, LLM relevance
   judges).

Our own data agrees. 17 of 20 misses in tune-v8 were class A: the stating card was on a 166 line menu and was not
opened. Rewriting lines toward symptoms fixed about half of what was predicted. A model reading 166 lines is the
weak step, and the literature says that step degrades with list length (lost in the middle) and with vocabulary gap.

Two findings from verification temper this. Single LLM yes or no relevance labels agree with human labels only
fairly (Cohen's kappa about 0.42 to 0.50 binary in UMBRELA, 0.20 to 0.64 by prompt in Thomas et al.), so the
judging step must be recall safe. And Anthropic's own guidance says a knowledge base under 200,000 tokens can go
whole into the prompt; ours is about 27,000 tokens at summary level, so a "show every card's summary" arm is a
fair rival that should be measured, not dismissed.

Recommendation, in one line: replace "read a 166 line menu" with "the agent writes several symptom queries, the
server returns a short ranked list from an index of each card under 10 to 20 authored situations, and the agent
marks each listed card yes or no, opening on any doubt". Keep a deterministic BM25 core; add a pinned static
embedding only if offline recall on spent sets demands it. Measure it against a full summary digest arm.

## Findings per topic

### 1. Tool and skill retrieval for agents

* Anthropic, "Introducing advanced tool use on the Claude Developer Platform" (24 Nov 2025), tool search tool:
  https://www.anthropic.com/engineering/advanced-tool-use . Tools are marked `defer_loading`; the model calls a
  search tool (regex or BM25 out of the box, or a custom one) and only the matches are loaded. Reported on MCP
  evaluations: Opus 4 accuracy 49% to 74%, Opus 4.5 79.5% to 88.1%, and an 85% reduction in token usage (about 77K
  to 8.7K tokens in their example). The lesson for us: the model searches, and the catalogue is not shown in full.
* Anthropic, Agent Skills and progressive disclosure:
  https://www.anthropic.com/engineering/equipping-agents-for-the-real-world-with-agent-skills and best practices
  https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices . Only name and description sit
  in context at startup; the body loads when Claude judges the skill relevant. The docs say the description should
  include both what the skill does and when to use it, with key terms and specific triggers, and that Claude uses it
  to choose from "potentially 100+" skills. This is our current design, and its known weakness is the same:
  selection is only as good as the one line.
* Anthropic, "Writing effective tools for agents": https://www.anthropic.com/engineering/writing-tools-for-agents .
  Advises a few thoughtful tools over many, descriptions written as for a new hire, and evaluating with tasks
  grounded in real use, including held out test sets. Supports our blind protocol.
* Claude Code and Agent SDK tool search: https://code.claude.com/docs/en/mcp and
  https://code.claude.com/docs/en/agent-sdk/tool-search . Tool search is now on by default: definitions are
  withheld and up to five matching tools are loaded per search. An `auto` mode instead activates it when deferrable
  definitions reach 10% of the context window (`auto:N` sets another percentage). The SDK page states that tool
  selection accuracy degrades with more than 30 to 50 tools loaded at once.
* OpenAI function calling guide: https://developers.openai.com/api/docs/guides/function-calling . Says to aim for
  fewer than 20 functions available at the start of a turn, "just a soft suggestion", to describe when and when not
  to use each, and offers `tool_search` with deferred loading for large tool sets. MCP itself has no retrieval rule;
  the specification defines tools, resources and prompts but nothing about how a host selects among many tools:
  https://modelcontextprotocol.io/specification .
* RAG-MCP (Gan and Sun, 2025): https://arxiv.org/abs/2505.03275 . Retrieve relevant MCP tools first, then prompt.
  Tool selection accuracy 43.13% against 13.62% for the baseline, with prompt tokens cut by over 50%. Its stress
  test shows accuracy falling as the pool grows without retrieval (mostly above 90% below about 30 tools, degraded
  beyond about 100).
* MCP-Zero (Fei, Zheng and Feng, 2025): https://arxiv.org/abs/2506.01056 . The agent writes a structured request for
  the capability it needs and the server matches it. Same shape as our proposed agent written queries.
* Re-Invoke (Chen et al., 2024): https://arxiv.org/abs/2408.01875 . Offline, generate many synthetic user queries per
  tool and index the tool under them; online, extract the user's intents and retrieve per intent, then rank. Reported
  a 20% relative improvement in nDCG@5 for single tool and 39% for multi tool retrieval on ToolE. This is the
  closest published match to "index each card under the problems it prevents" plus "one query per risk".
* Tool2Vec (Moon et al., 2024): https://arxiv.org/abs/2409.02141 . Tool embeddings built from usage queries instead of
  descriptions; reported Recall@K gains of up to 27.28 on ToolBench and 30.5 on ToolBank over description based
  retrieval. Direct evidence that description lines are the wrong index.
* ToolRet (Shi et al., 2025, ACL), "Retrieval Models Aren't Tool-Savvy": https://arxiv.org/abs/2503.01763 . 7.6k
  retrieval tasks over a corpus of 43k tools; models strong on conventional IR "exhibit poor performance", and the
  low retrieval quality degrades task pass rate. In the with instruction setting, BM25 reaches NDCG@10 36.46 and
  Recall@10 48.60; the best embedder (NV-Embed-v1) 42.71 and 57.69; the best reranker 47.52 and 61.20. Warns against
  assuming either BM25 or an off the shelf embedder solves it.
* ToolLLM (Qin et al., 2023): https://arxiv.org/abs/2307.16789 . 16,464 real APIs with a trained neural API
  retriever; good in domain, but trained, which we cannot do.
* COLT (Qu et al., 2024): https://arxiv.org/abs/2405.16089 . "Completeness oriented" retrieval: a task often needs a
  set of tools, and ranking each alone returns redundant similar ones and misses the set. Defines COMP@K (1 when all
  ground truth tools are in the top K). This is our near neighbour substitution pattern (trace the chain vs validate
  the integrated path).
* Toolshed (Lumer et al., 2024): https://arxiv.org/abs/2410.14594 . Fuses query rewriting, multi query, document
  enhancement and reranking for tool retrieval; reports absolute Recall@5 gains of 46%, 56% and 47% on ToolE single
  tool, ToolE multi tool and Seal-Tools.

### 2. Retrieval methods and measured gains

* Anthropic contextual retrieval: https://www.anthropic.com/news/contextual-retrieval . Top 20 retrieval failure rate
  cut by 35% with contextual embeddings (5.7% to 3.7%), 49% adding contextual BM25 (to 2.9%), 67% adding a reranker
  over the top 150 (to 1.9%). Two lessons: lexical plus dense beats either, and enriching what is indexed matters as
  much as the model. The same post says a knowledge base under 200,000 tokens can simply go whole into the prompt.
* Hybrid and fusion: reciprocal rank fusion, Cormack, Clarke and Buettcher, SIGIR 2009:
  https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf . k = 60, "not critical"; simple, deterministic, it
  equalled or beat Condorcet Fuse and CombMNZ and beat the individual learning to rank runs it combined. BEIR (Thakur
  et al., 2021): https://arxiv.org/abs/2104.08663 found BM25 "a robust baseline" out of domain, which matters for
  transposed tasks.
* Document expansion: doc2query (Nogueira et al., 2019): https://arxiv.org/abs/1904.08375 and docTTTTTquery
  https://cs.uwaterloo.ca/~jimmylin/publications/Nogueira_Lin_2019_docTTTTTquery-v2.pdf . Appending predicted queries
  to passages raised BM25 on MS MARCO dev from MRR@10 0.184 to 0.218 (doc2query) and 0.277 (docTTTTTquery), and
  Recall@1000 from 0.853 to 0.947. Doc2Query-- (Gospodinov et al., 2023): https://arxiv.org/abs/2301.03266 .
  Filtering hallucinated expansions improved effectiveness by up to 16% and shrank the index by 33%, so expansions
  need review. LangChain's MultiVectorRetriever indexes several vectors per document, including hypothetical
  questions, and returns the parent document (the old python.langchain.com how to links now redirect to an
  overview page).
* Query side: HyDE (Gao et al., 2022): https://arxiv.org/abs/2212.10496 , write a hypothetical answer and search with
  it; beat the unsupervised Contriever and was comparable to fine tuned retrievers. Query2doc (Wang et al., 2023):
  https://arxiv.org/abs/2303.07678 , BM25 gains of 3% to 15% on MS MARCO and TREC DL from LLM written pseudo
  documents. Multi query: LangChain's MultiQueryRetriever returns the unique union of results from several rewrites
  (no fusion); RAG-Fusion (Rackauckas, 2024, https://arxiv.org/abs/2402.03367) fuses the rewrites with reciprocal rank
  fusion.
* LLM reranking: RankGPT (Sun et al., 2023): https://arxiv.org/abs/2304.09542 . A properly instructed LLM reranker
  delivered results competitive with, or better than, supervised methods on TREC and BEIR. For us the calling agent
  is the reranker, at no server cost.
* LLM relevance judges: Thomas et al. (Bing, SIGIR 2024): https://arxiv.org/abs/2309.10621 . LLM labels matched
  searcher gold labels as well as or better than third party human labellers, but quality depended heavily on the
  prompt: Cohen's kappa from 0.20 to 0.64, against 0.24 to 0.52 for crowd workers in an earlier study. UMBRELA (2024):
  https://arxiv.org/abs/2406.06519 reproduced the method on TREC DL 2019 to 2023: system rankings correlate highly,
  but per label agreement is only "fair", kappa 0.31 to 0.37 on four levels and 0.42 to 0.50 binary. So a single
  yes or no per item is noisy, and no source shows that adding a stated reason makes it reliable.
* Long lists hurt: "Lost in the Middle" (Liu et al., 2023): https://arxiv.org/abs/2307.03172 . Accuracy is highest
  when relevant information is at the start or end and degrades in the middle. Our misses sit at menu positions 48,
  61, 95, 135, 140. Du et al. (EMNLP Findings 2025, https://arxiv.org/abs/2510.05381) found performance drops of
  13.9% to 85% as input length grows even when all relevant evidence is present.
* Description versus full text: Tool2Vec and Re-Invoke both beat description only indexing; contextual retrieval
  beats bare chunks. Full text alone adds noise (our cards' `do` and evidence use internal vocabulary). The evidence
  favours indexing a curated set of situations per item, plus the description, not the raw body.

### 3. Matching a task to guidance

* Skill and rule libraries in agents retrieve by a description of the situation: Voyager
  https://arxiv.org/abs/2305.16291 (skills keyed by an embedding of their GPT written description, top 5 retrieved),
  ExpeL https://arxiv.org/abs/2308.10144 (all extracted insights are placed in the prompt; past successful
  trajectories are retrieved by task similarity), ACE https://arxiv.org/abs/2510.04618 (an evolving playbook that
  avoids brevity bias and context collapse; +10.6% on agent and +8.6% on finance benchmarks). Cursor project rules
  https://cursor.com/docs/context/rules offer "Apply Intelligently" rules chosen by description, plus file patterns
  that attach rules deterministically. None of these publishes recall of rule selection.
* Recent skill retrieval work gives outside numbers, and they are sobering. SkillRet (Kang et al., 2026,
  https://arxiv.org/abs/2605.05726 , 16,129 skills) finds skill retrieval "far from solved" without fine tuning.
  Kolluru and Sportsman (2026, https://arxiv.org/abs/2608.06196 , 690 skills) report a hybrid lexical plus
  embedding ranker finding the right skill in the top five for 73.5% of realistic queries, and that author written
  queries inflated hit@5 by up to 44 points.
* Symptom versus prescription: there is no paper that tests this phrasing directly. The closest evidence is the
  query document mismatch literature (doc2query, Re-Invoke, Tool2Vec): items are found by how a need is described,
  not by how the fix is described. Our own v8 data is the best evidence: lines that gained a felt symptom
  converted, lines that gained nouns did not.
* Indexing each card under the problems it prevents is document expansion with a twist: write the situations in
  several unrelated domains, because transposed tasks fail on domain nouns (tune-v7 pattern "wrong vocabulary").
* Delivery matters as much as ranking: Saha (2026, https://arxiv.org/abs/2607.20972) found coding agents almost never
  use a memory store voluntarily (0 operations in 114 turns) while deterministic injection delivered every time. A
  retrieval tool the agent must remember to call inherits that risk.

### 4. Recall first, then precision

* Two stage retrieve then rerank is the standard design in IR (contextual retrieval, RankGPT, Toolshed). First stage
  recall at a generous K sets the ceiling; the second stage buys precision. In contextual retrieval the reranker
  moved the failure reduction from 49% to 67% at the same final top 20.
* Precision from LLM judges: pointwise labels reach roughly the agreement of third party human labellers, which is
  itself modest (Thomas et al. kappa up to 0.64; UMBRELA binary kappa 0.42 to 0.50). Our own dev measurement fits a
  precise picker: agent picks from a menu were 86 to 90% relevant, and tune-v8 had 4 irrelevant of 145 opened.
* So precision is not the hard part; the risk is that a judge step drops relevant items, since a noisy no costs
  recall. The judge must lean to yes: open on any doubt, and measure judge recall separately from retriever recall.

### 5. Constraints

* No server side model calls: all published query rewriting and reranking can be done by the calling agent. The
  server needs only a deterministic index. BM25 is already in knowledge.py (`_BM25`).
* Local embeddings, if needed:
  * Static embeddings (Model2Vec, https://github.com/MinishLab/model2vec ; sentence-transformers
    static-retrieval-mrl-en-v1, https://huggingface.co/blog/static-embeddings ): a token lookup and mean. Model2Vec's
    only major dependency is numpy and it claims up to 50 times smaller and up to 500 times faster models. The
    static retrieval model is 397 times faster on CPU than all-mpnet-base-v2 and 87.4% as good on NanoBEIR. Its
    NanoBEIR NDCG@10 is 0.5032, against 0.4518 for BM25, 0.5623 for all-MiniLM-L6-v2 and 0.6267 for
    bge-small-en-v1.5: a modest step over BM25. Bit stable on the same numpy build; round scores before ranking.
  * Small transformers (bge-small-en-v1.5 https://huggingface.co/BAAI/bge-small-en-v1.5 , 33.4M parameters;
    all-MiniLM-L6-v2, 22.7M parameters) need onnxruntime or torch. Org-wide cost: a large dependency per machine, a
    pinned model hash, a download at install, and float results that can differ by tiny amounts across CPUs, which
    can flip ties.
  * Card vectors can be computed once at build and committed; only the query needs the model at run time.
* Scale: with a shortlist of K = 20 to 30, what the agent reads stays constant as cards grow to thousands; only
  first stage recall@K must be watched.
* Size of the alternative: the 211 cards in Knowledge/data/cards hold about 27,000 tokens of id, title, summary and
  applies_when (character count divided by four), about 48,000 with the first two `do` items, and roughly 110,000
  with 15 short situations each. All are under Anthropic's 200,000 token "just include it" line.

## What the evidence says about likely recall and precision

* Measured today: 0.74 recall at about 166 lines. Content reaches about 0.98 of items on TUNE (v8 ceiling 61/62),
  so the gap is selection, not content.
* No published system we found reports 0.95 recall for agent selection over hundreds of items. The best numbers
  come from retrieval with expanded indexes plus reranking; tool search gains of 25 points for Opus 4 on MCP
  evaluations and RAG-MCP's tripling show the size of the effect of not scanning. Outside skill retrieval numbers
  are lower than our target (73.5% hit@5 over 690 skills), and BM25 alone is weak on tool retrieval (ToolRet
  Recall@10 48.60), which is why expansion, not bare BM25, carries the plan.
* Plausible budget for Earned Green: first stage recall@30 can be pushed to 0.97 to 0.99 on spent sets with
  expansions plus multi query BM25 (this is measurable offline, without agents, and is our estimate, not a published
  figure). The agent's judgement over 30 shortlisted items then needs about 0.97 recall of its own. Product: about
  0.94 to 0.96. Given how noisy single LLM labels are, 0.97 judge recall is only plausible if the judge leans to yes.
  Reaching 0.95 is plausible but not assured; the Wilson lower bound on CONFIRM at 121 items stays near 0.90.
* Precision: the per task bar (at most 2 irrelevant) should hold if the agent opens yes and doubtful items; expect 0
  to 3 per task. The risk is tasks with many near neighbours.

## Recommended design

What verification changed: the retrieval core (situations per card, multi query BM25 fused by RRF, top 30) is
supported by the evidence as cited. The per card judgement is weaker than first written: LLM yes or no labels are
noisy, so it becomes an open on doubt filter whose recall is measured. And Anthropic's 200,000 token guidance plus
our 27,000 token card summaries make a full digest a real alternative, though our own 166 line menu (0.74), lost in
the middle and the length penalty in Du et al. argue it will not reach 0.95 alone. Run it as a comparison arm
rather than assume either way.

### Server side (awbp/knowledge.py, awbp/mcp_server.py)

1. Add a `situations` field to every card: 10 to 20 short sentences, each a moment an agent could be in before the
   failure, in the agent's words, spread over at least four unrelated domains (web app, data pipeline, research
   write up, infrastructure, docs). Authored offline by a blind agent that sees only the card, never any eval task,
   then reviewed (Doc2Query-- lesson: drop situations the card does not support). Stored in the card file, so the
   index is versioned and deterministic. Validate in `validate_card_parts` (count, length, no Earned Green
   vocabulary).
2. Index each card as several documents: `applies_when`, `title`, `summary`, and each situation separately (multi
   vector style). A card's score for a query is its best document score.
3. New tool `eg_retrieve` (or a new mode of `eg_check_plan`): input is `queries`, a list of 4 to 10 agent written
   strings (the task, one per named risk, one hypothetical failure report), plus optional concerns. For each query run
   BM25 over the expanded index; fuse per query ranks with reciprocal rank fusion (k = 60); concerns add a small
   fixed boost, never a filter. Ties break by card id. Return the top K (start with K = 30, tune on spent sets), each
   with id, when, summary, and the one situation that matched best, and which queries hit it.
4. Completeness: for each returned card, add a `differs_from` line for its closest neighbours (authored, stored
   in the card), so the agent sees that trace the chain and validate the integrated path state different things
   (COLT). Optionally return a neighbour if its sibling is in the top 10.
5. Keep the full menu only as a fallback (`menu_scope` "all") and for the file based path. Remove it from the
   default answer.
6. Optional phase 2, only if offline recall@30 is below 0.97 after steps 1 to 3: add a pinned static embedding
   (Model2Vec class), card vectors built at `knowledge build` and committed with a hash, query vector at run time,
   fused by RRF with BM25. Test that ranks are identical across two machines on the spent sets. Expect a modest
   gain: on NanoBEIR the static model is only about 0.05 NDCG@10 above BM25.
7. Add `knowledge eval-retrieval`: deterministic recall@K and COMP@K of the server ranking against the gold
   covers on spent sets (dev, heldout, heldout2), with the queries recorded from real blind caller runs, never
   queries written by us (author written queries inflated hit@5 by up to 44 points in Kolluru and Sportsman). This
   runs in tests with no agent and no network.

### Agent side (server INSTRUCTIONS and skill.template.md)

1. Write the draft plan. Then write 4 to 10 search queries: the task in one line; one line per way it could go wrong
   or look done when it is not; one line written as the incident report you would hate to read afterwards (HyDE
   style). Plain words, no Earned Green terms.
2. Call `eg_retrieve` with those queries. Make this a required step that the harness checks, not an optional tool,
   since agents rarely retrieve voluntarily (Saha 2026).
3. For every returned card, write `yes`, `maybe` or `no` with a reason of a few words, judged against the task, not
   against the query that found it. Rule: yes when the card's situation could happen in this task, even if the
   domain differs; maybe when unsure. Open yes and maybe. This is the forced pointwise judgement that replaces free
   scanning, made recall safe.
4. Open every yes and maybe card with `eg_get_cards`; answer each checklist item as applied or not applicable.
5. If a card shows `differs_from` a card already opened, judge it separately.
6. Concern picking stays but becomes optional ordering input.

## How to measure it under the existing protocol

1. Offline first (no agents, no cost): build the expanded index; run `eval-retrieval` on dev, heldout and heldout2
   with queries taken from their recorded caller outputs where available, and with task text only as a floor.
   Gate: recall@30 at least 0.97 and COMP@30 reported. The situation author must not see these sets either,
   or the offline number is contaminated; record that in the amendment.
2. Log a numbered amendment in PREREGISTRATION.md before the first run: the retrieval step changes (allowed lever:
   "the retrieval step"), the instrument does not. Caller packets must come from the real path: INSTRUCTIONS, the
   skill steps and the real `eg_retrieve` answer for the caller's own queries. That needs one change in
   `eval_graded.py caller7`: the caller makes two turns (write queries, then judge the returned list), with the
   server called in between by the script, deterministically.
3. TUNE runs as now with fresh blind callers and graders; report graded recall, per class recall, irrelevant per task,
   both nulls, and the new split: misses where the stating card was not in the top K (retriever) versus in the list
   and judged no (judge). This split tells which lever to pull next. If the owner allows a second arm on spent sets,
   compare against a full digest (every card's title, summary and applies_when, about 27,000 tokens).
4. Go rule unchanged: TUNE passes bars 1 to 4 and dev at or above 0.839, then CONFIRM once with the instrument and
   K fixed.

## Risks

* Overfitting expansions to TUNE: situations written after reading TUNE misses become tuned to TUNE. Mitigation:
  situations are authored blind to all sets; TUNE diagnosis may only trigger a blind rewrite of a card, never the
  insertion of a TUNE phrase. CONFIRM is the check.
* The agent's queries are the new bottleneck: a caller that names no relevant risk will retrieve nothing for it.
  Mitigation: the task line query always runs, and K is generous.
* K too small loses recall as cards grow; K too large brings back the long list problem. Watch recall@K on each
  release; K of 30 is about a fifth of today's menu.
* Judge noise: single LLM relevance labels agree only fairly with humans, so a strict yes or no could drop relevant
  cards; open on doubt and report judge recall. Opening more could raise irrelevant counts; the bar is per task, so
  measure irrelevant count per task on TUNE before CONFIRM.
* Embedding phase adds a shipped model, install size and possible cross machine rank drift; keep it optional and
  tested for identical ranks.
* Two turns change the caller harness: a bug there would invalidate a run. Validate on a spent set first, as
  bars095.py was validated on heldout2.
