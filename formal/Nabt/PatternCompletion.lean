import Std

/- Additive completion of a declared target predicate. No lexical existence or
   meaning is inferred; the target C is an explicit input to the contract. -/
namespace Nabt.PatternCompletion

def Delta {α : Sort u} (A C : α → Prop) (x : α) : Prop := C x ∧ ¬ A x

def AdditiveSolution {α : Sort u} (A C D : α → Prop) : Prop :=
  ∀ x, (A x ∨ D x) ↔ C x

theorem delta_completes_known_target {α : Sort u} (A C : α → Prop)
    (inside : ∀ x, A x → C x) : AdditiveSolution A C (Delta A C) := by
  classical
  intro x
  constructor
  · intro h
    cases h with
    | inl old => exact inside x old
    | inr added => exact added.1
  · intro target
    by_cases present : A x
    · exact Or.inl present
    · exact Or.inr ⟨target, present⟩

theorem delta_is_in_every_additive_solution {α : Sort u} (A C D : α → Prop)
    (solution : AdditiveSolution A C D) : ∀ x, Delta A C x → D x := by
  intro x gap
  cases (solution x).mpr gap.1 with
  | inl old => exact False.elim (gap.2 old)
  | inr added => exact added

theorem excess_prevents_any_additive_solution {α : Sort u} (A C : α → Prop)
    (excess : ∃ x, A x ∧ ¬ C x) : ¬ ∃ D, AdditiveSolution A C D := by
  rintro ⟨D, solution⟩
  obtain ⟨x, present, outside⟩ := excess
  exact outside ((solution x).mp (Or.inl present))

end Nabt.PatternCompletion
