import Nabt.ProsodicUnits
import Nabt.Law
import Nabt.Sequence

/-! Exact material in the declared segmental tier.
This contract does not acquire acoustic evidence or establish Arabic completeness.
External reference readings remain explicit premises. -/
namespace Nabt.MaterialClosure
open Nabt.ProsodicUnits

def mkAtom (c m : Nat) : Option Atom :=
  if hc : c < 29 then
    if hm : m < 4 then some (Cell.encode ⟨⟨c,hc⟩,⟨m,hm⟩⟩) else none
  else none

def maddCarrier (quality : Nat) : Nat :=
  if quality = 0 then 0 else if quality = 1 then 26 else 27

def codaEncoding : List Segment → Option (List Atom)
  | [] => some []
  | .consonant c :: rest => do
      let a ← mkAtom c 3
      let r ← codaEncoding rest
      return a :: r
  | _ => none

/-- Recovery is from the typed phonemic material, not the C/V string. -/
def recoverBlock : List Segment → Option (List Atom)
  | .consonant c :: .vowel m q :: tail => do
    if c = 0 || m ≥ 3 || tail.length > 2 then none else do
      let a ← mkAtom c m
      let codas ← codaEncoding tail
      match q with
      | .short => some (a :: codas)
      | .long => do
        let b ← mkAtom (maddCarrier m) 3
        return a :: b :: codas
  | _ => none

def codaMaterial : List Atom → Option (List Segment)
  | [] => some []
  | a :: rest =>
    if (Cell.decode a).mark.val = 3 && (Cell.decode a).carrier.val != 0 then do
      let r ← codaMaterial rest
      return .consonant (Cell.decode a).carrier.val :: r
    else none

/-- A separate candidate computation; use the installed transition cost to
distinguish a long vowel continuation from a coda. No source witness inferred. -/
def proposeBlock : List Atom → Option (List Segment)
  | [] => none
  | a :: rest => do
    let c := (Cell.decode a).carrier.val
    let m := (Cell.decode a).mark.val
    if c = 0 || m ≥ 3 then none else do
      let (q, tail) :=
        match rest with
        | b :: bs => if Law.cost (Law.step 0 a) b = 0 then (Quantity.long,bs)
                     else (Quantity.short,rest)
        | [] => (Quantity.short,[])
      if tail.length > 2 then none else do
        let r ← codaMaterial tail
        return [.consonant c, .vowel m q] ++ r

def readBlock (xs : List Atom) : Option (List Segment) := do
  let segs ← proposeBlock xs
  if recoverBlock segs = some xs ∧ (Law.machine false).Licensed 0 xs then some segs else none

theorem block_recovery {xs : List Atom} {segs : List Segment}
    (h : readBlock xs = some segs) :
    recoverBlock segs = some xs ∧ (Law.machine false).Licensed 0 xs := by
  unfold readBlock at h
  cases hp : proposeBlock xs with
  | none => simp [hp] at h
  | some s =>
    simp [hp] at h
    obtain ⟨yes,rfl⟩ := h
    exact yes

theorem block_no_weaker {xs ys : List Atom} {z : List Segment}
    (hx : readBlock xs = some z) (hy : readBlock ys = some z) : xs = ys := by
  have eqx := (block_recovery hx).1
  have eqy := (block_recovery hy).1
  rw [eqx] at eqy
  exact Option.some.inj eqy

def readBlocks : List (List Atom) → Option (List (List Segment))
  | [] => some []
  | x :: xs => do
      let z ← readBlock x
      let zs ← readBlocks xs
      return z :: zs

def recoverBlocks : List (List Segment) → Option (List (List Atom))
  | [] => some []
  | z :: zs => do
      let x ← recoverBlock z
      let xs ← recoverBlocks zs
      return x :: xs

theorem blocks_recovery {xs : List (List Atom)} {zs : List (List Segment)}
    (h : readBlocks xs = some zs) : recoverBlocks zs = some xs := by
  induction xs generalizing zs with
  | nil => simp [readBlocks] at h; subst zs; rfl
  | cons x xs ih =>
    cases hx : readBlock x with
    | none => simp [readBlocks,hx] at h
    | some z =>
      cases hxs : readBlocks xs with
      | none => simp [readBlocks,hx,hxs] at h
      | some zz =>
        simp [readBlocks,hx,hxs] at h
        subst zs
        simp [recoverBlocks,(block_recovery hx).1,ih hxs]

/-- A complete path requires a full exact ordered partition and the actual
whole-occurrence law. No imported claim about acoustic realization. -/
def readPartition (xs : List Atom) (parts : List (List Atom)) : Option (List (List Segment)) :=
  if UnitDiscovery.Exact xs parts ∧ xs ≠ [] ∧ (Law.machine false).Licensed 0 xs
  then readBlocks parts else none

theorem partition_recovery {xs : List Atom} {parts : List (List Atom)}
    {zs : List (List Segment)} (h : readPartition xs parts = some zs) :
    recoverBlocks zs = some parts ∧ UnitDiscovery.Exact xs parts ∧
      (Law.machine false).Licensed 0 xs := by
  unfold readPartition at h
  split at h
  · next valid => exact ⟨blocks_recovery h,valid.1,valid.2.2⟩
  · contradiction

