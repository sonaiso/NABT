import Std

/-!
A conditional, standalone model of a PASS projection.  Neither the external
interpretation of evidence nor a compiler from Arabic to proof trees is assumed
correct here.  Node obligations are indexed by the exact proposed tree (including
the scope, orientation, sense, source occurrences and both alternatives).
A missing PASS is not a negative fact.  Tests at the end enumerate one local
Boolean operation, separately from the theorems over trees.
-/
namespace Thought116

/-- NABT A116 identity.  Only the 29 × 4 fully specified pairs are cells. -/
def encode (c : Fin 29) (m : Fin 4) : Fin 116 :=
  ⟨4 * c.val + m.val, by omega⟩

def decode (a : Fin 116) : Fin 29 × Fin 4 :=
  (⟨a.val / 4, by omega⟩, ⟨a.val % 4, by omega⟩)

theorem decode_encode (c : Fin 29) (m : Fin 4) : decode (encode c m) = (c,m) := by
  apply Prod.ext <;> apply Fin.ext <;> simp only [encode, decode] <;> omega

theorem encode_decode (a : Fin 116) : encode (decode a).1 (decode a).2 = a := by
  apply Fin.ext
  simp only [encode, decode]
  omega

inductive Symbol where
  | cell (value : Fin 116)
  | unmarked (carrier : Fin 29)
  | scalar (value : Char)
  deriving DecidableEq

def cell? : Symbol → Option (Fin 116)
  | .cell a => some a
  | _ => none

theorem no_default_mark (c : Fin 29) : cell? (.unmarked c) = none := rfl

structure Observation where
  source : String
  revision : Nat
  offset : Nat
  raw : String
  symbol : Symbol
  deriving DecidableEq

structure Frame where
  scope : Nat
  subject : Nat
  predicate : Nat
  distinction : Nat
  deriving DecidableEq

inductive Stage where
  | align | concept | inheritProperty | capability | relation
  | predication | judgment | expression | learned
  deriving DecidableEq

def Stage.grade : Stage → Nat
  | .align => 1
  | .concept => 2
  | .inheritProperty => 3
  | .capability => 4
  | .relation => 5
  | .predication => 6
  | .judgment => 7
  | .expression => 8
  | .learned => 9

inductive Tree where
  | leaf (data : Observation)
  | node (stage : Stage) (frame : Frame) (any : Bool) (left right : Tree)
  deriving DecidableEq

def Tree.grade : Tree → Nat
  | .leaf _ => 0
  | .node s _ _ _ _ => s.grade

/-- Each named condition is external evidence, never a high neural score. -/
inductive Role where
  | alignment | priorAbility | parties | properties | distinguishingFeature
  | relevantPrior | original | branchCondition | transfer | possibility
  | relationRule | condition | blocker | orientation | scope | testimony
  | faithfulRendering | adoption | reusable
  deriving DecidableEq

@[ext] structure Signed where
  positive : Bool
  negative : Bool
  deriving DecidableEq

structure Context where
  evidence : Tree → Role → Signed
  score : Tree → Int
  occurrence : Tree → Signed
  motive : Tree → Signed

/-- A blocker is the one requirement to be established negatively. -/
def oriented (role : Role) (v : Signed) : Signed :=
  if role = .blocker then ⟨v.negative, v.positive⟩ else v

def observed (ctx : Context) (t : Tree) (role : Role) : Signed :=
  oriented role (ctx.evidence t role)

def conceptNeeds : List Role :=
  [.alignment, .priorAbility, .parties, .properties, .distinguishingFeature]

def linkNeeds : List Role :=
  conceptNeeds ++ [.relevantPrior, .possibility, .relationRule, .condition, .blocker]

