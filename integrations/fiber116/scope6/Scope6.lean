import Init

/-!
Arabic comparison scope. The Arabic wording is an interpretation of typed
input, not a theorem about free text. Integers are assumed to share a unit
and referent. The first argument of a relation is the measured value.
-/
namespace Scope6

inductive Op where
  | le | lt | gt | ge | eq | ne
  deriving DecidableEq, Repr

def Op.holds (r : Op) (x k : Int) : Prop :=
  match r with
  | .le => x ≤ k
  | .lt => x < k
  | .gt => x > k
  | .ge => x ≥ k
  | .eq => x = k
  | .ne => x ≠ k

instance (r : Op) (x k : Int) : Decidable (r.holds x k) := by
  cases r <;> unfold Op.holds <;> infer_instance

def Op.invert : Op → Op
  | .le => .gt
  | .lt => .ge
  | .gt => .le
  | .ge => .lt
  | .eq => .ne
  | .ne => .eq

theorem invert_involution (r : Op) : r.invert.invert = r := by
  cases r <;> rfl

theorem invert_iff_not (r : Op) (x k : Int) :
    r.invert.holds x k ↔ ¬ r.holds x k := by
  cases r with
  | le => exact Int.not_le.symm
  | lt => exact Int.not_lt.symm
  | gt => exact Int.not_lt.symm
  | ge => exact Int.not_le.symm
  | eq => exact Iff.rfl
  | ne => exact Decidable.not_not.symm

theorem exhaustive_exclusive (r : Op) (x k : Int) :
    (r.holds x k ∨ r.invert.holds x k) ∧ ¬ (r.holds x k ∧ r.invert.holds x k) := by
  have hr := invert_iff_not r x k
  exact ⟨(Decidable.em _).imp_right hr.mpr, fun h => hr.mp h.2 h.1⟩

/-- «لم يتجاوز الحد» has predicate scope here, with «تجاوز» denoting strict >. -/
def didNotExceed : Op := Op.gt.invert

theorem did_not_exceed_iff (x k : Int) :
    (¬ Op.gt.holds x k) ↔ x ≤ k :=
  (invert_iff_not .gt x k).symm

theorem equality_at_upper_bound (k : Int) :
    didNotExceed.holds k k ∧ ¬ Op.lt.holds k k ∧ ¬ Op.gt.holds k k :=
  ⟨Int.le_refl k, Int.lt_irrefl k, Int.lt_irrefl k⟩

inductive Verdict where
  | sufficient | blocked | incomplete
  deriving DecidableEq, Repr

def compareMeasured (r : Op) (k : Int) : Option Int → Verdict
  | none => .incomplete
  | some x => if r.holds x k then .sufficient else .blocked

theorem compare_true_iff (r : Op) (k x : Int) :
    compareMeasured r k (some x) = .sufficient ↔ r.holds x k := by
  by_cases h : r.holds x k
  · exact ⟨fun _ => h, fun _ => ite_eq_left h⟩
  · simp [compareMeasured, h]

theorem compare_false_iff (r : Op) (k x : Int) :
    compareMeasured r k (some x) = .blocked ↔ ¬ r.holds x k := by
  by_cases h : r.holds x k
  · simp [compareMeasured, h]
  · exact ⟨fun _ => h, fun _ => ite_eq_right h⟩

theorem compare_incomplete_iff (r : Op) (k : Int) (o : Option Int) :
    compareMeasured r k o = .incomplete ↔ o = none := by
  cases o with
  | none => exact ⟨fun _ => rfl, fun _ => rfl⟩
  | some x => by_cases h : r.holds x k <;> simp [compareMeasured, h]

