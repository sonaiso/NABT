import Std

/-!
Conditional transition policy. The abstract event starts at degree zero.
The first guard concerns realization in a formula. The next six guards
concern distinct steps. Their licenses, cues and vetoes are inputs. This
model establishes no lexical readings or real-world judgments.
-/
namespace TransitionGates
set_option autoImplicit false

structure Guard where
  licensed : Bool
  cue : Bool
  veto : Bool

def Guard.pass (g : Guard) : Bool := g.licensed && g.cue && !g.veto

theorem guard_iff (g : Guard) :
    g.pass = true ↔ g.licensed = true ∧ g.cue = true ∧ g.veto = false := by
  simp [Guard.pass, and_assoc]

/-- Count the uninterrupted initial sequence of successful transitions. -/
def progress : List Guard → Nat
  | [] => 0
  | g :: rest => if g.pass then progress rest + 1 else 0

structure Chain where
  realization : Guard
  d2 : Guard
  d3 : Guard
  d4 : Guard
  d5 : Guard
  d6 : Guard
  d7 : Guard

def Chain.steps (c : Chain) : List Guard :=
  [c.realization, c.d2, c.d3, c.d4, c.d5, c.d6, c.d7]

def degree (c : Chain) : Nat := progress c.steps

theorem abstract_event : progress [] = 0 := rfl

theorem no_skip_bound (xs : List Guard) : progress xs ≤ xs.length := by
  induction xs with
  | nil => exact Nat.le_refl _
  | cons g xs ih =>
    simp only [progress, List.length_cons]
    split <;> omega

theorem degree_bound (c : Chain) : degree c ≤ 7 := no_skip_bound c.steps

/-- Each transition requires both the previous degree and its own guard. -/
theorem next_iff (xs : List Guard) (i : Nat) (h : i < xs.length) :
    i + 1 ≤ progress xs ↔ i ≤ progress xs ∧ xs[i].pass = true := by
  induction xs generalizing i with
  | nil => simp at h
  | cons g xs ih =>
    cases i with
    | zero => by_cases ok : g.pass = true <;> simp [progress, ok]
    | succ i =>
      have hi : i < xs.length := by simpa using h
      by_cases ok : g.pass = true
      · simpa [progress, ok] using ih i hi
      · simp [progress, ok]

theorem transition_iff (c : Chain) (i : Nat) (hi : i < 7) :
    i + 1 ≤ degree c ↔ i ≤ degree c ∧ c.steps[i].licensed = true ∧
      c.steps[i].cue = true ∧ c.steps[i].veto = false := by
  exact (next_iff c.steps i hi).trans (and_congr Iff.rfl (guard_iff c.steps[i]))

theorem realization_iff (c : Chain) :
    1 ≤ degree c ↔ c.realization.pass = true := by
  exact (next_iff c.steps 0 (Nat.zero_lt_succ 6)).trans (and_iff_right (Nat.zero_le _))

theorem complete_iff (xs : List Guard) :
    progress xs = xs.length ↔ ∀ g ∈ xs, g.pass = true := by
  induction xs with
  | nil => simp [progress]
  | cons g xs ih =>
    by_cases ok : g.pass = true <;> simp [progress, ok, ih]

theorem missing_step_blocks_final (c : Chain) (g : Guard) (hg : g ∈ c.steps)
    (bad : g.licensed = false ∨ g.cue = false ∨ g.veto = true) : degree c < 7 := by
  refine Nat.lt_of_le_of_ne (degree_bound c) ?_
  intro h
  have ok := (guard_iff g).mp ((complete_iff c.steps).mp h g hg)
  simp [ok.1, ok.2.1, ok.2.2] at bad

theorem progress_take (xs : List Guard) (n : Nat) :
    progress (xs.take n) = min n (progress xs) := by
  induction xs generalizing n with
  | nil => simp [progress]
  | cons g xs ih =>
    cases n with
    | zero => simp [progress]
    | succ n =>
      by_cases ok : g.pass = true <;> simp [progress, ok, ih] <;> omega

theorem identical_prefix (xs ys : List Guard) (n : Nat) (same : xs.take n = ys.take n) :
    min n (progress xs) = min n (progress ys) := by
  rw [← progress_take, ← progress_take, same]

