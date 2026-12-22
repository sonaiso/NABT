import Init

/-!
Projection of paired4.decide and paired4.route to topic, judgment and path.
The input is already segmented and scored. Topic values represent nonempty
topic records. An absent prior means that at least one prior field is missing.
The outer Option represents the missing-prior error. An unchanged path means
that no route field was added. The model does not certify extraction, spelling,
evidence, neural predictions, metadata or the Python implementation itself.
-/
namespace Route4

inductive State where
  | sufficient | incomplete | blocked | defer
  deriving DecidableEq

inductive Typed where
  | quantity | order | analogy

inductive Other where
  | openCase | unresolved | scope | outOfScope
  deriving DecidableEq

inductive Relation where
  | typed (kind : Typed)
  | other (kind : Other)

inductive Path where
  | unchanged | semantic | preserved | epistemic

structure Answer (α : Type) where
  topic : α
  state : State

structure Context (α : Type) where
  prior : Option (Answer α)
  joint : State
  explicitTopic : Option α
  predictedStart : Nat
  evidenceStart : Nat

structure Proposal (α : Type) where
  topic : Option α
  state : State

structure Output (α : Type) where
  topic : Option α
  state : State
  path : Path

variable {α : Type}

/- A live answer requires both an available focus and nonempty options.
   Its state is the current predicted_state, after any semantic override. -/
def decide (live : Option (Answer α)) : Proposal α :=
  match live with
  | none => ⟨none,.defer⟩
  | some a => ⟨some a.topic,a.state⟩

def fallback (k : Other) (joint : State) : Option (Answer α) → Option (Output α)
  | none => none
  | some old =>
    if k = .unresolved ∧ joint = .incomplete then
      some ⟨some old.topic,.incomplete,.epistemic⟩
    else
      some ⟨some old.topic,old.state,.preserved⟩

def route (c : Context α) (r : Relation) (p : Proposal α) : Option (Output α) :=
  match p.topic with
  | none => some ⟨none,p.state,.unchanged⟩
  | some learned =>
    match r with
    | .typed _ =>
      some ⟨some (c.explicitTopic.getD learned),
        if c.predictedStart = c.evidenceStart then p.state else .defer, .semantic⟩
    | .other k => fallback k c.joint c.prior

def run (c : Context α) (r : Relation) (live : Option (Answer α)) :=
  route c r (decide live)

theorem fallback_preserved (c : Context α) (k : Other) (cur old : Answer α)
    (ready : c.prior = some old) (ordinary : ¬ (k = .unresolved ∧ c.joint = .incomplete)) :
    run c (.other k) (some cur) = some ⟨some old.topic,old.state,.preserved⟩ := by
  change fallback k c.joint c.prior = _
  rw [ready]
  exact ite_eq_right ordinary

theorem open_preserves (c : Context α) (cur old : Answer α) (ready : c.prior = some old) :
    run c (.other .openCase) (some cur) = some ⟨some old.topic,old.state,.preserved⟩ :=
  fallback_preserved c .openCase cur old ready (fun h => nomatch h.1)

theorem unresolved_joint_incomplete (c : Context α) (cur old : Answer α)
    (ready : c.prior = some old) (joint : c.joint = .incomplete) :
    run c (.other .unresolved) (some cur) = some ⟨some old.topic,.incomplete,.epistemic⟩ := by
  change fallback .unresolved c.joint c.prior = _
  rw [ready]
  exact ite_eq_left (And.intro (Eq.refl _) joint)

theorem unresolved_otherwise (c : Context α) (cur old : Answer α)
    (ready : c.prior = some old) (joint : c.joint ≠ .incomplete) :
    run c (.other .unresolved) (some cur) = some ⟨some old.topic,old.state,.preserved⟩ :=
  fallback_preserved c .unresolved cur old ready (fun h => joint h.2)

theorem prior_required (c : Context α) (k : Other) (cur : Answer α) (h : c.prior = none) :
    run c (.other k) (some cur) = none := by
  change fallback k c.joint c.prior = _
  rw [h]
  rfl

