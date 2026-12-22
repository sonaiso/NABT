import Init
namespace QatrPaths
/- A direct witness is either present or unknown. Contradictions are screened
   independently before composing paths. No linguistic parsing is postulated. -/
inductive State where
  | yes | no | openQ
  deriving DecidableEq, Repr
def choices : State → List Bool
  | .yes => [true] | .no => [false] | .openQ => [false, true]
def combine (both : Bool) (a b : State) : State :=
  if both then
    if a == .no || b == .no then .no else if a == .yes && b == .yes then .yes else .openQ
  else
    if a == .yes || b == .yes then .yes else if a == .no && b == .no then .no else .openQ
def possible (both : Bool) (a b : State) (z : Bool) : Bool :=
  (choices a).any fun x => (choices b).any fun y => (if both then x && y else x || y) == z
theorem exact (both : Bool) (a b : State) (z : Bool) :
    z ∈ choices (combine both a b) ↔ possible both a b z = true := by
  cases both <;> cases a <;> cases b <;> cases z <;> decide
theorem alternate_unknown : combine false .no .openQ = .openQ := rfl
theorem sufficient_alone (x : State) : combine false .yes x = .yes := by cases x <;> rfl
theorem necessary_unknown : combine true .yes .openQ = .openQ := rfl
theorem blocking_alone (x : State) : combine true .no x = .no := by cases x <;> rfl
theorem restoring_alternative : combine false .no .yes = .yes ∧
   combine false .no .openQ = .openQ ∧ combine false .no .no = .no := by decide
theorem learn_local (f : Bool → Bool → Bool)
    (a : f false false = false) (b : f false true = true)
    (c : f true false = true) (d : f true true = false) (n x : Bool) :
    f n x = (n ^^ x) := by
  cases n <;> cases x <;> simp [a,b,c,d]
end QatrPaths
