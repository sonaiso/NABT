import Init

/-!
Semantic decisions for checked observations and checked analogy premises.

A quantity is an integer after exact rescaling to a common decimal precision.
Units, source identities and property keys are canonical identifiers. Assignment
of those identifiers, extraction of text and verification of facts are external
premises. No theorem below establishes the correctness of those processes.
-/
namespace Meaning3

/- The small order lemmas are proved directly from Init's integer representation
   to keep even the arithmetic proofs independent of additional axioms. -/
theorem sub_zero_iff (a b : Nat) : a - b = 0 ↔ a ≤ b := by
  induction a generalizing b with
  | zero => exact ⟨fun _ => Nat.zero_le b, fun _ => Nat.zero_sub b⟩
  | succ a ih =>
    cases b with
    | zero => exact ⟨fun h => (nomatch h), fun h => (Nat.not_succ_le_zero _ h).elim⟩
    | succ b =>
      rw [Nat.succ_sub_succ]
      exact (ih b).trans Nat.succ_le_succ_iff.symm

theorem nonneg_diff (a b : Nat) : (Int.subNatNat a b).NonNeg ↔ b ≤ a := by
  unfold Int.subNatNat
  refine Iff.trans ?_ (sub_zero_iff b a)
  cases b - a with
  | zero => exact ⟨fun _ => rfl, fun _ => .mk _⟩
  | succ _ => exact ⟨fun h => (nomatch h), fun h => nomatch h⟩

theorem pos_le (a b : Nat) : Int.ofNat a ≤ Int.ofNat b ↔ a ≤ b := by
  cases a with
  | zero => exact ⟨fun _ => Nat.zero_le _, fun _ => .mk _⟩
  | succ a => exact nonneg_diff b a.succ

theorem neg_le (a b : Nat) : Int.negSucc a ≤ Int.negSucc b ↔ b ≤ a :=
  (nonneg_diff a.succ b.succ).trans Nat.succ_le_succ_iff

theorem cross_le (a b : Nat) : Int.negSucc a ≤ Int.ofNat b ∧ ¬Int.ofNat b ≤ Int.negSucc a := by
  refine ⟨.mk _, ?_⟩
  cases b with
  | zero =>
    intro h
    change (Int.subNatNat 0 a.succ).NonNeg at h
    exact Nat.not_succ_le_zero _ ((nonneg_diff _ _).mp h)
  | succ b =>
    intro h
    change (Int.negSucc (a + b).succ).NonNeg at h
    exact nomatch h

theorem self_le (x : Int) : x ≤ x := by
  cases x with
  | ofNat a => exact (pos_le a a).mpr (Nat.le_refl _)
  | negSucc a => exact (neg_le a a).mpr (Nat.le_refl _)

theorem antisymm {x n : Int} (h : x ≤ n) (k : n ≤ x) : x = n := by
  cases x <;> cases n
  · exact congrArg Int.ofNat (Nat.le_antisymm ((pos_le _ _).mp h) ((pos_le _ _).mp k))
  · exact ((cross_le _ _).2 h).elim
  · exact ((cross_le _ _).2 k).elim
  · exact congrArg Int.negSucc (Nat.le_antisymm ((neg_le _ _).mp k) ((neg_le _ _).mp h))

theorem strict_iff (x n : Int) : x < n ↔ ¬ n ≤ x := by
  cases x with
  | ofNat a =>
    cases n with
    | ofNat b =>
      exact ⟨fun h k => Nat.not_le_of_gt ((pos_le a.succ b).mp h) ((pos_le b a).mp k),
        fun h => (pos_le a.succ b).mpr (Nat.lt_of_not_ge (fun k => h ((pos_le b a).mpr k)))⟩
    | negSucc b =>
      exact ⟨fun h => ((cross_le b a.succ).2 h).elim, fun h => (h (cross_le b a).1).elim⟩
  | negSucc a =>
    cases n with
    | ofNat b =>
      refine ⟨fun _ => (cross_le a b).2, fun _ => ?_⟩
      cases a with
      | zero => exact (pos_le 0 b).mpr (Nat.zero_le _)
      | succ c => exact (cross_le c b).1
    | negSucc b =>
      cases a with
      | zero =>
        exact ⟨fun h => ((cross_le b 0).2 h).elim,
          fun h => (h ((neg_le b 0).mpr (Nat.zero_le _))).elim⟩
      | succ c =>
        exact ⟨fun h k => Nat.not_le_of_gt ((neg_le b c.succ).mp k) ((neg_le c b).mp h),
          fun h => (neg_le c b).mpr (Nat.le_of_not_gt (fun k => h ((neg_le b c.succ).mpr k)))⟩

