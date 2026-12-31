import Std

/-!
Payload semantics for the existing seven-bit MSB-first A116 codec. Frame
headers and byte padding have already been removed. A tape has no further
lexical or identity authority. This module only compares supplied tapes.

A learned circuit supplies hard Boolean outputs. Its behavior is checked at
the finite local interfaces before lifting to *all* finite lengths. The
role gate is a predecessor of the evidence checks in Roles.lean.
-/
namespace Nabt.Fiber.CellTree
set_option autoImplicit false

abbrev Cell := Fin 116
abbrev Tape := List Cell
abbrev Bits := List Bool

def readBit (x : Cell) (j : Fin 7) : Bool := x.val.testBit (6-j.val)

def seven (read : Cell → Fin 7 → Bool) (x : Cell) : Bits :=
  [read x 0,read x 1,read x 2,read x 3,read x 4,read x 5,read x 6]

def pack (xs : Tape) : Bits := xs.flatMap (seven readBit)

def parseCell (a b c d e f g : Bool) : Option Cell :=
  let n := 64*a.toNat + 32*b.toNat + 16*c.toNat + 8*d.toNat + 4*e.toNat + 2*f.toNat + g.toNat
  if h : n < 116 then some ⟨n,h⟩ else none

def decode : Bits → Option Tape
  | [] => some []
  | a::b::c::d::e::f::g::tail => do
    let x ← parseCell a b c d e f g
    let rest ← decode tail
    return x :: rest
  | _ => none

theorem parse_read : ∀ x : Cell, parseCell (readBit x 0) (readBit x 1)
    (readBit x 2) (readBit x 3) (readBit x 4) (readBit x 5) (readBit x 6) = some x := by
  decide +kernel

theorem parse_sound : ∀ a b c d e f g : Bool,
    (parseCell a b c d e f g).map (seven readBit) =
      (parseCell a b c d e f g).map (fun _ => [a,b,c,d,e,f,g]) := by
  decide +kernel

theorem append_pack (xs ys : Tape) : pack (xs ++ ys) = pack xs ++ pack ys := by
  simp [pack]

theorem width (xs : Tape) : (pack xs).length = xs.length * 7 := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    change (seven readBit x ++ pack xs).length = _
    rw [List.length_append,ih,List.length_cons,Nat.succ_mul,Nat.add_comm]
    rfl

theorem roundtrip (xs : Tape) : decode (pack xs) = some xs := by
  induction xs with
  | nil => rfl
  | cons x xs ih =>
    change decode (seven readBit x ++ pack xs) = _
    simp [seven,decode,parse_read,ih]

theorem pack_injective : Function.Injective pack := by
  intro x y h
  simpa only [roundtrip,Option.some.injEq] using congrArg decode h

theorem payload_exact (bits : Bits) (xs : Tape) (h : decode bits = some xs) :
    pack xs = bits := by
  induction bits using decode.induct generalizing xs with
  | case1 => simp [decode] at h; subst xs; rfl
  | case2 a b c d e f g tail ih =>
    have h1 := parse_sound a b c d e f g
    cases e1 : parseCell a b c d e f g with
    | none => simp [decode,e1] at h
    | some t =>
      simp [e1] at h1
      cases e2 : decode tail with
      | none => simp [decode,e1,e2] at h
      | some ts =>
        simp [decode,e1,e2] at h
        subst xs
        change seven readBit t ++ pack ts = _
        rw [h1,ih _ e2]
        rfl
  | case3 => rw [decode] at h <;> first | assumption | contradiction

theorem valid_iff (bits : Bits) (xs : Tape) :
    decode bits = some xs ↔ pack xs = bits :=
  ⟨payload_exact bits xs,fun h => h ▸ roundtrip xs⟩

theorem reject_partial (bits : Bits) (h : bits.length % 7 ≠ 0) : decode bits = none := by
  cases e : decode bits with
  | none => rfl
  | some xs =>
    rw [←payload_exact bits xs e,width] at h
    simp at h

/-- Fixed-width injection into k bits exists exactly for k at least 7. -/
theorem minimum_width (k : Nat) :
    (∃ c : Cell → BitVec k, Function.Injective c) ↔ 7 ≤ k := by
  constructor
  · rintro ⟨c,inj⟩
    let f := fun x : Cell => (c x).toFin
    have nodup : ((List.finRange 116).map f).Nodup :=
      List.Pairwise.map f (fun _ _ h e => h (inj (BitVec.toFin_inj.mp e))) (List.nodup_finRange _)
    have sub : (List.finRange 116).map f ⊆ List.finRange (2^k) := fun _ _ => List.mem_finRange _
    have le : 116 ≤ 2^k := by simpa using nodup.length_le_of_subset sub
    apply Nat.le_of_not_gt
    intro lt
    have ub : 2^k ≤ 2^6 := Nat.pow_le_pow_right (by decide) (by omega)
    omega
  · intro le
    have cap : 116 ≤ 2^k := Nat.le_trans (show 116 ≤ 2^7 by decide +kernel)
      (Nat.pow_le_pow_right (by decide) le)
    refine ⟨fun x => BitVec.ofFin (Fin.castLE cap x),?_⟩
    intro x y h
    have hx := congrArg (fun v : BitVec k => v.toFin.val) h
    exact Fin.ext hx

/-- The local behavior after thresholding each learned output. -/
structure Gates where
  bit : Cell → Fin 7 → Bool
  xnor : Bool → Bool → Bool
  both : Bool → Bool → Bool
  flip : Bool → Bool

structure Correct (w : Gates) : Prop where
  bit : ∀ x j, w.bit x j = readBit x j
  xnor : ∀ a b, w.xnor a b = (a == b)
  both : ∀ a b, w.both a b = (a && b)
  flip : ∀ a, w.flip a = !a

