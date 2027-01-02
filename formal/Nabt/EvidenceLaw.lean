import Std

/-!
Research specification of the evidence law, for one occurrence, one target,
one layer and one pinned revision of the owner's ledger. A Nat indexes a typed
witness (including its revision) or a signed requirement in fixed, separate
dictionaries. Admission, independent provenance checks, factual closure,
scope matching and verification of the upstream gates are external premises.
A proposition below is NOT a writer or a mechanism to manufacture a receipt.
No completeness of Arabic, neural model or implementation is assumed here.
-/
namespace Nabt.EvidenceLaw

abbrev Plan := List Nat
structure Witness where
  origin : Nat
  sourceHash : Nat
  external : Bool
  notDerived : Bool
  scopeOK : Bool
  hashOK : Bool
  modelGenerated : Bool
  approved : Bool
  covers : List Nat
  blockers : List Nat
  cost : Nat
  depth : Nat
  ceil : Nat

structure Case where
  proposer : Nat
  recordHash : Nat
  pool : List Nat
  witness : Nat → Witness
  live : Nat → Bool
  required : List Nat
  rivals : List Nat
  /-- Scoped comparison support for each rival, already checked for direction. -/
  favours : Nat → Nat → Bool
  /-- A material objection in the whole ledger. -/
  opposition : Bool
  reverse : Bool
  /-- Attested comparative evidence and direct positive support, beyond cost. -/
  positive : Bool
  /-- Proofs of exhaustiveness, entailment, and prior layers are separate. -/
  covered : Bool
  entails : Bool
  upstream : Bool
  verifierAccepted : Bool
  refinementNoWeaker : Bool
  regressionOK : Bool
  externalAuthorization : Bool

def Valid (q : Case) (i : Nat) : Prop :=
  let w := q.witness i
  i ∈ q.pool ∧ q.live i = true ∧ w.approved = true ∧ w.external = true ∧
    w.notDerived = true ∧ w.scopeOK = true ∧ w.hashOK = true ∧
    w.origin ≠ q.proposer ∧ w.sourceHash ≠ q.recordHash ∧
    w.modelGenerated = false ∧ w.ceil ≤ 3

/-- A complete evidentiary plan includes the supports of already-known
premises. An empty residual alone must not acquire certainty. -/
structure Complete (q : Case) (p : Plan) : Prop where
  nonempty : p ≠ []
  distinct : p.Nodup
  valid : ∀ i ∈ p, Valid q i
  relevant : ∀ i ∈ p, ∃ a ∈ q.required, a ∈ (q.witness i).covers
  cover : ∀ a ∈ q.required, ∃ i ∈ p, a ∈ (q.witness i).covers
  clean : ∀ i ∈ p, (q.witness i).blockers = []

def cost (q : Case) (p : Plan) := (p.map fun i => (q.witness i).cost).sum
def depth (q : Case) (p : Plan) := (p.map fun i => (q.witness i).depth).sum
def NoDearer (q : Case) (p z : Plan) : Prop :=
  p.length < z.length ∨
    p.length = z.length ∧ (cost q p < cost q z ∨
      cost q p = cost q z ∧ depth q p ≤ depth q z)
def Optimal (q : Case) (p : Plan) : Prop :=
  Complete q p ∧ ∀ z, Complete q z → NoDearer q p z
def Same (p z : Plan) : Prop := p ⊆ z ∧ z ⊆ p
def Selected (q : Case) (p : Plan) : Prop :=
  Optimal q p ∧ ∀ z, Optimal q z → Same p z
def Tie (q : Case) : Prop :=
  ∃ p z, Optimal q p ∧ Optimal q z ∧ ¬ Same p z
def NoWeaker (q : Case) (p : Plan) : Prop :=
  Complete q p ∧ ∀ z, z ⊆ p → Complete q z → p ⊆ z

