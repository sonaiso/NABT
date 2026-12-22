import Init

/-!
Conditional semantics for repair, entailment, cues, and branch verification.
A linguistic analysis must supply the admissible repairs, ordering, models,
cues, applicability facts and transfer law. The arithmetic and Boolean examples
are illustrative models. Nothing here identifies an actual normative ruling.
-/
namespace Ifada.Indication

/- 1. Iqtiḍāʾ. The unexpanded reading is 'none'. A proposed repair
   is 'some r'. Adequacy and cost are given independently. -/
variable {R : Type} {ok : Option R → Prop} {cost : R → Nat}
         {P Q : R → Prop} {x y : R}

def Minimal (ok : Option R → Prop) (cost : R → Nat) (r : R) : Prop :=
  ok (some r) ∧ ∀ s, ok (some s) → cost r ≤ cost s

def Required (ok : Option R → Prop) (cost : R → Nat) (p : R → Prop) : Prop :=
  ¬ ok none ∧ (∃ r, Minimal ok cost r) ∧ ∀ r, Minimal ok cost r → p r

theorem adequate_literal_blocks (h : ok none) : ¬ Required ok cost P :=
  fun req => req.1 h

theorem no_empty_repair_set (h : ¬ ∃ r, Minimal ok cost r) :
    ¬ Required ok cost P := fun req => h req.2.1

theorem common_part (h : Required ok cost P) (k : Required ok cost Q) :
    Required ok cost (fun r => P r ∧ Q r) :=
  ⟨h.1,h.2.1,fun r hr => ⟨h.2.2 r hr,k.2.2 r hr⟩⟩

theorem competing_repairs_have_equal_cost (hx : Minimal ok cost x)
    (hy : Minimal ok cost y) : cost x = cost y :=
  Nat.le_antisymm (hx.2 y hy.1) (hy.2 x hx.1)

theorem no_unique_repair (hx : Minimal ok cost x) (hy : Minimal ok cost y)
    (different : x ≠ y) : ¬ ∃ z, Required ok cost (fun r => r = z) := by
  rintro ⟨_,req⟩
  exact different ((req.2.2 x hx).trans (req.2.2 y hy).symm)

theorem disputed_detail (hx : Minimal ok cost x) (hy : Minimal ok cost y)
    (px : P x) (ny : ¬ P y) :
    ¬ Required ok cost P ∧ ¬ Required ok cost (fun r => ¬ P r) :=
  ⟨fun req => ny (req.2.2 y hy),fun req => req.2.2 x hx px⟩

/- 2. Ishāra. The implication must be true in a nonempty model class.
   The speaker's intention is a separate parameter. -/
def Entailed {W : Type} (models claim : W → Prop) : Prop :=
  (∃ w, models w) ∧ ∀ w, models w → claim w

theorem no_empty_models {W : Type} (p : W → Prop) :
    ¬ Entailed (fun _ => False) p := by
  rintro ⟨⟨_,bad⟩,_⟩
  exact bad

structure Span where
  first : Nat
  gap : Nat
  last : Nat

def Measured (w : Span) : Prop :=
  w.first + w.gap + w.last = 10 ∧ w.first = 4

def Adjacent (w : Span) : Prop := Measured w ∧ w.gap = 0

theorem contiguous_remainder : Entailed Adjacent (fun w => w.last = 6) := by
  refine ⟨⟨⟨4,0,6⟩,⟨rfl,rfl⟩,rfl⟩,?_⟩
  rintro w ⟨⟨ht,hf⟩,hg⟩
  omega

theorem gap_loses_exact_value : ¬ Entailed Measured (fun w => w.last = 6) := by
  intro h
  have bad : (5 : Nat) = 6 := h.2 ⟨4,1,5⟩ ⟨rfl,rfl⟩
  contradiction

theorem gap_preserves_upper_bound : Entailed Measured (fun w => w.last ≤ 6) := by
  refine ⟨⟨⟨4,1,5⟩,rfl,rfl⟩,?_⟩
  rintro w ⟨ht,hf⟩
  omega

theorem entailment_alone_does_not_prove_intent :
    ¬ (∀ intended : Prop, Entailed Adjacent (fun w => w.last = 6) → intended) :=
  fun h => h False contiguous_remainder

/- 3. Īmāʾ. Two response functions agree in the observed case but differ
   when that feature is switched off. This tests a single contrast, not a
   general definition of causation. -/
