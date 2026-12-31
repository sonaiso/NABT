import Init

/-!
A two-by-two contrast for question and answer compatibility.

Each question and each candidate is held fixed across the two cells that
share it. An integer score is accepted precisely when it reaches a common
threshold. The negative result applies to *separable final scores*.
It places no restriction on a joint encoder that already computes a
question-dependent feature of the candidate.

The constructive result assumes that the question-demand encoder and
the answer-type encoder agree on the intended pairs and distinguish the
two types. This is a hypothesis, not an assertion about any trained model.
-/
namespace Ifada.Additive

variable {Q A T : Type} {q₀ q₁ : Q} {a₀ a₁ : A} {τ : Int}

def Diagonal (s : Q → A → Int) (τ : Int) (q₀ q₁ : Q) (a₀ a₁ : A) : Prop :=
  τ ≤ s q₀ a₀ ∧ τ ≤ s q₁ a₁ ∧ s q₀ a₁ < τ ∧ s q₁ a₀ < τ

/-- Two accepted pairs and two cross rejections force a strict sum difference. -/
theorem diagonal_gap {s : Q → A → Int} (h : Diagonal s τ q₀ q₁ a₀ a₁) :
    s q₀ a₁ + s q₁ a₀ + 2 ≤ s q₀ a₀ + s q₁ a₁ := by
  obtain ⟨h₀,h₁,h₂,h₃⟩ := h
  omega

def separate (f : Q → Int) (g : A → Int) (q : Q) (a : A) : Int :=
  f q + g a

theorem equal_sums (f : Q → Int) (g : A → Int) (x y : Q) (u v : A) :
    separate f g x u + separate f g y v =
    separate f g x v + separate f g y u := by
  unfold separate
  omega

theorem no_separate_diagonal (f : Q → Int) (g : A → Int) (t : Int)
    (x y : Q) (u v : A) : ¬ Diagonal (separate f g) t x y u v := by
  intro h
  have gap := diagonal_gap h
  rw [equal_sums f g x y u v] at gap
  omega

variable [DecidableEq T]

def matchScore (need : Q → T) (kind : A → T) (q : Q) (a : A) : Int :=
  if need q = kind a then 1 else 0

theorem match_accepts (need : Q → T) (kind : A → T) (q : Q) (a : A) :
    1 ≤ matchScore need kind q a ↔ need q = kind a := by
  unfold matchScore
  split <;> simp_all

theorem match_rejects (need : Q → T) (kind : A → T) (q : Q) (a : A) :
    matchScore need kind q a < 1 ↔ need q ≠ kind a := by
  unfold matchScore
  split <;> simp_all

/-- Alignment on the two correct pairs and separation of their types are
jointly necessary and sufficient at threshold 1. -/
theorem match_diagonal_iff (need : Q → T) (kind : A → T) :
    Diagonal (matchScore need kind) 1 q₀ q₁ a₀ a₁ ↔
    need q₀ = kind a₀ ∧ need q₁ = kind a₁ ∧ need q₀ ≠ need q₁ := by
  simp only [Diagonal, match_accepts, match_rejects]
  constructor
  · rintro ⟨h₀,h₁,h₂,_⟩
    exact ⟨h₀,h₁,fun heq => h₂ (heq.trans h₁)⟩
  · rintro ⟨h₀,h₁,hd⟩
    exact ⟨h₀,h₁,fun h => hd (h.trans h₁.symm),
                   fun h => hd (h₀.trans h.symm)⟩

/-- Success also implies distinct answer types. -/
theorem answer_types_differ {need : Q → T} {kind : A → T}
    (h : Diagonal (matchScore need kind) 1 q₀ q₁ a₀ a₁) :
    kind a₀ ≠ kind a₁ := by
  obtain ⟨h₀,h₁,hd⟩ := (match_diagonal_iff need kind).mp h
  exact fun heq => hd (h₀.trans (heq.trans h₁.symm))

/-- Even two injective encoders can use incompatible labels. -/
theorem disagreement_example :
    ¬ Diagonal (matchScore (fun b : Bool => b) Bool.not) 1 false true false true := by
  rw [match_diagonal_iff]
  decide

theorem alignment_example :
    Diagonal (matchScore (fun b : Bool => b) (fun b => b)) 1 false true false true := by
  rw [match_diagonal_iff]
  decide

#print axioms diagonal_gap
#print axioms equal_sums
#print axioms no_separate_diagonal
#print axioms match_accepts
#print axioms match_rejects
#print axioms match_diagonal_iff
#print axioms answer_types_differ
#print axioms disagreement_example
#print axioms alignment_example

end Ifada.Additive
