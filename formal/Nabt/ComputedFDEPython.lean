import Nabt.ComputedFDEPythonSource
import Nabt.ComputedGoalContract

/- Source-bound refinement of the accepted pure Python AST. Extractor, CPython,
source trust, staged graph assembly and I/O plumbing remain explicit boundaries. -/
namespace Nabt.ComputedFDEPython
open Nabt.ComputedFDE
open Nabt.ComputedFDEPythonSemantics
open Nabt.ComputedFDEPythonSource

theorem extracted_neg_refines (a : Value) :
    evalPair extractedKernel.negation [a] = vnot a := by cases a; rfl

theorem extracted_conj_refines (a b : Value) :
    evalPair extractedKernel.conjunction [a,b] = vand a b := by cases a; cases b; rfl

theorem extracted_disj_refines (a b : Value) :
    evalPair extractedKernel.disjunction [a,b] = vor a b := by cases a; cases b; rfl

/-- Arbitrary finite input and arbitrary algebra; not finite testing. -/
theorem python_fold_refines_algebra {α : Type} (algebra : Algebra α)
    (environment : Nat → α) (formula : Formula) :
    executePythonFold extractedKernel.fold algebra environment formula =
      algebraFold algebra environment formula := by
  induction formula with
  | atom n => rfl
  | neg a ih => simpa [executePythonFold, algebraFold, extractedKernel] using congrArg algebra.neg ih
  | conj a b ia ib =>
      change algebra.conj (executePythonFold extractedKernel.fold algebra environment a)
        (executePythonFold extractedKernel.fold algebra environment b) =
        algebra.conj (algebraFold algebra environment a) (algebraFold algebra environment b)
      rw [ia, ib]
  | disj a b ia ib =>
      change algebra.disj (executePythonFold extractedKernel.fold algebra environment a)
        (executePythonFold extractedKernel.fold algebra environment b) =
        algebra.disj (algebraFold algebra environment a) (algebraFold algebra environment b)
      rw [ia, ib]

/-- The extracted pure Python evaluator computes the FDE specification. -/
theorem python_evaluate_refines_fde (environment : Nat → Value) (formula : Formula) :
    executePython extractedKernel environment formula = evaluate environment formula := by
  unfold executePython
  rw [python_fold_refines_algebra]
  change algebraFold ⟨vnot, vand, vor⟩ environment formula = evaluate environment formula
  induction formula with
  | atom n => rfl
  | neg a ih => simpa [algebraFold, evaluate] using congrArg vnot ih
  | conj a b ia ib => simp [algebraFold, evaluate, ia, ib]
  | disj a b ia ib => simp [algebraFold, evaluate, ia, ib]

/-- The generic source fold instantiated with the independently proved support algebra. -/
theorem python_fold_provenance (environment : Nat → Provenance) (formula : Formula) :
    executePythonFold extractedKernel.fold ⟨pnot,pand,por⟩ environment formula =
      provenance environment formula := by
  rw [python_fold_refines_algebra]
  induction formula with
  | atom n => rfl
  | neg a ih => simpa [algebraFold, provenance] using congrArg pnot ih
  | conj a b ia ib => simp [algebraFold, provenance, ia, ib]
  | disj a b ia ib => simp [algebraFold, provenance, ia, ib]

theorem python_provenance_value_refines (available : Nat → Bool)
    (environment : Nat → Provenance) (formula : Formula) :
    interpret available (executePythonFold extractedKernel.fold ⟨pnot,pand,por⟩ environment formula) =
      evaluate (fun n => interpret available (environment n)) formula := by
  rw [python_fold_provenance]
  exact formula_provenance_exact available environment formula

theorem python_positive_completion_exact (available : Nat → Bool)
    (environment : Nat → Provenance) (formula : Formula) (added : Support) :
    (interpret (extend available added)
      (executePythonFold extractedKernel.fold ⟨pnot,pand,por⟩ environment formula)).pos = true ↔
    ∃ plan ∈ minimalPlans available (provenance environment formula).pos, Nabt.ComputedFDE.Subset plan added := by
  rw [python_provenance_value_refines]
  exact formula_positive_completion_exact available environment formula added

theorem python_negative_completion_exact (available : Nat → Bool)
    (environment : Nat → Provenance) (formula : Formula) (added : Support) :
    (interpret (extend available added)
      (executePythonFold extractedKernel.fold ⟨pnot,pand,por⟩ environment formula)).neg = true ↔
    ∃ plan ∈ minimalPlans available (provenance environment formula).neg, Nabt.ComputedFDE.Subset plan added := by
  rw [python_provenance_value_refines]
  exact formula_negative_completion_exact available environment formula added

theorem python_no_explosion :
    (executePython extractedKernel (fun n => if n = 0 then B else N) (.atom 0)).pos = true ∧
    (executePython extractedKernel (fun n => if n = 0 then B else N) (.neg (.atom 0))).pos = true ∧
    (executePython extractedKernel (fun n => if n = 0 then B else N) (.atom 1)).pos = false := by
  simp [python_evaluate_refines_fde, evaluate, B, N, vnot]

theorem python_clean_refines (value : Value) :
    evalBit [value] extractedKernel.goalClean = uncontested value := by
  cases value; rfl

theorem python_all_clean_refines (values : List Value) :
    executePythonAllClean extractedKernel values = values.all uncontested := by
  induction values with
  | nil => rfl
  | cons value values ih =>
      simp [executePythonAllClean, python_clean_refines, ih]

theorem python_alternatives_refine (plans : List (List Value)) :
    executePythonAlternatives extractedKernel plans =
      plans.any (fun plan => plan.all uncontested) := by
  induction plans with
  | nil => rfl
  | cons plan plans ih =>
      simp [executePythonAlternatives, python_all_clean_refines, ih]

/-- The source-bound finite-list program includes alternative plans and both
receipt guards. How the enclosing owner assembles guards and pairs is external. -/
theorem python_goal_complete_refines (value : Value) (plans : List (List Value))
    (current verified : Bool) :
    executePythonGoal extractedKernel value plans current verified =
      Nabt.ComputedGoalContract.goalPlansDone value plans current verified := by
  simp [executePythonGoal, Nabt.ComputedGoalContract.goalPlansDone,
    python_clean_refines, python_alternatives_refine]

theorem python_goal_complete_exact (value : Value) (plans : List (List Value))
    (current verified : Bool) :
    executePythonGoal extractedKernel value plans current verified = true ↔
      current = true ∧ verified = true ∧ uncontested value = true ∧
      ∃ plan ∈ plans, ∀ dependency ∈ plan, uncontested dependency = true := by
  rw [python_goal_complete_refines]
  exact Nabt.ComputedGoalContract.goal_plans_done_exact value plans current verified

end Nabt.ComputedFDEPython