/-- Lexicographic optimality implies irredundancy by set inclusion.
This local fact does not certify the distinct refinement/regression gates. -/
theorem optimum_noWeaker {q : Case} {p : Plan} (h : Optimal q p) :
    NoWeaker q p := by
  refine ⟨h.1, ?_⟩
  intro z sub hz i hi
  by_cases member : i ∈ z
  · exact member
  · have nd : (i :: z).Nodup := List.nodup_cons.mpr ⟨member,hz.distinct⟩
    have contained : (i :: z) ⊆ p := by
      intro j hj
      rcases List.mem_cons.mp hj with rfl | hj
      · exact hi
      · exact sub hj
    have bound := nd.length_le_of_subset contained
    simp only [List.length_cons] at bound
    have lower : p.length ≤ z.length := (h.2 z hz).elim Nat.le_of_lt (fun e => Nat.le_of_eq e.1)
    omega

theorem tied_not_selected {q : Case} (h : Tie q) (u : Plan) : ¬ Selected q u := by
  obtain ⟨p,z,hp,hz,ne⟩ := h
  intro s
  have a := s.2 p hp
  have b := s.2 z hz
  exact ne ⟨a.2.trans b.1,b.2.trans a.1⟩

theorem optimal_equal_cost {q : Case} {p z : Plan} (a : Optimal q p) (b : Optimal q z) :
    p.length = z.length ∧ cost q p = cost q z ∧ depth q p = depth q z := by
  have f := a.2 z b.1
  have g := b.2 p a.1
  unfold NoDearer at f g
  omega

theorem no_self_support {q : Case} {p : Plan} (c : Complete q p) {i : Nat} (hi : i ∈ p) :
    (q.witness i).origin ≠ q.proposer ∧ (q.witness i).sourceHash ≠ q.recordHash ∧
    (q.witness i).notDerived = true ∧ (q.witness i).modelGenerated = false := by
  obtain ⟨_,_,_,_,nd,_,_,op,src,m,_⟩ := c.valid i hi
  exact ⟨op,src,nd,m⟩

theorem unapproved_cannot_complete {q : Case} {p : Plan} {i : Nat}
    (hi : i ∈ p) (no : (q.witness i).approved = false) : ¬ Complete q p := by
  intro c
  exact Bool.false_ne_true (no.symm.trans (c.valid i hi).2.2.1)

def withdraw (q : Case) (i : Nat) : Case :=
  {q with live := fun j => if j = i then false else q.live j}

theorem withdrawal_invalidates_plan {q : Case} {p : Plan} {i : Nat}
    (hi : i ∈ p) : ¬ Complete (withdraw q i) p := by
  intro c
  have h := (c.valid i hi).2.1
  simp [withdraw] at h

theorem blocker_stops {q : Case} {p : Plan} {i : Nat}
    (hi : i ∈ p) (b : (q.witness i).blockers ≠ []) : ¬ Complete q p :=
  fun c => b (c.clean i hi)

/-- Explicit nonemptiness prevents the minimum of no evidence from
serving as a high-rank proof. -/
def ceiling (q : Case) (p : Plan) (h : p ≠ []) : Nat :=
  (p.map fun i => (q.witness i).ceil).min (by simpa using h)
theorem ceiling_iff {q : Case} {p : Plan} (h : p ≠ []) (k : Nat) :
    k ≤ ceiling q p h ↔ ∀ i ∈ p, k ≤ (q.witness i).ceil := by
  unfold ceiling
  rw [List.le_min_iff]
  constructor
  · exact fun all i hi => all _ (List.mem_map.mpr ⟨i,hi,rfl⟩)
  · rintro all _ hx
    obtain ⟨i,hi,rfl⟩ := List.mem_map.mp hx
    exact all i hi

theorem extra_witness_no_boost {q : Case} {p z : Plan} (hp : p ≠ []) (hz : z ≠ [])
    (sub : p ⊆ z) : ceiling q z hz ≤ ceiling q p hp := by
  rw [ceiling_iff]
  exact fun i hi => (ceiling_iff hz _).mp (Nat.le_refl (ceiling q z hz)) i (sub hi)

