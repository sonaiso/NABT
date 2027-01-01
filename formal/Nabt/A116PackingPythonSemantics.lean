import Nabt.A116Packing

/- Exact natural-number expression subset used by the installed pack_cells body.
   Python validation, object semantics and framing builtins remain outside this model. -/
namespace Nabt.A116PackingPythonSemantics

inductive Expr where
  | lit : Nat → Expr
  | buffer | bits | atom
  | add : Expr → Expr → Expr
  | sub : Expr → Expr → Expr
  | shl : Expr → Expr → Expr
  | shr : Expr → Expr → Expr
  | band : Expr → Expr → Expr
  | bor : Expr → Expr → Expr
  deriving DecidableEq, Repr

structure Env where
  buffer : Nat
  bits : Nat
  atom : Nat

def eval (e : Env) : Expr → Nat
  | .lit n => n
  | .buffer => e.buffer
  | .bits => e.bits
  | .atom => e.atom
  | .add a b => eval e a + eval e b
  | .sub a b => eval e a - eval e b
  | .shl a b => eval e a <<< eval e b
  | .shr a b => eval e a >>> eval e b
  | .band a b => eval e a &&& eval e b
  | .bor a b => eval e a ||| eval e b

structure Code where
  append : Expr
  increment : Expr
  threshold : Nat
  decrement : Expr
  emission : Expr
  retain : Expr
  padding : Expr
  deriving DecidableEq, Repr

/-- One while iteration, used only after the at-most-one-drain invariant. -/
def executeOnce (c : Code) (buffer width atom : Nat) : Nabt.A116Packing.Step :=
  let e₁ : Env := ⟨eval ⟨buffer, width, atom⟩ c.append, width, atom⟩
  let e₂ := {e₁ with bits := eval e₁ c.increment}
  if c.threshold ≤ e₂.bits then
    let e₃ := {e₂ with bits := eval e₂ c.decrement}
    ⟨eval e₃ c.retain, e₃.bits, some (eval e₃ c.emission)⟩
  else ⟨e₂.buffer, e₂.bits, none⟩

def finish (c : Code) (s : Nabt.A116Packing.Stream) : List Nat :=
  if s.width = 0 then s.bytes
  else s.bytes ++ [eval ⟨s.buffer, s.width, 0⟩ c.padding]

def beforeDrain (c : Code) (buffer width atom : Nat) : Env :=
  let e₁ : Env := ⟨eval ⟨buffer, width, atom⟩ c.append, width, atom⟩
  {e₁ with bits := eval e₁ c.increment}

def afterDecrement (c : Code) (e : Env) : Env :=
  {e with bits := eval e c.decrement}

def afterDrain (c : Code) (e : Env) : Env :=
  let next := afterDecrement c e
  {next with buffer := eval next c.retain}

/-- Big-step semantics of the source while loop; no assumed fixed fuel. -/
inductive Drain (c : Code) : Env → Env → List Nat → Prop where
  | done (e) (h : e.bits < c.threshold) : Drain c e e []
  | more (e final rest) (h : c.threshold ≤ e.bits)
      (tail : Drain c (afterDrain c e) final rest) :
      Drain c e final (eval (afterDecrement c e) c.emission :: rest)

end Nabt.A116PackingPythonSemantics