theorem compare_equal_upper_bound (k : Int) :
    compareMeasured didNotExceed k (some k) = .sufficient ∧
    compareMeasured .gt k (some k) = .blocked ∧
    compareMeasured .lt k (some k) = .blocked :=
  ⟨(compare_true_iff _ _ _).mpr (equality_at_upper_bound k).1,
   (compare_false_iff _ _ _).mpr (equality_at_upper_bound k).2.2,
   (compare_false_iff _ _ _).mpr (equality_at_upper_bound k).2.1⟩

def Verdict.negate : Verdict → Verdict
  | .sufficient => .blocked
  | .blocked => .sufficient
  | .incomplete => .incomplete

theorem compare_dual (r : Op) (k : Int) (o : Option Int) :
    compareMeasured r.invert k o = (compareMeasured r k o).negate := by
  cases o with
  | none => rfl
  | some x =>
    by_cases h : r.holds x k
    · rw [(compare_true_iff r k x).mpr h,
          (compare_false_iff r.invert k x).mpr (fun g => (invert_iff_not r x k).mp g h)]
      rfl
    · rw [(compare_false_iff r k x).mpr h,
          (compare_true_iff r.invert k x).mpr ((invert_iff_not r x k).mpr h)]
      rfl

/-- Evidence for a proposition requires a witness from this observation. -/
def Known (o : Option Int) (r : Op) (k : Int) : Prop :=
  ∃ x, o = some x ∧ r.holds x k

theorem known_iff_sufficient (o : Option Int) (r : Op) (k : Int) :
    Known o r k ↔ compareMeasured r k o = .sufficient := by
  cases o with
  | none => simp [Known, compareMeasured]
  | some x => simp [Known, compare_true_iff]

theorem known_negation_iff_blocked (o : Option Int) (r : Op) (k : Int) :
    Known o r.invert k ↔ compareMeasured r k o = .blocked := by
  cases o with
  | none => simp [Known, compareMeasured]
  | some x => simp [Known, compare_false_iff, invert_iff_not]

theorem absent_neither (r : Op) (k : Int) :
    ¬ Known none r k ∧ ¬ Known none r.invert k := by
  simp [Known]

theorem unknown_is_not_denial (r : Op) (k : Int) :
    ¬ (∀ o, ¬ Known o r k → Known o r.invert k) := by
  intro h
  exact (absent_neither r k).2 (h none (absent_neither r k).1)

theorem negation_with_observation (r : Op) (x k : Int) :
    ¬ Known (some x) r k ↔ Known (some x) r.invert k := by
  simp [Known, invert_iff_not]

/-!
Comparison against another inequality, with a common positive scaling
already applied to both bounds. A possible observation is any rational z/d
where z,d are integers and d > 0. Its relation to a bound b is evaluated
as the same relation between z and d*b. Five integer probes at denominator
two represent all order types, including coincident bounds.
-/

def probes (k v : Int) : List Int :=
  [min (2*k) (2*v) - 1, min (2*k) (2*v), k+v, max (2*k) (2*v), max (2*k) (2*v) + 1]

def SameCell (z b y c : Int) : Prop :=
  (z < b ↔ y < c) ∧ (z = b ↔ y = c) ∧ (b < z ↔ c < y)

theorem same_cell_preserves (r : Op) {z b y c : Int} (h : SameCell z b y c) :
    r.holds z b ↔ r.holds y c := by
  cases r with
  | lt => exact h.1
  | gt => exact h.2.2
  | le => exact Int.not_lt.symm.trans ((not_congr h.2.2).trans Int.not_lt)
  | ge => exact Int.not_lt.symm.trans ((not_congr h.1).trans Int.not_lt)
  | eq => exact h.2.1
  | ne => exact not_congr h.2.1

theorem probes_comm (k v : Int) : probes k v = probes v k := by
  unfold probes
  rw [Int.min_comm, Int.max_comm, Int.add_comm k v]

