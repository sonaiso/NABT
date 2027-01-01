import Nabt.ComputedFDE
import Nabt.LafzSemanticBridge

namespace Nabt.SignedSupport
open Nabt.SemanticInference Nabt.LinguisticTruth Nabt.ComputedFDE
abbrev Signed := Atom Judgment

instance : BEq Signed := ⟨fun a b => decide (a = b)⟩
instance : LawfulBEq Signed where
  eq_of_beq := by intro a b h; exact of_decide_eq_true h
  rfl := by intro a; exact decide_eq_true rfl

def code (table : List Signed) (atom : Signed) : Nat := table.idxOf atom

theorem code_injective_on_table (table : List Signed) (a b : Signed)
    (ha : a ∈ table) (hb : b ∈ table) (same : code table a = code table b) : a = b := by
  have ia := List.idxOf_lt_length_of_mem ha
  have ib := List.idxOf_lt_length_of_mem hb
  have va := List.getElem_idxOf ia
  have vb := List.getElem_idxOf ib
  unfold code at same
  have eqget : table[table.idxOf a] = table[table.idxOf b] := by congr 1
  exact va.symm.trans (eqget.trans vb)

def encode (table : List Signed) (atoms : List Signed) : Support := atoms.map (code table)
def available (table known : List Signed) (n : Nat) : Bool := decide (n ∈ encode table known)
def Covers (table atoms : List Signed) : Prop := ∀ a ∈ atoms, a ∈ table
instance (table atoms : List Signed) : Decidable (Covers table atoms) := by unfold Covers; infer_instance

theorem encoded_membership_exact (table atoms : List Signed) (a : Signed)
    (ha : a ∈ table) (covered : Covers table atoms) :
    code table a ∈ encode table atoms ↔ a ∈ atoms := by
  constructor
  · intro h
    obtain ⟨b,hb,same⟩ := List.mem_map.mp h
    have equal := code_injective_on_table table b a (covered b hb) ha same
    exact equal ▸ hb
  · intro h; exact List.mem_map.mpr ⟨a,h,rfl⟩

def clean (required known : List Signed) : Prop :=
  (∀ a ∈ required, a ∈ known) ∧ ∀ a ∈ required, a.opposite ∉ known
instance (required known : List Signed) : Decidable (clean required known) := by unfold clean; infer_instance

def missing (table required known : List Signed) : Support :=
  gap (available table known) (encode table required)

theorem available_exact (table known : List Signed) (a : Signed)
    (ha : a ∈ table) (covered : Covers table known) :
    available table known (code table a) = true ↔ a ∈ known := by
  simp only [available, decide_eq_true_eq]
  exact encoded_membership_exact table known a ha covered

theorem missing_membership_exact (table required known : List Signed) (a : Signed)
    (ha : a ∈ table) (hr : Covers table required) (hk : Covers table known) :
    code table a ∈ missing table required known ↔ a ∈ required ∧ a ∉ known := by
  rw [missing, gap_membership]
  rw [encoded_membership_exact table required a ha hr]
  have hav := available_exact table known a ha hk
  cases h : available table known (code table a) <;> simp_all

theorem missing_completion_exact (table required known : List Signed) (added : Support) :
    AvailableSupport (extend (available table known) added) (encode table required) ↔
      Nabt.ComputedFDE.Subset (missing table required known) added :=
  gap_completion_exact _ _ _

theorem missing_sufficient (table required known : List Signed) :
    AvailableSupport (extend (available table known) (missing table required known)) (encode table required) :=
  gap_is_sufficient _ _

theorem missing_necessary (table required known : List Signed) (added : Support)
    (complete : AvailableSupport (extend (available table known) added) (encode table required)) :
    Nabt.ComputedFDE.Subset (missing table required known) added :=
  (missing_completion_exact table required known added).mp complete

theorem conflict_not_repaired_by_addition (required known added : List Signed) (a : Signed)
    (hr : a ∈ required) (opposed : a.opposite ∈ known) : ¬ clean required (known ++ added) := by
  intro h
  exact h.2 a hr (List.mem_append.mpr (Or.inl opposed))

theorem code_preserves_scope (table : List Signed) (a b : Signed)
    (ha : a ∈ table) (hb : b ∈ table) (different : a.scope ≠ b.scope) :
    code table a ≠ code table b := by
  intro same
  exact different (congrArg Atom.scope (code_injective_on_table table a b ha hb same))

theorem code_preserves_opposition (table : List Signed) (a : Signed)
    (ha : a ∈ table) (ho : a.opposite ∈ table) : code table a ≠ code table a.opposite := by
  intro same
  exact opposite_distinct a (code_injective_on_table table a a.opposite ha ho same).symm

def typedGap (required known : List Signed) : List Signed :=
  required.filter (fun a => !(decide (a ∈ known)))
def Coherent (required : List Signed) : Prop := ∀ a ∈ required, a.opposite ∉ required
instance (required : List Signed) : Decidable (Coherent required) := by unfold Coherent; infer_instance

theorem typed_gap_is_exact_missing (required known : List Signed) (a : Signed) :
    a ∈ typedGap required known ↔ a ∈ required ∧ a ∉ known := by simp [typedGap]

theorem typed_gap_completes_clean (required known : List Signed)
    (consistent : Coherent required)
    (unopposed : ∀ a ∈ required, a.opposite ∉ known) :
    clean required (known ++ typedGap required known) := by
  constructor
  · intro a ha
    by_cases present : a ∈ known
    · exact List.mem_append.mpr (Or.inl present)
    · exact List.mem_append.mpr (Or.inr ((typed_gap_is_exact_missing required known a).mpr ⟨ha,present⟩))
  · intro a ha h
    rcases List.mem_append.mp h with old | added
    · exact unopposed a ha old
    · exact consistent a ha ((typed_gap_is_exact_missing required known a.opposite).mp added).1

theorem incoherent_never_clean (required known : List Signed)
    (inconsistent : ¬ Coherent required) : ¬ clean required known := by
  intro h
  apply inconsistent
  intro a ha ho
  exact h.2 a ha (h.1 a.opposite ho)

end Nabt.SignedSupport
