import Nabt.A116UnpackValue

namespace Nabt.A116UnpackDeterminism
open A116UnpackSemantics A116UnpackProof A116UnpackSource

theorem while_deterministic (m : Machine) (count : Nat) (s : State) (a b : Result)
    (left : While m count s a) (right : While m count s b) : a = b := by
  induction left generalizing b with
  | done s stopped =>
    cases right with
    | done => rfl
    | invalid s active bad => exact False.elim (stopped active)
    | more s r active good tail => exact False.elim (stopped active)
  | invalid s active bad =>
    cases right with
    | done s stopped => exact False.elim (stopped active)
    | invalid => rfl
    | more s r active good tail => exact False.elim (bad good)
  | more s a active good tail ih =>
    cases right with
    | done s stopped => exact False.elim (stopped active)
    | invalid s active bad => exact False.elim (bad good)
    | more s b active good other => exact ih b other

theorem loop_deterministic (m : Machine) (count : Nat) (s : State)
    (bytes : List (Fin 256)) (a b : Result)
    (left : Loop m count s bytes a) (right : Loop m count s bytes b) : a = b := by
  induction left generalizing b with
  | nil => cases right; rfl
  | invalid s a byte rest head =>
    cases right with
    | invalid s other byte rest right => exact while_deterministic m count _ _ _ head right
    | next s mid r byte rest other tail =>
      have impossible := while_deterministic m count _ _ _ head other
      cases impossible
  | next s mid a byte rest head tail ih =>
    cases right with
    | invalid s other byte rest otherHead =>
      have impossible := while_deterministic m count _ _ _ head otherHead
      cases impossible
    | next s other b byte rest otherHead otherTail =>
      have equal := while_deterministic m count _ _ _ head otherHead
      have stateEqual : mid = other := Result.ok.inj equal
      subst other
      exact ih b otherTail

/-- The relational source-loop semantics has no extra successful/error trace
    beyond the total extracted interpreter. This is not CPython semantics. -/
theorem every_extracted_loop_trace (count : Nat) (bytes : List (Fin 256)) (r : Result)
    (trace : Loop (extractedMachine extractedCode) count empty bytes r) :
    r = run (extractedMachine extractedCode) count empty bytes :=
  loop_deterministic _ count empty bytes r _ trace (extracted_actual_loop bytes count)

end Nabt.A116UnpackDeterminism
