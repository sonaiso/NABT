import Nabt.BoundedLaw

/-!
# Exact graded word counts on thirteen classes

This is an internal refinement of Nabt.Count on the 116-symbol alphabet
of Nabt.Law. It does not replace the labelled machine for reading or replay.

The partition, multiplicities and finite regrouping argument are adapted from
Saleh1967/Mashru at 4bb47d01504546b6db55f4a729ca994843602638,
SLGE/Law.lean (HisabKalima) and SLGE/HisabSinfi.lean. They are checked here
against NABT's own alphabet, carrier permutation and word transitions.
No external imports, precomputed counts or runtime test results are needed.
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

private theorem row_bounds : ∀ i < 13, ∀ e ∈ rows i,
    e.1 ≤ 1 ∧ e.2.1 < 13 := by decide +kernel

private theorem cost_bound (q : Nat) (a : Atom) : Law.cost q a ≤ 1 := by
  unfold Law.cost Law.rawCost
  split
  · exact Nat.zero_le _
  · split <;> decide

/-- These are the only multiplicity identities used in the induction.
Every bucket is checked, including those absent from the sparse row. -/
private abbrev BucketAgreement (q : Nat) : Prop :=
  ∀ u ≤ 1, ∀ j < 13,
    (Law.alphabet.filter fun a => Law.cost q a == u && cls (Law.step q a) == j).length =
      (((rows (cls q)).filter fun e => e.1 == u && e.2.1 == j).map fun e => e.2.2).sum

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

private theorem sum_map_one {α : Type} (l : List α) : (l.map fun _ => (1 : Nat)).sum = l.length := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [List.map_cons, List.sum_cons, List.length_cons, ih]; omega

private theorem sum_map_add {α : Type} (l : List α) (f g : α → Nat) :
    (l.map fun x => f x + g x).sum = (l.map f).sum + (l.map g).sum := by
  induction l with
  | nil => rfl
  | cons a l ih => simp only [List.map_cons, List.sum_cons, ih]; omega

private theorem sum_zero {α : Type} (l : List α) (f : α → Nat) (h : ∀ x ∈ l, f x = 0) : (l.map f).sum = 0 := by
  induction l with
  | nil => rfl
  | cons a l ih =>
    simp only [List.map_cons, List.sum_cons]
    rw [h a (List.mem_cons_self ..), ih (fun x hx => h x (List.mem_cons_of_mem _ hx))]

private theorem sum_ite_eq (n c : Nat) (g : Nat → Nat) (hc : c < n) :
    ((List.range n).map fun x => if x = c then g x else 0).sum = g c := by
  induction n with
  | zero => omega
  | succ n ih =>
    rw [List.range_succ, List.map_append, List.sum_append]
    by_cases h : c < n
    · rw [ih h]; simp; omega
    · have e : c = n := by omega
      subst e
      rw [sum_zero _ _ (fun x hx => by rw [List.mem_range] at hx; simp; omega)]; simp

/-- Regroup the sum by cost and target class, accounting for multiplicity. -/
private theorem regroup {α : Type} (U m : Nat) (k1 k2 c : α → Nat) (G : Nat → Nat → Nat) :
    ∀ (L : List α), (∀ x ∈ L, k1 x ≤ U ∧ k2 x < m) →
    (L.map fun x => c x * G (k1 x) (k2 x)).sum =
      ((List.range (U + 1)).map fun u => ((List.range m).map fun j =>
        ((L.filter fun x => k1 x == u && k2 x == j).map c).sum * G u j).sum).sum
  | [], _ => by
    simp only [List.map_nil, List.sum_nil, List.filter_nil, Nat.zero_mul]
    rw [sum_zero _ _ (fun u _ => sum_zero _ _ (fun _ _ => rfl))]
  | a :: L, hL => by
    have ih := regroup U m k1 k2 c G L (fun x hx => hL x (List.mem_cons_of_mem _ hx))
    obtain ⟨h1, h2⟩ := hL a (List.mem_cons_self ..)
    have e : ∀ u j, (((a :: L).filter fun x => k1 x == u && k2 x == j).map c).sum * G u j =
        (if u = k1 a then (if j = k2 a then c a * G u j else 0) else 0) +
          ((L.filter fun x => k1 x == u && k2 x == j).map c).sum * G u j := by
      intro u j
      simp only [List.filter_cons]
      by_cases hu : u = k1 a
      · by_cases hj : j = k2 a
        · subst hu; subst hj; simp [Nat.add_mul]
        · have : (k1 a == u && k2 a == j) = false := by simp [Ne.symm hj]
          simp [this, hj]
      · have : (k1 a == u && k2 a == j) = false := by simp [Ne.symm hu]
        simp [this, hu]
    simp only [List.map_cons, List.sum_cons, ih, e, sum_map_add]
    rw [show ((List.range (U + 1)).map fun u => ((List.range m).map fun j =>
        if u = k1 a then (if j = k2 a then c a * G u j else 0) else 0).sum) =
        (List.range (U + 1)).map fun u => if u = k1 a then c a * G u (k2 a) else 0 from by
      apply List.map_congr_left; intro u _
      by_cases hu : u = k1 a
      · simp only [hu, ite_true]; exact sum_ite_eq m (k2 a) (fun j => c a * G (k1 a) j) h2
      · simp only [hu, ite_false]; exact sum_zero _ _ (fun _ _ => rfl)]
    rw [sum_ite_eq (U + 1) (k1 a) (fun u => c a * G u (k2 a)) (by omega)]

/-- Every continuation value depending only on the two keys can be summed
using one sparse row. This does not assert equality of labelled transitions. -/
private theorem bucket_sum (q : Nat) (hq : q < 97) (G : Nat → Nat → Nat) :
    (Law.alphabet.map fun a => 1 * G (Law.cost q a) (cls (Law.step q a))).sum =
      ((rows (cls q)).map fun e => e.2.2 * G e.1 e.2.1).sum := by
  rw [regroup 1 13 (Law.cost q) (fun a => cls (Law.step q a)) (fun _ => 1) G
    Law.alphabet (fun a _ => ⟨cost_bound q a, cls_lt _ (Law.state_closed ⟨q, hq⟩ a)⟩)]
  rw [regroup 1 13 (fun e => e.1) (fun e => e.2.1) (fun e => e.2.2) G
    (rows (cls q)) (row_bounds _ (cls_lt q hq))]
  congr 1
  apply List.map_congr_left
  intro u hu
  rw [List.mem_range] at hu
  congr 1
  apply List.map_congr_left
  intro j hj
  rw [List.mem_range] at hj
  rw [sum_map_one, bucket_agreement q hq u (by omega) j hj]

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
