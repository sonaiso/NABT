import Nabt.Sequence
import Nabt.LexicalDenotation

/- Local adapter for nonempty component profiles and attributed usage.
   Citation, scope and classification are input claims. No conclusion about
   author independence, the speaker's intent, or a neural model follows. -/
namespace Takmil
open Nabt Nabt.LexicalDenotation
set_option autoImplicit false

def active (removed witnesses : List Nat) := witnesses.all fun r => !removed.contains r

theorem live_iff {d rs : List Nat} :
    active d rs = true ↔ ∀ r ∈ rs, r ∉ d := by
  simp [active]

theorem survives {d e rs : List Nat} (sub : ∀ x ∈ d, x ∈ e)
    (live : active e rs = true) : active d rs = true :=
  live_iff.mpr fun r hr hd => live_iff.mp live r hr (sub r hd)

/-- Address injectivity is inherited from the installed sequence law. -/
theorem recover (xs : List Atom) (address : Nat)
    (bound : Sequence.encode xs = address) : Sequence.decode address = xs :=
  bound ▸ Sequence.decode_encode xs

def indications (p m q : List String) : Bool × Bool × Bool :=
  (decide (p ≠ [] ∧ q ≠ [] ∧ Whole q p),
   decide (p ≠ [] ∧ q ≠ [] ∧ Part q p),
   decide (p ≠ [] ∧ ∃ x ∈ m, q = [x] ∧ x ∉ p))

theorem exclusive (p m q : List String) :
    ¬ ((indications p m q).1 = true ∧ (indications p m q).2.1 = true) := by
  simp only [indications, decide_eq_true_eq]
  exact fun h => matching_inclusion_disjoint q p ⟨h.1.2.2,h.2.2.2⟩

def evaluate (d required : List Nat) (rule : Nat) (p m q : List String) :=
  if active d required then some (indications p (if rule ∈ d then [] else m) q)
  else none

theorem missing_definition {d rs : List Nat} (r : Nat) (p m q : List String)
    (w : Nat) (needed : w ∈ rs) (gone : w ∈ d) :
    evaluate d rs r p m q = none := by
  have h : ¬active d rs = true := fun ok => live_iff.mp ok w needed gone
  simp [evaluate,h]

theorem no_mental_after_loss {d rs : List Nat} {r : Nat} (p m q : List String)
    (a : active d rs = true) (lost : r ∈ d) :
    ((evaluate d rs r p m q).map (fun v => v.2.2)) = some false := by
  simp [evaluate, indications, a, lost]


inductive Need where
  | form | dictionaryA | dictionaryB | custom | technical | sacred
  | primaryA | primaryB | independent
  | literal | intended | relation | attestedKind | indication | excludes
  deriving DecidableEq

structure Claim where
  role : Need
  refId : Nat
  positive : Bool
  dependencies : List Nat

structure Use where
  shared : Bool
  distinctSenses : Bool
  words : List (List Atom)
  focus : Nat
  cue : Nat
  base : List Atom
  gloss : List Atom
  profiles : List Nat
  claims : List Claim

def needs (shared : Bool) : List Need :=
  [.form,.dictionaryA,.dictionaryB,.custom,.technical,.sacred] ++
  if shared then [.primaryA,.primaryB,.independent]
  else [.literal,.intended,.relation,.attestedKind,.indication,.excludes]

def valid (f : Use) : Bool :=
  f.distinctSenses && !f.base.isEmpty && !f.gloss.isEmpty &&
    (f.words[f.focus]? == some f.base) && f.words.all (fun w => !w.isEmpty) &&
    (if f.shared then f.base == f.gloss else decide (f.focus ≠ f.cue ∧ f.cue < f.words.length))

def yes (d : List Nat) (r : Need) (e : Claim) : Bool :=
  decide (e.role = r ∧ e.refId ≠ 0 ∧ e.positive = true ∧ e.dependencies ≠ []) &&
    active d (e.refId :: e.dependencies)

def distinct (f : Use) (d : List Nat) (r s : Need) : Bool :=
  f.claims.any fun x => yes d r x && f.claims.any fun y => yes d s y && x.refId != y.refId

def opposed (f : Use) := f.claims.any (fun e => !e.positive)

