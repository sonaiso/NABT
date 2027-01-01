import Nabt.ComputedFDE

/-!
WRITTEN, NOT COMPILED IN THIS ATTEMPT.
The supplied predicate and finite occurrence ledger define the scope. They are
not inferred from OCR, nor certified exhaustive for semantic witnesses here.
FDE and evidence revisions are imported from NABT's existing owner. No new
runtime authority, NTP registration, external-truth axiom or lexical parser.
-/
namespace Nabt.D30WitnessLedgerDraft
open Nabt.ComputedFDE

inductive TextLayer where
  | body | commentary | preface | index | cover | unresolved
  deriving DecidableEq, Repr

structure Occurrence where
  sourceSha256 : String
  editionRecord : String
  file : String
  sourceRevision : Nat
  scope : Nat
  startByte : Nat
  endByte : Nat
  family : Nat
  patternKey : String
  layer : TextLayer
  deriving DecidableEq, Repr

def SpanWithin (o : Occurrence) (sourceBytes : Nat) : Prop :=
  o.startByte < o.endByte ∧ o.endByte ≤ sourceBytes

/- Partition the occurrence ledger, not a silently deduplicated list of texts.
   Complementary rows remain present even when they are deferred/excluded. -/
def partitionRows (select : Occurrence → Bool) (rows : List Occurrence) :=
  (rows.filter select, rows.filter (fun o => !(select o)))

theorem partition_membership (select : Occurrence → Bool)
    (rows : List Occurrence) (o : Occurrence) :
    o ∈ (partitionRows select rows).1 ∨ o ∈ (partitionRows select rows).2 ↔ o ∈ rows := by
  cases h : select o <;> simp [partitionRows, h]

theorem partition_disjoint (select : Occurrence → Bool)
    (rows : List Occurrence) (o : Occurrence) :
    ¬ (o ∈ (partitionRows select rows).1 ∧ o ∈ (partitionRows select rows).2) := by
  cases h : select o <;> simp [partitionRows, h]

theorem partition_length (select : Occurrence → Bool) (rows : List Occurrence) :
    (partitionRows select rows).1.length + (partitionRows select rows).2.length = rows.length := by
  induction rows with
  | nil => simp [partitionRows]
  | cons o rest ih =>
    cases h : select o <;> simp [partitionRows, h] at * <;> omega

def multiplicity (target : Occurrence) : List Occurrence → Nat
  | [] => 0
  | o :: rest => (if o = target then 1 else 0) + multiplicity target rest

theorem partition_preserves_multiplicity (select : Occurrence → Bool)
    (rows : List Occurrence) (target : Occurrence) :
    multiplicity target (partitionRows select rows).1 +
      multiplicity target (partitionRows select rows).2 = multiplicity target rows := by
  induction rows with
  | nil => simp [partitionRows, multiplicity]
  | cons o rest ih =>
    cases h : select o <;>
      simp [partitionRows, multiplicity, h] at * <;> omega

def group (rows : List Occurrence) (key : String) : List Occurrence :=
  rows.filter (fun o => decide (o.patternKey = key))

theorem group_membership (rows : List Occurrence) (key : String) (o : Occurrence) :
    o ∈ group rows key ↔ o ∈ rows ∧ o.patternKey = key := by
  simp [group]

theorem group_preserves_repetition (rows : List Occurrence) (key : String)
    (target : Occurrence) (same : target.patternKey = key) :
    multiplicity target (group rows key) = multiplicity target rows := by
  induction rows with
  | nil => simp [group, multiplicity]
  | cons o rest ih =>
    simp only [group] at ih
    by_cases ho : o.patternKey = key
    · simp [group, multiplicity, ho, ih]
    · have different : o ≠ target := by
        intro equality
        subst o
        exact ho same
      simp [group, multiplicity, ho, different, ih]

theorem different_keys_are_disjoint (rows : List Occurrence) (first second : String)
    (different : first ≠ second) (o : Occurrence) :
    ¬ (o ∈ group rows first ∧ o ∈ group rows second) := by
  rintro ⟨hfirst, hsecond⟩
  exact different (((group_membership rows first o).mp hfirst).2.symm.trans
    ((group_membership rows second o).mp hsecond).2)

def grouped (rows : List Occurrence) (keys : List String) :=
  keys.flatMap (group rows)