theorem bad_onset_defers (c : Context α) (k : Typed) (cur : Answer α)
    (h : c.predictedStart ≠ c.evidenceStart) :
    run c (.typed k) (some cur) =
    some ⟨some (c.explicitTopic.getD cur.topic),.defer,.semantic⟩ := by
  exact congrArg (fun v => some (Output.mk (some (c.explicitTopic.getD cur.topic)) v .semantic))
    (ite_eq_right h)

theorem aligned_retains_state (c : Context α) (k : Typed) (cur : Answer α)
    (h : c.predictedStart = c.evidenceStart) :
    run c (.typed k) (some cur) =
    some ⟨some (c.explicitTopic.getD cur.topic),cur.state,.semantic⟩ := by
  exact congrArg (fun v => some (Output.mk (some (c.explicitTopic.getD cur.topic)) v .semantic))
    (ite_eq_left h)

theorem semantic_sufficient_iff (c : Context α) (k : Typed) (cur : Answer α) :
    run c (.typed k) (some cur) =
      some ⟨some (c.explicitTopic.getD cur.topic),.sufficient,.semantic⟩ ↔
      c.predictedStart = c.evidenceStart ∧ cur.state = .sufficient := by
  by_cases h : c.predictedStart = c.evidenceStart
  · rw [aligned_retains_state c k cur h]
    constructor
    · intro e
      exact ⟨h,congrArg Output.state (Option.some.inj e)⟩
    · rintro ⟨_,s⟩
      rw [s]
  · rw [bad_onset_defers c k cur h]
    exact ⟨fun e => (nomatch e), fun p => (h p.1).elim⟩

theorem typed_ignores_prior_and_joint (c : Context α) (k : Typed) (cur : Answer α)
    (prior : Option (Answer α)) (joint : State) :
    run {c with prior := prior, joint := joint} (.typed k) (some cur) =
    run c (.typed k) (some cur) := rfl

/- A caller can supply a malformed no-topic proposal. route alone passes
   its judgment through. The earlier decision step makes absence safe. -/
theorem missing_topic_passthrough (c : Context α) (r : Relation) (s : State) :
    route c r ⟨none,s⟩ = some ⟨none,s,.unchanged⟩ := rfl

theorem withdrawal_defers (c : Context α) (r : Relation) :
    run c r none = some ⟨none,.defer,.unchanged⟩ := rfl

