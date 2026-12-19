import CountProof
import Nabt.MeaningPreservation
import Nabt.NabtNtlNtpComposition

/-!
The quotient answers bounded suffix counts at fixed fuel and weight. Labelled
execution still uses the original states. Tree applicability is conditional on
the supplied grammar and the exact A116 surface. It confers no lexical truth,
occurrence provenance, or refinement of the runtime implementation.
-/
namespace Nabt.GradedCount

open Nabt.MeaningPreservation Nabt.RecursiveLicensedAlgebra Nabt.NabtNtlNtpComposition

set_option autoImplicit false

def classKey (q : Fin 97) : Nat := cls q.val

def countQuery (wasl : Bool) (q : Fin 97) (fw : Nat × Nat) : Nat :=
  Count.count (Law.machine wasl) Law.alphabet fw.1 fw.2 q.val

def decodeCount (wasl : Bool) (key : Image classKey) (fw : Nat × Nat) : Nat :=
  count wasl fw.1 fw.2 key.val

theorem count_decoder_correct (okRows : rowsReady = true) (wasl : Bool) :
    DecoderCorrect classKey (countQuery wasl) (decodeCount wasl) := by
  intro q
  funext fw
  exact count_eq okRows wasl fw.1 fw.2 q.val q.isLt

theorem count_fiber_compatible (okRows : rowsReady = true) (wasl : Bool) :
    FiberCompatible classKey (countQuery wasl) := by
  intro x y same
  have points : imagePoint classKey x = imagePoint classKey y := Subtype.ext same
  exact ((count_decoder_correct okRows wasl) x).symm.trans
    ((congrArg (decodeCount wasl) points).trans ((count_decoder_correct okRows wasl) y))

/-- Even the class of the next state depends on which labelled state was kept. -/
theorem labelled_not_fiber_compatible :
    ¬ FiberCompatible classKey (fun q : Fin 97 => fun a : Atom => cls (Law.step q.val a)) := by
  intro compatible
  obtain ⟨same, first, second, different⟩ := labelled_counterexample
  have collision : cls (Law.step 6 ⟨100, by decide⟩) = cls (Law.step 7 ⟨100, by decide⟩) :=
    congrFun (compatible ⟨6, by decide⟩ ⟨7, by decide⟩ same) ⟨100, by decide⟩
  rw [first, second] at collision
  exact different collision

private theorem exit_lt (wasl : Bool) : ∀ (xs : List Atom) (q : Nat),
    q < 97 → (Law.machine wasl).run q xs < 97
  | [], _, hq => hq
  | a :: xs, q, hq => exit_lt wasl xs (Law.step q a) (Law.state_closed ⟨q, hq⟩ a)

/-- Keep the exact prefix state to derive the suffix fuel and remaining weight.
The suffix grade counts all bounded continuations, including zero-cost steps. -/
theorem split_observation (okRows : rowsReady = true) (wasl : Bool) (xs ys : List Atom) :
    let m := Law.machine wasl
    let q := m.run 0 xs
    let w := m.weight 0 (xs ++ ys)
    m.run 0 (xs ++ ys) = m.run q ys ∧
      w = m.weight 0 xs + m.weight q ys ∧
      wordCount wasl q (w - m.weight 0 xs) =
        (Law.boundedWords wasl q (m.weight q ys)).length := by
  let m := Law.machine wasl
  have weights := m.weight_append 0 xs ys
  have remaining : m.weight 0 (xs ++ ys) - m.weight 0 xs = m.weight (m.run 0 xs) ys := by
    omega
  refine ⟨m.run_append 0 xs ys, weights, ?_⟩
  exact (congrArg (wordCount wasl (m.run 0 xs)) remaining).trans
    (wordCount_exact okRows wasl (m.run 0 xs) (m.weight (m.run 0 xs) ys) (exit_lt wasl xs 0 (by decide)))

structure GradedInput (Score : Type) where
  cells : List Atom
  tree : Tree
  score : Score

variable {Score : Type}

def Applicable (g : Grammar) (budget : Nat) (i : GradedInput Score) : Prop :=
  i.tree.surface g = encodeA116Surface i.cells ∧
    i.tree.height ≤ budget ∧ AllNodeConditions g i.tree

theorem applicable_iff (g : Grammar) (budget : Nat) (i : GradedInput Score) :
    Applicable g budget i ↔ i.tree.surface g = encodeA116Surface i.cells ∧
      i.tree.height ≤ budget ∧ Certified g i.tree := by
  simp only [Applicable, certified_iff_all_node_conditions]

theorem score_irrelevant (g : Grammar) (budget : Nat) (i : GradedInput Score) (value : Score) :
    Applicable g budget { i with score := value } ↔ Applicable g budget i := Iff.rfl

