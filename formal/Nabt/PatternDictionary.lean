import Nabt.CompletionMask

/- Query constraints over a supplied finite catalogue. No semantic licence. -/
namespace Nabt.PatternDictionary
open Nabt.CompletionMask

abbrev SubsetMask (a b : Nat) : Prop := a &&& b = a

def compatible (known forbidden target : Nat) : Bool :=
  decide (SubsetMask known target ∧ target &&& forbidden = 0)

def candidates (catalogue : List Nat) (known forbidden : Nat) : List Nat :=
  catalogue.filter (compatible known forbidden)

def deltas (known : Nat) (targets : List Nat) : List Nat :=
  targets.map (gapMask known)

def necessaryGaps : List Nat → Option Nat
  | [] => none
  | d :: ds => some (ds.foldl (· &&& ·) d)

def possibleGaps : List Nat → Option Nat
  | [] => none
  | d :: ds => some (ds.foldl (· ||| ·) d)

def necessary (catalogue : List Nat) (known forbidden : Nat) : Option Nat :=
  necessaryGaps (deltas known (candidates catalogue known forbidden))

def possible (catalogue : List Nat) (known forbidden : Nat) : Option Nat :=
  possibleGaps (deltas known (candidates catalogue known forbidden))

def properSubset (a b : Nat) : Bool := decide (SubsetMask a b ∧ a ≠ b)

def minimalGaps (ds : List Nat) : List Nat :=
  let unique := ds.eraseDups
  unique.filter (fun d => !(unique.any (fun e => properSubset e d)))

def minimalAdditions (catalogue : List Nat) (known forbidden : Nat) : List Nat :=
  minimalGaps (deltas known (candidates catalogue known forbidden))

inductive QueryStatus where
  | deferConstraintConflict
  | deferNoCatalogCandidate
  | proposedCatalogUnique
  | proposedCatalogMultiple
  deriving DecidableEq, Repr

def queryStatus (catalogue : List Nat) (known forbidden : Nat) : QueryStatus :=
  if known &&& forbidden ≠ 0 then .deferConstraintConflict
  else match candidates catalogue known forbidden with
    | [] => .deferNoCatalogCandidate
    | [_] => .proposedCatalogUnique
    | _ => .proposedCatalogMultiple

/-- Fixed non-authority marker, independent of the number of candidates. -/
def semanticLicense : Bool := false

theorem compatible_iff (known forbidden target : Nat) :
    compatible known forbidden target = true ↔
      SubsetMask known target ∧ target &&& forbidden = 0 := by
  simp [compatible]

theorem candidate_iff (catalogue : List Nat) (known forbidden target : Nat) :
    target ∈ candidates catalogue known forbidden ↔
      target ∈ catalogue ∧ SubsetMask known target ∧ target &&& forbidden = 0 := by
  simp [candidates, compatible_iff]

theorem candidate_completes_target {catalogue : List Nat} {known forbidden target : Nat}
    (h : target ∈ candidates catalogue known forbidden) :
    known ||| gapMask known target = target :=
  mask_completes_target known target ((candidate_iff _ _ _ _).mp h).2.1

theorem candidate_delta_minimal_for_target {catalogue : List Nat} {known forbidden target added : Nat}
    (_h : target ∈ candidates catalogue known forbidden) (solve : known ||| added = target) :
    SubsetMask (gapMask known target) added :=
  mask_gap_is_in_every_solution known target added solve

theorem subset_iff_bits (a b : Nat) :
    SubsetMask a b ↔ ∀ bit, a.testBit bit = true → b.testBit bit = true := by
  constructor
  · intro h bit ha
    have hb := congrArg (fun x => x.testBit bit) h
    simp only [Nat.testBit_and] at hb
    cases hbt : b.testBit bit <;> simp_all
  · intro h
    apply Nat.eq_of_testBit_eq
    intro bit
    have hb := h bit
    cases ha : a.testBit bit <;> cases hbb : b.testBit bit <;>
      simp_all [Nat.testBit_and]