theorem sorted_coverage (k v K V z : Int) (h : k ≤ v) (H : K ≤ V)
    (hr : k < v ↔ K < V) :
    ∃ y ∈ probes k v, SameCell z K y (2*k) ∧ SameCell z V y (2*v) := by
  have h2 : 2*k ≤ 2*v := by omega
  unfold probes
  rw [Int.min_eq_left h2, Int.max_eq_right h2]
  rcases Int.lt_trichotomy z K with lo | eq | hi
  · exact ⟨2*k-1, by simp, by unfold SameCell; omega⟩
  · exact ⟨2*k, by simp, by unfold SameCell; omega⟩
  · rcases Int.lt_trichotomy z V with mid | eq' | hi'
    · exact ⟨k+v, by simp, by unfold SameCell; omega⟩
    · exact ⟨2*v, by simp, by unfold SameCell; omega⟩
    · exact ⟨2*v+1, by simp, by unfold SameCell; omega⟩

theorem positive_scale_lt {d : Int} (hd : 0 < d) (a b : Int) :
    a < b ↔ d*a < d*b := by
  refine ⟨fun h => Int.mul_lt_mul_of_pos_left h hd, ?_⟩
  intro h
  exact Decidable.byContradiction fun hn =>
    Int.not_lt_of_ge (Int.mul_le_mul_of_nonneg_left (Int.not_lt.mp hn) (Int.le_of_lt hd)) h

theorem rational_probe_coverage (k v z d : Int) (hd : 0 < d) :
    ∃ y ∈ probes k v, SameCell z (d*k) y (2*k) ∧ SameCell z (d*v) y (2*v) := by
  rcases Int.le_total k v with h | h
  · exact sorted_coverage _ _ _ _ _ h
      (Int.mul_le_mul_of_nonneg_left h (Int.le_of_lt hd)) (positive_scale_lt hd _ _)
  · rw [probes_comm]
    obtain ⟨y, hy, hv, hk⟩ := sorted_coverage _ _ _ _ z h
      (Int.mul_le_mul_of_nonneg_left h (Int.le_of_lt hd)) (positive_scale_lt hd _ _)
    exact ⟨y, hy, hk, hv⟩

/-- Is there a value consistent with the observation that also meets the rule? -/
def possible (r : Op) (k : Int) (f : Op) (v : Int) : Bool :=
  (probes k v).any fun y => decide (f.holds y (2*v)) && decide (r.holds y (2*k))

def Witness (r : Op) (k : Int) (f : Op) (v : Int) : Prop :=
  ∃ z d : Int, 0 < d ∧ f.holds z (d*v) ∧ r.holds z (d*k)

theorem possible_iff_witness (r : Op) (k : Int) (f : Op) (v : Int) :
    possible r k f v = true ↔ Witness r k f v := by
  simp only [possible, List.any_eq_true, Bool.and_eq_true, decide_eq_true_iff]
  constructor
  · rintro ⟨y, _, hf, hr⟩
    exact ⟨y, 2, by decide, hf, hr⟩
  · rintro ⟨z, d, hd, hf, hr⟩
    obtain ⟨y, hy, hk, hv⟩ := rational_probe_coverage k v z d hd
    exact ⟨y, hy, (same_cell_preserves f hv).mp hf, (same_cell_preserves r hk).mp hr⟩

theorem observation_feasible (f : Op) (v : Int) : ∃ z, f.holds z v := by
  cases f with
  | le => exact ⟨v, Int.le_refl v⟩
  | ge => exact ⟨v, Int.le_refl v⟩
  | gt => exact ⟨v+1, Int.lt_add_one_iff.mpr (Int.le_refl v)⟩
  | lt => exact ⟨v-1, Int.sub_one_lt_iff.mpr (Int.le_refl v)⟩
  | eq => exact ⟨v, rfl⟩
  | ne => exact ⟨v-1, Int.ne_of_lt (Int.sub_one_lt_iff.mpr (Int.le_refl v))⟩

