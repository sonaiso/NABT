import Std

/-!
Conditional evidence algebra. Identities refer to supplied source occurrences.
The external interpretation must discharge the exact labelled obligations.
This file neither acquires an Arabic reading nor establishes world truth.
-/
namespace Nabt.EvidenceClosure

set_option autoImplicit false

def lawId := "nabt.evidence-closure.v1"

inductive Channel where
  | mantuq | mafhum

inductive Speech where
  | report | request

inductive Sign where
  | positive | negative

inductive Role where
  | agent | patient | cause | effect | syntacticSubject

inductive Indication where
  | matching | inclusion | entailment

structure Frame where
  occurrence : Nat
  participant : Nat
  time : Nat

structure Claim where
  topic : Nat
  context : Frame
  speech : Speech
  sign : Sign

/- A lineage step preserves the frame, polarity and speech act. Its approval
is indexed by the actual predecessor, successor and property being passed. -/
inductive Step where
  | lineage (propertyId : Nat)
  | indication (kind : Indication)
  | inference (ruleId : Nat) (reading : Channel)

inductive Rule where
  | attested
  | unary (op : Step) (parent : Claim)
  | composition (event actor temporal : Claim)

structure Need where
  source : Nat
  rule : Rule
  target : Claim

/- Abstract interface to Nabt.LexicalDenotation. A bridge must retain exact
edition and sense identities when mapping them to these occurrence keys.
Naming causes or world facts cannot fill the mental-necessity premise. -/
structure Lexicon where
  cited : Nat → Claim → Prop
  component : Claim → Nat → Prop
  mental : Nat → Claim → Nat → Prop

def Denotes (x : Lexicon) (s : Nat) (parent target : Claim) (kind : Indication) : Prop :=
  x.cited s parent ∧ (∃ k, x.component parent k) ∧ (∃ k, x.component target k) ∧
  match kind with
  | .matching => ∀ k, x.component target k ↔ x.component parent k
  | .inclusion =>
      (∀ k, x.component target k → x.component parent k) ∧
      ∃ k, x.component parent k ∧ ¬ x.component target k
  | .entailment =>
      ∃ k, (∀ j, x.component target j ↔ j = k) ∧
        ¬ x.component parent k ∧ x.mental s parent k

theorem inclusion_not_matching {x : Lexicon} {s : Nat} {p t : Claim}
    (part : Denotes x s p t .inclusion) : ¬ Denotes x s p t .matching := by
  intro whole
  obtain ⟨k, hp, ht⟩ := part.2.2.2.2
  exact ht ((whole.2.2.2 k).mpr hp)

theorem entailment_not_inclusion {x : Lexicon} {s : Nat} {p t : Claim}
    (external : Denotes x s p t .entailment) : ¬ Denotes x s p t .inclusion := by
  intro part
  obtain ⟨k, single, outside, _⟩ := external.2.2.2
  exact outside (part.2.2.2.1 k ((single k).mpr rfl))

structure Ledger where
  active : Nat → Prop
  approved : Need → Prop
  defeated : Need → Prop
  negativeEvidence : Need → Prop
  roleEvidence : Frame → Role → Prop
  lexicon : Lexicon

def Conditions (l : Ledger) (n : Need) : Prop :=
  match n.rule with
  | .unary (.indication k) p => Denotes l.lexicon n.source p n.target k
  | .composition e a t =>
      e.context.occurrence = a.context.occurrence ∧ e.context.occurrence = t.context.occurrence
  | _ => True

def Valid (l : Ledger) (n : Need) : Prop :=
  l.active n.source ∧ l.approved n ∧ ¬ l.defeated n ∧
    (n.target.sign = .negative → l.negativeEvidence n) ∧ Conditions l n

inductive Tree where
  | leaf (source : Nat) (claim : Claim)
  | step (source : Nat) (op : Step) (topic : Nat) (child : Tree)
  | join (source : Nat) (event actor temporal : Tree)

def compose (event actor temporal : Claim) : Claim :=
  { event with context := ⟨event.context.occurrence, actor.context.participant,
                            temporal.context.time⟩ }

