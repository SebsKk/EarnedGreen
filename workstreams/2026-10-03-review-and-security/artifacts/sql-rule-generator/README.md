# SQL rule generator

Generates the SQL section of awbp/templates/sast/hermes-semgrep.yml (about 6,400 lines; too large to edit by hand). Built during the G-002-04 fix on 2026-10-06. Run gen3.py from this folder; it imports the other block files. After regenerating, run semgrep --test on awbp/templates/sast and the SQL bug back runner (artifacts/fix-history-gaps-semgrep-bugback.py).
