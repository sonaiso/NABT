import Nabt.Sequence
import Nabt.SemanticInference

/-! Local integration lemmas for source-scoped document composition.
These check an explicit finite witness graph, not a parser, lexicon or
external truth. They do not add a theorem authority or a gateway route. -/

namespace DocumentConcept
open Nabt.SemanticInference

/- The alphabet is nabt.a116.v1, not any other version of the 116 cells. -/
theorem connector_identity (xs : List Nabt.Atom) :
    Nabt.Sequence.decode (Nabt.Sequence.encode
      (xs.map fun a => (Nabt.Cell.decode a).encode)) = xs := by
  simp [Nabt.Cell.encode_decode, Nabt.Sequence.decode_encode]

inductive State | licensed | deferred | rejected | conflict
  deriving Repr, DecidableEq

def signed (pos neg : Bool) : State :=
  match classify pos neg pos neg with
  | .supported => .licensed
  | .refuted => .rejected
  | .conflict => .conflict
  | .unknown | .deferred => .deferred

def aggregate (states : List State) : State :=
  if states.contains .conflict then .conflict
  else if states.contains .rejected then .rejected
  else if states.contains .deferred then .deferred
  else .licensed

def active (gone ids : List String) : Bool :=
  ids.any (fun key => !gone.contains key)

def resolve (gone pos neg : List String) (inputs : List State) : State :=
  aggregate (signed (active gone pos) (active gone neg) :: inputs)

theorem direct_iff (p n : Bool) :
    signed p n = .licensed ↔ p = true ∧ n = false := by
  cases p <;> cases n <;> decide

theorem aggregate_iff (ds : List State) :
    aggregate ds = .licensed ↔ ∀ s ∈ ds, s = .licensed := by
  constructor
  · intro h s hs
    unfold aggregate at h
    split at h
    · contradiction
    · rename_i noConflict
      split at h
      · contradiction
      · rename_i noReject
        split at h
        · contradiction
        · rename_i noDefer
          cases s <;> simp_all
  · intro hall
    have a : State.conflict ∉ ds := fun h => State.noConfusion (hall _ h)
    have b : State.rejected ∉ ds := fun h => State.noConfusion (hall _ h)
    have c : State.deferred ∉ ds := fun h => State.noConfusion (hall _ h)
    simp [aggregate, a, b, c]

theorem resolution_iff (gone pos neg : List String) (ds : List State) :
    resolve gone pos neg ds = .licensed ↔
      (∃ k ∈ pos, k ∉ gone) ∧ (∀ k ∈ neg, k ∈ gone) ∧
      (∀ s ∈ ds, s = .licensed) := by
  rw [resolve, aggregate_iff]
  simp [direct_iff, active, and_assoc]

theorem positive_last_removed (gone pos neg : List String) (ds : List State)
    (k : String) (last : ∀ x ∈ pos, x ∉ gone → x = k) :
    resolve (k :: gone) pos neg ds ≠ .licensed := by
  intro ok
  obtain ⟨x,hx,alive⟩ := ((resolution_iff _ _ _ _).mp ok).1
  have live : x ∉ gone := fun h => alive (List.mem_cons_of_mem _ h)
  exact alive (by simp [last x hx live])

theorem retain_alternative (gone pos neg : List String) (ds : List State)
    (k : String) (ok : resolve gone pos neg ds = .licensed) :
    resolve (k :: gone) pos neg ds = .licensed ↔
      ∃ x ∈ pos, x ≠ k ∧ x ∉ gone := by
  obtain ⟨_, allGone, stable⟩ := (resolution_iff _ _ _ _).mp ok
  rw [resolution_iff]
  have stillGone : ∀ x ∈ neg, x ∈ k :: gone :=
    fun _ h => List.mem_cons_of_mem _ (allGone _ h)
  constructor
  · intro h
    simpa using h.1
  · intro h
    exact ⟨by simpa using h, stillGone, stable⟩

theorem negative_blocks {gone pos neg : List String} {k : String} (ds : List State)
    (h : k ∈ neg) (live : k ∉ gone) : resolve gone pos neg ds ≠ .licensed := by
  intro ok
  exact live (((resolution_iff _ _ _ _).mp ok).2.1 _ h)

theorem requires_every_predecessor (gone pos neg : List String) (ds : List State)
    {s : State} (member : s ∈ ds) (failed : s ≠ .licensed) :
    resolve gone pos neg ds ≠ .licensed := by
  intro ok
  exact failed (((resolution_iff _ _ _ _).mp ok).2.2 s member)

theorem conflict_first (gone pos neg : List String) (ds : List State)
    (h : .conflict ∈ ds) : resolve gone pos neg ds = .conflict := by
  unfold resolve aggregate
  simp [h]

