import Nabt.MaterialClosure

/-! An exact transport of independently supplied acoustic annotation. The
record does not establish the sufficiency/truth of the annotation, an
independent Arabic-script reading, or an unobserved syllable boundary.
Time coordinates are integer ticks of a declared decimal timebase. -/
namespace Nabt.AcousticAlignment
open Nabt.ProsodicUnits
open Nabt.MaterialClosure

structure Group where
  label : String
  startTick : Nat
  stopTick : Nat
  material : List Segment
  deriving DecidableEq, Repr

structure Witness where
  sourceId : String
  revision : String
  audioSha256 : String
  annotationSha256 : String
  timeScale : Nat
  sampleRate : Nat
  frames : Nat
  sourceEnd : Nat
  occurrenceStart : Nat
  occurrenceStop : Nat
  cells : List Atom
  groups : List Group
  deriving DecidableEq, Repr

/-- Installed, deliberately small interpretation of the four published
labels. A doubled consonant has two slots on ONE observed interval. -/
def labelMaterial : String → Option (List Segment)
  | "b" => some [.consonant 1]
  | "a" => some [.vowel 0 .short]
  | "ll" => some [.consonant 22, .consonant 22]
  | "sh" => some [.consonant 12]
  | _ => none

def timeline (cursor finish : Nat) : List Group → Bool
  | [] => cursor == finish
  | g :: rest =>
      g.startTick == cursor && decide (g.startTick < g.stopTick) &&
      labelMaterial g.label == some g.material && timeline g.stopTick finish rest

def valid (w : Witness) : Bool :=
  decide (w.timeScale > 0 ∧ w.sampleRate > 0 ∧ w.frames > 0 ∧
    w.occurrenceStart < w.occurrenceStop ∧ w.occurrenceStop ≤ w.sourceEnd ∧
    w.sourceEnd * w.sampleRate ≤ w.frames * w.timeScale ∧
    w.frames * w.timeScale - w.sourceEnd * w.sampleRate ≤ w.timeScale ∧
    w.cells.length ≤ 12) &&
  timeline w.occurrenceStart w.occurrenceStop w.groups

/-- If the requested material cut falls inside a group, no exact time
can be supplied from this observation. Do not divide gemination. -/
def boundaryAt : List Group → Nat → Option Nat
  | [], _ => none
  | g :: rest, n =>
      if n = 0 then some g.startTick
      else if n < g.material.length then none
      else if n = g.material.length then some g.stopTick
      else boundaryAt rest (n - g.material.length)

def partEnds (offset : Nat) : List (List Segment) → List Nat
  | [] => []
  | x :: xs => (offset + x.length) :: partEnds (offset+x.length) xs

structure Receipt where
  witness : Witness
  parts : List (List Atom)
  material : List (List Segment)
  boundaries : List (Option Nat)
  deriving DecidableEq, Repr

def certify (current : List Witness) (w : Witness) : Option Receipt :=
  if w ∈ current ∧ valid w = true then
    match candidates w.cells with
    | [(p,z)] =>
      if z.flatten = w.groups.flatMap Group.material then
        some ⟨w,p,z,(0 :: partEnds 0 z).map (boundaryAt w.groups)⟩
      else none
    | _ => none
  else none

theorem inside_group_unresolved (g : Group) (gs : List Group) (n : Nat)
    (positive : 0 < n) (interior : n < g.material.length) :
    boundaryAt (g::gs) n = none := by
  simp [boundaryAt, Nat.ne_of_gt positive, interior]