theorem strict_facts {x n : Int} (h : x < n) :
    x ≤ n ∧ ¬ n < x ∧ ¬ n ≤ x ∧ x ≠ n := by
  have neg := (strict_iff x n).mp h
  have l : x ≤ n := by
    cases x <;> cases n
    · exact (pos_le _ _).mpr (Nat.le_of_lt (Nat.lt_of_not_ge (fun k => neg ((pos_le _ _).mpr k))))
    · exact (neg (cross_le _ _).1).elim
    · exact (cross_le _ _).1
    · exact (neg_le _ _).mpr (Nat.le_of_lt (Nat.lt_of_not_ge (fun k => neg ((neg_le _ _).mpr k))))
  exact ⟨l, fun k => (strict_iff n x).mp k l, neg, fun eq => neg (eq ▸ self_le _)⟩

inductive Op where
  | GT | GE | LT | LE | EQ
  deriving DecidableEq, Repr

inductive Verdict where
  | blocked | incomplete | enough | deferred
  deriving DecidableEq, Repr

open Verdict

def reverseOp : Op → Op
  | .GT => .LT
  | .GE => .LE
  | .LT => .GT
  | .LE => .GE
  | .EQ => .EQ

def holds (op : Op) (x n : Int) : Prop :=
  match op with
  | .GT => x > n
  | .GE => x ≥ n
  | .LT => x < n
  | .LE => x ≤ n
  | .EQ => x = n

instance (op : Op) (x n : Int) : Decidable (holds op x n) := by
  cases op <;> unfold holds <;> exact inferInstance

def compareValue (op : Op) (x n : Int) : Verdict :=
  if holds op x n then enough else blocked

theorem comparison_exact (op : Op) (x n : Int) :
    (compareValue op x n = enough ↔ holds op x n) ∧
    (compareValue op x n = blocked ↔ ¬ holds op x n) := by
  unfold compareValue
  by_cases h : holds op x n
  · rw [ite_eq_left h]
    exact ⟨⟨fun _ => h, fun _ => rfl⟩, ⟨fun e => (nomatch e), fun k => (k h).elim⟩⟩
  · rw [ite_eq_right h]
    exact ⟨⟨fun e => (nomatch e), fun k => (h k).elim⟩, ⟨fun _ => h, fun _ => rfl⟩⟩

theorem reversal (op : Op) (x n : Int) :
    compareValue op x n = compareValue (reverseOp op) n x := by
  cases op
  · rfl
  · rfl
  · rfl
  · rfl
  · by_cases h : x = n
    · subst n
      rfl
    · exact ((comparison_exact .EQ x n).2.mpr h).trans
        ((comparison_exact .EQ n x).2.mpr (Ne.symm h)).symm

theorem equality_boundary (n : Int) :
    compareValue .GT n n = blocked ∧ compareValue .GE n n = enough ∧
    compareValue .LT n n = blocked ∧ compareValue .LE n n = enough ∧
    compareValue .EQ n n = enough := by
  have no : ¬ n < n := fun h => (strict_iff n n).mp h (self_le n)
  exact ⟨(comparison_exact .GT n n).2.mpr no, (comparison_exact .GE n n).1.mpr (self_le n),
    (comparison_exact .LT n n).2.mpr no, (comparison_exact .LE n n).1.mpr (self_le n),
    (comparison_exact .EQ n n).1.mpr rfl⟩

