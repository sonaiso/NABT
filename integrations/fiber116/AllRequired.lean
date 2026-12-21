import Std

/-!
A concrete instance of the continuation criterion in Minimum.lean.
The profile here has one Boolean observation and no additional queries.
A command may set exactly one witness bit to false (withdraw) or true
(restore). These operations are available independently at every state.
The result counts distinguishable live ledgers for this conjunctive rule.
It neither counts linguistic meanings nor establishes a neural width bound.
-/
namespace Nabt.Fiber.AllRequired
set_option autoImplicit false

abbrev Live (n : Nat) := Fin n → Bool
abbrev Command (n : Nat) := Fin n × Bool

variable {n : Nat}

def step (s : Live n) (c : Command n) : Live n :=
  fun j => if j = c.1 then c.2 else s j

def run (s : Live n) (w : List (Command n)) : Live n := w.foldl step s

def verdict (s : Live n) : Bool := (List.finRange n).all s

def profile (s : Live n) (w : List (Command n)) : Bool := verdict (run s w)

def write (t : Live n) (ids : List (Fin n)) : List (Command n) :=
  ids.map (fun i => (i,t i))

theorem reads_true (s : Live n) : verdict s = true ↔ ∀ i, s i = true := by
  simp [verdict,List.all_eq_true,List.mem_finRange]

theorem write_spec (s t : Live n) (ids : List (Fin n)) (j : Fin n) :
    run s (write t ids) j = if j ∈ ids then t j else s j := by
  induction ids generalizing s with
  | nil => simp [run,write]
  | cons i is ih =>
    change run (step s (i,t i)) (write t is) j = _
    rw [ih]
    by_cases same : j = i
    · subst j
      simp [step]
    · simp [step,same]

/-- This rules out an unreachable-state explanation of the lower bound. -/
theorem reachable (s t : Live n) :
    run s (write t (List.finRange n)) = t := by
  funext i
  simp [write_spec,List.mem_finRange]

def restoreExcept (i : Fin n) : List (Command n) :=
  write (fun _ => true) ((List.finRange n).erase i)

theorem trace_length (i : Fin n) : (restoreExcept i).length = n-1 := by
  rw [restoreExcept,write,List.length_map,List.length_erase_of_mem (List.mem_finRange i),
      List.length_finRange]

theorem isolate (s : Live n) (i : Fin n) :
    profile s (restoreExcept i) = s i := by
  apply Bool.eq_iff_iff.mpr
  unfold profile
  rw [reads_true]
  constructor
  · intro h
    simpa [restoreExcept,write_spec,(List.nodup_finRange n).not_mem_erase (a := i)] using h i
  · intro hs j
    by_cases same : j = i
    · subst j
      simp [restoreExcept,write_spec,hs]
    · have mem := (List.mem_erase_of_ne same).mpr (List.mem_finRange j)
      simp [restoreExcept,write_spec,mem]

theorem distinguish {s t : Live n} (ne : s ≠ t) :
    ∃ i : Fin n, (restoreExcept i).length = n-1 ∧
      profile s (restoreExcept i) ≠ profile t (restoreExcept i) := by
  have h : ¬∀ i, s i = t i := fun h => ne (funext h)
  obtain ⟨i,diff⟩ := Classical.not_forall.mp h
  exact ⟨i,trace_length i,by rw [isolate,isolate]; exact diff⟩

theorem exact_profile {s t : Live n} : profile s = profile t ↔ s = t := by
  constructor
  · intro h
    funext i
    exact (isolate s i).symm.trans ((congrFun h (restoreExcept i)).trans (isolate t i))
  · exact congrArg profile

def Sufficient {C : Type} (encode : Live n → C) : Prop :=
  ∀ s t, encode s = encode t → profile s = profile t

theorem sufficient_iff {C : Type} (encode : Live n → C) :
    Sufficient encode ↔ Function.Injective encode :=
  ⟨fun h _ _ he => exact_profile.mp (h _ _ he),
   fun h _ _ he => exact_profile.mpr (h he)⟩

/-- An explicit finite code using one bit per witness. -/
def code : {k : Nat} → Live k → Fin (2^k)
  | 0, _ => ⟨0,by decide +kernel⟩
  | k+1, s =>
    let tail := code (k := k) (fun j => s j.succ)
    ⟨if s 0 then 2^k + tail.val else tail.val,by
      rw [Nat.pow_succ]
      have := tail.isLt
      split <;> omega⟩

theorem code_injective (k : Nat) : Function.Injective (code (k := k)) := by
  induction k with
  | zero =>
    intro s t _
    funext i
    exact Fin.elim0 i
  | succ k ih =>
    intro s t same
    have e := congrArg Fin.val same
    let a := code (k := k) (fun j => s j.succ)
    let b := code (k := k) (fun j => t j.succ)
    change (if s 0 then 2^k + a.val else a.val) =
           (if t 0 then 2^k + b.val else b.val) at e
    have pair : s 0 = t 0 ∧ a.val = b.val := by
      have ha := a.isLt
      have hb := b.isLt
      cases hs : s 0 <;> cases ht : t 0 <;> simp [hs,ht] at e ⊢ <;> omega
    have tail : (fun j : Fin k => s j.succ) = (fun j : Fin k => t j.succ) :=
      ih (Fin.ext pair.2)
    funext i
    cases i using Fin.cases with
    | zero => exact pair.1
    | succ j => exact congrFun tail j

