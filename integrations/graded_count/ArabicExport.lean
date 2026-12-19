import ProgressiveArabic
import Nabt.Sequence

open Nabt Nabt.ProgressiveArabic

#print axioms group_range
#print axioms carrier_counts
#print axioms licensed_cover
#print axioms licensed_decomposition
#print axioms six_attained
#print axioms shape_cannot_license
#print axioms gate_iff
#print axioms gap_blocks
#print axioms prefix_spec
#print axioms najsh_contact
#print axioms replayed_contact
#print axioms cover_of_total_alignment

/-- A shape and a boundary never replace the source address. -/
theorem source_stays_distinct (xs ys : List Atom) (different : xs ≠ ys) :
    Nabt.Sequence.encode xs ≠ Nabt.Sequence.encode ys :=
  fun same => different (Nabt.Sequence.encode_injective same)

theorem equal_shape_distinct_words :
    segments 0 [84, 8, 4] = segments 0 [85, 10, 4] ∧
    Nabt.Sequence.encode [84, 8, 4] ≠ Nabt.Sequence.encode [85, 10, 4] := by decide +kernel

-- Slot code 0 means blocked. It is never an empty licensed input.
private def edgeTag (q : Nat) (a : Atom) : Nat :=
  if Law.step q a = 96 then 0
  else match atomSlots q a with
    | [.c, .v] => 3
    | [.c] => 1
    | [.v] => 2
    | _ => 4

private def sample (wasl : Bool) (xs : List Atom) : List Nat :=
  let m := Law.machine wasl
  if m.final (m.run 0 xs) then (segments 0 xs).map shapeCode else [0]

def exportArabic : IO Unit := do
  IO.println "ARABIC-A116"
  IO.println ((List.finRange 29).map groupOf)
  IO.println ((List.range 97).map fun q => Law.rawStep q 116)
  for q in List.range 97 do
    IO.println (Law.alphabet.map (edgeTag q))
  for wasl in [false, true] do
    for a in Law.alphabet do
      IO.println (Law.alphabet.map fun b => sample wasl [a, b])
    for xs in witnesses do
      IO.println (sample wasl xs)
  -- Compare every assignment of the fourteen local stage verdicts.
  for block in List.range 128 do
    IO.println ((List.range 128).map fun offset =>
      let mask := 128 * block + offset
      (List.range 14).map fun n =>
        if prefixOK (fun k => mask.testBit k) n then (1 : Nat) else 0)