def needs : Stage → List Role
  | .align => [.alignment]
  | .concept => conceptNeeds
  | .inheritProperty => conceptNeeds ++ [.original, .branchCondition, .transfer, .blocker]
  | .capability => conceptNeeds ++ [.possibility, .condition, .blocker]
  | .relation => linkNeeds
  | .predication => linkNeeds ++ [.orientation, .scope]
  | .judgment => linkNeeds ++ [.orientation, .scope, .testimony]
  | .expression => [.alignment, .faithfulRendering]
  | .learned => [.adoption, .reusable, .scope]

def localSigns (ctx : Context) (t : Tree) (s : Stage) : Signed :=
  ⟨(needs s).all (fun n => (observed ctx t n).positive),
   (needs s).any (fun n => (observed ctx t n).negative)⟩

/-- Structural validity covers both arms, even an unused alternative. -/
def increasing (g l r : Nat) : Bool := decide (l < g ∧ r < g)

def gate (g l r : Nat) (any a b positive negative : Bool) : Bool :=
  increasing g l r && positive && !negative && (if any then a || b else a && b)

structure Receipt where
  original : Tree
  tape : List Observation
  valid : Bool
  pass : Bool

/-- The only recursive evaluator. Leaves pass as recorded data only.
A Boolean result is never fed back into the evidence of its own node. -/
def fold (ctx : Context) : Tree → Receipt
  | .leaf x => ⟨.leaf x, [x], true, true⟩
  | .node s f any a b =>
    let l := fold ctx a
    let r := fold ctx b
    let v := localSigns ctx (.node s f any a b) s
    let ok := l.valid && r.valid
    ⟨.node s f any l.original r.original, l.tape ++ r.tape,
      ok && increasing s.grade a.grade b.grade,
      ok && gate s.grade a.grade b.grade any l.pass r.pass v.positive v.negative⟩

variable {ctx : Context} {s : Stage} {f : Frame} {any : Bool} {a b : Tree}

/-- Logical reading of the Boolean checker, with every dependency visible. -/
theorem pass_iff :
    (fold ctx (.node s f any a b)).pass = true ↔
      (fold ctx a).valid = true ∧ (fold ctx b).valid = true ∧
      a.grade < s.grade ∧ b.grade < s.grade ∧
      (∀ n ∈ needs s, (observed ctx (.node s f any a b) n).positive = true) ∧
      (∀ n ∈ needs s, (observed ctx (.node s f any a b) n).negative = false) ∧
      (if any then (fold ctx a).pass = true ∨ (fold ctx b).pass = true
       else (fold ctx a).pass = true ∧ (fold ctx b).pass = true) := by
  cases any <;> simp [fold, gate, increasing, localSigns, and_assoc]

theorem required (p : (fold ctx (.node s f any a b)).pass = true)
    {n : Role} (hn : n ∈ needs s) :
    observed ctx (.node s f any a b) n = ⟨true,false⟩ := by
  have h := (pass_iff.mp p).2.2.2.2
  exact Signed.ext (h.1 n hn) (h.2.1 n hn)

theorem restore (ctx : Context) (t : Tree) : (fold ctx t).original = t := by
  induction t with
  | leaf => rfl
  | node _ _ _ _ _ ha hb => simp only [fold, ha, hb]

theorem material (ctx : Context) (t : Tree) : (fold ctx t).tape ≠ [] := by
  induction t with
  | leaf => simp [fold]
  | node _ _ _ _ _ ha _ => simp [fold, ha]

/-- A supported disjunction has a deterministic witness. Both inputs remain
in the receipt even when both succeed. This is not uniqueness of truth. -/
def pick (ctx : Context) (a b : Tree) : Tree :=
  if (fold ctx a).pass then a else b

theorem selected_proof (p : (fold ctx (.node s f true a b)).pass = true) :
    (pick ctx a b = a ∨ pick ctx a b = b) ∧
    (fold ctx (pick ctx a b)).pass = true := by
  have h : (fold ctx a).pass = true ∨ (fold ctx b).pass = true :=
    (pass_iff.mp p).2.2.2.2.2.2
  unfold pick
  split
  · exact ⟨Or.inl rfl, by assumption⟩
  · exact ⟨Or.inr rfl, h.resolve_left (by assumption)⟩