/-- Necessary external gates for adoption. Actual certainty additionally
requires the closed inventory, entailment and ceiling below. -/
structure CanAdopt (q : Case) (p : Plan) : Prop where
  chosen : Selected q p
  noObjection : q.opposition = false
  verified : q.verifierAccepted = true
  refinement : q.refinementNoWeaker = true
  regression : q.regressionOK = true
  permission : q.externalAuthorization = true
  upstreamClosed : q.upstream = true

structure Certain (q : Case) (p : Plan) : Prop where
  gate : CanAdopt q p
  inventory : q.covered = true
  proof : q.entails = true
  floor : ∀ i ∈ p, 3 ≤ (q.witness i).ceil

/-- Preferred is conditional on a valid subclaim with independent
comparisons. It cannot grant an upper layer or authorize a write. -/
structure Preferred (q : Case) (p : Plan) : Prop where
  chosen : Selected q p
  notCertain : ¬ Certain q p
  direct : q.positive = true
  noObjection : q.opposition = false
  upstreamClosed : q.upstream = true
  noReverse : q.reverse = false
  realRivals : q.rivals ≠ []
  beats : ∀ r ∈ q.rivals, ∃ i ∈ p, q.favours i r = true
  floor : ∀ i ∈ p, 2 ≤ (q.witness i).ceil

theorem no_adoption_without_authorization {q : Case} (no : q.externalAuthorization = false)
    (p : Plan) : ¬ CanAdopt q p := fun h => Bool.false_ne_true (no.symm.trans h.permission)

theorem tied_no_adoption {q : Case} (h : Tie q) (p : Plan) :
    ¬ CanAdopt q p := fun gate => tied_not_selected h p gate.chosen

theorem tied_no_preference {q : Case} (h : Tie q) (p : Plan) :
    ¬ Preferred q p := fun pref => tied_not_selected h p pref.chosen

theorem certain_requires_noWeaker {q : Case} {p : Plan} (h : Certain q p) :
    NoWeaker q p ∧ q.refinementNoWeaker = true :=
  ⟨optimum_noWeaker h.gate.chosen.1, h.gate.refinement⟩

theorem certain_ceiling {q : Case} {p : Plan} (h : Certain q p) :
    ceiling q p h.gate.chosen.1.1.nonempty = 3 := by
  have c := h.gate.chosen.1.1
  have lo := (ceiling_iff c.nonempty 3).mpr h.floor
  have hi := (ceiling_iff c.nonempty _).mp (Nat.le_refl (ceiling q p c.nonempty))
  have bounded : ∃ i ∈ p, (q.witness i).ceil ≤ 3 := by
    have hp := c.nonempty
    cases p with
    | nil => contradiction
    | cons i t =>
      have mem : i ∈ i :: t := by simp
      obtain ⟨_,_,_,_,_,_,_,_,_,_,b⟩ := c.valid i mem
      exact ⟨i,mem,b⟩
  obtain ⟨i,mem,b⟩ := bounded
  exact Nat.le_antisymm (Nat.le_trans (hi i mem) b) lo

theorem preferred_ceiling {q : Case} {p : Plan} (h : Preferred q p) :
    2 ≤ ceiling q p h.chosen.1.1.nonempty :=
  (ceiling_iff h.chosen.1.1.nonempty 2).mpr h.floor

theorem opposition_suspends {q : Case} (h : q.opposition = true) (p : Plan) :
    ¬ Certain q p ∧ ¬ Preferred q p :=
  ⟨fun x => Bool.false_ne_true (x.gate.noObjection.symm.trans h),
   fun x => Bool.false_ne_true (x.noObjection.symm.trans h)⟩

/-- Statistical proposals carry a scheduling value only. Suspension and
conflict are dispositions, never extra grades or automatic refutations. -/
def proposal (q : Case) (p : Plan) (score : Nat) :=
  (score, Certain q p, Preferred q p, CanAdopt q p)
theorem score_inert (q : Case) (p : Plan) (s t : Nat) :
    (proposal q p s).2 = (proposal q p t).2 := rfl

