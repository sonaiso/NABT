import Nabt.ComputedFDE

/-!
Computed cumulative goals over an explicitly fixed, finite support language.
Truth disjunction and information accumulation are different operations.
Signed support families retain their scope, interpretation and witness validity
as premises. These theorems do not certify an HTML report, an external witness,
a learned model, or the complete Python goal/NTP implementation.
-/
namespace Nabt.ComputedGoalContract
open Nabt.ComputedFDE

/-- Evidence accumulation joins each sign independently. -/
def joinInfo (a b : Value) : Value := ⟨a.pos || b.pos, a.neg || b.neg⟩
def accumulate (a b : Provenance) : Provenance :=
  ⟨alternatives a.pos b.pos, alternatives a.neg b.neg⟩

theorem accumulate_interpretation (av : Nat → Bool) (a b : Provenance) :
    interpret av (accumulate a b) = joinInfo (interpret av a) (interpret av b) := by
  simp [interpret, accumulate, joinInfo, alternatives_supported]

theorem joinInfo_commutative (a b : Value) : joinInfo a b = joinInfo b a := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> rfl

theorem joinInfo_associative (a b c : Value) :
    joinInfo (joinInfo a b) c = joinInfo a (joinInfo b c) := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩; rcases c with ⟨cp, cn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> cases cp <;> cases cn <;> rfl

theorem joinInfo_idempotent (a : Value) : joinInfo a a = a := by
  rcases a with ⟨ap, an⟩; cases ap <;> cases an <;> rfl

theorem accumulate_semantic_idempotence (av : Nat → Bool) (a : Provenance) :
    interpret av (accumulate a a) = interpret av a := by
  rw [accumulate_interpretation, joinInfo_idempotent]

theorem accumulate_semantic_associativity (av : Nat → Bool) (a b c : Provenance) :
    interpret av (accumulate (accumulate a b) c) =
      interpret av (accumulate a (accumulate b c)) := by
  simp only [accumulate_interpretation, joinInfo_associative]

theorem joinInfo_contains_left (a b : Value) : InfoLE a (joinInfo a b) := by
  constructor <;> intro h <;> simp [joinInfo, h]

theorem accumulate_preserves_both_signs (av : Nat → Bool) (a b : Provenance) :
    InfoLE (interpret av a) (interpret av (accumulate a b)) := by
  rw [accumulate_interpretation]
  exact joinInfo_contains_left _ _

theorem repeated_alternative_adds_no_support (av : Nat → Bool) (ss : Family) :
    Supported av (alternatives ss ss) ↔ Supported av ss := by
  rw [alternatives_supported]
  exact ⟨fun h => h.elim id id, Or.inl⟩

theorem path_composition_associative (av : Nat → Bool) (a b c : Family) :
    Supported av (products (products a b) c) ↔
      Supported av (products a (products b c)) := by
  simp only [products_supported]
  exact and_assoc

theorem path_composition_distributes (av : Nat → Bool) (a b c : Family) :
    Supported av (products a (alternatives b c)) ↔
      Supported av (alternatives (products a b) (products a c)) := by
  simp only [products_supported, alternatives_supported]
  exact and_or_left

