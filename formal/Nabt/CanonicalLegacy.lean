import Nabt.CompletionMask
import Std.Data.String.ToNat
import Init.Data.String.Lemmas.Pattern.TakeDrop.Pred

namespace Nabt.CanonicalLegacy
open String

def bytes : List Char → Nat
  | [] => 0
  | c :: cs => c.utf8Size + bytes cs

theorem bytes_append (a b : List Char) : bytes (a ++ b) = bytes a + bytes b := by
  induction a with
  | nil => simp [bytes]
  | cons c cs ih => simp [bytes, ih, Nat.add_assoc]

theorem bytes_eq_utf8 (cs : List Char) : (String.ofList cs).utf8ByteSize = bytes cs := by
  induction cs with
  | nil => rfl
  | cons c cs ih =>
    rw [show c :: cs = [c] ++ cs from rfl, String.ofList_append,
      String.utf8ByteSize_append, ← String.singleton_eq_ofList, String.utf8ByteSize_singleton, ih]
    rfl

theorem getAux_prefix (pre : List Char) (c : Char) (tail : List Char) (i : Nat) :
    String.Pos.Raw.utf8GetAux (pre ++ c :: tail) ⟨i⟩ ⟨i + bytes pre⟩ = c := by
  induction pre generalizing i with
  | nil => simp [bytes, String.Pos.Raw.utf8GetAux]
  | cons d ds ih =>
    have pos := Char.utf8Size_pos d
    have hn : (⟨i⟩ : String.Pos.Raw) ≠ ⟨i + bytes (d :: ds)⟩ := by
      intro h
      have hh := congrArg String.Pos.Raw.byteIdx h
      dsimp [bytes] at hh
      omega
    simp only [List.cons_append, String.Pos.Raw.utf8GetAux, hn, ↓reduceIte]
    simpa [String.Pos.Raw.add_char_eq, bytes, Nat.add_assoc] using ih (i + d.utf8Size)

theorem get_prefix (pre : List Char) (c : Char) (tail : List Char) :
    (⟨bytes pre⟩ : String.Pos.Raw).get (String.ofList (pre ++ c :: tail)) = c := by
  simpa [String.Pos.Raw.get, String.toList_ofList] using getAux_prefix pre c tail 0

theorem extract_go2 (mid tail : List Char) (i : Nat) :
    String.Pos.Raw.extract.go₂ (mid ++ tail) ⟨i⟩ ⟨i + bytes mid⟩ = mid := by
  induction mid generalizing i with
  | nil => cases tail <;> simp [bytes, String.Pos.Raw.extract.go₂]
  | cons c cs ih =>
    have pos := Char.utf8Size_pos c
    have hn : (⟨i⟩ : String.Pos.Raw) ≠ ⟨i + bytes (c :: cs)⟩ := by
      intro h
      have hh := congrArg String.Pos.Raw.byteIdx h
      dsimp [bytes] at hh
      omega
    simp only [List.cons_append, String.Pos.Raw.extract.go₂, hn, ↓reduceIte]
    congr 1
    simpa [String.Pos.Raw.add_char_eq, bytes, Nat.add_assoc] using ih (i + c.utf8Size)

theorem extract_go1 (pre mid tail : List Char) (i : Nat) :
    String.Pos.Raw.extract.go₁ (pre ++ mid ++ tail) ⟨i⟩
      ⟨i + bytes pre⟩ ⟨i + bytes pre + bytes mid⟩ = mid := by
  induction pre generalizing i with
  | nil =>
    simp only [List.nil_append, bytes, Nat.add_zero]
    cases mid with
    | nil => cases tail <;> simp [bytes, String.Pos.Raw.extract.go₁, String.Pos.Raw.extract.go₂]
    | cons c cs =>
      simpa [String.Pos.Raw.extract.go₁] using extract_go2 (c :: cs) tail i
  | cons c cs ih =>
    have pos := Char.utf8Size_pos c
    have hn : (⟨i⟩ : String.Pos.Raw) ≠ ⟨i + bytes (c :: cs)⟩ := by
      intro h
      have hh := congrArg String.Pos.Raw.byteIdx h
      dsimp [bytes] at hh
      omega
    simp only [List.cons_append, String.Pos.Raw.extract.go₁, hn, ↓reduceIte]
    simpa [String.Pos.Raw.add_char_eq, bytes, Nat.add_assoc] using ih (i + c.utf8Size)

