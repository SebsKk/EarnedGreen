# Promotion publication package 0.7.6

Owner promotion is complete. This package publishes the five promoted payloads, rollback record, reviewed public tests, refreshed guidance and workstream evidence. It applies no product setup and performs no deployment.

Base commit: c99795125ea2b435e5ea7b33aebec53fd5378b8d.

Checks: 37 hook, seven Bandit coverage and 84 public SAST assertions passed with zero failures. Three Windows scanner availability skips remain. Independent same family verification checked installed payloads, rollback files, test payloads, changed citations and rollout hashes. Knowledge has 251 cards and zero problems. The approved full release gate gap remains explicit.

Commit and push require fresh owner permission under HANDOFF.md owner rule 7. Prior publication permission does not authorize this package. Nothing has been staged, committed or pushed by the agent.

The package contains 33 evidence and implementation files below, plus this package document. Hashes bind the current working files before staging. Git line ending normalization may change committed byte hashes; verify logical content and record normalization separately. Candidate payloads and promotion record hashes stay unchanged.

The earlier rollout readiness review is historical candidate evidence. The final independent review covers the installed plans. Next is VextrumBackend preparation and a bounded native Linux performance run. Actual product installation, platform database integration, forbidden coverage, current full regression and measured AI workflow outcomes remain pending.

| Repository relative path | SHA256 |
| --- | --- |
| Claude/templates/pre-push | 5c9a3b310b6b04199a3b44d0e70792aa13e84a796a7c3cfa314b7dec2612da92 |
| Knowledge/INDEX.md | af925b83a88016865f6ad8781bed3f9d400dbe2559f608a41f6786cf10bf6c3e |
| Knowledge/MENU.md | 9eaa17b730059737c410f13af8e89c366c0425373ee8fd133d587c5b6efd0f64 |
| Knowledge/cards/tool-eg-ci-workflow.md | 529ce1d933222fe314ef08b678330d730c1b2da8744c3daab30c83700f7b3208 |
| Knowledge/data/cards/rule-eg-model-mapping-changes-gated.json | 55cf87125833d0f04a5c43721b4a537f375d4f6c48348dba81e921b9e6aaef0f |
| Knowledge/data/cards/tool-eg-ci-workflow.json | 83af74f05c4ed14745d5ddf367b14a2095cb0a2880accacdc3f51675bd60b60f |
| Knowledge/data/cards/tool-promote-and-rollback.json | 1c6153c776112d4e72fba173c8e98374d7a12b86debf312b5cfa0d2a146d1bb2 |
| Knowledge/index.json | 17f3472fb7ce8aac4e0adbe850d3a2ea051277f93bcebb2a590d51616a9739b2 |
| Research/candidate-packages/2026-10-06-f103-hook-events/evidence/owner-approval-20261007.json | 8ef3907d9b1687e4564abb981dd59d5cb69a61834d64c3446f96bc9b30fe9764 |
| Runtime/releases/0.7.6/promotion-record.json | 6a98991280499a1f22d542e70447ee40bfa73c4fc0344764e2ba35e02b0b49d9 |
| Runtime/releases/0.7.6/rollback/Claude/templates/pre-push | 6afbdcd991a9d0c1ee0ede95f1563b233bea12436e161e48974a51f84c5766c5 |
| Runtime/releases/0.7.6/rollback/Runtime/stable/manifest.json | ce1a41038b8eb9741bad59759b4f9fe08df433c67f3fd6b5384da93aaddc169c |
| Runtime/releases/0.7.6/rollback/awbp/templates/ci/eg-required.yml | dacd1278c5c5aca0a520ddcca87e4646a54658c4f8a4bebfebfe39c9fb49acb4 |
| Runtime/releases/0.7.6/rollback/awbp/templates/ci/sast_gate.py | 20096645e5c0a28172283605f96afaae6e43e4af0f39c1737c1736a0473fd66e |
| Runtime/stable/manifest.json | 9b79905647ba7dde3c47e150fb818c66bdc84146f560d12c10efbcacc7a1aa5b |
| Runtime/stable/release-notes/0.7.6.md | 7f80c3add93735595a7d6f8fb32e0abc9b2d15f2bb1afc5192fa9929e14971ee |
| awbp/templates/ci/eg-required.yml | 9e2818e8972712f922cfcac1096b95fce06e39f9556a3aaab586d9131c95f0df |
| awbp/templates/ci/sast_gate.py | 97bf0a1ba292a71c3ddcbdfa3f331c7a7504ba9f3b023f3253b7f7d21728bbbf |
| awbp/tests/test_bandit_coverage.py | 96e7a763ce5d7fd38ff7566fe538f1616d0fa772508c5fb9023e0b672c12ae88 |
| awbp/tests/test_ci_templates.py | 1d850bfa68c4123625a3b478aaa22a5ac3437b17630b229bbe9d6ba4dfe590a6 |
| awbp/tests/test_pre_push_hook.py | e8ce46b229717af0b1af01e224fc4bd7bf5e0171438ef9fac4d9d7a057a57a01 |
| workstreams/2026-10-03-review-and-security/HANDOFF.md | 218d2006bb7d39f691029cb11bfdfedfbc7076e4ae3d1d58e65e4e2a5bec6c17 |
| workstreams/2026-10-03-review-and-security/PLAN.md | 5b6f02b9a11cb44a392fb5063aaa6fa76a297c7e77fd14cde9781fe7884aeef1 |
| workstreams/2026-10-03-review-and-security/artifacts/implementation-and-measurement-plan-20261006.md | f9765ac448e97fa4449d9c650d40dd84ca00d57b936ea89010c80f1bd27726f5 |
| workstreams/2026-10-03-review-and-security/artifacts/implementation-checkpoint-20261007.md | 9a9e3dde75adbd3fc9994ff859d4ef0889623f89c787abfb328d8d828859f184 |
| workstreams/2026-10-03-review-and-security/artifacts/promotion-independent-076-20261007.json | f8c45761c0944170f05da561d0c7ede34d885751f41670737b1a76e24e984984 |
| workstreams/2026-10-03-review-and-security/artifacts/promotion-owner-step-076-20261007.md | eae34e353fefc4c42daf9c390d0b0d3158f54eca3cc7ddb5e06f63adec4ce947 |
| workstreams/2026-10-03-review-and-security/artifacts/promotion-status-076-20261007.json | 10b0cb8a29d74336a61394615a54273c6e3976b6a845d45acf1f30f12694711a |
| workstreams/2026-10-03-review-and-security/artifacts/promotion-status-076-20261007.md | 71b6e5e45f2b3dd6c42e3a2248a0cc6238e080042200b78a1e9991db123042d2 |
| workstreams/2026-10-03-review-and-security/artifacts/rollout-076-readiness-review-20261007.json | fce2f530e4ae5cc568a08063fcf1bbbe8d1700aee6c25c9449adf5cd7a68b448 |
| workstreams/2026-10-03-review-and-security/artifacts/rollout-candidate-076-plans-20261007.json | e4f449350f706dc59064d0b0cfd44b648381deafcebaf21be4a39c55896e0630 |
| workstreams/2026-10-03-review-and-security/artifacts/rollout-installed-076-plans-20261007.json | 51e638f7826b82d094d0f891409738b67993cd5f1304052981cee1f88a95a574 |
| workstreams/2026-10-03-review-and-security/findings-ledger.md | 8be1d98bcce08611b257a73f39e9a0fc2e9a39bf142f194389f657a3482b8621 |
