# RQ-003 recheck: rollout pull requests (fresh Claude reviewer)

Reviewer: Claude (Opus 5.5), independent recheck with no builder context, 2026-10-09. Read only; fresh clones and a disposable Postgres on 127.0.0.1, all deleted. Saved by the build lead from the reviewer's hand-back.

## First review findings
- R-003-01 closed: the reviewer replanted the nested leak (operating spec, ontology entity, plus config entry and selection criteria); the new nested cases fail, the template cases stay green, the head passes. 74 nested routes remain uncovered, stated in the body.
- R-003-02 closed: with a fictional .env, no outside service variable comes back after the app import; 4 of 4 env tests pass.
- R-003-03 closed: demo shell reasons say what the code guarantees; product findings listed for the CTO.
- R-003-04 closed: a Space connection token gets 403 on GET /v0/space/clients; restoring the old guard turns 6 named cases red.
- R-003-05 closed: HermesPortal commits no hooks.
- R-003-06 closed for HermesPortal; the template wording remains (see R-003b-05).
- R-003-07, 08, 09 closed. R-003-10 closed on the pull request side; Earned Green's red on base still prints PASS when it could not run (F-142). R-003-11 open and accepted (F-141).

## New findings
- R-003b-01 (Low): VextrumBackend: CLIENT_APPS and KAIROS_PROPOSALS_TESTER are not blanked, so a developer's .env can narrow which client apps the security tests mount (Kairos cases then fail with a misleading error); the AWS comment overstates what blanking does.
- R-003b-02 (High): KairosProposalAgent #1: merging turns its protected CI red (KPA-0689 allows one secret name; KPA-0688 misreads the word "env" in a template comment), and its deploy script refuses any tag without green CI. The pull request already says do not merge; owner decision.
- R-003b-03 (Low): KairosProposalAgent #1: Tests, Type check and Lint report success after an echo (its own ci.yml runs them); should print a notice that they are not run here.
- R-003b-04 (Low): HermesAirflow #316: the test subset was chosen with the network blocked but CI runs it with the network open; the 82 file skip list is a one off hand list with no count printed and no check that listed paths exist.
- R-003b-05 (Low): HermesAirflow #316 and the Earned Green template text still advise a staff bearer token as a repository secret.
- R-003b-06 (Low): HermesAirflow #316 merge side effects confirmed: black would reformat .earned-green/ci/sast_gate.py and push a style commit; the merge push makes one paid Anthropic review call (about 75k input tokens) and redeploys the host.

## Verdicts
- ArtificialIntelligence#8: agree
- ArtificialIntelligence#9: agree (how machines read the inventory is an owner decision)
- VextrumBackend#6: agree (merge deploys; CTO go ahead needed)
- HermesPortal#18: agree (merge deploys the Lambda)
- VextrumFrontend#105: agree (merge deploys)
- VextrumDataFlow#4: agree
- KairosProposalAgent#1: disagree (R-003b-02)
- HermesAirflow#316: agree (merge deploys and makes one paid review call; owner go ahead needed)