/-! Executable interface for the finite synthetic preferences.
This projection is a test and training label, not an admission credential.
Each field is a computed guard in production, never a user-supplied approval.
Projection from a full ledger, including completeness of the rival universe
and the authenticity of the external authorization, is a separate obligation.
The closed guard includes resolution of material objections. The reverse flag
only disqualifies a comparative preference; unresolved conflict uses opposition.
-/

inductive Action where
  | certain | preferred | search | defer | conflict
  deriving DecidableEq, Repr

structure Snapshot where
  independent : Bool
  live : Bool
  matchesScope : Bool
  opposition : Bool
  cover : Bool
  tie : Bool
  floor : Nat
  previous : Bool
  contrast : Bool
  reverse : Bool
  closed : Bool
  checked : Bool
  noWeaker : Bool
  regression : Bool
  externalAuth : Bool
  deriving DecidableEq, Repr

/-- All safety conditions for even considering an evidence-based grade.
The upper bound is a fail-closed check for malformed ranks. -/
def Eligible (s : Snapshot) : Prop :=
  s.opposition = false ∧ s.independent = true ∧ s.live = true ∧ s.matchesScope = true ∧
    2 ≤ s.floor ∧ s.floor ≤ 3 ∧ s.tie = false ∧ s.cover = true ∧ s.previous = true

def Permit (s : Snapshot) : Prop :=
  s.floor = 3 ∧ s.closed = true ∧ s.checked = true ∧ s.noWeaker = true ∧
    s.regression = true ∧ s.externalAuth = true

def classify (s : Snapshot) : Action :=
  if s.opposition then .conflict
  else if !s.independent || !s.live || !s.matchesScope || s.floor < 2 || s.floor > 3 then .search
  else if s.tie || !s.cover || !s.previous then .defer
  else if s.floor == 3 && s.closed && s.checked && s.noWeaker && s.regression && s.externalAuth
    then .certain
  else if s.contrast && !s.reverse then .preferred
  else .defer

theorem certain_iff (s : Snapshot) :
    classify s = .certain ↔ Eligible s ∧ Permit s := by
  unfold classify Eligible Permit
  simp only [Bool.and_eq_true, Bool.or_eq_true, Bool.not_eq_true', decide_eq_true_eq,
    beq_iff_eq]
  grind

theorem preferred_iff (s : Snapshot) :
    classify s = .preferred ↔
      Eligible s ∧ ¬ Permit s ∧ s.contrast = true ∧ s.reverse = false := by
  unfold classify Eligible Permit
  simp only [Bool.and_eq_true, Bool.or_eq_true, Bool.not_eq_true', decide_eq_true_eq,
    beq_iff_eq]
  grind

theorem certain_requires_authorization (s : Snapshot) (h : classify s = .certain) :
    s.externalAuth = true ∧ s.noWeaker = true ∧ s.checked = true ∧ s.regression = true := by
  obtain ⟨_,_,_,c,n,r,a⟩ := (certain_iff s).mp h
  exact ⟨a,n,c,r⟩

theorem licensed_grade_requires_eligibility (s : Snapshot)
    (h : classify s = .certain ∨ classify s = .preferred) : Eligible s :=
  h.elim (fun c => ((certain_iff s).mp c).1) (fun p => ((preferred_iff s).mp p).1)

theorem no_grade_if_tied (s : Snapshot) (tie : s.tie = true) :
    classify s ≠ .certain ∧ classify s ≠ .preferred := by
  apply not_or.mp
  intro g
  have e := licensed_grade_requires_eligibility s g
  unfold Eligible at e
  grind

theorem no_grade_after_withdrawal (s : Snapshot) :
    classify {s with live := false} ≠ .certain ∧
    classify {s with live := false} ≠ .preferred := by
  apply not_or.mp
  intro g
  have e := licensed_grade_requires_eligibility _ g
  simp [Eligible] at e

/-- This device can emit proposed actions only. There is no grant in the
model output, even for the synthetic CERTAIN target. -/
def schedule (s : Snapshot) (score : Nat) : Nat × Action := (score, classify s)
theorem schedule_preserves_grade (s : Snapshot) (x y : Nat) :
    (schedule s x).2 = (schedule s y).2 := rfl

end Nabt.EvidenceLaw

