import Nabt.CompletionMask
import Nabt.ComputedFDE

/-!
Contracts for the imported executable definition, not a second implementation.
The imported source hash and build are bound by the independent attempt receipt.
Nat inputs here are already parsed. TSV/JSON parsing, Python and the compiler
are not refined by these declarations. C is explicitly supplied, not inferred.
-/
namespace Nabt.D30CompletionRefinement
open Nabt.CompletionMask

theorem accepted_iff (known target delta : Nat) :
    leastCompletion known target = .ok delta ↔
      known < limit ∧ target < limit ∧ known &&& target = known ∧
      delta = gapMask known target := by
  by_cases bounded : known < limit ∧ target < limit
  · by_cases inside : known &&& target = known
    · simp [leastCompletion, bounded, inside, eq_comm]
    · simp [leastCompletion, bounded, inside]
  · simp [leastCompletion, bounded]
    intro hk ht
    exact False.elim (bounded ⟨hk, ht⟩)

theorem range_error_iff (known target : Nat) :
    leastCompletion known target = .error "RANGE" ↔
      ¬ (known < limit ∧ target < limit) := by
  by_cases bounded : known < limit ∧ target < limit
  · by_cases inside : known &&& target = known <;>
      simp [leastCompletion, bounded, inside]
  · simp [leastCompletion, bounded]

theorem excess_error_iff (known target : Nat) :
    leastCompletion known target = .error "EXCESS" ↔
      known < limit ∧ target < limit ∧ known &&& target ≠ known := by
  by_cases bounded : known < limit ∧ target < limit
  · by_cases inside : known &&& target = known <;>
      simp [leastCompletion, bounded, inside]
  · simp [leastCompletion, bounded]
    intro hk ht
    exact False.elim (bounded ⟨hk, ht⟩)

theorem accepted_is_bounded (known target delta : Nat)
    (accepted : leastCompletion known target = .ok delta) :
    known < limit ∧ target < limit ∧ delta < limit := by
  obtain ⟨hk, ht, _, same⟩ := (accepted_iff known target delta).mp accepted
  exact ⟨hk, ht, same ▸ bounded_target_gives_bounded_gap known target ht⟩

theorem accepted_solves_exact_target (known target delta : Nat)
    (accepted : leastCompletion known target = .ok delta) :
    known ||| delta = target := by
  obtain ⟨_, _, inside, same⟩ := (accepted_iff known target delta).mp accepted
  rw [same]
  exact mask_completes_target known target inside

theorem accepted_is_in_every_solution (known target delta added : Nat)
    (accepted : leastCompletion known target = .ok delta)
    (solution : known ||| added = target) : delta &&& added = delta := by
  obtain ⟨_, _, _, same⟩ := (accepted_iff known target delta).mp accepted
  rw [same]
  exact mask_gap_is_in_every_solution known target added solution

theorem accepted_bit_exact (known target delta bit : Nat)
    (accepted : leastCompletion known target = .ok delta) :
    delta.testBit bit = true ↔
      target.testBit bit = true ∧ ¬ known.testBit bit = true := by
  obtain ⟨_, _, _, same⟩ := (accepted_iff known target delta).mp accepted
  rw [same]
  exact gap_predicate_exact known target bit

theorem solution_requires_inside (known target added : Nat)
    (solution : known ||| added = target) : known &&& target = known := by
  apply Nat.eq_of_testBit_eq
  intro bit
  have h := congrArg (fun value => value.testBit bit) solution
  cases hk : known.testBit bit <;> cases ht : target.testBit bit <;>
    cases hd : added.testBit bit <;>
      simp [Nat.testBit_and, Nat.testBit_or, hk, ht, hd] at *

theorem excess_rejects_every_additive_solution (known target : Nat)
    (rejected : leastCompletion known target = .error "EXCESS") :
    ¬ ∃ added, known ||| added = target := by
  obtain ⟨_, _, outside⟩ := (excess_error_iff known target).mp rejected
  rintro ⟨added, solution⟩
  exact outside (solution_requires_inside known target added solution)

