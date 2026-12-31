import Nabt.Law

/-!
Unbounded segmentation for the installed A116 step law.
The hypothesis is acceptance by the pre-existing unsegmented cell machine.
It says nothing about whether an Arabic spelling was mapped to those cells.
-/
namespace Takmil.Phonology
open Nabt Nabt.Law
set_option autoImplicit false
set_option maxHeartbeats 2000000
set_option maxRecDepth 24000

inductive Syllable where
  | cv (a : Atom)
  | cvv (a b : Atom)
  | cvc (a b : Atom)
  | cvvc (a b c : Atom)
  | cvcc (a b c : Atom)
  | cvvcc (a b c d : Atom)
  deriving Repr, DecidableEq

def Syllable.cells : Syllable → List Atom
  | .cv a => [a]
  | .cvv a b | .cvc a b => [a,b]
  | .cvvc a b c | .cvcc a b c => [a,b,c]
  | .cvvcc a b c d => [a,b,c,d]

def Syllable.shape : Syllable → String
  | .cv _ => "CV"
  | .cvv .. => "CVV"
  | .cvc .. => "CVC"
  | .cvvc .. => "CVVC"
  | .cvcc .. => "CVCC"
  | .cvvcc .. => "CVVCC"

def onset (a : Atom) := 4 ≤ a.val ∧ a.val % 4 < 3
def still (a : Atom) := a.val % 4 = 3

/-- A116 alif, waw and ya in their silent cells after matching short marks. -/
def lengthens (v : Nat) (b : Atom) : Bool :=
  (v == 0 && b.val == 3) || (v == 1 && b.val == 107) || (v == 2 && b.val == 111)

def Syllable.well : Syllable → Prop
  | .cv a => onset a
  | .cvv a b => onset a ∧ still b ∧ lengthens (a.val % 4) b = true
  | .cvc a b => onset a ∧ still b ∧ lengthens (a.val % 4) b = false
  | .cvvc a b c => onset a ∧ still b ∧ lengthens (a.val % 4) b = true ∧ still c
  | .cvcc a b c => onset a ∧ still b ∧ lengthens (a.val % 4) b = false ∧ still c
  | .cvvcc a b c d =>
    onset a ∧ still b ∧ lengthens (a.val % 4) b = true ∧ still c ∧ still d

def Syllable.continues : Syllable → Prop
  | .cvcc .. | .cvvcc .. => False
  | _ => True

/-- A decomposition must preserve the cells, satisfy local quantities, and
    place every two-consonant tail at an eligible final boundary. -/
def Covers (wasl : Bool) (xs : List Atom) (out : List Syllable) : Prop :=
  out.flatMap Syllable.cells = xs ∧
  ∃ pre last, out = pre ++ [last] ∧ last.well ∧ (wasl = true → last.continues) ∧
    ∀ p ∈ pre, p.well ∧ p.continues

/-- Stack is in reverse syllable order. The fallback on an illegal attachment
    cannot occur in an accepted run, as proved by prefix_step. -/
def push (x : Atom) (ps : List Syllable) : List Syllable :=
  if x.val % 4 < 3 then .cv x :: ps
  else match ps with
    | .cv a :: t => (if lengthens (a.val % 4) x then .cvv a x else .cvc a x) :: t
    | .cvv a b :: t => .cvvc a b x :: t
    | .cvc a b :: t => .cvcc a b x :: t
    | .cvvc a b c :: t => .cvvcc a b c x :: t
    | _ => []

def decompose (xs : List Atom) := (xs.foldl (fun ps x => push x ps) []).reverse

def segment (wasl : Bool) (xs : List Atom) : Option (List Syllable) :=
  if (machine wasl).Licensed 0 xs then some (decompose xs) else none

def Syllable.tracks (q : Nat) : Syllable → Prop
  | .cv a => q = 1 + a.val % 4
  | .cvv .. => q = 4
  | .cvc .. => 67 ≤ q ∧ q < 96
  | .cvvc .. => 6 ≤ q ∧ q < 35
  | .cvcc .. => q = 35
  | .cvvcc .. => q = 36

