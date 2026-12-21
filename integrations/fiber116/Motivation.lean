import Std

/-!
A finite exercise over already interpreted clauses. A pass flag abbreviates
current clean evidence at that dependency. The parser, clause ordering,
lexical cue choice and scope assignment are external obligations.
-/
namespace Motivation

inductive Relation where
  | drink | eat | run | embrace | pray | prostrate
  deriving DecidableEq

inductive Orientation where
  | organic | survival | kin | reverence
  deriving DecidableEq

inductive Outcome where
  | quenched | satiated | escaped | connected | humbled
  deriving DecidableEq

def relations : List Relation := [.drink, .eat, .run, .embrace, .pray, .prostrate]
def orientations : List Orientation := [.organic, .survival, .kin, .reverence]

def goal : Relation → Orientation → Option Outcome
  | .drink, .organic => some .quenched
  | .eat, .organic => some .satiated
  | .run, .survival => some .escaped
  | .embrace, .kin => some .connected
  | .pray, .reverence | .prostrate, .reverence => some .humbled
  | _, _ => none

theorem four_distinct : orientations.length = 4 ∧ orientations.Nodup := by decide

theorem exhaustive (r : Relation) (o : Orientation) :
    r ∈ relations ∧ o ∈ orientations := by
  cases r <;> cases o <;> decide

theorem no_repeated_rows : relations.Nodup ∧ orientations.Nodup := by decide

/-- Uniqueness within this table only. No inference about a hidden motive. -/
theorem unique_orientation {r : Relation} {o p : Orientation} {x y : Outcome}
    (h : goal r o = some x) (k : goal r p = some y) : o = p ∧ x = y := by
  cases r <;> cases o <;> cases p <;> simp [goal] at h k <;> simp [← h, ← k]

/-- An earlier reading and the following report. Adjacency means neighboring
entries in the supplied sequence of admitted statements. -/
structure Pair where
  action : Relation
  reason : Orientation
  affirmed : Bool
  adjacent : Bool
  firstScope : String
  nextScope : String
  firstSubject : String
  nextSubject : String
  report : Outcome
  reportAffirmed : Bool

structure Support where
  linkedMotive : Bool
  firstReading : Bool
  bridge : Bool
  nextReading : Bool
  comparison : Bool

def aim (p : Pair) (s : Support) : Option Outcome :=
  if p.affirmed && s.linkedMotive && s.firstReading && s.bridge then
    goal p.action p.reason
  else none

def compareReport (p : Pair) (s : Support) : Option Bool :=
  if p.adjacent = true ∧ p.firstScope = p.nextScope ∧
      p.firstSubject = "implicit:1" ∧ p.nextSubject = "implicit:1" ∧
      aim p s = some p.report ∧ s.nextReading = true ∧ s.comparison = true then
    some p.reportAffirmed
  else none

theorem aim_iff (p : Pair) (s : Support) (x : Outcome) :
    aim p s = some x ↔
      p.affirmed = true ∧ s.linkedMotive = true ∧ s.firstReading = true ∧
      s.bridge = true ∧ goal p.action p.reason = some x := by
  unfold aim
  split <;> simp_all [and_assoc]

theorem comparison_iff (p : Pair) (s : Support) (answer : Bool) :
    compareReport p s = some answer ↔
      p.adjacent = true ∧ p.firstScope = p.nextScope ∧
      p.firstSubject = "implicit:1" ∧ p.nextSubject = "implicit:1" ∧
      p.affirmed = true ∧ s.linkedMotive = true ∧ s.firstReading = true ∧
      s.bridge = true ∧ goal p.action p.reason = some p.report ∧
      s.nextReading = true ∧ s.comparison = true ∧ p.reportAffirmed = answer := by
  unfold compareReport
  have guarded (P : Prop) [Decidable P] (x y : Bool) :
      (if P then some x else none) = some y ↔ P ∧ x = y := by
    by_cases h : P <;> simp [h]
  simp only [guarded, aim_iff, and_assoc]

theorem withdrawal (p : Pair) (s : Support) :
    aim p {s with linkedMotive := false} = none ∧
    compareReport p {s with linkedMotive := false} = none ∧
    compareReport p {s with bridge := false} = none ∧
    compareReport p {s with nextReading := false} = none := by
  simp [aim, compareReport]

theorem report_independent_goal (p : Pair) (s : Support) (x : Outcome) (v : Bool) :
    aim {p with report := x, reportAffirmed := v} s = aim p s := rfl

/-- A reported denial remains a denial. Switching the report polarity
alone changes the answer without changing the hypothesized goal. -/
theorem report_polarity {p : Pair} {s : Support} {answer : Bool}
    (h : compareReport p s = some answer) (v : Bool) :
    compareReport {p with reportAffirmed := v} s = some v := by
  have h' := (comparison_iff p s answer).mp h
  rw [comparison_iff]
  simp_all

structure Reading where
  expected : Option Outcome
  followingReport : Option Bool
  actualSatisfaction : Option Bool

def readPair (p : Pair) (s : Support) : Reading :=
  ⟨aim p s, compareReport p s, none⟩

theorem no_satisfaction (p : Pair) (s : Support) :
    (readPair p s).actualSatisfaction = none := rfl

/-- Two possible external situations agree on all modeled evidence. -/
structure Situation where
  text : Pair
  support : Support
  satisfied : Bool

def visible (w : Situation) : Reading := readPair w.text w.support

theorem satisfaction_underdetermined (p : Pair) (s : Support) :
    ∃ u v : Situation, visible u = readPair p s ∧ visible v = readPair p s ∧
      u.satisfied ≠ v.satisfied :=
  ⟨⟨p,s,true⟩,⟨p,s,false⟩,rfl,rfl,(by change true ≠ false; decide)⟩

def relationName : Relation → String
  | .drink => "drink" | .eat => "eat" | .run => "run"
  | .embrace => "embrace" | .pray => "pray" | .prostrate => "prostrate"

def reasonName : Orientation → String
  | .organic => "organic" | .survival => "survival"
  | .kin => "kin" | .reverence => "reverence"

def outcomeName : Outcome → String
  | .quenched => "quenched" | .satiated => "satiated" | .escaped => "escaped"
  | .connected => "connected" | .humbled => "humbled"

end Motivation
#print axioms Motivation.four_distinct
#print axioms Motivation.exhaustive
#print axioms Motivation.no_repeated_rows
#print axioms Motivation.unique_orientation
#print axioms Motivation.aim_iff
#print axioms Motivation.comparison_iff
#print axioms Motivation.withdrawal
#print axioms Motivation.report_independent_goal
#print axioms Motivation.report_polarity
#print axioms Motivation.no_satisfaction
#print axioms Motivation.satisfaction_underdetermined

open Motivation

def main : IO Unit := do
  let mut rows : Array String := #[]
  for r in relations do
    for o in orientations do
      let v := match goal r o with
        | none => "null"
        | some x => s!"\"{outcomeName x}\""
      rows := rows.push s!"[\"{relationName r}\",\"{reasonName o}\",{v}]"
  IO.println ("[" ++ String.intercalate "," rows.toList ++ "]")
