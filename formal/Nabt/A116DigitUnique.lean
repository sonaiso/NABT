import Nabt.A116UncheckedDecode

namespace Nabt.A116Roundtrip
open A116UnpackValue

/-- Fixed length and digits below base128 determine the complete ordered list. -/
theorem reversed_digits_unique (xs ys : List Nat)
    (length : xs.length = ys.length)
    (same : cellsValue xs.reverse = cellsValue ys.reverse)
    (left : ∀ a ∈ xs, a < 128) (right : ∀ a ∈ ys, a < 128) : xs = ys := by
  induction xs generalizing ys with
  | nil =>
    cases ys with
    | nil => rfl
    | cons y ys => simp at length
  | cons x xs ih =>
    cases ys with
    | nil => simp at length
    | cons y ys =>
      have lx : x < 128 := left x (by simp)
      have ry : y < 128 := right y (by simp)
      simp only [List.reverse_cons,cells_append] at same
      have heads : x = y := by omega
      have values : cellsValue xs.reverse = cellsValue ys.reverse := by omega
      have lengths : xs.length = ys.length := by simpa using length
      have tails := ih ys lengths values (fun a ha => left a (by simp [ha]))
        (fun a ha => right a (by simp [ha]))
      simp [heads,tails]

theorem digits_unique (xs ys : List Nat) (length : xs.length = ys.length)
    (same : cellsValue xs = cellsValue ys)
    (left : ∀ a ∈ xs, a < 128) (right : ∀ a ∈ ys, a < 128) : xs = ys := by
  have reversed := reversed_digits_unique xs.reverse ys.reverse
    (by simpa using length) (by simpa using same)
    (fun a ha => left a (by simpa using ha)) (fun a ha => right a (by simpa using ha))
  have original := congrArg List.reverse reversed
  simpa using original

end Nabt.A116Roundtrip
