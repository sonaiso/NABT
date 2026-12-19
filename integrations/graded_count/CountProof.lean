import Nabt.BoundedLaw

/-!
# Exact graded word counts on thirteen classes

This is an internal refinement of Nabt.Count on the 116-symbol alphabet
of Nabt.Law. It does not replace the labelled machine for reading or replay.

The partition and multiplicities are adapted from
Saleh1967/Mashru at 4bb47d01504546b6db55f4a729ca994843602638,
SLGE/Law.lean (HisabKalima) and SLGE/HisabSinfi.lean. They are checked here
against NABT's own alphabet, carrier permutation and word transitions.
We check each complete histogram in one pass and prove that every insertion
contributes exactly its continuation. No external imports or cached answers.
-/

namespace Nabt.GradedCount

set_option maxRecDepth 100000
set_option maxHeartbeats 20000000

/-- Number of conflicting non-alif carriers for each SLGE carrier position. -/
private def sinfT : List Nat := [1, 1, 0, 1, 1, 1, 1, 0, 0, 1, 1, 0, 0, 0, 0, 0, 2, 2, 2, 2, 2, 2, 2, 2, 2, 0, 1, 1, 0]

/-- Class of a word-machine state. The theorems below cover all 97 states. -/
def cls (q : Nat) : Nat :=
  if q = 0 ∨ q = 37 then 0 else if q = 1 then 1 else if q = 2 ∨ q = 3 then 2 else if q = 4 then 3
  else if q = 5 then 12 else if q = 8 then 6 else if q ≤ 34 then 5 else if q ≤ 36 then 4
  else if q = 40 then 8 else if q ≤ 66 then 7
  else if q ≤ 95 then (if sinfT.getD (q - 67) 0 = 0 then 10 else if sinfT.getD (q - 67) 0 = 1 then 9 else 11)
  else 8

/-- Each row contains (transition cost, target class, multiplicity). -/
def rows : Nat → List (Nat × Nat × Nat)
  | 0 => [(1, 1, 28), (1, 2, 56), (1, 8, 32)]
  | 1 => [(0, 3, 1), (1, 1, 28), (1, 2, 56), (1, 8, 3), (1, 9, 10), (1, 10, 9), (1, 11, 9)]
  | 2 => [(0, 3, 1), (1, 1, 28), (1, 2, 56), (1, 8, 4), (1, 9, 10), (1, 10, 8), (1, 11, 9)]
  | 3 => [(1, 1, 28), (1, 2, 56), (1, 5, 28), (1, 8, 4)]
  | 4 => [(1, 8, 116)]
  | 5 => [(1, 1, 1), (1, 2, 2), (1, 4, 28), (1, 8, 85)]
  | 6 => [(1, 4, 28), (1, 8, 88)]
  | 7 => [(1, 1, 1), (1, 2, 2), (1, 8, 113)]
  | 8 => [(1, 8, 116)]
  | 9 => [(1, 1, 27), (1, 2, 54), (1, 4, 28), (1, 8, 7)]
  | 10 => [(1, 1, 28), (1, 2, 56), (1, 4, 28), (1, 8, 4)]
  | 11 => [(1, 1, 26), (1, 2, 52), (1, 4, 28), (1, 8, 10)]
  | 12 => [(1, 8, 116)]
  | _ => []

def classFinal (wasl : Bool) (i : Nat) : Bool :=
  if wasl then !(i == 0 || i == 4 || i == 7 || i == 8)
  else !(i == 0 || i == 7 || i == 8)

/-- Fuel bounds the number of remaining cells, including zero-cost cells.
The terminal term is counted at every depth, including the last one. -/
def count (wasl : Bool) : Nat → Nat → Nat → Nat
  | 0, w, i => if w = 0 ∧ classFinal wasl i = true then 1 else 0
  | f + 1, w, i =>
    (if w = 0 ∧ classFinal wasl i = true then 1 else 0) +
    ((rows i).map fun e =>
      if e.1 ≤ w then e.2.2 * count wasl f (w - e.1) e.2.1 else 0).sum

/-- Keep the very same state-specific bound as Nabt.Law.wordCount. -/
def wordCount (wasl : Bool) (q w : Nat) : Nat :=
  count wasl (3 * w + Law.pot q) w (cls q)

