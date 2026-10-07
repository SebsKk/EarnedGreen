# SQL rule generator

The original public input and all imported blocks are included. Run Python 3.11 with bytecode disabled from this folder. Write experimental output outside every repository.

Command: `python -B gen3.py input.yml <temp>/hermes-semgrep.yml`.

Use no experimental flags. Clear G_REGIONS, G_STAR, G_BINDALL and G_NOBIND for the recorded reproduction. Input SHA256: 9117098e7814f08e013c65e3a79b23457737e64a7e96a83dbdc9fe69b12ecd4f. Restored gen_rules.py SHA256: cac13dcc11c9cef7d9243d0ec43a3e88b8a6644847e6267f89ff03286454287d.

The builder and requested separate GPT verifier regenerated 6,411 lines with exact shipped text parity after newline normalization. This restores reproducibility. It changes no runtime rule. Source: the original temporary G00204 build input and dependency. Evidence: generator-recovery-20261007.json.

After a rule change, run the public Semgrep controls and SQL bug put back checks on temporary copies. Large file completion remains unverified. Reproduction does not establish performance or secure AI outcomes.
