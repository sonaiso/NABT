import Nabt.Sequence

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

#print axioms repair_iff
#print axioms minimal_profile
#print axioms coverage_iff
#print axioms sufficiency_iff
#print axioms history_inverse
#print axioms lift_to_family

end Nabt.FiberTransfer