theorem above (x n : Int) (h : x > n) :
    compareValue .GT x n = enough ∧ compareValue .GE x n = enough ∧
    compareValue .LT x n = blocked ∧ compareValue .LE x n = blocked ∧
    compareValue .EQ x n = blocked := by
  obtain ⟨le, notLt, notLe, ne⟩ := strict_facts h
  exact ⟨(comparison_exact .GT x n).1.mpr h, (comparison_exact .GE x n).1.mpr le,
    (comparison_exact .LT x n).2.mpr notLt, (comparison_exact .LE x n).2.mpr notLe,
    (comparison_exact .EQ x n).2.mpr (Ne.symm ne)⟩

theorem below (x n : Int) (h : x < n) :
    compareValue .GT x n = blocked ∧ compareValue .GE x n = blocked ∧
    compareValue .LT x n = enough ∧ compareValue .LE x n = enough ∧
    compareValue .EQ x n = blocked := by
  obtain ⟨le, notGt, notGe, ne⟩ := strict_facts h
  exact ⟨(comparison_exact .GT x n).2.mpr notGt, (comparison_exact .GE x n).2.mpr notGe,
    (comparison_exact .LT x n).1.mpr h, (comparison_exact .LE x n).1.mpr le,
    (comparison_exact .EQ x n).2.mpr ne⟩

def signature (op : Op) :=
  (compareValue op (-1) 0, compareValue op 0 0, compareValue op 1 0)

theorem distinct_operators (a b : Op) (h : ∀ x n, compareValue a x n = compareValue b x n) :
    a = b := by
  have inj : signature a = signature b → a = b := by
    cases a <;> cases b <;> decide
  apply inj
  unfold signature
  rw [h, h, h]

/- A missing reading makes no assertion about the predicate. Denied means
   the predicate itself was explicitly refuted by a checked witness. -/
abbrev UnitId := Nat

inductive Observation where
  | absent
  | denied
  | reading (x : Int) (unitId : UnitId)
  | conflicting
  deriving DecidableEq, Repr

structure Threshold where
  op : Op
  n : Int
  unitId : UnitId
  deriving DecidableEq, Repr

def evaluate (t : Threshold) : Observation → Verdict
  | .absent => incomplete
  | .denied => blocked
  | .conflicting => deferred
  | .reading x u => if u = t.unitId then compareValue t.op x t.n else deferred

theorem same_unit (t : Threshold) (x : Int) :
    evaluate t (.reading x t.unitId) = compareValue t.op x t.n :=
  ite_eq_left (Eq.refl _)

theorem unit_mismatch (t : Threshold) (x : Int) (u : UnitId) (h : u ≠ t.unitId) :
    evaluate t (.reading x u) = deferred := ite_eq_right h

theorem reading_iff (t : Threshold) (x : Int) (u : UnitId) :
    (evaluate t (.reading x u) = enough ↔ u = t.unitId ∧ holds t.op x t.n) ∧
    (evaluate t (.reading x u) = blocked ↔ u = t.unitId ∧ ¬holds t.op x t.n) := by
  by_cases h : u = t.unitId
  · subst u
    rw [same_unit]
    obtain ⟨yes,no⟩ := comparison_exact t.op x t.n
    exact ⟨⟨fun k => ⟨rfl,yes.mp k⟩, fun k => yes.mpr k.2⟩,
      ⟨fun k => ⟨rfl,no.mp k⟩, fun k => no.mpr k.2⟩⟩
  · rw [unit_mismatch t x u h]
    exact ⟨⟨fun k => (nomatch k), fun k => (h k.1).elim⟩,
      ⟨fun k => (nomatch k), fun k => (h k.1).elim⟩⟩

theorem reverse_reading (op : Op) (x n : Int) (u v : UnitId) :
    evaluate ⟨op,n,u⟩ (.reading x v) = evaluate ⟨reverseOp op,x,v⟩ (.reading n u) := by
  by_cases h : u = v
  · subst v
    rw [same_unit ⟨op,n,u⟩, same_unit ⟨reverseOp op,x,u⟩]
    exact reversal op x n
  · exact (unit_mismatch _ _ _ (Ne.symm h)).trans (unit_mismatch _ _ _ h).symm

