import Nabt.A116PackedPayload

namespace Nabt.A116Roundtrip
open A116UnpackSemantics A116UnpackProof A116UnpackCorrectness A116UnpackValue A116UnpackDeterminism A116UnpackSource

/-- First identify the proof-only total decode by value and digit uniqueness.
    No checked success or desired inverse is a hypothesis. -/
theorem unchecked_roundtrip (xs : List (Fin 116)) :
    uRun xs.length empty (packedBytes xs) = ⟨0,paddingBits xs,xs.map Fin.val⟩ := by
  let final := uRun xs.length empty (packedBytes xs)
  have trace := uloop_total xs.length empty (packedBytes xs)
  have props := uloop_preserves xs.length empty (packedBytes xs) final trace
    (by simp [Good,Bounded,empty]) (by simp [Ready,empty])
  have length := packed_length xs
  have enough := length_supplies_all_bits xs.length (packedBytes xs) length
  have balance : 7*final.cells.length+final.width = 8*(packedBytes xs).length := by
    simpa [bitCount,empty] using props.2.2.1
  have cap := props.1.2.1
  have ready := props.2.1
  unfold Ready at ready
  have count : final.cells.length = xs.length := by omega
  have paddingCount := packed_bit_count xs
  have width : final.width = paddingBits xs := by omega
  have savedValue : value final = bytesValue (packedBytes xs) 0 := by
    simpa [value,cellsValue,empty] using props.2.2.2
  have numeric : cellsValue final.cells*2^(paddingBits xs)+final.buffer =
      cellsValue (xs.map Fin.val)*2^(paddingBits xs) := by
    rw [packed_numeric_value] at savedValue
    simpa [value,width] using savedValue
  have bufferBound : final.buffer < 2^(paddingBits xs) := by
    simpa [Bounded,width] using props.1.1
  have remainder := congrArg (fun n => n % 2^(paddingBits xs)) numeric
  have bufferZero : final.buffer = 0 := by
    simpa [Nat.add_mod,Nat.mul_mod,Nat.mod_eq_of_lt bufferBound] using remainder
  have sameValue : cellsValue final.cells = cellsValue (xs.map Fin.val) := by
    have equality : cellsValue final.cells*2^(paddingBits xs) =
        cellsValue (xs.map Fin.val)*2^(paddingBits xs) := by simpa [bufferZero] using numeric
    exact Nat.mul_right_cancel (Nat.two_pow_pos _) equality
  have targetBound : ∀ a ∈ xs.map Fin.val, a < 128 := by
    intro a ha
    rcases List.mem_map.mp ha with ⟨cell,member,equal⟩
    have bound := cell.isLt
    omega
  have sameCells : final.cells = xs.map Fin.val :=
    digits_unique _ _ (by simpa using count) sameValue props.1.2.2 targetBound
  calc
    final = ⟨final.buffer,final.width,final.cells⟩ := by cases final;rfl
    _ = ⟨0,paddingBits xs,xs.map Fin.val⟩ := by rw [bufferZero,width,sameCells]

/-- General source-loop payload roundtrip. Validation success is derived from
    the input Fin116 digits, through a trace of the same arithmetic transition,
    then the already proved extracted source-machine equality. -/
theorem extracted_pack_unpack_roundtrip (xs : List (Fin 116)) :
    run (extractedMachine extractedCode) xs.length empty (packedBytes xs) =
      .ok ⟨0,paddingBits xs,xs.map Fin.val⟩ := by
  let final := uRun xs.length empty (packedBytes xs)
  have identity := unchecked_roundtrip xs
  have safe : ∀ a ∈ final.cells, a < 116 := by
    intro a ha
    change a ∈ (uRun xs.length empty (packedBytes xs)).cells at ha
    rw [identity] at ha
    rcases List.mem_map.mp ha with ⟨cell,member,equal⟩
    have bound := cell.isLt
    omega
  have checked := uloop_checks xs.length empty (packedBytes xs) final
    (uloop_total xs.length empty (packedBytes xs)) safe
  have total := full_loop (packedBytes xs) xs.length empty
  have deterministic := loop_deterministic arithmeticMachine xs.length empty (packedBytes xs) _ _ total checked
  rw [extracted_machine_exact]
  exact deterministic.trans (congrArg Result.ok identity)

/-- Padding matches the canonical zero-extension width, including zero cells. -/
theorem padding_formula (xs : List (Fin 116)) :
    paddingBits xs = (8-(7*xs.length)%8)%8 := by
  have count := packed_bit_count xs
  have bound := padding_bits_bound xs
  omega

end Nabt.A116Roundtrip
