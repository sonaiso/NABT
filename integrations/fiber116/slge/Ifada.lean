import Init

/-!
Question-relative completion in a fixed finite grammar.
A route lists conjunctive obligations. The routes of a reading are alternatives.
Conditions and positive certificates of blocker clearance are evidence IDs.
Changing the blocker policy, context, or text requires rebuilding the readings.
The reference predicate is supplied separately. It is never inferred from
unanimity, the score, or the presence of a familiar surface expression.
-/
namespace Ifada

structure Reading where
  id : Nat
  routes : List (List Nat)
  deriving DecidableEq

abbrev Evidence := Nat → Prop
abbrev Query (α : Type) := Reading → Option α

def Licensed (r : Reading) (e : Evidence) : Prop :=
  ∃ s ∈ r.routes, ∀ w ∈ s, e w

def Active (rs : List Reading) (e : Evidence) (r : Reading) : Prop :=
  r ∈ rs ∧ Licensed r e

def Live (rs : List Reading) (e : Evidence) : Prop :=
  ∃ r, Active rs e r

/-- A missing projection prevents a determinate answer even if the reading passes. -/
def Determines {α : Type} (rs : List Reading) (e : Evidence)
    (q : Query α) (a : α) : Prop :=
  Live rs e ∧ ∀ r, Active rs e r → q r = some a

/-- Exact coverage is relative to an external set of eligible readings. -/
def Covers (ref : Reading → Prop) (rs : List Reading) (e : Evidence) : Prop :=
  ∀ r, Active rs e r ↔ ref r ∧ Licensed r e

def Certified {α : Type} (ref : Reading → Prop) (rs : List Reading)
    (e : Evidence) (q : Query α) (a : α) : Prop :=
  Covers ref rs e ∧ Determines rs e q a

variable {α β : Type} {xs ys : List Reading} {e : Evidence}
         {q : Query α} {a b : α} {ref : Reading → Prop}

theorem relative_soundness (h : Certified ref xs e q a) :
    (∃ r, ref r ∧ Licensed r e) ∧
    (∀ r, ref r → Licensed r e → q r = some a) := by
  obtain ⟨r, hr⟩ := h.2.1
  exact ⟨⟨r, (h.1 r).mp hr⟩,
         fun x hx hxe => h.2.2 x ((h.1 x).mpr ⟨hx,hxe⟩)⟩

theorem unique_answer (h : Determines xs e q a) (k : Determines xs e q b) :
    a = b := by
  obtain ⟨r, hr⟩ := h.1
  exact Option.some.inj ((h.2 r hr).symm.trans (k.2 r hr))

theorem no_vacuous_answer (h : ¬ Live xs e) : ¬ Determines xs e q a :=
  fun k => h k.1

theorem unresolved_projection {r : Reading} (hr : Active xs e r)
    (hm : q r = none) : ¬ Determines xs e q a := by
  intro h
  have bad := h.2 r hr
  rw [hm] at bad
  contradiction

theorem coarsen (h : Determines xs e q a) (f : α → β) :
    Determines xs e (fun r => (q r).map f) (f a) := by
  refine ⟨h.1, ?_⟩
  intro r hr
  change (q r).map f = some (f a)
  rw [h.2 r hr]
  rfl

/-- Consensus survives pruning only as a local result. Coverage is a new obligation. -/
theorem prune_iff (h : Determines xs e q a) (sub : ∀ r ∈ ys, r ∈ xs) :
    Determines ys e q a ↔ Live ys e := by
  exact ⟨fun k => k.1, fun live =>
    ⟨live, fun r hr => h.2 r ⟨sub r hr.1,hr.2⟩⟩⟩

theorem add_iff (h : Determines xs e q a) :
    Determines (xs ++ ys) e q a ↔ (∀ r, Active ys e r → q r = some a) := by
  constructor
  · intro k r hr
    exact k.2 r ⟨List.mem_append.mpr (Or.inr hr.1), hr.2⟩
  · intro plus
    obtain ⟨s,hs⟩ := h.1
    refine ⟨⟨s,List.mem_append.mpr (Or.inl hs.1), hs.2⟩, ?_⟩
    intro r hr
    rcases List.mem_append.mp hr.1 with hx|hy
    · exact h.2 r ⟨hx,hr.2⟩
    · exact plus r ⟨hy,hr.2⟩

def withdraw (e : Evidence) (cut : List Nat) : Evidence :=
  fun w => e w ∧ w ∉ cut

/-- Restore only the original positives. A missing fact cannot be created by undo. -/
def restore (e : Evidence) (cut : List Nat) : Evidence :=
  fun w => withdraw e cut w ∨ (w ∈ cut ∧ e w)

theorem withdrawal_exact (r : Reading) (cut : List Nat) :
    Licensed r (withdraw e cut) ↔
    ∃ s ∈ r.routes, (∀ w ∈ s, e w) ∧ (∀ w ∈ s, w ∉ cut) := by
  constructor
  · rintro ⟨s,hs,ok⟩
    exact ⟨s,hs,fun w hw => (ok w hw).1,fun w hw => (ok w hw).2⟩
  · rintro ⟨s,hs,prev,kept⟩
    exact ⟨s,hs,fun w hw => ⟨prev w hw,kept w hw⟩⟩

theorem license_before {r : Reading} {cut : List Nat}
    (h : Licensed r (withdraw e cut)) : Licensed r e := by
  obtain ⟨s,hs,prev,_⟩ := (withdrawal_exact r cut).mp h
  exact ⟨s,hs,prev⟩

