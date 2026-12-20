import Nabt.Sequence

/- Written identity for arbitrary Unicode scalar lists. Diagnostic digits use
   the installed sequence algebra in a separate domain. No pronunciation,
   semantic profile, or assent is derived from the success of this codec. -/
namespace Nabt.Written
set_option autoImplicit false

def tag := "nabt.written-unicode116.v1"

theorem scalar_bound (c : Char) : c.toNat < 1114112 := by
  have h : c.toNat.isValidChar := c.valid
  unfold Nat.isValidChar at h
  omega

theorem three_digits_suffice : 116^2 < 1114112 - 2048 ∧ 1114112 ≤ 116^3 := by
  decide

def high (c : Char) : Atom := ⟨c.toNat / 13456, by have := scalar_bound c; omega⟩
def mid (c : Char) : Atom := ⟨c.toNat / 116 % 116, Nat.mod_lt _ (by decide)⟩
def low (c : Char) : Atom := ⟨c.toNat % 116, Nat.mod_lt _ (by decide)⟩
def value (a b c : Atom) : Nat := (a.val * 116 + b.val) * 116 + c.val

theorem value_char (c : Char) : value (high c) (mid c) (low c) = c.toNat := by
  simp only [value, high, mid, low]
  omega

def encode : List Char → List Atom
  | [] => []
  | c :: xs => high c :: mid c :: low c :: encode xs

def decode : List Atom → Option (List Char)
  | [] => some []
  | a :: b :: c :: xs =>
    let n := value a b c
    if n.isValidChar then (decode xs).map (Char.ofNat n :: ·) else none
  | _ => none

theorem encode_length (xs : List Char) : (encode xs).length = 3 * xs.length := by
  induction xs with
  | nil => rfl
  | cons c xs ih => simp only [encode, List.length_cons, ih]; omega

theorem encode_append (xs ys : List Char) : encode (xs ++ ys) = encode xs ++ encode ys := by
  induction xs with
  | nil => rfl
  | cons c xs ih => simp [encode, ih]

theorem decode_encode (xs : List Char) : decode (encode xs) = some xs := by
  induction xs with
  | nil => rfl
  | cons c xs ih =>
    have h : c.toNat.isValidChar := c.valid
    simp [encode, decode, value_char, h, Char.ofNat_toNat, ih]

theorem encode_injective {xs ys : List Char} (h : encode xs = encode ys) : xs = ys := by
  have d := congrArg decode h
  simpa only [decode_encode,Option.some.injEq] using d

theorem scalar_exact (n : Nat) (h : n.isValidChar) : (Char.ofNat n).toNat = n := by
  simp [Char.ofNat, Char.toNat, Char.ofNatAux, h]

theorem triple_unique (a b c : Atom) (h : (value a b c).isValidChar) :
    high (Char.ofNat (value a b c)) = a ∧
    mid (Char.ofNat (value a b c)) = b ∧
    low (Char.ofNat (value a b c)) = c := by
  have := a.isLt
  have := b.isLt
  have := c.isLt
  simp only [Fin.ext_iff, high, mid, low, scalar_exact _ h]
  unfold value
  omega

theorem encode_decode {ds : List Atom} {cs : List Char} (ok : decode ds = some cs) :
    encode cs = ds := by
  induction ds using decode.induct generalizing cs with
  | case1 =>
    simp only [decode, Option.some.injEq] at ok
    subst cs
    rfl
  | case2 a b c rest _ valid ih =>
    change (value a b c).isValidChar at valid
    simp only [decode, ite_eq_left valid, Option.map_eq_some_iff] at ok
    obtain ⟨tail, good, rfl⟩ := ok
    obtain ⟨hi, mi, lo⟩ := triple_unique a b c valid
    simp only [encode, hi, mi, lo, ih good]
  | case3 a b c rest _ invalid =>
    change ¬ (value a b c).isValidChar at invalid
    simp only [decode, ite_eq_right invalid, reduceCtorEq] at ok
  | case4 ds h₀ h₃ =>
    match ds with
    | [] => exact (h₀ rfl).elim
    | [_] | [_, _] => contradiction
    | a :: b :: c :: rest => exact (h₃ a b c rest rfl).elim

theorem encoded_iff {ds : List Atom} {cs : List Char} :
    decode ds = some cs ↔ encode cs = ds := by
  constructor
  · exact encode_decode
  · rintro rfl
    exact decode_encode cs

/-- The installed bijective base-116 address preserves leading zero digits. -/
def address (cs : List Char) : Nat := Sequence.encode (encode cs)
def unpack (n : Nat) : Option (List Char) := decode (Sequence.decode n)

theorem unpack_address (cs : List Char) : unpack (address cs) = some cs := by
  simp only [unpack, address, Sequence.decode_encode, decode_encode]

theorem address_injective {xs ys : List Char} (h : address xs = address ys) : xs = ys := by
  have d := congrArg unpack h
  simpa only [unpack_address, Option.some.injEq] using d

def packet (s : String) : String × List Atom := (tag, encode s.toList)

def restore (p : String × List Atom) : Option String :=
  if p.1 = tag then (decode p.2).map String.ofList else none