/-- Both children carry their own certificates below the parent's budget.
The grammar may rewrite their surfaces during binary realization. -/
theorem applicable_children (g : Grammar) (r : Nat) (l t : Tree)
    (cells : List Atom) (budget : Nat) (score : Score)
    (ok : Applicable g budget (⟨cells, .binary r l t, score⟩ : GradedInput Score)) :
    Certified g l ∧ Certified g t ∧ l.height < budget ∧ t.height < budget := by
  have nodes : AllNodeConditions g (.binary r l t) := ok.2.2
  rw [AllNodeConditions] at nodes
  have ranks := binary_rank_increases r l t
  exact ⟨(certified_iff_all_node_conditions g l).mpr nodes.1,
    (certified_iff_all_node_conditions g t).mpr nodes.2.1,
    Nat.lt_of_lt_of_le ranks.1 ok.2.1, Nat.lt_of_lt_of_le ranks.2 ok.2.1⟩

theorem binary_gate_blocks_observation (g : Grammar) (r : Nat) (l t : Tree)
    (blocked : ¬ (g.binaryRule r).gate l t) (cells : List Atom) (budget : Nat) (score : Score) :
    ¬ Applicable g budget (⟨cells, .binary r l t, score⟩ : GradedInput Score) := by
  intro ok
  exact binary_rejected_on_gate_failure g r l t blocked ((applicable_iff g budget _).mp ok).2.2

/-- The four component contracts require independent owner premises. The
final flag and whole-grade cardinality are observations on the retained input. -/
theorem applicable_sound (okRows : rowsReady = true) (g : Grammar) (components : ComponentInvariants)
    (contracts : RealizationContracts g (invariant components))
    (budget : Nat) (i : GradedInput Score) (ok : Applicable g budget i) (wasl : Bool) :
    let m := Law.machine wasl
    invariant components (i.tree.face g) (encodeA116Surface i.cells) ∧
      classFinal wasl (cls (m.run 0 i.cells)) = m.final (m.run 0 i.cells) ∧
      wordCount wasl 0 (m.weight 0 i.cells) =
        (Law.boundedWords wasl 0 (m.weight 0 i.cells)).length := by
  obtain ⟨aligned, _, licensed⟩ := (applicable_iff g budget i).mp ok
  have checked : invariant components (i.tree.face g) (i.tree.surface g) :=
    nabt_ntl_ntp_recursive_composition g components contracts licensed
  rw [aligned] at checked
  exact ⟨checked, (final_eq wasl _ (exit_lt wasl i.cells 0 (by decide))).symm,
    wordCount_exact okRows wasl 0 ((Law.machine wasl).weight 0 i.cells) (by decide)⟩

/-- A typed processing decision after source validation and before rank replay.
Zero rejects a shape, one authorizes only its count, two defers for budget. -/
def disposition (accepted : Bool) (w : Nat) : Nat :=
  if accepted then (if w ≤ 16 then 1 else 2) else 0

theorem disposition_exact (accepted : Bool) (w : Nat) :
    (disposition accepted w = 1 ↔ accepted = true ∧ w ≤ 16) ∧
    (disposition accepted w = 0 ↔ accepted = false) ∧
    (disposition accepted w = 2 ↔ accepted = true ∧ 16 < w) := by
  cases accepted <;> by_cases h : w ≤ 16 <;> simp [disposition, h] <;> omega

/-- The join fragment only. A missing seed or blocked join remains undefined.
Unary transformations need their own preservation argument. -/
def cellJoins (read : Seed → Option (List Atom)) (gate : Nat → Bool) :
    PartialAlgebra (List Atom) where
  seed := read
  unary := fun _ _ => none
  binary := fun r x y => if gate r then some (x ++ y) else none

def effectJoins (wasl : Bool) (read : Seed → Option (List Atom)) (gate : Nat → Bool) :
    PartialAlgebra (Effect Nat) where
  seed := fun s => (read s).map (Law.machine wasl).effect
  unary := fun _ _ => none
  binary := fun r x y => if gate r then some (x.compose y) else none

theorem join_transport (wasl : Bool) (read : Seed → Option (List Atom)) (gate : Nat → Bool) :
    Hom (cellJoins read gate) (effectJoins wasl read gate) (Law.machine wasl).effect := by
  constructor
  · intro s; rfl
  · intro r x; rfl
  · intro r x y
    cases h : gate r <;> simp [cellJoins, effectJoins, h, Machine.effect_append]

/-- The count query preserves definedness, the exact exit, the processing
decision and the cardinality through arbitrary nested licensed joins. -/
def inspectGrade (wasl : Bool) (q : Nat) (exit w : Nat) : Nat × Nat × Option Nat :=
  let result := disposition ((Law.machine wasl).final exit) w
  (exit, result, if result = 1 then some (wordCount wasl q w) else none)

theorem tree_observation (wasl : Bool) (read : Seed → Option (List Atom))
    (gate : Nat → Bool) (tree : Tree) (q : Nat) :
    (MeaningPreservation.eval (effectJoins wasl read gate) tree).map
      (fun e => inspectGrade wasl q (e.transform q) (e.weight q)) =
    (MeaningPreservation.eval (cellJoins read gate) tree).map
      (fun xs => inspectGrade wasl q ((Law.machine wasl).run q xs)
        ((Law.machine wasl).weight q xs)) := by
  rw [← eval_transport _ _ _ (join_transport wasl read gate) tree]
  cases MeaningPreservation.eval (cellJoins read gate) tree <;> rfl

end Nabt.GradedCount
