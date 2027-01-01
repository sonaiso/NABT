import Nabt.LinguisticTruth
import Nabt.ComputedFDE

/-! Adapter over installed owners, not another meaning calculus. Source interpretation,
contextual readings and finite ledger completeness remain explicit premises. -/
namespace Nabt.LafzSemanticBridge
open SemanticInference
abbrev Frame := LinguisticTruth.Frame
abbrev Candidate := LinguisticTruth.Candidate
abbrev Known := List (Atom LinguisticTruth.Judgment)

def RivalsExcluded (f : Frame) (ps : List Candidate) (c : Candidate) (known : Known) : Prop :=
  ∀ other ∈ ps, other.intendedSense ≠ c.intendedSense →
    (LinguisticTruth.obligation f (.used f other.intendedSense)).atom.opposite ∈ known ∧
    (LinguisticTruth.obligation f (.used f other.intendedSense)).atom ∉ known
instance (f : Frame) (ps : List Candidate) (c : Candidate) (known : Known) :
    Decidable (RivalsExcluded f ps c known) := by unfold RivalsExcluded; infer_instance

def Ready (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known) : Prop :=
  LinguisticTruth.completeProposal f ds rs ps = true ∧ c ∈ ps ∧
    LinguisticTruth.assess f c known = .supported ∧ RivalsExcluded f ps c known
instance (f : Frame) (ds : List LinguisticTruth.Designation) (rs : List LinguisticTruth.Relation)
    (ps : List Candidate) (c : Candidate) (known : Known) : Decidable (Ready f ds rs ps c known) := by
  unfold Ready; infer_instance

inductive Ceiling where | conditionalSourceUse deriving DecidableEq, Repr
structure SenseClaim where
  frame : Frame
  sense : String
  ceiling : Ceiling
  deriving DecidableEq, Repr

def claim (f : Frame) (c : Candidate) : SenseClaim := ⟨f, c.intendedSense, .conditionalSourceUse⟩
def project (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known) : Option SenseClaim :=
  if Ready f ds rs ps c known then some (claim f c) else none

theorem project_exact (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known) :
    project f ds rs ps c known = some (claim f c) ↔ Ready f ds rs ps c known := by simp [project]

theorem ready_preserves_owner (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known)
    (h : Ready f ds rs ps c known) : LinguisticTruth.assess f c known = .supported := h.2.2.1

theorem ready_requires_local_usage (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known)
    (h : Ready f ds rs ps c known) :
    (LinguisticTruth.obligation f (.used f c.intendedSense)).atom ∈ known :=
  LinguisticTruth.used_sense_required f c known h.2.2.1

theorem closed_unique_supported_sense (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c other : Candidate) (known : Known)
    (h : Ready f ds rs ps c known) (member : other ∈ LinguisticTruth.enumerate f ds rs)
    (supported : LinguisticTruth.assess f other known = .supported) :
    other.intendedSense = c.intendedSense := by
  have closed := (LinguisticTruth.complete_proposal_exact f ds rs ps).mp h.1
  have mem : other ∈ ps := closed ▸ member
  by_cases same : other.intendedSense = c.intendedSense
  · exact same
  · exact False.elim (LinguisticTruth.opposite_blocks f other known
      (LinguisticTruth.obligation f (.used f other.intendedSense))
      (by simp [LinguisticTruth.requirements]) (h.2.2.2 other mem same).1 supported)

theorem unknown_rival_blocks (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c other : Candidate) (known : Known)
    (member : other ∈ ps) (different : other.intendedSense ≠ c.intendedSense)
    (missing : (LinguisticTruth.obligation f (.used f other.intendedSense)).atom.opposite ∉ known) :
    ¬ Ready f ds rs ps c known := by
  intro h; exact missing (h.2.2.2 other member different).1

theorem opposing_selected_blocks (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known)
    (opposed : (LinguisticTruth.obligation f (.used f c.intendedSense)).atom.opposite ∈ known) :
    ¬ Ready f ds rs ps c known := by
  intro h
  exact LinguisticTruth.opposite_blocks f c known
    (LinguisticTruth.obligation f (.used f c.intendedSense))
    (by simp [LinguisticTruth.requirements]) opposed h.2.2.1

theorem omitted_alternative_blocks (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c omitted : Candidate) (known : Known)
    (compatible : LinguisticTruth.Compatible f ds rs omitted) (missing : omitted ∉ ps) :
    ¬ Ready f ds rs ps c known := by
  intro h
  have no := LinguisticTruth.omitted_candidate_rejected f ds rs ps omitted compatible missing
  have contradiction : false = true := no ▸ h.1
  cases contradiction

theorem claim_preserves_bindings (f : Frame) (c : Candidate) :
    (claim f c).frame = f ∧ (claim f c).sense = c.intendedSense ∧
      (claim f c).ceiling = .conditionalSourceUse := ⟨rfl, rfl, rfl⟩

/-- A verified lexical reading is consumed, not recreated from its spelling. -/
theorem lexical_reading_bridge (rules : List LexicalDenotation.Necessity)
    (expected supplied : LexicalDenotation.Reading) (sense : LexicalDenotation.Sense)
    (kind : LexicalDenotation.Indication) (target : List String) (frame : Frame)
    (singleton : expected.senses = [some sense]) (bound : frame.occurrence = expected.occurrence)
    (verified : LexicalDenotation.verify rules expected supplied kind target = true) :
    supplied = expected ∧ frame.occurrence = supplied.occurrence ∧
      LexicalDenotation.check rules sense kind target = true := by
  obtain ⟨same, accepted⟩ := LexicalDenotation.verify_preserves_every_binding rules expected supplied kind target verified
  refine ⟨same, ?_, ?_⟩
  · rw [same]; exact bound
  · exact LexicalDenotation.across_each rules expected.senses kind target accepted sense (by simp [singleton])

theorem ready_does_not_establish_world (f : Frame) (ds : List LinguisticTruth.Designation)
    (rs : List LinguisticTruth.Relation) (ps : List Candidate) (c : Candidate) (known : Known)
    (h : Ready f ds rs ps c known) (concept context : String) (env : Nat → String) :
    ¬ (LexicalDenotation.componentFormula context concept).meaning (fun _ _ => False) env :=
  LinguisticTruth.usage_does_not_assert_world f c known h.2.2.1 concept context env

theorem restored_support_not_usable (ledger : ComputedFDE.Ledger) (id : Nat)
    (ref : ComputedFDE.EvidenceRef) (same : ref.id = id) :
    ¬ ComputedFDE.ValidRef (ComputedFDE.restore ledger id) ref :=
  ComputedFDE.restored_ref_pending ledger id ref same

end Nabt.LafzSemanticBridge