theorem restore_packet (s : String) : restore (packet s) = some s := by
  simp [restore, packet, decode_encode]

theorem restore_iff {s : String} {p : String × List Atom} :
    restore p = some s ↔ packet s = p := by
  constructor
  · rcases p with ⟨schema, digits⟩
    simp [restore, packet, Option.map_eq_some_iff]
    intro hs cs hc eq
    subst s
    exact ⟨hs.symm, by simpa using encode_decode hc⟩
  · rintro rfl
    exact restore_packet s


/-- Keys include the source revision and occurrence. The same spelling may
    be assigned multiple target readings and may recur in a single work. -/
structure Entry where
  work : String
  revision : String
  ordinal : Nat
  spelling : String
  reading : String
  deriving DecidableEq

structure Witness where
  entry : Entry
  ref : String
  deriving DecidableEq

/-- The caller supplies the evidence-checking predicate. Having a nonempty
    reference alone is insufficient. -/
def supports (check : Witness → Bool) (e : Entry) (w : Witness) : Bool :=
  decide (w.entry = e ∧ w.ref ≠ "") && check w

def gaps (check : Witness → Bool) (pool : List Witness) (book : List Entry) : List Entry :=
  book.filter fun e => !(pool.any (supports check e))

theorem coverage_iff (check : Witness → Bool) (pool : List Witness) (book : List Entry) :
    gaps check pool book = [] ↔
    ∀ e ∈ book, ∃ w ∈ pool, w.entry = e ∧ w.ref ≠ "" ∧ check w = true := by
  simp only [gaps, List.filter_eq_nil_iff, Bool.not_eq_true', Bool.not_eq_false,
    List.any_eq_true, supports, Bool.and_eq_true, decide_eq_true_eq, and_assoc]

theorem exact_count (check : Witness → Bool) (pool : List Witness) (book : List Entry) :
    (gaps check pool book).length +
      (book.filter (fun e => pool.any (supports check e))).length = book.length := by
  unfold gaps
  induction book with
  | nil => rfl
  | cons e es ih =>
    cases h : pool.any (supports check e) <;>
      simp only [List.filter_cons, h, Bool.not_true, Bool.not_false, Bool.false_eq_true,
        ↓reduceIte, List.length_cons] <;> omega

theorem append_coverage (check : Witness → Bool) (pool : List Witness) (a b : List Entry) :
    gaps check pool (a ++ b) = gaps check pool a ++ gaps check pool b := by
  simp only [gaps, List.filter_append]

theorem all_occurrences_recover (book : List Entry) :
    book.map (fun e => restore (packet e.spelling)) =
    book.map (fun e => some e.spelling) := by
  induction book with
  | nil => rfl
  | cons e es ih => rw [List.map_cons, List.map_cons, ih, restore_packet]

/-- Induction on the size of an arbitrary finite register. This exhibits an
    Arabic-script string absent from the register. It asserts no lexical
    status for the generated string. -/
def largest : List String → Nat
  | [] => 0
  | w :: ws => max w.toList.length (largest ws)

theorem length_bound {w : String} {ws : List String} (h : w ∈ ws) :
    w.toList.length ≤ largest ws := by
  induction ws with
  | nil => contradiction
  | cons x xs ih =>
    rw [largest]
    rcases List.mem_cons.mp h with h | h
    · subst w
      exact Nat.le_max_left _ _
    · exact Nat.le_trans (ih h) (Nat.le_max_right _ _)

theorem outside_finite (ws : List String) :
    ∃ s : String, s ∉ ws ∧ s.toList ≠ [] ∧ (∀ c ∈ s.toList, c = 'ب') ∧
      restore (packet s) = some s := by
  let s := String.ofList (List.replicate (largest ws + 1) 'ب')
  have h : s.toList.length = largest ws + 1 := by simp [s]
  refine ⟨s, ?_, ?_, ?_, restore_packet s⟩
  · intro mem
    have bound := length_bound mem
    omega
  · intro eq
    simp [eq] at h
  · intro c mem
    simp only [s, String.toList_ofList, List.mem_replicate] at mem
    exact mem.2

/-- No function of the diagnostic digits alone can fit two incompatible
    answers to the same question about the same written form. -/
theorem cannot_resolve {Answer : Type} {s t : String} {a b : Answer}
    (same : s = t) (different : a ≠ b) :
    ¬ ∃ f : List Atom → Answer, f (encode s.toList) = a ∧ f (encode t.toList) = b := by
  rintro ⟨f, ha, hb⟩
  subst t
  exact different (ha.symm.trans hb)

example : (encode "ء".toList).map Fin.val = [0, 13, 61] := by decide +kernel
example : decode [4, 12, 80] = none := by decide +kernel
example : decode [4, 30, 39] = none := by decide +kernel
example : decode [82, 92, 48] = none := by decide +kernel
example : decode [82, 92, 47] = some [Char.ofNat 1114111] := by decide +kernel
example : decode [0, 1] = none := by decide +kernel
example : restore ("nabt.a116.v1", encode "عَيْنٌ".toList) = none := by decide +kernel
example : packet "الصُّبْحُ" ≠ packet "الصُّبْحُ" := by decide +kernel

end Nabt.Written
