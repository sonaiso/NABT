/-!
SLGE's small typed semantic core. This file proves the Lean source-AST to IR
lowering theorem for the included integer/Boolean expression fragment.
It deliberately does not claim Python implementation refinement or Arabic
parser completeness.
-/

namespace SLGE

inductive Ty where
  | int
  | bool
  deriving DecidableEq, Repr

abbrev Val : Ty → Type
  | .int => Int
  | .bool => Bool

inductive Expr : Ty → Type where
  | int (n : Int) : Expr .int
  | bool (b : Bool) : Expr .bool
  | add (a b : Expr .int) : Expr .int
  | mul (a b : Expr .int) : Expr .int
  | le (a b : Expr .int) : Expr .bool
  | and (a b : Expr .bool) : Expr .bool
  | not (a : Expr .bool) : Expr .bool
  | ite {t : Ty} (c : Expr .bool) (yes no : Expr t) : Expr t
  deriving Repr

def eval : Expr t → Val t
  | .int n => n
  | .bool b => b
  | .add a b => Int.add (eval a) (eval b)
  | .mul a b => Int.mul (eval a) (eval b)
  | .le a b => decide ((eval a : Int) ≤ (eval b : Int))
  | .and a b => eval a && eval b
  | .not a => !eval a
  | .ite c yes no => if eval c = true then eval yes else eval no

inductive IR : Ty → Type where
  | literalInt (n : Int) : IR .int
  | literalBool (b : Bool) : IR .bool
  | callAdd (a b : IR .int) : IR .int
  | callMul (a b : IR .int) : IR .int
  | callLe (a b : IR .int) : IR .bool
  | callAnd (a b : IR .bool) : IR .bool
  | callNot (a : IR .bool) : IR .bool
  | select {t : Ty} (c : IR .bool) (yes no : IR t) : IR t
  deriving Repr

def lower : Expr t → IR t
  | .int n => .literalInt n
  | .bool b => .literalBool b
  | .add a b => .callAdd (lower a) (lower b)
  | .mul a b => .callMul (lower a) (lower b)
  | .le a b => .callLe (lower a) (lower b)
  | .and a b => .callAnd (lower a) (lower b)
  | .not a => .callNot (lower a)
  | .ite c yes no => .select (lower c) (lower yes) (lower no)

def runIR : IR t → Val t
  | .literalInt n => n
  | .literalBool b => b
  | .callAdd a b => Int.add (runIR a) (runIR b)
  | .callMul a b => Int.mul (runIR a) (runIR b)
  | .callLe a b => decide ((runIR a : Int) ≤ (runIR b : Int))
  | .callAnd a b => runIR a && runIR b
  | .callNot a => !runIR a
  | .select c yes no => if runIR c = true then runIR yes else runIR no

theorem lowering_preserves_semantics (e : Expr t) : runIR (lower e) = eval e := by
  induction e <;> simp [lower, runIR, eval, *]

theorem typed_ir_never_changes_value_type (e : Expr t) :
    ∃ value : Val t, runIR (lower e) = value := by
  exact ⟨eval e, lowering_preserves_semantics e⟩

theorem add_associative (a b c : Expr .int) :
    eval (.add (.add a b) c) = eval (.add a (.add b c)) := by
  change Int.add (Int.add (eval a) (eval b)) (eval c) =
    Int.add (eval a) (Int.add (eval b) (eval c))
  exact Int.add_assoc (eval a) (eval b) (eval c)

theorem multiply_associative (a b c : Expr .int) :
    eval (.mul (.mul a b) c) = eval (.mul a (.mul b c)) := by
  change Int.mul (Int.mul (eval a) (eval b)) (eval c) =
    Int.mul (eval a) (Int.mul (eval b) (eval c))
  exact Int.mul_assoc (eval a) (eval b) (eval c)

theorem boolean_and_idempotent (a : Expr .bool) :
    eval (.and a a) = eval a := by
  cases h : eval a <;> simp [eval, h]

end SLGE