theorem strict_both (p : (fold ctx (.node s f any a b)).pass = true) :
    a.grade < s.grade ∧ b.grade < s.grade :=
  ⟨(pass_iff.mp p).2.2.1, (pass_iff.mp p).2.2.2.1⟩

theorem score_irrelevant (ctx : Context) (score : Tree → Int) (t : Tree) :
    fold {ctx with score := score} t = fold ctx t := by
  induction t with
  | leaf => rfl
  | node _ _ _ _ _ ha hb =>
    simp only [fold, ha, hb]
    rfl

/-- Visible testimony and capability are independent of the two outside
questions. Two worlds can give opposite answers to both with the same fold. -/
theorem world_independent (ctx : Context) (event motive : Tree → Signed) (t : Tree) :
    fold {ctx with occurrence := event, motive := motive} t = fold ctx t := by
  induction t with
  | leaf => rfl
  | node _ _ _ _ _ ha hb =>
    simp only [fold, ha, hb]
    rfl

/-- 1. الابتداء. A conditional judgment needs both prior ability and material. -/
theorem beginning (p : (fold ctx (.node .judgment f any a b)).pass = true) :
    ctx.evidence (.node .judgment f any a b) .priorAbility = ⟨true,false⟩ ∧
    (fold ctx (.node .judgment f any a b)).tape ≠ [] :=
  ⟨required p (n := .priorAbility) (by decide), material ctx _⟩

/-- 2. التصور. Both endpoints and the features require their own evidence. -/
theorem conception (p : (fold ctx (.node .judgment f any a b)).pass = true) :
    ctx.evidence (.node .judgment f any a b) .parties = ⟨true,false⟩ ∧
    ctx.evidence (.node .judgment f any a b) .properties = ⟨true,false⟩ :=
  ⟨required p (n := .parties) (by decide), required p (n := .properties) (by decide)⟩

/-- 3. التناسب. Relevance is indexed by the full subject and context. -/
theorem relevance (p : (fold ctx (.node .judgment f any a b)).pass = true) :
    ctx.evidence (.node .judgment f any a b) .relevantPrior = ⟨true,false⟩ :=
  required p (n := .relevantPrior) (by decide)

/-- 4. الربط. Possibility and the rule still need a condition and an
explicitly negated blocker. Unknown blocker status cannot discharge this. -/
theorem relation_licensing (p : (fold ctx (.node .relation f any a b)).pass = true) :
    ctx.evidence (.node .relation f any a b) .possibility = ⟨true,false⟩ ∧
    ctx.evidence (.node .relation f any a b) .relationRule = ⟨true,false⟩ ∧
    ctx.evidence (.node .relation f any a b) .condition = ⟨true,false⟩ ∧
    ctx.evidence (.node .relation f any a b) .blocker = ⟨false,true⟩ := by
  refine ⟨required p (n := .possibility) (by decide), required p (n := .relationRule)
    (by decide), required p (n := .condition) (by decide), ?_⟩
  have h := required p (n := .blocker) (by decide)
  exact Signed.ext (congrArg Signed.negative h) (congrArg Signed.positive h)

/-- 5. الإسناد. Orientation and scope are distinct obligations. -/
theorem predication (p : (fold ctx (.node .predication f any a b)).pass = true) :
    ctx.evidence (.node .predication f any a b) .orientation = ⟨true,false⟩ ∧
    ctx.evidence (.node .predication f any a b) .scope = ⟨true,false⟩ :=
  ⟨required p (n := .orientation) (by decide), required p (n := .scope) (by decide)⟩

theorem scoped_key {g : Frame} (h : Tree.node s f any a b = .node s g any a b) :
    f.scope = g.scope ∧ f.subject = g.subject ∧ f.predicate = g.predicate := by
  cases h
  exact ⟨rfl,rfl,rfl⟩