theorem missing_denied_conflicting (t : Threshold) :
    evaluate t .absent = incomplete ∧ evaluate t .denied = blocked ∧
    evaluate t .conflicting = deferred ∧
    evaluate t .absent ≠ evaluate t .denied ∧
    evaluate t .absent ≠ evaluate t .conflicting ∧
    evaluate t .conflicting ≠ evaluate t .denied :=
  ⟨rfl,rfl,rfl,fun h => (nomatch h), fun h => (nomatch h), fun h => nomatch h⟩

theorem unknown_iff (t : Threshold) (o : Observation) :
    evaluate t o = incomplete ↔ o = .absent := by
  cases o with
  | absent => exact ⟨fun _ => rfl, fun _ => rfl⟩
  | denied | conflicting => exact ⟨fun h => (nomatch h), fun h => nomatch h⟩
  | reading x u =>
    refine ⟨?_,fun h => nomatch h⟩
    change (if u = t.unitId then compareValue t.op x t.n else deferred) = incomplete → _
    unfold compareValue
    split
    · split <;> intro h <;> contradiction
    · intro h
      contradiction

theorem no_imputed_zero (t : Threshold) :
    evaluate t .absent ≠ evaluate t (.reading 0 t.unitId) := by
  intro h
  have bad := (unknown_iff t _).mp h.symm
  exact nomatch bad

/- Two independent readings for the same slot must agree exactly after
   rescaling. Agreement only about the side of a threshold is insufficient. -/
def reconcile (x y : Int) (u v : UnitId) : Observation :=
  if x = y ∧ u = v then .reading x u else .conflicting

theorem conflict_defers (t : Threshold) (x y : Int) (u v : UnitId)
    (h : x ≠ y ∨ u ≠ v) : evaluate t (reconcile x y u v) = deferred := by
  have diff : ¬(x = y ∧ u = v) := fun k => h.elim (fun d => d k.1) (fun d => d k.2)
  unfold reconcile
  rw [ite_eq_right diff]
  rfl

theorem duplicate_reading (t : Threshold) (x : Int) (u : UnitId) :
    evaluate t (reconcile x x u u) = evaluate t (.reading x u) := by
  unfold reconcile
  rw [ite_eq_left (show x = x ∧ u = u from ⟨rfl,rfl⟩)]

/- Analogy is evaluated on one normalized property key. Positive evidence
   about a different key cannot complete either side. The clearance premise
   means "checked to have no active blocker", so silence is unknown. -/
abbrev Key := Nat

inductive Check where
  | denied | unknown | verified
  deriving DecidableEq, Repr

def both : Check → Check → Check
  | .denied, _ => .denied
  | .unknown, .denied => .denied
  | .unknown, .unknown => .unknown
  | .unknown, .verified => .unknown
  | .verified, y => y

def grade : Check → Verdict
  | .denied => blocked
  | .unknown => incomplete
  | .verified => enough

structure Side where
  property : Key → Check
  inScope : Check
  cleared : Check

def sideCheck (k : Key) (s : Side) :=
  both (s.property k) (both s.inScope s.cleared)

def Verified (k : Key) (s : Side) : Prop :=
  s.property k = .verified ∧ s.inScope = .verified ∧ s.cleared = .verified

def Denied (k : Key) (s : Side) : Prop :=
  s.property k = .denied ∨ s.inScope = .denied ∨ s.cleared = .denied

def Missing (k : Key) (s : Side) : Prop :=
  s.property k = .unknown ∨ s.inScope = .unknown ∨ s.cleared = .unknown

theorem side_verified (k : Key) (s : Side) :
    sideCheck k s = .verified ↔ Verified k s := by
  unfold sideCheck Verified
  cases s.property k <;> cases s.inScope <;> cases s.cleared <;> decide

theorem side_denied (k : Key) (s : Side) :
    sideCheck k s = .denied ↔ Denied k s := by
  unfold sideCheck Denied
  cases s.property k <;> cases s.inScope <;> cases s.cleared <;> decide

