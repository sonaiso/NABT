import Std

/-!
NABT FDE: independent evidence signs, compositional provenance, and finite
inclusion-minimal completion plans. Evidence approval is an external premise.
This is a specification proof, not a refinement proof of the Python runtime.
-/
namespace Nabt.ComputedFDE

structure Value where
  pos : Bool
  neg : Bool
  deriving DecidableEq, Repr

def N : Value := ⟨false, false⟩
def T : Value := ⟨true, false⟩
def F : Value := ⟨false, true⟩
def B : Value := ⟨true, true⟩
def vnot (a : Value) : Value := ⟨a.neg, a.pos⟩
def vand (a b : Value) : Value := ⟨a.pos && b.pos, a.neg || b.neg⟩
def vor (a b : Value) : Value := ⟨a.pos || b.pos, a.neg && b.neg⟩
def designated (a : Value) : Bool := a.pos
def uncontested (a : Value) : Bool := a.pos && !a.neg
def InfoLE (a b : Value) : Prop :=
  (a.pos = true → b.pos = true) ∧ (a.neg = true → b.neg = true)

theorem four_values_exhaustive (a : Value) : a = N ∨ a = T ∨ a = F ∨ a = B := by
  rcases a with ⟨p, n⟩; cases p <;> cases n <;> decide

theorem neg_involution (a : Value) : vnot (vnot a) = a := by cases a; rfl
theorem neg_unknown : vnot N = N := rfl
theorem neg_conflict : vnot B = B := rfl
theorem conjunction_commutative (a b : Value) : vand a b = vand b a := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> rfl
theorem disjunction_commutative (a b : Value) : vor a b = vor b a := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> rfl
theorem conjunction_associative (a b c : Value) : vand (vand a b) c = vand a (vand b c) := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩; rcases c with ⟨cp, cn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> cases cp <;> cases cn <;> rfl
theorem disjunction_associative (a b c : Value) : vor (vor a b) c = vor a (vor b c) := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩; rcases c with ⟨cp, cn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> cases cp <;> cases cn <;> rfl
theorem de_morgan_conjunction (a b : Value) : vnot (vand a b) = vor (vnot a) (vnot b) := rfl
theorem de_morgan_disjunction (a b : Value) : vnot (vor a b) = vand (vnot a) (vnot b) := rfl
theorem conjunction_distributes (a b c : Value) :
    vand a (vor b c) = vor (vand a b) (vand a c) := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩; rcases c with ⟨cp, cn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> cases cp <;> cases cn <;> rfl
theorem disjunction_distributes (a b c : Value) :
    vor a (vand b c) = vand (vor a b) (vor a c) := by
  rcases a with ⟨ap, an⟩; rcases b with ⟨bp, bn⟩; rcases c with ⟨cp, cn⟩
  cases ap <;> cases an <;> cases bp <;> cases bn <;> cases cp <;> cases cn <;> rfl
theorem neg_info_monotone (a b : Value) (h : InfoLE a b) : InfoLE (vnot a) (vnot b) := ⟨h.2, h.1⟩
theorem conjunction_info_monotone (a a' b b' : Value)
    (ha : InfoLE a a') (hb : InfoLE b b') : InfoLE (vand a b) (vand a' b') := by
  constructor
  · intro h
    rcases Bool.and_eq_true_iff.mp h with ⟨h1, h2⟩
    exact Bool.and_eq_true_iff.mpr ⟨ha.1 h1, hb.1 h2⟩
  · intro h
    rcases Bool.or_eq_true_iff.mp h with h1 | h2
    · exact Bool.or_eq_true_iff.mpr (Or.inl (ha.2 h1))
    · exact Bool.or_eq_true_iff.mpr (Or.inr (hb.2 h2))
theorem disjunction_info_monotone (a a' b b' : Value)
    (ha : InfoLE a a') (hb : InfoLE b b') : InfoLE (vor a b) (vor a' b') := by
  constructor
  · intro h
    rcases Bool.or_eq_true_iff.mp h with h1 | h2
    · exact Bool.or_eq_true_iff.mpr (Or.inl (ha.1 h1))
    · exact Bool.or_eq_true_iff.mpr (Or.inr (hb.1 h2))
  · intro h
    rcases Bool.and_eq_true_iff.mp h with ⟨h1, h2⟩
    exact Bool.and_eq_true_iff.mpr ⟨ha.2 h1, hb.2 h2⟩
