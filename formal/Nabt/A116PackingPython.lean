import Nabt.A116PackingPythonSource

namespace Nabt.A116PackingPython
open Nabt.A116Packing Nabt.A116PackingPythonSemantics Nabt.A116PackingPythonSource

/-- The actual accepted AST executes the specified bitwise transition. -/
theorem extracted_step_exact (b w a : Nat) :
    executeOnce extractedCode b w a = pythonStep b w a := by rfl

theorem extracted_stream_refines (xs : List (Fin 116)) :
    run (executeOnce extractedCode) empty xs = run arithmeticStep empty xs := by
  have h : executeOnce extractedCode = pythonStep := by
    funext b w a
    exact extracted_step_exact b w a
  rw [h]
  exact packing_stream_refines xs

def arithmeticFinish (s : Stream) : List Nat :=
  if s.width = 0 then s.bytes else s.bytes ++ [s.buffer * 2 ^ (8 - s.width)]

theorem padding_refines (s : Stream) :
    finish extractedCode s = arithmeticFinish s := by
  simp only [finish, arithmeticFinish, extractedCode, eval, Nat.shiftLeft_eq]

/-- General theorem for every finite validated cell list, not a sample test. -/
theorem python_payload_refines (xs : List (Fin 116)) :
    finish extractedCode (run (executeOnce extractedCode) empty xs) =
      arithmeticFinish (run arithmeticStep empty xs) := by
  rw [extracted_stream_refines, padding_refines]

/-- The loop's source while needs no second emission under its invariant. -/
theorem extracted_drain_bound (xs : List (Fin 116)) :
    (run (executeOnce extractedCode) empty xs).width < 8 := by
  rw [extracted_stream_refines]
  exact (run_valid xs empty empty_valid).1

/-- The actual source while terminates with exactly the modeled emission. -/
theorem extracted_while_exact (buffer width atom : Nat) (hw : width < 8) :
    let out := executeOnce extractedCode buffer width atom
    Drain extractedCode (beforeDrain extractedCode buffer width atom)
      ⟨out.buffer, out.width, atom⟩ out.emitted.toList := by
  dsimp only
  by_cases carry : 8 ≤ width + 7
  · simp only [executeOnce, extractedCode, eval]
    simp only [ite_eq_left carry]
    apply Drain.more
    · exact carry
    · apply Drain.done
      change width + 7 - 8 < 8
      omega
  · simp only [executeOnce, extractedCode, eval]
    simp only [ite_eq_right carry]
    apply Drain.done
    change width + 7 < 8
    omega

/-- The modeled body and padding satisfy bytearray.append's byte-range contract. -/
theorem payload_bytes_valid (xs : List (Fin 116)) :
    ∀ b ∈ finish extractedCode (run (executeOnce extractedCode) empty xs), b < 256 := by
  rw [python_payload_refines]
  have hv := run_valid xs empty empty_valid
  have hs := arithmetic_run_byte_safe xs empty empty_valid (by simp [ByteSafe, empty])
  intro b hb
  unfold arithmeticFinish at hb
  split at hb
  · exact hs b hb
  · rcases List.mem_append.mp hb with old | last
    · exact hs b old
    · simp only [List.mem_singleton] at last
      rw [last]
      exact padding_byte_bound _ hv

end Nabt.A116PackingPython
