import Std

/- Closed 21-bit interface, computed from stdin, with no answer table. -/
namespace Nabt.CompletionMask
def width : Nat := 21
def limit : Nat := 2 ^ width
def gapMask (known target : Nat) : Nat := target ^^^ (known &&& target)

theorem gap_bit (known target bit : Nat) :
    (gapMask known target).testBit bit =
      (target.testBit bit && !(known.testBit bit)) := by
  simp only [gapMask, Nat.testBit_xor, Nat.testBit_and]
  cases known.testBit bit <;> cases target.testBit bit <;> rfl

theorem gap_predicate_exact (known target bit : Nat) :
    (gapMask known target).testBit bit = true ↔
      target.testBit bit = true ∧ ¬ known.testBit bit = true := by
  rw [gap_bit]
  cases known.testBit bit <;> cases target.testBit bit <;> decide

theorem mask_completes_target (known target : Nat) (inside : known &&& target = known) :
    known ||| gapMask known target = target := by
  apply Nat.eq_of_testBit_eq
  intro bit
  have h := congrArg (fun value => value.testBit bit) inside
  cases hk : known.testBit bit <;> cases ht : target.testBit bit <;>
    simp [Nat.testBit_and, Nat.testBit_or, gap_bit, hk, ht] at *

theorem mask_gap_is_in_every_solution (known target added : Nat)
    (solution : known ||| added = target) :
    gapMask known target &&& added = gapMask known target := by
  apply Nat.eq_of_testBit_eq
  intro bit
  have h := congrArg (fun value => value.testBit bit) solution
  cases hk : known.testBit bit <;> cases ht : target.testBit bit <;>
    cases hd : added.testBit bit <;>
      simp [Nat.testBit_and, Nat.testBit_or, gap_bit, hk, ht, hd] at *

theorem bounded_target_gives_bounded_gap (known target : Nat) (bounded : target < limit) :
    gapMask known target < limit := by
  exact Nat.xor_lt_two_pow bounded (Nat.and_lt_two_pow known bounded)

def leastCompletion (known target : Nat) : Except String Nat :=
  if known < limit ∧ target < limit then
    if known &&& target = known then .ok (gapMask known target)
    else .error "EXCESS"
  else .error "RANGE"

def answer (line : String) : String :=
  match line.trimAscii.toString.splitOn "\t" with
  | [first, second] =>
    match first.toNat?, second.toNat? with
    | some known, some target =>
      match leastCompletion known target with
      | .ok delta => s!"OK\t{known}\t{target}\t{delta}"
      | .error reason => s!"ERR\t{reason}"
    | _, _ => "ERR\tPARSE"
  | _ => "ERR\tFORMAT"

end Nabt.CompletionMask
