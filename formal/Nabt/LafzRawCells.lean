import Nabt.Bridges
import Nabt.Transition

/-!
The installed finite explicit-mark profile over NABT's existing Cell/Atom and
alphabet bridges. No independent A116 carrier table or sequence codec is defined.

The input is a list of scalar numbers, not a proved UTF-8 decoder. Python byte
bounds, source authentication, UAX29 segmentation and general CPython refinement
remain separate obligations. Effect preservation below applies after canonical
cell interpretation; it does not equate different linguistic laws.
-/
namespace Nabt.LafzRawCells

open Nabt.Bridges

/-- Names are inherited from Nabt.Cell, not a new Arabic ordering. -/
def carrierScalar (c : Carrier) : Nat :=
  ((canonicalCarriers.getD c.val "").toList.headD '\x00').toNat

def carrierOf (scalar : Nat) : Option Carrier :=
  (List.finRange 29).find? (fun c => carrierScalar c == scalar)

theorem carrier_names_single_scalar : ∀ c : Carrier,
    (canonicalCarriers.getD c.val "").toList.length = 1 := by decide

theorem carrierOf_carrierScalar : ∀ c : Carrier,
    carrierOf (carrierScalar c) = some c := by decide

theorem carrierOf_sound {scalar : Nat} {c : Carrier}
    (h : carrierOf scalar = some c) : carrierScalar c = scalar := by
  have := List.find?_some h
  simpa using this

def seats : List Nat := [0x0623,0x0625,0x0624,0x0626]
def hamza : Nat := 0x0621
def shadda : Nat := 0x0651

def markState (n : Nat) : Option Mark :=
  if n = 0x064E then some 0 else if n = 0x064F then some 1
  else if n = 0x0650 then some 2 else if n = 0x0652 then some 3 else none

def marked (m : Nat) (doubled : Bool) : Option (Mark × Bool) := do
  let s ← markState m
  if doubled && s.val == 3 then none else some (s,doubled)

def marksState : List Nat → Option (Mark × Bool)
  | [m] => marked m false
  | [a,b] => if a = shadda then marked b true
              else if b = shadda then marked a true else none
  | _ => none

def decompAllowed (base mark : Nat) : Bool :=
  (base == 0x0627 && (mark == 0x0654 || mark == 0x0655)) ||
  ((base == 0x0648 || base == 0x064A) && mark == 0x0654)

def canonicalBase (base : Nat) (marks : List Nat) : Option (Nat × List Nat) :=
  match marks.filter (fun m => m == 0x0654 || m == 0x0655) with
  | [] => some (if seats.contains base then hamza else base,marks)
  | [m] => if decompAllowed base m then some (hamza,marks.filter (fun n => n != m)) else none
  | _ => none

def cells (carrier : Carrier) (state : Mark) (doubled : Bool) : List Cell :=
  (if doubled then [⟨carrier,3⟩] else []) ++ [⟨carrier,state⟩]

def projectCells : List Nat → Option (List Cell)
  | [] => none
  | base :: marks => do
      let (b,ms) ← canonicalBase base marks
      let (s,d) ← marksState ms
      let carrier ← carrierOf b
      pure (cells carrier s d)

def encode (alphabet : Alphabet) (xs : List Cell) : List Atom :=
  xs.map (encodeCell alphabet)

def project (input : List Nat) : Option (List Atom × List Atom) :=
  (projectCells input).map (fun xs => (encode .nabt xs,encode .mashruDal xs))

/-- General list theorem: length, order, repetition, carrier and mark survive. -/
theorem decode_encode (alphabet : Alphabet) (xs : List Cell) :
    identities alphabet (encode alphabet xs) = xs := by
  simp [identities,encode,List.map_map,Function.comp_def,decodeCell_encodeCell]

theorem convert_encode (source target : Alphabet) (xs : List Cell) :
    convertCells source target (encode source xs) = encode target xs := by
  simp [convertCells,encode,List.map_map,convertCell,decodeCell_encodeCell]

theorem encode_append (alphabet : Alphabet) (xs ys : List Cell) :
    encode alphabet (xs ++ ys) = encode alphabet xs ++ encode alphabet ys := by
  simp [encode]

theorem encode_injective (alphabet : Alphabet) : Function.Injective (encode alphabet) := by
  intro xs ys h
  have := congrArg (identities alphabet) h
  simpa only [decode_encode] using this

theorem encode_length (alphabet : Alphabet) (xs : List Cell) :
    (encode alphabet xs).length = xs.length := by simp [encode]