def result : Tree → Claim
  | .leaf _ c => c
  | .step _ _ topic child => { result child with topic := topic }
  | .join _ e a t => compose (result e) (result a) (result t)

def head : Tree → Need
  | .leaf s c => ⟨s, .attested, c⟩
  | d@(.step s op _ child) => ⟨s, .unary op (result child), result d⟩
  | d@(.join s e a t) => ⟨s, .composition (result e) (result a) (result t), result d⟩

def obligations : Tree → List Need
  | d@(.leaf ..) => [head d]
  | d@(.step _ _ _ child) => head d :: obligations child
  | d@(.join _ e a t) => head d :: (obligations e ++ obligations a ++ obligations t)

def Licensed (l : Ledger) (d : Tree) : Prop :=
  ∀ n ∈ obligations d, Valid l n

theorem own (d : Tree) : head d ∈ obligations d := by
  cases d <;> simp [obligations]

theorem head_target (d : Tree) : (head d).target = result d := by
  cases d <;> rfl

theorem negative_requires_evidence {l : Ledger} {d : Tree}
    (h : Licensed l d) (hn : (result d).sign = .negative) :
    l.negativeEvidence (head d) :=
  (h _ (own d)).2.2.2.1 ((congrArg Claim.sign (head_target d)).trans hn)

theorem step_iff (l : Ledger) (s : Nat) (op : Step) (topic : Nat) (child : Tree) :
    Licensed l (.step s op topic child) ↔
      Valid l (head (.step s op topic child)) ∧ Licensed l child := by
  simp [Licensed, obligations]

theorem lineage_iff (l : Ledger) (s propertyId topic : Nat) (child : Tree) :
    Licensed l (.step s (.lineage propertyId) topic child) ↔
      Valid l ⟨s, .unary (.lineage propertyId) (result child),
               { result child with topic := topic }⟩ ∧ Licensed l child :=
  step_iff l s (.lineage propertyId) topic child

theorem licensed_indication {l : Ledger} {s topic : Nat} {k : Indication} {child : Tree}
    (h : Licensed l (.step s (.indication k) topic child)) :
    Denotes l.lexicon s (result child) { result child with topic := topic } k :=
  (h _ (own _)).2.2.2.2

theorem step_frame (s topic : Nat) (op : Step) (d : Tree) :
    (result (.step s op topic d)).context = (result d).context ∧
    (result (.step s op topic d)).speech = (result d).speech ∧
    (result (.step s op topic d)).sign = (result d).sign := ⟨rfl, rfl, rfl⟩

theorem join_iff (l : Ledger) (s : Nat) (e a t : Tree) :
    Licensed l (.join s e a t) ↔
      Valid l (head (.join s e a t)) ∧ Licensed l e ∧ Licensed l a ∧ Licensed l t := by
  simp [Licensed, obligations]
  intro _
  constructor
  · intro all
    exact ⟨fun n h => all n (Or.inl h), fun n h => all n (Or.inr (Or.inl h)),
           fun n h => all n (Or.inr (Or.inr h))⟩
  · rintro ⟨he,ha,ht⟩ n (h | h | h)
    · exact he n h
    · exact ha n h
    · exact ht n h

theorem join_same_occurrence {l : Ledger} {s : Nat} {e a t : Tree}
    (h : Licensed l (.join s e a t)) :
    (result e).context.occurrence = (result a).context.occurrence ∧
    (result e).context.occurrence = (result t).context.occurrence :=
  (h _ (own _)).2.2.2.2

theorem request_not_report (s : Nat) (op : Step) (topic : Nat) (d : Tree)
    (h : (result d).speech = .request) :
    (result (.step s op topic d)).speech ≠ .report := by
  change (result d).speech ≠ .report
  rw [h]
  intro bad
  cases bad

theorem compose_frame (e a t : Claim) :
    (compose e a t).context.occurrence = e.context.occurrence ∧
    (compose e a t).context.participant = a.context.participant ∧
    (compose e a t).context.time = t.context.time ∧
    (compose e a t).speech = e.speech ∧ (compose e a t).sign = e.sign :=
  ⟨rfl, rfl, rfl, rfl, rfl⟩

