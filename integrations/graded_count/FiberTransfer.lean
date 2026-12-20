import Nabt.Sequence
import Nabt.Law

/-!
Weighted A116 records keep the ordered observations and the exact integer
increments. Scoring alone cannot replace an invertible history. A corpus
audit is indexed by *required* readings, not by the generator's output.
-/
namespace Nabt.FiberTransfer

set_option autoImplicit false

/-- One observation. Origin is the underlying work, not its export name. -/
structure Witness where
  work : Nat
  edition : Nat
  position : Nat
  cells : List Atom
  alternative : Nat
  delta : Int
  deriving DecidableEq

structure Packed where
  work : Nat
  edition : Nat
  position : Nat
  address : Nat
  alternative : Nat
  delta : Int

def pack (w : Witness) : Packed :=
  ⟨w.work, w.edition, w.position, Sequence.encode w.cells, w.alternative, w.delta⟩

def unpack (p : Packed) : Witness :=
  ⟨p.work, p.edition, p.position, Sequence.decode p.address, p.alternative, p.delta⟩

theorem pack_inverse (w : Witness) : unpack (pack w) = w := by
  cases w
  simp [pack, unpack, Sequence.decode_encode]

theorem unpack_inverse (p : Packed) : pack (unpack p) = p := by
  cases p
  simp [pack, unpack, Sequence.encode_decode]

theorem history_inverse (xs : List Witness) :
    (xs.map pack).map unpack = xs := by
  induction xs with
  | nil => rfl
  | cons a xs ih => simp only [List.map_cons, pack_inverse, ih]

def total (xs : List Witness) : Int := (xs.map Witness.delta).sum

theorem update_append (xs ys : List Witness) :
    total (xs ++ ys) = total xs + total ys := by
  simp [total, List.sum_append]

theorem undo_increment (xs ys : List Witness) :
    total (xs ++ ys) - total ys = total xs := by
  rw [update_append]
  omega

theorem scores_do_not_identify_readings :
    ∃ x y : Witness, total [x] = total [y] ∧ x.cells = y.cells ∧
      x.alternative ≠ y.alternative ∧ pack x ≠ pack y := by
  refine ⟨⟨1, 1, 1, [84,8,4], 0, 1⟩, ⟨1, 1, 1, [84,8,4], 1, 1⟩, rfl, rfl, ?_, ?_⟩
  · decide
  · intro h
    have bad : (0 : Nat) = 1 := congrArg Packed.alternative h
    cases bad

/-- Exact information criterion for a family of observable questions.
A readout exists on the image iff equal codes never hide a distinction. -/
theorem sufficiency_iff {X K Q V : Type} (code : X → K) (ask : X → Q → V) :
    (∃ read : K → Q → Option V, ∀ x q, read (code x) q = some (ask x q)) ↔
      ∀ x y, code x = code y → ∀ q, ask x q = ask y q := by
  classical
  constructor
  · rintro ⟨read, ok⟩ x y h q
    apply Option.some.inj
    rw [← ok, ← ok, h]
  · intro h
    let read : K → Q → Option V := fun k q =>
      if e : ∃ x, code x = k then some (ask (Classical.choose e) q) else none
    refine ⟨read, ?_⟩
    intro x q
    have ex : ∃ z, code z = code x := ⟨x, rfl⟩
    dsimp only [read]
    rw [dite_eq_left ex, h _ x (Classical.choose_spec ex) q]

/-- A permutation gives a candidate. A contrasting attested origin is
indispensable, and a surviving counter-witness must also be dealt with. -/
structure Evidence (A : Type) where
  work : Nat
  subject : A
  positive : Bool

def Approved {A : Type} (rows : List (Evidence A)) (a : A) : Prop :=
  (∃ x ∈ rows, ∃ y ∈ rows, x.work ≠ y.work ∧ x.subject = a ∧ y.subject = a ∧
      x.positive = true ∧ y.positive = true) ∧
  (∀ z ∈ rows, z.subject = a → z.positive = true)

theorem copies_insufficient {A : Type} (rows : List (Evidence A)) (a : A) (w : Nat)
    (copied : ∀ x ∈ rows, x.work = w) : ¬ Approved rows a := by
  rintro ⟨⟨x,hx,y,hy,ne,_⟩,_⟩
  exact ne ((copied x hx).trans (copied y hy).symm)

theorem opposition_blocks {A : Type} (rows : List (Evidence A)) (a : A)
    (z : Evidence A) (hz : z ∈ rows) (ha : z.subject = a) (hn : z.positive = false) :
    ¬ Approved rows a := by
  intro ok
  have bad := ok.2 z hz ha
  rw [hn] at bad
  cases bad

