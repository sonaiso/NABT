import Std
namespace NabtRootRecoveryScope
inductive Premise where
 | lexical | template | transformation | context
 deriving DecidableEq, Repr
def premises : List Premise := [.lexical,.template,.transformation,.context]
def Ready (s : Premise → Prop) : Prop := ∀ p, p ∈ premises → s p
theorem premise_complete (p : Premise) : p ∈ premises := by cases p <;> decide
theorem ready_iff_all (s : Premise → Prop) : Ready s ↔ ∀ p, s p := by
 constructor
 · intro h p; exact h p (premise_complete p)
 · intro h p _; exact h p
theorem no_bypass (s : Premise → Prop) (p : Premise) (h : ¬ s p) : ¬ Ready s := by
 intro r; exact h (r p (premise_complete p))
theorem no_weaker (p : Premise) :
    (∀ q, q ≠ p → (fun j => j ≠ p) q) ∧ ¬ Ready (fun j => j ≠ p) := by
 constructor
 · intro q h; exact h
 · exact no_bypass _ p (by simp)
structure Edit where
 left : List Nat
 removed : List Nat
 inserted : List Nat
 right : List Nat
 deriving DecidableEq, Repr
def source (e : Edit) := e.left ++ e.removed ++ e.right
def target (e : Edit) := e.left ++ e.inserted ++ e.right
def invert (e : Edit) : Edit := ⟨e.left,e.inserted,e.removed,e.right⟩
theorem recover_source (e : Edit) : target (invert e) = source e := rfl
theorem recover_target (e : Edit) : source (invert e) = target e := rfl
theorem invert_involutive (e : Edit) : invert (invert e) = e := by cases e <;> rfl
theorem surface_not_injective :
    ∃ e₁ e₂ : Edit, target e₁ = target e₂ ∧ source e₁ ≠ source e₂ := by
 refine ⟨⟨[1602],[1608],[1575],[1604]⟩,⟨[1602],[1610],[1575],[1604]⟩,?_,?_⟩
 · rfl
 · decide
-- Four independent abstract premises, not an exhaustive Arabic grammar.
end NabtRootRecoveryScope