theorem support_monotone_in_availability (av av' : Nat → Bool) (ss : Family)
    (hle : ∀ x, av x = true → av' x = true) :
    Supported av ss → Supported av' ss := by
  rintro ⟨s, hs, hv⟩
  exact ⟨s, hs, fun x hx => hle x (hv x hx)⟩

theorem evidence_addition_info_monotone (av : Nat → Bool) (p : Provenance)
    (added : Support) : InfoLE (interpret av p) (interpret (extend av added) p) := by
  constructor
  · intro h
    have hpos : Supported av p.pos := by simpa [interpret] using h
    simpa [interpret] using additions_preserve_existing_support av p.pos added hpos
  · intro h
    have hneg : Supported av p.neg := by simpa [interpret] using h
    simpa [interpret] using additions_preserve_existing_support av p.neg added hneg

/-- Contrary evidence can invalidate completion while information grows. -/
theorem clean_truth_not_information_monotone :
    InfoLE T B ∧ uncontested T = true ∧ uncontested B = false := by
  simp [InfoLE, T, B, uncontested]

theorem accumulation_is_not_truth_disjunction : joinInfo T F ≠ vor T F := by decide

theorem gap_empty_iff_all_available (av : Nat → Bool) (s : Support) :
    gap av s = [] ↔ AvailableSupport av s := by
  simp [gap, List.filter_eq_nil_iff, AvailableSupport]

theorem gap_empty_iff_subset_live (av : Nat → Bool) (s live : Support)
    (h : ∀ x, av x = true ↔ x ∈ live) :
    gap av s = [] ↔ Nabt.ComputedFDE.Subset s live := by
  rw [gap_empty_iff_all_available]
  constructor
  · intro hv x hx; exact (h x).mp (hv x hx)
  · intro hs x hx; exact (h x).mpr (hs x hx)

/-- All entries of one support row have weight one; no signed -1 shortcut. -/
def activeCount (av : Nat → Bool) (s : Support) : Nat := s.countP av

theorem threshold_equals_conjunction (av : Nat → Bool) (s : Support) :
    activeCount av s = s.length ↔ AvailableSupport av s := by
  exact List.countP_eq_length

theorem threshold_at_least_equals_conjunction (av : Nat → Bool) (s : Support) :
    s.length ≤ activeCount av s ↔ AvailableSupport av s := by
  rw [← threshold_equals_conjunction]
  have h : activeCount av s ≤ s.length := List.countP_le_length
  omega

theorem threshold_alternatives_exact (av : Nat → Bool) (ss : Family) :
    (∃ s ∈ ss, s.length ≤ activeCount av s) ↔ Supported av ss := by
  simp only [threshold_at_least_equals_conjunction, Supported]

/-- Signed delta for a changed row entry, over integers to represent withdrawal. -/
def bitInt (b : Bool) : Int := if b then 1 else 0

theorem incremental_counter_one_entry (old new : Bool) (tailCount : Nat) :
    (Int.ofNat (tailCount + (if new then 1 else 0))) =
      Int.ofNat (tailCount + (if old then 1 else 0)) + (bitInt new - bitInt old) := by
  cases old <;> cases new <;> simp [bitInt] <;> omega

/-- Freshness is separate from truth and dependency completion. -/
structure GoalObservation where
  value : Value
  dependencies : List Value
  version : Nat
  frame : Nat
  law : Nat
  deriving DecidableEq, Repr

def goalDone (g : GoalObservation) (currentVersion currentFrame currentLaw : Nat) : Bool :=
  uncontested g.value && g.dependencies.all uncontested &&
    decide (g.version = currentVersion) && decide (g.frame = currentFrame) &&
    decide (g.law = currentLaw)

theorem goal_done_exact (g : GoalObservation) (v f l : Nat) :
    goalDone g v f l = true ↔
      uncontested g.value = true ∧
      (∀ d ∈ g.dependencies, uncontested d = true) ∧
      g.version = v ∧ g.frame = f ∧ g.law = l := by
  simp [goalDone, List.all_eq_true, and_assoc]

theorem goal_done_requires_clean_truth (g : GoalObservation) (v f l : Nat)
    (h : goalDone g v f l = true) : uncontested g.value = true :=
  ((goal_done_exact g v f l).mp h).1

theorem goal_done_requires_dependencies (g : GoalObservation) (v f l : Nat)
    (h : goalDone g v f l = true) : ∀ d ∈ g.dependencies, uncontested d = true :=
  ((goal_done_exact g v f l).mp h).2.1

theorem stale_version_blocks_goal (g : GoalObservation) (v f l : Nat)
    (h : g.version ≠ v) : goalDone g v f l = false := by simp [goalDone, h]

theorem wrong_frame_blocks_goal (g : GoalObservation) (v f l : Nat)
    (h : g.frame ≠ f) : goalDone g v f l = false := by simp [goalDone, h]

theorem wrong_law_blocks_goal (g : GoalObservation) (v f l : Nat)
    (h : g.law ≠ l) : goalDone g v f l = false := by simp [goalDone, h]

theorem conflicted_goal_is_not_done (deps : List Value) (v f l : Nat) :
    goalDone ⟨B, deps, v, f, l⟩ v f l = false := by
  simp [goalDone, uncontested, B]

theorem missing_dependency_blocks_goal (g : GoalObservation) (v f l : Nat)
    (h : N ∈ g.dependencies) : goalDone g v f l = false := by
  cases hv : goalDone g v f l with
  | false => rfl
  | true =>
      have hd := goal_done_requires_dependencies g v f l hv N h
      simp [uncontested, N] at hd

/-- One whole prerequisite plan suffices; an empty family rejects and an empty
plan is a direct route. The enclosing owner supplies the receipt guards. -/
def goalPlansDone (value : Value) (plans : List (List Value))
    (current verified : Bool) : Bool :=
  current && verified && uncontested value && plans.any (fun plan => plan.all uncontested)

theorem goal_plans_done_exact (value : Value) (plans : List (List Value))
    (current verified : Bool) :
    goalPlansDone value plans current verified = true ↔
      current = true ∧ verified = true ∧ uncontested value = true ∧
      ∃ plan ∈ plans, ∀ dependency ∈ plan, uncontested dependency = true := by
  simp [goalPlansDone, List.any_eq_true, List.all_eq_true, and_assoc]

theorem no_prerequisite_plan_blocks_goal (value : Value) (current verified : Bool) :
    goalPlansDone value [] current verified = false := by simp [goalPlansDone]

theorem direct_prerequisite_plan_suffices (value : Value) (plans : List (List Value))
    (current verified : Bool) (h : [] ∈ plans) :
    goalPlansDone value plans current verified = (current && verified && uncontested value) := by
  have hp : plans.any (fun plan => plan.all uncontested) = true := by
    exact List.any_eq_true.mpr ⟨[], h, rfl⟩
  simp [goalPlansDone, hp]

theorem alternative_plans_are_not_their_union :
    goalPlansDone T [[T], [N]] true true = true ∧
    goalPlansDone T [[T, N]] true true = false := by decide

theorem conflicting_alternative_goal_is_not_done (plans : List (List Value))
    (current verified : Bool) : goalPlansDone B plans current verified = false := by
  simp [goalPlansDone, uncontested, B]

theorem stale_or_unverified_alternative_goal_blocked (value : Value)
    (plans : List (List Value)) (current verified : Bool)
    (h : current = false ∨ verified = false) :
    goalPlansDone value plans current verified = false := by
  rcases h with hc | hv
  · simp [goalPlansDone, hc]
  · simp [goalPlansDone, hv]

theorem all_plans_have_missing_dependency_blocks_goal (value : Value)
    (plans : List (List Value)) (current verified : Bool)
    (h : ∀ plan ∈ plans, ∃ dependency ∈ plan, uncontested dependency = false) :
    goalPlansDone value plans current verified = false := by
  cases he : goalPlansDone value plans current verified with
  | false => rfl
  | true =>
      obtain ⟨plan, hp, hall⟩ := ((goal_plans_done_exact value plans current verified).mp he).2.2.2
      obtain ⟨dependency, hd, hfalse⟩ := h plan hp
      have htrue := hall dependency hd
      simp [hfalse] at htrue

theorem restored_unreviewed_evidence_inactive (l : Ledger) (id : Nat) :
    refAvailability (restore l id) (fun _ => currentRef (restore l id) id) id = false := by
  simp [refAvailability, ValidRef, currentRef, restore]

theorem restored_unreviewed_path_cannot_finish (l : Ledger) (refs : Nat → EvidenceRef)
    (id : Nat) (ss : Family) (necessary : ∀ s ∈ ss, ∃ x ∈ s, (refs x).id = id) :
    ¬ Supported (refAvailability (restore l id) refs) ss := by
  rintro ⟨s, hs, hv⟩
  obtain ⟨x, hx, hid⟩ := necessary s hs
  have hr : ValidRef (restore l id) (refs x) := by
    simpa [refAvailability] using hv x hx
  exact restored_ref_pending l id (refs x) hid hr

end Nabt.ComputedGoalContract