/-- A unit of the gold inventory can be an occurrence, a reading of an
occurrence, or a particular sense. Unknowns have no certificate. -/
def uncovered {A B : Type} (propose : A → List B) (accept : A → B → Bool)
    (required : List A) : List A :=
  required.filter (fun a => !(propose a).any (accept a))

theorem coverage_iff {A B : Type} (propose : A → List B) (accept : A → B → Bool)
    (required : List A) :
    uncovered propose accept required = [] ↔
      ∀ a ∈ required, ∃ b ∈ propose a, accept a b = true := by
  constructor
  · intro he a ha
    apply List.any_eq_true.mp
    cases h : (propose a).any (accept a) with
    | true => rfl
    | false =>
      have missing : a ∈ uncovered propose accept required :=
        List.mem_filter.mpr ⟨ha, by simp [h]⟩
      rw [he] at missing
      cases missing
  · intro ht
    apply List.eq_nil_iff_forall_not_mem.mpr
    intro a ha
    obtain ⟨mem, no⟩ := List.mem_filter.mp ha
    have yes := List.any_eq_true.mpr (ht a mem)
    simp [yes] at no

theorem cover_append {A B : Type} (p : A → List B) (c : A → B → Bool)
    (xs ys : List A) :
    uncovered p c (xs ++ ys) = [] ↔
      uncovered p c xs = [] ∧ uncovered p c ys = [] := by
  simp only [uncovered, List.filter_append, List.append_eq_nil_iff]

/-- Passing every named edition transfers only with an independent
exhaustion proof for that family's domain. -/
theorem lift_to_family {A B I : Type} (p : A → List B) (c : A → B → Bool)
    (edition : I → List A) (gold : A → Prop)
    (exhaust : ∀ a, gold a → ∃ i, a ∈ edition i)
    (verified : ∀ i, uncovered p c (edition i) = []) :
    ∀ a, gold a → ∃ b ∈ p a, c a b = true := by
  intro a ha
  obtain ⟨i,hi⟩ := exhaust a ha
  exact (coverage_iff p c (edition i)).mp (verified i) a hi

/-- A repair must meet every existing gap. Conversely, meeting the gaps
suffices, provided the old witnesses remain valid under the same checker. -/
theorem repair_iff {A B : Type} (old more : A → List B) (accept : A → B → Bool)
    (required : List A) :
    uncovered (fun a => old a ++ more a) accept required = [] ↔
      uncovered more accept (uncovered old accept required) = [] := by
  rw [coverage_iff, coverage_iff]
  constructor
  · intro h a ha
    obtain ⟨mem, no⟩ := List.mem_filter.mp ha
    obtain ⟨b, hb, good⟩ := h a mem
    rcases List.mem_append.mp hb with hb | hb
    · have yes : (old a).any (accept a) = true := List.any_eq_true.mpr ⟨b, hb, good⟩
      simp [yes] at no
    · exact ⟨b, hb, good⟩
  · intro h a ha
    cases test : (old a).any (accept a) with
    | true =>
      obtain ⟨b, hb, good⟩ := List.any_eq_true.mp test
      exact ⟨b, List.mem_append.mpr (.inl hb), good⟩
    | false =>
      have miss : a ∈ uncovered old accept required :=
        List.mem_filter.mpr ⟨ha, by simp [test]⟩
      obtain ⟨b, hb, good⟩ := h a miss
      exact ⟨b, List.mem_append.mpr (.inr hb), good⟩

/-- Any code supporting all questions refines the answer profile. Thus the
profile is the coarsest sufficient partition, without a claim about bit cost. -/
theorem minimal_profile {X K Q V : Type} (code : X → K) (ask : X → Q → V)
    (ok : ∃ read : K → Q → Option V, ∀ x q, read (code x) q = some (ask x q)) :
    (∀ x y, code x = code y → ask x = ask y) ∧
    (∃ read : (Q → V) → Q → Option V, ∀ x q, read (ask x) q = some (ask x q)) := by
  constructor
  · intro x y h
    exact funext ((sufficiency_iff code ask).mp ok x y h)
  · exact ⟨fun f q => some (f q), fun _ _ => rfl⟩

/-! The ledger retains a fixed inventory of readings for each question.
Removing an attestation never removes a rival from the inventory.
An empty proof path is not a witness. -/
section Shared
variable {R V W : Type}

def Supported (routes : R → List (List W)) (live : W → Prop) (r : R) : Prop :=
  ∃ p ∈ routes r, p ≠ [] ∧ ∀ w ∈ p, live w