/-- Reverse inference is a separate operation. A later observation cannot
supply a reverse license or the distinct evidence required for that direction. -/
structure ReverseEvidence where
  license : Bool
  distinctWitness : Bool

def reversePass (observed : Bool) (r : ReverseEvidence) : Bool :=
  observed && r.license && r.distinctWitness

theorem reverse_needs_witness (observed : Bool) (r : ReverseEvidence)
    (h : reversePass observed r = true) :
    r.license = true ∧ r.distinctWitness = true := by
  simp [reversePass] at h
  exact ⟨h.1.2,h.2⟩

def ready : Guard := ⟨true, true, false⟩
def missing : Guard := ⟨true, false, false⟩
def full : Chain := ⟨ready, ready, ready, ready, ready, ready, ready⟩

theorem realization_does_not_entail_final :
    ∃ c : Chain, 1 ≤ degree c ∧ degree c ≠ 7 := by
  exact ⟨{ full with d2 := missing }, by decide⟩

theorem final_does_not_authorize_reverse :
    degree full = 7 ∧ reversePass true ⟨true, false⟩ = false := by decide

/-- The degree alone cannot reconstruct even the second guard. -/
theorem degree_loses_evidence :
    ∃ a b : Chain, degree a = degree b ∧ a.d2.cue ≠ b.d2.cue := by
  exact ⟨{ full with realization := missing },
    { full with realization := missing, d2 := missing }, by decide⟩

inductive Primary where
  | heard | analogy | defer
  deriving DecidableEq

structure Sources where
  heard : Bool
  regular : Bool
  primary : Primary

/-- The finite ledger lists forms witnessed at the already fixed scope.
Priority chooses the label while both support flags remain available. -/
def classify (db : List String) (form : String) (regular : Bool) : Sources :=
  let h := decide (form ∈ db)
  ⟨h, regular, if h then .heard else if regular then .analogy else .defer⟩

theorem primary_heard (db : List String) (f : String) (r : Bool) :
    (classify db f r).primary = .heard ↔ f ∈ db := by
  by_cases h : f ∈ db <;> cases r <;> simp [classify, h]

theorem primary_analogy (db : List String) (f : String) (r : Bool) :
    (classify db f r).primary = .analogy ↔ f ∉ db ∧ r = true := by
  by_cases h : f ∈ db <;> cases r <;> simp [classify, h]

theorem primary_defer (db : List String) (f : String) (r : Bool) :
    (classify db f r).primary = .defer ↔ f ∉ db ∧ r = false := by
  by_cases h : f ∈ db <;> cases r <;> simp [classify, h]

theorem preserve_support (db : List String) (f : String) (r : Bool) :
    (classify db f r).heard = decide (f ∈ db) ∧ (classify db f r).regular = r :=
  ⟨rfl, rfl⟩

theorem both_sources (db : List String) (f : String) (h : f ∈ db) :
    (classify db f true).primary = .heard ∧
    (classify db f true).heard = true ∧ (classify db f true).regular = true := by
  simp [classify, h]

/-- Odd parity includes three positives. It cannot enforce exactly one. -/
theorem xor_counterexample :
    Bool.xor (Bool.xor true true) true = true ∧
    ([true, true, true].filter id).length ≠ 1 := by decide

inductive Status where
  | supported | defer
  deriving DecidableEq

/-- Missing responsibility evidence leaves the judgment open at every degree. -/
def responsibility (c : Chain) (evidence : Bool) : Status :=
  if degree c = 7 ∧ evidence = true then .supported else .defer

theorem responsibility_iff (c : Chain) (evidence : Bool) :
    responsibility c evidence = .supported ↔ degree c = 7 ∧ evidence = true := by
  simp [responsibility]

theorem no_evidence_defers (c : Chain) : responsibility c false = .defer := by
  simp [responsibility]

theorem total_status_not_universal_responsibility :
    (∀ c e, responsibility c e = .supported ∨ responsibility c e = .defer) ∧
    ¬ (∀ c e, responsibility c e = .supported) := by
  constructor
  · intro c e
    unfold responsibility
    split <;> simp
  · intro all
    have h := all full false
    rw [no_evidence_defers] at h
    cases h

end TransitionGates