theorem subset_trans {a b c : Nat} (ab : SubsetMask a b) (bc : SubsetMask b c) :
    SubsetMask a c := by
  rw [subset_iff_bits] at ab bc ⊢
  intro bit ha
  exact bc bit (ab bit ha)

theorem compatible_weaken {known forbidden smallerKnown smallerForbidden target : Nat}
    (hk : SubsetMask smallerKnown known) (hf : SubsetMask smallerForbidden forbidden)
    (h : compatible known forbidden target = true) :
    compatible smallerKnown smallerForbidden target = true := by
  rw [compatible_iff] at h ⊢
  refine ⟨subset_trans hk h.1, ?_⟩
  apply Nat.eq_of_testBit_eq
  intro bit
  have hd := congrArg (fun x => x.testBit bit) h.2
  simp only [Nat.testBit_and, Nat.zero_testBit] at hd
  have hs := (subset_iff_bits _ _).mp hf bit
  cases ht : target.testBit bit <;> cases hsf : smallerForbidden.testBit bit <;>
    cases hff : forbidden.testBit bit <;> simp_all [Nat.testBit_and]

theorem candidate_withdrawal_monotone {catalogue : List Nat}
    {known forbidden smallerKnown smallerForbidden target : Nat}
    (hk : SubsetMask smallerKnown known) (hf : SubsetMask smallerForbidden forbidden)
    (h : target ∈ candidates catalogue known forbidden) :
    target ∈ candidates catalogue smallerKnown smallerForbidden := by
  simp only [candidates, List.mem_filter] at h ⊢
  exact ⟨h.1, compatible_weaken hk hf h.2⟩

theorem candidate_positive_withdrawal {catalogue : List Nat} {known forbidden smallerKnown target : Nat}
    (hk : SubsetMask smallerKnown known) (h : target ∈ candidates catalogue known forbidden) :
    target ∈ candidates catalogue smallerKnown forbidden :=
  candidate_withdrawal_monotone hk (by simp [SubsetMask]) h

theorem candidate_negative_withdrawal {catalogue : List Nat} {known forbidden smallerForbidden target : Nat}
    (hf : SubsetMask smallerForbidden forbidden) (h : target ∈ candidates catalogue known forbidden) :
    target ∈ candidates catalogue known smallerForbidden :=
  candidate_withdrawal_monotone (by simp [SubsetMask]) hf h

theorem restore_constraints (catalogue : List Nat) (known forbidden withdrawnKnown withdrawnForbidden addKnown addForbidden : Nat)
    (hk : withdrawnKnown ||| addKnown = known) (hf : withdrawnForbidden ||| addForbidden = forbidden) :
    candidates catalogue (withdrawnKnown ||| addKnown) (withdrawnForbidden ||| addForbidden) =
      candidates catalogue known forbidden := by
  rw [hk, hf]

theorem compatible_requires_no_query_conflict {known forbidden target : Nat}
    (h : compatible known forbidden target = true) : known &&& forbidden = 0 := by
  rw [compatible_iff] at h
  apply Nat.eq_of_testBit_eq
  intro bit
  have hk := (subset_iff_bits _ _).mp h.1 bit
  have hf := congrArg (fun x => x.testBit bit) h.2
  simp only [Nat.testBit_and, Nat.zero_testBit] at hf
  cases ha : known.testBit bit <;> cases hb : forbidden.testBit bit <;>
    cases hc : target.testBit bit <;> simp_all [Nat.testBit_and]

theorem conflict_has_no_catalog_candidate {catalogue : List Nat} {known forbidden : Nat}
    (h : known &&& forbidden ≠ 0) : candidates catalogue known forbidden = [] := by
  apply List.eq_nil_iff_forall_not_mem.mpr
  intro target hm
  have hc : compatible known forbidden target = true := (List.mem_filter.mp hm).2
  exact h (compatible_requires_no_query_conflict hc)

theorem necessary_empty (known : Nat) : necessaryGaps (deltas known []) = none := rfl

theorem possible_empty (known : Nat) : possibleGaps (deltas known []) = none := rfl

