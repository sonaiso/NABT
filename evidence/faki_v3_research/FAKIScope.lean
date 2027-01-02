import Std
namespace FAKIScope
abbrev C := Fin 29
abbrev V := Fin 4
abbrev Cell := Fin 116
def enc (c : C) (v : V) : Cell := ⟨4*c.val+v.val, by omega⟩
def dec (a : Cell) : C × V := (⟨a.val/4, by omega⟩,⟨a.val%4, by omega⟩)
theorem enc_dec (a : Cell) : enc (dec a).1 (dec a).2 = a := by
 apply Fin.ext
 simp [enc,dec]
 omega
theorem dec_enc (c : C) (v : V) : dec (enc c v) = (c,v) := by
 apply Prod.ext
 · apply Fin.ext
   simp [enc,dec]
   omega
 · apply Fin.ext
   simp [enc,dec]
theorem encode_injective (a b : C × V) (h : enc a.1 a.2 = enc b.1 b.2) : a = b := by
 have hh := congrArg dec h
 have h2 : (a.1,a.2) = (b.1,b.2) := by rw [dec_enc,dec_enc] at hh; exact hh
 cases a; cases b; exact h2
theorem cell_count : (List.finRange 116).length = 116 := by simp
def shortStart (a : Cell) : Bool := a.val/4 != 0 && a.val%4 < 3
theorem shape_counts : ((List.finRange 116).filter shortStart).length = 84 := by decide +kernel
theorem no_sukun_onset (a : Cell) (h : a.val%4 = 3) : shortStart a = false := by
 simp [shortStart,h]
theorem finite_rest : ((List.finRange 116).filter (fun a => !(shortStart a))).length = 32 := by decide +kernel
-- Absolute vs relative closure: an explicit, finite list of required premises.
def ready (need avail : List Nat) : Prop := ∀ n, n ∈ need → n ∈ avail
theorem missing_blocks (need avail : List Nat) (n : Nat) (h₁ : n ∈ need) (h₂ : n ∉ avail) : ¬ ready need avail := by
 intro r; exact h₂ (r n h₁)
theorem necessity (need : List Nat) (n : Nat) (h : n ∈ need) :
 ¬ ready need (need.filter (· != n)) := by
 apply missing_blocks need _ n h
 simp
theorem ready_mono (need a b : List Nat) (inc : ∀ x, x ∈ a → x ∈ b) (r : ready need a) : ready need b := by
 intro n h; exact inc n (r n h)
def weaker (a b : List Nat) : Prop := ∀ x, x ∈ a → x ∈ b
def minimal (candidate : List Nat) (closes : List Nat → Prop) : Prop :=
 closes candidate ∧ ∀ a, weaker a candidate → closes a → weaker candidate a
theorem no_weaker_birth (c a : List Nat) (closes : List Nat → Prop) (hc : minimal c closes)
 (ha : closes a) (hsub : weaker a c) (hstrict : ¬ weaker c a) : False :=
 hstrict (hc.2 a hsub ha)
theorem empty_explains (c : List Nat) (closes : List Nat → Prop) (hc : minimal c closes)
 (h : closes []) : c = [] := by
 have h' := hc.2 [] (by simp [weaker]) h
 cases c with
 | nil => rfl
 | cons x xs => have hh := h' x (by simp); simp at hh
-- Projection cannot identify the hidden root. The same surface may have two sources.
def surface (r : Nat × Nat) := r.1
theorem no_inverse_from_surface : ¬ (Function.Injective surface) := by
 intro h
 have e : (1,2) = (1,3) := h (show surface (1,2) = surface (1,3) by rfl)
 contradiction
end FAKIScope
