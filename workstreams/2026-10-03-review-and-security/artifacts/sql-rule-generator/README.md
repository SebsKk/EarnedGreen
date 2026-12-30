# SQL rule generator

The original public input and all imported blocks are included. Run Python 3.11 with bytecode disabled from this folder. Write experimental output outside every repository.

Command: `python -B gen3.py input.yml <temp>/eg-semgrep.yml`.

Use no experimental flags. Clear G_REGIONS, G_STAR, G_BINDALL and G_NOBIND for the recorded reproduction. Input SHA256: 4ab949941eb8de8cd130a2b97c78ce06f1382bb37c74fe8df418d5408c118a4a. Restored gen_rules.py SHA256: b5bc499721548469b4af2f69873e657bb6b97228b552f1589dba7254476d84d2.

The builder and requested separate GPT verifier regenerated 6,411 lines with exact shipped text parity after newline normalization. This restores reproducibility. It changes no runtime rule. Source: the original temporary G00204 build input and dependency. Evidence: generator-recovery-20261007.json.

After a rule change, run the public Semgrep controls and SQL bug put back checks on temporary copies. Large file completion remains unverified. Reproduction does not establish performance or secure AI outcomes.
