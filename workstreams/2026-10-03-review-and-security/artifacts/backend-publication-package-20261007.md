# Backend preparation publication package

Date: 2026-10-07. This package prepares VextrumBackend. It does not approve deployment.

The proposed commit contains exactly 19 files on codex/earned-green-076, based on e8b5b2db2c94b17e97d187dcabcbad884cbdae58. Its worktree is <temp>/eg-vbackend-076-worktree-20261007. Earned Green source is published commit a3b43dc7d9a13cf7369ea0feaba643755506099b, Stable 0.7.6.

Changes install CI and security scaffolding, make four test entry points safer, and add offline controls. The caller runs 14 passing offline tests and then reports incomplete coverage with a failure. The default baseline runner is contained. This deliberately prevents a readiness pass before the remaining work. The caller is repository owned.

Independent verification passed within scope. Builder exact package secret scan: zero blocking findings, warnings or problems, with three coverage limits. Builder meter census: 19 files and zero findings. One reasoned exact checksum exemption is included. The four fixture corrections and final import behaviour were verified. The verifier independently matched all 19 file hashes. Full product, real CI, credentials, route authorization, tenant integration, baseline runner and deployment remain unverified.

Publication would commit and push this preparation branch only. It would not merge master or deploy. Existing master push workflow declares SSH deployment. No permission to merge is requested. HANDOFF.md requires explicit permission for each commit and push occasion.

| Path | Action | Working file SHA256 |
|---|---|---|
| .agentic/secret-allowlist.json | create | 68d0878ceb022f30a8e753ea99e70af90b8373f216618aca840267831109470d |
| .earned-green/ci/bandit.yml | create | bb7886b0b5cc27fa1503a960ddfa37b92f08df5632dd2910f7785d52596b10df |
| .earned-green/ci/hermes-semgrep.yml | create | 7be41df7324d346a37653f41bc1d97d7c78378710ba77e9f71fa868fd50baa1e |
| .earned-green/ci/sast_gate.py | create | 97bf0a1ba292a71c3ddcbdfa3f331c7a7504ba9f3b023f3253b7f7d21728bbbf |
| .earned-green/client-registry.json | create | 2fafd4bb897b7f3f9f0d671bccc659bf49bb9197142365f66cb3ea0de352d531 |
| .earned-green/setup-manifest.json | create | d529e0bd0281ff3b572fa09f7952e35e3e92e20280c850ff3820c00c601c7e1e |
| .github/workflows/eg-ci.yml | create | f0d7079c91558a05e0a190902d2914cd65e1919a5041c6187c7e13754b311a88 |
| .github/workflows/eg-required.yml | create | 9e2818e8972712f922cfcac1096b95fce06e39f9556a3aaab586d9131c95f0df |
| AGENTS.md | update | eee4ef803243d1f2b13cda9d19ce2c78543e46f310646539f181b93a6e96ca15 |
| app/public_route.py | create | a89758844b5a97145d465316bf27eb8bdd7d814dfeb5fdb7c11033b284d062ca |
| tests/cleanup.py | update | 6b8723d66ad30ad7b90937e5f8ee0d1c2b9547fcd893661de3bfe4b8f88602fb |
| tests/conftest.py | update | fce058db1c238019653680f53eb57a274dbfa30a46dba0d8a65bfa0a8fcf9496 |
| tests/db_helper.py | update | 7a741a8d3874578c62df16caece0312591aefa1b97c5a9e409c449cba6adaace |
| tests/offline/test_fixture_safety.py | create | a5da0d9d7a93f80e833c1201c07e2339ac23bee03207f2bec1c6dbdf4bd0d7de |
| tests/run_tests.py | update | 5175bdaee1ef8de7c1ad561c91b20722762e56300701c3e4472b51e32f152f16 |
| tests/security/eg_route_inventory.py | create | 26ca2bb8cc44baeb990d16bd33dfdb29f08cb755d546552b3e8d1d7133816771 |
| tests/security/eg_security_config.py | create | 9970a83210e0202f44f406135597f0ee3d214c27c042e24d6f2c8f254414e968 |
| tests/security/test_cross_tenant.py | create | fb23f514a74764efc87dfd6a30f2ad0965201ebf0f4ffdddad9312180d85c773 |
| tests/security/test_route_auth_inventory.py | create | 3870991739595b7f6d5aa37a2ab87f5fbf00a2e068227766af220a3af86f5eda |

Git may normalize line endings on staging. Before commit, recheck these working hashes and prove staged content equality after newline normalization. Do not add unrelated paths. No Git write has occurred in this backend branch beyond its initial branch and sparse worktree creation.

Verification and remaining work: artifacts/rollout-progress-20261007.md. Machine readable package: artifacts/backend-publication-package-20261007.json.