theorem direct_conflict_first (gone pos neg : List String) (ds : List State)
    (p : active gone pos = true) (n : active gone neg = true) :
    resolve gone pos neg ds = .conflict := by
  simp [resolve, aggregate, signed, p, n, conflict_priority]

def select (s : State) (identity : String) : Option String :=
  if s = .licensed then some identity else none

theorem selected_iff (s : State) (key : String) :
    (select s key).isSome = true ↔ s = .licensed := by
  cases s <;> simp [select]

theorem selection_requires_all (gone pos neg : List String)
    (concepts links : List State) (id : String)
    (ok : (select (resolve gone pos neg (concepts ++ links)) id).isSome = true) :
    (∀ s ∈ concepts, s = .licensed) ∧ (∀ s ∈ links, s = .licensed) := by
  have children := ((resolution_iff _ _ _ _).mp ((selected_iff _ _).mp ok)).2.2
  exact ⟨fun s h => children s (List.mem_append_left _ h),
         fun s h => children s (List.mem_append_right _ h)⟩

theorem all_phrases_required (gone pos neg : List String)
    (phrases extra : List State) (base : State)
    (ok : resolve gone pos neg (base :: (phrases ++ extra)) = .licensed) :
    base = .licensed ∧ ∀ s ∈ phrases, s = .licensed := by
  have inputs := ((resolution_iff _ _ _ _).mp ok).2.2
  exact ⟨inputs base (by simp),
         fun s h => inputs s (List.mem_cons_of_mem _ (List.mem_append_left _ h))⟩

/-! A second check uses the installed scoped, signed Horn replay.
Each retained node gives a local head only. No document edge has
an external occurrence or cause as its head. -/
inductive Claim
  | node (id : String)
  | occurrence
  | cause
  deriving DecidableEq, Repr

structure Kept where
  key : String
  requirements : List String
  source : Source
  law : String

def atom (scope id : String) : Atom Claim := ⟨.node id, true, scope⟩

def Kept.fact (r : Kept) : Fact Claim :=
  ⟨r.source, atom r.source.scope r.key⟩

def Kept.rule (r : Kept) : Rule Claim :=
  ⟨r.source, r.law, r.requirements.map (atom r.source.scope), atom r.source.scope r.key⟩

def program (rs : List Kept) : Program Claim :=
  ⟨rs.map (·.source), (rs.filter (·.requirements.isEmpty)).map Kept.fact,
   (rs.filter (!·.requirements.isEmpty)).map Kept.rule⟩

def steps (rs : List Kept) : List (Step Claim) :=
  rs.map fun r => if r.requirements.isEmpty then .fact r.fact else .rule r.rule

def acceptsCompound (scope : String) (rs : List Kept) : Bool :=
  accepts (program rs) (atom scope "compound") (steps rs)

theorem accepted_is_derivable {scope : String} {rs : List Kept}
    (ok : acceptsCompound scope rs = true) :
    Derivable (program rs) (atom scope "compound") :=
  accepts_sound _ _ _ ok

theorem withdrawn_invalidates (scope : String) (rs : List Kept) (r : Kept)
    (member : r ∈ rs) :
    accepts (withdraw (program rs) r.source) (atom scope "compound") (steps rs) = false := by
  apply withdrawal_rejects_stale_certificate
  exact ⟨_, List.mem_map.mpr ⟨r, member, rfl⟩, by split <;> rfl⟩

theorem local_heads_only {rs : List Kept} {target : Atom Claim}
    (proof : Derivable (program rs) target) : ∃ id, target.value = .node id := by
  cases proof with
  | fact f h =>
    obtain ⟨r,_,eq⟩ := List.mem_map.mp h.1
    subst f
    exact ⟨r.key, rfl⟩
  | rule r h _ =>
    obtain ⟨x,_,eq⟩ := List.mem_map.mp h.1
    subst r
    exact ⟨x.key, rfl⟩

theorem no_causal_or_occurrence_claim (scope : String) (rs : List Kept) :
    ¬ Derivable (program rs) ⟨.cause, true, scope⟩ ∧
    ¬ Derivable (program rs) ⟨.occurrence, true, scope⟩ := by
  constructor <;> intro bad <;>
    obtain ⟨_,eq⟩ := local_heads_only bad <;> contradiction

example : resolve [] ["law"] [] [.licensed,.deferred] = .deferred := by decide
example : resolve ["a"] ["a","b"] [] [.licensed] = .licensed := by decide
example : resolve ["a","b"] ["a","b"] [] [.licensed] = .deferred := by decide
example : resolve [] ["yes"] ["no"] [.rejected] = .conflict := by decide
example : resolve [] [] ["no"] [.deferred] = .rejected := by decide
example : resolve [] [] [] [.licensed] = .deferred := by decide

end DocumentConcept
