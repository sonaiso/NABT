import Nabt.A116PackingPythonSemantics

/- A narrow extension for the installed decoder loop. The expression language
   is reused unchanged. validate_cell is modeled for natural results only.
   Python objects, slicing, framing builtins and AST extraction are boundaries. -/
namespace Nabt.A116UnpackSemantics
open A116PackingPythonSemantics

structure Code where
  append : Expr
  increment : Expr
  threshold : Nat
  decrement : Expr
  emission : Expr
  retain : Expr
  deriving DecidableEq, Repr

structure State where
  buffer : Nat
  width : Nat
  cells : List Nat
  deriving DecidableEq, Repr

inductive Result where
  | ok : State → Result
  | outsideDomain : Nat → Result
  | exhausted : Result
  deriving DecidableEq, Repr

structure Machine where
  threshold : Nat
  append : State → Fin 256 → State
  pop : State → State × Nat

def extractedMachine (c : Code) : Machine where
  threshold := c.threshold
  append := fun s a =>
    let e : Env := ⟨eval ⟨s.buffer,s.width,a.val⟩ c.append,s.width,a.val⟩
    {s with buffer := e.buffer, width := eval e c.increment}
  pop := fun s =>
    let e : Env := ⟨s.buffer,eval ⟨s.buffer,s.width,0⟩ c.decrement,0⟩
    let a := eval e c.emission
    (⟨eval e c.retain,e.bits,s.cells ++ [a]⟩,a)

def arithmeticMachine : Machine where
  threshold := 7
  append := fun s a => ⟨s.buffer * 256 + a.val,s.width + 8,s.cells⟩
  pop := fun s =>
    let width := s.width - 7
    let a := (s.buffer / 2 ^ width) % 128
    (⟨s.buffer % 2 ^ width,width,s.cells ++ [a]⟩,a)

def active (m : Machine) (count : Nat) (s : State) : Prop :=
  m.threshold ≤ s.width ∧ s.cells.length < count
instance (m : Machine) (count : Nat) (s : State) : Decidable (active m count s) :=
  inferInstanceAs (Decidable (_ ∧ _))

/-- Resource fuel is proof machinery, not a new Python error. Its impossibility
    is proved separately before relating this function to the source while. -/
def drain (m : Machine) (count : Nat) : Nat → State → Result
  | 0,s => if active m count s then .exhausted else .ok s
  | fuel+1,s =>
    if active m count s then
      let pair := m.pop s
      if pair.2 < 116 then drain m count fuel pair.1 else .outsideDomain pair.2
    else .ok s

/-- Source big-step semantics: guard, validate_cell error, or a real iteration. -/
inductive While (m : Machine) (count : Nat) : State → Result → Prop where
  | done (s) (h : ¬ active m count s) : While m count s (.ok s)
  | invalid (s) (h : active m count s) (bad : ¬ (m.pop s).2 < 116) :
      While m count s (.outsideDomain (m.pop s).2)
  | more (s result) (h : active m count s) (good : (m.pop s).2 < 116)
      (tail : While m count (m.pop s).1 result) : While m count s result

def run (m : Machine) (count : Nat) (s : State) : List (Fin 256) → Result
  | [] => .ok s
  | b :: rest =>
    let next := m.append s b
    match drain m count (next.width+1) next with
    | .ok final => run m count final rest
    | .outsideDomain a => .outsideDomain a
    | .exhausted => .exhausted

def empty : State := ⟨0,0,[]⟩

inductive Loop (m : Machine) (count : Nat) : State → List (Fin 256) → Result → Prop where
  | nil (s) : Loop m count s [] (.ok s)
  | next (s final result b rest)
      (head : While m count (m.append s b) (.ok final))
      (tail : Loop m count final rest result) : Loop m count s (b::rest) result
  | invalid (s a b rest)
      (head : While m count (m.append s b) (.outsideDomain a)) :
      Loop m count s (b::rest) (.outsideDomain a)

end Nabt.A116UnpackSemantics
