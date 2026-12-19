import Nabt.Law

/-!
Partial pointing over the fixed A116 alphabet. Each position supplies exactly
the atoms allowed by the evidence at that position. The independent reference
is the Cartesian product filtered by a complete run of the public law.
No result here assigns a meaning or certifies the construction of the masks.
-/
namespace Nabt.MarkMask

set_option autoImplicit false

inductive Mode where
  | ibtida | wasl | fasl | waqf
  deriving DecidableEq, Repr

/-- From state zero, an accepted run is nonempty and its first step is live.
For ibtida the whole path must still satisfy the pause endpoint. -/
def endpoint : Mode → Nat → Bool
  | .ibtida, q => Law.finalWaqf q
  | .wasl, q => Law.finalWasl q
  | .fasl, q => Law.finalWasl q && (Law.rawStep q 116 != 96)
  | .waqf, q => Law.finalWaqf q

def accepts (mode : Mode) (q : Nat) (xs : List Atom) : Bool :=
  endpoint mode ((Law.machine false).run q xs)

def Fits : List (List Atom) → List Atom → Prop
  | [], [] => True
  | choices :: masks, a :: xs => a ∈ choices ∧ Fits masks xs
  | _, _ => False

def completions : List (List Atom) → List (List Atom)
  | [] => [[]]
  | choices :: masks => choices.flatMap fun a => (completions masks).map (a :: ·)

def enumeration (mode : Mode) (q : Nat) (masks : List (List Atom)) : List (List Atom) :=
  (completions masks).filter (accepts mode q)

/-- Each labelled transition contributes separately, including when several
distinct marks reach the same state. -/
def count (mode : Mode) : Nat → List (List Atom) → Nat
  | q, [] => if endpoint mode q then 1 else 0
  | q, choices :: masks =>
    (choices.map fun a => count mode (Law.step q a) masks).sum

theorem count_eq_enumeration_length (mode : Mode) (q : Nat) (masks : List (List Atom)) :
    count mode q masks = (enumeration mode q masks).length := by
  induction masks generalizing q with
  | nil =>
    cases h : endpoint mode q <;>
      simp [count, enumeration, completions, accepts, Machine.run, h]
  | cons choices masks ih =>
    rw [count, enumeration, completions, List.filter_flatMap, List.length_flatMap]
    apply congrArg (fun ns : List Nat => ns.sum)
    apply List.map_congr_left
    intro a _
    have hp : accepts mode q ∘ (a :: ·) = accepts mode (Law.step q a) := by
      funext xs
      rfl
    rw [List.filter_map, List.length_map, hp]
    exact ih (Law.step q a)

theorem mem_completions_iff (masks : List (List Atom)) (xs : List Atom) :
    xs ∈ completions masks ↔ Fits masks xs := by
  induction masks generalizing xs with
  | nil => cases xs <;> simp [completions, Fits]
  | cons choices masks ih =>
    rw [completions]
    constructor
    · intro h
      obtain ⟨a, ha, hs⟩ := List.mem_flatMap.mp h
      obtain ⟨ys, hy, rfl⟩ := List.mem_map.mp hs
      exact ⟨ha, (ih ys).mp hy⟩
    · intro h
      cases xs with
      | nil => exact False.elim h
      | cons a ys =>
        rw [Fits] at h
        exact List.mem_flatMap.mpr ⟨a, h.1, List.mem_map.mpr ⟨ys, (ih ys).mpr h.2, rfl⟩⟩

theorem mem_enumeration_iff (mode : Mode) (q : Nat) (masks : List (List Atom))
    (xs : List Atom) :
    xs ∈ enumeration mode q masks ↔ Fits masks xs ∧ accepts mode q xs = true := by
  rw [enumeration, List.mem_filter, mem_completions_iff]

theorem completions_nodup (masks : List (List Atom))
    (hd : ∀ choices ∈ masks, choices.Nodup) : (completions masks).Nodup := by
  induction masks with
  | nil => simp [completions]
  | cons choices masks ih =>
    have hc := hd choices (by simp)
    have ht := ih (fun c h => hd c (List.mem_cons_of_mem _ h))
    rw [completions]
    apply List.pairwise_flatMap.mpr
    constructor
    · intro a _
      exact ht.map (a :: ·) (fun _ _ h hxy => h (List.cons.inj hxy).2)
    · apply hc.imp
      intro a b hab x hx y hy hxy
      obtain ⟨xs, _, rfl⟩ := List.mem_map.mp hx
      obtain ⟨ys, _, rfl⟩ := List.mem_map.mp hy
      exact hab (List.cons.inj hxy).1

theorem enumeration_nodup (mode : Mode) (q : Nat) (masks : List (List Atom))
    (hd : ∀ choices ∈ masks, choices.Nodup) : (enumeration mode q masks).Nodup :=
  (completions_nodup masks hd).filter _

/-- Pruning the absorbing state removes no accepted continuations. -/
theorem count_dead (mode : Mode) (masks : List (List Atom)) :
    count mode 96 masks = 0 := by
  have hdead : endpoint mode 96 = false := by cases mode <;> decide
  have he : enumeration mode 96 masks = [] := by
    apply List.eq_nil_iff_forall_not_mem.mpr
    intro xs hx
    have hh := ((mem_enumeration_iff mode 96 masks xs).mp hx).2
    rw [accepts, Law.run_dead, hdead] at hh
    cases hh
  rw [count_eq_enumeration_length, he, List.length_nil]

/-- A singleton count identifies a unique licensed completion even if a
caller supplied redundant alternatives at some positions. -/
theorem count_one_unique (mode : Mode) (q : Nat) (masks : List (List Atom))
    (h : count mode q masks = 1) :
    ∃ xs, Fits masks xs ∧ accepts mode q xs = true ∧
      ∀ ys, Fits masks ys → accepts mode q ys = true → ys = xs := by
  rw [count_eq_enumeration_length, List.length_eq_one_iff] at h
  obtain ⟨xs, hx⟩ := h
  have hm := (mem_enumeration_iff mode q masks xs).mp (by rw [hx]; simp)
  refine ⟨xs, hm.1, hm.2, ?_⟩
  intro ys hy ha
  have hmem := (mem_enumeration_iff mode q masks ys).mpr ⟨hy, ha⟩
  rwa [hx, List.mem_singleton] at hmem

def fullMask (c : Carrier) : List Atom :=
  (List.finRange 4).map fun m => (Cell.mk c m).encode

set_option maxRecDepth 4096 in
theorem fullMask_nodup : ∀ c : Carrier, (fullMask c).Nodup := by decide +kernel

/-- Two unmarked carriers cannot probe the difference between connected
and pause endpoints. The following three-carrier masks exercise it. -/
def fourCounts (masks : List (List Atom)) : List Nat :=
  [Mode.ibtida, .wasl, .fasl, .waqf].map fun mode => count mode 0 masks

set_option maxRecDepth 8192 in
theorem bint_fixed : fourCounts [[6], [99], [11]] = [1, 0, 0, 1] := by
  decide +kernel

set_option maxRecDepth 8192 in
set_option maxHeartbeats 2000000 in
theorem bint_unmarked :
    fourCounts [fullMask 1, fullMask 24, fullMask 2] = [48, 45, 45, 48] := by
  decide +kernel

/-- Four rows of 841 counts. In each row the left carrier varies slowest. -/
def exportMasks : IO Unit := do
  let carriers := List.finRange 29
  for mode in [Mode.ibtida, .wasl, .fasl, .waqf] do
    IO.println (carriers.flatMap fun c =>
      carriers.map fun d => count mode 0 [fullMask c, fullMask d])

end Nabt.MarkMask