theorem cls_lt : ∀ q < 97, cls q < 13 := by decide +kernel

theorem final_eq (wasl : Bool) : ∀ q < 97,
    (Law.machine wasl).final q = classFinal wasl (cls q) := by
  cases wasl <;> decide +kernel

-- A sparse histogram in the same lexicographic order as the class rows.
-- Its correctness does not rely on a sorting theorem: every insertion
-- contributes exactly one copy of the continuation at the supplied key.
private def tally (u j : Nat) : List (Nat × Nat × Nat) → List (Nat × Nat × Nat)
  | [] => [(u, j, 1)]
  | (v, k, n) :: xs =>
    if u = v ∧ j = k then (v, k, n.succ) :: xs
    else if u < v ∨ (u = v ∧ j < k) then (u, j, 1) :: (v, k, n) :: xs
    else (v, k, n) :: tally u j xs

private def histogram (q : Nat) : List Atom → List (Nat × Nat × Nat)
  | [] => []
  | a :: xs => tally (Law.cost q a) (cls (Law.step q a)) (histogram q xs)

private theorem tally_sum (u j : Nat) (G : Nat → Nat → Nat) :
    ∀ xs : List (Nat × Nat × Nat),
      ((tally u j xs).map fun e => e.2.2 * G e.1 e.2.1).sum =
        G u j + (xs.map fun e => e.2.2 * G e.1 e.2.1).sum
  | [] => by simp [tally]
  | (v, k, n) :: xs => by
    rw [tally]
    by_cases same : u = v ∧ j = k
    · rw [if_pos same]
      obtain ⟨rfl, rfl⟩ := same
      simp only [List.map_cons, List.sum_cons, Nat.succ_mul]
      omega
    · rw [if_neg same]
      by_cases before : u < v ∨ (u = v ∧ j < k)
      · rw [if_pos before]
        simp only [List.map_cons, List.sum_cons, Nat.one_mul]
      · rw [if_neg before]
        simp only [List.map_cons, List.sum_cons]
        rw [tally_sum u j G xs]
        omega

private theorem histogram_sum (q : Nat) (G : Nat → Nat → Nat) :
    ∀ xs : List Atom,
      (xs.map fun a => 1 * G (Law.cost q a) (cls (Law.step q a))).sum =
        ((histogram q xs).map fun e => e.2.2 * G e.1 e.2.1).sum
  | [] => by simp [histogram]
  | a :: xs => by
    rw [histogram, tally_sum (Law.cost q a) (cls (Law.step q a)) G (histogram q xs)]
    rw [List.map_cons, List.sum_cons, Nat.one_mul, histogram_sum q G xs]

-- Full row equality also excludes any undocumented cost or target.
private abbrev BucketAgreement (q : Nat) : Prop :=
  histogram q Law.alphabet = rows (cls q)

-- Independent kernel checks keep the peak cost of reduction bounded.
private theorem block_0 : ∀ r < 8, BucketAgreement (r + 0) := by decide +kernel
private theorem block_1 : ∀ r < 8, BucketAgreement (r + 8) := by decide +kernel
private theorem block_2 : ∀ r < 8, BucketAgreement (r + 16) := by decide +kernel
private theorem block_3 : ∀ r < 8, BucketAgreement (r + 24) := by decide +kernel
private theorem block_4 : ∀ r < 8, BucketAgreement (r + 32) := by decide +kernel
private theorem block_5 : ∀ r < 8, BucketAgreement (r + 40) := by decide +kernel
private theorem block_6 : ∀ r < 8, BucketAgreement (r + 48) := by decide +kernel
private theorem block_7 : ∀ r < 8, BucketAgreement (r + 56) := by decide +kernel
private theorem block_8 : ∀ r < 8, BucketAgreement (r + 64) := by decide +kernel
private theorem block_9 : ∀ r < 8, BucketAgreement (r + 72) := by decide +kernel
private theorem block_10 : ∀ r < 8, BucketAgreement (r + 80) := by decide +kernel
private theorem block_11 : ∀ r < 8, BucketAgreement (r + 88) := by decide +kernel
private theorem block_12 : ∀ r < 1, BucketAgreement (r + 96) := by decide +kernel