theorem project_alphabets_agree {input : List Nat} {a b : List Atom}
    (h : project input = some (a,b)) :
    convertCells .nabt .mashruDal a = b := by
  unfold project at h
  cases hp : projectCells input with
  | none => simp [hp] at h
  | some xs =>
      simp only [hp,Option.map_some,Option.some.injEq,Prod.mk.injEq] at h
      rcases h with ⟨rfl,rfl⟩
      exact convert_encode .nabt .mashruDal xs

theorem project_canonical_identity {input : List Nat} {a b : List Atom}
    (h : project input = some (a,b)) : identities .nabt a = identities .mashruDal b := by
  rw [←project_alphabets_agree h,convertCells_preserves_identity]

/-- No guessed state, including an implicit sukun, enters the profile. -/
theorem no_mark_no_projection (b : Nat) : projectCells [b] = none := by
  simp [projectCells,canonicalBase,marksState]

theorem empty_no_projection : projectCells [] = none := rfl

theorem shadda_without_mark (b : Nat) : projectCells [b,shadda] = none := by
  simp [projectCells,canonicalBase,marksState,marked,markState,shadda]

theorem shadda_sukun_deferred : marked 0x0652 true = none := by decide

theorem cells_same_carrier (c : Carrier) (s : Mark) (d : Bool) :
    (cells c s d).map Cell.carrier = if d then [c,c] else [c] := by
  cases d <;> simp [cells]

theorem shadda_explicit_state (c : Carrier) (s : Mark) :
    (cells c s true).map Cell.mark = [3,s] := by simp [cells]

/-- These are representation collisions, not claims of identical meaning. -/
theorem seat_collision : project [0x0623,0x064E] = project [0x0621,0x064E] := by decide

theorem decomposition_collision :
    project [0x0627,0x0654,0x064E] = project [0x0623,0x064E] := by decide

theorem mark_order_collision :
    project [0x0634,0x0651,0x064E] = project [0x0634,0x064E,0x0651] := by decide

theorem alif_hamza_distinct : project [0x0627,0x064E] ≠ project [0x0621,0x064E] := by decide

theorem unsupported_readings_defer :
    project [0x0629,0x064E] = none ∧ project [0x0649,0x064E] = none ∧
    project [0x0622] = none ∧ project [0x0671] = none ∧ project [0x0628,0x064C] = none := by decide

/-- An effect is computed on canonical cells, never on unqualified integers. -/
def interpretedEffect {Q : Type} (M : Machine Q Cell) (alphabet : Alphabet)
    (xs : List Atom) : Effect Q := M.effect (identities alphabet xs)

theorem effect_conversion {Q : Type} (M : Machine Q Cell)
    (source target : Alphabet) (xs : List Atom) :
    interpretedEffect M target (convertCells source target xs) =
      interpretedEffect M source xs := by
  simp only [interpretedEffect,convertCells_preserves_identity]

theorem effect_encoding {Q : Type} (M : Machine Q Cell) (alphabet : Alphabet)
    (xs : List Cell) : interpretedEffect M alphabet (encode alphabet xs) = M.effect xs := by
  simp only [interpretedEffect,decode_encode]

theorem effect_append {Q : Type} (M : Machine Q Cell) (alphabet : Alphabet)
    (xs ys : List Cell) :
    interpretedEffect M alphabet (encode alphabet (xs ++ ys)) =
      (interpretedEffect M alphabet (encode alphabet xs)).compose
        (interpretedEffect M alphabet (encode alphabet ys)) := by
  simp only [effect_encoding,Machine.effect_append]

/-- A retained piece records bytes and a projection separately. Establishing
that these bytes decode to the projected scalars is an additional obligation. -/
structure Piece where
  raw : List UInt8
  projection : Option (List Cell)

def traceRaw (pieces : List Piece) : List UInt8 := pieces.flatMap Piece.raw

def traceCells : List Piece → Option (List Cell)
  | [] => some []
  | p :: ps => do
      let xs ← p.projection
      let ys ← traceCells ps
      pure (xs ++ ys)

theorem trace_raw_append (xs ys : List Piece) :
    traceRaw (xs ++ ys) = traceRaw xs ++ traceRaw ys := by simp [traceRaw]

theorem trace_coverage_restores {original : List UInt8} {pieces : List Piece}
    (coverage : traceRaw pieces = original) : pieces.flatMap Piece.raw = original := coverage

theorem pending_piece_blocks (before after : List Piece) (raw : List UInt8) :
    traceCells (before ++ ⟨raw,none⟩ :: after) = none := by
  induction before with
  | nil => simp [traceCells]
  | cons p ps ih => simp [traceCells,ih]

end Nabt.LafzRawCells