theorem replay (c c' : Context α) (r r' : Relation) (live live' : Option (Answer α))
    (ctx : c = c') (rel : r = r') (input : live = live') :
    run c r live = run c' r' live' := by
  subst c' r' live'
  rfl

/- Running the absent case between two calls cannot change the result
   for the restored inputs. No claim about external mutable state is made. -/
theorem withdraw_replay (c : Context α) (r : Relation) (saved : Answer α)
    (result : Option (Output α)) (before : run c r (some saved) = result) :
    (run c r (some saved), run c r none, run c r (some saved)) =
    (result, some ⟨none,.defer,.unchanged⟩, result) := by
  rw [before,withdrawal_defers]

/- shared_condition, after the relation and causal marker were found.
   True denotes positive polarity. Subject and property are the two
   lexical overlap flags. Named denotes an explicit property reference.
   Scope conflict has precedence. The source is assumed in this textual
   test. Matching the assumed premise gives no independent world evidence. -/
structure Property where
  requiredPositive : Bool
  observedPositive : Bool
  subject : Bool
  common : Bool
  named : Bool
  pending : Bool
  scopeConflict : Bool

def matchesProperty (p : Property) : Option Bool :=
  if p.pending then none
  else if p.subject && p.common then some (p.requiredPositive == p.observedPositive)
  else if p.subject && !p.observedPositive && p.requiredPositive && p.named then some false
  else none

def evaluateShared (p : Property) : State :=
  if p.scopeConflict then .defer
  else match matchesProperty p with
    | none => .incomplete
    | some false => .blocked
    | some true => .sufficient

theorem linked_polarity (required observed named : Bool) :
    evaluateShared ⟨required,observed,true,true,named,false,false⟩ =
      if required = observed then .sufficient else .blocked := by
  cases required <;> cases observed <;> rfl

theorem negative_match (named : Bool) :
    evaluateShared ⟨false,false,true,true,named,false,false⟩ = .sufficient := rfl

theorem negative_contradicts_positive (named : Bool) :
    evaluateShared ⟨true,false,true,true,named,false,false⟩ = .blocked := rfl

theorem positive_contradicts_negative (named : Bool) :
    evaluateShared ⟨false,true,true,true,named,false,false⟩ = .blocked := rfl

theorem named_denial (common : Bool) :
    evaluateShared ⟨true,false,true,common,true,false,false⟩ = .blocked := by
  cases common <;> rfl

theorem unlinked_negative (observed common subject named : Bool) (h : ¬(subject && common) = true) :
    evaluateShared ⟨false,observed,subject,common,named,false,false⟩ = .incomplete := by
  cases subject <;> cases common <;> cases observed <;> first | rfl | exact (h rfl).elim

theorem pending_incomplete (p : Property) :
    evaluateShared {p with pending := true, scopeConflict := false} = .incomplete := rfl

theorem scope_defers (p : Property) :
    evaluateShared {p with scopeConflict := true} = .defer := rfl

def SharedVerified (p : Property) : Prop :=
  p.scopeConflict = false ∧ p.pending = false ∧ p.subject = true ∧
  p.common = true ∧ p.requiredPositive = p.observedPositive

theorem shared_sufficient_iff (p : Property) :
    evaluateShared p = .sufficient ↔ SharedVerified p := by
  rcases p with ⟨r,o,s,m,n,p,c⟩
  unfold SharedVerified
  cases c with
  | true => exact ⟨fun h => (nomatch h), fun h => nomatch h.1⟩
  | false =>
    cases p with
    | true => exact ⟨fun h => (nomatch h), fun h => nomatch h.2.1⟩
    | false =>
      cases s with
      | false => exact ⟨fun h => (nomatch h), fun h => nomatch h.2.2.1⟩
      | true =>
        cases m with
        | false => cases r <;> cases o <;> cases n <;> decide
        | true =>
          rw [linked_polarity]
          change _ ↔ false = false ∧ false = false ∧ true = true ∧ true = true ∧ r = o
          cases r <;> cases o <;> decide

theorem routed_analogy_iff (c : Context α) (topic : α) (p : Property) :
    run c (.typed .analogy) (some ⟨topic,evaluateShared p⟩) =
      some ⟨some (c.explicitTopic.getD topic),.sufficient,.semantic⟩ ↔
      c.predictedStart = c.evidenceStart ∧ SharedVerified p :=
  (semantic_sufficient_iff c .analogy ⟨topic,evaluateShared p⟩).trans
    (and_congr Iff.rfl (shared_sufficient_iff p))

end Route4

#print axioms Route4.fallback_preserved
#print axioms Route4.open_preserves
#print axioms Route4.unresolved_joint_incomplete
#print axioms Route4.unresolved_otherwise
#print axioms Route4.prior_required
#print axioms Route4.bad_onset_defers
#print axioms Route4.aligned_retains_state
#print axioms Route4.semantic_sufficient_iff
#print axioms Route4.typed_ignores_prior_and_joint
#print axioms Route4.missing_topic_passthrough
#print axioms Route4.withdrawal_defers
#print axioms Route4.replay
#print axioms Route4.withdraw_replay
#print axioms Route4.linked_polarity
#print axioms Route4.negative_match
#print axioms Route4.negative_contradicts_positive
#print axioms Route4.positive_contradicts_negative
#print axioms Route4.named_denial
#print axioms Route4.unlinked_negative
#print axioms Route4.pending_incomplete
#print axioms Route4.scope_defers
#print axioms Route4.shared_sufficient_iff
#print axioms Route4.routed_analogy_iff
