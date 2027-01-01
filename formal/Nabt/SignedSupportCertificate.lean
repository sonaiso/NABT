import Nabt.SignedSupport

namespace Nabt.SignedSupportCertificate
open Nabt.SemanticInference Nabt.LinguisticTruth Nabt.ComputedFDE Nabt.SignedSupport

/-- Exactly the original guard list plus explicit negative rival usage. -/
def requirementsFor (f : Frame) (ps : List Candidate) (c : Candidate) : List Signed :=
  (((requirements f c).map (·.atom)) ++
   ((ps.filter (fun other => other.intendedSense != c.intendedSense)).map
    (fun other => (obligation f (.used f other.intendedSense)).atom.opposite))).eraseDups

def pool (f : Frame) (ps : List Candidate) (known : List Signed) : List Signed :=
  let all := known ++ ps.flatMap (requirementsFor f ps)
  (all ++ all.map Atom.opposite).eraseDups

def blocked (required known : List Signed) : List Signed :=
  required.filter (fun a => decide (a.opposite ∈ known))

def addOnly (table required known : List Signed) : Option Support :=
  if (blocked required known).isEmpty && decide (Coherent required)
  then some (missing table required known) else none

structure Row where
  candidate : Candidate
  required : List Signed
  requiredSupport : Support
  missingSupport : Support
  blockedSupport : Support
  addOnlySupport : Option Support
  ready : Bool

structure Certificate where
  table : List Signed
  knownSupport : Support
  rows : List Row

def RowContract (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known table : List Signed) (r : Row) : Prop :=
  r.required = requirementsFor f ps r.candidate ∧
  Covers table r.required ∧ Covers table known ∧
  r.requiredSupport = encode table r.required ∧
  r.missingSupport = missing table r.required known ∧
  r.blockedSupport = encode table (blocked r.required known) ∧
  r.addOnlySupport = addOnly table r.required known ∧
  r.ready = decide (Nabt.LafzSemanticBridge.Ready f ds rs ps r.candidate known)
instance (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known table : List Signed) (r : Row) :
    Decidable (RowContract f ds rs ps known table r) := by unfold RowContract; infer_instance

def Contract (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate) : Prop :=
  completeProposal f ds rs ps = true ∧ ds.length + rs.length ≤ budget ∧
  c.table = pool f ps known ∧ c.knownSupport = encode c.table known ∧
  c.rows.map Row.candidate = ps ∧
  ∀ row ∈ c.rows, RowContract f ds rs ps known c.table row
instance (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate) :
    Decidable (Contract f ds rs ps known budget c) := by unfold Contract; infer_instance

def check (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate) : Bool :=
  decide (Contract f ds rs ps known budget c)

theorem accepted_exact (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate) :
    check f ds rs ps known budget c = true ↔ Contract f ds rs ps known budget c := by
  simp [check]

theorem accepted_preserves_alternative_order_and_duplicates (f : Frame) (ds : List Designation)
    (rs : List Relation) (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate)
    (accepted : check f ds rs ps known budget c = true) : c.rows.map Row.candidate = ps :=
  ((accepted_exact f ds rs ps known budget c).mp accepted).2.2.2.2.1

theorem row_gap_completion_exact (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known table : List Signed) (r : Row)
    (valid : RowContract f ds rs ps known table r) (added : Support) :
    AvailableSupport (extend (available table known) added) r.requiredSupport ↔
      Nabt.ComputedFDE.Subset r.missingSupport added := by
  rw [valid.2.2.2.1, valid.2.2.2.2.1]
  exact missing_completion_exact table r.required known added

theorem row_gap_means_missing_original_atom (f : Frame) (ds : List Designation)
    (rs : List Relation) (ps : List Candidate) (known table : List Signed) (r : Row)
    (valid : RowContract f ds rs ps known table r) (a : Signed) (member : a ∈ table) :
    code table a ∈ r.missingSupport ↔ a ∈ r.required ∧ a ∉ known := by
  rw [valid.2.2.2.2.1]
  exact missing_membership_exact table r.required known a member valid.2.1 valid.2.2.1

theorem row_conflict_blocks_add_only (f : Frame) (ds : List Designation)
    (rs : List Relation) (ps : List Candidate) (known table : List Signed) (r : Row)
    (valid : RowContract f ds rs ps known table r) (a : Signed)
    (required : a ∈ r.required) (opposed : a.opposite ∈ known) : r.addOnlySupport = none := by
  rw [valid.2.2.2.2.2.2.1]
  have member : a ∈ blocked r.required known := by simp [blocked,required,opposed]
  have nonempty : (blocked r.required known).isEmpty = false := by
    cases h : blocked r.required known with
    | nil => simp [h] at member
    | cons a tail => rfl
  simp [addOnly,nonempty]

theorem accepted_row_completion_exact (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate)
    (accepted : check f ds rs ps known budget c = true) (r : Row) (member : r ∈ c.rows)
    (added : Support) :
    AvailableSupport (extend (available c.table known) added) r.requiredSupport ↔
      Nabt.ComputedFDE.Subset r.missingSupport added := by
  have valid := ((accepted_exact f ds rs ps known budget c).mp accepted).2.2.2.2.2 r member
  exact row_gap_completion_exact f ds rs ps known c.table r valid added


end Nabt.SignedSupportCertificate
