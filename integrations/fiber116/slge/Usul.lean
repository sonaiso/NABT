import Init

/-!
Parametric inference checks for an explicit interpretation.
All predicates, certificates, scopes, dates, and transfer laws are inputs.
No text is classified here, and no legal or religious ruling is supplied.
-/
namespace Ifada.Usul

variable {α : Type} {D P C E : α → Prop} {x y : α}

/- 1. Quantification, restriction, exception, and selection.
   An exception removes an individual from this scope. It does not by
   itself entail the opposite predicate for the excluded individual. -/
def Scope (domain qualify excepted : α → Prop) (v : α) : Prop :=
  domain v ∧ qualify v ∧ ¬ excepted v

def Every (d p : α → Prop) : Prop := ∀ v, d v → p v

def AtLeastOne (d p : α → Prop) : Prop := ∃ v, d v ∧ p v

def Pick (d p : α → Prop) (v : α) : Prop := d v ∧ p v

theorem restrict_every (h : Every D P) : Every (Scope D C E) P :=
  fun v hv => h v hv.1

theorem excluded (h : E x) : ¬ Scope D C E x := fun hx => hx.2.2 h

theorem every_to_one (h : Every D P) (live : ∃ v, D v) : AtLeastOne D P := by
  obtain ⟨v,hv⟩ := live
  exact ⟨v,hv,h v hv⟩

theorem one_iff_pick :
    AtLeastOne (Scope D C E) P ↔ ∃ v, Pick D P v ∧ C v ∧ ¬ E v := by
  constructor
  · rintro ⟨v,⟨hd,hc,he⟩,hp⟩
    exact ⟨v,⟨hd,hp⟩,hc,he⟩
  · rintro ⟨v,⟨hd,hp⟩,hc,he⟩
    exact ⟨v,⟨hd,hc,he⟩,hp⟩

theorem one_is_weaker :
    AtLeastOne (fun _ : Bool => True) (fun v => v = true) ∧
    ¬ Every (fun _ : Bool => True) (fun v => v = true) :=
  ⟨⟨true,True.intro,rfl⟩,fun h => Bool.false_ne_true (h false True.intro)⟩

theorem pick_does_not_force_uniqueness :
    ∃ u v : Bool, Pick (fun _ => True) (fun _ => True) u ∧
      Pick (fun _ => True) (fun _ => True) v ∧ u ≠ v :=
  ⟨false,true,⟨True.intro,True.intro⟩,⟨True.intro,True.intro⟩,Bool.false_ne_true⟩

/- 2. Positive evidence of absence is required for blocker clearance.
   Failure to open one route does not disprove the conclusion. -/
inductive Evidence where
  | yes | no | unknown | conflict
  deriving DecidableEq

open Evidence

def OpenRoute (cause condition blocker : Evidence) : Prop :=
  cause = yes ∧ condition = yes ∧ blocker = no

def RefutedRoute (cause condition blocker : Evidence) : Prop :=
  cause = no ∨ condition = no ∨ blocker = yes

theorem route_gate {c k b : Evidence} (hc : c = yes) (hk : k = yes) :
    OpenRoute c k b ↔ b = no :=
  ⟨fun h => h.2.2, fun hb => ⟨hc,hk,hb⟩⟩

theorem open_not_refuted {c k b : Evidence} (h : OpenRoute c k b) :
    ¬ RefutedRoute c k b := by
  obtain ⟨rfl,rfl,rfl⟩ := h
  unfold RefutedRoute
  decide

theorem unknown_is_unsettled :
    ¬ OpenRoute yes yes unknown ∧ ¬ RefutedRoute yes yes unknown ∧
    OpenRoute yes yes no ∧ RefutedRoute yes yes yes := by
  unfold OpenRoute RefutedRoute
  decide

theorem conflict_never_clears (c k : Evidence) : ¬ OpenRoute c k conflict :=
  fun h => Evidence.noConfusion h.2.2

theorem alternative_survives {route₁ route₂ conclusion : Prop}
    (sufficient : route₁ ∨ route₂ → conclusion) (live : route₂) :
    ¬ route₁ → conclusion := fun _ => sufficient (Or.inr live)

theorem failed_route_does_not_refute :
    ¬ (∀ r s h : Prop, (r ∨ s → h) → ¬ r → ¬ h) := by
  intro all
  exact all False True True (fun _ => True.intro) (fun h => h) True.intro