/-- Exhibit 2^n distinct live assignments independently of the upper code. -/
def assignment (x : Fin (2^n)) : Live n :=
  fun i => (BitVec.ofFin x)[i.val]

theorem assignment_injective (k : Nat) : Function.Injective (assignment (n := k)) := by
  intro x y h
  have e : BitVec.ofFin x = BitVec.ofFin y := by
    apply BitVec.eq_of_getElem_eq
    exact fun i hi => congrFun h ⟨i,hi⟩
  exact congrArg BitVec.toFin e

theorem capacity {a b : Nat} (f : Fin a → Fin b) (hf : Function.Injective f) : a ≤ b := by
  have unique : ((List.finRange a).map f).Nodup :=
    List.Pairwise.map f (fun _ _ h e => h (hf e)) (List.nodup_finRange a)
  have sub : (List.finRange a).map f ⊆ List.finRange b := fun _ _ => List.mem_finRange _
  simpa using unique.length_le_of_subset sub

theorem minimum (n k : Nat) :
    (∃ encode : Live n → Fin k, Sufficient encode) ↔ 2^n ≤ k := by
  constructor
  · rintro ⟨enc,h⟩
    have fi := (sufficient_iff enc).mp h
    exact capacity (fun i => enc (assignment i))
      (fun _ _ he => assignment_injective n (fi he))
  · intro le
    refine ⟨fun s => Fin.castLE le (code s),(sufficient_iff _).mpr ?_⟩
    intro x y e
    exact code_injective n (Fin.ext (congrArg (@Fin.val k) e))

theorem eight (k : Nat) : (∃ c : Live 8 → Fin k, Sufficient c) ↔ 256 ≤ k :=
  minimum 8 k

theorem six (k : Nat) : (∃ c : Live 6 → Fin k, Sufficient c) ↔ 64 ≤ k :=
  minimum 6 k

example : ∃ c : Live 8 → Fin 256, Sufficient c := (eight _).mpr (by decide +kernel)
example : ¬∃ c : Live 8 → Fin 255, Sufficient c := fun h => absurd ((eight 255).mp h) (by decide +kernel)
example : ∃ c : Live 6 → Fin 64, Sufficient c := (six _).mpr (by decide +kernel)
example : ¬∃ c : Live 6 → Fin 63, Sufficient c := fun h => absurd ((six 63).mp h) (by decide +kernel)

/-- No untouched witness can acquire support from changing another. -/
theorem untouched (s : Live n) (w : List (Command n)) (i : Fin n)
    (h : i ∉ w.map Prod.fst) : run s w i = s i := by
  induction w generalizing s with
  | nil => rfl
  | cons a w ih =>
    simp only [List.map_cons,List.mem_cons,not_or] at h
    change run (step s a) w i = _
    rw [ih _ h.2]
    simp [step,h.1]

theorem too_short (s : Live n) (w : List (Command n)) (i : Fin n)
    (others : ∀ j, j ≠ i → s j = false) (lt : w.length < n-1) :
    profile s w = false := by
  apply Bool.eq_false_iff.mpr
  intro yes
  have all := (reads_true _).mp yes
  have sub : (List.finRange n).erase i ⊆ w.map Prod.fst := by
    intro j hj
    have ne : j ≠ i := by
      intro eq
      subst j
      exact (List.nodup_finRange n).not_mem_erase hj
    apply Classical.byContradiction
    intro no
    have contra := all j
    rw [untouched s w j no,others j ne] at contra
    cases contra
  have le := ((List.nodup_finRange n).erase i).length_le_of_subset sub
  rw [List.length_erase_of_mem (List.mem_finRange i),List.length_finRange,
      List.length_map] at le
  exact Nat.not_le_of_gt lt le

/-- The empty state and a singleton require n-1 operations to distinguish.
Both parts include n=1, when the initial verdict already distinguishes. -/
theorem tight (i : Fin n) :
    let s : Live n := fun _ => false
    let t : Live n := fun j => decide (j = i)
    (∀ w, w.length < n-1 → profile s w = profile t w) ∧
    (restoreExcept i).length = n-1 ∧ profile s (restoreExcept i) ≠ profile t (restoreExcept i) := by
  intro s t
  refine ⟨?_,trace_length i,?_⟩
  · intro w hw
    exact (too_short s w i (fun _ _ => rfl) hw).trans
      (too_short t w i (fun j ne => by simp [t,ne]) hw).symm
  · simp [isolate,s,t]

/-- Restricting the command family changes the minimum. In the absence of
all restoration, two already incomplete ledgers remain indistinguishable. -/
theorem no_repair (s : Live n) (h : verdict s = false)
    (w : List (Command n)) (only : ∀ c ∈ w, c.2 = false) : profile s w = false := by
  induction w generalizing s with
  | nil => exact h
  | cons c w ih =>
    change profile (step s c) w = false
    apply ih
    · apply Bool.eq_false_iff.mpr
      intro yes
      have v := (reads_true _).mp yes c.1
      simp [step,only c (by simp)] at v
    · exact fun a ha => only a (List.mem_cons_of_mem _ ha)

end Nabt.Fiber.AllRequired
