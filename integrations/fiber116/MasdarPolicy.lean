import Std

/-!
Conditional policy for masdar references. The finite input inventory contains
only **positive, direct dictionary evidence** for the exact form, verb, sense
and kind at the given source reference. Source validation, lexical identity,
normalization and rule matching are hypotheses. A surface match alone does
not supply such an entry. The output concerns lexical candidates only and
has no verdict about an event, intention, causation or responsibility.

The scalar comparator is total even on inconsistent input flags. The scoped
evaluator below derives both evidence flags from the same active inventory.
-/
namespace MasdarPolicy
set_option autoImplicit false

inductive Status where
  | CONFLICT | BLOCKED | DEFER | ATTESTED | ANALOGY
  deriving DecidableEq, Repr

/-- An inhibitor is decisive even if other prerequisites are missing.
An exact positive witness at that point makes the conflict explicit. -/
def decideForm (ready blocked attested sameScope regular : Bool) : Status :=
  if blocked then (if attested then .CONFLICT else .BLOCKED)
  else if !ready then .DEFER
  else if attested then .ATTESTED
  else if sameScope || !regular then .DEFER
  else .ANALOGY

theorem missing_prerequisite (b a s g : Bool) :
    decideForm false b a s g =
      (if b then (if a then .CONFLICT else .BLOCKED) else .DEFER) := by
  cases b <;> rfl

theorem conflict_even_when_incomplete (r s g : Bool) :
    decideForm r true true s g = .CONFLICT := by rfl

theorem attested_iff (r b a s g : Bool) :
    decideForm r b a s g = .ATTESTED ↔ r = true ∧ b = false ∧ a = true := by
  cases r <;> cases b <;> cases a <;> cases s <;> cases g <;> decide

theorem analogy_iff (r b a s g : Bool) :
    decideForm r b a s g = .ANALOGY ↔
      r = true ∧ b = false ∧ a = false ∧ s = false ∧ g = true := by
  cases r <;> cases b <;> cases a <;> cases s <;> cases g <;> decide

structure Scope where
  verb : String
  sense : String
  kind : String
  deriving DecidableEq

structure Form where
  scope : Scope
  realization : String
  deriving DecidableEq

structure Entry where
  form : Form
  sourceRef : String
  deriving DecidableEq

abbrev Active := Entry → Bool

def exactHit (db : List Entry) (live : Active) (f : Form) : Bool :=
  db.any (fun e => live e && decide (e.form = f))

def scopeHit (db : List Entry) (live : Active) (k : Scope) : Bool :=
  db.any (fun e => live e && decide (e.form.scope = k))

def assess (db : List Entry) (live : Active) (f : Form)
    (ready blocked regular : Bool) : Status :=
  decideForm ready blocked (exactHit db live f) (scopeHit db live f.scope) regular

theorem exact_iff (db : List Entry) (live : Active) (f : Form) :
    exactHit db live f = true ↔ ∃ e ∈ db, live e = true ∧ e.form = f := by
  simp [exactHit, List.any_eq_true]

theorem scoped_iff (db : List Entry) (live : Active) (k : Scope) :
    scopeHit db live k = true ↔ ∃ e ∈ db, live e = true ∧ e.form.scope = k := by
  simp [scopeHit, List.any_eq_true]

theorem exact_implies_scope (db : List Entry) (live : Active) (f : Form)
    (h : exactHit db live f = true) : scopeHit db live f.scope = true := by
  obtain ⟨e, he, hl, hf⟩ := (exact_iff db live f).mp h
  exact (scoped_iff db live f.scope).mpr ⟨e, he, hl, congrArg Form.scope hf⟩

theorem attested_exactly (db : List Entry) (live : Active) (f : Form) (r b g : Bool) :
    assess db live f r b g = .ATTESTED ↔
      r = true ∧ b = false ∧ ∃ e ∈ db, live e = true ∧ e.form = f := by
  rw [assess, attested_iff, exact_iff]

