import Nabt.Sequence

/-!
Exact byte addresses and stable first-occurrence IDs for lexical evidence.
Raw is an arbitrary byte string, including empty strings and embedded zero.
Text-to-UTF-8 and source authentication remain independent checks. This layer
does not evaluate spelling, diacritics, dictionary roles or lexical licenses.
-/
namespace Nabt.LexicalFold

set_option autoImplicit false

abbrev Raw := List (Fin 256)

-- Adapt the installed Nabt.Sequence bijective-base proof to the byte alphabet.
-- A116 addresses and raw byte addresses have different types and domains.
def little : Raw → Nat
  | [] => 0
  | a :: xs => 1 + a.val + 256 * little xs

def decodeAux : Nat → Nat → Raw
  | 0, _ => []
  | fuel + 1, n =>
    if n = 0 then []
    else ⟨(n - 1) % 256, Nat.mod_lt _ (by decide)⟩ :: decodeAux fuel ((n - 1) / 256)

def encode (xs : Raw) : Nat := little xs.reverse
def decode (n : Nat) : Raw := (decodeAux n n).reverse

theorem decodeAux_little : ∀ (xs : Raw) (fuel : Nat),
    little xs ≤ fuel → decodeAux fuel (little xs) = xs
  | [], fuel, _ => by cases fuel <;> simp [little, decodeAux]
  | a :: xs, fuel, hf => by
    have hfpos : 0 < fuel := by simp only [little] at hf; omega
    obtain ⟨f, rfl⟩ : ∃ f, fuel = f + 1 := ⟨fuel - 1, by omega⟩
    have hne : little (a :: xs) ≠ 0 := by simp [little]
    have hr : (little (a :: xs) - 1) % 256 = a.val := by
      simp only [little]
      have := a.isLt
      omega
    have hq : (little (a :: xs) - 1) / 256 = little xs := by
      simp only [little]
      have := a.isLt
      omega
    have ht : little xs ≤ f := by simp only [little] at hf; omega
    simp only [decodeAux, hne, ↓reduceIte, hq]
    rw [decodeAux_little xs f ht]
    congr 1
    apply Fin.ext
    exact hr

theorem decode_encode (xs : Raw) : decode (encode xs) = xs := by
  simp only [decode, encode, decodeAux_little _ _ (Nat.le_refl _), List.reverse_reverse]

theorem encode_injective : Function.Injective encode := by
  intro x y h
  have := congrArg decode h
  simpa only [decode_encode] using this

theorem little_decodeAux : ∀ (fuel n : Nat),
    n ≤ fuel → little (decodeAux fuel n) = n
  | 0, n, h => by
    have hn : n = 0 := by omega
    subst n
    rfl
  | fuel + 1, n, h => by
    by_cases hn : n = 0
    · simp [decodeAux, hn, little]
    · have hq : (n - 1) / 256 ≤ fuel := by omega
      simp only [decodeAux, hn, ↓reduceIte, little]
      rw [little_decodeAux fuel ((n - 1) / 256) hq]
      omega

theorem encode_decode (n : Nat) : encode (decode n) = n := by
  simp only [encode, decode, List.reverse_reverse, little_decodeAux _ _ (Nat.le_refl _)]

theorem encode_surjective : Function.Surjective encode :=
  fun n => ⟨decode n, encode_decode n⟩

theorem codec_bijective : Function.Injective encode ∧ Function.Surjective encode :=
  ⟨encode_injective, encode_surjective⟩

theorem little_append (xs ys : Raw) :
    little (xs ++ ys) = little xs + 256 ^ xs.length * little ys := by
  induction xs with
  | nil => simp [little]
  | cons a xs ih =>
    simp only [List.cons_append, little, ih, List.length_cons, Nat.pow_succ,
      Nat.mul_add, Nat.add_assoc]
    ac_rfl

theorem encode_append (xs ys : Raw) :
    encode (xs ++ ys) = 256 ^ ys.length * encode xs + encode ys := by
  simp only [encode, List.reverse_append, little_append, List.length_reverse]
  omega