theorem accepts_iff_bounded_solvable (known target : Nat) :
    (∃ delta, leastCompletion known target = .ok delta) ↔
      known < limit ∧ target < limit ∧ ∃ added, known ||| added = target := by
  constructor
  · rintro ⟨delta, accepted⟩
    obtain ⟨hk, ht, _⟩ := accepted_is_bounded known target delta accepted
    exact ⟨hk, ht, delta, accepted_solves_exact_target known target delta accepted⟩
  · rintro ⟨hk, ht, added, solution⟩
    refine ⟨gapMask known target, (accepted_iff _ _ _).mpr ?_⟩
    exact ⟨hk, ht, solution_requires_inside known target added solution, rfl⟩

/-- Invalid interface range is not mathematical unsatisfiability. -/
theorem range_error_can_have_a_set_solution :
    leastCompletion limit limit = .error "RANGE" ∧ limit ||| 0 = limit := by
  simp [leastCompletion]

/-- Canonical, ascending coordinate list; this is not an occurrence ledger. -/
def coordinates (mask : Nat) : Nabt.ComputedFDE.Support :=
  (List.range width).filter (fun i => mask.testBit i)

theorem coordinates_membership (mask bit : Nat) :
    bit ∈ coordinates mask ↔ bit < width ∧ mask.testBit bit = true := by
  simp [coordinates]

/-- List equality preserves this coordinate order, not just set membership. -/
theorem coordinates_gap_exact (known target : Nat) :
    coordinates (gapMask known target) =
      Nabt.ComputedFDE.gap (fun bit => known.testBit bit) (coordinates target) := by
  simp only [coordinates, Nabt.ComputedFDE.gap, List.filter_filter]
  apply List.filter_congr
  intro bit _
  rw [gap_bit]
  cases known.testBit bit <;> cases target.testBit bit <;> rfl

theorem accepted_owner_gap_exact (known target delta : Nat)
    (accepted : leastCompletion known target = .ok delta) :
    coordinates delta =
      Nabt.ComputedFDE.gap (fun bit => known.testBit bit) (coordinates target) := by
  obtain ⟨_, _, _, same⟩ := (accepted_iff known target delta).mp accepted
  rw [same]
  exact coordinates_gap_exact known target

theorem accepted_owner_sufficient (known target delta : Nat)
    (accepted : leastCompletion known target = .ok delta) :
    Nabt.ComputedFDE.AvailableSupport
      (Nabt.ComputedFDE.extend (fun bit => known.testBit bit) (coordinates delta))
      (coordinates target) := by
  rw [accepted_owner_gap_exact known target delta accepted]
  exact Nabt.ComputedFDE.gap_is_sufficient _ _

theorem accepted_owner_minimal (known target delta : Nat)
    (accepted : leastCompletion known target = .ok delta)
    (added : Nabt.ComputedFDE.Support)
    (sufficient : Nabt.ComputedFDE.AvailableSupport
      (Nabt.ComputedFDE.extend (fun bit => known.testBit bit) added) (coordinates target)) :
    Nabt.ComputedFDE.Subset (coordinates delta) added := by
  rw [accepted_owner_gap_exact known target delta accepted]
  exact (Nabt.ComputedFDE.gap_completion_exact _ _ _).mp sufficient

/-- The owner can fill a support despite known extras; exact-target mode cannot. -/
theorem owner_support_completion_is_not_exact_target_admission :
    leastCompletion 2 1 = .error "EXCESS" ∧
    Nabt.ComputedFDE.AvailableSupport
      (Nabt.ComputedFDE.extend (fun bit => (2 : Nat).testBit bit)
        (Nabt.ComputedFDE.gap (fun bit => (2 : Nat).testBit bit) (coordinates 1)))
      (coordinates 1) := by
  constructor
  · rfl
  · exact Nabt.ComputedFDE.gap_is_sufficient _ _

end Nabt.D30CompletionRefinement