/- 3. Exact cardinality entails the lower bound. -/
def Exact (k n : Nat) : Prop := n = k

def Minimum (k n : Nat) : Prop := k ≤ n

theorem exact_entails_minimum {k n : Nat} (h : Exact k n) : Minimum k n :=
  Nat.le_of_eq (Eq.symm h)

theorem minimum_can_exceed (k : Nat) :
    Minimum k (k+1) ∧ ¬ Exact k (k+1) :=
  ⟨Nat.le_succ k,Nat.succ_ne_self k⟩

/- 4. Transfer requires its own law. Eligibility and boundaries can be
   expressed in the predicate key. -/
def Transfers (key result : α → Prop) : Prop :=
  ∀ source target, key source → key target → result source → result target

theorem analogy (law : Transfers C P) (origin : P x) (common₁ : C x)
    (common₂ : C y) : P y := law x y common₁ common₂ origin

theorem shared_feature_insufficient :
    ¬ Transfers (fun _ : Bool => True) (fun v => v = true) :=
  fun law => Bool.false_ne_true (law true false True.intro True.intro rfl)

/- 5. Scoped supersession. The boundary is inclusive, dates are ordered
   natural numbers. Only the declared overlap is replaced. -/
def Replace (oldRule newRule : α → Nat → Prop) (overlap : α → Prop)
    (start : Nat) (v : α) (t : Nat) : Prop :=
  ((overlap v ∧ start ≤ t) ∧ newRule v t) ∨
  (¬ (overlap v ∧ start ≤ t) ∧ oldRule v t)

variable {oldRule newRule : α → Nat → Prop} {start t : Nat}

theorem preserve_unaffected (h : ¬ (D x ∧ start ≤ t)) :
    Replace oldRule newRule D start x t ↔ oldRule x t := by
  constructor
  · rintro (p | p)
    · exact (h p.1).elim
    · exact p.2
  · exact fun p => Or.inr ⟨h,p⟩

theorem preserve_earlier (h : t < start) :
    Replace oldRule newRule D start x t ↔ oldRule x t :=
  preserve_unaffected (fun p => Nat.not_le_of_lt h p.2)

theorem preserve_outside (h : ¬ D x) :
    Replace oldRule newRule D start x t ↔ oldRule x t :=
  preserve_unaffected (fun p => h p.1)

theorem replace_from_boundary (hx : D x) (ht : start ≤ t) :
    Replace oldRule newRule D start x t ↔ newRule x t := by
  constructor
  · rintro (p | p)
    · exact p.2
    · exact (p.1 ⟨hx,ht⟩).elim
  · exact fun p => Or.inl ⟨⟨hx,ht⟩,p⟩

/- 6. A stronger case inherits the result only under an upward law.
   Contraposition needs necessity. Mere sufficiency is not enough. -/
theorem stronger_case {rank : α → Nat}
    (law : ∀ u v, D u → D v → rank u ≤ rank v → P u → P v)
    (hx : D x) (hy : D y) (ge : rank x ≤ rank y) (original : P x) :
    P y := law x y hx hy ge original

theorem contrary_case (necessary : ∀ v, D v → P v → C v)
    (inside : D x) (absent : ¬ C x) : ¬ P x :=
  fun h => absent (necessary x inside h)

theorem sufficiency_is_not_necessity :
    ¬ (∀ c h : Prop, (c → h) → ¬ c → ¬ h) :=
  fun all => all False True (fun _ => True.intro) (fun h => h) True.intro

#print axioms restrict_every
#print axioms excluded
#print axioms every_to_one
#print axioms one_iff_pick
#print axioms one_is_weaker
#print axioms pick_does_not_force_uniqueness
#print axioms route_gate
#print axioms open_not_refuted
#print axioms unknown_is_unsettled
#print axioms conflict_never_clears
#print axioms alternative_survives
#print axioms failed_route_does_not_refute
#print axioms exact_entails_minimum
#print axioms minimum_can_exceed
#print axioms analogy
#print axioms shared_feature_insufficient
#print axioms preserve_unaffected
#print axioms preserve_earlier
#print axioms preserve_outside
#print axioms replace_from_boundary
#print axioms stronger_case
#print axioms contrary_case
#print axioms sufficiency_is_not_necessity

end Ifada.Usul