theorem roles_independent (base : Ledger) (f : Frame) (a p c e s : Prop) :
    ∃ l : Ledger, (l.roleEvidence f .agent ↔ a) ∧
      (l.roleEvidence f .patient ↔ p) ∧ (l.roleEvidence f .cause ↔ c) ∧
      (l.roleEvidence f .effect ↔ e) ∧ (l.roleEvidence f .syntacticSubject ↔ s) ∧
      (∀ d, Licensed l d ↔ Licensed base d) := by
  let roles : Frame → Role → Prop := fun _ r =>
    match r with
    | .agent => a
    | .patient => p
    | .cause => c
    | .effect => e
    | .syntacticSubject => s
  exact ⟨{ base with roleEvidence := roles }, Iff.rfl, Iff.rfl, Iff.rfl, Iff.rfl,
    Iff.rfl, fun _ => Iff.rfl⟩

def withdraw (l : Ledger) (s : Nat) : Ledger :=
  { l with active := fun k => l.active k ∧ k ≠ s }

theorem withdrawal_iff (l : Ledger) (s : Nat) (d : Tree) :
    Licensed (withdraw l s) d ↔ Licensed l d ∧ ∀ n ∈ obligations d, n.source ≠ s := by
  constructor
  · intro h
    exact ⟨fun n hn => ⟨(h n hn).1.1, (h n hn).2⟩, fun n hn => (h n hn).1.2⟩
  · rintro ⟨h, keep⟩ n hn
    exact ⟨⟨(h n hn).1, keep n hn⟩, (h n hn).2⟩

theorem withdrawal_blocks (l : Ledger) (d : Tree) (n : Need) (h : n ∈ obligations d) :
    ¬ Licensed (withdraw l n.source) d := by
  intro keep
  exact ((withdrawal_iff l n.source d).mp keep).2 n h rfl

/- A logical consequence can have either source classification. As in
Nabt.MantuqMafhum, logical implication alone does not classify an occurrence.
Only an explicitly marked mafhum step propagates through composition. -/
def merge : Channel → Channel → Channel
  | .mantuq, .mantuq => .mantuq
  | _, _ => .mafhum

def channel : Tree → Channel
  | .leaf .. => .mantuq
  | .step _ (.inference _ .mafhum) _ _ => .mafhum
  | .step _ _ _ child => channel child
  | .join _ e a t => merge (channel e) (merge (channel a) (channel t))

def Direct : Tree → Prop
  | .leaf .. => True
  | .step _ (.inference _ .mafhum) _ _ => False
  | .step _ _ _ child => Direct child
  | .join _ e a t => Direct e ∧ Direct a ∧ Direct t

theorem merge_direct (x y : Channel) :
    merge x y = .mantuq ↔ x = .mantuq ∧ y = .mantuq := by
  cases x <;> cases y <;> simp [merge]

theorem channel_direct (d : Tree) : channel d = .mantuq ↔ Direct d := by
  induction d with
  | leaf => simp [channel, Direct]
  | step s op topic child ih =>
    cases op with
    | lineage => simp [channel, Direct, ih]
    | indication => simp [channel, Direct, ih]
    | inference ruleId reading => cases reading <;> simp [channel, Direct, ih]
  | join s e a t he ha ht => simp [channel, Direct, merge_direct, he, ha, ht]

def Tagged (l : Ledger) (d : Tree) (k : Channel) : Prop :=
  Licensed l d ∧ channel d = k

theorem partition {l : Ledger} {d : Tree} (h : Licensed l d) :
    Tagged l d .mantuq ∨ Tagged l d .mafhum := by
  cases hc : channel d with
  | mantuq => exact Or.inl ⟨h, hc⟩
  | mafhum => exact Or.inr ⟨h, hc⟩

theorem disjointness {l : Ledger} {d : Tree} (h : Tagged l d .mantuq) :
    ¬ Tagged l d .mafhum := by
  intro other
  have bad : Channel.mantuq = Channel.mafhum := h.2.symm.trans other.2
  cases bad