def CommonAnswer (rs : List R) (ask : R → Option V)
    (routes : R → List (List W)) (live : W → Prop) (v : V) : Prop :=
  rs ≠ [] ∧ ∀ r ∈ rs, ask r = some v ∧ Supported routes live r

theorem common_unique {rs : List R} {ask : R → Option V}
    {routes : R → List (List W)} {live : W → Prop} {v z : V}
    (a : CommonAnswer rs ask routes live v) (b : CommonAnswer rs ask routes live z) :
    v = z := by
  cases rs with
  | nil => exact False.elim (a.1 rfl)
  | cons r tail =>
    have m : r ∈ r :: tail := by simp
    exact Option.some.inj ((a.2 r m).1.symm.trans (b.2 r m).1)

theorem extend_common_iff {rs : List R} (extra : List R) {ask : R → Option V}
    {routes : R → List (List W)} {live : W → Prop} {v : V}
    (old : CommonAnswer rs ask routes live v) :
    CommonAnswer (rs ++ extra) ask routes live v ↔
      ∀ r ∈ extra, ask r = some v ∧ Supported routes live r := by
  constructor
  · intro h r hr
    exact h.2 r (List.mem_append.mpr (Or.inr hr))
  · intro add
    refine ⟨?_, ?_⟩
    · intro empty
      exact old.1 (List.append_eq_nil_iff.mp empty).1
    · intro r hr
      exact (List.mem_append.mp hr).elim (old.2 r) (add r)

theorem support_mono {routes : R → List (List W)} {small large : W → Prop}
    (incl : ∀ w, small w → large w) {r : R}
    (ok : Supported routes small r) : Supported routes large r := by
  obtain ⟨p,hp,ne,allLive⟩ := ok
  exact ⟨p,hp,ne,fun w hw => incl w (allLive w hw)⟩

theorem withdrawal_cannot_create_common {rs : List R} {ask : R → Option V}
    {routes : R → List (List W)} {before after : W → Prop} {v : V}
    (withdraw : ∀ w, after w → before w)
    (remains : CommonAnswer rs ask routes after v) :
    CommonAnswer rs ask routes before v := by
  refine ⟨remains.1, ?_⟩
  intro r hr
  exact ⟨(remains.2 r hr).1, support_mono withdraw (remains.2 r hr).2⟩

theorem preserve_common_iff {rs : List R} {ask : R → Option V}
    {routes : R → List (List W)} {before : W → Prop} (after : W → Prop) {v : V}
    (old : CommonAnswer rs ask routes before v) :
    CommonAnswer rs ask routes after v ↔ ∀ r ∈ rs, Supported routes after r := by
  constructor
  · exact fun h r hr => (h.2 r hr).2
  · exact fun h => ⟨old.1, fun r hr => ⟨(old.2 r hr).1,h r hr⟩⟩

theorem unknown_prevents_common {rs : List R} {ask : R → Option V}
    (routes : R → List (List W)) (live : W → Prop) (v : V)
    {r : R} (mem : r ∈ rs) (missing : ask r = none) :
    ¬ CommonAnswer rs ask routes live v := by
  intro ok
  have bad := (ok.2 r mem).1
  rw [missing] at bad
  cases bad

theorem disagreement_prevents_common {rs : List R} {ask : R → Option V}
    (routes : R → List (List W)) (live : W → Prop) (v : V)
    {a b : R} (ha : a ∈ rs) (hb : b ∈ rs) (different : ask a ≠ ask b) :
    ¬ CommonAnswer rs ask routes live v := by
  intro ok
  exact different ((ok.2 a ha).1.trans (ok.2 b hb).1.symm)

end Shared

#print axioms common_unique
#print axioms extend_common_iff
#print axioms withdrawal_cannot_create_common
#print axioms preserve_common_iff
#print axioms unknown_prevents_common
#print axioms disagreement_prevents_common

#print axioms repair_iff
#print axioms minimal_profile
#print axioms coverage_iff
#print axioms sufficiency_iff
#print axioms history_inverse
#print axioms lift_to_family

/-! Awzan v15. Ordered evidence and taxonomic equivalence are different
relations. Each contact index is relative to the installed SLGE permutation. -/
namespace Awzan
set_option maxRecDepth 50000
set_option maxHeartbeats 4000000

def baseOf (g : Nat) : Nat :=
  [0,3,5,7,8,9,12,13,14,15,16,19,22,25,26].getD g 29

def contact (a : Atom) : Nat × Nat × Nat :=
  let c := Law.toSlge a.val / 4
  let g := Law.group c
  (g, c - baseOf g, a.val % 4)

def projectBack (p : Nat × Nat × Nat) : Nat :=
  Law.fromSlge (4 * (baseOf p.1 + p.2.1) + p.2.2)