def ValidStack (q : Nat) : List Syllable → Prop
  | [] => q = 0
  | p :: ps => p.tracks q ∧ p.well ∧ ∀ t ∈ ps, t.well ∧ t.continues

def restore (ps : List Syllable) := ps.reverse.flatMap Syllable.cells

theorem restore_cons (p : Syllable) (ps : List Syllable) :
    restore (p :: ps) = restore ps ++ p.cells := by
  simp [restore]

theorem opening (q : Nat) (x : Atom) (v : x.val % 4 < 3) (live : step q x ≠ 96) :
    onset x ∧ step q x = 1 + x.val % 4 ∧ q ≠ 35 ∧ q ≠ 36 := by
  have h := permutation_mark x
  have al : x.val < 4 → toSlge x.val / 4 = 2 :=
    (by decide +kernel : ∀ a : Atom, a.val < 4 → toSlge a.val / 4 = 2) x
  have hl : 4 ≤ x.val := by
    by_cases ha : x.val < 4
    · exfalso
      exact live (by have b := permutation_bound x; simp [step,rawStep,al ha,h,v]; omega)
    · omega
  refine ⟨⟨hl,v⟩,?_⟩
  have b := permutation_bound x
  generalize eq : step q x = y at *
  simp only [step,rawStep,h,v,true_or,and_true,↓reduceIte] at eq
  repeat' first | omega | split at eq

theorem first_still (v : Nat) (x : Atom) (hv : v < 3) (s : still x)
    (live : step (1+v) x ≠ 96) :
    if lengthens v x then step (1+v) x = 4
    else 67 ≤ step (1+v) x ∧ step (1+v) x < 96 := by
  have aux : ∀ j : Fin 3, ∀ a : Atom, a.val % 4 = 3 → step (1 + j.val) a ≠ 96 →
    if lengthens j.val a then step (1+j.val) a = 4
    else 67 ≤ step (1+j.val) a ∧ step (1+j.val) a < 96 := by decide +kernel
  exact aux ⟨v,hv⟩ x s live

theorem more_still (q : Nat) (x : Atom) (s : still x) (live : step q x ≠ 96) :
    q ≠ 0 ∧ q ≠ 35 ∧ q ≠ 36 ∧
    (q = 4 → 6 ≤ step q x ∧ step q x < 35) ∧
    (67 ≤ q → step q x = 35) ∧ (6 ≤ q → q < 35 → step q x = 36) := by
  have b := permutation_bound x
  have t : toSlge x.val % 4 = 3 := (permutation_mark x).trans s
  generalize eq : step q x = y at *
  simp only [step,rawStep,t,show ¬3 < 3 by decide,↓reduceIte] at eq
  repeat' first | omega | split at eq