theorem complete_keys_lose_no_occurrence (rows : List Occurrence) (keys : List String)
    (complete : ∀ o ∈ rows, o.patternKey ∈ keys) (o : Occurrence) :
    o ∈ grouped rows keys ↔ o ∈ rows := by
  constructor
  · intro present
    obtain ⟨key, _, ingroup⟩ := List.mem_flatMap.mp present
    exact ((group_membership rows key o).mp ingroup).1
  · intro present
    apply List.mem_flatMap.mpr
    exact ⟨o.patternKey, complete o present,
      (group_membership rows o.patternKey o).mpr ⟨present, rfl⟩⟩

theorem two_positions_remain_two_group_members (rows : List Occurrence)
    (key : String) (a b : Occurrence) (ha : a ∈ rows) (hb : b ∈ rows)
    (ka : a.patternKey = key) (kb : b.patternKey = key)
    (positionsDiffer : a.startByte ≠ b.startByte) :
    a ∈ group rows key ∧ b ∈ group rows key ∧ a ≠ b := by
  refine ⟨(group_membership rows key a).mpr ⟨ha, ka⟩,
    (group_membership rows key b).mpr ⟨hb, kb⟩, ?_⟩
  intro equal
  exact positionsDiffer (congrArg Occurrence.startByte equal)

/- P is a frozen, explicitly specified extraction predicate. Its equality to
   'all actual witnesses in the books' is a separate, unsupplied obligation. -/
def ClosedFor (P : Occurrence → Prop) (rows : List Occurrence) : Prop :=
  rows.Nodup ∧ ∀ o, P o ↔ o ∈ rows

inductive ReviewDecision where
  | pending | referenceAccepted | referenceRejected | defer | excluded
  deriving DecidableEq, Repr

def AllRecorded (rows : List Occurrence) (review : Occurrence → ReviewDecision) : Prop :=
  ∀ o ∈ rows, review o ≠ .pending

theorem recorded_census_covers_its_predicate (P : Occurrence → Prop)
    (rows : List Occurrence) (review : Occurrence → ReviewDecision)
    (closed : ClosedFor P rows) (recorded : AllRecorded rows review)
    (o : Occurrence) (hit : P o) : review o ≠ .pending := by
  exact recorded o ((closed.2 o).mp hit)

theorem missing_occurrence_prevents_closed_census (P : Occurrence → Prop)
    (rows : List Occurrence) (o : Occurrence) (hit : P o) (missing : o ∉ rows) :
    ¬ ClosedFor P rows := by
  intro closed
  exact missing ((closed.2 o).mp hit)

theorem widening_predicate_needs_a_new_census (Q : Occurrence → Prop)
    (rows : List Occurrence) (extra : Occurrence)
    (belongs : Q extra) (absent : extra ∉ rows) : ¬ ClosedFor Q rows := by
  exact missing_occurrence_prevents_closed_census Q rows extra belongs absent

theorem defer_is_recorded_but_not_acceptance :
    ReviewDecision.defer ≠ .pending ∧ ReviewDecision.defer ≠ .referenceAccepted := by
  decide

def FamilyCovered (rows : List Occurrence) (qualified : Occurrence → Prop)
    (family : Nat) : Prop :=
  ∃ o ∈ rows, qualified o ∧ o.family = family

def withoutOccurrence (rows : List Occurrence) (removed : Occurrence) : List Occurrence :=
  rows.filter (fun o => decide (o ≠ removed))

def withoutFamily (rows : List Occurrence) (family : Nat) : List Occurrence :=
  rows.filter (fun o => decide (o.family ≠ family))

theorem independent_occurrence_preserves_family (rows : List Occurrence)
    (qualified : Occurrence → Prop) (family : Nat) (removed other : Occurrence)
    (present : other ∈ rows) (different : other ≠ removed)
    (valid : qualified other) (sameFamily : other.family = family) :
    FamilyCovered (withoutOccurrence rows removed) qualified family := by
  refine ⟨other, ?_, valid, sameFamily⟩
  simp [withoutOccurrence, present, different]

theorem removing_whole_family_removes_its_coverage (rows : List Occurrence)
    (qualified : Occurrence → Prop) (family : Nat) :
    ¬ FamilyCovered (withoutFamily rows family) qualified family := by
  rintro ⟨o, present, _, sameFamily⟩
  simp [withoutFamily, sameFamily] at present

/- A closed reference census is not the evidence that licenses a semantic
   bridge. The bridge has a separate, revision-bound witness in the owner. -/