/-- 6. التعيين. A feature witness is required, and two distinct senses
survive as distinct restored proposals even if their spellings coincide. -/
theorem designation {g : Frame} (p : (fold ctx (.node .concept f any a b)).pass = true)
    (diff : f.distinction ≠ g.distinction) :
    ctx.evidence (.node .concept f any a b) .distinguishingFeature = ⟨true,false⟩ ∧
    (fold ctx (.node .concept f any a b)).original ≠
    (fold ctx (.node .concept g any a b)).original := by
  refine ⟨required p (n := .distinguishingFeature) (by decide), ?_⟩
  rw [restore, restore]
  intro h
  cases h
  exact diff rfl

/-- 7. التوريث. Source, target condition, transfer, and explicit absence
of an exception are required together. -/
theorem inheritance (p : (fold ctx (.node .inheritProperty f any a b)).pass = true) :
    ctx.evidence (.node .inheritProperty f any a b) .original = ⟨true,false⟩ ∧
    ctx.evidence (.node .inheritProperty f any a b) .branchCondition = ⟨true,false⟩ ∧
    ctx.evidence (.node .inheritProperty f any a b) .transfer = ⟨true,false⟩ ∧
    ctx.evidence (.node .inheritProperty f any a b) .blocker = ⟨false,true⟩ := by
  refine ⟨required p (n := .original) (by decide), required p (n := .branchCondition)
    (by decide), required p (n := .transfer) (by decide), ?_⟩
  have h := required p (n := .blocker) (by decide)
  exact Signed.ext (congrArg Signed.negative h) (congrArg Signed.positive h)

/-- The second expression leaves the complete first tape as a prefix. -/
theorem second_expression (ctx : Context) (f : Frame) (a b : Tree) :
    (fold ctx (.node .expression f false a b)).tape = (fold ctx a).tape ++
      (fold ctx b).tape ∧
    (fold ctx (.node .expression f false a b)).original = .node .expression f false a b :=
  ⟨rfl, restore ..⟩

/-- 8. التعلّم. In a later episode replay the original proof against current
evidence, with exact frame matching and successful adoption. No cached PASS
can serve as evidence. The hypothesis addresses a learned AND record. -/
def recall (ctx : Context) (query : Frame) (record : Tree) : Bool :=
  match record with
  | .node .learned f false (.node .judgment subjectFrame _ _ _) _ =>
    decide (query = f ∧ query = subjectFrame) && (fold ctx record).pass
  | _ => false

theorem learning {query g : Frame} {note : Tree}
    (p : recall ctx query (.node .learned f false (.node .judgment g any a b) note) = true) :
    query = f ∧ query = g ∧ (fold ctx (.node .judgment g any a b)).pass = true ∧
    (fold ctx note).pass = true ∧
    ctx.evidence (.node .learned f false (.node .judgment g any a b) note)
      .adoption = ⟨true,false⟩ ∧
    ctx.evidence (.node .learned f false (.node .judgment g any a b) note)
      .reusable = ⟨true,false⟩ := by
  simp only [recall, Bool.and_eq_true, decide_eq_true_eq] at p
  have children : (fold ctx (.node .judgment g any a b)).pass = true ∧
      (fold ctx note).pass = true := (pass_iff.mp p.2).2.2.2.2.2.2
  exact ⟨p.1.1, p.1.2, children.1, children.2, required p.2 (n := .adoption)
    (by decide), required p.2 (n := .reusable) (by decide)⟩

/-- 9. المراجعة. Replay reconstructs the exact proposal in a fresh context.
Missing support or active opposition invalidates that node, even if it was
previously accepted. The prior context and all unrelated evidence are free. -/
def replay (ctx : Context) (r : Receipt) : Receipt := fold ctx r.original

theorem replay_exact (old fresh : Context) (t : Tree) :
    replay fresh (fold old t) = fold fresh t := by
  simp only [replay, restore]