theorem one_side_possible (r : Op) (k : Int) (f : Op) (v : Int) :
    possible r k f v = true ∨ possible r.invert k f v = true := by
  obtain ⟨z, hz⟩ := observation_feasible f v
  rw [possible_iff_witness, possible_iff_witness]
  rcases (exhaustive_exclusive r z k).1 with h | h
  · exact .inl ⟨z, 1, by decide, by rw [Int.one_mul]; exact hz, by rw [Int.one_mul]; exact h⟩
  · exact .inr ⟨z, 1, by decide, by rw [Int.one_mul]; exact hz, by rw [Int.one_mul]; exact h⟩

def compareFact (r : Op) (k : Int) (f : Op) (v : Int) : Verdict :=
  match possible r k f v, possible r.invert k f v with
  | true, false => .sufficient
  | false, true => .blocked
  | _, _ => .incomplete

theorem compare_fact_all (r : Op) (k : Int) (f : Op) (v : Int) :
    compareFact r k f v = .sufficient ↔
      ∀ z d : Int, 0 < d → f.holds z (d*v) → r.holds z (d*k) := by
  have side := one_side_possible r k f v
  have spec : compareFact r k f v = .sufficient ↔ ¬ (possible r.invert k f v = true) := by
    unfold compareFact
    cases h : possible r k f v <;> cases g : possible r.invert k f v <;> simp_all
  rw [spec, possible_iff_witness]
  constructor
  · intro h z d hd hf
    exact Decidable.byContradiction fun hn =>
      h ⟨z, d, hd, hf, (invert_iff_not _ _ _).mpr hn⟩
  · rintro h ⟨z, d, hd, hf, hn⟩
    exact (invert_iff_not _ _ _).mp hn (h z d hd hf)

theorem compare_fact_none (r : Op) (k : Int) (f : Op) (v : Int) :
    compareFact r k f v = .blocked ↔
      ∀ z d : Int, 0 < d → f.holds z (d*v) → ¬ r.holds z (d*k) := by
  have side := one_side_possible r k f v
  have spec : compareFact r k f v = .blocked ↔ ¬ (possible r k f v = true) := by
    unfold compareFact
    cases h : possible r k f v <;> cases g : possible r.invert k f v <;> simp_all
  rw [spec, possible_iff_witness]
  constructor
  · intro h z d hd hf hr
    exact h ⟨z, d, hd, hf, hr⟩
  · rintro h ⟨z, d, hd, hf, hr⟩
    exact h z d hd hf hr

theorem compare_fact_mixed (r : Op) (k : Int) (f : Op) (v : Int) :
    compareFact r k f v = .incomplete ↔ Witness r k f v ∧ Witness r.invert k f v := by
  have side := one_side_possible r k f v
  rw [← possible_iff_witness, ← possible_iff_witness]
  unfold compareFact
  cases h : possible r k f v <;> cases g : possible r.invert k f v <;> simp_all


theorem positive_scale (r : Op) (a b d : Int) (hd : 0 < d) :
    r.holds a b ↔ r.holds (d*a) (d*b) := by
  have h := positive_scale_lt hd a b
  have g := positive_scale_lt hd b a
  exact same_cell_preserves _ ⟨h, by omega, g⟩

/-- Exact observations can safely take the direct integer comparison branch. -/
theorem exact_observation_shortcut (r : Op) (k v : Int) :
    compareFact r k .eq v = compareMeasured r k (some v) := by
  by_cases h : r.holds v k
  · rw [(compare_true_iff _ _ _).mpr h, compare_fact_all]
    intro z d hd hz
    change z = d*v at hz
    rw [hz]
    exact (positive_scale _ _ _ _ hd).mp h
  · rw [(compare_false_iff _ _ _).mpr h, compare_fact_none]
    intro z d hd hz
    change z = d*v at hz
    rw [hz]
    exact fun hg => h ((positive_scale _ _ _ _ hd).mpr hg)

/-! Scope of denial. Denial of a conditional as a whole is logically
different from negating its antecedent. Denial of a report also does not
supply an observed value. -/

