import Nabt.A116DigitUnique
import Nabt.A116PackingPython

namespace Nabt.A116Roundtrip
open A116UnpackValue A116UnpackCorrectness

/-- The actual extracted packing loop and its existing padding expression. -/
def packed (xs : List (Fin 116)) : List Nat :=
  A116PackingPythonSemantics.finish A116PackingPythonSource.extractedCode
    (A116Packing.run (A116PackingPythonSemantics.executeOnce A116PackingPythonSource.extractedCode)
      A116Packing.empty xs)

def packState (xs : List (Fin 116)) : A116Packing.Stream :=
  A116Packing.run A116Packing.arithmeticStep A116Packing.empty xs

theorem packed_arithmetic (xs : List (Fin 116)) :
    packed xs = A116PackingPython.arithmeticFinish (packState xs) :=
  A116PackingPython.python_payload_refines xs

theorem pack_state_valid (xs : List (Fin 116)) : A116Packing.Valid (packState xs) :=
  A116Packing.run_valid xs A116Packing.empty A116Packing.empty_valid

theorem pack_state_count (xs : List (Fin 116)) :
    8*(packState xs).bytes.length+(packState xs).width = 7*xs.length := by
  have h := A116Packing.arithmetic_count_run xs A116Packing.empty
  simpa [A116Packing.bitCount,A116Packing.empty,packState] using h

theorem pack_state_value (xs : List (Fin 116)) :
    A116Packing.streamValue (packState xs) = cellsValue (xs.map Fin.val) := by
  have h := A116Packing.arithmetic_value_run xs A116Packing.empty
  simpa [packState,A116Packing.streamValue,A116Packing.empty,A116Packing.byteValue,
    A116Packing.cellValue,cellsValue,List.foldl_map] using h

/-- Conversion uses the existing proved byte bound; it does not truncate. -/
def typedBytes (bs : List Nat) (safe : ∀ a ∈ bs, a < 256) : List (Fin 256) :=
  match bs with
  | [] => []
  | a::rest => ⟨a,safe a (by simp)⟩ :: typedBytes rest (fun b hb => safe b (by simp [hb]))

theorem typed_bytes_values (bs : List Nat) (safe : ∀ a ∈ bs, a < 256) :
    (typedBytes bs safe).map Fin.val = bs := by
  induction bs with
  | nil => rfl
  | cons a rest ih => simp [typedBytes,ih]

theorem typed_bytes_length (bs : List Nat) (safe : ∀ a ∈ bs, a < 256) :
    (typedBytes bs safe).length = bs.length := by
  have h := congrArg List.length (typed_bytes_values bs safe)
  simpa using h

theorem typed_bytes_fold (bs : List Nat) (safe : ∀ a ∈ bs, a < 256) (seed : Nat) :
    bytesValue (typedBytes bs safe) seed = bs.foldl (fun n a => n*256+a) seed := by
  have h := congrArg (fun ns : List Nat => ns.foldl (fun n a => n*256+a) seed)
    (typed_bytes_values bs safe)
  simpa [bytesValue,List.foldl_map] using h

theorem packed_safe (xs : List (Fin 116)) : ∀ a ∈ packed xs, a < 256 :=
  A116PackingPython.payload_bytes_valid xs

def packedBytes (xs : List (Fin 116)) : List (Fin 256) :=
  typedBytes (packed xs) (packed_safe xs)

def paddingBits (xs : List (Fin 116)) : Nat :=
  if (packState xs).width = 0 then 0 else 8-(packState xs).width

theorem padding_bits_bound (xs : List (Fin 116)) : paddingBits xs < 8 := by
  have h := (pack_state_valid xs).1
  unfold paddingBits
  split <;> omega

theorem packed_bit_count (xs : List (Fin 116)) :
    8*(packedBytes xs).length = 7*xs.length+paddingBits xs := by
  have total := pack_state_count xs
  have width := (pack_state_valid xs).1
  unfold packedBytes
  rw [typed_bytes_length,packed_arithmetic]
  unfold A116PackingPython.arithmeticFinish paddingBits
  by_cases h : (packState xs).width = 0
  · simp only [ite_eq_left h]
    omega
  · simp only [ite_eq_right h,List.length_append,List.length_singleton]
    omega

theorem packed_length (xs : List (Fin 116)) : BodyLength xs.length (packedBytes xs) := by
  have count := packed_bit_count xs
  have padding := padding_bits_bound xs
  unfold BodyLength
  omega

theorem packed_numeric_value (xs : List (Fin 116)) :
    bytesValue (packedBytes xs) 0 = cellsValue (xs.map Fin.val)*2^(paddingBits xs) := by
  have correct := pack_state_value xs
  have bounded := (pack_state_valid xs).2
  have width := (pack_state_valid xs).1
  unfold packedBytes
  rw [typed_bytes_fold,packed_arithmetic]
  change A116Packing.byteValue (A116PackingPython.arithmeticFinish (packState xs)) = _
  unfold A116PackingPython.arithmeticFinish paddingBits
  split
  · rename_i zero
    have bufferZero : (packState xs).buffer = 0 := by
      rw [zero] at bounded
      simp only [Nat.pow_zero] at bounded
      omega
    simpa [A116Packing.streamValue,zero,bufferZero] using correct
  · rename_i nonzero
    rw [A116Packing.byteValue_append]
    have sum : (packState xs).width + (8-(packState xs).width) = 8 := by omega
    have power : 2^(packState xs).width * 2^(8-(packState xs).width) = 256 := by
      rw [← Nat.pow_add,sum]
    rw [← correct]
    unfold A116Packing.streamValue
    simp only [Nat.add_mul,Nat.mul_assoc,power]

end Nabt.A116Roundtrip