def Yields (l : Ledger) (k : Channel) (c : Claim) : Prop :=
  ∃ d, Tagged l d k ∧ result d = c

/- An external NABT adapter must separately prove this replay implication
against its retained occurrence and current ledger. No adapter is assumed. -/
structure Bridge (Receipt : Type) where
  replay : Ledger → Receipt → Prop
  tree : Receipt → Tree
  sound : ∀ l r, replay l r → Licensed l (tree r)

theorem bridge_partition {Receipt : Type} (b : Bridge Receipt) (l : Ledger) (r : Receipt)
    (h : b.replay l r) :
    Tagged l (b.tree r) .mantuq ∨ Tagged l (b.tree r) .mafhum :=
  partition (b.sound l r h)

/- Forgetting a proof loses exclusivity. A distinct claim can also lack
either channel. These three claims differ only by their topics. -/
private def sample (k : Nat) : Claim := ⟨k, ⟨0, 0, 0⟩, .report, .positive⟩

private def model : Ledger where
  active := fun _ => True
  approved := fun n => n.target.topic ≠ 2
  defeated := fun _ => False
  negativeEvidence := fun _ => False
  roleEvidence := fun _ _ => False
  lexicon := ⟨fun _ _ => False, fun _ _ => False, fun _ _ _ => False⟩

theorem raw_countermodel :
    ∃ (l : Ledger) (p q : Claim), Yields l .mantuq p ∧ Yields l .mafhum p ∧
      (∀ k, ¬ Yields l k q) := by
  refine ⟨model, sample 0, sample 2, ?_, ?_, ?_⟩
  · refine ⟨.leaf 0 (sample 0), ⟨?_, rfl⟩, rfl⟩
    simp [Licensed, obligations, Valid, Conditions, head, model, sample]
  · refine ⟨.step 2 (.inference 7 .mafhum) 0 (.leaf 1 (sample 1)), ⟨?_, rfl⟩, rfl⟩
    simp [Licensed, obligations, Valid, Conditions, head, result, model, sample]
  · rintro k ⟨d, tag, hd⟩
    have denied : (head d).target.topic ≠ 2 := (tag.1 _ (own d)).2.1
    rw [head_target, hd] at denied
    exact denied rfl

/-- Person is relative to the reported speech event. The supplied anchor
is an integer day, so shifting backwards is not truncated at zero. -/
namespace Deixis
inductive Person where
  | speaker | addressee | third
  deriving DecidableEq
structure Utterance where
  speaker : Nat
  addressee : Nat
  third : Option Nat
  day : Int

def who (u : Utterance) : Person → Option Nat
  | .speaker => some u.speaker
  | .addressee => some u.addressee
  | .third => u.third

def quote (u : Utterance) (s a : Nat) (t : Option Nat) (offset : Int) : Utterance :=
  ⟨s, a, t, u.day + offset⟩

theorem quoted_roles (u : Utterance) (s a : Nat) (t : Option Nat) (d : Int) :
    who (quote u s a t d) .speaker = some s ∧
    who (quote u s a t d) .addressee = some a ∧
    who (quote u s a t d) .third = t := by
  exact ⟨rfl, rfl, rfl⟩

theorem quote_shift (u : Utterance) (s a : Nat) (t : Option Nat) (d r : Int) :
    (quote u s a t d).day + r = u.day + (d + r) := by
  exact Int.add_assoc u.day d r

theorem tomorrow_in_yesterday (u : Utterance) (s a : Nat) (t : Option Nat) :
    (quote u s a t (-1)).day + 1 = u.day := by
  rw [quote_shift]
  omega
end Deixis

end Nabt.EvidenceClosure

#print axioms Nabt.EvidenceClosure.Deixis.tomorrow_in_yesterday

#print axioms Nabt.EvidenceClosure.partition
#print axioms Nabt.EvidenceClosure.disjointness
#print axioms Nabt.EvidenceClosure.raw_countermodel
#print axioms Nabt.EvidenceClosure.licensed_indication
#print axioms Nabt.EvidenceClosure.withdrawal_iff