theorem certify_exact {current : List Witness} {w : Witness} {r : Receipt}
    (h : certify current w = some r) :
    w ∈ current ∧ valid w = true ∧ r.witness = w ∧
    recoverBlocks r.material = some r.parts ∧ UnitDiscovery.Exact w.cells r.parts ∧
    r.material.flatten = w.groups.flatMap Group.material ∧
    r.boundaries = (0 :: partEnds 0 r.material).map (boundaryAt w.groups) := by
  unfold certify at h
  split at h
  · next ok =>
    cases hc : candidates w.cells with
    | nil => simp [hc] at h
    | cons x rest =>
      cases rest with
      | cons y tail => simp [hc] at h
      | nil =>
        rcases x with ⟨p,z⟩
        simp [hc] at h
        obtain ⟨materialEq, rfl⟩ := h
        have matched : (p,z) ∈ candidates w.cells := by rw [hc]; simp
        have pvalid := partition_recovery (candidates_sound matched)
        exact ⟨ok.1,ok.2,rfl,pvalid.1,pvalid.2.1,materialEq,rfl⟩
  · contradiction

theorem receipt_no_weaker {current : List Witness} {w v : Witness} {r : Receipt}
    (a : certify current w = some r) (b : certify current v = some r) : w = v :=
  (certify_exact a).2.2.1.symm.trans (certify_exact b).2.2.1

theorem missing_witness_blocks (current : List Witness) (w : Witness)
    (absent : w ∉ current) : certify current w = none := by
  simp [certify, absent]

theorem foreign_revision_blocks (current : List Witness) (w : Witness)
    (absent : ∀ v ∈ current, v.revision ≠ w.revision) : certify current w = none := by
  apply missing_witness_blocks
  intro live
  exact absent w live rfl

theorem certificate_kept {old new : List Witness} {w : Witness} {r : Receipt}
    (h : certify old w = some r) (kept : w ∈ new) :
    certify new w = some r := by
  have e := certify_exact h
  unfold certify at h ⊢
  simpa [e.1,e.2.1,kept] using h

/-- A fixed independent published word. The timestamp transcription is exact
at the source's decimal resolution. The Arabic cell spelling is an authored
control from the label sequence, not an independent Arabic source reading. -/
def sample : Witness :=
  ⟨"altamimi.ballash.01","f7b28674adf35f6dc73d4d0e00a496f9ac3a181d",
   "ca738c386261e33d84e1618e40e8a6b93683940528e9875325e55722a7d35f05",
   "73bb1f758d45ca62a78dc4db18125bcbd4dd1a40b62a60bd6bc1a464e5b45afa",
   100000000000000000,44100,30673,69552108825838900,500000000000000,69000000000000000,
   [4,91,88,51],
   [⟨"b",500000000000000,6764222772338849,[.consonant 1]⟩,
    ⟨"a",6764222772338849,15582553146187086,[.vowel 0 .short]⟩,
    ⟨"ll",15582553146187086,27837438739255580,[.consonant 22,.consonant 22]⟩,
    ⟨"a",27837438739255580,42167225596758960,[.vowel 0 .short]⟩,
    ⟨"sh",42167225596758960,69000000000000000,[.consonant 12]⟩]⟩

def sampleReceipt : Receipt :=
  ⟨sample,[[4,91],[88,51]],
   [[.consonant 1,.vowel 0 .short,.consonant 22],
    [.consonant 22,.vowel 0 .short,.consonant 12]],
   [some 500000000000000,none,some 69000000000000000]⟩

theorem sample_certified_transport :
    certify [sample] sample = some sampleReceipt := by decide +kernel

theorem sample_no_inner_time : sampleReceipt.boundaries =
    [some sample.occurrenceStart,none,some sample.occurrenceStop] := by decide

theorem sample_withdrawal : certify [] sample = none :=
  missing_witness_blocks _ _ (by decide)

theorem sample_restore : certify [sample] sample = some sampleReceipt :=
  sample_certified_transport

def changedTime : Witness := { sample with groups :=
  [⟨"b",500000000000000,6764222772338850,[.consonant 1]⟩] ++ sample.groups.drop 1 }

theorem altered_time_rejected : certify [sample] changedTime = none := by decide

def changedMaterial : Witness := { sample with groups :=
  (sample.groups.take 1 ++
  [⟨"a",6764222772338849,15582553146187086,[.vowel 0 .long]⟩] ++
  sample.groups.drop 2) }

theorem altered_quantity_rejected : certify [sample] changedMaterial = none := by decide

end Nabt.AcousticAlignment
