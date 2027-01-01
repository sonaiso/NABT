import Std

/- Operational seven-bit packing step and an arithmetic specification.
   Source extraction, framing and the full stream relation are separate duties. -/
namespace Nabt.A116Packing

structure Step where
  buffer : Nat
  width : Nat
  emitted : Option Nat
  deriving DecidableEq, Repr

def pythonStep (buffer width atom : Nat) : Step :=
  let value := (buffer <<< 7) ||| atom
  let bits := width + 7
  if 8 ≤ bits then
    let remaining := bits - 8
    ⟨value &&& ((1 <<< remaining) - 1), remaining,
      some ((value >>> remaining) &&& 255)⟩
  else ⟨value, bits, none⟩

def arithmeticStep (buffer width atom : Nat) : Step :=
  let value := buffer * 128 + atom
  let bits := width + 7
  if 8 ≤ bits then
    let remaining := bits - 8
    ⟨value % (2 ^ remaining), remaining, some (value / (2 ^ remaining))⟩
  else ⟨value, bits, none⟩

theorem append_seven_bits (buffer atom : Nat) (h : atom < 128) :
    (buffer <<< 7) ||| atom = buffer * 128 + atom := by
  rw [← Nat.shiftLeft_add_eq_or_of_lt (by simpa using h), Nat.shiftLeft_eq]

theorem low_bits_are_remainder (value width : Nat) :
    value &&& ((1 <<< width) - 1) = value % (2 ^ width) := by
  rw [Nat.one_shiftLeft, Nat.and_two_pow_sub_one_eq_mod]

theorem high_bits_are_quotient (value width : Nat) :
    value >>> width = value / (2 ^ width) := by
  exact Nat.shiftRight_eq_div_pow value width

theorem emitted_byte_bound (buffer width atom : Nat)
    (_hwidth : width < 8) (hbuffer : buffer < 2 ^ width) (hatom : atom < 128)
    (carry : 8 ≤ width + 7) :
    (buffer * 128 + atom) / 2 ^ (width + 7 - 8) < 256 := by
  have hw : width = (width + 7 - 8) + 1 := by omega
  have hp : 2 ^ width * 128 = 2 ^ (width + 7 - 8) * 256 := by
    calc
      2 ^ width * 128 = 2 ^ ((width + 7 - 8) + 1) * 128 :=
        congrArg (fun n => 2 ^ n * 128) hw
      _ = 2 ^ (width + 7 - 8) * 256 := by simp [Nat.pow_add, Nat.mul_assoc]
  have hvalue : buffer * 128 + atom < 2 ^ width * 128 := by omega
  rw [hp] at hvalue
  apply (Nat.div_lt_iff_lt_mul (Nat.two_pow_pos _)).mpr
  simpa [Nat.mul_comm] using hvalue

theorem packing_step_refines (buffer width atom : Nat)
    (hwidth : width < 8) (hbuffer : buffer < 2 ^ width) (hatom : atom < 116) :
    pythonStep buffer width atom = arithmeticStep buffer width atom := by
  have ha : atom < 128 := by omega
  unfold pythonStep arithmeticStep
  rw [append_seven_bits buffer atom ha]
  dsimp only
  by_cases carry : 8 ≤ width + 7
  · simp only [ite_eq_left carry]
    rw [low_bits_are_remainder, high_bits_are_quotient]
    have bound := emitted_byte_bound buffer width atom hwidth hbuffer ha carry
    have mask : (buffer * 128 + atom) / 2 ^ (width + 7 - 8) &&& 255 =
        (buffer * 128 + atom) / 2 ^ (width + 7 - 8) := by
      simpa using Nat.and_two_pow_sub_one_of_lt_two_pow (n := 8) bound
    rw [mask]
  · simp only [ite_eq_right carry]



structure Stream where
  buffer : Nat
  width : Nat
  bytes : List Nat
  deriving DecidableEq, Repr

def Valid (s : Stream) : Prop := s.width < 8 ∧ s.buffer < 2 ^ s.width

def push (step : Nat → Nat → Nat → Step) (s : Stream) (a : Fin 116) : Stream :=
  let out := step s.buffer s.width a.val
  ⟨out.buffer, out.width, s.bytes ++ out.emitted.toList⟩

def run (step : Nat → Nat → Nat → Step) (s : Stream) : List (Fin 116) → Stream
  | [] => s
  | a :: rest => run step (push step s a) rest