theorem fold_and_bit (ds : List Nat) (seed bit : Nat) :
    (ds.foldl (· &&& ·) seed).testBit bit =
      (seed.testBit bit && ds.all (fun d => d.testBit bit)) := by
  induction ds generalizing seed with
  | nil => simp
  | cons d ds ih => simp [List.foldl_cons, ih, Nat.testBit_and, Bool.and_assoc]

theorem fold_or_bit (ds : List Nat) (seed bit : Nat) :
    (ds.foldl (· ||| ·) seed).testBit bit =
      (seed.testBit bit || ds.any (fun d => d.testBit bit)) := by
  induction ds generalizing seed with
  | nil => simp
  | cons d ds ih => simp [List.foldl_cons, ih, Nat.testBit_or, Bool.or_assoc]

theorem necessary_bit_exact {ds : List Nat} {n bit : Nat}
    (h : necessaryGaps ds = some n) :
    n.testBit bit = true ↔ ∀ d ∈ ds, d.testBit bit = true := by
  cases ds with
  | nil => simp [necessaryGaps] at h
  | cons d ds =>
    simp only [necessaryGaps, Option.some.injEq] at h
    rw [← h, fold_and_bit]
    simp

theorem possible_bit_exact {ds : List Nat} {n bit : Nat}
    (h : possibleGaps ds = some n) :
    n.testBit bit = true ↔ ∃ d ∈ ds, d.testBit bit = true := by
  cases ds with
  | nil => simp [possibleGaps] at h
  | cons d ds =>
    simp only [possibleGaps, Option.some.injEq] at h
    rw [← h, fold_or_bit]
    simp

theorem necessary_coordinate_is_in_each_candidate {catalogue : List Nat}
    {known forbidden n bit target : Nat}
    (h : necessary catalogue known forbidden = some n)
    (hn : n.testBit bit = true) (hc : target ∈ candidates catalogue known forbidden) :
    (gapMask known target).testBit bit = true := by
  exact (necessary_bit_exact h).mp hn _ (List.mem_map.mpr ⟨target, hc, rfl⟩)

theorem necessary_coordinate_missing_from_known {catalogue : List Nat}
    {known forbidden n bit target : Nat}
    (h : necessary catalogue known forbidden = some n)
    (hn : n.testBit bit = true) (hc : target ∈ candidates catalogue known forbidden) :
    known.testBit bit = false := by
  have hg := necessary_coordinate_is_in_each_candidate h hn hc
  rw [gap_bit] at hg
  simp_all

theorem minimal_gap_iff (ds : List Nat) (d : Nat) :
    d ∈ minimalGaps ds ↔ d ∈ ds ∧ ∀ e ∈ ds, ¬ (SubsetMask e d ∧ e ≠ d) := by
  simp [minimalGaps, properSubset]

theorem minimal_gaps_antichain {ds : List Nat} {a b : Nat}
    (ha : a ∈ minimalGaps ds) (hb : b ∈ minimalGaps ds) (hsub : SubsetMask a b) : a = b := by
  have ha' := (minimal_gap_iff ds a).mp ha
  have hb' := (minimal_gap_iff ds b).mp hb
  by_cases heq : a = b
  · exact heq
  · exact False.elim (hb'.2 a ha'.1 ⟨hsub, heq⟩)

theorem minimal_addition_has_candidate {catalogue : List Nat} {known forbidden d : Nat}
    (h : d ∈ minimalAdditions catalogue known forbidden) :
    ∃ target ∈ candidates catalogue known forbidden, d = gapMask known target ∧ known ||| d = target := by
  have hm := ((minimal_gap_iff _ _).mp h).1
  obtain ⟨target, ht, hd⟩ := List.mem_map.mp hm
  exact ⟨target, ht, hd.symm, hd ▸ candidate_completes_target ht⟩

theorem common_core_is_not_a_completion :
    necessary [3, 5] 1 0 = some 0 ∧
    (1 ||| 0) ∉ candidates [3, 5] 1 0 ∧
    minimalAdditions [3, 5] 1 0 = [2, 4] := by decide

theorem no_semantic_license : semanticLicense = false := rfl

end Nabt.PatternDictionary