theorem side_incomplete (k : Key) (s : Side) :
    sideCheck k s = .unknown ↔ ¬Denied k s ∧ Missing k s := by
  unfold sideCheck Denied Missing
  cases s.property k <;> cases s.inScope <;> cases s.cleared <;> decide

theorem missing_prevents_verification (k : Key) (s : Side) :
    Missing k s → ¬Verified k s := by
  unfold Missing Verified
  cases s.property k <;> cases s.inScope <;> cases s.cleared <;> decide

def analogy (k : Key) (source target : Side) : Verdict :=
  grade (both (sideCheck k source) (sideCheck k target))

theorem transfer_iff (k : Key) (s t : Side) :
    analogy k s t = enough ↔ Verified k s ∧ Verified k t := by
  have pair (x y : Check) : grade (both x y) = enough ↔ x = .verified ∧ y = .verified := by
    cases x <;> cases y <;> decide
  exact (pair (sideCheck k s) (sideCheck k t)).trans (and_congr (side_verified k s) (side_verified k t))

theorem denied_blocks_iff (k : Key) (s t : Side) :
    analogy k s t = blocked ↔ Denied k s ∨ Denied k t := by
  have pair (x y : Check) : grade (both x y) = blocked ↔ x = .denied ∨ y = .denied := by
    cases x <;> cases y <;> decide
  exact (pair (sideCheck k s) (sideCheck k t)).trans (or_congr (side_denied k s) (side_denied k t))

theorem insufficient_iff (k : Key) (s t : Side) :
    analogy k s t = incomplete ↔
      ¬Denied k s ∧ ¬Denied k t ∧ (Missing k s ∨ Missing k t) := by
  have pair (x y : Check) : grade (both x y) = incomplete ↔
      x ≠ .denied ∧ y ≠ .denied ∧ (x = .unknown ∨ y = .unknown) := by
    cases x <;> cases y <;> decide
  refine (pair (sideCheck k s) (sideCheck k t)).trans ?_
  constructor
  · rintro ⟨a,b,c⟩
    exact ⟨fun h => a ((side_denied k s).mpr h), fun h => b ((side_denied k t).mpr h),
      c.imp (fun h => ((side_incomplete k s).mp h).2) (fun h => ((side_incomplete k t).mp h).2)⟩
  · rintro ⟨a,b,c⟩
    exact ⟨fun h => a ((side_denied k s).mp h), fun h => b ((side_denied k t).mp h),
      c.imp (fun h => (side_incomplete k s).mpr ⟨a,h⟩) (fun h => (side_incomplete k t).mpr ⟨b,h⟩)⟩

theorem unknown_cannot_transfer (k : Key) (s t : Side) (h : Missing k s ∨ Missing k t) :
    analogy k s t ≠ enough := by
  intro yes
  obtain ⟨a,b⟩ := (transfer_iff k s t).mp yes
  exact h.elim (fun m => missing_prevents_verification k s m a)
    (fun m => missing_prevents_verification k t m b)