private theorem bucket_agreement : ∀ q < 97, BucketAgreement q := by
  intro q hq
  have h : q < 8 ∨ (8 ≤ q ∧ q < 16) ∨ (16 ≤ q ∧ q < 24) ∨ (24 ≤ q ∧ q < 32) ∨ (32 ≤ q ∧ q < 40) ∨ (40 ≤ q ∧ q < 48) ∨ (48 ≤ q ∧ q < 56) ∨ (56 ≤ q ∧ q < 64) ∨ (64 ≤ q ∧ q < 72) ∨ (72 ≤ q ∧ q < 80) ∨ (80 ≤ q ∧ q < 88) ∨ (88 ≤ q ∧ q < 96) ∨ (96 ≤ q ∧ q < 97) := by omega
  rcases h with h | h | h | h | h | h | h | h | h | h | h | h | h
  · have := block_0 q h; rwa [Nat.add_zero] at this
  · have := block_1 (q - 8) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_2 (q - 16) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_3 (q - 24) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_4 (q - 32) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_5 (q - 40) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_6 (q - 48) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_7 (q - 56) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_8 (q - 64) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_9 (q - 72) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_10 (q - 80) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_11 (q - 88) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this
  · have := block_12 (q - 96) (by omega); rwa [Nat.sub_add_cancel (by omega)] at this

private theorem bucket_sum (q : Nat) (hq : q < 97) (G : Nat → Nat → Nat) :
    (Law.alphabet.map fun a => 1 * G (Law.cost q a) (cls (Law.step q a))).sum =
      ((rows (cls q)).map fun e => e.2.2 * G e.1 e.2.1).sum := by
  have h := histogram_sum q G Law.alphabet
  rw [bucket_agreement q hq] at h
  exact h

/-- Equality for every fuel and weight, from every state, in both modes.
The induction decreases fuel even on the transitions of cost zero. -/
theorem count_eq (wasl : Bool) (fuel w q : Nat) (hq : q < 97) :
    count wasl fuel w (cls q) = Count.count (Law.machine wasl) Law.alphabet fuel w q := by
  induction fuel generalizing w q with
  | zero => simp only [count, Count.count, final_eq wasl q hq]
  | succ f ih =>
    simp only [count, Count.count, final_eq wasl q hq]
    congr 1
    symm
    let G : Nat → Nat → Nat := fun u j => if u ≤ w then count wasl f (w - u) j else 0
    have byCell :
        (Law.alphabet.map fun a => if Law.cost q a ≤ w then
          Count.count (Law.machine wasl) Law.alphabet f (w - Law.cost q a) (Law.step q a)
          else 0) =
        Law.alphabet.map fun a => 1 * G (Law.cost q a) (cls (Law.step q a)) := by
      apply List.map_congr_left
      intro a _
      simp only [G, Nat.one_mul]
      split
      · exact (ih _ _ (Law.state_closed ⟨q, hq⟩ a)).symm
      · rfl
    have byRow :
        ((rows (cls q)).map fun e =>
          if e.1 ≤ w then e.2.2 * count wasl f (w - e.1) e.2.1 else 0) =
        (rows (cls q)).map fun e => e.2.2 * G e.1 e.2.1 := by
      apply List.map_congr_left
      intro e _
      simp only [G]
      split <;> simp
    exact (congrArg List.sum byCell).trans
      ((bucket_sum q hq G).trans (congrArg List.sum byRow).symm)

theorem wordCount_eq (wasl : Bool) (q w : Nat) (hq : q < 97) :
    wordCount wasl q w = Law.wordCount wasl q w :=
  count_eq wasl (3 * w + Law.pot q) w q hq

/-- The owner already proves exact membership and absence of duplicates for
its bounded enumeration. Reuse it as the independent cardinality specification. -/
theorem wordCount_exact (wasl : Bool) (q w : Nat) (hq : q < 97) :
    wordCount wasl q w = (Law.boundedWords wasl q w).length :=
  (wordCount_eq wasl q w hq).trans (Law.wordCount_exact wasl q w)

/-- Same counting class, different response to the very same NABT atom.
In particular, substituting a class for a state in a reader is unsound. -/
theorem labelled_counterexample :
    cls 6 = cls 7 ∧ Law.step 6 ⟨100, by decide⟩ = 96 ∧
    Law.step 7 ⟨100, by decide⟩ = 1 ∧ cls 96 ≠ cls 1 := by decide +kernel

end Nabt.GradedCount