theorem revision (old : Context) {n : Role} (hn : n ∈ needs s)
    (changed : (observed ctx (.node s f any a b) n).positive = false ∨
               (observed ctx (.node s f any a b) n).negative = true) :
    (replay ctx (fold old (.node s f any a b))).pass = false := by
  rw [replay_exact]
  apply Bool.eq_false_iff.mpr
  intro p
  rw [required p hn] at changed
  simp at changed

theorem withdrawal_propagates (old : Context)
    (dropped : (replay ctx (fold old a)).pass = false) :
    (replay ctx (fold old (.node s f false a b))).pass = false := by
  rw [replay_exact] at dropped ⊢
  apply Bool.eq_false_iff.mpr
  intro p
  have h : (fold ctx a).pass = true ∧ (fold ctx b).pass = true :=
    (pass_iff.mp p).2.2.2.2.2.2
  exact Bool.false_ne_true (dropped.symm.trans h.1)


/-- Evidence changes never repair an ill-graded proof. -/
theorem validity_stable (old fresh : Context) (t : Tree) :
    (fold old t).valid = (fold fresh t).valid := by
  induction t with
  | leaf => rfl
  | node _ _ _ _ _ ha hb => simp only [fold, ha, hb]

/-- Includes the root and either side of an alternative. -/
inductive Within : Tree → Tree → Prop where
  | here (t : Tree) : Within t t
  | left {t a b : Tree} {s : Stage} {f : Frame} {m : Bool}
      (h : Within t a) : Within t (.node s f m a b)
  | right {t a b : Tree} {s : Stage} {f : Frame} {m : Bool}
      (h : Within t b) : Within t (.node s f m a b)

/-- Sufficient condition on a whole tree: every external obligation cleanly
discharged, every edge increasing. Applies to all finite trees in both modes. -/
theorem activation (ctx : Context) (t : Tree)
    (clean : ∀ (k : Stage) (q : Frame) (m : Bool) (l r : Tree),
      Within (.node k q m l r) t → ∀ n ∈ needs k, observed ctx (.node k q m l r) n = ⟨true,false⟩)
    (ok : (fold ctx t).valid = true) : (fold ctx t).pass = true := by
  induction t with
  | leaf => rfl
  | node s f any a b ha hb =>
    simp only [fold, increasing, Bool.and_eq_true, decide_eq_true_eq] at ok
    refine pass_iff.mpr ⟨ok.1.1, ok.1.2, ok.2.1, ok.2.2, ?_, ?_, ?_⟩
    · intro n hn
      rw [clean s f any a b (.here _) n hn]
    · intro n hn
      rw [clean s f any a b (.here _) n hn]
    · have left := ha (fun k q m l r h => clean k q m l r (.left h)) ok.1.1
      have right := hb (fun k q m l r h => clean k q m l r (.right h)) ok.1.2
      cases any <;> simp [left, right]

/-- Feasibility, not actual evidence: precisely the structurally valid
proposals allow some assignment of signs that passes. -/
theorem feasible (ctx : Context) (t : Tree) :
    (fold ctx t).valid = true ↔ ∃ fresh : Context, (fold fresh t).pass = true := by
  constructor
  · intro ok
    let fresh := {ctx with evidence := fun _ n =>
      if n = Role.blocker then ⟨false,true⟩ else ⟨true,false⟩}
    refine ⟨fresh, activation fresh t ?_ ((validity_stable ctx fresh t).symm.trans ok)⟩
    intro _ _ _ _ _ _ n _
    by_cases h : n = .blocker <;> simp [observed, oriented, fresh, h]
  · rintro ⟨fresh, p⟩
    rw [validity_stable ctx fresh t]
    cases t with
    | leaf => rfl
    | node s f any a b =>
      obtain ⟨va,vb,la,lb,_⟩ := pass_iff.mp p
      simp only [fold, increasing, Bool.and_eq_true, decide_eq_true_eq]
      exact ⟨⟨va,vb⟩,la,lb⟩