theorem encode_singleton (a : Fin 256) : encode [a] = a.val + 1 := by
  simp [encode, little, Nat.add_comm]

theorem encode_push (xs : Raw) (a : Fin 256) :
    encode (xs ++ [a]) = 256 * encode xs + a.val + 1 := by
  rw [encode_append, encode_singleton]
  simp [Nat.add_assoc]

/-- A repeated exact byte string reuses its row. No normalization is applied. -/
def store (d : List Raw) (x : Raw) : List Raw :=
  if x ∈ d then d else d ++ [x]

def grow : List Raw → List Raw → List Raw
  | d, [] => d
  | d, x :: xs => grow (store d x) xs

def dictionary (xs : List Raw) : List Raw := grow [] xs

private theorem store_mem (d : List Raw) (x y : Raw) :
    y ∈ store d x ↔ y ∈ d ∨ y = x := by
  unfold store
  split
  · rename_i present
    constructor
    · exact Or.inl
    · rintro (h | rfl)
      · exact h
      · exact present
  · simp

private theorem grow_mem (d xs : List Raw) (y : Raw) :
    y ∈ grow d xs ↔ y ∈ d ∨ y ∈ xs := by
  induction xs generalizing d with
  | nil => simp [grow]
  | cons x xs ih => rw [grow, ih, store_mem, List.mem_cons, or_assoc]

theorem dictionary_mem (xs : List Raw) (x : Raw) : x ∈ dictionary xs ↔ x ∈ xs := by
  simp [dictionary, grow_mem]

theorem grow_append (d xs ys : List Raw) :
    grow d (xs ++ ys) = grow (grow d xs) ys := by
  induction xs generalizing d with
  | nil => rfl
  | cons x xs ih => exact ih (store d x)

theorem dictionary_push (xs : List Raw) (x : Raw) :
    dictionary (xs ++ [x]) = store (dictionary xs) x := by
  simp only [dictionary, grow_append, grow]

private theorem grow_prefix (d xs : List Raw) :
    ∃ tail, grow d xs = d ++ tail := by
  induction xs generalizing d with
  | nil => exact ⟨[], (List.append_nil d).symm⟩
  | cons x xs ih =>
    obtain ⟨tail, eq⟩ := ih (store d x)
    rw [grow, eq]
    unfold store
    split
    · exact ⟨tail, rfl⟩
    · exact ⟨[x] ++ tail, List.append_assoc d [x] tail⟩

private theorem fresh_append (d : List Raw) (x : Raw)
    (unique : d.Nodup) (fresh : x ∉ d) : (d ++ [x]).Nodup := by
  apply List.nodup_append.mpr
  refine ⟨unique, by simp, ?_⟩
  intro a ha b hb same
  have eq : a = x := same.trans (List.mem_singleton.mp hb)
  exact fresh (eq ▸ ha)

private theorem grow_unique (d xs : List Raw) (unique : d.Nodup) :
    (grow d xs).Nodup := by
  induction xs generalizing d with
  | nil => exact unique
  | cons x xs ih =>
    apply ih (store d x)
    unfold store
    split
    · exact unique
    · exact fresh_append d x unique (by assumption)

theorem dictionary_unique (xs : List Raw) : (dictionary xs).Nodup :=
  grow_unique [] xs (by simp)

/-- Occurrence order and multiplicity are retained in the reference stream.
An absent key has index d.length and therefore fails restoration. -/
def indices (d xs : List Raw) : List Nat := xs.map (fun x => d.idxOf x)

def restore (d : List Raw) : List Nat → Option (List Raw)
  | [] => some []
  | i :: ids => (d[i]?).bind fun x => (restore d ids).map (fun tail => x :: tail)

private theorem lookup_mem (d : List Raw) (x : Raw) (h : x ∈ d) :
    d[d.idxOf x]? = some x := by
  apply List.getElem?_eq_some_iff.mpr
  exact ⟨List.idxOf_lt_length_of_mem h, List.getElem_idxOf _⟩

