import Init

/-! An observation at a given query includes the justification and live
alternatives. A state transform is tested against sequences of interventions.
No assumption of injectivity, finiteness, or full language coverage. -/
namespace Recovery116
structure View (J W A : Type) where
  judgment : J
  support : W
  alternatives : A

variable {S T C J W A : Type}
def replay (step : S → C → S) (s : S) (commands : List C) : S :=
  commands.foldl step s

variable (step : S → C → S) (step' : T → C → T)
         (view : S → View J W A) (view' : T → View J W A) (learn : S → T)

/-- Simulation of each change plus preservation at each state suffices
to retain all three components for arbitrary finite changes. -/
theorem after_changes
    (commutes : ∀ s c, learn (step s c) = step' (learn s) c)
    (preserves : ∀ s, view' (learn s) = view s) (s : S) (cs : List C) :
    view' (replay step' (learn s) cs) = view (replay step s cs) := by
  induction cs generalizing s with
  | nil => exact preserves s
  | cons c cs ih =>
    change view' (replay step' (step' (learn s) c) cs) = view (replay step (step s c) cs)
    rw [← commutes]
    exact ih (step s c)

/-- Any distinguishing intervention rules out merging these two states
under a transform satisfying the two hypotheses. -/
theorem keep_distinct
    (commutes : ∀ s c, learn (step s c) = step' (learn s) c)
    (preserves : ∀ s, view' (learn s) = view s) {x y : S}
    (cs : List C) (diff : view (replay step x cs) ≠ view (replay step y cs)) :
    learn x ≠ learn y := by
  intro h
  apply diff
  rw [← after_changes step step' view view' learn commutes preserves x cs,
      ← after_changes step step' view view' learn commutes preserves y cs, h]

theorem exact_iff (x y : View J W A) : x = y ↔
    x.judgment = y.judgment ∧ x.support = y.support ∧ x.alternatives = y.alternatives := by
  constructor
  · intro h
    subst y
    exact ⟨rfl,rfl,rfl⟩
  · cases x
    cases y
    rintro ⟨rfl,rfl,rfl⟩
    rfl

example : ∃ x y : View Bool (List Nat) (List Nat),
    x.judgment = y.judgment ∧ x.support = y.support ∧ x ≠ y :=
  ⟨⟨true,[0],[1,2]⟩, ⟨true,[0],[1]⟩, rfl, rfl, by
    intro h
    have k := congrArg View.alternatives h
    exact (by decide : ([1,2] : List Nat) ≠ [1]) k⟩
end Recovery116