theorem contact_roundtrip : ∀ a : Atom,
    (contact a).1 < 15 ∧ (contact a).2.1 < 3 ∧
    (contact a).2.2 < 4 ∧ projectBack (contact a) = a.val := by
  decide +kernel

theorem contact_injective {a b : Atom} (e : contact a = contact b) : a = b := by
  apply Fin.ext
  exact (contact_roundtrip a).2.2.2.symm.trans
    ((congrArg projectBack e).trans (contact_roundtrip b).2.2.2)

theorem rank_needed : ∃ a b : Atom, a ≠ b ∧
    (contact a).1 = (contact b).1 ∧ (contact a).2.2 = (contact b).2.2 := by
  exact ⟨4, 92, by decide +kernel⟩

theorem width : 2 ^ 6 < 116 ∧ 116 ≤ 2 ^ 7 ∧ 2 ^ 7 - 116 = 12 := by decide

/-- Each new question refines the previous profile. -/
def refine {X G F : Type} (genus : X → G) (feature : X → F) (x : X) :=
  (genus x, feature x)

theorem refinement_iff {X G F : Type} (g : X → G) (f : X → F) (x y : X) :
    refine g f x = refine g f y ↔ g x = g y ∧ f x = f y := by
  constructor
  · intro h
    exact ⟨congrArg Prod.fst h, congrArg Prod.snd h⟩
  · rintro ⟨a,b⟩
    simp only [refine, a, b]

/-- The tree retains ordered children and each local rule. -/
inductive Chain (A : Type) where
  | leaf (item : A)
  | pair (rule : Nat) (left right : Chain A)

def fold : Chain Witness → Chain Packed
  | .leaf a => .leaf (pack a)
  | .pair r x y => .pair r (fold x) (fold y)

def expand : Chain Packed → Chain Witness
  | .leaf a => .leaf (unpack a)
  | .pair r x y => .pair r (expand x) (expand y)

theorem expand_fold (t : Chain Witness) : expand (fold t) = t := by
  induction t with
  | leaf a => simp only [fold, expand, pack_inverse]
  | pair r x y l h => simp only [fold, expand, l, h]

theorem fold_expand (t : Chain Packed) : fold (expand t) = t := by
  induction t with
  | leaf a => simp only [fold, expand, unpack_inverse]
  | pair r x y l h => simp only [fold, expand, l, h]

def requiresAt (leafOK : Witness → Prop) (enabled : Nat → Prop) :
    Chain Witness → Prop
  | .leaf a => leafOK a
  | .pair r x y => enabled r ∧ requiresAt leafOK enabled x ∧ requiresAt leafOK enabled y

def observations : Chain Witness → List Witness
  | .leaf a => [a]
  | .pair _ x y => observations x ++ observations y

def rules : Chain Witness → List Nat
  | .leaf _ => []
  | .pair r x y => r :: (rules x ++ rules y)

theorem all_premises (leafOK : Witness → Prop) (enabled : Nat → Prop)
    (t : Chain Witness) :
    requiresAt leafOK enabled t ↔
      (∀ a ∈ observations t, leafOK a) ∧ (∀ r ∈ rules t, enabled r) := by
  induction t with
  | leaf a => simp [requiresAt, observations, rules]
  | pair r x y l h =>
    simp only [requiresAt, l, h, observations, rules, List.mem_append, List.mem_cons]
    constructor
    · rintro ⟨hr, ⟨xl, xr⟩, ⟨yl, yr⟩⟩
      refine ⟨?_, ?_⟩
      · intro a ha
        exact ha.elim (xl a) (yl a)
      · intro b hb
        rcases hb with e | bx | byy
        · exact e.symm ▸ hr
        · exact xr b bx
        · exact yr b byy
    · rintro ⟨ho, hg⟩
      exact ⟨hg r (.inl rfl),
        ⟨fun a ha => ho a (.inl ha), fun b hb => hg b (.inr (.inl hb))⟩,
        ⟨fun a ha => ho a (.inr ha), fun b hb => hg b (.inr (.inr hb))⟩⟩

/-- The role, root and exact spelling have to be about one occurrence. -/
def boundAt {I : Type} (live spelling root role : I → Prop) : Prop :=
  ∃ i, live i ∧ spelling i ∧ root i ∧ role i

theorem lost_bridge {I : Type} (live spelling root role : I → Prop)
    (split : ∀ i, spelling i → root i → role i → ¬ live i) :
    ¬ boundAt live spelling root role := by
  rintro ⟨i, h, s, r, a⟩
  exact split i s r a h