theorem witness_preempts_analogy (db : List Entry) (live : Active) (f : Form)
    (r b g : Bool) (e : Entry) (he : e ∈ db) (hl : live e = true)
    (hk : e.form.scope = f.scope) : assess db live f r b g ≠ .ANALOGY := by
  intro ha
  have hs := (scoped_iff db live f.scope).mpr ⟨e, he, hl, hk⟩
  have hn := (analogy_iff _ _ _ _ _).mp ha
  exact Bool.noConfusion (hs.symm.trans hn.2.2.2.1)

/-- Every supported alternative survives. No uniqueness is assumed or inferred. -/
theorem two_supported_forms (db : List Entry) (live : Active) (a b : Entry)
    (ha : a ∈ db) (hb : b ∈ db) (la : live a = true) (lb : live b = true)
    (ga gb : Bool) :
    assess db live a.form true false ga = .ATTESTED ∧
    assess db live b.form true false gb = .ATTESTED := by
  exact ⟨(attested_exactly _ _ _ _ _ _).mpr ⟨rfl, rfl, a, ha, la, rfl⟩,
         (attested_exactly _ _ _ _ _ _).mpr ⟨rfl, rfl, b, hb, lb, rfl⟩⟩

/-- Withdraw one identified entry, leaving the source ledger intact. -/
def withdraw (live : Active) (e : Entry) : Active :=
  fun w => if w = e then false else live w

def restore (live : Active) (e : Entry) : Active :=
  fun w => if w = e then true else live w

theorem withdrawal_support (db : List Entry) (live : Active) (e : Entry)
    (f : Form) (r b g : Bool) :
    assess db (withdraw live e) f r b g = .ATTESTED ↔
      r = true ∧ b = false ∧ ∃ w ∈ db, w ≠ e ∧ live w = true ∧ w.form = f := by
  rw [attested_exactly]
  simp [withdraw, and_assoc]

theorem last_witness_removed (db : List Entry) (live : Active) (e : Entry)
    (only : ∀ w ∈ db, live w = true → w.form = e.form → w = e)
    (r b g : Bool) : assess db (withdraw live e) e.form r b g ≠ .ATTESTED := by
  intro h
  obtain ⟨_, _, w, hw, hn, hl, hf⟩ := (withdrawal_support _ _ _ _ _ _ _).mp h
  exact hn (only w hw hl hf)

theorem unrelated_unchanged (db : List Entry) (live : Active) (e : Entry)
    (f : Form) (r b g : Bool) (hne : e.form.scope ≠ f.scope) :
    assess db (withdraw live e) f r b g = assess db live f r b g := by
  have hf : e.form ≠ f := fun h => hne (congrArg Form.scope h)
  have hx : (fun w => withdraw live e w && decide (w.form = f)) =
      (fun w => live w && decide (w.form = f)) := by
    funext w
    by_cases h : w = e
    · subst w
      simp [hf, withdraw]
    · simp [withdraw, h]
  have hs : (fun w => withdraw live e w && decide (w.form.scope = f.scope)) =
      (fun w => live w && decide (w.form.scope = f.scope)) := by
    funext w
    by_cases h : w = e
    · subst w
      simp [hne, withdraw]
    · simp [withdraw, h]
  unfold assess exactHit scopeHit
  rw [hx, hs]

theorem restore_active (live : Active) (e : Entry) (hl : live e = true) :
    restore (withdraw live e) e = live := by
  funext w
  by_cases h : w = e
  · subst w
    simp [restore, hl]
  · simp [restore, withdraw, h]

theorem replay (db : List Entry) (live : Active) (e : Entry) (hl : live e = true)
    (f : Form) (r b g : Bool) :
    assess db (restore (withdraw live e) e) f r b g = assess db live f r b g := by
  rw [restore_active live e hl]

def emit : IO Unit := do
  let bits := [false, true]
  for r in bits do
    for b in bits do
      for a in bits do
        for s in bits do
          for g in bits do
            let label := match decideForm r b a s g with
              | .CONFLICT => "CONFLICT"
              | .BLOCKED => "BLOCKED"
              | .DEFER => "DEFER"
              | .ATTESTED => "ATTESTED"
              | .ANALOGY => "ANALOGY"
            IO.println s!"{r.toNat}\t{b.toNat}\t{a.toNat}\t{s.toNat}\t{g.toNat}\t{label}"

end MasdarPolicy

def main : IO Unit := MasdarPolicy.emit
