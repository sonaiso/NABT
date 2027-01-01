import Nabt.A116UnpackCorrectness

namespace Nabt.A116UnpackValue
open A116UnpackSemantics A116UnpackProof A116UnpackCorrectness A116UnpackSource

def cellsValue (xs : List Nat) : Nat := xs.foldl (fun n a => n*128+a) 0
def value (s : State) : Nat := cellsValue s.cells * 2^s.width + s.buffer
def Bounded (s : State) : Prop := s.buffer < 2^s.width

theorem cells_append (xs : List Nat) (a : Nat) :
    cellsValue (xs++[a]) = cellsValue xs*128+a := by
  simp [cellsValue,List.foldl_append]

theorem appended_bounded (s : State) (b : Fin 256) (hb : Bounded s) :
    Bounded (arithmeticMachine.append s b) := by
  change s.buffer*256+b.val < 2^(s.width+8)
  have hp : 2^(s.width+8) = 2^s.width*256 := by simp [Nat.pow_add]
  rw [hp]
  have := b.isLt
  unfold Bounded at hb
  omega

theorem appended_value (s : State) (b : Fin 256) :
    value (arithmeticMachine.append s b) = value s*256+b.val := by
  simp [value,arithmeticMachine,Nat.pow_add,Nat.add_mul,Nat.mul_assoc,Nat.add_assoc]

theorem pop_bounded (s : State) : Bounded (arithmeticMachine.pop s).1 :=
  Nat.mod_lt _ (Nat.two_pow_pos _)

theorem quotient_seven_bound (s : State) (hb : Bounded s) (hw : 7 ≤ s.width) :
    s.buffer / 2^(s.width-7) < 128 := by
  have hwidth : s.width = (s.width-7)+7 := by omega
  have hp : 2^s.width = 2^(s.width-7)*128 := by rw [hwidth];simp [Nat.pow_add]
  apply (Nat.div_lt_iff_lt_mul (Nat.two_pow_pos _)).mpr
  unfold Bounded at hb
  simpa [hp,Nat.mul_comm] using hb

theorem pop_value (s : State) (hb : Bounded s) (hw : 7 ≤ s.width) :
    value (arithmeticMachine.pop s).1 = value s := by
  have hq := quotient_seven_bound s hb hw
  have hwidth : s.width = (s.width-7)+7 := by omega
  have hp : 2^s.width = 2^(s.width-7)*128 := by rw [hwidth];simp [Nat.pow_add]
  change cellsValue (s.cells++[(s.buffer / 2^(s.width-7))%128])*2^(s.width-7)+
      s.buffer%2^(s.width-7) = cellsValue s.cells*2^s.width+s.buffer
  rw [Nat.mod_eq_of_lt hq,cells_append]
  have hd := Nat.mod_add_div s.buffer (2^(s.width-7))
  calc
    _ = cellsValue s.cells*2^s.width +
        (s.buffer%2^(s.width-7)+2^(s.width-7)*(s.buffer/2^(s.width-7))) := by
          rw [hp]
          simp only [Nat.add_mul]
          ac_rfl
    _ = _ := by rw [hd]

theorem while_value (count : Nat) (s : State) (r : Result)
    (h : While arithmeticMachine count s r) (bound : Bounded s) :
    Successful r (fun final => Bounded final ∧ value final = value s) := by
  induction h with
  | done => exact ⟨bound,rfl⟩
  | invalid => trivial
  | more s r active good tail ih =>
    have next := ih (pop_bounded s)
    cases r with
    | ok final => exact ⟨next.1,next.2.trans (pop_value s bound active.1)⟩
    | outsideDomain _ => trivial
    | exhausted => trivial

def bytesValue (bytes : List (Fin 256)) (seed : Nat) : Nat :=
  bytes.foldl (fun n b => n*256+b.val) seed

theorem loop_value (count : Nat) (s : State) (bytes : List (Fin 256)) (r : Result)
    (h : Loop arithmeticMachine count s bytes r) (bound : Bounded s) :
    Successful r (fun final => Bounded final ∧ value final = bytesValue bytes (value s)) := by
  induction h with
  | nil => exact ⟨bound,rfl⟩
  | invalid => trivial
  | next s mid r b rest head tail ih =>
    have step := while_value count _ _ head (appended_bounded s b bound)
    have next := ih step.1
    cases r with
    | ok final =>
      refine ⟨next.1,?_⟩
      have equality := step.2.trans (appended_value s b)
      simpa only [bytesValue,List.foldl_cons,equality] using next.2
    | outsideDomain _ => trivial
    | exhausted => trivial

/-- All successful source-loop decodes preserve the complete ordered payload
    as decoded seven-bit cells plus the retained low bits; length retains zeros. -/
theorem extracted_preserves_payload_value (bytes : List (Fin 256)) (count : Nat) :
    Successful (run (extractedMachine extractedCode) count empty bytes)
      (fun final => Bounded final ∧ value final = bytesValue bytes 0) := by
  rw [extracted_machine_exact]
  have h := loop_value count empty bytes _ (full_loop bytes count empty) (by simp [Bounded,empty])
  exact h

end Nabt.A116UnpackValue