theorem denial_of_conditional (p q : Prop) [Decidable p] :
    (¬ (p → q)) ↔ p ∧ ¬ q := by
  constructor
  · intro hn
    exact ⟨Decidable.byContradiction (fun hp => hn fun h => False.elim (hp h)),
      fun hq => hn fun _ => hq⟩
  · exact fun ⟨hp, hn⟩ h => hn (h hp)

theorem denial_of_clause_excludes_predicate_denial (r : Op) (x k : Int) (q : Prop)
    (hd : ¬ (r.holds x k → q)) : ¬ r.invert.holds x k := by
  intro h
  exact (invert_iff_not _ _ _).mp h ((denial_of_conditional _ _).mp hd).1

theorem predicate_denial_does_not_deny_clause (r : Op) (x k : Int) (q : Prop)
    (hp : r.invert.holds x k) : (r.holds x k → q) ∧ ¬ (¬ (r.holds x k → q)) := by
  have h : r.holds x k → q := fun hr => False.elim ((invert_iff_not _ _ _).mp hp hr)
  exact ⟨h, fun hn => hn h⟩

theorem denial_of_report_is_not_evidence (r : Op) (k : Int) :
    ¬ (∀ (reported : Prop) (o : Option Int), ¬ reported → Known o r.invert k) :=
  fun h => (absent_neither r k).2 (h False none (fun hf => hf))


/-- When scope is unresolved or refers to knowledge or a whole report,
there is no local numeric operator to invert. -/
inductive Scope where
  | affirmative | predicateDenial | knowledgeDenial | reportDenial | ambiguous

def projectOp (s : Scope) (r : Op) : Option Op :=
  match s with
  | .affirmative => some r
  | .predicateDenial => some r.invert
  | _ => none

theorem only_predicate_denial_inverts (s : Scope) (r : Op) :
    projectOp s r = some r.invert ↔ s = .predicateDenial := by
  cases s <;> cases r <;> simp [projectOp, Op.invert]

/-! A list of alternative values denotes possible observations.
It is distinct from independent paths supporting the same proposition. -/

def unanimous : List Verdict → Verdict
  | [] => .incomplete
  | h :: t => if t.all (fun a => decide (a = h)) then h else .incomplete

def compareAlternatives (r : Op) (k : Int) (xs : List Int) : Verdict :=
  unanimous (xs.map fun x => compareMeasured r k (some x))