theorem coverage_after (h : Covers ref xs e) (cut : List Nat) :
    Covers ref xs (withdraw e cut) := by
  intro r
  constructor
  · rintro ⟨hr,hlic⟩
    exact ⟨((h r).mp ⟨hr,license_before hlic⟩).1,hlic⟩
  · rintro ⟨hr,hlic⟩
    exact ⟨((h r).mpr ⟨hr,license_before hlic⟩).1,hlic⟩

theorem certified_after_iff (h : Certified ref xs e q a) (cut : List Nat) :
    Certified ref xs (withdraw e cut) q a ↔ Live xs (withdraw e cut) := by
  exact ⟨fun k => k.2.1, fun live =>
    ⟨coverage_after h.1 cut, live, fun r hr => h.2.2 r ⟨hr.1, license_before hr.2⟩⟩⟩

theorem restore_exact (cut : List Nat) : restore e cut = e := by
  funext w
  apply propext
  constructor
  · rintro (h|h)
    · exact h.1
    · exact h.2
  · intro hw
    by_cases hc : w ∈ cut
    · exact Or.inr ⟨hc,hw⟩
    · exact Or.inl ⟨hw,hc⟩

theorem answer_restored (cut : List Nat) :
    Certified ref xs (restore e cut) q a ↔ Certified ref xs e q a := by
  rw [restore_exact]

/-- Ranking may choose a preferred reading among the active ones. -/
abbrev Scores := Reading → Int

def Preferred (rs : List Reading) (ev : Evidence) (w : Scores) (r : Reading) : Prop :=
  Active rs ev r ∧ ∀ s, Active rs ev s → w s ≤ w r

theorem no_score_upgrade {r : Reading} (h : ¬ Licensed r e) (w : Scores) :
    ¬ Preferred xs e w r := fun p => h p.1.2

theorem ranked_answer (h : Certified ref xs e q a) {r : Reading}
    {w : Scores} (hr : Preferred xs e w r) : q r = some a :=
  h.2.2 r hr.1

def update (w delta : Scores) : Scores := fun r => w r + delta r

theorem undo_additive (w delta : Scores) :
    update (update w delta) (fun r => -delta r) = w := by
  funext r
  change w r + delta r + -(delta r) = w r
  omega

/- Two readings share one obligation. A named referent is ambiguous while
   the coarser question has a determinate answer. These are finite examples. -/
def left : Reading := ⟨0,[[0,1],[0,2]]⟩
def right : Reading := ⟨1,[[0,3]]⟩
def allEvidence : Evidence := fun _ => True
def who : Query Nat := fun r => some r.id
def eitherNamed : Query Bool := fun r => (who r).map (fun n => decide (n < 2))
def both : List Reading := [left,right]

theorem both_active :
    Active both allEvidence left ∧ Active both allEvidence right := by
  constructor
  · exact ⟨by simp [both], [0,1], by simp [left], fun _ _ => True.intro⟩
  · exact ⟨by simp [both], [0,3], by simp [right], fun _ _ => True.intro⟩

theorem singleton_answer : Determines [left] allEvidence who 0 := by
  refine ⟨⟨left,by simp,both_active.1.2⟩, ?_⟩
  intro r hr
  rw [List.mem_singleton.mp hr.1]
  rfl

theorem detailed_ambiguity : ¬ ∃ a, Determines both allEvidence who a := by
  rintro ⟨a,h⟩
  have bad := (h.2 left both_active.1).trans (h.2 right both_active.2).symm
  have : (0 : Nat) = 1 := Option.some.inj bad
  contradiction

theorem answer_lost_on_addition :
    Determines [left] allEvidence who 0 ∧
    ¬ Determines ([left] ++ [right]) allEvidence who 0 :=
  ⟨singleton_answer,fun h => detailed_ambiguity ⟨_,h⟩⟩

theorem coarse_answer :
    Certified (fun r => r ∈ both) both allEvidence eitherNamed true := by
  refine ⟨fun _ => Iff.rfl, ⟨left,both_active.1⟩, ?_⟩
  intro r hr
  rcases List.mem_cons.mp hr.1 with h|h
  · rw [h]
    rfl
  · rw [List.mem_singleton.mp h]
    rfl

theorem pruning_can_hide_ambiguity :
    Determines [left] allEvidence who 0 ∧
    ¬ Covers (fun r => r ∈ both) [left] allEvidence := by
  refine ⟨singleton_answer, ?_⟩
  intro h
  have hr := ((h right).mpr both_active.2).1
  have bad : (1 : Nat) = 0 := congrArg Reading.id (List.mem_singleton.mp hr)
  contradiction

theorem alternative_survives : Licensed left (withdraw allEvidence [1]) := by
  refine ⟨[0,2],by simp [left],?_⟩
  intro w h
  simp [withdraw, allEvidence] at *
  rcases h with rfl|rfl <;> decide

theorem alternatives_lost : ¬ Licensed left (withdraw allEvidence [1,2]) := by
  intro h
  rcases h with ⟨s,hs,ok⟩
  simp [left] at hs
  rcases hs with rfl|rfl
  · exact (ok 1 (by simp)).2 (by simp)
  · exact (ok 2 (by simp)).2 (by simp)

#print axioms relative_soundness
#print axioms unique_answer
#print axioms no_vacuous_answer
#print axioms unresolved_projection
#print axioms coarsen
#print axioms prune_iff
#print axioms add_iff
#print axioms withdrawal_exact
#print axioms license_before
#print axioms coverage_after
#print axioms certified_after_iff
#print axioms restore_exact
#print axioms answer_restored
#print axioms no_score_upgrade
#print axioms ranked_answer
#print axioms undo_additive
#print axioms both_active
#print axioms singleton_answer
#print axioms detailed_ambiguity
#print axioms answer_lost_on_addition
#print axioms coarse_answer
#print axioms pruning_can_hide_ambiguity
#print axioms alternative_survives
#print axioms alternatives_lost

end Ifada