def license (f : Use) (d : List Nat) : Bool :=
  valid f && active d f.profiles && !opposed f &&
    (needs f.shared).all (fun n => f.claims.any (yes d n)) &&
    distinct f d .dictionaryA .dictionaryB &&
    distinct f d (if f.shared then .primaryA else .relation)
                 (if f.shared then .primaryB else .excludes)

variable {f : Use} {d l : List Nat} {r s : Need}
theorem separate : distinct f d r s = true ↔
    ∃ a ∈ f.claims, yes d r a = true ∧ ∃ b ∈ f.claims, yes d s b = true ∧ a.refId ≠ b.refId := by
  simp only [distinct, List.any_eq_true, Bool.and_eq_true, bne_iff_ne]

theorem required (ok : license f d = true) (hr : r ∈ needs f.shared) :
    ∃ e ∈ f.claims, e.role = r ∧ e.refId ≠ 0 ∧ e.positive = true ∧ e.dependencies ≠ [] ∧
      active d (e.refId :: e.dependencies) = true := by
  simp only [license, Bool.and_eq_true,List.all_eq_true,List.any_eq_true] at ok
  obtain ⟨e,h,a⟩ := ok.1.1.2 r hr
  simp only [yes,Bool.and_eq_true,decide_eq_true_eq] at a
  exact ⟨e,h,a.1.1,a.1.2.1,a.1.2.2.1,a.1.2.2.2,a.2⟩

theorem separate_claims (ok : license f d = true) :
    ∃ a ∈ f.claims, yes d (if f.shared then .primaryA else .relation) a = true ∧
    ∃ b ∈ f.claims, yes d (if f.shared then .primaryB else .excludes) b = true ∧
      a.refId ≠ b.refId := by
  simp only [license, Bool.and_eq_true] at ok
  exact separate.mp ok.2

theorem no_release_on_objection (h : opposed f = true) : license f d = false := by
  simp [license,h]

theorem withdrawal (more : ∀ x ∈ d, x ∈ l) (ok : license f l = true) :
    license f d = true := by
  have keep : ∀ r e, yes l r e = true → yes d r e = true := by
    simp only [yes, Bool.and_eq_true]
    exact fun _ _ h => ⟨h.1, survives more h.2⟩
  have both : ∀ r s, distinct f l r s = true → distinct f d r s = true := by
    intro i j pair
    obtain ⟨a,h,x,b,k,y,ne⟩ := separate.mp pair
    exact separate.mpr ⟨a,h,keep _ _ x,b,k,keep _ _ y,ne⟩
  simp only [license, Bool.and_eq_true,List.all_eq_true,List.any_eq_true] at *
  rcases ok with ⟨⟨⟨⟨⟨v,live⟩,n⟩,h⟩,x⟩,y⟩
  refine ⟨⟨⟨⟨⟨v,survives more live⟩,n⟩,?_⟩,both _ _ x⟩,both _ _ y⟩
  intro i hi
  obtain ⟨e,he,a⟩ := h i hi
  exact ⟨e,he,keep _ _ a⟩

abbrev Triple := Bool × Bool × Bool
def common : List (Option Triple) → Option Triple
  | some x :: xs =>
    if x ≠ (false,false,false) ∧ ∀ y ∈ xs, y = some x then some x else none
  | _ => none

theorem every_live {xs : List (Option Triple)} {x : Triple} (ok : common xs = some x) :
    xs ≠ [] ∧ x ≠ (false,false,false) ∧ ∀ y ∈ xs, y = some x := by
  cases xs with
  | nil => simp [common] at ok
  | cons t ts =>
    cases t with
    | none => simp [common] at ok
    | some z =>
      simp only [common] at ok
      split at ok
      · rename_i h
        cases ok
        exact ⟨List.cons_ne_nil _ _,h.1,fun y hy =>
          (List.mem_cons.mp hy).elim (fun e => e) (h.2 y)⟩
      · contradiction

theorem pending_stays_pending {xs : List (Option Triple)} (h : none ∈ xs) :
    common xs = none := by
  cases z : common xs with
  | none => rfl
  | some _ => have bad := (every_live z).2.2 none h; contradiction

end Takmil