theorem prefix_step (q : Nat) (x : Atom) (ps : List Syllable)
    (ok : ValidStack q ps) (live : step q x ≠ 96) :
    ValidStack (step q x) (push x ps) ∧ restore (push x ps) = restore ps ++ [x] := by
  by_cases v : x.val % 4 < 3
  · obtain ⟨op,h,h35,h36⟩ := opening q x v live
    unfold push; simp only [v,↓reduceIte]
    refine ⟨⟨h,op,?_⟩, restore_cons _ _⟩
    cases ps with
    | nil => simp
    | cons p ps =>
      obtain ⟨hp,hw,ht⟩ := ok
      intro s hs
      rcases List.mem_cons.mp hs with rfl|hs
      · refine ⟨hw,?_⟩
        cases s <;> simp_all [Syllable.continues,Syllable.tracks]
      · exact ht s hs
  have stillX : still x := by unfold still; omega
  obtain ⟨n0,n35,n36,long,shortClosed,longClosed⟩ := more_still q x stillX live
  unfold push; simp only [v,↓reduceIte]
  cases ps with
  | nil => exact (n0 ok).elim
  | cons p ps =>
    obtain ⟨hp,hw,ht⟩ := ok
    cases p with
    | cv a =>
      change q = 1 + a.val % 4 at hp
      subst q
      change onset a at hw
      have hx := first_still (a.val % 4) x hw.2 stillX live
      cases e : lengthens (a.val % 4) x <;>
        simp only [e, Bool.false_eq_true, ↓reduceIte] at hx ⊢
      · refine ⟨⟨hx,⟨hw,stillX,e⟩,ht⟩,?_⟩
        simp [restore_cons,Syllable.cells]
      · refine ⟨⟨hx,⟨hw,stillX,e⟩,ht⟩,?_⟩
        simp [restore_cons,Syllable.cells]
    | cvv a b =>
      obtain ⟨a1,b1,l⟩ := hw
      refine ⟨⟨long hp,⟨a1,b1,l,stillX⟩,ht⟩,?_⟩
      simp [restore_cons,Syllable.cells]
    | cvc a b =>
      obtain ⟨a1,b1,l⟩ := hw
      refine ⟨⟨shortClosed hp.1,⟨a1,b1,l,stillX⟩,ht⟩,?_⟩
      simp [restore_cons,Syllable.cells]
    | cvvc a b c =>
      obtain ⟨a1,b1,l,c1⟩ := hw
      refine ⟨⟨longClosed hp.1 hp.2,⟨a1,b1,l,c1,stillX⟩,ht⟩,?_⟩
      simp [restore_cons,Syllable.cells]
    | cvcc _ _ _ => exact (n35 hp).elim
    | cvvcc _ _ _ _ => exact (n36 hp).elim

/-- Structural induction on the unconsumed cells. The input need not already
    carry a cut, a weight witness, a root, a dictionary match or a length bound. -/
theorem scan (wasl : Bool) (xs : List Atom) (q : Nat) (ps : List Syllable)
    (ok : ValidStack q ps) (alive : (machine wasl).run q xs ≠ 96) :
    let out := xs.foldl (fun acc x => push x acc) ps
    ValidStack ((machine wasl).run q xs) out ∧ restore out = restore ps ++ xs := by
  induction xs generalizing q ps with
  | nil => exact ⟨ok, (List.append_nil _).symm⟩
  | cons x xs ih =>
    change (machine wasl).run (step q x) xs ≠ 96 at alive
    have live : step q x ≠ 96 := by
      intro h
      exact alive (by rw [h,run_dead])
    obtain ⟨ok',h⟩ := prefix_step q x ps ok live
    obtain ⟨new,r⟩ := ih _ _ ok' alive
    refine ⟨new,?_⟩
    simpa only [List.foldl_cons,h,List.append_assoc,List.singleton_append] using r


theorem complete (wasl : Bool) (xs : List Atom)
    (licensed : (machine wasl).Licensed 0 xs) :
    Covers wasl xs (decompose xs) := by
  let q := (machine wasl).run 0 xs
  have hq : (machine wasl).final q = true := licensed
  have alive : q ≠ 96 := by
    intro eq
    rw [eq] at hq
    cases wasl <;> contradiction
  have notStart : q ≠ 0 := by
    intro eq
    rw [eq] at hq
    cases wasl <;> contradiction
  obtain ⟨ok,back⟩ := scan wasl xs 0 [] rfl alive
  change ValidStack q _ at ok
  refine ⟨?_,?_⟩
  · change restore _ = _
    exact back.trans (List.nil_append _)
  · unfold decompose
    cases h : xs.foldl (fun acc x => push x acc) ([] : List Syllable) with
    | nil => rw [h] at ok; exact (notStart ok).elim
    | cons p ps =>
      rw [h] at ok
      obtain ⟨track,well,rest⟩ := ok
      refine ⟨ps.reverse,p,List.reverse_cons,well,?_,?_⟩
      · intro hw
        subst wasl
        cases p <;> simp only [Syllable.continues,Syllable.tracks] at track ⊢
        all_goals first | trivial | (rw [track] at hq; contradiction)
      · intro z hz
        exact rest z (List.mem_reverse.mp hz)

