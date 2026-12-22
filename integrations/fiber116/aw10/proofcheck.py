"""Check conditional Lean laws and compare the finite outputs to set semantics."""
from __future__ import annotations

import hashlib
import itertools
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile

LAW = Path(__file__).with_name("GovernorLaw.lean")
ROWS = """
open GovernorLaw in
#eval show IO Unit from do
  let states := [Bounds.empty,.onlyFalse,.undetermined,.onlyTrue]
  for a in states do
    for b in states do
      let mask := (choices (meet a b)).foldl
        (fun n x => n + if x then 2 else 1) (0 : Nat)
      let output := match judge a b with
        | .conflict => "conflict"
        | .vetoed => "vetoed"
        | .failedCondition => "failedCondition"
        | .awaitEvidence => "awaitEvidence"
        | .supported => "supported"
      IO.println ("PAIR " ++ toString mask ++ " " ++ output)
  for g in List.finRange 100 do
    for i in [0,1,2] do
      let rs := pair g i 0
      let ws := common g i 0
      let counts := [retain rs ws, retain rs (.force .request :: ws),
        retain rs (.force .report :: ws), retain rs (.slot (i+1) :: ws),
        retain rs (.scope 1 :: ws), retain rs (.link .embedding :: ws)]
      IO.println ("TEST " ++ toString g.val ++ " " ++ toString i ++ " " ++
        String.intercalate "," (counts.map fun xs => toString xs.length))
"""


def expect() -> list[str]:
    lines = []
    states = [set(), {False}, {False, True}, {True}]
    for condition, blocker in itertools.product(states, repeat=2):
        both = {x and y for x in condition for y in blocker}
        mask = sum(1 << int(v) for v in both)
        if not condition or not blocker:
            result = "conflict"
        elif blocker == {True}:
            result = "vetoed"
        elif condition == {False}:
            result = "failedCondition"
        elif condition == {True} and blocker == {False}:
            result = "supported"
        else:
            result = "awaitEvidence"
        lines.append(f"PAIR {mask} {result}")
    for g in range(100):
        for i in range(3):
            lines.append(f"TEST {g} {i} 2,1,1,0,0,0")
    return lines


def check() -> dict:
    lean = os.environ.get("LEAN", "lean")
    version = subprocess.check_output([lean, "--version"], text=True).strip()
    if "version 4.34.1," not in version:
        raise ValueError(f"Expected Lean 4.34.1, got {version}")
    source = LAW.read_text(encoding="utf-8")
    names = re.findall(r"^theorem (\w+)", source, re.MULTILINE)
    if not names or re.search(r"\b(axiom|sorry|admit|unsafe|native_decide)\b", source):
        raise ValueError("Unexpected or incomplete formal source")
    audit = "\n".join("#print axioms GovernorLaw." + name for name in names)
    with tempfile.TemporaryDirectory() as tmp:
        exe = Path(tmp) / "Audit.lean"
        exe.write_text(source + "\n" + audit + "\n" + ROWS, encoding="utf-8")
        run = subprocess.run(
            [lean, "-j1", "-DwarningAsError=true", str(exe)],
            capture_output=True, text=True, timeout=100,
        )
        if run.returncode != 0:
            raise RuntimeError(run.stdout + run.stderr)
    raw = run.stdout.splitlines()
    found = [line for line in raw if line.startswith("'GovernorLaw.")]
    if [line.split("'")[1] for line in found] != ["GovernorLaw." + n for n in names]:
        raise ValueError("Missing theorem audits")
    axioms = set()
    for line in found:
        if "does not depend on any axioms" not in line:
            axioms.update(line.split("[")[1].rstrip("]").split(", "))
    if not axioms <= {"propext", "Classical.choice", "Quot.sound"}:
        raise ValueError(f"Unsupported dependencies {axioms}")
    if [s for s in raw if s.startswith(("PAIR ", "TEST "))] != expect():
        raise ValueError("Mismatch between Lean and finite checks")
    return dict(
        version=version, sha256=hashlib.sha256(LAW.read_bytes()).hexdigest(),
        theorem_count=len(names), axiom_dependencies=sorted(axioms),
        truth_and_veto_rows=16, synthetic_candidate_rows=300,
        scope="Formal conditional model with 100 ordinal identifiers; no raw Arabic extraction claim.",
    )


if __name__ == "__main__":
    print(json.dumps(check(), indent=2))
