import Std
import Lean.Data.Json

/-!
The open tape mirrors the three block tags used by fiber116_open.encode.
Only the 116 fully specified cells lie in Fin 116. The table is the ordered
nabt.a116.v1 table. A missing movement is preserved, never guessed.
These theorems concern finite sequences of Unicode scalars. The bounded
runtime, lexical attestation and a complete Arabic parser are separate.
-/
namespace OpenBounds

def carriers : List Char := ['ا', 'ب', 'ت', 'ث', 'ج', 'ح', 'خ', 'د', 'ذ', 'ر', 'ز', 'س', 'ش', 'ص', 'ض', 'ط', 'ظ', 'ع', 'غ', 'ف', 'ق', 'ك', 'ل', 'م', 'ن', 'ه', 'و', 'ي', 'ء']
def marks : List Char := ['َ', 'ُ', 'ِ', 'ْ']

theorem registry :
    carriers.length = 29 ∧ marks.length = 4 ∧ carriers.Nodup ∧ marks.Nodup := by decide

def lookup (table : List Char) (c : Char) : Option (Fin table.length) :=
  if h : table.idxOf c < table.length then some ⟨_, h⟩ else none

theorem lookup_sound (table : List Char) (c : Char) (i : Fin table.length)
    (h : lookup table c = some i) : table.get i = c := by
  unfold lookup at h
  split at h
  · rename_i ht
    cases h
    exact List.getElem_idxOf ht
  · contradiction

theorem lookup_complete (table : List Char) (h : table.Nodup) (i : Fin table.length) :
    lookup table (table.get i) = some i := by
  simp only [lookup, List.get_eq_getElem, h.idxOf_getElem i.val i.isLt]
  split
  · rfl
  · exact False.elim ((show ¬ i.val < table.length from by assumption) i.isLt)

inductive Block where
  | cell (n : Fin 116)
  | mask (base : Fin 29)
  | scalar (literal : Char)
  deriving DecidableEq

def pack (c : Fin 29) (v : Fin 4) : Fin 116 :=
  ⟨c.val*4 + v.val, by omega⟩

def carrier (a : Fin 116) : Fin 29 := ⟨a.val / 4, by omega⟩
def mark (a : Fin 116) : Fin 4 := ⟨a.val % 4, by omega⟩

theorem unpack (c : Fin 29) (v : Fin 4) :
    carrier (pack c v) = c ∧ mark (pack c v) = v := by
  constructor <;> apply Fin.ext <;> simp only [carrier, mark, pack] <;> omega

def single (c : Char) : Block :=
  match lookup carriers c with
  | some i => .mask i
  | none => .scalar c

def encode : List Char → List Block
  | [] => []
  | [x] => [single x]
  | x :: y :: zs =>
      match lookup carriers x, lookup marks y with
      | some c, some v => .cell (pack c v) :: encode zs
      | _, _ => single x :: encode (y :: zs)

def render : Block → List Char
  | .cell a => [carriers.get (carrier a), marks.get (mark a)]
  | .mask i => [carriers.get i]
  | .scalar c => [c]

def decode (t : List Block) : List Char := t.flatMap render

theorem render_single (c : Char) : render (single c) = [c] := by
  unfold single
  cases h : lookup carriers c with
  | none => rfl
  | some i => exact congrArg (fun x => [x]) (lookup_sound carriers c i h)

theorem exact_cell (c : Fin 29) (v : Fin 4) :
    encode [carriers.get c, marks.get v] = [.cell (pack c v)] := by
  have a := lookup_complete carriers registry.2.2.1 c
  have b := lookup_complete marks registry.2.2.2 v
  simp [encode, a, b]

theorem bare_mask (c : Fin 29) : encode [carriers.get c] = [.mask c] := by
  have a := lookup_complete carriers registry.2.2.1 c
  simp [encode, single, a]

theorem decode_encode : ∀ xs : List Char, decode (encode xs) = xs
  | [] => rfl
  | [x] => by simp [encode, decode, render_single]
  | x :: y :: zs => by
      have short := decode_encode zs
      have long := decode_encode (y :: zs)
      rw [encode]
      cases a : lookup carriers x <;> cases b : lookup marks y <;>
        simp only [decode, List.flatMap_cons, render_single, List.cons_append,
                   List.nil_append] at short long ⊢ <;> try rw [long]
      rename_i c v
      have u := unpack c v
      simp [render, u.1, u.2, short]
      exact ⟨lookup_sound _ _ _ a, lookup_sound _ _ _ b⟩

