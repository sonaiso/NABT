/-!
Proof-carrying laws for the finite licensed-transition kernel.
This module proves the stated algebraic invariants for these Lean structures;
it does not prove refinement of the Python implementation or Arabic coverage.
-/

namespace SLGE.TransitionAlgebra

structure State where
  identities : List Nat
  relationIds : List Nat
  residualIds : List Nat
  scopeRank : Nat
  deriving Repr, DecidableEq

structure Step where
  before : State
  after : State
  deletedIdentities : List Nat
  closedResiduals : List Nat
  trace : List Nat
  deriving Repr

def Licensed (s : State) (t : Step) : Prop :=
  t.before = s ∧
  (∀ id, id ∈ s.identities → id ∈ t.after.identities ∨ id ∈ t.deletedIdentities) ∧
  (∀ r, r ∈ s.residualIds → r ∈ t.after.residualIds ∨ r ∈ t.closedResiduals) ∧
  t.after.scopeRank ≤ s.scopeRank

theorem licensed_input_is_bound (s : State) (t : Step) (h : Licensed s t) :
    t.before = s := h.1

theorem licensed_identity_conservation (s : State) (t : Step) (h : Licensed s t)
    (id : Nat) (hin : id ∈ s.identities) :
    id ∈ t.after.identities ∨ id ∈ t.deletedIdentities := h.2.1 id hin

theorem licensed_residual_conservation (s : State) (t : Step) (h : Licensed s t)
    (residual : Nat) (hin : residual ∈ s.residualIds) :
    residual ∈ t.after.residualIds ∨ residual ∈ t.closedResiduals := h.2.2.1 residual hin

theorem licensed_scope_is_monotone (s : State) (t : Step) (h : Licensed s t) :
    t.after.scopeRank ≤ s.scopeRank := h.2.2.2

structure RelationClaim where
  subject : Nat
  predicate : Nat
  object : Nat
  ruleId : Nat
  witnessIds : List Nat
  scopeRank : Nat
  deriving Repr

def RelationLicensed (s : State) (activeRules liveWitnesses : List Nat)
    (r : RelationClaim) : Prop :=
  r.subject ∈ s.identities ∧
  r.object ∈ s.identities ∧
  r.ruleId ∈ activeRules ∧
  r.witnessIds ≠ [] ∧
  (∀ w, w ∈ r.witnessIds → w ∈ liveWitnesses) ∧
  r.scopeRank ≤ s.scopeRank

theorem licensed_relation_has_rule_and_live_witnesses
    (s : State) (rules witnesses : List Nat) (r : RelationClaim)
    (h : RelationLicensed s rules witnesses r) :
    r.ruleId ∈ rules ∧ r.witnessIds ≠ [] ∧ (∀ w, w ∈ r.witnessIds → w ∈ witnesses) :=
  ⟨h.2.2.1, h.2.2.2.1, h.2.2.2.2.1⟩

structure Path where
  start : Nat
  stop : Nat
  steps : List Nat
  deriving Repr, DecidableEq

def compose (a b : Path) (_connected : a.stop = b.start) : Path :=
  ⟨a.start, b.stop, a.steps ++ b.steps⟩

def identityPath (state : Nat) : Path := ⟨state, state, []⟩

theorem path_composition_associative (a b c : Path)
    (ab : a.stop = b.start) (bc : b.stop = c.start) :
    (compose (compose a b ab) c bc).steps =
      (compose a (compose b c bc) ab).steps := by
  simp [compose, List.append_assoc]

theorem identity_path_left (a : Path) :
    (compose (identityPath a.start) a rfl).steps = a.steps := by
  simp [compose, identityPath]

theorem identity_path_right (a : Path) :
    (compose a (identityPath a.stop) rfl).steps = a.steps := by
  simp [compose, identityPath]

end SLGE.TransitionAlgebra
