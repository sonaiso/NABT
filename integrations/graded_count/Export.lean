import Certificate
import MeaningProof

open Nabt.GradedCount

set_option maxRecDepth 50000
set_option maxHeartbeats 2000000

-- Discharge the guard in the kernel as well as rechecking it before export.
private abbrev BucketAgreement (q : Nat) : Prop :=
  histogram q Nabt.Law.alphabet = rows (cls q)

-- Independent kernel checks keep the peak cost of reduction bounded.
private theorem block_0 : ∀ r < 8, BucketAgreement (r + 0) := by decide +kernel
private theorem block_1 : ∀ r < 8, BucketAgreement (r + 8) := by decide +kernel
private theorem block_2 : ∀ r < 8, BucketAgreement (r + 16) := by decide +kernel
private theorem block_3 : ∀ r < 8, BucketAgreement (r + 24) := by decide +kernel
private theorem block_4 : ∀ r < 8, BucketAgreement (r + 32) := by decide +kernel
private theorem block_5 : ∀ r < 8, BucketAgreement (r + 40) := by decide +kernel
private theorem block_6 : ∀ r < 8, BucketAgreement (r + 48) := by decide +kernel
private theorem block_7 : ∀ r < 8, BucketAgreement (r + 56) := by decide +kernel
private theorem block_8 : ∀ r < 8, BucketAgreement (r + 64) := by decide +kernel
private theorem block_9 : ∀ r < 8, BucketAgreement (r + 72) := by decide +kernel
private theorem block_10 : ∀ r < 8, BucketAgreement (r + 80) := by decide +kernel
private theorem block_11 : ∀ r < 8, BucketAgreement (r + 88) := by decide +kernel
private theorem block_12 : ∀ r < 1, BucketAgreement (r + 96) := by decide +kernel

private theorem bucket_agreement : ∀ q < 97, BucketAgreement q := by
  intro q hq
  by_cases upper0 : q < 8
  · exact block_0 q upper0
  by_cases upper1 : q < 16
  · have h := block_1 (q - 8) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper2 : q < 24
  · have h := block_2 (q - 16) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper3 : q < 32
  · have h := block_3 (q - 24) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper4 : q < 40
  · have h := block_4 (q - 32) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper5 : q < 48
  · have h := block_5 (q - 40) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper6 : q < 56
  · have h := block_6 (q - 48) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper7 : q < 64
  · have h := block_7 (q - 56) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper8 : q < 72
  · have h := block_8 (q - 64) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper9 : q < 80
  · have h := block_9 (q - 72) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper10 : q < 88
  · have h := block_10 (q - 80) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  by_cases upper11 : q < 96
  · have h := block_11 (q - 88) (by omega)
    rwa [Nat.sub_add_cancel (by omega)] at h
  have h := block_12 (q - 96) (by omega)
  rwa [Nat.sub_add_cancel (by omega)] at h

theorem rowsReady_true : rowsReady = true := by
  unfold rowsReady
  apply List.all_eq_true.mpr
  intro q hq
  exact decide_eq_true (bucket_agreement q (List.mem_range.mp hq))

theorem unconditional_count (wasl : Bool) (fuel w q : Nat) (hq : q < 97) :
    count wasl fuel w (cls q) = Nabt.Count.count (Nabt.Law.machine wasl) Nabt.Law.alphabet fuel w q :=
  count_eq rowsReady_true wasl fuel w q hq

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
  rw [rowsReady_true] at admitted
  have eq : Certificate.build wasl 50 16 = t := Option.some.inj admitted
  rw [← eq]
  exact (Certificate.lookup_eq wasl 50 16 f w (cls q) hf hw (cls_lt q hq)).trans
    (unconditional_count wasl f w q hq)

#print axioms unconditional_count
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

def exportCounts : IO Unit := do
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