theorem bytes_pos {cs : List Char} (h : cs ≠ []) : 0 < bytes cs := by
  cases cs with
  | nil => contradiction
  | cons c cs => have := Char.utf8Size_pos c; simp only [bytes]; omega

theorem extract_middle (pre mid tail : List Char) :
    (⟨bytes pre⟩ : String.Pos.Raw).extract (String.ofList (pre ++ mid ++ tail))
      ⟨bytes pre + bytes mid⟩ = String.ofList mid := by
  by_cases h : mid = []
  · subst mid; simp [String.Pos.Raw.extract, bytes]
  · have hp := bytes_pos h
    have hn : ¬ bytes pre ≥ bytes pre + bytes mid := by omega
    simp only [String.Pos.Raw.extract, hn, ↓reduceIte, String.toList_ofList]
    congr 1
    simpa using extract_go1 pre mid tail 0

theorem atEnd_prefix_cons (pre : List Char) (c : Char) (tail : List Char) :
    (⟨bytes pre⟩ : String.Pos.Raw).atEnd (String.ofList (pre ++ c :: tail)) = false := by
  have hp := Char.utf8Size_pos c
  simp only [String.Pos.Raw.atEnd, bytes_eq_utf8, bytes_append, bytes]
  apply decide_eq_false
  omega

theorem skip_char (pre : List Char) (c : Char) (tail : List Char)
    (b : String.Pos.Raw) (r : List String) (hc : c ≠ '\t') :
    String.splitOnAux (String.ofList (pre ++ c :: tail)) "\t" b ⟨bytes pre⟩ 0 r =
      String.splitOnAux (String.ofList (pre ++ c :: tail)) "\t" b
        ⟨bytes pre + c.utf8Size⟩ 0 r := by
  have hg : (0 : String.Pos.Raw).get "\t" = '\t' := rfl
  rw [String.splitOnAux]
  rw [atEnd_prefix_cons]
  simp only [Bool.false_eq_true, ↓reduceIte]
  rw [get_prefix, hg]
  have hb : (c == '\t') = false := by simp [hc]
  simp only [hb, Bool.false_eq_true, ↓reduceIte, String.Pos.Raw.unoffsetBy_zero]
  rw [String.Pos.Raw.next, get_prefix, String.Pos.Raw.add_char_eq]

theorem scan_prefix (pre xs tail : List Char) (b : String.Pos.Raw) (r : List String)
    (hn : ∀ c ∈ xs, c ≠ '\t') :
    String.splitOnAux (String.ofList (pre ++ xs ++ tail)) "\t" b ⟨bytes pre⟩ 0 r =
      String.splitOnAux (String.ofList (pre ++ xs ++ tail)) "\t" b
        ⟨bytes pre + bytes xs⟩ 0 r := by
  induction xs generalizing pre with
  | nil => simp [bytes]
  | cons c cs ih =>
    have hc : c ≠ '\t' := hn c (by simp)
    have ht : ∀ d ∈ cs, d ≠ '\t' := by
      intro d hd
      exact hn d (by simp [hd])
    simp only [List.append_assoc, List.cons_append]
    rw [skip_char pre c (cs ++ tail) b r hc]
    have hh := ih (pre ++ [c]) ht
    simpa only [List.append_assoc, List.singleton_append, List.cons_append, List.nil_append, bytes_append, bytes, Nat.add_zero, Nat.add_assoc] using hh

theorem finish_at_end (cs : List Char) (b : String.Pos.Raw) (r : List String) :
    String.splitOnAux (String.ofList cs) "\t" b ⟨bytes cs⟩ 0 r =
      (b.extract (String.ofList cs) ⟨bytes cs⟩ :: r).reverse := by
  rw [String.splitOnAux]
  simp [String.Pos.Raw.atEnd, bytes_eq_utf8]

