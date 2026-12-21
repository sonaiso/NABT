import Std

/-!
An observation can include a judgment, its supports and its alternatives.
The observation family must be specified before any compression claim.
Edits are total here: encode refusal or absence as an explicit state.
-/
namespace Nabt.RevisionEquivalence

variable {S Edit Q Y Code : Type}

def replay (step : S → Edit → S) (x : S) (edits : List Edit) : S :=
  edits.foldl step x

def signature (step : S → Edit → S) (read : S → Q → Y) (x : S) :
    List Edit → Q → Y := fun edits q => read (replay step x edits) q

variable {step : S → Edit → S} {read : S → Q → Y} {encode : S → Code} {x y : S}

/-- A fold must distinguish states separable by some allowed revision and question. -/
def Sufficient (step : S → Edit → S) (read : S → Q → Y) (encode : S → Code) : Prop :=
  ∀ x y, encode x = encode y → signature step read x = signature step read y

theorem current (same : signature step read x = signature step read y) :
    read x = read y := congrFun same []

theorem stable (same : signature step read x = signature step read y) (e : Edit) :
    signature step read (step x e) = signature step read (step y e) := by
  funext edits
  exact congrFun same (e :: edits)

/-- Local preservation of readout plus deterministic update suffices for all finite histories. -/
theorem inductive_sufficiency
    (now : ∀ a b, encode a = encode b → read a = read b)
    (next : ∀ a b, encode a = encode b → ∀ e, encode (step a e) = encode (step b e)) :
    Sufficient step read encode := by
  intro a b h
  funext edits
  change read (edits.foldl step a) = read (edits.foldl step b)
  induction edits generalizing a b with
  | nil => exact now a b h
  | cons e tail ih => exact ih _ _ (next a b h e)

/-- Coarsest by inclusion of equivalences on states, not by encoded byte length. -/
theorem coarsest (step : S → Edit → S) (read : S → Q → Y) :
    Sufficient step read (signature step read) ∧
    (∀ f : S → Code, Sufficient step read f →
      ∀ a b, f a = f b → signature step read a = signature step read b) :=
  ⟨fun _ _ h => h, fun _ h => h⟩

/-- Exactly the sufficient encodings admit a decoder on realized codes. -/
theorem factor_iff :
    Sufficient step read encode ↔
    ∃ decoder : {c : Code // ∃ s, encode s = c} → List Edit → Q → Y,
      ∀ s, decoder ⟨encode s, s, rfl⟩ = signature step read s := by
  constructor
  · intro ok
    refine ⟨fun c => signature step read (Classical.choose c.property), ?_⟩
    intro s
    apply ok
    exact Classical.choose_spec (show ∃ a, encode a = encode s from ⟨s, rfl⟩)
  · rintro ⟨decoder, correct⟩ a b h
    rw [← correct a, ← correct b]
    exact congrArg decoder (Subtype.ext h)

/-- A collision forces an error for every deterministic predictor on this code. -/
theorem forced_error {truth : S → Y} (same : encode x = encode y)
    (different : truth x ≠ truth y) (predict : Code → Y) :
    predict (encode x) ≠ truth x ∨ predict (encode y) ≠ truth y := by
  by_cases h : predict (encode x) = truth x
  · right
    intro h'
    exact different (h.symm.trans ((congrArg predict same).trans h'))
  · exact Or.inl h

/-- Two independent witnesses suffice separately. Removing the first distinguishes
the all-active and first-only states, despite identical initial answers. -/
example :
    let f : Bool × Bool → Unit → Bool × Bool := fun p _ => (false, p.2)
    let obs : Bool × Bool → Unit → Bool := fun p _ => p.1 || p.2
    ¬ Sufficient f obs (fun s => obs s ()) := by
  intro f obs suff
  have h := suff (true, true) (true, false) rfl
  have bad : true = false := congrFun (congrFun h [()]) ()
  cases bad

/-- For one complete path compute the smallest supporting count and largest
opposing count. The empty tail uses a neutral sentinel of 1 for presence. -/
def extrema : List (Nat × Nat) → Nat × Nat
  | [] => (1, 0)
  | [(a,b)] => (a,b)
  | (a,b) :: x :: xs =>
    let rest := extrema (x :: xs)
    (min a rest.1, max b rest.2)

theorem extrema_iff (xs : List (Nat × Nat)) :
    (0 < (extrema xs).1 ∧ (extrema xs).2 = 0) ↔
    ∀ pair ∈ xs, 0 < pair.1 ∧ pair.2 = 0 := by
  induction xs with
  | nil => simp [extrema]
  | cons head tail ih =>
    obtain ⟨a, b⟩ := head
    cases tail with
    | nil => simp [extrema]
    | cons x xs =>
      rw [extrema, List.forall_mem_cons, ← ih]
      dsimp only
      omega

/-- A learned truth table is checked separately on its four Boolean inputs.
Presence is computed AFTER local withdrawals, never used to discard identities. -/
theorem presence_path (model : Bool → Bool → Bool)
    (checked : ∀ a b, model a b = (a && !b)) (xs : List (Nat × Nat)) :
    model (decide (0 < (extrema xs).1)) (decide (0 < (extrema xs).2)) = true ↔
      ∀ pair ∈ xs, 0 < pair.1 ∧ pair.2 = 0 := by
  rw [checked, ← extrema_iff]
  simp

/-- The signed condition is per path, with a disjunction over alternatives. -/
theorem presence_goal (model : Bool → Bool → Bool)
    (checked : ∀ a b, model a b = (a && !b)) (paths : List (List (Nat × Nat))) :
    paths.any (fun xs =>
        model (decide (0 < (extrema xs).1)) (decide (0 < (extrema xs).2))) = true ↔
    ∃ xs ∈ paths, ∀ pair ∈ xs, 0 < pair.1 ∧ pair.2 = 0 := by
  simp only [List.any_eq_true, presence_path model checked]

/-- Reference table in (false,false), (false,true), (true,false), (true,true) order. -/
def presenceTable : Bool → Bool → Bool
  | false, false => false
  | false, true => false
  | true, false => true
  | true, true => false

theorem checked_table (a b : Bool) : presenceTable a b = (a && !b) := by
  cases a <;> cases b <;> rfl

#print axioms checked_table
#print axioms presence_goal
#print axioms inductive_sufficiency
#print axioms factor_iff
#print axioms forced_error
#print axioms stable
end Nabt.RevisionEquivalence

def main : IO Unit := do
  let output := [false, true].flatMap fun a =>
    [false, true].map fun b => Nabt.RevisionEquivalence.presenceTable a b
  IO.println s!"presence={output}"
