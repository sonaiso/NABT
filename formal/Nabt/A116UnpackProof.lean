import Nabt.A116UnpackSource

namespace Nabt.A116UnpackProof
open A116PackingPythonSemantics A116UnpackSemantics A116UnpackSource

theorem extracted_append_exact (s : State) (byte : Fin 256) :
    (extractedMachine extractedCode).append s byte = arithmeticMachine.append s byte := by
  change ⟨(s.buffer <<< 8) ||| byte.val,s.width+8,s.cells⟩ =
    (⟨s.buffer*256+byte.val,s.width+8,s.cells⟩ : State)
  rw [← Nat.shiftLeft_add_eq_or_of_lt (show byte.val < 2 ^ 8 from byte.isLt),Nat.shiftLeft_eq]

theorem mask_seven (n : Nat) : n &&& 127 = n % 128 := by
  simpa using A116Packing.low_bits_are_remainder n 7

theorem extracted_pop_exact (s : State) :
    (extractedMachine extractedCode).pop s = arithmeticMachine.pop s := by
  change ((⟨s.buffer &&& ((1 <<< (s.width-7))-1),s.width-7,
    s.cells ++ [(s.buffer >>> (s.width-7)) &&& 127]⟩ : State),
    (s.buffer >>> (s.width-7)) &&& 127) = _
  rw [A116Packing.low_bits_are_remainder,A116Packing.high_bits_are_quotient,mask_seven]
  rfl

theorem extracted_machine_exact : extractedMachine extractedCode = arithmeticMachine := by
  have ha : (extractedMachine extractedCode).append = arithmeticMachine.append := by
    funext s a; exact extracted_append_exact s a
  have hp : (extractedMachine extractedCode).pop = arithmeticMachine.pop := by
    funext s; exact extracted_pop_exact s
  cases he : extractedMachine extractedCode with
  | mk threshold append pop =>
    have ht : threshold = 7 := by simpa [extractedMachine,extractedCode] using congrArg Machine.threshold he.symm
    simp only [he] at ha hp
    subst threshold
    change Machine.mk 7 append pop = arithmeticMachine
    rw [ha,hp]
    rfl

/-- Source-derived machine refines arithmetic for every finite byte payload and
    declared count, including the validate_cell error. No inverse is assumed. -/
theorem extracted_payload_refines (bytes : List (Fin 256)) (count : Nat) :
    run (extractedMachine extractedCode) count empty bytes =
      run arithmeticMachine count empty bytes := by rw [extracted_machine_exact]

/-- Fuel is sufficient for the real decreasing-width while, for arbitrary Nat
    buffers and widths. This removes the artificial exhausted branch. -/
theorem drain_while (fuel count : Nat) (s : State) (enough : s.width < fuel) :
    While arithmeticMachine count s (drain arithmeticMachine count fuel s) := by
  induction fuel generalizing s with
  | zero => omega
  | succ fuel ih =>
    by_cases act : active arithmeticMachine count s
    · by_cases good : (arithmeticMachine.pop s).2 < 116
      · simp only [drain,ite_eq_left act,ite_eq_left good]
        apply While.more s _ act good
        apply ih
        have hw : 7 ≤ s.width := act.1
        change s.width - 7 < fuel
        omega
      · simpa only [drain,ite_eq_left act,ite_eq_right good] using While.invalid s act good
    · simpa only [drain,ite_eq_right act] using While.done s act

theorem while_not_exhausted (count : Nat) (s : State) (r : Result)
    (h : While arithmeticMachine count s r) : r ≠ .exhausted := by
  induction h with
  | done => intro h; cases h
  | invalid => intro h; cases h
  | more s result h good tail ih => exact ih

def CellsSafe (r : Result) : Prop :=
  match r with
  | .ok final => ∀ a ∈ final.cells, a < 116
  | .outsideDomain a => 116 ≤ a ∧ a < 128
  | .exhausted => False

theorem while_cell_range (count : Nat) (s : State) (r : Result)
    (h : While arithmeticMachine count s r) (safe : ∀ a ∈ s.cells, a < 116) :
    CellsSafe r := by
  induction h with
  | done s _ => exact safe
  | invalid s _ bad =>
    constructor
    · omega
    · exact Nat.mod_lt _ (by decide)
  | more s result act good tail ih =>
    apply ih
    intro a ha
    change a ∈ s.cells ++ [(s.buffer / 2 ^ (s.width-7)) % 128] at ha
    rcases List.mem_append.mp ha with old | new
    · exact safe a old
    · simp only [List.mem_singleton] at new
      subst a
      exact good

theorem full_loop (bytes : List (Fin 256)) (count : Nat) (s : State) :
    Loop arithmeticMachine count s bytes (run arithmeticMachine count s bytes) := by
  induction bytes generalizing s with
  | nil => exact Loop.nil s
  | cons b rest ih =>
    have step := drain_while ((arithmeticMachine.append s b).width+1) count
      (arithmeticMachine.append s b) (by omega)
    cases eq : drain arithmeticMachine count ((arithmeticMachine.append s b).width+1)
        (arithmeticMachine.append s b) with
    | ok final =>
      simpa only [run,eq] using Loop.next s final _ b rest (eq ▸ step) (ih final)
    | outsideDomain a =>
      simpa only [run,eq] using Loop.invalid s a b rest (eq ▸ step)
    | exhausted =>
      exact False.elim (while_not_exhausted count _ _ step eq)

theorem extracted_actual_loop (bytes : List (Fin 256)) (count : Nat) :
    Loop (extractedMachine extractedCode) count empty bytes
      (run (extractedMachine extractedCode) count empty bytes) := by
  rw [extracted_machine_exact]
  exact full_loop bytes count empty

end Nabt.A116UnpackProof