theorem scan_tail (pre tail : List Char) (b : String.Pos.Raw) (r : List String)
    (hn : ∀ c ∈ tail, c ≠ '\t') :
    String.splitOnAux (String.ofList (pre ++ tail)) "\t" b ⟨bytes pre⟩ 0 r =
      (b.extract (String.ofList (pre ++ tail)) ⟨bytes (pre ++ tail)⟩ :: r).reverse := by
  have hs := scan_prefix pre tail [] b r hn
  simp only [List.append_nil, ← bytes_append] at hs
  rw [hs, finish_at_end]

theorem split_two_lists (a c : List Char)
    (ha : ∀ ch ∈ a, ch ≠ '\t') (hc : ∀ ch ∈ c, ch ≠ '\t') :
    (String.ofList (a ++ '\t' :: c)).splitOn "\t" = [String.ofList a, String.ofList c] := by
  simp only [String.splitOn, show ("\t" == "") = false from rfl, Bool.false_eq_true, ↓reduceIte]
  have hs := scan_prefix [] a ('\t' :: c) 0 [] ha
  simp only [List.nil_append, bytes, Nat.zero_add] at hs
  change String.splitOnAux (String.ofList (a ++ '\t' :: c)) "\t" 0 ⟨0⟩ 0 [] = _
  rw [hs]
  rw [String.splitOnAux]
  have hg : (0 : String.Pos.Raw).get "\t" = '\t' := rfl
  have hnext : (0 : String.Pos.Raw).next "\t" = ⟨1⟩ := rfl
  have hend : (⟨1⟩ : String.Pos.Raw).atEnd "\t" = true := rfl
  have hns : (⟨bytes a⟩ : String.Pos.Raw).next (String.ofList (a ++ '\t' :: c)) =
      ⟨bytes a + 1⟩ := by
    rw [String.Pos.Raw.next, get_prefix]
    rfl
  rw [atEnd_prefix_cons]
  simp only [Bool.false_eq_true, ↓reduceIte]
  rw [get_prefix, hg]
  simp only [beq_self_eq_true, ↓reduceIte]
  rw [hns, hnext, hend]
  simp only [↓reduceIte, String.Pos.Raw.unoffsetBy]
  have hex : (0 : String.Pos.Raw).extract (String.ofList (a ++ '\t' :: c))
      ⟨bytes a + 1 - 1⟩ = String.ofList a := by
    simpa [bytes] using extract_middle [] a ('\t' :: c)
  rw [hex]
  have ht := scan_tail (a ++ ['\t']) c ⟨bytes a + 1⟩ [String.ofList a] hc
  simp only [bytes_append, bytes, Nat.add_zero, show '\t'.utf8Size = 1 from rfl] at ht
  simp only [List.append_assoc, List.singleton_append] at ht
  rw [ht]
  have hex2 := extract_middle (a ++ ['\t']) c []
  simp only [List.append_nil, List.append_assoc, List.singleton_append, bytes_append,
    bytes, Nat.add_zero, show '\t'.utf8Size = 1 from rfl] at hex2
  rw [hex2]
  rfl

theorem digit_not_whitespace (c : Char) (h : c.isDigit = true) :
    c.isWhitespace = false := by
  have hs : c ≠ ' ' := by intro he; subst c; cases h
  have ht : c ≠ '\t' := by intro he; subst c; cases h
  have hr : c ≠ '\r' := by intro he; subst c; cases h
  have hn : c ≠ '\n' := by intro he; subst c; cases h
  simp [Char.isWhitespace, hs, ht, hr, hn]

theorem repr_chars_digits (n : Nat) : ∀ c ∈ n.repr.toList, c.isDigit = true := by
  intro c hc
  rw [Nat.toList_repr] at hc
  exact Nat.isDigit_of_mem_toDigits (by decide) (by decide) hc

theorem repr_no_tab (n : Nat) : ∀ c ∈ n.repr.toList, c ≠ '\t' := by
  intro c hc he
  have h := repr_chars_digits n c hc
  subst c
  cases h