theorem partition_no_weaker {xs ys : List Atom} {p q : List (List Atom)}
    {z : List (List Segment)} (h : readPartition xs p = some z)
    (k : readPartition ys q = some z) : p = q ∧ xs = ys := by
  have a := partition_recovery h
  have b := partition_recovery k
  rw [a.1] at b
  have equal := Option.some.inj b.1
  exact ⟨equal, a.2.1.1.symm.trans (equal ▸ b.2.1.1)⟩

/-- Exhaustive bounded partitions use the existing partition generator;
not a language-coverage assertion. The external corpus below has at most ten cells. -/
def candidates (xs : List Atom) : List (List (List Atom) × List (List Segment)) :=
  (UnitDiscovery.allPartitions xs).filterMap fun parts =>
    (readPartition xs parts).map fun zs => (parts,zs)

theorem candidates_complete {xs : List Atom} {parts : List (List Atom)}
    {zs : List (List Segment)} (h : readPartition xs parts = some zs) :
    (parts,zs) ∈ candidates xs := by
  have exact := (partition_recovery h).2.1
  apply List.mem_filterMap.mpr
  exact ⟨parts,UnitDiscovery.allPartitions_complete xs parts exact,by simp [h]⟩

theorem candidates_sound {xs : List Atom} {parts : List (List Atom)}
    {zs : List (List Segment)} (h : (parts,zs) ∈ candidates xs) :
    readPartition xs parts = some zs := by
  obtain ⟨p,_,hp⟩ := List.mem_filterMap.mp h
  cases hr : readPartition xs p with
  | none => simp [hr] at hp
  | some m =>
    simp [hr] at hp
    obtain ⟨rfl,rfl⟩ := hp
    exact hr

-- Authoritative receipts are compared by the installed ProsodicUnits owner.
-- Distinct textual reference support is required, as well as the source occurrence.
def Bound (sources : List (UnitDiscovery.Source Atom)) (interpreted : List ReadingReceipt)
    (reading : Reading) (receipt : ReadingReceipt) (reference : UnitDiscovery.Source Atom) : Prop :=
  readPartition reading.raw (reading.pieces.map AlignmentPiece.raw) =
      some (reading.pieces.map AlignmentPiece.segments) ∧
  acceptsReading sources interpreted reading receipt = true ∧
  reference.sourceId ≠ reading.source.sourceId ∧
  ∃ s ∈ receipt.supports, s.source = reference

theorem bound_preserves_material {sources : List (UnitDiscovery.Source Atom)}
    {interpreted : List ReadingReceipt} {r : Reading} {receipt : ReadingReceipt}
    {reference : UnitDiscovery.Source Atom} (h : Bound sources interpreted r receipt reference) :
      recoverBlocks (r.pieces.map AlignmentPiece.segments) = some (r.pieces.map AlignmentPiece.raw) ∧
      r.raw = UnitDiscovery.spanAtoms r.source r.host ∧
      receipt.target = r ∧ receipt ∈ interpreted ∧ reference ∈ sources ∧
      (Law.machine false).Licensed 0 r.raw := by
  have p := partition_recovery h.1
  have o := (acceptsReading_iff sources interpreted r receipt).mp h.2.1
  obtain ⟨support, member, same⟩ := h.2.2.2
  have s := (o.2.2.2.2.2 support member).1
  rw [same] at s
  exact ⟨p.1,o.1.2.1,o.2.2.1,o.2.2.2.1,s,p.2.2⟩

theorem withdrawn_blocks (sources : List (UnitDiscovery.Source Atom))
    (r : Reading) (receipt : ReadingReceipt) (reference : UnitDiscovery.Source Atom) :
    ¬ Bound sources [] r receipt reference := by
  intro h
  have a := h.2.1
  rw [no_interpreted_quantity_not_accepted] at a
  contradiction

theorem missing_reference_blocks (sources : List (UnitDiscovery.Source Atom))
    (interpreted : List ReadingReceipt) (r : Reading) (receipt : ReadingReceipt)
    (reference : UnitDiscovery.Source Atom) (absent : reference ∉ sources) :
    ¬ Bound sources interpreted r receipt reference := by
  intro h
  exact absent (bound_preserves_material h).2.2.2.2.1

theorem foreign_target_blocks (sources : List (UnitDiscovery.Source Atom))
    (interpreted : List ReadingReceipt) (r : Reading) (receipt : ReadingReceipt)
    (reference : UnitDiscovery.Source Atom) (different : receipt.target ≠ r) :
    ¬ Bound sources interpreted r receipt reference := by
  intro h
  exact different (bound_preserves_material h).2.2.1

theorem same_shape_not_same_material :
    segmentsShape [.consonant 1,.vowel 0 .short] =
      segmentsShape [.consonant 2,.vowel 2 .short] ∧
    ([Segment.consonant 1,.vowel 0 .short] : List Segment) ≠
       [.consonant 2,.vowel 2 .short] := by decide

end Nabt.MaterialClosure
