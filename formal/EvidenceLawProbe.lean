import Nabt.EvidenceLaw
open Nabt.EvidenceLaw
/-- Little-endian wire format for exhaustive comparison. Fourteen Boolean
flags, followed by the two-bit minimum ceiling (including zero). -/
def snapshotOfMask (m : Nat) : Snapshot :=
  ⟨m.testBit 0, m.testBit 1, m.testBit 2, m.testBit 3, m.testBit 4, m.testBit 5,
    m / 16384, m.testBit 6, m.testBit 7, m.testBit 8, m.testBit 9, m.testBit 10,
    m.testBit 11, m.testBit 12, m.testBit 13⟩

def main : IO Unit := do
  let mut out := ""
  for n in [:65536] do
    let tag := match classify (snapshotOfMask n) with
      | .search => 's'
      | .defer => 'd'
      | .certain => 'c'
      | .preferred => 'p'
      | .conflict => 'x'
    out := out.push tag
  IO.println out
