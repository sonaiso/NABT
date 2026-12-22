import Init

/-!
Conditional analysis of one independently established, inflecting present verb.
Source for the *grammatical* assumptions: Matn Qatr al-Nada, OpenITI/Shamela
0011376, NABT src/nabt/data/source_evidence/qatr.txt, lines 89–90, 96,
100–101 and 112–114, SHA256
2d9241beca1b138187ace8f6782d5eed68f3864f402ec1d5fc90fdeb306ceb9d.

A governor refers to the token's verified attachment, not its spelling.
No proof of lexical identification, free-text analysis or real-world truth.
The arithmetic, attachment of a negation to a comparison, and identification
of the property, subject, time and scale are independent NABT assumptions.
-/

namespace QatrScope

inductive Mood where
  | raf | nasb | jazm
  deriving DecidableEq, Repr

inductive AnContext where
  | ordinary | knowledge | conjecture
  deriving DecidableEq, Repr

inductive AnReading where
  | masdariyya | mukhaffafa
  deriving DecidableEq, Repr

/-- The ordinary case presupposes independently established المصدرية.
In the lightened reading, a following present is assumed to have no other
subjunctive or jussive governor. This is a restricted contextual model. -/
def anReadings : AnContext → List AnReading
  | .ordinary => [.masdariyya]
  | .knowledge => [.mukhaffafa]
  | .conjecture => [.masdariyya, .mukhaffafa]

def anMood : AnReading → Mood
  | .masdariyya => .nasb
  | .mukhaffafa => .raf

inductive Governor where
  | unknown | clear | lamNeg | lan | an (ctx : AnContext)
  deriving DecidableEq, Repr

def governed : Governor → List Mood
  | .unknown => [.raf, .nasb, .jazm]
  | .clear => [.raf]
  | .lamNeg => [.jazm]
  | .lan => [.nasb]
  | .an ctx => (anReadings ctx).map anMood

/-- The nun evidence is usable only for a separately established member
of the five verbs. Unknown classification never filters a reading. -/
inductive Nun where
  | unknown | retained | removed
  deriving DecidableEq, Repr

def compatible : Bool → Nun → Mood → Bool
  | false, _, _ | _, .unknown, _ => true
  | true, .retained, m => decide (m = .raf)
  | true, .removed, m => decide (m ≠ .raf)

def candidates (g : Governor) (five : Bool) (n : Nun) : List Mood :=
  (governed g).filter (compatible five n)

theorem exact_intersection (g : Governor) (f : Bool) (n : Nun) (m : Mood) :
    m ∈ candidates g f n ↔ m ∈ governed g ∧ compatible f n m = true := by
  simp [candidates]

theorem lam_jazm : governed .lamNeg = [.jazm] := rfl

theorem lan_nasb : governed .lan = [.nasb] := rfl

theorem an_nasb : governed (.an .ordinary) = [.nasb] := rfl

theorem knowledge_excludes_masdariyya :
    AnReading.masdariyya ∉ anReadings .knowledge := by decide

theorem conjecture_keeps_both :
    governed (.an .conjecture) = [.nasb, .raf] := rfl

theorem unknown_class_keeps (g : Governor) (n : Nun) :
    candidates g false n = governed g := by
  cases g with
  | an ctx => cases ctx <;> rfl
  | _ => rfl

theorem removed_preserves_two :
    candidates .unknown true .removed = [.nasb, .jazm] := by decide

theorem disambiguation :
    candidates .lamNeg true .removed = [.jazm] ∧
    candidates .lan true .removed = [.nasb] := by decide

theorem contradiction :
    candidates .lamNeg true .retained = [] ∧
    candidates .lan true .retained = [] := by decide

theorem withdrawal_preserves (g : Governor) (f : Bool) (n : Nun) (m : Mood)
    (h : m ∈ candidates g f n) : m ∈ candidates .unknown f n := by
  rw [exact_intersection] at h ⊢
  exact ⟨by cases m <;> decide, h.2⟩

/-! External semantic premises and arithmetic, not rules quoted from Qatr. -/

inductive Rel where
  | lt | le | gt | ge | eq | ne
  deriving DecidableEq, Repr

def complement : Rel → Rel
  | .lt => .ge
  | .le => .gt
  | .gt => .le
  | .ge => .lt
  | .eq => .ne
  | .ne => .eq