/-! Optional refinement at a *selected* complete plan. Selection is a premise,
not a field the caller is allowed to supply. Valid, approved witnesses, full
coverage and freedom from local blockers follow from the selection proof. -/
namespace Nabt.EvidenceLaw
def comparative (q : Case) (p : Plan) :=
  q.positive && !q.rivals.isEmpty &&
    q.rivals.all (fun r => p.any (fun i => q.favours i r))
def project (q : Case) (p : Plan) (s : Selected q p) : Snapshot :=
  { independent := true
    live := true
    matchesScope := true
    opposition := q.opposition
    cover := true
    tie := false
    floor := ceiling q p s.1.1.nonempty
    previous := q.upstream
    contrast := comparative q p
    reverse := q.reverse
    closed := q.covered && q.entails
    checked := q.verifierAccepted
    noWeaker := q.refinementNoWeaker
    regression := q.regressionOK
    externalAuth := q.externalAuthorization }

theorem comparative_iff (q : Case) (p : Plan) :
    comparative q p = true ↔ q.positive = true ∧ q.rivals ≠ [] ∧
      ∀ r ∈ q.rivals, ∃ i ∈ p, q.favours i r = true := by
  simp [comparative, List.all_eq_true, List.any_eq_true, and_assoc]

theorem selected_ceiling_bound {q : Case} {p : Plan} (s : Selected q p) :
    ceiling q p s.1.1.nonempty ≤ 3 := by
  have c := s.1.1
  have hi := (ceiling_iff c.nonempty _).mp (Nat.le_refl (ceiling q p c.nonempty))
  have existsId : ∃ i, i ∈ p := by
    have nonempty := c.nonempty
    cases p with
    | nil => contradiction
    | cons i t => exact ⟨i,by simp⟩
  obtain ⟨i,mem⟩ := existsId
  obtain ⟨_,_,_,_,_,_,_,_,_,_,b⟩ := c.valid i mem
  exact Nat.le_trans (hi i mem) b

theorem projected_certain_iff {q : Case} {p : Plan} (s : Selected q p) :
    classify (project q p s) = .certain ↔ Certain q p := by
  rw [certain_iff]
  simp only [project, Eligible, Permit, Bool.and_eq_true, true_and]
  constructor
  · rintro ⟨⟨n,_,_,u⟩,e,⟨d,a⟩,v,w,r,g⟩
    exact ⟨⟨s,n,v,w,r,g,u⟩,d,a,(ceiling_iff s.1.1.nonempty _).mp (Nat.le_of_eq e.symm)⟩
  · intro h
    have e := certain_ceiling h
    have c := h.gate
    exact ⟨⟨c.noObjection, by omega, by omega, c.upstreamClosed⟩,
      e, ⟨h.inventory,h.proof⟩,c.verified,c.refinement,c.regression,c.permission⟩

theorem projected_preferred_iff {q : Case} {p : Plan} (s : Selected q p) :
    classify (project q p s) = .preferred ↔ Preferred q p := by
  rw [preferred_iff]
  have exactProof := (certain_iff (project q p s)).symm.trans (projected_certain_iff s)
  constructor
  · rintro ⟨e,n,cmp,r⟩
    have neg : ¬ Certain q p := fun h => n (exactProof.mpr h).2
    obtain ⟨d,rs,beats⟩ := (comparative_iff q p).mp cmp
    simp only [Eligible, project, true_and] at e
    exact ⟨s,neg,d,e.1,e.2.2.2,r,rs,beats,(ceiling_iff s.1.1.nonempty _).mp e.2.1⟩
  · intro h
    have e : Eligible (project q p s) := by
      simp only [Eligible, project, true_and]
      exact ⟨h.noObjection,preferred_ceiling h,selected_ceiling_bound s,h.upstreamClosed⟩
    exact ⟨e, fun a => h.notCertain (exactProof.mp ⟨e,a⟩),
      (comparative_iff q p).mpr ⟨h.direct,h.realRivals,h.beats⟩, h.noReverse⟩

end Nabt.EvidenceLaw