theorem target_denial_independent (k : Key) (s s' t : Side) (h : Denied k t) :
    analogy k s t = blocked ∧ analogy k s' t = blocked :=
  ⟨(denied_blocks_iff k s t).mpr (.inr h), (denied_blocks_iff k s' t).mpr (.inr h)⟩

theorem source_denial_independent (k : Key) (s t t' : Side) (h : Denied k s) :
    analogy k s t = blocked ∧ analogy k s t' = blocked :=
  ⟨(denied_blocks_iff k s t).mpr (.inl h), (denied_blocks_iff k s t').mpr (.inl h)⟩

theorem no_inheritance (k : Key) (s t : Side) (h : ¬ Verified k t) :
    analogy k s t ≠ enough := fun yes => h ((transfer_iff k s t).mp yes).2

def onlyKey (k : Key) : Side :=
  ⟨fun p => if p = k then .verified else .unknown, .verified, .verified⟩

theorem disjoint_properties (p q : Key) (ne : p ≠ q) :
    analogy p (onlyKey p) (onlyKey q) = incomplete := by
  have yes : (onlyKey p).property p = .verified := ite_eq_left (Eq.refl _)
  have no : (onlyKey q).property p = .unknown := ite_eq_right ne
  unfold analogy sideCheck
  rw [yes,no]
  rfl

theorem source_alone (k : Key) (s : Side) (h : Verified k s) :
    analogy k s ⟨fun _ => .unknown,.verified,.verified⟩ = incomplete ∧
    analogy k s ⟨fun _ => .denied,.verified,.verified⟩ = blocked ∧
    analogy k s ⟨fun _ => .verified,.verified,.verified⟩ = enough := by
  unfold analogy
  rw [(side_verified k s).mpr h]
  exact ⟨rfl,rfl,rfl⟩

/- The origin of semantic premises is trusted explicitly. The surface
   witness cannot supply or replace the semantic payload. -/
inductive Meaning where
  | threshold (t : Threshold) (observed : Observation)
  | analogyCase (k : Key) (source target : Side)

def semantic : Meaning → Verdict
  | .threshold t observed => evaluate t observed
  | .analogyCase k s t => analogy k s t

theorem order_exhaustive (x n : Int) : x < n ∨ x = n ∨ x > n := by
  by_cases h : x < n
  · exact .inl h
  · by_cases k : n < x
    · exact .inr (.inr k)
    · have le : x ≤ n := Decidable.byContradiction (fun p => k ((strict_iff n x).mpr p))
      have ge : n ≤ x := Decidable.byContradiction (fun p => h ((strict_iff x n).mpr p))
      exact .inr (.inl (antisymm le ge))

/- Offsets are zero-based and half-open in the same representation on both
   sides. Use UInt8 for UTF-8 byte offsets or String for token offsets.
   A document ID identifies one immutable source version. -/
structure Document (α : Type) where
  sourceId : Nat
  content : List α

structure Span (α : Type) where
  sourceId : Nat
  start : Nat
  stop : Nat
  token : List α
  deriving DecidableEq

structure Claim (α : Type) where
  anchor : Span α
  meaning : Meaning

variable {α : Type}

def slice (d : Document α) (w : Span α) : List α :=
  (d.content.drop w.start).take (w.stop - w.start)

def Exact (d : Document α) (w : Span α) : Prop :=
  w.sourceId = d.sourceId ∧ w.start < w.stop ∧ w.stop ≤ d.content.length ∧
  w.token ≠ [] ∧ w.stop = w.start + w.token.length ∧ slice d w = w.token

def Bound (d : Document α) (c : Claim α) (w : Option (Span α)) : Prop :=
  w = some c.anchor ∧ Exact d c.anchor

instance [DecidableEq α] (d : Document α) (c : Claim α) (w : Option (Span α)) :
    Decidable (Bound d c w) := by
  unfold Bound Exact
  exact inferInstance

def adjudicate [DecidableEq α] (d : Document α) (c : Claim α) (w : Option (Span α)) : Verdict :=
  if Bound d c w then semantic c.meaning else deferred

variable [DecidableEq α]

theorem bound_semantics (d : Document α) (c : Claim α) (w : Option (Span α)) (h : Bound d c w) :
    adjudicate d c w = semantic c.meaning := ite_eq_left h

theorem unbound_defers (d : Document α) (c : Claim α) (w : Option (Span α)) (h : ¬ Bound d c w) :
    adjudicate d c w = deferred := ite_eq_right h

theorem surface_meaning_iff (d : Document α) (c : Claim α) (w : Option (Span α))
    (v : Verdict) (h : v ≠ deferred) :
    adjudicate d c w = v ↔ Bound d c w ∧ semantic c.meaning = v := by
  constructor
  · intro yes
    by_cases b : Bound d c w
    · exact ⟨b,(bound_semantics d c w b).symm.trans yes⟩
    · exact (h (yes.symm.trans (unbound_defers d c w b))).elim
  · rintro ⟨b,e⟩
    exact (bound_semantics d c w b).trans e

theorem surface_threshold_iff (d : Document α) (a : Span α) (w : Option (Span α))
    (t : Threshold) (x : Int) (u : UnitId) :
    adjudicate d ⟨a,.threshold t (.reading x u)⟩ w = enough ↔
    (w = some a ∧ Exact d a) ∧ u = t.unitId ∧ holds t.op x t.n :=
  (surface_meaning_iff _ _ _ enough (by decide)).trans (and_congr Iff.rfl (reading_iff t x u).1)

theorem surface_analogy_iff (d : Document α) (a : Span α) (w : Option (Span α))
    (k : Key) (s t : Side) :
    adjudicate d ⟨a,.analogyCase k s t⟩ w = enough ↔
    (w = some a ∧ Exact d a) ∧ Verified k s ∧ Verified k t :=
  (surface_meaning_iff _ _ _ enough (by decide)).trans (and_congr Iff.rfl (transfer_iff k s t))

theorem other_source (d : Document α) (c : Claim α) (w : Option (Span α))
    (h : c.anchor.sourceId ≠ d.sourceId) : adjudicate d c w = deferred :=
  unbound_defers d c w (fun b => h b.2.1)

theorem changed_slice (d : Document α) (c : Claim α) (w : Option (Span α))
    (h : slice d c.anchor ≠ c.anchor.token) : adjudicate d c w = deferred :=
  unbound_defers d c w (fun b => h b.2.2.2.2.2.2)

theorem changed_anchor (d : Document α) (c : Claim α) (w : Span α)
    (h : w.sourceId ≠ c.anchor.sourceId ∨ w.start ≠ c.anchor.start ∨
      w.stop ≠ c.anchor.stop ∨ w.token ≠ c.anchor.token) : adjudicate d c (some w) = deferred := by
  apply unbound_defers
  intro b
  have eq : w = c.anchor := Option.some.inj b.1
  subst w
  rcases h with h | h | h | h <;> exact h rfl

theorem invalid_span (d : Document α) (c : Claim α) (w : Option (Span α))
    (h : ¬ c.anchor.start < c.anchor.stop ∨ ¬ c.anchor.stop ≤ d.content.length ∨
      c.anchor.token = [] ∨ c.anchor.stop ≠ c.anchor.start + c.anchor.token.length) :
    adjudicate d c w = deferred := by
  apply unbound_defers
  rintro ⟨_,_,l,r,ne,len,_⟩
  rcases h with h | h | h | h
  · exact h l
  · exact h r
  · exact ne h
  · exact h len

/- Withdrawal removes the witness. Restoration rechecks the previous
   witness against the current document and claim. Advice is retained for
   review without participating in semantic evaluation. -/
structure Submission (α : Type) where
  witness : Option (Span α)
  advice : Option Verdict

structure Review where
  decision : Verdict
  suggestion : Option Verdict

def review (d : Document α) (c : Claim α) (p : Submission α) : Review :=
  ⟨adjudicate d c p.witness, p.advice⟩

def withdraw (p : Submission α) : Submission α := {p with witness := none}

def restore (saved current : Submission α) : Submission α :=
  {current with witness := saved.witness}

theorem advice_irrelevant (d : Document α) (c : Claim α) (p : Submission α) (vote : Option Verdict) :
    (review d c {p with advice := vote}).decision = (review d c p).decision ∧
    (review d c {p with advice := vote}).suggestion = vote := ⟨rfl,rfl⟩

theorem prediction_alone (d : Document α) (c : Claim α) (vote : Option Verdict) :
    (review d c ⟨none,vote⟩).decision = deferred :=
  unbound_defers d c none (fun b => nomatch b.1)

theorem witness_withdrawal (d : Document α) (c : Claim α) (p : Submission α) :
    (review d c (withdraw p)).decision = deferred ∧
    (review d c (withdraw p)).decision ≠ enough :=
  ⟨prediction_alone d c p.advice, fun h => by rw [show (review d c (withdraw p)).decision = deferred
    from prediction_alone d c p.advice] at h; contradiction⟩

theorem witness_restore (d : Document α) (c : Claim α) (saved current : Submission α) :
    (review d c (restore saved current)).decision = (review d c saved).decision ∧
    (review d c (restore saved current)).suggestion = current.advice := ⟨rfl,rfl⟩

theorem withdraw_restore (d : Document α) (c : Claim α) (p : Submission α)
    (h : (review d c p).decision = enough) :
    (review d c (withdraw p)).decision = deferred ∧
    (review d c (restore p (withdraw p))).decision = enough :=
  ⟨(witness_withdrawal d c p).1, h⟩

theorem stale_restore_defers (d : Document α) (c : Claim α) (saved current : Submission α)
    (h : c.anchor.sourceId ≠ d.sourceId ∨ slice d c.anchor ≠ c.anchor.token) :
    (review d c (restore saved current)).decision = deferred := by
  rcases h with src | content
  · exact other_source d c saved.witness src
  · exact changed_slice d c saved.witness content

/- Concrete UTF-8 binding. The Arabic letter ب occurs at [0,2) and [3,5).
   Only the second occurrence is pinned to this comparison. -/
def sampleDoc : Document UInt8 := ⟨17,[0xd8,0xa8,0x20,0xd8,0xa8]⟩
def sampleClaim : Claim UInt8 :=
  ⟨⟨17,3,5,[0xd8,0xa8]⟩,.threshold ⟨.GE,4,12⟩ (.reading 4 12)⟩

theorem repeated_utf8 :
    adjudicate sampleDoc sampleClaim (some sampleClaim.anchor) = enough ∧
    adjudicate sampleDoc sampleClaim (some {sampleClaim.anchor with start := 0, stop := 2}) = deferred ∧
    adjudicate sampleDoc sampleClaim (some {sampleClaim.anchor with start := 3, stop := 4}) = deferred ∧
    adjudicate {sampleDoc with sourceId := 18} sampleClaim (some sampleClaim.anchor) = deferred := by
  decide
end Meaning3
#print axioms Meaning3.sub_zero_iff
#print axioms Meaning3.nonneg_diff
#print axioms Meaning3.pos_le
#print axioms Meaning3.neg_le
#print axioms Meaning3.cross_le
#print axioms Meaning3.self_le
#print axioms Meaning3.antisymm
#print axioms Meaning3.strict_iff
#print axioms Meaning3.strict_facts
#print axioms Meaning3.comparison_exact
#print axioms Meaning3.reversal
#print axioms Meaning3.equality_boundary
#print axioms Meaning3.above
#print axioms Meaning3.below
#print axioms Meaning3.distinct_operators
#print axioms Meaning3.same_unit
#print axioms Meaning3.unit_mismatch
#print axioms Meaning3.reading_iff
#print axioms Meaning3.reverse_reading
#print axioms Meaning3.missing_denied_conflicting
#print axioms Meaning3.unknown_iff
#print axioms Meaning3.no_imputed_zero
#print axioms Meaning3.conflict_defers
#print axioms Meaning3.duplicate_reading
#print axioms Meaning3.side_verified
#print axioms Meaning3.side_denied
#print axioms Meaning3.side_incomplete
#print axioms Meaning3.missing_prevents_verification
#print axioms Meaning3.transfer_iff
#print axioms Meaning3.denied_blocks_iff
#print axioms Meaning3.insufficient_iff
#print axioms Meaning3.unknown_cannot_transfer
#print axioms Meaning3.target_denial_independent
#print axioms Meaning3.source_denial_independent
#print axioms Meaning3.no_inheritance
#print axioms Meaning3.disjoint_properties
#print axioms Meaning3.source_alone
#print axioms Meaning3.order_exhaustive
#print axioms Meaning3.bound_semantics
#print axioms Meaning3.unbound_defers
#print axioms Meaning3.surface_meaning_iff
#print axioms Meaning3.surface_threshold_iff
#print axioms Meaning3.surface_analogy_iff
#print axioms Meaning3.other_source
#print axioms Meaning3.changed_slice
#print axioms Meaning3.changed_anchor
#print axioms Meaning3.invalid_span
#print axioms Meaning3.advice_irrelevant
#print axioms Meaning3.prediction_alone
#print axioms Meaning3.witness_withdrawal
#print axioms Meaning3.witness_restore
#print axioms Meaning3.withdraw_restore
#print axioms Meaning3.stale_restore_defers
#print axioms Meaning3.repeated_utf8