theorem string_roundtrip (s : String) :
    String.ofList (decode (encode s.toList)) = s := by
  rw [decode_encode, String.ofList_toList]

theorem distinguish {xs ys : List Char} (h : xs ≠ ys) : encode xs ≠ encode ys := by
  intro e
  exact h (by simpa only [decode_encode] using congrArg decode e)

def Canonical (t : List Block) : Prop := encode (decode t) = t

theorem canonical_iff (t : List Block) : Canonical t ↔ ∃ xs, encode xs = t := by
  constructor
  · exact fun h => ⟨decode t, h⟩
  · rintro ⟨xs, rfl⟩
    simp [Canonical, decode_encode]

/-! A reversible carrier preserves its input. The question asked of a
projection may require distinctions absent from the input itself. -/
def Fits {W X Y : Type} (see : W → X) (answer : W → Y) (x : X) (y : Y) : Prop :=
  ∃ w, see w = x ∧ answer w = y

theorem exact_answers_iff {W X Y : Type} (see : W → X) (answer : W → Y) :
    (∀ w y, Fits see answer (see w) y ↔ y = answer w) ↔
      ∀ u v, see u = see v → answer u = answer v := by
  constructor
  · intro h u v e
    exact (h v _).mp ⟨u, e, rfl⟩
  · intro h w y
    constructor
    · rintro ⟨u, e, rfl⟩
      exact h u w e
    · rintro rfl
      exact ⟨w, rfl, rfl⟩

def erase (s : String) : List Char :=
  s.toList.filter (fun c => !(marks.contains c || c == 'ٌ'))

theorem erased_collision :
    erase "عَلَمٌ" = "علم".toList ∧ erase "عِلْمٌ" = "علم".toList ∧
    encode "عَلَمٌ".toList ≠ encode "عِلْمٌ".toList := by
  refine ⟨by decide, by decide, distinguish ?_⟩
  decide

/-- The readings and their distinct answers are given in this example.
A set of alternatives, a deferral or an extra witness remains possible. -/
theorem no_unique_answer {Y : Type} {flag knowledge : Y} (neq : flag ≠ knowledge) :
    ¬ ∃ f : List Block → Y,
      f (encode (erase "عَلَمٌ")) = flag ∧ f (encode (erase "عِلْمٌ")) = knowledge := by
  rintro ⟨f, a, b⟩
  rw [erased_collision.1] at a
  rw [erased_collision.2.1] at b
  exact neq (a.symm.trans b)

/-! An unknown alternative is allowed in the hypothesis space. The existence
of these two abstract completions is not a claim that any unlisted human
motive was observed. A setting where coverage transfers is stated below. -/
inductive Category (k : Nat) where
  | listed (i : Fin k)
  | outside

def Covered {k : Nat} (w : Nat → Category k) : Prop := ∀ x, ∃ i, w x = .listed i

def fresh : List Nat → Nat
  | [] => 0
  | a :: xs => max (a+1) (fresh xs)

theorem fresh_gt {i : Nat} {sample : List Nat} (h : i ∈ sample) : i < fresh sample := by
  induction sample with
  | nil => contradiction
  | cons x xs ih =>
    rw [fresh]
    rcases List.mem_cons.mp h with rfl | mem
    · exact Nat.lt_of_lt_of_le (Nat.lt_succ_self _) (Nat.le_max_left _ _)
    · exact Nat.lt_of_lt_of_le (ih mem) (Nat.le_max_right _ _)

theorem indistinguishable_worlds {k : Nat} (sample : List Nat) (labels : Nat → Fin k) :
    ∃ u v : Nat → Category k,
      (∀ x ∈ sample, u x = .listed (labels x) ∧ v x = u x) ∧
      Covered u ∧ ¬ Covered v ∧ v (fresh sample) = .outside := by
  let u : Nat → Category k := fun i => .listed (labels i)
  let v := fun i => if i = fresh sample then Category.outside else u i
  refine ⟨u, v, ?_, fun i => ⟨labels i, rfl⟩, ?_, by simp [v]⟩
  · intro x mem
    exact ⟨rfl, by simp [v, Nat.ne_of_lt (fresh_gt mem)]⟩
  · intro universal
    obtain ⟨i,hi⟩ := universal (fresh sample)
    simp [v] at hi

