import CountProof

/-!
Executable finite tables for the count in CountProof. Each fuel layer is
materialized once and shared by all lookups. Even a zero-cost edge reads
the preceding fuel layer. No state or word identities are reconstructed.
-/
namespace Nabt.GradedCount.Certificate

set_option autoImplicit false
set_option maxRecDepth 4096
set_option maxHeartbeats 1000000

private def fill {α : Type} : Nat → (Nat → α) → List α
  | 0, _ => []
  | n + 1, g => g 0 :: fill n (fun j => g (j + 1))

private def readAt {α : Type} (fallback : α) : List α → Nat → α
  | [], _ => fallback
  | x :: _, 0 => x
  | _ :: xs, j + 1 => readAt fallback xs j

private theorem read_fill {α : Type} (fallback : α) (n : Nat)
    (g : Nat → α) (j : Nat) (hj : j < n) :
    readAt fallback (fill n g) j = g j := by
  induction n generalizing g j with
  | zero => omega
  | succ n ih =>
    cases j with
    | zero => rfl
    | succ j => exact ih (fun k => g (k + 1)) j (by omega)

private abbrev Layer := List (List Nat)

private def dense (maxWeight : Nat) (g : Nat → Nat → Nat) : Layer :=
  fill (maxWeight + 1) (fun w => fill 13 (g w))

private def cell (layer : Layer) (w i : Nat) : Nat :=
  readAt 0 (readAt [] layer w) i

private theorem cell_dense (maxWeight : Nat) (g : Nat → Nat → Nat)
    (w i : Nat) (hw : w ≤ maxWeight) (hi : i < 13) :
    cell (dense maxWeight g) w i = g w i := by
  unfold cell dense
  rw [read_fill [] (maxWeight + 1) _ w (Nat.lt_succ_of_le hw)]
  exact read_fill 0 13 (g w) i hi

private def advance (wasl : Bool) (prev : Layer) (w i : Nat) : Nat :=
  (if w = 0 ∧ classFinal wasl i = true then 1 else 0) +
  ((rows i).map fun e =>
    if e.1 ≤ w then e.2.2 * cell prev (w - e.1) e.2.1 else 0).sum

-- Newest layer first. The previous layers remain available to the exporter.
private def history (wasl : Bool) (maxWeight : Nat) : Nat → List Layer
  | 0 => [dense maxWeight (count wasl 0)]
  | fuel + 1 =>
    let prev := history wasl maxWeight fuel
    dense maxWeight (advance wasl (readAt [] prev 0)) :: prev

private theorem target_lt : ∀ i < 13, ∀ e ∈ rows i, e.2.1 < 13 := by
  decide +kernel

private theorem history_eq (wasl : Bool) (maxWeight n back w i : Nat)
    (hb : back ≤ n) (hw : w ≤ maxWeight) (hi : i < 13) :
    cell (readAt [] (history wasl maxWeight n) back) w i =
      count wasl (n - back) w i := by
  induction n generalizing back w i with
  | zero =>
    have h : back = 0 := by omega
    subst back
    exact cell_dense maxWeight (count wasl 0) w i hw hi
  | succ n ih =>
    cases back with
    | succ b =>
      rw [show n.succ - b.succ = n - b by omega]
      exact ih b w i (by omega) hw hi
    | zero =>
      change cell (dense maxWeight
        (advance wasl (readAt [] (history wasl maxWeight n) 0))) w i =
          count wasl (n + 1) w i
      rw [cell_dense maxWeight _ w i hw hi]
      unfold advance
      rw [count]
      refine congrArg (fun k : Nat =>
        (if w = 0 ∧ classFinal wasl i = true then 1 else 0) + k) ?_
      apply congrArg List.sum
      apply List.map_congr_left
      intro e he
      have step := ih 0 (w - e.1) e.2.1 (Nat.zero_le n)
        (Nat.le_trans (Nat.sub_le w e.1) hw) (target_lt i hi e he)
      simp only [step, Nat.sub_zero]

/-- A single mode's rectangular table, with both endpoints included. -/
structure Table where
  maxFuel : Nat
  layers : List (List (List Nat))

def build (wasl : Bool) (maxFuel maxWeight : Nat) : Table :=
  ⟨maxFuel, history wasl maxWeight maxFuel⟩

/-- Read by absolute fuel, weight and class. The fallback for an out-of-range
index carries no counting claim. Use the bounds in lookup_eq for export. -/
def lookup (t : Table) (fuel w i : Nat) : Nat :=
  if fuel ≤ t.maxFuel then cell (readAt [] t.layers (t.maxFuel - fuel)) w i else 0

theorem lookup_eq (wasl : Bool) (maxFuel maxWeight fuel w i : Nat)
    (hf : fuel ≤ maxFuel) (hw : w ≤ maxWeight) (hi : i < 13) :
    lookup (build wasl maxFuel maxWeight) fuel w i = count wasl fuel w i := by
  change (if fuel ≤ maxFuel then
    cell (readAt [] (history wasl maxWeight maxFuel) (maxFuel - fuel)) w i
    else 0) = _
  rw [ite_eq_left hf]
  have h := history_eq wasl maxWeight maxFuel (maxFuel - fuel) w i
    (Nat.sub_le maxFuel fuel) hw hi
  rw [show maxFuel - (maxFuel - fuel) = fuel by omega] at h
  exact h

end Nabt.GradedCount.Certificate
