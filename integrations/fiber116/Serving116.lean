import Std

/-!
The serving join consumes the owner's **positive support paths** for a scoped
reading. These are supplied after the owner has checked its own rule and
clearance premises. When a blocker changes, the owner must be run again.
A neural output may identify one of these occurrences. It may neither
construct a path nor suppress an independent predication. Reconstructing
the path list from Python receipts remains an external obligation.
-/
namespace Serving116

/-- Ordered half-open byte interval, resolved to a source revision and scope.
    Mapping an input to these coordinates belongs to the exact reader. -/
structure Occurrence where
  source : String
  scope : String
  first : Nat
  last : Nat
  label : String
  deriving DecidableEq

/-- A path requires all its support identifiers. Two paths to the same
    reading represent independent alternatives. -/
structure Path where
  judgment : String
  ground : Occurrence
  support : List String

abbrev Cuts := List String

def alive (cuts : Cuts) (p : Path) : Bool :=
  p.support.all (fun w => decide (w ∉ cuts))

theorem alive_iff (c : Cuts) (p : Path) :
    alive c p = true ↔ ∀ w ∈ p.support, w ∉ c := by
  simp [alive, List.all_eq_true]

/-- A projection of a complete owner receipt, for the joint measurement only. -/
def joined (owner : List Path) (c : Cuts) (neural : List Occurrence) : List Path :=
  owner.filter fun p => alive c p && decide (p.ground ∈ neural)

def heard (owner : List Path) (c : Cuts) (neural : List Occurrence) (j : String) : Prop :=
  ∃ p ∈ joined owner c neural, p.judgment = j

variable {o : List Path} {c : Cuts} {n : List Occurrence} {p : Path} {w j : String}

theorem exact_intersection :
    p ∈ joined o c n ↔ p ∈ o ∧ (∀ x ∈ p.support, x ∉ c) ∧ p.ground ∈ n := by
  simp [joined, alive_iff]

theorem no_forged_reading (h : heard o c n j) :
    ∃ q ∈ o, q.judgment = j ∧ alive c q = true := by
  obtain ⟨q, hq, eq⟩ := h
  obtain ⟨ho, ok, _⟩ := exact_intersection.mp hq
  exact ⟨q, ho, eq, (alive_iff c q).mpr ok⟩

theorem no_cross_binding {x : Occurrence}
    (wrong : x.source ≠ p.ground.source ∨ x.scope ≠ p.ground.scope ∨
      x.first ≠ p.ground.first ∨ x.last ≠ p.ground.last ∨ x.label ≠ p.ground.label) :
    p ∉ joined o c [x] := by
  intro hp
  have eq : p.ground = x := List.mem_singleton.mp (exact_intersection.mp hp).2.2
  subst x
  simp at wrong

theorem withdraw_iff :
    p ∈ joined o (w :: c) n ↔ p ∈ joined o c n ∧ w ∉ p.support := by
  rw [exact_intersection, exact_intersection]
  constructor
  · rintro ⟨ho, keep, hn⟩
    exact ⟨⟨ho, fun x hx hx' => keep x hx (List.mem_cons_of_mem _ hx'), hn⟩,
      fun hw => keep w hw (List.mem_cons_self ..)⟩
  · rintro ⟨⟨ho, keep, hn⟩, hw⟩
    refine ⟨ho, ?_, hn⟩
    intro x hx h
    rcases List.mem_cons.mp h with rfl | tail
    · exact hw hx
    · exact keep x hx tail

theorem survives_alternative (hp : p ∈ joined o c n) (eq : p.judgment = j)
    (independent : w ∉ p.support) : heard o (w :: c) n j :=
  ⟨p, withdraw_iff.mpr ⟨hp, independent⟩, eq⟩

theorem all_paths_cut_iff :
    ¬ heard o (w :: c) n j ↔
      ∀ q ∈ joined o c n, q.judgment = j → w ∈ q.support := by
  constructor
  · intro absent q hq eq
    apply Decidable.byContradiction
    intro hw
    exact absent (survives_alternative hq eq hw)
  · rintro necessary ⟨q, hq, eq⟩
    obtain ⟨old, clean⟩ := withdraw_iff.mp hq
    exact clean (necessary q old eq)

/-- The list of active owner predications does not depend on neural cues.
    A ground-specific cut leaves every independent path in place. -/