def choices := [false,true]

def check (w : Gates) : Bool :=
  (List.finRange 116).all (fun x => (List.finRange 7).all (fun j =>
    w.bit x j == readBit x j)) &&
  choices.all (fun a => choices.all (fun b => w.xnor a b == (a == b))) &&
  choices.all (fun a => choices.all (fun b => w.both a b == (a && b))) &&
  choices.all (fun a => w.flip a == (!a))

theorem check_iff (w : Gates) : check w = true ↔ Correct w := by
  have full : ∀ b : Bool, b ∈ choices := by decide +kernel
  simp only [check,Bool.and_eq_true,List.all_eq_true,List.mem_finRange,full,
             forall_const,beq_iff_eq]
  exact ⟨fun h => ⟨h.1.1.1,h.1.1.2,h.1.2,h.2⟩,
         fun h => ⟨⟨⟨h.bit,h.xnor⟩,h.both⟩,h.flip⟩⟩

def emit (w : Gates) (xs : Tape) : Bits := xs.flatMap (seven w.bit)

def matchBits (w : Gates) (a b : Bits) : Bool :=
  if a.length = b.length
  then (List.zipWith w.xnor a b).foldl w.both true
  else false

def same (w : Gates) (a b : Tape) : Bool := matchBits w (emit w a) (emit w b)

def grant (w : Gates) (a b q : Tape) : Bool :=
  w.both (same w a q) (w.flip (same w b q))

theorem emits_payload {w : Gates} (h : Correct w) (xs : Tape) :
    emit w xs = pack xs := by
  have e : w.bit = readBit := funext (fun x => funext (h.bit x))
  rw [emit,e]
  rfl

theorem recover {w : Gates} (h : Correct w) (xs : Tape) :
    decode (emit w xs) = some xs := by rw [emits_payload h,roundtrip]

theorem fold_truth {w : Gates} (h : Correct w) (xs : Bits) (seed : Bool) :
    xs.foldl w.both seed = (seed && xs.all id) := by
  induction xs generalizing seed with
  | nil => simp
  | cons b xs ih =>
    rw [List.foldl_cons,ih,h.both,List.all_cons,Bool.and_assoc]
    rfl

theorem equal_bits {w : Gates} (h : Correct w) (xs ys : Bits) :
    matchBits w xs ys = true ↔ xs = ys := by
  induction xs generalizing ys with
  | nil => cases ys <;> simp [matchBits]
  | cons x xs ih =>
    cases ys with
    | nil => simp [matchBits]
    | cons y ys =>
      by_cases e : xs.length = ys.length
      · have tail := ih ys
        simp [matchBits,e,fold_truth h] at tail
        simp [matchBits,e,fold_truth h,h.xnor,tail]
      · have ne : xs ≠ ys := fun same => e (congrArg List.length same)
        simp [matchBits,e,ne]

theorem equal_tapes {w : Gates} (h : Correct w) (xs ys : Tape) :
    same w xs ys = true ↔ xs = ys := by
  rw [same,equal_bits h,emits_payload h,emits_payload h]
  exact ⟨fun e => pack_injective e,congrArg pack⟩

theorem nested_gate {w : Gates} (h : Correct w) (a b q : Tape) :
    grant w a b q = true ↔ a = q ∧ b ≠ q := by
  rw [grant,h.both,h.flip,Bool.and_eq_true,equal_tapes h,Bool.not_eq_true',←Bool.not_eq_true,
      equal_tapes h]

/-- The finite local check is sufficient for every finite tape triple. -/
theorem verified_grant {w : Gates} (h : check w = true) (a b q : Tape) :
    grant w a b q = true ↔ a = q ∧ b ≠ q :=
  nested_gate ((check_iff w).mp h) a b q

theorem distinct_permutations {w : Gates} (h : Correct w) {a b q x y z : Tape}
    (d : [a,b,q].Nodup) (p : [a,b,q].Perm [x,y,z]) :
    grant w x y z = false := by
  have nd := (List.nodup_cons.mp (p.nodup d)).1
  apply Bool.eq_false_iff.mpr
  intro e
  exact nd (by simp [(nested_gate h x y z).mp e |>.1])

/-- Even a final cell whose seven bits are all zero is significant. -/
theorem trailing_zero {w : Gates} (h : Correct w) (xs : Tape) :
    emit w (xs ++ [0]) = emit w xs ++ [false,false,false,false,false,false,false] ∧
    same w xs (xs ++ [0]) = false := by
  constructor
  · rw [emits_payload h,emits_payload h,append_pack]
    rfl
  · apply Bool.eq_false_iff.mpr
    intro yes
    have bound := congrArg List.length ((equal_tapes h _ _).mp yes)
    simp at bound

theorem dropped_bit (w : Gates) (bits : Bits) :
    matchBits w (bits ++ [false]) bits = false := by
  simp [matchBits]

/-- Removing the length guard admits a false match when one tail is absent. -/
theorem zip_alone {w : Gates} (h : Correct w) :
    (List.zipWith w.xnor (emit w []) (emit w [0])).foldl w.both true = true ∧
    same w [] [0] = false := by
  exact ⟨rfl,(trailing_zero h []).2⟩

def reference : Gates := ⟨readBit,(· == ·),(· && ·),(!·)⟩

example : check reference = true := by decide +kernel
example : decode [true,true,true,false,true,false,false] = none := by decide +kernel
example : decode [false,false,false,false,false,false] = none := by decide +kernel
example : grant reference [88,99] [88,95] [88,99] = true := by decide +kernel
example : grant reference [88,99] [88,95] [88,99,0] = false := by decide +kernel

end Nabt.Fiber.CellTree