theorem separate_witnesses_insufficient :
    (∃ i : Bool, i = true) ∧ (∃ i : Bool, i = false) ∧
    ¬ boundAt (fun _ : Bool => True) (fun _ => True)
          (fun i => i = true) (fun i => i = false) := by
  refine ⟨⟨true, rfl⟩, ⟨false, rfl⟩, ?_⟩
  rintro ⟨i, _, _, p, q⟩
  exact Bool.noConfusion (p.symm.trans q)

#print axioms contact_roundtrip
#print axioms contact_injective
#print axioms rank_needed
#print axioms width
#print axioms refinement_iff
#print axioms expand_fold
#print axioms fold_expand
#print axioms all_premises
#print axioms lost_bridge
#print axioms separate_witnesses_insufficient
end Awzan

namespace Awzan
set_option maxRecDepth 50000
set_option maxHeartbeats 4000000

/- Categorical transcription of Sibawayhi, Kitab IV, pp. 434–435 and
the preceding enumeration (source_evidence/sibawayhi.txt, 21222–21253).
Order is Law.fromSlgeCarrier. The eight flow groups, in order, are
ءقكجطتدب / هغخحشصضزسظثذف / ع / ل / نم / ر / وي / ا.
This proves distinctions within this transcription. -/
structure TraitProfile where
  place : Nat
  hams : Nat
  flow : Nat
  itbaq : Nat
  deriving DecidableEq

def traits (k : Nat) : TraitProfile :=
  let c := Law.toSlgeCarrier.getD k 29
  let h : List Nat := [0,1,0,0,1,0,1,0,1,0,1,0,0,0,0,0,0,0,1,0,1,1,0,0,1,1,0,0,0]
  let f : List Nat := [0,1,7,2,1,1,1,0,0,0,1,6,1,3,4,5,0,0,0,1,1,1,1,1,1,1,0,4,6]
  let t : List Nat := [0,0,0,0,0,0,0,0,0,0,0,0,1,0,0,0,1,0,0,0,0,1,1,0,0,0,0,0,0]
  ⟨Law.group c, h.getD c 2, f.getD c 8, t.getD c 2⟩

/-- Partial model inverse, specified only on the image of traits. -/
def recoverCarrier (p : TraitProfile) : Nat :=
  let slot := match p.place with
    | 0 | 5 => if p.flow = 0 then 0 else if p.flow = 1 then 1 else 2
    | 1 | 2 => p.hams
    | 10 | 12 => if p.itbaq = 1 then 0 else 1 + p.hams
    | 11 => p.hams + p.itbaq
    | 14 => if p.flow = 0 then 0 else if p.flow = 4 then 1 else 2
    | _ => 0
  Law.fromSlgeCarrier.getD (baseOf p.place + slot) 29

theorem recover_letters : ∀ k : Fin 29, recoverCarrier (traits k.val) = k.val := by
  decide +kernel

def signatureOf (a : Atom) : TraitProfile × Nat := (traits (a.val / 4), a.val % 4)

def restoreCell (s : TraitProfile × Nat) : Nat := 4 * recoverCarrier s.1 + s.2

theorem recover_cells : ∀ a : Atom, restoreCell (signatureOf a) = a.val := by
  decide +kernel

theorem signature_injective {a b : Atom} (e : signatureOf a = signatureOf b) : a = b := by
  apply Fin.ext
  exact (recover_cells a).symm.trans ((congrArg restoreCell e).trans (recover_cells b))

/-- Remove a question from the fixed inventory by replacing its value with a constant. -/
def omitTrait (i : Fin 5) (a : Atom) : TraitProfile × Nat :=
  let s := signatureOf a
  (⟨if i.val = 0 then 0 else s.1.place, if i.val = 1 then 0 else s.1.hams,
    if i.val = 2 then 0 else s.1.flow, if i.val = 3 then 0 else s.1.itbaq⟩,
   if i.val = 4 then 0 else s.2)

/-- بَ جَ / تَ دَ / بَ مَ / طَ دَ / بَ بُ in NABT order. -/
def lossPair (i : Fin 5) : Atom × Atom :=
  ([(4,16),(8,28),(4,92),(60,28),(4,5)] : List (Atom × Atom)).getD i.val (0,0)

theorem each_trait_needed : ∀ i : Fin 5,
    (lossPair i).1 ≠ (lossPair i).2 ∧
    omitTrait i (lossPair i).1 = omitTrait i (lossPair i).2 := by
  decide +kernel

#print axioms recover_letters
#print axioms recover_cells
#print axioms signature_injective
#print axioms each_trait_needed
end Awzan

end Nabt.FiberTransfer