def predications (owner : List Path) (cuts : Cuts) : List Path :=
  owner.filter (alive cuts)

theorem independent_predication (hp : p ∈ predications o c)
    (independent : w ∉ p.support) : p ∈ predications o (w :: c) := by
  obtain ⟨ho, ok⟩ := List.mem_filter.mp hp
  apply List.mem_filter.mpr
  refine ⟨ho, (alive_iff _ _).mpr ?_⟩
  intro x hx h
  rcases List.mem_cons.mp h with rfl | tail
  · exact independent hx
  · exact (alive_iff _ _).mp ok x hx tail

/-- Exact rollback, even if this witness had already been withdrawn before
    the last edit. This restores the full ordered projections. -/
theorem rollback (owner : List Path) (prior : Cuts) (neural : List Occurrence) (k : String) :
    (predications owner ((k :: prior).erase k), joined owner ((k :: prior).erase k) neural) =
    (predications owner prior, joined owner prior neural) := by
  simp

/-! Promotion comparisons use exact fractions of higher-is-better scores.
    Independent preservation checks are separate inputs. No conclusion about
    the provenance of the scores or the correctness of a checker is inferred. -/
structure Rate where
  num : Nat
  den : Nat
  positive : 0 < den

def atLeast (x y : Rate) : Bool := decide (y.num * x.den ≤ x.num * y.den)
def better (x y : Rate) : Bool := decide (y.num * x.den < x.num * y.den)

structure Scores where
  representation : Rate
  learning : Rate
  revision : Rate
  transfer : Rate
  maintenance : Rate

def accept (a b : Scores) (checks : List Bool) : Bool :=
  !checks.isEmpty && checks.all id &&
  atLeast b.representation a.representation && better b.learning a.learning &&
  atLeast b.revision a.revision && better b.transfer a.transfer &&
  atLeast b.maintenance a.maintenance

variable {a b : Scores} {checks : List Bool}

theorem acceptance_iff :
    accept a b checks = true ↔
      checks ≠ [] ∧ (∀ ok ∈ checks, ok = true) ∧
      atLeast b.representation a.representation = true ∧
      better b.learning a.learning = true ∧
      atLeast b.revision a.revision = true ∧
      better b.transfer a.transfer = true ∧
      atLeast b.maintenance a.maintenance = true := by
  simp [accept, List.all_eq_true, and_assoc]

theorem protects_all (ok : accept a b checks = true) :
    ∀ axis ∈ [Scores.representation, Scores.learning, Scores.revision,
      Scores.transfer, Scores.maintenance], atLeast (axis b) (axis a) = true := by
  obtain ⟨_, _, hr, hl, hv, ht, hm⟩ := acceptance_iff.mp ok
  have weak (x y : Rate) (h : better x y = true) : atLeast x y = true := by
    exact decide_eq_true (Nat.le_of_lt (of_decide_eq_true h))
  intro axis member
  simp only [List.mem_cons, List.not_mem_nil, or_false] at member
  rcases member with rfl | rfl | rfl | rfl | rfl
  · exact hr
  · exact weak _ _ hl
  · exact hv
  · exact weak _ _ ht
  · exact hm

theorem veto (failed : false ∈ checks) : accept a b checks = false := by
  apply Bool.eq_false_iff.mpr
  intro ok
  exact Bool.false_ne_true ((acceptance_iff.mp ok).2.1 false failed)

theorem no_tied_learning
    (tie : a.learning.num * b.learning.den = b.learning.num * a.learning.den) :
    accept a b checks = false := by
  apply Bool.eq_false_iff.mpr
  intro ok
  have strict := (acceptance_iff.mp ok).2.2.2.1
  simp [better, tie] at strict

end Serving116
#print axioms Serving116.alive_iff
#print axioms Serving116.exact_intersection
#print axioms Serving116.no_forged_reading
#print axioms Serving116.no_cross_binding
#print axioms Serving116.withdraw_iff
#print axioms Serving116.survives_alternative
#print axioms Serving116.all_paths_cut_iff
#print axioms Serving116.independent_predication
#print axioms Serving116.rollback
#print axioms Serving116.acceptance_iff
#print axioms Serving116.protects_all
#print axioms Serving116.veto
#print axioms Serving116.no_tied_learning
