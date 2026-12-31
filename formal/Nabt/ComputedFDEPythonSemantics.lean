import Nabt.ComputedFDE

/-!
Deep embedding of the accepted pure fragment in verified_kernel.py: pair
projection, Boolean and/or, constructor dispatch, direct structural recursion,
and algebra callbacks. The extractor and Python runtime remain explicit trust.
-/
namespace Nabt.ComputedFDEPythonSemantics
open Nabt.ComputedFDE

inductive BitExpr where
  | get : Nat → Nat → BitExpr
  | band : BitExpr → BitExpr → BitExpr
  | bor : BitExpr → BitExpr → BitExpr
  | bnot : BitExpr → BitExpr
  deriving DecidableEq, Repr
structure PairCode where
  first : BitExpr
  second : BitExpr
  deriving DecidableEq, Repr

def evalBit (arguments : List Value) : BitExpr → Bool
  | .get arg bit =>
      let value := arguments[arg]?.getD N
      if bit = 0 then value.pos else value.neg
  | .band a b => evalBit arguments a && evalBit arguments b
  | .bor a b => evalBit arguments a || evalBit arguments b
  | .bnot a => !(evalBit arguments a)

def evalPair (code : PairCode) (arguments : List Value) : Value :=
  ⟨evalBit arguments code.first, evalBit arguments code.second⟩

inductive BinaryOp where
  | conjunction | disjunction
  deriving DecidableEq, Repr
structure BinaryCode where
  operation : BinaryOp
  firstIsRight : Bool
  secondIsRight : Bool
  deriving DecidableEq, Repr
structure FoldCode where
  negateChild : Bool
  conjunction : BinaryCode
  disjunction : BinaryCode
  deriving DecidableEq, Repr
structure Algebra (α : Type) where
  neg : α → α
  conj : α → α → α
  disj : α → α → α

def runBinary {α : Type} (code : BinaryCode) (algebra : Algebra α) (left right : α) : α :=
  let first := if code.firstIsRight then right else left
  let second := if code.secondIsRight then right else left
  match code.operation with
  | .conjunction => algebra.conj first second
  | .disjunction => algebra.disj first second

/-- Operational meaning of the extracted Python constructor-dispatch fold. -/
def executePythonFold {α : Type} (code : FoldCode) (algebra : Algebra α)
    (environment : Nat → α) : Formula → α
  | .atom n => environment n
  | .neg a =>
      let child := executePythonFold code algebra environment a
      if code.negateChild then algebra.neg child else child
  | .conj a b => runBinary code.conjunction algebra
      (executePythonFold code algebra environment a) (executePythonFold code algebra environment b)
  | .disj a b => runBinary code.disjunction algebra
      (executePythonFold code algebra environment a) (executePythonFold code algebra environment b)

/-- Independent mathematical catamorphism. -/
def algebraFold {α : Type} (algebra : Algebra α) (environment : Nat → α) : Formula → α
  | .atom n => environment n
  | .neg a => algebra.neg (algebraFold algebra environment a)
  | .conj a b => algebra.conj (algebraFold algebra environment a) (algebraFold algebra environment b)
  | .disj a b => algebra.disj (algebraFold algebra environment a) (algebraFold algebra environment b)

structure KernelCode where
  negation : PairCode
  conjunction : PairCode
  disjunction : PairCode
  fold : FoldCode
  goalClean : BitExpr
  deriving DecidableEq, Repr

def executePython (code : KernelCode) (environment : Nat → Value) (formula : Formula) : Value :=
  executePythonFold code.fold
    ⟨fun value => evalPair code.negation [value],
     fun left right => evalPair code.conjunction [left, right],
     fun left right => evalPair code.disjunction [left, right]⟩ environment formula

/-- Accepted Python finite-list recursion, with its exact empty-list cases. -/
def executePythonAllClean (code : KernelCode) : List Value → Bool
  | [] => true
  | value :: values => evalBit [value] code.goalClean && executePythonAllClean code values

def executePythonAlternatives (code : KernelCode) : List (List Value) → Bool
  | [] => false
  | plan :: plans => executePythonAllClean code plan || executePythonAlternatives code plans

/-- Guards refer to the independently assembled current receipt and its verifier.
Their truth is an input here, not a proof of the Python receipt implementation. -/
def executePythonGoal (code : KernelCode) (value : Value) (plans : List (List Value))
    (current verified : Bool) : Bool :=
  current && verified && evalBit [value] code.goalClean && executePythonAlternatives code plans

end Nabt.ComputedFDEPythonSemantics