theorem arithmetic_step_bounds (buffer width atom : Nat)
    (hw : width < 8) (hb : buffer < 2 ^ width) (ha : atom < 116) :
    (arithmeticStep buffer width atom).width < 8 ∧
    (arithmeticStep buffer width atom).buffer <
      2 ^ (arithmeticStep buffer width atom).width := by
  unfold arithmeticStep
  dsimp only
  by_cases carry : 8 ≤ width + 7
  · simp only [ite_eq_left carry]
    exact ⟨by omega, Nat.mod_lt _ (Nat.two_pow_pos _)⟩
  · simp only [ite_eq_right carry]
    constructor
    · omega
    · have hp : 2 ^ (width + 7) = 2 ^ width * 128 := by simp [Nat.pow_add]
      rw [hp]
      omega

theorem arithmetic_push_valid (s : Stream) (a : Fin 116) (h : Valid s) :
    Valid (push arithmeticStep s a) :=
  arithmetic_step_bounds s.buffer s.width a.val h.1 h.2 a.isLt

theorem push_refines (s : Stream) (a : Fin 116) (h : Valid s) :
    push pythonStep s a = push arithmeticStep s a := by
  unfold push
  rw [packing_step_refines s.buffer s.width a.val h.1 h.2 a.isLt]

theorem all_streams_refine (xs : List (Fin 116)) (s : Stream) (h : Valid s) :
    run pythonStep s xs = run arithmeticStep s xs := by
  induction xs generalizing s with
  | nil => rfl
  | cons a rest ih =>
    simp only [run]
    rw [push_refines s a h]
    exact ih _ (arithmetic_push_valid s a h)

theorem run_valid (xs : List (Fin 116)) (s : Stream) (h : Valid s) :
    Valid (run arithmeticStep s xs) := by
  induction xs generalizing s with
  | nil => exact h
  | cons a rest ih => exact ih _ (arithmetic_push_valid s a h)

def empty : Stream := ⟨0, 0, []⟩
theorem empty_valid : Valid empty := by simp [Valid, empty]

theorem packing_stream_refines (xs : List (Fin 116)) :
    run pythonStep empty xs = run arithmeticStep empty xs :=
  all_streams_refine xs empty empty_valid

/-- Under the loop invariant, Python's inner while body runs at most once. -/
theorem at_most_one_drain (width : Nat) (hw : width < 8) :
    width + 7 < 16 ∧ (8 ≤ width + 7 → width + 7 - 8 < 8) := by omega

theorem arithmetic_emitted_byte (buffer width atom byte : Nat)
    (hw : width < 8) (hb : buffer < 2 ^ width) (ha : atom < 116)
    (he : (arithmeticStep buffer width atom).emitted = some byte) : byte < 256 := by
  unfold arithmeticStep at he
  dsimp only at he
  by_cases carry : 8 ≤ width + 7
  · simp only [ite_eq_left carry, Option.some.injEq] at he
    rw [← he]
    exact emitted_byte_bound buffer width atom hw hb (by omega) carry
  · simp only [ite_eq_right carry] at he
    cases he
def byteValue (xs : List Nat) : Nat := xs.foldl (fun n b => n * 256 + b) 0

def streamValue (s : Stream) : Nat := byteValue s.bytes * 2 ^ s.width + s.buffer

theorem byteValue_append (xs : List Nat) (b : Nat) :
    byteValue (xs ++ [b]) = byteValue xs * 256 + b := by
  simp [byteValue, List.foldl_append]

/-- The stream retains the complete ordered seven-bit prefix as a number. -/
theorem arithmetic_value_step (s : Stream) (a : Fin 116) :
    streamValue (push arithmeticStep s a) = streamValue s * 128 + a.val := by
  let value := s.buffer * 128 + a.val
  by_cases carry : 8 ≤ s.width + 7
  · have hw : s.width = (s.width + 7 - 8) + 1 := by omega
    have hp : 2 ^ s.width * 128 = 2 ^ (s.width + 7 - 8) * 256 := by
      calc
        2 ^ s.width * 128 = 2 ^ ((s.width + 7 - 8) + 1) * 128 :=
          congrArg (fun n => 2 ^ n * 128) hw
        _ = _ := by simp [Nat.pow_add, Nat.mul_assoc]
    have hd := Nat.mod_add_div value (2 ^ (s.width + 7 - 8))
    simp only [streamValue, push, arithmeticStep, ite_eq_left carry, Option.toList,
      byteValue_append]
    change (byteValue s.bytes * 256 + value / 2 ^ (s.width + 7 - 8)) *
        2 ^ (s.width + 7 - 8) + value % 2 ^ (s.width + 7 - 8) = _
    calc
      _ = byteValue s.bytes * 256 * 2 ^ (s.width + 7 - 8) +
          (value % 2 ^ (s.width + 7 - 8) +
            2 ^ (s.width + 7 - 8) * (value / 2 ^ (s.width + 7 - 8))) := by
              simp only [Nat.add_mul]; ac_rfl
      _ = byteValue s.bytes * (2 ^ s.width * 128) + value := by
        rw [hd, hp]
        ac_rfl
      _ = _ := by simp [value, Nat.add_mul, Nat.mul_assoc, Nat.add_assoc]
  · simp [streamValue, push, arithmeticStep, carry, Nat.pow_add,
      Nat.add_mul, Nat.mul_assoc, Nat.add_assoc]