theorem mixed_verdicts (vs : List Verdict)
    (hp : .sufficient ∈ vs) (hn : .blocked ∈ vs) : unanimous vs = .incomplete := by
  cases vs with
  | nil => rfl
  | cons h t =>
    simp only [unanimous]
    split
    next he =>
      have all_same : ∀ a ∈ h :: t, a = h := by
        intro a ha
        rcases List.mem_cons.mp ha with h' | h'
        · exact h'
        · exact of_decide_eq_true (List.all_eq_true.mp he a h')
      have contra := (all_same _ hp).trans (all_same _ hn).symm
      cases contra
    next => rfl

theorem mixed_alternatives (r : Op) (k x y : Int) (xs : List Int)
    (hx : x ∈ xs) (hy : y ∈ xs) (hp : r.holds x k) (hn : ¬ r.holds y k) :
    compareAlternatives r k xs = .incomplete :=
  mixed_verdicts _ (List.mem_map.mpr ⟨x, hx, (compare_true_iff _ _ _).mpr hp⟩)
    (List.mem_map.mpr ⟨y, hy, (compare_false_iff _ _ _).mpr hn⟩)

theorem mixed_upper_neighbors (k : Int) (xs : List Int)
    (he : k ∈ xs) (hg : k+1 ∈ xs) :
    compareAlternatives didNotExceed k xs = .incomplete :=
  mixed_alternatives _ _ _ _ _ he hg (Int.le_refl k)
    (Int.not_le.mpr (Int.lt_add_one_iff.mpr (Int.le_refl k)))

theorem mixed_six_seven :
    compareAlternatives didNotExceed 6 [6,7] = .incomplete ∧
    compareAlternatives didNotExceed 6 [7,6] = .incomplete ∧
    compareAlternatives didNotExceed 6 [6] = .sufficient ∧
    compareAlternatives didNotExceed 6 [7] = .blocked := by decide

/-! Each argument of 'gate' is the checked truth status of the
corresponding predicate. An absent blocker observation is unresolved.
An explicitly false blocker is different from an unobserved blocker. -/
def gate (condition blocker : Verdict) : Verdict :=
  match condition, blocker with
  | .blocked, _ | _, .sufficient => .blocked
  | .sufficient, .blocked => .sufficient
  | _, _ => .incomplete

theorem gate_sufficient_iff (c b : Verdict) :
    gate c b = .sufficient ↔ c = .sufficient ∧ b = .blocked := by
  cases c <;> cases b <;> simp [gate]

theorem gate_blocked_iff (c b : Verdict) :
    gate c b = .blocked ↔ c = .blocked ∨ b = .sufficient := by
  cases c <;> cases b <;> simp [gate]

theorem gate_missing (c b : Verdict) (hc : c ≠ .blocked) (hb : b ≠ .sufficient) :
    gate c b = .incomplete ↔ c = .incomplete ∨ b = .incomplete := by
  cases c <;> cases b <;> simp_all [gate]

theorem blocker_dominates (c : Verdict) : gate c .sufficient = .blocked :=
  (gate_blocked_iff _ _).mpr (Or.inr rfl)

theorem gate_measured (r s : Op) (k v : Int) (a b : Option Int) :
    gate (compareMeasured r k a) (compareMeasured s v b) = .sufficient ↔
    Known a r k ∧ Known b s.invert v := by
  rw [gate_sufficient_iff, known_iff_sufficient, known_negation_iff_blocked]

/-! A path is a nonempty conjunction of required source identifiers.
The paths are alternatives for the same result, not rival conclusions.
Removing a source invalidates every path that needs it. -/
structure Path where
  source : Nat
  dependencies : List Nat

def Path.required (p : Path) : List Nat := p.source :: p.dependencies

abbrev Live := Nat → Bool

def Supported (a : Live) (p : Path) : Prop := ∀ i ∈ p.required, a i = true

def hasSupport (a : Live) (ps : List Path) : Bool :=
  ps.any fun p => p.required.all a

def withdraw (a : Live) (i : Nat) : Live := fun j => if j = i then false else a j
def restore (a : Live) (i : Nat) : Live := fun j => if j = i then true else a j

theorem support_iff (a : Live) (ps : List Path) :
    hasSupport a ps = true ↔ ∃ p ∈ ps, Supported a p := by
  simp only [hasSupport, List.any_eq_true, List.all_eq_true, Supported]

theorem path_after_withdrawal (a : Live) (i : Nat) (p : Path) :
    Supported (withdraw a i) p ↔ Supported a p ∧ i ∉ p.required := by
  constructor
  · intro hw
    have hi : i ∉ p.required := by
      intro hm
      have h := hw i hm
      simp [withdraw] at h
    refine ⟨?_, hi⟩
    intro j hj
    have hji : j ≠ i := by intro h; exact hi (h ▸ hj)
    have h := hw j hj
    simpa [withdraw, hji] using h
  · rintro ⟨hp, hi⟩ j hj
    have hji : j ≠ i := by intro h; exact hi (h ▸ hj)
    simpa [withdraw, hji] using hp j hj

theorem support_after_withdrawal (a : Live) (i : Nat) (ps : List Path) :
    hasSupport (withdraw a i) ps = true ↔
    ∃ p ∈ ps, Supported a p ∧ i ∉ p.required := by
  simp only [support_iff, path_after_withdrawal]

theorem independent_path_survives (a : Live) (i : Nat) (ps : List Path) (p : Path)
    (hp : p ∈ ps) (hl : Supported a p) (hi : i ∉ p.required) :
    hasSupport (withdraw a i) ps = true :=
  (support_after_withdrawal _ _ _).mpr ⟨p, hp, hl, hi⟩

theorem withdrawal_cannot_create_support (a : Live) (i : Nat) (ps : List Path)
    (h : hasSupport (withdraw a i) ps = true) : hasSupport a ps = true := by
  obtain ⟨p, hp, hl, _⟩ := (support_after_withdrawal _ _ _).mp h
  exact (support_iff _ _).mpr ⟨p, hp, hl⟩

theorem all_paths_depend_iff_loss (a : Live) (i : Nat) (ps : List Path) :
    hasSupport (withdraw a i) ps = false ↔
    ∀ p ∈ ps, Supported a p → i ∈ p.required := by
  rw [Bool.eq_false_iff, Ne, support_after_withdrawal]
  constructor
  · intro h p hp hl
    exact Decidable.byContradiction fun hi => h ⟨p, hp, hl, hi⟩
  · rintro h ⟨p, hp, hl, hi⟩
    exact hi (h p hp hl)

theorem restore_live_source (a : Live) (i : Nat) (hi : a i = true) :
    restore (withdraw a i) i = a := by
  funext j
  by_cases h : j = i
  · subst j
    simp [restore, hi]
  · simp [restore, withdraw, h]

def supportedVerdict (a : Live) (ps : List Path) (v : Verdict) : Verdict :=
  if hasSupport a ps then v else .incomplete

theorem dependent_withdrawal_incomplete (a : Live) (i : Nat) (ps : List Path) (v : Verdict)
    (h : ∀ p ∈ ps, Supported a p → i ∈ p.required) :
    supportedVerdict (withdraw a i) ps v = .incomplete := by
  simp [supportedVerdict, (all_paths_depend_iff_loss _ _ _).mpr h]

theorem restoration_recovers_verdict (a : Live) (i : Nat) (ps : List Path) (v : Verdict)
    (hi : a i = true) :
    supportedVerdict (restore (withdraw a i) i) ps v = supportedVerdict a ps v := by
  rw [restore_live_source _ _ hi]

/-! A checked output carries two evidence equivalences. Its score is a
separate value in basis points. Any implementation satisfying this contract
has the same checked status for the same numeric inputs. -/
structure Checked (r : Op) (k : Int) (o : Option Int) where
  score : Fin 10001
  result : Verdict
  yes : result = .sufficient ↔ Known o r k
  no : result = .blocked ↔ Known o r.invert k

def certify (r : Op) (k : Int) (o : Option Int) (p : Fin 10001) : Checked r k o :=
  ⟨p, compareMeasured r k o, (known_iff_sufficient _ _ _).symm,
    (known_negation_iff_blocked _ _ _).symm⟩

theorem verdict_ext (u v : Verdict)
    (hy : u = .sufficient ↔ v = .sufficient) (hn : u = .blocked ↔ v = .blocked) :
    u = v := by
  cases u <;> cases v <;> simp_all

theorem probability_cannot_override {r : Op} {k : Int} {o : Option Int}
    (a b : Checked r k o) : a.result = b.result :=
  verdict_ext _ _ (a.yes.trans b.yes.symm) (a.no.trans b.no.symm)

theorem checked_agrees {r : Op} {k : Int} {o : Option Int} (a : Checked r k o) :
    a.result = compareMeasured r k o :=
  probability_cannot_override a (certify _ _ _ 0)

theorem over_limit_blocked_at_every_score (k x : Int) (h : k < x)
    (a : Checked didNotExceed k (some x)) : a.result = .blocked := by
  rw [checked_agrees, compare_false_iff]
  exact Int.not_le.mpr h

end Scope6