theorem prior_codes_stable (xs ys : List Raw) (x : Raw) (h : x ∈ xs) :
    (dictionary (xs ++ ys)).idxOf x = (dictionary xs).idxOf x := by
  have pref : ∃ tail, dictionary (xs ++ ys) = dictionary xs ++ tail := by
    unfold dictionary
    rw [grow_append]
    exact grow_prefix _ _
  obtain ⟨tail, eq⟩ := pref
  have present := (dictionary_mem xs x).mpr h
  rw [eq, List.idxOf_append, ite_eq_left present]

theorem indices_append (d xs ys : List Raw) :
    indices d (xs ++ ys) = indices d xs ++ indices d ys := by
  simp only [indices, List.map_append]

theorem restore_known (d xs : List Raw) (included : ∀ x ∈ xs, x ∈ d) :
    restore d (indices d xs) = some xs := by
  unfold indices
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    have h := included x (List.mem_cons_self ..)
    have t := ih (fun y hy => included y (List.mem_cons_of_mem _ hy))
    simp [restore, lookup_mem d x h, t]

theorem restore_dictionary (xs : List Raw) :
    restore (dictionary xs) (indices (dictionary xs) xs) = some xs :=
  restore_known _ _ (fun x h => (dictionary_mem xs x).mpr h)

/-- Minimal number of distinct full-payload rows among exact lookup tables.
This is not a claim about optimal bit length or cross-row compression. -/
theorem dictionary_minimal (xs d : List Raw) (included : ∀ x ∈ xs, x ∈ d) :
    (dictionary xs).length ≤ d.length :=
  (dictionary_unique xs).length_le_of_subset
    (fun {x} h => included x ((dictionary_mem xs x).mp h))

private theorem restored_are_rows (d : List Raw) (ids : List Nat) (xs : List Raw)
    (h : restore d ids = some xs) : ∀ x ∈ xs, x ∈ d := by
  induction ids generalizing xs with
  | nil =>
    have nilEq : [] = xs := Option.some.inj h
    subst xs
    simp
  | cons i ids ih =>
    cases first : d[i]? with
    | none => simp [restore, first] at h
    | some a =>
      obtain ⟨hi, ha⟩ := List.getElem?_eq_some_iff.mp first
      have present : a ∈ d := ha ▸ List.getElem_mem hi
      cases rest : restore d ids with
      | none => simp [restore, first, rest] at h
      | some ys =>
        have eq : a :: ys = xs := by simpa [restore, first, rest] using h
        subst xs
        intro x hx
        rcases List.mem_cons.mp hx with head | tail
        · exact head.symm ▸ present
        · exact ih ys rest x tail

theorem minimal_for_any_restoration (xs d : List Raw) (ids : List Nat)
    (h : restore d ids = some xs) : (dictionary xs).length ≤ d.length :=
  dictionary_minimal xs d (restored_are_rows d ids xs h)

/-- Any lossy projection must retain side evidence before it can be inverted. -/
theorem collision_blocks_restore {Key : Type} (project : Raw → Key) (x y : Raw)
    (same : project x = project y) (different : x ≠ y) :
    ¬ ∃ read : Key → Raw, ∀ z, read (project z) = z := by
  rintro ⟨read, exactRead⟩
  exact different ((exactRead x).symm.trans ((congrArg read same).trans (exactRead y)))

-- Byte order is intentional, including the two permutations of combining marks.
def probes : List Raw :=
  [[], [0, 255, 0, 255], [217, 138, 216, 175],
   [217, 138, 217, 142, 216, 175, 217, 140],
   [217, 131, 217, 142, 216, 170, 217, 142, 216, 168, 217, 142],
   [217, 133, 217, 142, 216, 175, 217, 142, 217, 145],
   [217, 133, 217, 142, 216, 175, 217, 145, 217, 142],
   [216, 163, 217, 143, 217, 136, 217, 132, 217, 142, 216, 166, 217, 144, 217, 131, 217, 142]]

def exportLexicalFold : IO Unit := do
  let octets := List.finRange 256
  IO.println (octets.map fun i => encode [i])
  for i in octets do
    IO.println (octets.map fun j => encode [i, j])
  IO.println (probes.map encode)

end Nabt.LexicalFold
