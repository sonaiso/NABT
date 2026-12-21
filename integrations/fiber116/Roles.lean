import Std

/-!
Exact finite role program for the pinned Fiber116 exception frames.
The interface starts *after* lexical recognition. A fact has a checked
role and a pair of exact surface and packed tape identifiers. A rejected
binding is separate from a deferred verdict. All statements below are
relative to the supplied rule schema and the source scope witness.
-/
namespace Nabt.Fiber.Roles
set_option autoImplicit false

inductive Key where
  | condition | context | exception | identity | query | rule | singleton | text
  deriving DecidableEq, Repr

inductive Atom where
  | law | target | conditionFact | exceptionFact | queryBound
  | conditionMatches | clearance | deny | grant
  deriving DecidableEq, Repr

inductive Status where
  | deferred | blocked | licensed | conflict
  deriving DecidableEq, Repr

abbrev Live := Key → Bool
abbrev State := Atom → Bool

def snapshot (declared : Bool) (withdraw : Key → Bool) : Live
  | .identity => declared && !(withdraw .identity)
  | .context => declared && !(withdraw .context)
  | .singleton => declared && !(withdraw .singleton)
  | k => !(withdraw k)

def seed (e : Live) : State
  | .law => e .text
  | .target => e .query
  | .conditionFact => e .condition
  | .exceptionFact => e .exception
  | _ => false

/-- u and v compare the respective positive and exception holders to Q.
    Only the previous wave can be used for positive predecessors. -/
def wave (u v : Bool) (e : Live) (s : State) : State
  | .queryBound => s .queryBound || (s .law && s .target && e .rule)
  | .conditionMatches => s .conditionMatches ||
      (u && s .queryBound && s .conditionFact && e .identity && e .context)
  | .clearance => s .clearance ||
      (!v && s .queryBound && s .exceptionFact && e .identity && e .singleton && e .context)
  | .deny => s .deny || (v && s .queryBound && s .exceptionFact && e .identity && e .context)
  | .grant => s .grant || (s .conditionMatches && s .clearance)
  | x => s x

def run (u v : Bool) (e : Live) : Nat → State
  | 0 => seed e
  | n+1 => wave u v e (run u v e n)

def Le (x y : State) := ∀ a, x a = true → y a = true

theorem wave_mono (u v : Bool) (e : Live) (x y : State) (h : Le x y) :
    Le (wave u v e x) (wave u v e y) := by
  intro i
  unfold Le at h
  cases i <;> simp only [wave,Bool.or_eq_true,Bool.and_eq_true] <;> grind

theorem least (u v : Bool) (e : Live) (y : State)
    (base : Le (seed e) y) (closed : Le (wave u v e y) y) (n : Nat) :
    Le (run u v e n) y := by
  induction n with
  | zero => exact base
  | succ n ih => exact fun a ha => closed a (wave_mono u v e _ _ ih a ha)

def bound (e : Live) := e .text && e .query && e .rule

def finalState (u v : Bool) (e : Live) : State
  | .queryBound => bound e
  | .conditionMatches => u && bound e && e .condition && e .identity && e .context
  | .clearance => !v && bound e && e .exception && e .identity && e .singleton && e .context
  | .deny => v && bound e && e .exception && e .identity && e .context
  | .grant => (u && bound e && e .condition && e .identity && e .context) &&
      (!v && bound e && e .exception && e .identity && e .singleton && e .context)
  | x => seed e x

theorem three_waves (u v : Bool) (e : Live) :
    run u v e 3 = finalState u v e := by
  funext a
  cases a <;> simp [run,wave,seed,finalState,bound]

theorem stable (u v : Bool) (e : Live) :
    wave u v e (finalState u v e) = finalState u v e := by
  funext a
  cases a <;> simp [wave,seed,finalState,bound]

theorem complete (u v : Bool) (e : Live) (n : Nat) :
    run u v e (3+n) = finalState u v e := by
  induction n with
  | zero => exact three_waves u v e
  | succ n ih => rw [Nat.add_succ,run,ih,stable]

theorem grounded (u v : Bool) (e : Live) : Le (seed e) (finalState u v e) := by
  intro i
  cases i <;> simp [seed,finalState]