def Contrast (response : Bool → Bool) : Prop :=
  response true ≠ response false

theorem coincidence_does_not_identify_contrast :
    ∃ f g : Bool → Bool, f true = true ∧ g true = true ∧
      Contrast f ∧ ¬ Contrast g :=
  ⟨id,fun _ => true,rfl,rfl,Ne.symm Bool.false_ne_true,fun h => h rfl⟩

def Candidate (feature outcome marker relevant cleared : Prop) : Prop :=
  feature ∧ outcome ∧ marker ∧ relevant ∧ cleared

theorem bare_pair_is_insufficient :
    ¬ Candidate True True False True True := fun h => h.2.2.1

/-- Countermodel: every source cue is present. The target shares the feature
but the result holds only at the source. -/
theorem cues_alone_do_not_transfer :
    ∃ feature outcome : Bool → Prop,
      Candidate (feature true) (outcome true) True True True ∧
      feature false ∧ ¬ outcome false :=
  ⟨fun _ => True,fun v => v = true,⟨True.intro,rfl,True.intro,True.intro,True.intro⟩,
    True.intro,Bool.false_ne_true⟩

/- 4. Taḥqīq al-manāṭ. Source cues, the external transfer law, and a
   branch-specific record of applicability have distinct roles. Withdrawing
   that record revokes this route even if the underlying facts remain true. -/
variable {A : Type} {key result domain clear : A → Prop}
         {origin branch : A} {marker relevant checked : Prop}
         {e : A → Prop}

def Law (key result domain clear : A → Prop) (origin : A) : Prop :=
  key origin → result origin →
  ∀ b, domain b → key b → clear b → result b

def Verified (e domain key clear : A → Prop) (b : A) : Prop :=
  e b ∧ domain b ∧ key b ∧ clear b

def BranchRoute (e domain key clear result : A → Prop) (origin branch : A)
    (marker relevant checked : Prop) : Prop :=
  Candidate (key origin) (result origin) marker relevant checked ∧
  Law key result domain clear origin ∧ Verified e domain key clear branch

theorem branch_sound (h : BranchRoute e domain key clear result origin branch
    marker relevant checked) : result branch := by
  obtain ⟨⟨sourceKey,sourceResult,_⟩,law,_,inScope,targetKey,noBlocker⟩ := h
  exact law sourceKey sourceResult branch inScope targetKey noBlocker

def remove (e : A → Prop) (b : A) : A → Prop := fun v => e v ∧ v ≠ b

theorem withdrawn_branch :
    ¬ BranchRoute (remove e branch) domain key clear result origin branch
      marker relevant checked :=
  fun h => h.2.2.1.2 rfl

theorem other_branch_unchanged {other : A} (hne : other ≠ branch) :
    BranchRoute (remove e branch) domain key clear result origin other
      marker relevant checked ↔
    BranchRoute e domain key clear result origin other marker relevant checked := by
  constructor
  · rintro ⟨c,l,⟨⟨h,_⟩,facts⟩⟩
    exact ⟨c,l,h,facts⟩
  · rintro ⟨c,l,h,facts⟩
    exact ⟨c,l,⟨h,hne⟩,facts⟩

theorem restore_branch :
    BranchRoute (fun v => remove e branch v ∨ (v = branch ∧ e v))
      domain key clear result origin branch marker relevant checked ↔
    BranchRoute e domain key clear result origin branch marker relevant checked := by
  constructor
  · rintro ⟨c,l,h,facts⟩
    exact ⟨c,l,h.elim (fun h => h.1) (fun h => h.2),facts⟩
  · rintro ⟨c,l,h,facts⟩
    exact ⟨c,l,Or.inr ⟨rfl,h⟩,facts⟩

#print axioms adequate_literal_blocks
#print axioms no_empty_repair_set
#print axioms common_part
#print axioms competing_repairs_have_equal_cost
#print axioms no_unique_repair
#print axioms disputed_detail
#print axioms no_empty_models
#print axioms contiguous_remainder
#print axioms gap_loses_exact_value
#print axioms gap_preserves_upper_bound
#print axioms entailment_alone_does_not_prove_intent
#print axioms coincidence_does_not_identify_contrast
#print axioms bare_pair_is_insufficient
#print axioms cues_alone_do_not_transfer
#print axioms branch_sound
#print axioms withdrawn_branch
#print axioms other_branch_unchanged
#print axioms restore_branch

end Ifada.Indication