theorem exact_domain (wasl : Bool) (xs : List Atom) :
    (machine wasl).Licensed 0 xs ↔
      ∃ out, segment wasl xs = some out ∧ Covers wasl xs out := by
  constructor
  · intro h
    exact ⟨_, by simp [segment,h], complete wasl xs h⟩
  · rintro ⟨out,h,_⟩
    unfold segment at h
    split at h <;> first | assumption | contradiction

theorem sound {wasl : Bool} {xs : List Atom} {out : List Syllable}
    (ok : segment wasl xs = some out) :
    (machine wasl).Licensed 0 xs ∧ Covers wasl xs out := by
  unfold segment at ok
  split at ok
  · rename_i h
    cases ok
    exact ⟨h,complete wasl xs h⟩
  · contradiction


/-- Conversely any locally well-formed cut is recovered by the algorithm.
    This lemma does not grant the machine's cross-syllable contact conditions. -/
theorem recover_one (p : Syllable) (ps : List Syllable) (h : p.well) :
    p.cells.foldl (fun t x => push x t) ps = p :: ps := by
  cases p <;> simp only [Syllable.well, onset, still] at h
  · simp [Syllable.cells, push, h.2]
  · simp [Syllable.cells, push, h.1.2, h.2.1, h.2.2]
  · simp [Syllable.cells, push, h.1.2, h.2.1, h.2.2]
  · simp [Syllable.cells, push, h.1.2, h.2.1, h.2.2.1, h.2.2.2]
  · simp [Syllable.cells, push, h.1.2, h.2.1, h.2.2.1, h.2.2.2]
  · simp [Syllable.cells, push, h.1.2, h.2.1, h.2.2.1, h.2.2.2.1, h.2.2.2.2]

theorem recover_all (out : List Syllable) (h : ∀ p ∈ out, p.well) (ps : List Syllable) :
    (out.flatMap Syllable.cells).foldl (fun t x => push x t) ps = out.reverse ++ ps := by
  induction out generalizing ps with
  | nil => rfl
  | cons p rest ih =>
    rw [List.flatMap_cons, List.foldl_append, recover_one p ps (h p (by simp)),
        ih (fun t ht => h t (List.mem_cons_of_mem p ht)), List.reverse_cons]
    simp

theorem canonical {wasl : Bool} {xs : List Atom} {out : List Syllable}
    (h : Covers wasl xs out) : decompose xs = out := by
  obtain ⟨r,pre,last,eq,well,_,rest⟩ := h
  have hall : ∀ s ∈ out, s.well := by
    rw [eq]
    intro s hs
    rcases List.mem_append.mp hs with h1|h2
    · exact (rest s h1).1
    · rw [List.mem_singleton.mp h2]
      exact well
  rw [← r, decompose, recover_all out hall]
  simp

theorem unique_coverage (wasl : Bool) (xs : List Atom)
    (h : (machine wasl).Licensed 0 xs) :
    ∃ out, Covers wasl xs out ∧ ∀ other, Covers wasl xs other → other = out :=
  ⟨_, complete wasl xs h, fun _ h' => (canonical h').symm⟩

example : ((segment true [112,91,72,29]).map (·.map (·.shape))) = some ["CVC","CV","CV"] := by
  decide +kernel
example : segment false [7] = none := by decide +kernel
example : segment false [85,3] = none := by decide +kernel
example : segment false [84,3,7,23,31] = none := by decide +kernel
example : segment true [84,3,7,23] = none := by decide +kernel
example : ((segment false [84,3,7,23]).map (·.map (·.shape))) = some ["CVVCC"] := by
  decide +kernel
example : ((segment false [84,7,23]).map (·.map (·.shape))) = some ["CVCC"] := by
  decide +kernel
example : ((segment true [85,107,80,111,86,111,23]).map (·.map (·.shape))) =
    some ["CVV","CVC","CVVC"] := by decide +kernel