def bridgeLicensed (available : Nat → Bool) (bridgeWitness : Nat)
    (premises : Provenance) : Bool :=
  uncontested (interpret available (relationProvenance bridgeWitness premises))

theorem no_promotion_without_bridge_witness (available : Nat → Bool)
    (bridgeWitness : Nat) (premises : Provenance)
    (missing : available bridgeWitness = false) :
    bridgeLicensed available bridgeWitness premises = false := by
  simp [bridgeLicensed, relation_provenance_exact, relationValue,
    licenseValue, vand, uncontested, missing]

theorem license_requires_separate_bridge (available : Nat → Bool)
    (bridgeWitness : Nat) (premises : Provenance)
    (licensed : bridgeLicensed available bridgeWitness premises = true) :
    available bridgeWitness = true := by
  cases h : available bridgeWitness
  · have blocked := no_promotion_without_bridge_witness available bridgeWitness premises h
    rw [blocked] at licensed
    contradiction
  · rfl

/- A support family is OR-of-ANDs in the existing NABT provenance model.
   Disabling one necessary witness in EVERY alternative removes that sign.
   This excludes empty supports; no implicit axiom seed is invented. -/
def EveryAlternativeHit (available : Nat → Bool) (supports : Family) : Prop :=
  ∀ s ∈ supports, ∃ witness ∈ s, available witness = false

theorem every_alternative_hit_blocks_support (available : Nat → Bool)
    (supports : Family) (hit : EveryAlternativeHit available supports) :
    ¬ Supported available supports := by
  rintro ⟨support, member, valid⟩
  obtain ⟨witness, inside, disabled⟩ := hit support member
  have enabled := valid witness inside
  rw [disabled] at enabled
  contradiction

theorem withdrawal_of_all_signed_support_is_unknown (available : Nat → Bool)
    (p : Provenance) (positiveHit : EveryAlternativeHit available p.pos)
    (negativeHit : EveryAlternativeHit available p.neg) : interpret available p = N := by
  have hp := every_alternative_hit_blocks_support available p.pos positiveHit
  have hn := every_alternative_hit_blocks_support available p.neg negativeHit
  simp [interpret, N, hp, hn]

theorem withdrawal_of_positive_support_is_not_negative_evidence
    (available : Nat → Bool) (p : Provenance)
    (positiveHit : EveryAlternativeHit available p.pos)
    (noNegative : ¬ Supported available p.neg) : interpret available p = N := by
  have hp := every_alternative_hit_blocks_support available p.pos positiveHit
  simp [interpret, N, hp, noNegative]

theorem negative_support_survives_positive_withdrawal (available : Nat → Bool)
    (p : Provenance) (positiveHit : EveryAlternativeHit available p.pos)
    (negative : Supported available p.neg) : interpret available p = F := by
  have hp := every_alternative_hit_blocks_support available p.pos positiveHit
  simp [interpret, F, hp, negative]

theorem conflict_does_not_license_a_bridge (available : Nat → Bool)
    (bridgeWitness : Nat) (p : Provenance)
    (conflict : interpret available p = B) :
    bridgeLicensed available bridgeWitness p = false := by
  simp [bridgeLicensed, relation_provenance_exact, relationValue,
    licenseValue, vand, uncontested, conflict, B]

theorem withdrawal_of_the_bridge_blocks_all_its_proposals (ledger : Ledger)
    (refs : Nat → EvidenceRef) (bridgeWitness sourceId : Nat) (p : Provenance)
    (same : (refs bridgeWitness).id = sourceId) :
    bridgeLicensed (refAvailability (withdraw ledger sourceId) refs) bridgeWitness p = false := by
  apply no_promotion_without_bridge_witness
  have invalid := withdrawal_invalidates_ref ledger sourceId (refs bridgeWitness) same
  simp [refAvailability, invalid]

theorem restored_current_witness_needs_fresh_approval (ledger : Ledger) (id : Nat) :
    ValidRef (approve (restore ledger id) id) (currentRef (restore ledger id) id) := by
  exact fresh_review_valid (restore ledger id) id

theorem restoration_does_not_revive_a_stale_reference (ledger : Ledger)
    (id : Nat) (r : EvidenceRef) (same : r.id = id)
    (oldRevision : r.revision = (ledger id).revision) :
    ¬ ValidRef (approve (restore (withdraw ledger id) id) id) r := by
  exact approved_restoration_never_revives_old_revision ledger id r same oldRevision

end Nabt.D30WitnessLedgerDraft