theorem canonical_split (a c : Nat) :
    (a.repr ++ "\t" ++ c.repr).splitOn "\t" = [a.repr, c.repr] := by
  have h := split_two_lists a.repr.toList c.repr.toList (repr_no_tab a) (repr_no_tab c)
  have hc : String.ofList ('\t' :: c.repr.toList) = "\t" ++ c.repr := by
    change String.ofList (['\t'] ++ c.repr.toList) = _
    rw [String.ofList_append, String.ofList_toList]
  rw [String.ofList_append, hc, String.ofList_toList] at h
  simpa only [String.append_assoc, String.ofList_toList] using h

theorem repr_list_nonempty (n : Nat) : n.repr.toList ≠ [] := by
  simp

theorem canonical_trim (a c : Nat) :
    (a.repr ++ "\t" ++ c.repr).trimAscii.toString = a.repr ++ "\t" ++ c.repr := by
  have start : (a.repr ++ "\t" ++ c.repr).toSlice.startsWith Char.isWhitespace = false := by
    rw [String.Slice.startsWith_bool_eq_head?]
    simp only [String.copy_toSlice, String.toList_append, List.head?_append]
    cases hh : a.repr.toList.head? with
    | none =>
      exact False.elim (repr_list_nonempty a (List.head?_eq_none_iff.mp hh))
    | some d =>
      simpa only [Option.or, Option.any] using
        digit_not_whitespace d (repr_chars_digits a d (List.mem_of_head? hh))
  have finish : (a.repr ++ "\t" ++ c.repr).toSlice.endsWith Char.isWhitespace = false := by
    rw [String.Slice.endsWith_bool_eq_getLast?]
    simp only [String.copy_toSlice, String.toList_append, List.getLast?_append]
    cases hh : c.repr.toList.getLast? with
    | none =>
      exact False.elim (repr_list_nonempty c (List.getLast?_eq_none_iff.mp hh))
    | some d =>
      simpa only [Option.or, Option.any] using
        digit_not_whitespace d (repr_chars_digits c d (List.mem_of_getLast? hh))
  change ((a.repr ++ "\t" ++ c.repr).toSlice.dropWhile Char.isWhitespace
    |>.dropEndWhile Char.isWhitespace).toString = _
  rw [String.Slice.dropWhile_eq_self start, String.Slice.dropEndWhile_eq_self finish]
  simp only [String.Slice.toString_eq, String.copy_toSlice]

theorem canonical_answer (a c : Nat) :
    Nabt.CompletionMask.answer (a.repr ++ "\t" ++ c.repr) =
      match Nabt.CompletionMask.leastCompletion a c with
      | .ok delta => s!"OK\t{a}\t{c}\t{delta}"
      | .error reason => s!"ERR\t{reason}" := by
  unfold Nabt.CompletionMask.answer
  rw [canonical_trim, canonical_split]
  simp only [Nat.toNat?_repr]
  rfl

theorem canonical_ok (a c : Nat)
    (ha : a < Nabt.CompletionMask.limit) (hc : c < Nabt.CompletionMask.limit)
    (inside : a &&& c = a) :
    Nabt.CompletionMask.answer (a.repr ++ "\t" ++ c.repr) =
      s!"OK\t{a}\t{c}\t{Nabt.CompletionMask.gapMask a c}" := by
  rw [canonical_answer]
  simp [Nabt.CompletionMask.leastCompletion, ha, hc, inside]

theorem canonical_range (a c : Nat)
    (outside : ¬ (a < Nabt.CompletionMask.limit ∧ c < Nabt.CompletionMask.limit)) :
    Nabt.CompletionMask.answer (a.repr ++ "\t" ++ c.repr) = "ERR\tRANGE" := by
  rw [canonical_answer]
  simp [Nabt.CompletionMask.leastCompletion, outside]
  rfl

theorem canonical_excess (a c : Nat)
    (ha : a < Nabt.CompletionMask.limit) (hc : c < Nabt.CompletionMask.limit)
    (outside : a &&& c ≠ a) :
    Nabt.CompletionMask.answer (a.repr ++ "\t" ++ c.repr) = "ERR\tEXCESS" := by
  rw [canonical_answer]
  simp [Nabt.CompletionMask.leastCompletion, ha, hc, outside]
  rfl

end Nabt.CanonicalLegacy