/-- Every prefix, including [] and the whole input, avoids the dead state. -/
def AllLive (wasl : Bool) (xs : List Atom) : Prop :=
  ∀ u v, xs = u ++ v → (machine wasl).run 0 u ≠ 96

theorem prefixes_live (wasl : Bool) (xs : List Atom)
    (live : (machine wasl).run 0 xs ≠ 96) : AllLive wasl xs := by
  intro u v eq bad
  apply live
  rw [eq, Machine.run_append, bad, run_dead]

/-- The first bad edge is found from cells alone, without assuming a cut. -/
theorem dead_split (wasl : Bool) (xs : List Atom) (q : Nat)
    (initial : q ≠ 96) (dead : (machine wasl).run q xs = 96) :
    ∃ pre x rest, xs = pre ++ x :: rest ∧
      (machine wasl).run q pre ≠ 96 ∧ step ((machine wasl).run q pre) x = 96 := by
  induction xs generalizing q with
  | nil => exact (initial dead).elim
  | cons a xs ih =>
    by_cases hit : step q a = 96
    · exact ⟨[],a,xs,rfl,initial,hit⟩
    · obtain ⟨p,x,t,h,live,bad⟩ := ih (step q a) hit dead
      exact ⟨a :: p,x,t,congrArg (List.cons a) h,live,bad⟩

/-- Three disjoint outcomes for arbitrary A116 words, including the empty list.
    A bad edge is irreversible even if the rest of the input is replaced.
    A refused ending may still be repaired by extending the input. -/
theorem total_trichotomy (wasl : Bool) (xs : List Atom) :
    ((machine wasl).Licensed 0 xs ∧
      ∃ out, segment wasl xs = some out ∧ Covers wasl xs out ∧
        ∀ other, Covers wasl xs other → other = out) ∨
    ((machine wasl).run 0 xs = 96 ∧ segment wasl xs = none ∧
      ∃ pre x rest, xs = pre ++ x :: rest ∧ AllLive wasl pre ∧
        step ((machine wasl).run 0 pre) x = 96 ∧
        ∀ suffix, (machine wasl).run 0 (pre ++ x :: suffix) = 96 ∧
          segment wasl (pre ++ x :: suffix) = none) ∨
    (AllLive wasl xs ∧ (machine wasl).final ((machine wasl).run 0 xs) = false ∧
      segment wasl xs = none) := by
  have refused : (machine wasl).final 96 = false := by cases wasl <;> rfl
  by_cases dead : (machine wasl).run 0 xs = 96
  · obtain ⟨pre,x,rest,eq,live,bad⟩ := dead_split wasl xs 0 (by decide) dead
    have deny : ∀ ys, (machine wasl).run 0 ys = 96 → segment wasl ys = none := by
      intro ys stop
      simp [segment,Machine.Licensed,stop,refused]
    refine Or.inr (Or.inl ⟨dead,deny xs dead,pre,x,rest,eq,prefixes_live wasl pre live,bad,?_⟩)
    intro suffix
    have stop : (machine wasl).run 0 (pre ++ x :: suffix) = 96 := by
      rw [Machine.run_append]
      change (machine wasl).run (step ((machine wasl).run 0 pre) x) suffix = 96
      rw [bad, run_dead]
    exact ⟨stop,deny _ stop⟩
  · by_cases h : (machine wasl).Licensed 0 xs
    · exact Or.inl ⟨h,decompose xs,by simp [segment,h],complete wasl xs h,
          fun _ other => (canonical other).symm⟩
    · exact Or.inr (Or.inr ⟨prefixes_live wasl xs dead,Bool.eq_false_iff.mpr h,
          by simp [segment,h]⟩)

/- Cell-level contrast only. The second spelling-to-pronunciation alignment
   still requires an independent assimilation witness. -/
example : segment false [20,52,31,9] = none := by decide +kernel
example : segment false [20,52,11,9] =
    some [.cv 20, .cvc 52 11, .cv 9] := by decide +kernel


end Takmil.Phonology