/-- A surviving alternative can carry a fresh proof when local premises
remain stable. There is no requirement that the left branch survive. -/
theorem alternative_survives {old fresh : Context}
    (p : (fold old (.node s f true a b)).pass = true)
    (same : fresh.evidence (.node s f true a b) = old.evidence (.node s f true a b))
    (right : (fold fresh b).pass = true) :
    (replay fresh (fold old (.node s f true a b))).pass = true := by
  rw [replay_exact]
  obtain ⟨va,vb,la,lb,pos,neg,_⟩ := pass_iff.mp p
  rw [validity_stable old fresh] at va vb
  refine pass_iff.mpr ⟨va,vb,la,lb,?_,?_,Or.inr right⟩
  · simpa only [observed, same] using pos
  · simpa only [observed, same] using neg

/-- Use one independently replayed result for one later judgment only.
Its prior-information role is recomputed. Opposing evidence is retained.
There is no iterative use of the conclusion under construction. -/
def withPrior (ctx : Context) (record : Tree) (q : Frame) (mode : Bool)
    (l r : Tree) : Context :=
  { ctx with evidence := fun t n =>
      if t = .node .judgment q mode l r ∧ n = .relevantPrior then
        ⟨recall ctx q record, (ctx.evidence t n).negative⟩
      else ctx.evidence t n }

theorem later_use {record : Tree}
    (p : (fold (withPrior ctx record f any a b) (.node .judgment f any a b)).pass = true) :
    recall ctx f record = true ∧
    (ctx.evidence (.node .judgment f any a b) .relevantPrior).negative = false := by
  have h := relevance p
  simpa [withPrior] using h

/-- Withdrawal in a stored proof also invalidates such a later judgment.
A fresh alternative would require a different record or proof. -/
theorem stale_learning {record : Tree} (h : recall ctx f record = false) :
    (fold (withPrior ctx record f any a b) (.node .judgment f any a b)).pass = false := by
  apply Bool.eq_false_iff.mpr
  exact fun p => Bool.false_ne_true (h.symm.trans (later_use p).1)

end Thought116

#print axioms Thought116.decode_encode
#print axioms Thought116.encode_decode
#print axioms Thought116.no_default_mark
#print axioms Thought116.pass_iff
#print axioms Thought116.required
#print axioms Thought116.restore
#print axioms Thought116.material
#print axioms Thought116.selected_proof
#print axioms Thought116.strict_both
#print axioms Thought116.score_irrelevant
#print axioms Thought116.world_independent
#print axioms Thought116.beginning
#print axioms Thought116.conception
#print axioms Thought116.relevance
#print axioms Thought116.relation_licensing
#print axioms Thought116.predication
#print axioms Thought116.scoped_key
#print axioms Thought116.designation
#print axioms Thought116.inheritance
#print axioms Thought116.second_expression
#print axioms Thought116.learning
#print axioms Thought116.replay_exact
#print axioms Thought116.revision
#print axioms Thought116.withdrawal_propagates
#print axioms Thought116.validity_stable
#print axioms Thought116.activation
#print axioms Thought116.feasible
#print axioms Thought116.alternative_survives
#print axioms Thought116.later_use
#print axioms Thought116.stale_learning

open Thought116

/-- Machine-readable bounded check of the local gate only. -/
def main : IO Unit := do
  let bits := [false, true]
  let mut rows : Array String := #[]
  for g in [:10] do
    for l in [:10] do
      for r in [:10] do
        for any in bits do
          for a in bits do
            for b in bits do
              for pos in bits do
                for neg in bits do
                  let pass := gate g l r any a b pos neg
                  rows := rows.push s!"[{g},{l},{r},{any},{a},{b},{pos},{neg},{pass}]"
  IO.println ("{\"columns\":[\"grade\",\"leftGrade\",\"rightGrade\",\"any\",\"leftPass\",\"rightPass\",\"support\",\"oppose\",\"pass\"],\"rows\":[" ++ String.intercalate "," rows.toList ++ "]}")
