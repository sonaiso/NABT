import DocumentProof
import Nabt.DiscourseEvidence

/-!
Conditional integration model for overt references. It receives a source-aligned
reading, a scope of candidate readings (one row per distinct interpretation,
collecting all its witnesses), and the states of their premises at replay time.
It checks a decision inside that scope. It does not extract spans, attest lexical
entries, prove completeness of the candidates, or certify the Python parser.
-/
namespace DocumentConcept.Reference116
open Nabt.DiscourseEvidence

/-- One cell and the two local checks: its occurrence and its admission
as a singleton or an extension of the preceding contiguous prefix. -/
structure Stage where
  cell : Nabt.Atom
  occurrence : State
  advance : State

/-- 1c through 4c are carrier counts. A longer form retains all its blocks.
The first block starts the form; later blocks need a join with the previous part. -/
structure Block where
  first : Stage
  tail : List Stage
  bound : tail.length < 4
  link : State

def Block.steps (b : Block) := b.first :: b.tail
def Block.cells (b : Block) := b.steps.map Stage.cell

theorem block_width (b : Block) : 1 ≤ b.cells.length ∧ b.cells.length ≤ 4 := by
  have := b.bound
  simp only [Block.cells, List.length_map, Block.steps, List.length_cons]
  omega

/-- Append blocks in order using the installed bijective 116 code. -/
def assemble (acc : Nat) : List Block → Nat
  | [] => acc
  | b :: rest => assemble (116 ^ b.cells.length * acc + Nabt.Sequence.encode b.cells) rest

theorem assemble_exact (bs : List Block) (prior : List Nabt.Atom) :
    assemble (Nabt.Sequence.encode prior) bs =
    Nabt.Sequence.encode (prior ++ bs.flatMap Block.cells) := by
  induction bs generalizing prior with
  | nil => simp [assemble]
  | cons b bs ih =>
    rw [assemble, ← Nabt.Sequence.encode_append, ih]
    simp

theorem restore_all_cells (bs : List Block) :
    Nabt.Sequence.decode (assemble 0 bs) = bs.flatMap Block.cells := by
  change Nabt.Sequence.decode (assemble (Nabt.Sequence.encode []) bs) = _
  rw [assemble_exact, Nabt.Sequence.decode_encode, List.nil_append]

def Block.state (b : Block) : State :=
  aggregate (b.link :: b.steps.map (fun s => aggregate [s.occurrence, s.advance]))

theorem block_licensed_iff (b : Block) :
    b.state = .licensed ↔ b.link = .licensed ∧
      ∀ s ∈ b.steps, s.occurrence = .licensed ∧ s.advance = .licensed := by
  simp [Block.state, aggregate_iff]

inductive Target where
  | noun | genus | property | attribute | capability | event | proposition | time | place
  deriving DecidableEq

structure Form where
  first : Block
  rest : List Block
  lift : State
  slot : State
  allowed : List Target
  closedScope : Bool

def Form.state (f : Form) : State :=
  aggregate (f.lift :: f.slot :: (f.first :: f.rest).map Block.state)

theorem form_licensed_iff (f : Form) :
    f.state = .licensed ↔ f.lift = .licensed ∧ f.slot = .licensed ∧
      ∀ b ∈ f.first :: f.rest, b.state = .licensed := by
  simp [Form.state, aggregate_iff]

/-- The target premise includes domain checks for time/place, the appropriate
semantic projection, and the source or discourse anchor. It does not assert
that agreement or a prior mention suffices to identify the intended target. -/
structure Reading where
  key : String
  kind : Target
  origin : ReferenceOrigin
  compatibility : Compatibility
  witness : ReferenceWitness
  target : State
  positive : List String
  negative : List String
  deriving DecidableEq

def contenders (gone : List String) (rs : List Reading) : List Reading :=
  rs.filter (fun r => active gone r.positive)

def gate (gone : List String) (f : Form) (rs : List Reading) (r : Reading) : State :=
  if r ∈ rs ∧ r.kind ∈ f.allowed ∧
     referenceAllowed r.origin r.compatibility r.witness = true ∧
     selectionStatus (contenders gone rs).length f.closedScope
       (r.compatibility == .confirmed) = .resolved then .licensed
  else if (contenders gone rs).length > 1 then .conflict
  else if r.compatibility = .conflict then .rejected else .deferred