theorem four_labels_do_not_certify (sample : List Nat) (labels : Nat → Fin 4) :
    ¬ ∀ w : Nat → Category 4, (∀ x ∈ sample, w x = .listed (labels x)) → Covered w := by
  intro certify
  obtain ⟨u,v,same,_,no,_⟩ := indistinguishable_worlds sample labels
  exact no (certify v (fun x h => (same x h).2.trans (same x h).1))

theorem transfer_from_representatives {W : Type} {k : Nat}
    (sample : List W) (w : W → Category k) (rel : W → W → Prop)
    (adequate : ∀ x, ∃ y ∈ sample, rel x y)
    (invariant : ∀ x y, rel x y → w x = w y)
    (seen : ∀ y ∈ sample, ∃ i, w y = .listed i) :
    ∀ x, ∃ i, w x = .listed i := by
  intro x
  obtain ⟨y,mem,h⟩ := adequate x
  obtain ⟨i,hi⟩ := seen y mem
  exact ⟨i, (invariant x y h).trans hi⟩

/-- Four attention matrices, three feedforward matrices, two RMSNorm scales
per block; separate embeddings and vocabulary head, and one final RMSNorm.
The pinned tensor headers and the runtime pass are checked outside Lean. -/
def perBlock (d h : Nat) := 4*d*d + 3*d*h + 2*d
def parameters (blocks d h vocab : Nat) :=
  blocks * perBlock d h + 2*vocab*d + d

theorem parameter_count :
    perBlock 4096 11008 = 202383360 ∧
    parameters 32 4096 11008 64000 = 7000559616 ∧
    32 * (4 + 3 + 2) + 3 = 291 := by decide

/-- If a vocabulary item is absent in the minibatch then its embedding
does not take part in the gather. Any change off the read set is invisible
to a downstream loss depending on the embedding only through this gather. -/
theorem unobserved_embedding {I X Y : Type} (ids : List I)
    (b b' : I → X) (loss : List X → Y)
    (agree : ∀ i ∈ ids, b i = b' i) :
    loss (ids.map b) = loss (ids.map b') := by
  apply congrArg loss
  exact List.map_congr_left agree

open Lean in
def wire : Block → Json
  | .cell n => .arr #[.str "cell", toJson n.val]
  | .mask i => .arr #[.str "mask", toJson (i.val * 4)]
  | .scalar c => .arr #[.str "scalar", toJson c.toNat]

def examples : List String :=
  (carriers.flatMap fun c => marks.map fun m => String.ofList [c,m]) ++
  (carriers.map fun c => String.ofList [c]) ++
  ["", "أكل", "شَكْلٌ", "عَلَمٌ", "عِلْمٌ", "علم", "قَالَتْ هِنْدٌ «أَشْرَبُ»",
   "يُؤَلِّفُ ۳ مَقَالَاتٍ", "تَُ", "ماء  \n🙂", "عـربي", "لا", "ﷲ"]

open Lean in
def exampleJson (s : String) : Json :=
  let t := encode s.toList
  .arr #[.str s, .arr (t.map wire).toArray, .str (String.ofList (decode t))]

end OpenBounds

#print axioms OpenBounds.registry
#print axioms OpenBounds.lookup_sound
#print axioms OpenBounds.lookup_complete
#print axioms OpenBounds.unpack
#print axioms OpenBounds.render_single
#print axioms OpenBounds.exact_cell
#print axioms OpenBounds.bare_mask
#print axioms OpenBounds.decode_encode
#print axioms OpenBounds.string_roundtrip
#print axioms OpenBounds.distinguish
#print axioms OpenBounds.canonical_iff
#print axioms OpenBounds.exact_answers_iff
#print axioms OpenBounds.erased_collision
#print axioms OpenBounds.no_unique_answer
#print axioms OpenBounds.fresh_gt
#print axioms OpenBounds.indistinguishable_worlds
#print axioms OpenBounds.four_labels_do_not_certify
#print axioms OpenBounds.transfer_from_representatives
#print axioms OpenBounds.parameter_count
#print axioms OpenBounds.unobserved_embedding

def main : IO Unit := do
  IO.println (Lean.Json.arr (OpenBounds.examples.map OpenBounds.exampleJson).toArray).compress
