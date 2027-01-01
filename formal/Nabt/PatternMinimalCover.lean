import Nabt.PatternDictionary

namespace Nabt.PatternDictionary

/-- The subset relation on natural-number masks respects numeric order. -/
theorem subset_mask_le {a b : Nat} (h : SubsetMask a b) : a ≤ b := by
  have hab : a &&& b ≤ b := Nat.and_le_right
  rw [h] at hab
  exact hab

/-- Every enumerated gap contains an inclusion-minimal enumerated gap. -/
theorem every_gap_covers_a_minimal (ds : List Nat) (d : Nat) (hd : d ∈ ds) :
    ∃ m ∈ minimalGaps ds, SubsetMask m d := by
  classical
  induction d using Nat.strongRecOn with
  | ind d ih =>
    by_cases hm : d ∈ minimalGaps ds
    · exact ⟨d, hm, by simp [SubsetMask]⟩
    · have hn : ¬ (∀ e ∈ ds, ¬ (SubsetMask e d ∧ e ≠ d)) := by
        intro hall
        exact hm ((minimal_gap_iff ds d).mpr ⟨hd, hall⟩)
      simp only [Classical.not_forall, Classical.not_not] at hn
      obtain ⟨e, he, hsub, hne⟩ := hn
      have hlt : e < d := Nat.lt_of_le_of_ne (subset_mask_le hsub) hne
      obtain ⟨m, hmin, hme⟩ := ih e hlt he
      exact ⟨m, hmin, subset_trans hme hsub⟩

theorem minimal_gaps_nonempty_iff (ds : List Nat) :
    minimalGaps ds ≠ [] ↔ ds ≠ [] := by
  constructor
  · intro h hd
    subst ds
    exact h rfl
  · intro h
    obtain ⟨d, hd⟩ := List.exists_mem_of_ne_nil ds h
    obtain ⟨m, hm, _⟩ := every_gap_covers_a_minimal ds d hd
    exact List.ne_nil_of_mem hm

/-- The returned antichain covers every candidate's required information. -/
theorem every_candidate_has_a_minimal_addition {catalogue : List Nat}
    {known forbidden target : Nat} (ht : target ∈ candidates catalogue known forbidden) :
    ∃ m ∈ minimalAdditions catalogue known forbidden,
      SubsetMask m (Nabt.CompletionMask.gapMask known target) := by
  exact every_gap_covers_a_minimal _ _ (List.mem_map.mpr ⟨target, ht, rfl⟩)

/-- Any exact completion to a catalogue candidate contains a returned minimum. -/
theorem every_exact_candidate_solution_covers_minimal {catalogue : List Nat}
    {known forbidden target added : Nat}
    (ht : target ∈ candidates catalogue known forbidden)
    (hs : known ||| added = target) :
    ∃ m ∈ minimalAdditions catalogue known forbidden, SubsetMask m added := by
  obtain ⟨m, hm, hgap⟩ := every_candidate_has_a_minimal_addition ht
  exact ⟨m, hm, subset_trans hgap (candidate_delta_minimal_for_target ht hs)⟩

end Nabt.PatternDictionary