theorem conflict_is_designated_but_not_uncontested :
    designated B = true ∧ uncontested B = false := by decide
theorem no_explosion_counterexample :
    designated B = true ∧ designated (vnot B) = true ∧ designated N = false := by decide
theorem no_material_detachment_counterexample :
    designated B = true ∧ designated (vor (vnot B) N) = true ∧ designated N = false := by decide
theorem missing_is_not_refuted : N ≠ F := by decide

inductive Formula where
  | atom : Nat → Formula
  | neg : Formula → Formula
  | conj : Formula → Formula → Formula
  | disj : Formula → Formula → Formula
  deriving DecidableEq, Repr

def evaluate (env : Nat → Value) : Formula → Value
  | .atom n => env n
  | .neg a => vnot (evaluate env a)
  | .conj a b => vand (evaluate env a) (evaluate env b)
  | .disj a b => vor (evaluate env a) (evaluate env b)

theorem formula_info_monotone (a : Formula) (e e' : Nat → Value)
    (h : ∀ n, InfoLE (e n) (e' n)) : InfoLE (evaluate e a) (evaluate e' a) := by
  induction a with
  | atom n => exact h n
  | neg a ih => exact neg_info_monotone _ _ ih
  | conj a b ia ib => exact conjunction_info_monotone _ _ _ _ ia ib
  | disj a b ia ib => exact disjunction_info_monotone _ _ _ _ ia ib

/- Support families are finite disjunctions of finite conjunctions. The empty
support is the conjunction unit; a bare empty family is no support. Runtime
fact/rule derivations separately require source and rule witnesses. -/
abbrev Support := List Nat
abbrev Family := List Support
def AvailableSupport (av : Nat → Bool) (s : Support) : Prop := ∀ x ∈ s, av x = true
instance (av : Nat → Bool) (s : Support) : Decidable (AvailableSupport av s) :=
  inferInstanceAs (Decidable (∀ x ∈ s, av x = true))
def Supported (av : Nat → Bool) (ss : Family) : Prop := ∃ s ∈ ss, AvailableSupport av s
instance (av : Nat → Bool) (ss : Family) : Decidable (Supported av ss) :=
  inferInstanceAs (Decidable (∃ s ∈ ss, AvailableSupport av s))
def alternatives (a b : Family) : Family := a ++ b
def products (a b : Family) : Family := a.flatMap (fun x => b.map (fun y => x ++ y))

theorem support_append (av : Nat → Bool) (a b : Support) :
    AvailableSupport av (a ++ b) ↔ AvailableSupport av a ∧ AvailableSupport av b := by
  constructor
  · intro h
    exact ⟨fun x hx => h x (List.mem_append.mpr (Or.inl hx)),
      fun x hx => h x (List.mem_append.mpr (Or.inr hx))⟩
  · rintro ⟨ha, hb⟩ x hx
    rcases List.mem_append.mp hx with h | h
    · exact ha x h
    · exact hb x h
theorem alternatives_supported (av : Nat → Bool) (a b : Family) :
    Supported av (alternatives a b) ↔ Supported av a ∨ Supported av b := by
  simp [Supported, alternatives, or_and_right, exists_or]
theorem products_supported (av : Nat → Bool) (a b : Family) :
    Supported av (products a b) ↔ Supported av a ∧ Supported av b := by
  constructor
  · rintro ⟨s, hs, hv⟩
    obtain ⟨x, hx, hmap⟩ := List.mem_flatMap.mp hs
    obtain ⟨y, hy, heq⟩ := List.mem_map.mp hmap
    subst s
    exact ⟨⟨x, hx, (support_append av x y).mp hv |>.1⟩,
      ⟨y, hy, (support_append av x y).mp hv |>.2⟩⟩
  · rintro ⟨⟨x, hx, vx⟩, ⟨y, hy, vy⟩⟩
    refine ⟨x ++ y, ?_, (support_append av x y).mpr ⟨vx, vy⟩⟩
    exact List.mem_flatMap.mpr ⟨x, hx, List.mem_map.mpr ⟨y, hy, rfl⟩⟩

structure Provenance where
  pos : Family
  neg : Family
  deriving DecidableEq, Repr
def pnot (a : Provenance) : Provenance := ⟨a.neg, a.pos⟩
def pand (a b : Provenance) : Provenance := ⟨products a.pos b.pos, alternatives a.neg b.neg⟩
def por (a b : Provenance) : Provenance := ⟨alternatives a.pos b.pos, products a.neg b.neg⟩
def interpret (av : Nat → Bool) (p : Provenance) : Value :=
  ⟨decide (Supported av p.pos), decide (Supported av p.neg)⟩
def provenance (env : Nat → Provenance) : Formula → Provenance
  | .atom n => env n
  | .neg a => pnot (provenance env a)
  | .conj a b => pand (provenance env a) (provenance env b)
  | .disj a b => por (provenance env a) (provenance env b)

theorem interpret_not (av : Nat → Bool) (a : Provenance) :
    interpret av (pnot a) = vnot (interpret av a) := rfl
theorem interpret_and (av : Nat → Bool) (a b : Provenance) :
    interpret av (pand a b) = vand (interpret av a) (interpret av b) := by
  simp [interpret, pand, vand, products_supported, alternatives_supported]
theorem interpret_or (av : Nat → Bool) (a b : Provenance) :
    interpret av (por a b) = vor (interpret av a) (interpret av b) := by
  simp [interpret, por, vor, products_supported, alternatives_supported]
theorem formula_provenance_exact (av : Nat → Bool) (env : Nat → Provenance) (a : Formula) :
    interpret av (provenance env a) = evaluate (fun n => interpret av (env n)) a := by
  induction a with
  | atom n => rfl
  | neg a ih => simpa [provenance, evaluate, interpret_not] using congrArg vnot ih
  | conj a b ia ib => simp [provenance, evaluate, interpret_and, ia, ib]
  | disj a b ia ib => simp [provenance, evaluate, interpret_or, ia, ib]

/- Nat labels stand for typed requests (FACT/RULE/etc.) or exact evidence refs;
their meaning is fixed by the external, finite support-family construction. -/
def Subset (a b : Support) : Prop := ∀ x ∈ a, x ∈ b
instance (a b : Support) : Decidable (Subset a b) :=
  inferInstanceAs (Decidable (∀ x ∈ a, x ∈ b))
def gap (av : Nat → Bool) (s : Support) : Support := s.filter (fun x => !(av x))
def gaps (av : Nat → Bool) (ss : Family) : Family := ss.map (gap av)
def extend (av : Nat → Bool) (added : Support) : Nat → Bool := fun x => av x || decide (x ∈ added)
def MinimalIn (gs : Family) (m : Support) : Prop :=
  m ∈ gs ∧ ∀ h ∈ gs, Subset h m → Subset m h
instance (gs : Family) (m : Support) : Decidable (MinimalIn gs m) :=
  inferInstanceAs (Decidable (m ∈ gs ∧ ∀ h ∈ gs, Subset h m → Subset m h))
def minimalPlans (av : Nat → Bool) (ss : Family) : Family :=
  let gs := gaps av ss
  gs.filter (fun m => decide (MinimalIn gs m))

theorem subset_refl (a : Support) : Subset a a := fun _ h => h
theorem subset_trans {a b c : Support} (ab : Subset a b) (bc : Subset b c) : Subset a c :=
  fun x hx => bc x (ab x hx)
theorem gap_membership (av : Nat → Bool) (s : Support) (x : Nat) :
    x ∈ gap av s ↔ x ∈ s ∧ av x = false := by simp [gap]
theorem gap_completion_exact (av : Nat → Bool) (s added : Support) :
    AvailableSupport (extend av added) s ↔ Subset (gap av s) added := by
  constructor
  · intro h x hx
    obtain ⟨hs, hf⟩ := (gap_membership av s x).mp hx
    have hv := h x hs
    simpa [extend, hf] using hv
  · intro h x hx
    cases hv : av x with
    | true => simp [extend, hv]
    | false =>
      have hm := h x ((gap_membership av s x).mpr ⟨hx, hv⟩)
      simp [extend, hv, hm]
theorem gap_is_sufficient (av : Nat → Bool) (s : Support) :
    AvailableSupport (extend av (gap av s)) s :=
  (gap_completion_exact av s _).mpr (subset_refl _)
theorem family_completion_exact (av : Nat → Bool) (ss : Family) (added : Support) :
    Supported (extend av added) ss ↔ ∃ g ∈ gaps av ss, Subset g added := by
  constructor
  · rintro ⟨s, hs, hv⟩
    exact ⟨gap av s, List.mem_map.mpr ⟨s, hs, rfl⟩, (gap_completion_exact av s added).mp hv⟩
  · rintro ⟨g, hg, hsub⟩
    obtain ⟨s, hs, heq⟩ := List.mem_map.mp hg
    subst g
    exact ⟨s, hs, (gap_completion_exact av s added).mpr hsub⟩

/- Finite-family completeness uses inclusion minimality, not cardinality. -/
theorem finite_minimal_below (gs : Family) (g : Support) (hg : g ∈ gs) :
    ∃ m, MinimalIn gs m ∧ Subset m g := by
  induction gs generalizing g with
  | nil => simp at hg
  | cons a rest ih =>
    by_cases smaller : ∃ h ∈ rest, Subset h g
    · obtain ⟨h, hh, hgsub⟩ := smaller
      obtain ⟨m, ⟨hm, hmin⟩, hmh⟩ := ih h hh
      have hmg := subset_trans hmh hgsub
      by_cases ham : Subset a m
      · refine ⟨a, ⟨by simp, ?_⟩, subset_trans ham hmg⟩
        intro x hx hxa
        rcases List.mem_cons.mp hx with heq | hrest
        · subst x; exact subset_refl a
        · exact subset_trans ham (hmin x hrest (subset_trans hxa ham))
      · refine ⟨m, ⟨by simp [hm], ?_⟩, hmg⟩
        intro x hx hxm
        rcases List.mem_cons.mp hx with heq | hrest
        · subst x; exact False.elim (ham hxm)
        · exact hmin x hrest hxm
    · have ga : g = a := by
        rcases List.mem_cons.mp hg with h | h
        · exact h
        · exact False.elim (smaller ⟨g, h, subset_refl g⟩)
      subst g
      refine ⟨a, ⟨by simp, ?_⟩, subset_refl a⟩
      intro x hx hxa
      rcases List.mem_cons.mp hx with heq | hrest
      · subst x; exact subset_refl a
      · exact False.elim (smaller ⟨x, hrest, hxa⟩)

theorem minimalPlans_membership (av : Nat → Bool) (ss : Family) (m : Support) :
    m ∈ minimalPlans av ss ↔ MinimalIn (gaps av ss) m := by
  simp only [minimalPlans, List.mem_filter, decide_eq_true_eq]
  exact ⟨fun h => h.2, fun h => ⟨h.1, h⟩⟩

theorem minimal_plan_sound (av : Nat → Bool) (ss : Family) (m : Support)
    (hm : m ∈ minimalPlans av ss) : Supported (extend av m) ss := by
  have hmin := (minimalPlans_membership av ss m).mp hm
  exact (family_completion_exact av ss m).mpr ⟨m, hmin.1, subset_refl m⟩

theorem minimal_plan_complete (av : Nat → Bool) (ss : Family) (added : Support)
    (h : Supported (extend av added) ss) :
    ∃ m ∈ minimalPlans av ss, Subset m added := by
  obtain ⟨g, hg, hsub⟩ := (family_completion_exact av ss added).mp h
  obtain ⟨m, hmin, hmg⟩ := finite_minimal_below (gaps av ss) g hg
  exact ⟨m, (minimalPlans_membership av ss m).mpr hmin, subset_trans hmg hsub⟩

theorem minimal_plans_antichain (av : Nat → Bool) (ss : Family) (m n : Support)
    (hm : m ∈ minimalPlans av ss) (hn : n ∈ minimalPlans av ss)
    (h : Subset n m) : Subset m n := by
  have mm := (minimalPlans_membership av ss m).mp hm
  have nn := (minimalPlans_membership av ss n).mp hn
  exact mm.2 n nn.1 h

theorem minimal_plan_irredundant (av : Nat → Bool) (ss : Family) (m added : Support)
    (hm : m ∈ minimalPlans av ss) (ham : Subset added m)
    (hs : Supported (extend av added) ss) : Subset m added := by
  obtain ⟨n, hn, hna⟩ := minimal_plan_complete av ss added hs
  exact subset_trans (minimal_plans_antichain av ss m n hm hn (subset_trans hna ham)) hna

theorem sufficient_iff_contains_minimal_plan (av : Nat → Bool) (ss : Family) (added : Support) :
    Supported (extend av added) ss ↔ ∃ m ∈ minimalPlans av ss, Subset m added := by
  constructor
  · exact minimal_plan_complete av ss added
  · rintro ⟨m, hm, hma⟩
    have hmin := (minimalPlans_membership av ss m).mp hm
    exact (family_completion_exact av ss added).mpr ⟨m, hmin.1, hma⟩

def minimalFamily (ss : Family) : Family := ss.filter (fun m => decide (MinimalIn ss m))
theorem antichain_pruning_preserves_supported (av : Nat → Bool) (ss : Family) :
    Supported av (minimalFamily ss) ↔ Supported av ss := by
  constructor
  · rintro ⟨s, hs, hv⟩
    exact ⟨s, (List.mem_filter.mp hs).1, hv⟩
  · rintro ⟨s, hs, hv⟩
    obtain ⟨m, hmin, hms⟩ := finite_minimal_below ss s hs
    refine ⟨m, List.mem_filter.mpr ⟨hmin.1, decide_eq_true hmin⟩, ?_⟩
    exact fun x hx => hv x (hms x hx)

theorem additions_preserve_existing_support (av : Nat → Bool) (ss : Family) (added : Support)
    (h : Supported av ss) : Supported (extend av added) ss := by
  obtain ⟨s, hs, hv⟩ := h
  refine ⟨s, hs, ?_⟩
  intro x hx
  simp [extend, hv x hx]

theorem additions_do_not_resolve_existing_conflict (av : Nat → Bool) (p : Provenance)
    (added : Support) (hp : Supported av p.pos) (hn : Supported av p.neg) :
    interpret (extend av added) p = B := by
  have hp' := additions_preserve_existing_support av p.pos added hp
  have hn' := additions_preserve_existing_support av p.neg added hn
  simp [interpret, hp', hn', B]

theorem no_support_no_completion (av : Nat → Bool) (added : Support) :
    ¬ Supported (extend av added) [] := by simp [Supported]
theorem no_support_no_plans (av : Nat → Bool) : minimalPlans av [] = [] := by
  simp [minimalPlans, gaps]

/- Completion applies independently to each FDE sign. -/
theorem formula_positive_completion_exact (av : Nat → Bool) (env : Nat → Provenance)
    (a : Formula) (added : Support) :
    (evaluate (fun n => interpret (extend av added) (env n)) a).pos = true ↔
      ∃ m ∈ minimalPlans av (provenance env a).pos, Subset m added := by
  rw [← formula_provenance_exact]
  simpa [interpret] using sufficient_iff_contains_minimal_plan av (provenance env a).pos added
theorem formula_negative_completion_exact (av : Nat → Bool) (env : Nat → Provenance)
    (a : Formula) (added : Support) :
    (evaluate (fun n => interpret (extend av added) (env n)) a).neg = true ↔
      ∃ m ∈ minimalPlans av (provenance env a).neg, Subset m added := by
  rw [← formula_provenance_exact]
  simpa [interpret] using sufficient_iff_contains_minimal_plan av (provenance env a).neg added

structure EvidenceRef where
  id : Nat
  revision : Nat
  claim : Nat
  scope : Nat
  deriving DecidableEq, Repr
structure Entry where
  revision : Nat
  claim : Nat
  scope : Nat
  approved : Bool
  deriving DecidableEq, Repr
abbrev Ledger := Nat → Entry
def ValidRef (l : Ledger) (r : EvidenceRef) : Prop :=
  (l r.id).revision = r.revision ∧ (l r.id).claim = r.claim ∧
  (l r.id).scope = r.scope ∧ (l r.id).approved = true
instance (l : Ledger) (r : EvidenceRef) : Decidable (ValidRef l r) :=
  inferInstanceAs (Decidable (_ ∧ _ ∧ _ ∧ _))
def refAvailability (l : Ledger) (refs : Nat → EvidenceRef) : Nat → Bool :=
  fun x => decide (ValidRef l (refs x))
def withdraw (l : Ledger) (id : Nat) : Ledger := fun k =>
  if k = id then { l k with revision := (l k).revision + 1, approved := false } else l k
def restore (l : Ledger) (id : Nat) : Ledger := fun k =>
  if k = id then { l k with revision := (l k).revision + 1, approved := false } else l k
def approve (l : Ledger) (id : Nat) : Ledger := fun k =>
  if k = id then { l k with approved := true } else l k
def currentRef (l : Ledger) (id : Nat) : EvidenceRef :=
  ⟨id, (l id).revision, (l id).claim, (l id).scope⟩

theorem withdrawal_invalidates_ref (l : Ledger) (id : Nat) (r : EvidenceRef)
    (hid : r.id = id) : ¬ ValidRef (withdraw l id) r := by simp [ValidRef, withdraw, hid]
theorem restored_ref_pending (l : Ledger) (id : Nat) (r : EvidenceRef)
    (hid : r.id = id) : ¬ ValidRef (restore l id) r := by simp [ValidRef, restore, hid]
theorem fresh_review_valid (l : Ledger) (id : Nat) :
    ValidRef (approve l id) (currentRef l id) := by simp [ValidRef, approve, currentRef]
theorem approved_restoration_never_revives_old_revision (l : Ledger) (id : Nat) (r : EvidenceRef)
    (hid : r.id = id) (hrev : r.revision = (l id).revision) :
    ¬ ValidRef (approve (restore (withdraw l id) id) id) r := by
  intro h
  have impossible : (l id).revision + 1 + 1 = (l id).revision := by
    simpa [approve, restore, withdraw, hid, hrev] using h.1
  omega
theorem withdrawal_blocks_every_dependent_support (l : Ledger) (refs : Nat → EvidenceRef)
    (id : Nat) (ss : Family) (necessary : ∀ s ∈ ss, ∃ x ∈ s, (refs x).id = id) :
    ¬ Supported (refAvailability (withdraw l id) refs) ss := by
  rintro ⟨s, hs, hv⟩
  obtain ⟨x, hx, hid⟩ := necessary s hs
  have hr : ValidRef (withdraw l id) (refs x) := by simpa [refAvailability] using hv x hx
  exact withdrawal_invalidates_ref l id (refs x) hid hr
theorem withdrawal_preserves_independent_alternative (l : Ledger) (refs : Nat → EvidenceRef)
    (id : Nat) (ss : Family) (s : Support) (hs : s ∈ ss)
    (independent : ∀ x ∈ s, (refs x).id ≠ id)
    (valid : AvailableSupport (refAvailability l refs) s) :
    Supported (refAvailability (withdraw l id) refs) ss := by
  refine ⟨s, hs, ?_⟩
  intro x hx
  apply decide_eq_true
  have hv : ValidRef l (refs x) := of_decide_eq_true (valid x hx)
  simpa [ValidRef, withdraw, independent x hx] using hv

theorem withdrawal_blocks_formula_positive (l : Ledger) (refs : Nat → EvidenceRef)
    (env : Nat → Provenance) (a : Formula) (id : Nat)
    (necessary : ∀ s ∈ (provenance env a).pos, ∃ x ∈ s, (refs x).id = id) :
    (evaluate (fun n => interpret (refAvailability (withdraw l id) refs) (env n)) a).pos = false := by
  rw [← formula_provenance_exact]
  have hn := withdrawal_blocks_every_dependent_support l refs id (provenance env a).pos necessary
  simp [interpret, hn]

theorem restored_approval_blocks_old_support_family (l : Ledger) (refs : Nat → EvidenceRef)
    (ss : Family) (id : Nat)
    (necessary : ∀ s ∈ ss, ∃ x ∈ s, (refs x).id = id ∧ (refs x).revision = (l id).revision) :
    ¬ Supported (refAvailability (approve (restore (withdraw l id) id) id) refs) ss := by
  rintro ⟨s, hs, hv⟩
  obtain ⟨x, hx, hid, hrev⟩ := necessary s hs
  exact approved_restoration_never_revives_old_revision l id (refs x) hid hrev
    (of_decide_eq_true (hv x hx))

/- Relation values describe transition applicability, not output truth. -/
def licenseValue (approved : Bool) : Value := ⟨approved, false⟩
def relationValue (approved : Bool) (condition : Value) : Value :=
  vand (licenseValue approved) condition
theorem relation_positive_requires_license (a : Bool) (c : Value)
    (h : (relationValue a c).pos = true) : a = true ∧ c.pos = true := by
  simpa [relationValue, licenseValue, vand] using h
theorem relation_negative_is_condition_negative (a : Bool) (c : Value) :
    (relationValue a c).neg = c.neg := by simp [relationValue, licenseValue, vand]
theorem missing_license_is_not_refutation : relationValue false T = N := rfl
theorem conflicted_condition_can_support_transition : (relationValue true B).pos = true := rfl

def licenseProvenance (witness : Nat) : Provenance := ⟨[[witness]], []⟩
def relationProvenance (witness : Nat) (condition : Provenance) : Provenance :=
  pand (licenseProvenance witness) condition
theorem relation_positive_support_contains_license (witness : Nat) (condition : Provenance)
    (s : Support) (hs : s ∈ (relationProvenance witness condition).pos) : witness ∈ s := by
  obtain ⟨a, ha, hmap⟩ := List.mem_flatMap.mp hs
  have ha' : a = [witness] := by simpa [relationProvenance, licenseProvenance, pand] using ha
  obtain ⟨b, _, heq⟩ := List.mem_map.mp hmap
  subst s
  simp [ha']
theorem relation_positive_support_nonempty (witness : Nat) (condition : Provenance)
    (s : Support) (hs : s ∈ (relationProvenance witness condition).pos) : s ≠ [] := by
  have hw := relation_positive_support_contains_license witness condition s hs
  intro h
  simp [h] at hw
theorem license_interpretation (av : Nat → Bool) (witness : Nat) :
    interpret av (licenseProvenance witness) = licenseValue (av witness) := by
  cases h : av witness <;> simp [interpret, licenseProvenance, licenseValue, Supported, AvailableSupport, h]
theorem relation_provenance_exact (av : Nat → Bool) (witness : Nat) (condition : Provenance) :
    interpret av (relationProvenance witness condition) = relationValue (av witness) (interpret av condition) := by
  simp [relationProvenance, relationValue, interpret_and, license_interpretation]
theorem relation_positive_completion_exact (av : Nat → Bool) (witness : Nat)
    (condition : Provenance) (added : Support) :
    (relationValue (extend av added witness) (interpret (extend av added) condition)).pos = true ↔
      ∃ m ∈ minimalPlans av (relationProvenance witness condition).pos, Subset m added := by
  rw [← relation_provenance_exact]
  simpa [interpret] using sufficient_iff_contains_minimal_plan av (relationProvenance witness condition).pos added

inductive Stage where
  | conception | linking | interpretation | judgment
  deriving DecidableEq, Repr
def evaluateAt (_stage : Stage) (env : Nat → Value) (a : Formula) : Value := evaluate env a
theorem evaluation_at_every_stage (s : Stage) (env : Nat → Value) (a : Formula) :
    evaluateAt s env a = evaluate env a := rfl



end Nabt.ComputedFDE
