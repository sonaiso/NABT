import Certificate
import MeaningProof

open Nabt.GradedCount

def checkedTable (wasl : Bool) : Option Certificate.Table :=
  if rowsReady then some (Certificate.build wasl 50 16) else none

/-- For every table actually released by the checker, lookup agrees with
the original machine. The caller supplies no class data or proof flag. -/
theorem checkedLookup (wasl : Bool) (t : Certificate.Table)
    (admitted : checkedTable wasl = some t) (f w q : Nat)
    (hf : f ≤ 50) (hw : w ≤ 16) (hq : q < 97) :
    Certificate.lookup t f w (cls q) =
      Nabt.Count.count (Nabt.Law.machine wasl) Nabt.Law.alphabet f w q := by
  unfold checkedTable at admitted
  split at admitted
  · rename_i ok
    have eq := Option.some.inj admitted
    rw [← eq]
    exact (Certificate.lookup_eq wasl 50 16 f w (cls q) hf hw (cls_lt q hq)).trans
      (count_eq ok wasl f w q hq)
  · contradiction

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
    let some table := checkedTable wasl
      | throw (IO.userError "Class rows disagree with the installed law")
    for f in List.range 51 do
      for w in List.range 17 do
        IO.println ((List.range 13).map (Certificate.lookup table f w))