def cellValue (xs : List (Fin 116)) (seed : Nat := 0) : Nat :=
  xs.foldl (fun n a => n * 128 + a.val) seed

theorem arithmetic_value_run (xs : List (Fin 116)) (s : Stream) :
    streamValue (run arithmeticStep s xs) = cellValue xs (streamValue s) := by
  induction xs generalizing s with
  | nil => rfl
  | cons a rest ih =>
    rw [run, ih, arithmetic_value_step]
    rfl

theorem packing_preserves_all_bits (xs : List (Fin 116)) :
    streamValue (run pythonStep empty xs) = cellValue xs := by
  rw [packing_stream_refines, arithmetic_value_run]
  rfl

def bitCount (s : Stream) : Nat := 8 * s.bytes.length + s.width

theorem arithmetic_count_step (s : Stream) (a : Fin 116) :
    bitCount (push arithmeticStep s a) = bitCount s + 7 := by
  unfold bitCount push arithmeticStep
  dsimp only
  by_cases carry : 8 ≤ s.width + 7
  · simp only [ite_eq_left carry, Option.toList, List.length_append, List.length_cons,
      List.length_nil]
    omega
  · simp only [ite_eq_right carry, Option.toList, List.append_nil]
    omega

theorem arithmetic_count_run (xs : List (Fin 116)) (s : Stream) :
    bitCount (run arithmeticStep s xs) = bitCount s + 7 * xs.length := by
  induction xs generalizing s with
  | nil => simp [run]
  | cons a rest ih =>
    rw [run, ih, arithmetic_count_step]
    simp only [List.length_cons]
    omega

/-- Zero-valued cells are retained by the length invariant as well as the value. -/
theorem packing_preserves_bit_count (xs : List (Fin 116)) :
    bitCount (run pythonStep empty xs) = 7 * xs.length := by
  rw [packing_stream_refines, arithmetic_count_run]
  simp [bitCount, empty]

def ByteSafe (s : Stream) : Prop := ∀ b ∈ s.bytes, b < 256

theorem arithmetic_push_byte_safe (s : Stream) (a : Fin 116)
    (hv : Valid s) (hs : ByteSafe s) : ByteSafe (push arithmeticStep s a) := by
  intro b hb
  change b ∈ s.bytes ++ (arithmeticStep s.buffer s.width a.val).emitted.toList at hb
  rcases List.mem_append.mp hb with old | fresh
  · exact hs b old
  · cases he : (arithmeticStep s.buffer s.width a.val).emitted with
    | none => simp [he] at fresh
    | some byte =>
      simp only [he, Option.toList, List.mem_singleton] at fresh
      subst b
      exact arithmetic_emitted_byte s.buffer s.width a.val byte hv.1 hv.2 a.isLt he

theorem arithmetic_run_byte_safe (xs : List (Fin 116)) (s : Stream)
    (hv : Valid s) (hs : ByteSafe s) : ByteSafe (run arithmeticStep s xs) := by
  induction xs generalizing s with
  | nil => exact hs
  | cons a rest ih =>
    exact ih _ (arithmetic_push_valid s a hv) (arithmetic_push_byte_safe s a hv hs)

theorem padding_byte_bound (s : Stream) (h : Valid s) :
    s.buffer * 2 ^ (8 - s.width) < 256 := by
  have hsum : s.width + (8 - s.width) = 8 := by have := h.1; omega
  have hp : 2 ^ s.width * 2 ^ (8 - s.width) = 256 := by
    rw [← Nat.pow_add, hsum]
  calc
    s.buffer * 2 ^ (8 - s.width) < 2 ^ s.width * 2 ^ (8 - s.width) :=
      Nat.mul_lt_mul_of_pos_right h.2 (Nat.two_pow_pos _)
    _ = 256 := hp

end Nabt.A116Packing