theorem minimum (u v : Bool) (e : Live) (a : Atom) :
    finalState u v e a = true ↔
    ∀ y, Le (seed e) y → Le (wave u v e y) y → y a = true := by
  constructor
  · intro h y hy cy
    rw [← three_waves] at h
    exact least u v e y hy cy 3 a h
  · intro h
    exact h _ (grounded u v e) (by rw [stable]; exact fun _ ha => ha)

def classify (s : State) : Status :=
  match s .grant, s .deny with
  | false,false => .deferred
  | false,true => .blocked
  | true,false => .licensed
  | true,true => .conflict

def verdict (u v : Bool) (e : Live) := classify (run u v e 3)

theorem no_double (u v : Bool) (e : Live) :
    ¬ (run u v e 3 .grant = true ∧ run u v e 3 .deny = true) := by
  rw [three_waves]
  cases v <;> simp [finalState]

theorem no_conflict (u v : Bool) (e : Live) :
    verdict u v e ≠ .conflict := by
  have h := no_double u v e
  unfold verdict classify
  split <;> grind

def blockingKeys : List Key := [.text,.query,.rule,.exception,.identity,.context]
def allKeys : List Key :=
  [.condition,.context,.exception,.identity,.query,.rule,.singleton,.text]

theorem grant_iff (u v : Bool) (e : Live) :
    verdict u v e = .licensed ↔
    u = true ∧ v = false ∧ ∀ k, e k = true := by
  have eq : verdict u v e = .licensed ↔ run u v e 3 .grant = true := by
    have h := no_double u v e
    unfold verdict classify
    split <;> grind
  rw [eq,three_waves]
  simp only [finalState,bound,Bool.and_eq_true,Bool.not_eq_true']
  constructor
  · intro h
    exact ⟨by grind,by grind,by intro k; cases k <;> grind⟩
  · rintro ⟨hu,hv,he⟩
    simp [hu,hv,he]

theorem deny_iff (u v : Bool) (e : Live) :
    verdict u v e = .blocked ↔
    v = true ∧ ∀ k ∈ blockingKeys, e k = true := by
  have eq : verdict u v e = .blocked ↔ run u v e 3 .deny = true := by
    have h := no_double u v e
    unfold verdict classify
    split <;> grind
  rw [eq,three_waves]
  simp [finalState,bound,blockingKeys]
  grind

theorem unscoped (u v : Bool) (cut : Key → Bool) :
    verdict u v (snapshot false cut) = .deferred := by
  simp [verdict,three_waves,classify,finalState,snapshot]

theorem context_needed (u v : Bool) (e : Live) (h : e .context = false) :
    verdict u v e = .deferred ∧
    run u v e 3 .conditionMatches = false ∧ run u v e 3 .clearance = false := by
  simp [verdict,three_waves,classify,finalState,h]

theorem licensed_after_cuts (u v declared : Bool) (cut : Key → Bool) :
    verdict u v (snapshot declared cut) = .licensed ↔
    declared = true ∧ u = true ∧ v = false ∧ ∀ k, cut k = false := by
  rw [grant_iff]
  constructor
  · rintro ⟨hu,hv,h⟩
    have hc := h .context
    simp [snapshot] at hc
    exact ⟨hc.1,hu,hv,by intro k; specialize h k; cases k <;> simp_all [snapshot]⟩
  · rintro ⟨hd,hu,hv,h⟩
    exact ⟨hu,hv,by intro k; cases k <;> simp [snapshot,hd,h]⟩

theorem blocked_after_cuts (u v declared : Bool) (cut : Key → Bool) :
    verdict u v (snapshot declared cut) = .blocked ↔
    declared = true ∧ v = true ∧ ∀ k ∈ blockingKeys, cut k = false := by
  rw [deny_iff]
  simp [blockingKeys,snapshot]
  grind

/-- Deferral is neither a negative finding nor a conflict. This is the
    remaining case after the two positive evidence tests. -/
theorem deferred_after_cuts (u v declared : Bool) (cut : Key → Bool) :
    verdict u v (snapshot declared cut) = .deferred ↔
    ¬ (declared = true ∧ u = true ∧ v = false ∧ ∀ k, cut k = false) ∧
    ¬ (declared = true ∧ v = true ∧ ∀ k ∈ blockingKeys, cut k = false) := by
  rw [← licensed_after_cuts,← blocked_after_cuts u]
  have h := no_conflict u v (snapshot declared cut)
  cases eq : verdict u v (snapshot declared cut) <;> grind

structure Token where
  word : String
  packed : String
  deriving DecidableEq

inductive Fact where
  | condition (x : Token)
  | exception (x : Token)

def same (x y : Token) := decide (x.word = y.word) && decide (x.packed = y.packed)

theorem same_iff (x y : Token) : same x y = true ↔ x = y := by
  cases x
  cases y
  simp [same]

def bind (l r : Fact) (q : Token) : Option (Bool × Bool) :=
  match l,r with
  | .condition a, .exception b | .exception b, .condition a => some (same a q,same b q)
  | _,_ => none

theorem order_invariant (l r : Fact) (q : Token) : bind l r q = bind r l q := by
  cases l <;> cases r <;> rfl

def receive (l r : Fact) (q : Token) (declared : Bool) (cut : Key → Bool)
    (score : Option Int) : Option (Status × Option Int) :=
  (bind l r q).map fun p =>
    (verdict p.1 p.2 (snapshot declared cut),
     if declared && !(allKeys.any cut) then score else none)

theorem order_and_score (l r : Fact) (q : Token) (d : Bool) (cut : Key → Bool)
    (s t : Option Int) :
    (receive l r q d cut s).map Prod.fst = (receive r l q d cut t).map Prod.fst := by
  unfold receive
  rw [order_invariant l r q]
  cases bind r l q <;> rfl

theorem scoped_binding (a b q : Token) (d : Bool) (cut : Key → Bool) (score : Option Int) :
    (receive (.condition a) (.exception b) q d cut score).map Prod.fst = some .licensed ↔
      d = true ∧ a = q ∧ b ≠ q ∧ ∀ k, cut k = false := by
  have ne : same b q = false ↔ b ≠ q := by simp [Bool.eq_false_iff,same_iff]
  simp only [receive,bind,Option.map_some,Option.some.injEq,licensed_after_cuts,same_iff,ne]

theorem scoped_blocker (a b q : Token) (d : Bool) (cut : Key → Bool) (score : Option Int) :
    (receive (.condition a) (.exception b) q d cut score).map Prod.fst = some .blocked ↔
      d = true ∧ b = q ∧ ∀ k ∈ blockingKeys, cut k = false := by
  simp only [receive,bind,Option.map_some,Option.some.injEq,blocked_after_cuts,same_iff]

theorem clear_advisory (l r : Fact) (q : Token) (d : Bool) (cut : Key → Bool)
    (score : Option Int) (lost : d = false ∨ ∃ k, cut k = true) :
    receive l r q d cut score = receive l r q d cut none := by
  rcases lost with hd|⟨k,hk⟩
  · simp [receive,hd]
  · have live : allKeys.any cut = true := List.any_eq_true.mpr
      ⟨k,by cases k <;> simp [allKeys],hk⟩
    simp [receive,live]

def looseKeys : List Key := [.condition,.exception,.query,.rule,.text]

def maskFrom {α : Type} (order : List α) (v : α → Bool) : Nat :=
  order.foldr (fun k n => (if v k then 1 else 0) + 2 * n) 0

def atomMask (s : State) : Nat :=
  maskFrom [.law,.target,.conditionFact,.exceptionFact,.queryBound,
     .conditionMatches,.clearance,.deny,.grant] s

def delta (x y : State) : Nat := atomMask (fun a => y a && !(x a))

def report : Status → String
  | .deferred => "DEFER"
  | .blocked => "BLOCKED"
  | .licensed => "LICENSED"
  | .conflict => "CONFLICT"

def row (d u v : Bool) (m : Nat) : String :=
  let keys := if d then allKeys else looseKeys
  let env := snapshot d (fun k => !(m.testBit (keys.idxOf k)))
  let h := run u v env
  let bit := fun b : Bool => if b then 1 else 0
  s!"{bit d},{bit u},{bit v},{m},{report (verdict u v env)},{atomMask (h 0)},{delta (h 0) (h 1)},{delta (h 1) (h 2)},{delta (h 2) (h 3)}"

def emit : IO Unit := do
  IO.println "declared,u,v,mask,status,seed,wave1,wave2,wave3"
  for d in [false,true] do
    for u in [false,true] do
      for v in [false,true] do
        for m in List.range (if d then 256 else 32) do
          IO.println (row d u v m)

end Nabt.Fiber.Roles

def main : IO Unit := Nabt.Fiber.Roles.emit
