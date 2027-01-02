import Nabt.Law

/- Integration check: no new language authority or compiled theorem registry.
   Proves generic exact-length counting and the joint counterexample of the
   installed law. --run computes the finite suffix-count table independently. -/
namespace JointRelations
open Nabt

def exactWords {A : Type} (alphabet : List A) : Nat → List (List A)
  | 0 => [[]]
  | n+1 => alphabet.flatMap (fun a => (exactWords alphabet n).map (a :: ·))

theorem exactWords_complete {A : Type} (alphabet : List A) :
    ∀ (n : Nat) (xs : List A), xs.length = n →
    (∀ a ∈ xs, a ∈ alphabet) → xs ∈ exactWords alphabet n
  | 0, [], _, _ => by simp [exactWords]
  | 0, _ :: _, h, _ => by simp at h
  | _+1, [], h, _ => by simp at h
  | n+1, a::xs, h, ha => by
    apply List.mem_flatMap.mpr
    refine ⟨a, ha a (by simp), ?_⟩
    apply List.mem_map.mpr
    refine ⟨xs, exactWords_complete alphabet n xs ?_ ?_, rfl⟩
    · simp only [List.length_cons] at h; omega
    · intro b hb; exact ha b (by simp [hb])

theorem exactWords_sound {A : Type} (alphabet : List A) :
    ∀ (n : Nat) (xs : List A), xs ∈ exactWords alphabet n →
    xs.length = n ∧ (∀ a ∈ xs, a ∈ alphabet)
  | 0, xs, h => by
    have he : xs = [] := by simpa [exactWords] using h
    subst xs; simp
  | n+1, xs, h => by
    obtain ⟨a, ha, ht⟩ := List.mem_flatMap.mp h
    obtain ⟨ys, hy, rfl⟩ := List.mem_map.mp ht
    obtain ⟨hlen, halpha⟩ := exactWords_sound alphabet n ys hy
    constructor
    · simp [hlen]
    · intro b hb
      rcases List.mem_cons.mp hb with rfl | hb
      · exact ha
      · exact halpha b hb

theorem exactWords_nodup {A : Type} (alphabet : List A) (ha : alphabet.Nodup) :
    ∀ n, (exactWords alphabet n).Nodup
  | 0 => by simp [exactWords]
  | n+1 => by
    rw [exactWords]
    apply List.pairwise_flatMap.mpr
    constructor
    · intro a _
      exact (exactWords_nodup alphabet ha n).map (a :: ·)
        (fun _ _ h he => h (List.cons.inj he).2)
    · apply ha.imp
      intro a b hab x hx y hy he
      obtain ⟨xs, _, rfl⟩ := List.mem_map.mp hx
      obtain ⟨ys, _, rfl⟩ := List.mem_map.mp hy
      exact hab (List.cons.inj he).1

def countExact {A Q : Type} (alphabet : List A) (step : Q → A → Q)
    (final : Q → Bool) : Nat → Q → Nat
  | 0, q => if final q then 1 else 0
  | n+1, q => (alphabet.map (fun a => countExact alphabet step final n (step q a))).sum

def run {A Q : Type} (step : Q → A → Q) (q : Q) : List A → Q
  | [] => q
  | a::xs => run step (step q a) xs

theorem exactCount_eq {A Q : Type} (alphabet : List A) (step : Q → A → Q)
    (final : Q → Bool) (n : Nat) (q : Q) :
    countExact alphabet step final n q =
    ((exactWords alphabet n).filter (fun xs => final (run step q xs))).length := by
  induction n generalizing q with
  | zero => cases h : final q <;> simp [countExact, exactWords, run, h]
  | succ n ih =>
    simp only [countExact, exactWords, List.filter_flatMap, List.length_flatMap,
      List.filter_map, List.length_map]
    congr 1
    apply List.map_congr_left
    intro a _
    exact ih (step q a)

theorem run_append {A Q : Type} (step : Q → A → Q) (q : Q) (xs ys : List A) :
    run step q (xs++ys) = run step (run step q xs) ys := by
  induction xs generalizing q with
  | nil => rfl
  | cons a xs ih => exact ih (step q a)

def W (a b c : Atom) : Bool := Law.finalWasl (Law.step (Law.step (Law.step 0 a) b) c)
def Q (a b c : Atom) : Bool := Law.finalWaqf (Law.step (Law.step (Law.step 0 a) b) c)
def ba : Atom := ⟨4, by decide⟩
def bu : Atom := ⟨5, by decide⟩
def ws : Atom := ⟨107, by decide⟩
def bs : Atom := ⟨7, by decide⟩
def al : Atom := ⟨3, by decide⟩

theorem joint_witness : W ba ws ba = true ∧ W bu ws bs = true ∧ W ba al bs = true ∧
    W ba ws bs = false ∧ Q ba ws bs = true := by decide

theorem no_three_pair_conjunction (f g h : Atom → Atom → Bool) :
    ¬ (∀ a b c, W a b c = (f a b && g b c && h a c)) := by
  intro hh
  have h₁ := hh ba ws ba
  have h₂ := hh bu ws bs
  have h₃ := hh ba al bs
  have h₄ := hh ba ws bs
  rw [joint_witness.1] at h₁
  rw [joint_witness.2.1] at h₂
  rw [joint_witness.2.2.1] at h₃
  rw [joint_witness.2.2.2.1] at h₄
  have hf := (Bool.and_eq_true_iff.mp (Bool.and_eq_true_iff.mp h₁.symm).1).1
  have hg := (Bool.and_eq_true_iff.mp (Bool.and_eq_true_iff.mp h₂.symm).1).2
  have ho := (Bool.and_eq_true_iff.mp h₃.symm).2
  simp [hf,hg,ho] at h₄

theorem no_reader_of_equal_projection {A B R : Type} (proj : A → B) (role : A → R)
    (x y : A) (hs : proj x = proj y) (hd : role x ≠ role y) :
    ¬ ∃ reader : B → R, ∀ a, role a = reader (proj a) := by
  rintro ⟨reader, h⟩
  apply hd
  rw [h x, h y, hs]

def cells : List Atom := List.finRange 116
def suffixVector (final : Nat → Bool) : Nat → Array Nat
  | 0 => ((List.range 97).map (fun q => if final q then 1 else 0)).toArray
  | n+1 =>
    let v := suffixVector final n
    ((List.range 97).map (fun q => (cells.map (fun a => v[Law.step q a]!)).sum)).toArray

theorem vector_index (f : Nat → Nat) (q : Nat) (hq : q < 97) :
    ((List.range 97).map f).toArray[q]! = f q := by
  have h : q < ((List.range 97).map f).toArray.size := by simpa using hq
  have he := getElem!_pos ((List.range 97).map f).toArray q h
  rw [he, List.getElem_toArray, List.getElem_map, List.getElem_range]

theorem suffixVector_refines (final : Nat → Bool) (n q : Nat) (hq : q < 97) :
    (suffixVector final n)[q]! = countExact cells Law.step final n q := by
  induction n generalizing q with
  | zero =>
    simp only [suffixVector, countExact]
    exact vector_index _ q hq
  | succ n ih =>
    simp only [suffixVector, countExact]
    rw [vector_index _ q hq]
    congr 1
    apply List.map_congr_left
    intro a _
    exact ih (Law.step q a) (Law.state_closed ⟨q, hq⟩ a)

def printCounts : IO Unit := do
  for n in [1,2,3,4,5] do
    IO.println s!"{n},{(suffixVector Law.finalWasl n)[0]!},{(suffixVector Law.finalWaqf n)[0]!}"

end JointRelations

def main : IO Unit := JointRelations.printCounts