def bind (gone : List String) (f : Form) (rs : List Reading) (r : Reading) : State :=
  resolve gone r.positive r.negative [f.state, r.target, gate gone f rs r]

variable {gone : List String} {f : Form} {rs : List Reading} {r : Reading}

theorem bind_iff :
    bind gone f rs r = .licensed ↔
      (∃ k ∈ r.positive, k ∉ gone) ∧ (∀ k ∈ r.negative, k ∈ gone) ∧
      f.state = .licensed ∧ r.target = .licensed ∧ r ∈ rs ∧ r.kind ∈ f.allowed ∧
      referenceAllowed r.origin r.compatibility r.witness = true ∧
      f.closedScope = true ∧ (contenders gone rs).length = 1 ∧
      r.compatibility = .confirmed := by
  have denied (p q : Prop) [Decidable p] [Decidable q] :
      (if p then State.conflict else if q then .rejected else .deferred) ≠ .licensed := by
    split
    · decide
    · split <;> decide
  simp [bind, resolution_iff, gate, resolved_exact, denied]

theorem unique_live_reading (ok : bind gone f rs r = .licensed) :
    contenders gone rs = [r] := by
  obtain ⟨alive, _, _, _, member, _, _, _, count, _⟩ := bind_iff.mp ok
  have seen : r ∈ contenders gone rs := by simp [contenders, member, active, alive]
  obtain ⟨only, eq⟩ := List.length_eq_one_iff.mp count
  rw [eq] at seen ⊢
  simp_all

theorem binding_requires_prefix (ok : bind gone f rs r = .licensed)
    (b : Block) (block : b ∈ f.first :: f.rest) (s : Stage) (step : s ∈ b.steps) :
    s.occurrence = .licensed ∧ s.advance = .licensed := by
  obtain ⟨_, _, shape, _⟩ := bind_iff.mp ok
  have licensed := (form_licensed_iff f).mp shape |>.2.2 b block
  exact ((block_licensed_iff b).mp licensed).2 s step

theorem binding_requires_anchor (ok : bind gone f rs r = .licensed) :
    r.witness.identityBound = true ∧ r.witness.originLicensed = true ∧
      r.witness.sourceSupported = true := by
  obtain ⟨_, _, _, _, _, _, allowed, _⟩ := bind_iff.mp ok
  exact ⟨reference_requires_identity _ _ _ allowed, reference_requires_source _ _ _ allowed⟩

theorem binding_requires_scope (ok : bind gone f rs r = .licensed) :
    r.witness.scopeAllowed = true ∧ r.witness.quoteAllowed = true := by
  obtain ⟨_, _, _, _, _, _, allowed, _⟩ := bind_iff.mp ok
  exact reference_requires_scope _ _ _ allowed

theorem relative_requires_link (ok : bind gone f rs r = .licensed)
    (h : r.origin = .relativeReturn) : r.witness.returnLicensed = true := by
  obtain ⟨_, _, _, _, _, _, allowed, _⟩ := bind_iff.mp ok
  rw [h] at allowed
  exact relative_requires_return _ _ allowed

theorem antecedent_requires_priority (ok : bind gone f rs r = .licensed)
    (h : r.origin = .antecedent) : r.witness.orderLicensed = true := by
  obtain ⟨_, _, _, _, _, _, allowed, _⟩ := bind_iff.mp ok
  rw [h] at allowed
  exact antecedent_requires_order _ _ allowed

theorem last_support_removed (k : String) (last : ∀ x ∈ r.positive, x ∉ gone → x = k) :
    bind (k :: gone) f rs r ≠ .licensed :=
  positive_last_removed gone r.positive r.negative _ k last

theorem missing_support_defers (shape : f.state = .licensed) (target : r.target = .licensed)
    (few : (contenders gone rs).length ≤ 1) (possible : r.compatibility ≠ .conflict)
    (noSupport : active gone r.positive = false) (noVeto : active gone r.negative = false) :
    bind gone f rs r = .deferred := by
  simp only [bind, gate, Nat.not_lt.mpr few, possible, ↓reduceIte,
    shape, target, resolve, noSupport, noVeto]
  split <;> decide

