import Nabt.A116UnpackProof

namespace Nabt.A116UnpackCorrectness
open A116UnpackSemantics A116UnpackProof A116UnpackSource

def bitCount (s : State) : Nat := 7*s.cells.length+s.width
def Ready (count : Nat) (s : State) : Prop := s.width < 7 ∨ s.cells.length = count
def Successful (r : Result) (p : State → Prop) : Prop :=
  match r with
  | .ok s => p s
  | .outsideDomain _ => True
  | .exhausted => True

theorem pop_count (s : State) : (arithmeticMachine.pop s).1.cells.length = s.cells.length+1 := by
  simp [arithmeticMachine]
theorem pop_bit_count (s : State) (activeWidth : 7 ≤ s.width) :
    bitCount (arithmeticMachine.pop s).1 = bitCount s := by
  simp only [bitCount,arithmeticMachine,List.length_append,List.length_singleton]
  omega

theorem while_shape (count : Nat) (s : State) (r : Result)
    (h : While arithmeticMachine count s r) (cap : s.cells.length ≤ count) :
    Successful r (fun final => final.cells.length ≤ count ∧ Ready count final ∧ bitCount final = bitCount s) := by
  induction h with
  | done s stopped =>
    change s.cells.length ≤ count ∧ Ready count s ∧ bitCount s = bitCount s
    refine ⟨cap,?_,rfl⟩
    have hh : ¬ (7 ≤ s.width ∧ s.cells.length < count) := stopped
    unfold Ready
    omega
  | invalid => trivial
  | more s r active good tail ih =>
    have nextcap : (arithmeticMachine.pop s).1.cells.length ≤ count := by
      rw [pop_count];have := active.2;omega
    have next := ih nextcap
    cases r with
    | ok final =>
      change final.cells.length ≤ count ∧ Ready count final ∧ bitCount final = bitCount s
      exact ⟨next.1,next.2.1,next.2.2.trans (pop_bit_count s active.1)⟩
    | outsideDomain _ => trivial
    | exhausted => trivial

theorem loop_shape (count : Nat) (s : State) (bytes : List (Fin 256)) (r : Result)
    (h : Loop arithmeticMachine count s bytes r) (cap : s.cells.length ≤ count) (ready : Ready count s) :
    Successful r (fun final => final.cells.length ≤ count ∧ Ready count final ∧
      bitCount final = bitCount s + 8*bytes.length) := by
  induction h with
  | nil s => exact ⟨cap,ready,by simp⟩
  | invalid => trivial
  | next s mid r b rest head tail ih =>
    have a := while_shape count _ _ head cap
    change mid.cells.length ≤ count ∧ Ready count mid ∧ bitCount mid = bitCount (arithmeticMachine.append s b) at a
    have out := ih a.1 a.2.1
    cases r with
    | ok final =>
      change final.cells.length ≤ count ∧ Ready count final ∧ bitCount final = bitCount s + 8*(b::rest).length
      refine ⟨out.1,out.2.1,?_⟩
      have appendCount : bitCount (arithmeticMachine.append s b) = bitCount s+8 := by
        simp [bitCount,arithmeticMachine,Nat.add_assoc]
      have finalCount := out.2.2
      have midCount := a.2.2.trans appendCount
      simp only [List.length_cons]
      omega
    | outsideDomain _ => trivial
    | exhausted => trivial

theorem loop_cell_range (count : Nat) (s : State) (bytes : List (Fin 256)) (r : Result)
    (h : Loop arithmeticMachine count s bytes r) (safe : ∀ a ∈ s.cells, a < 116) : CellsSafe r := by
  induction h with
  | nil s => exact safe
  | invalid s a b rest head => exact while_cell_range count _ _ head safe
  | next s mid r b rest head tail ih =>
    exact ih (while_cell_range count _ _ head safe)

theorem loop_not_exhausted (count : Nat) (s : State) (bytes : List (Fin 256)) (r : Result)
    (h : Loop arithmeticMachine count s bytes r) : r ≠ .exhausted := by
  induction h with
  | nil => intro h;cases h
  | invalid => intro h;cases h
  | next s mid r b rest head tail ih => exact ih

/-- The body-length equality is an explicit framing premise; Python slicing and
    int.from_bytes have not been proved by the loop theorem. -/
def BodyLength (count : Nat) (bytes : List (Fin 256)) : Prop :=
  bytes.length = (7*count+7)/8

theorem length_supplies_all_bits (count : Nat) (bytes : List (Fin 256))
    (h : BodyLength count bytes) : 7*count ≤ 8*bytes.length := by
  unfold BodyLength at h
  omega

/-- Every successful decode has exactly count valid cells. Every domain error is
    one of the twelve reserved seven-bit values. Exhaustion is impossible. -/
theorem full_payload_contract (count : Nat) (bytes : List (Fin 256))
    (length : BodyLength count bytes) :
    match run (extractedMachine extractedCode) count empty bytes with
    | .ok final => final.cells.length = count ∧ (∀ a ∈ final.cells, a < 116) ∧
        7*count+final.width = 8*bytes.length
    | .outsideDomain a => 116 ≤ a ∧ a < 128
    | .exhausted => False := by
  rw [extracted_machine_exact]
  have loop := full_loop bytes count empty
  have shape := loop_shape count empty bytes _ loop (by simp [empty]) (by simp [Ready,empty])
  have safe := loop_cell_range count empty bytes _ loop (by simp [empty])
  have enough := length_supplies_all_bits count bytes length
  have nofuel := loop_not_exhausted count empty bytes _ loop
  cases result : run arithmeticMachine count empty bytes with
  | ok final =>
    rw [result] at shape safe
    change final.cells.length ≤ count ∧ Ready count final ∧ bitCount final = bitCount empty + 8*bytes.length at shape
    have balance : 7*final.cells.length+final.width = 8*bytes.length := by
      simpa [bitCount,empty] using shape.2.2
    have cap := shape.1
    have ready := shape.2.1
    unfold Ready at ready
    have countExact : final.cells.length = count := by omega
    exact ⟨countExact,safe,by omega⟩
  | outsideDomain a => simpa [result,CellsSafe] using safe
  | exhausted => exact False.elim (nofuel result)

end Nabt.A116UnpackCorrectness
