import Init

namespace Audit
/- All four predictions are proposals only. -/
inductive Proposal where
  | sufficient | incomplete | blocked | tie
  deriving DecidableEq
open Proposal

def guarded (old new : Proposal) : Proposal :=
  if new = sufficient then old else new

theorem two_votes (old new : Proposal) :
    guarded old new = sufficient ↔ old = sufficient ∧ new = sufficient := by
  cases old <;> cases new <;> decide

def falsePositive (prediction gold : Proposal) : Nat :=
  if prediction = sufficient ∧ gold ≠ sufficient then 1 else 0

theorem cannot_add_false_sufficiency (old new gold : Proposal) :
    falsePositive (guarded old new) gold ≤ falsePositive old gold := by
  cases old <;> cases new <;> cases gold <;> decide

def hits : List (Proposal × Proposal × Proposal) → Nat
  | [] => 0
  | (old, new, gold) :: xs => falsePositive (guarded old new) gold + hits xs

def before : List (Proposal × Proposal × Proposal) → Nat
  | [] => 0
  | (old, _, gold) :: xs => falsePositive old gold + before xs

theorem false_sufficient_bound (xs : List (Proposal × Proposal × Proposal)) :
    hits xs ≤ before xs := by
  induction xs with
  | nil => exact Nat.le_refl 0
  | cons t xs ih =>
    rcases t with ⟨a,b,c⟩
    exact Nat.add_le_add (cannot_add_false_sufficiency a b c) ih

/- Accuracy depends on external labels. Keeping the update, signs, and
   predictions fixed, two held-out gold labels reverse the comparison. -/
def correct (p gold : Bool) : Nat := if p = gold then 1 else 0

theorem score_cannot_decide {M : Type} (m : M) :
    ¬ ∃ rule : M → Bool, ∀ gold : Bool,
      (rule m = true ↔ correct false gold < correct true gold) := by
  rintro ⟨f, hf⟩
  have pos : f m = true := (hf true).mpr (by decide)
  have neg : ¬ correct false false < correct true false := by decide
  exact neg ((hf false).mp pos)

def hit (p gold : Proposal) : Nat := if p = gold then 1 else 0

/-- Across two items, one false grant disappears while the other item loses
    a correct answer. Neither of the new answers is correct. -/
theorem fewer_false_grants_can_hurt_accuracy :
    falsePositive (guarded sufficient blocked) incomplete +
      falsePositive (guarded sufficient blocked) sufficient <
        falsePositive sufficient incomplete + falsePositive sufficient sufficient ∧
    hit (guarded sufficient blocked) incomplete + hit (guarded sufficient blocked) sufficient <
        hit sufficient incomplete + hit sufficient sufficient := by decide
end Audit
#print axioms Audit.two_votes
#print axioms Audit.false_sufficient_bound
#print axioms Audit.score_cannot_decide
#print axioms Audit.fewer_false_grants_can_hurt_accuracy