theorem competing_bindings_conflict (many : (contenders gone rs).length > 1) :
    bind gone f rs r = .conflict := by
  have notOne : (contenders gone rs).length ≠ 1 := by omega
  apply conflict_first
  simp [gate, resolved_exact, notOne, many]

theorem conflicting_signs (yes : active gone r.positive = true)
    (no : active gone r.negative = true) : bind gone f rs r = .conflict :=
  direct_conflict_first _ _ _ _ yes no

/-- Only a noun reading can reuse the antecedent's profile. A mention of
a property, capability, event or proposition needs its own profile instead.
Even success here grants readiness in this model, never an actual event. -/
structure Application where
  genus : State
  property : State
  trait : State
  potential : State
  role : State
  individual : State
  condition : State
  clearance : State

def transfer (link : State) (kind : Target) (a : Application) : State :=
  aggregate [link, if kind = .noun then .licensed else .deferred,
    a.genus, a.property, a.trait, a.potential, a.role]

def ready (link : State) (kind : Target) (a : Application) : State :=
  aggregate [transfer link kind a, a.individual, a.condition, a.clearance]

theorem transfer_iff (link : State) (kind : Target) (a : Application) :
    transfer link kind a = .licensed ↔ link = .licensed ∧ kind = .noun ∧
      a.genus = .licensed ∧ a.property = .licensed ∧ a.trait = .licensed ∧
      a.potential = .licensed ∧ a.role = .licensed := by
  simp [transfer, aggregate_iff]

theorem readiness_iff (link : State) (kind : Target) (a : Application) :
    ready link kind a = .licensed ↔ transfer link kind a = .licensed ∧
      a.individual = .licensed ∧ a.condition = .licensed ∧ a.clearance = .licensed := by
  simp [ready, aggregate_iff]

theorem non_noun_no_transfer (link : State) (kind : Target) (a : Application)
    (different : kind ≠ .noun) : ready link kind a ≠ .licensed := by
  intro h
  exact different ((transfer_iff _ _ _).mp ((readiness_iff _ _ _).mp h).1).2.1

theorem retraction_blocks_readiness (k : String) (last : ∀ x ∈ r.positive, x ∉ gone → x = k)
    (a : Application) : ready (bind (k :: gone) f rs r) r.kind a ≠ .licensed := by
  intro h
  exact last_support_removed k last ((transfer_iff _ _ _).mp ((readiness_iff _ _ _).mp h).1).1

/- "هِ" of "بِهِ" in the supplied instrumental example. The other checks
are perturbations of the interpreted premises, not new text analyses. -/
private def hi : Form :=
  ⟨⟨⟨102, .licensed, .licensed⟩, [], by decide, .licensed⟩, [],
   .licensed, .licensed, [.noun], true⟩
private def pen : Reading :=
  ⟨"14-23", .noun, .antecedent, .confirmed, ⟨true,true,true,true,true,true,false⟩,
   .licensed, ["obs.pen"], []⟩
private def usable : Application :=
  ⟨.licensed,.licensed,.licensed,.licensed,.licensed,.licensed,.licensed,.licensed⟩

example : assemble 0 [hi.first] = 103 := by decide
example : bind [] hi [pen] pen = .licensed := by decide
example : bind ["obs.pen"] hi [pen] pen = .deferred := by decide
example : bind [] hi [pen, {pen with key := "other", positive := ["w"]}] pen = .conflict := by decide
example : let p := {pen with compatibility := .possible}
          bind [] hi [p] p = .deferred := by decide
example : let p := {pen with negative := ["veto"]}
          bind [] hi [p] p = .conflict := by decide
example : let p := {pen with positive := ["obs.pen","other"]}
          bind ["obs.pen"] hi [p] p = .licensed := by decide
example : ready (bind [] hi [pen] pen) pen.kind usable = .licensed := by decide
example : ready .licensed .noun {usable with clearance := .deferred} = .deferred := by decide
example : ready .licensed .property usable = .deferred := by decide

end DocumentConcept.Reference116
