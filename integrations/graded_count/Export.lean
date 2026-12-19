import Certificate
import MeaningProof

open Nabt.GradedCount

/-- The materialized table used by this exporter counts the original machine. -/
theorem checkedLookup (wasl : Bool) (f w q : Nat)
    (hf : f ≤ 50) (hw : w ≤ 16) (hq : q < 97) :
    Certificate.lookup (Certificate.build wasl 50 16) f w (cls q) =
      Nabt.Count.count (Nabt.Law.machine wasl) Nabt.Law.alphabet f w q :=
  (Certificate.lookup_eq wasl 50 16 f w (cls q) hf hw (cls_lt q hq)).trans
    (count_eq wasl f w q hq)

#print axioms disposition_exact
#print axioms tree_observation
#print axioms checkedLookup
#print axioms wordCount_exact
#print axioms count_fiber_compatible
#print axioms labelled_not_fiber_compatible
#print axioms split_observation
#print axioms score_irrelevant
#print axioms applicable_children
#print axioms applicable_sound

def main : IO Unit := do
  IO.println ((List.range 97).map cls)
  IO.println ((List.range 97).map Nabt.Law.pot)
  for i in List.range 13 do
    IO.println ((rows i).map fun t => [t.1, t.2.1, t.2.2])
  for wasl in [false, true] do
    IO.println ((List.range 13).map fun i => if classFinal wasl i then 1 else 0)
    for q in List.range 97 do
      IO.println ((List.range 65).map (disposition ((Nabt.Law.machine wasl).final q)))
    let table := Certificate.build wasl 50 16
    for f in List.range 51 do
      for w in List.range 17 do
        IO.println ((List.range 13).map (Certificate.lookup table f w))