def holds (r : Rel) (x k : Int) : Bool :=
  match r with
  | .lt => decide (x < k)
  | .le => decide (x ≤ k)
  | .gt => decide (x > k)
  | .ge => decide (x ≥ k)
  | .eq => decide (x = k)
  | .ne => decide (x ≠ k)

theorem complement_twice (r : Rel) : complement (complement r) = r := by
  cases r <;> rfl

theorem complement_exact (r : Rel) (x k : Int) :
    holds (complement r) x k = !(holds r x k) := by
  rw [Bool.eq_iff_iff]
  cases r <;> simp [holds, complement] <;> omega

/-- In the arithmetic layer, 'reaches' is interpreted as meeting or
exceeding a threshold, and 'exceeds' as strict. Their complements differ. -/
theorem not_reach_vs_not_exceed (k : Int) :
    holds (complement .ge) k k = false ∧
    holds (complement .gt) k k = true := by
  simp [holds, complement]

inductive Polarity where
  | positive | localNegative | unresolved
  deriving DecidableEq, Repr

def resolve (lex : Option Rel) (scope : Polarity) : Option Rel :=
  match scope with
  | .positive => lex
  | .localNegative => lex.map complement
  | .unresolved => none

inductive Status where
  | conflict | defer | yes | no
  deriving DecidableEq, Repr

/-- 'ms' must be the readings for a *single* scope and semantic binding.
Competing scopes cannot be silently merged into this one binding. -/
def assess (ms : List Mood) (bound : Bool) (lex : Option Rel)
    (scope : Polarity) (obs : Option Int) (k : Int) : Status :=
  match ms with
  | [] => .conflict
  | _ :: _ =>
    match bound, resolve lex scope, obs with
    | true, some r, some x => if holds r x k then .yes else .no
    | _, _, _ => .defer

theorem same_semantics_any_mood (a b : Mood) (u v : List Mood)
    (bound : Bool) (lex : Option Rel) (p : Polarity) (x : Option Int) (k : Int) :
    assess (a::u) bound lex p x k = assess (b::v) bound lex p x k := rfl

theorem grammar_cannot_supply_relation (m : Mood) (ms : List Mood)
    (p : Polarity) (x : Option Int) (k : Int) :
    assess (m::ms) true none p x k = .defer := by cases p <;> rfl

theorem unbound_stops (m : Mood) (ms : List Mood)
    (r : Option Rel) (p : Polarity) (x : Option Int) (k : Int) :
    assess (m::ms) false r p x k = .defer := rfl

theorem unresolved_stops (m : Mood) (ms : List Mood)
    (r : Option Rel) (x : Option Int) (k : Int) :
    assess (m::ms) true r .unresolved x k = .defer := rfl

theorem conflict_stops (bound : Bool) (r : Option Rel) (p : Polarity)
    (x : Option Int) (k : Int) :
    assess [] bound r p x k = .conflict := rfl

theorem local_negative_yes (m : Mood) (ms : List Mood) (r : Rel) (x k : Int) :
    assess (m::ms) true (some r) .localNegative (some x) k = .yes ↔
      holds r x k = false := by
  simp [assess, resolve, complement_exact]

theorem local_negative_no (m : Mood) (ms : List Mood) (r : Rel) (x k : Int) :
    assess (m::ms) true (some r) .localNegative (some x) k = .no ↔
      holds r x k = true := by
  simp [assess, resolve, complement_exact]

theorem pull_and_restore (m : Mood) (ms : List Mood) (r : Rel) (x k : Int) :
    assess (m::ms) true (some r) .localNegative none k = .defer ∧
    assess (m::ms) true (some r) .localNegative (some x) k =
      (if holds r x k then .no else .yes) := by
  cases h : holds r x k <;> simp [assess, resolve, complement_exact, h]

theorem permission_iff (ms : List Mood) (b : Bool) (r : Option Rel)
    (p : Polarity) (x : Option Int) (k : Int) :
    assess ms b r p x k = .yes ↔
      ms ≠ [] ∧ b = true ∧
        ∃ (c : Rel) (v : Int), resolve r p = some c ∧ x = some v ∧ holds c v k = true := by
  cases ms with
  | nil => simp [assess]
  | cons m ms =>
    cases b <;> cases hr : resolve r p <;> cases x <;> simp [assess, hr]

end QatrScope
