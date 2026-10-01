PR, GATE = "Evals/isolation/proof/probe.py", "tools/release-gate.ps1"
PROMO = "awbp/tests/test_org_promotion_gate.py"
R3 = [
    ("r3-crash-marks-pass", PR, 'record(prop, False, f"the {name} step crashed', 'record(prop, True, f"the {name} step crashed',
     "crashes after a pass marks its own field failed"),
    ("r3-crash-wrong-field", PR, 'relay: ("relay_protected",),', 'relay: ("seccomp_filter",),',
     "crashes after a pass marks its own field failed"),
    ("r3-skip-counts-proven", GATE, "$skipped=[bool]($json -and $json.skipped -eq $true)", "$skipped=$false",
     "skipped sandbox proof", PROMO),
    ("r3-promotion-skip-blocks", GATE, "if($id -eq 'wsl-isolation' -and $skipped -and $Mode -eq 'promotion'){", "if($false){",
     "no -Require: exit 0", PROMO),
    ("r3-require-ignored", GATE, "if($script:requireList -contains 'secure-isolation-proof'){", "if($false){",
     "-Require secure-isolation-proof: exit 1", PROMO),
    ("r3-secure-wrong-row", GATE, "Where-Object{$_.id -eq 'wsl-isolation'})|Select-Object -First 1", "Where-Object{$_.id -eq 'json-parse'})|Select-Object -First 1",
     "not proven while this run's sandbox proof was skipped", PROMO),
]
