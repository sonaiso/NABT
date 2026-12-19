import Nabt.UnitDiscovery

/-!
Source-relative clause witnesses. Reuse UnitDiscovery for all coordinates.
The generic recursive algebra leaves head selection and scope to its rule
inventory. Here a particular parse supplies those choices and a separate
inventory must support every relation. No word order heuristic, classification
of raw text, or truth of an inventory entry follows from structural validity.
-/
namespace Nabt.SentenceProof

open Nabt.UnitDiscovery
set_option autoImplicit false

inductive Kind where
  | nominal | verbal
  deriving DecidableEq, Repr

/-- The local head is the whole typed predication, with both source spans.
Neither the first printed token nor a semantic agent is designated as head. -/
inductive Frame where
  | nominal (topic khabar : Span)
  | verbal (verb subject : Span)
  deriving DecidableEq, Repr

def Frame.kind : Frame → Kind
  | .nominal _ _ => .nominal
  | .verbal _ _ => .verbal

def Frame.musnad : Frame → Span
  | .nominal _ k => k
  | .verbal v _ => v

def Frame.musnadIlayh : Frame → Span
  | .nominal t _ => t
  | .verbal _ s => s

inductive Side where
  | musnad | musnadIlayh
  deriving DecidableEq, Repr

def Frame.select (f : Frame) : Side → Span
  | .musnad => f.musnad
  | .musnadIlayh => f.musnadIlayh

inductive Relation where
  | predicative (kind : Kind)
  | restrictive
  | genitive
  deriving DecidableEq, Repr

inductive Modifier where
  | restriction (attributeSpan : Span)
  | idafa (genitiveSpan : Span)
  deriving DecidableEq, Repr

def Modifier.span : Modifier → Span
  | .restriction s | .idafa s => s

def Modifier.relation : Modifier → Relation
  | .restriction _ => .restrictive
  | .idafa _ => .genitive

inductive Dependent where
  | prepositional (phrase : Span)
  | adverbial (phrase : Span)
  deriving DecidableEq, Repr

def Dependent.span : Dependent → Span
  | .prepositional s | .adverbial s => s

inductive Position where
  | predicate | object | attribute | circumstance
  deriving DecidableEq, Repr

/-- A relative connection alone supplies no syntactic position. -/
inductive Link where
  | relative
  | occupying (role : Position)
  deriving DecidableEq, Repr

def Link.position : Link → Option Position
  | .relative => none
  | .occupying role => some role

inductive Evidence where
  | related (relation : Relation) (anchor other : Span)
  | attached (anchor : Span) (phrase : Dependent)
  | embedded (anchor : Span) (link : Link) (inner : Frame)
  deriving DecidableEq, Repr

structure Context where
  source : Source Nat
  evidence : List Evidence

def Context.has (c : Context) (item : Evidence) : Bool := decide (item ∈ c.evidence)

def separate (x y : Span) : Bool := decide (x.stop ≤ y.start ∨ y.stop ≤ x.start)

def Frame.fact (f : Frame) : Evidence :=
  .related (.predicative f.kind) f.musnad f.musnadIlayh

def Frame.ok (c : Context) (f : Frame) : Bool :=
  validSpan c.source f.musnad && validSpan c.source f.musnadIlayh &&
    separate f.musnad f.musnadIlayh && c.has f.fact

inductive Parse where
  | core (frame : Frame)
  | bare (phrase : Dependent)
  | modify (host : Parse) (side : Side) (detail : Modifier)
  | attach (host : Parse) (side : Side) (phrase : Dependent)
  | embed (host : Parse) (side : Side) (link : Link) (inner : Parse)

/-- Clause embedding has its own operation. It is independent of the three
binary source relations and retains the complete inner parse. -/
def ClauseEmbedding (host : Parse) (side : Side) (link : Link) (inner : Parse) : Parse :=
  .embed host side link inner

/-- Local and global projections differ exactly at an embedding. -/
def heads : Parse → List Frame
  | .core f => [f]
  | .bare _ => []
  | .modify p _ _ | .attach p _ _ | .embed p _ _ _ => heads p

def spans : Parse → List Span
  | .core f => [f.musnad, f.musnadIlayh]
  | .bare d => [d.span]
  | .modify p _ m => m.span :: spans p
  | .attach p _ d => d.span :: spans p
  | .embed p _ _ q => spans p ++ spans q

def fresh (c : Context) (p : Parse) (s : Span) : Bool :=
  validSpan c.source s && (spans p).all (separate s)

def valid (c : Context) : Parse → Bool
  | .core f => f.ok c
  | .bare _ => false
  | .modify p side m =>
    valid c p && (fresh c p m.span && (heads p).any fun f =>
      c.has (.related m.relation (f.select side) m.span))
  | .attach p side d =>
    valid c p && (fresh c p d.span && (heads p).any fun f =>
      c.has (.attached (f.select side) d))
  | .embed p side link q =>
    valid c p && (valid c q && ((spans q).all (fresh c p) &&
      (heads p).any fun f => (heads q).any fun g =>
        c.has (.embedded (f.select side) link g)))

theorem bare_rejected (c : Context) (d : Dependent) : valid c (.bare d) = false := rfl

theorem relative_no_position : Link.relative.position = none := rfl

theorem modification_preserves (p : Parse) (s : Side) (m : Modifier) :
    heads (.modify p s m) = heads p := rfl

theorem attachment_preserves (p : Parse) (s : Side) (d : Dependent) :
    heads (.attach p s d) = heads p := rfl

theorem embedding_preserves (p q : Parse) (s : Side) (link : Link) :
    heads (.embed p s link q) = heads p := rfl

theorem modification_iff (c : Context) (p : Parse) (s : Side) (m : Modifier)
    (f : Frame) (hf : heads p = [f]) :
    valid c (.modify p s m) = true ↔ valid c p = true ∧ fresh c p m.span = true ∧
      Evidence.related m.relation (f.select s) m.span ∈ c.evidence := by
  simp [valid, hf, Context.has]

theorem attachment_iff (c : Context) (p : Parse) (s : Side) (d : Dependent)
    (f : Frame) (hf : heads p = [f]) :
    valid c (.attach p s d) = true ↔ valid c p = true ∧ fresh c p d.span = true ∧
      Evidence.attached (f.select s) d ∈ c.evidence := by
  simp [valid, hf, Context.has]

theorem embedding_iff (c : Context) (p q : Parse) (s : Side) (link : Link)
    (f g : Frame) (hf : heads p = [f]) (hg : heads q = [g]) :
    valid c (ClauseEmbedding p s link q) = true ↔
      valid c p = true ∧ valid c q = true ∧ (∀ t ∈ spans q, fresh c p t = true) ∧
      Evidence.embedded (f.select s) link g ∈ c.evidence := by
  simp [ClauseEmbedding, valid, hf, hg, Context.has, List.all_eq_true]

/-- Structural induction, with no bound on the number of nested clauses.
The surviving head is itself witnessed, with the original orientation. -/
theorem local_head (c : Context) (p : Parse) (h : valid c p = true) :
    ∃ f, heads p = [f] ∧ f.ok c = true := by
  induction p with
  | core f => exact ⟨f, rfl, h⟩
  | bare d => simp [valid] at h
  | modify p s m ih =>
    rw [valid, Bool.and_eq_true] at h
    exact ih h.1
  | attach p s d ih =>
    rw [valid, Bool.and_eq_true] at h
    exact ih h.1
  | embed p s link q ih _ =>
    rw [valid, Bool.and_eq_true] at h
    exact ih h.1

theorem head_unique (c : Context) (p : Parse) (h : valid c p = true)
    (x y : Frame) (hx : x ∈ heads p) (hy : y ∈ heads p) : x = y := by
  obtain ⟨f, hf, _⟩ := local_head c p h
  rw [hf, List.mem_singleton] at hx hy
  exact hx.trans hy.symm

theorem head_evidence (c : Context) (p : Parse) (h : valid c p = true)
    (f : Frame) (hf : f ∈ heads p) :
    ValidSpan c.source f.musnad ∧ ValidSpan c.source f.musnadIlayh ∧
    (f.musnad.stop ≤ f.musnadIlayh.start ∨ f.musnadIlayh.stop ≤ f.musnad.start) ∧
    f.fact ∈ c.evidence := by
  obtain ⟨g, hg, ok⟩ := local_head c p h
  rw [hg, List.mem_singleton] at hf
  subst f
  simpa only [Frame.ok, validSpan, Context.has, separate, Bool.and_eq_true,
    decide_eq_true_eq, and_assoc] using ok

theorem distinct_components (c : Context) (p : Parse) (h : valid c p = true)
    (f : Frame) (hf : f ∈ heads p) : f.musnad ≠ f.musnadIlayh := by
  obtain ⟨hm, _, hd, _⟩ := head_evidence c p h f hf
  unfold ValidSpan at hm
  have hpos : f.musnad.start < f.musnad.stop := hm.2.2.2.2.1
  intro eq
  rw [← eq] at hd
  omega

/-- Every embedded scope, including a nested one, has its own complete
licensed predication. Navigation does not merge the two sets of local heads. -/
inductive Within : Parse → Parse → Prop where
  | here (p : Parse) : Within p p
  | modify {x p : Parse} (s : Side) (m : Modifier) :
      Within x p → Within x (.modify p s m)
  | attach {x p : Parse} (s : Side) (d : Dependent) :
      Within x p → Within x (.attach p s d)
  | outer {x p : Parse} (s : Side) (l : Link) (q : Parse) :
      Within x p → Within x (.embed p s l q)
  | inner {x q : Parse} (p : Parse) (s : Side) (l : Link) :
      Within x q → Within x (.embed p s l q)

theorem within_valid (c : Context) (x p : Parse) (path : Within x p) :
    valid c p = true → valid c x = true := by
  induction path with
  | here => exact fun h => h
  | modify _ _ _ ih =>
    intro h
    rw [valid, Bool.and_eq_true] at h
    exact ih h.1
  | attach _ _ _ ih =>
    intro h
    rw [valid, Bool.and_eq_true] at h
    exact ih h.1
  | outer _ _ _ _ ih =>
    intro h
    rw [valid, Bool.and_eq_true] at h
    exact ih h.1
  | inner _ _ _ _ ih =>
    intro h
    rw [valid, Bool.and_eq_true, Bool.and_eq_true] at h
    exact ih h.2.1

theorem nested_head (c : Context) (x p : Parse) (path : Within x p)
    (h : valid c p = true) : ∃ f, heads x = [f] ∧ f.ok c = true :=
  local_head c x (within_valid c x p path h)

def verdict (c : Context) (p : Parse) : Nat :=
  if valid c p then
    match heads p with
    | [f] => match f.kind with
      | .nominal => 1
      | .verbal => 2
    | _ => 0
  else 0

theorem verdict_iff (c : Context) (p : Parse) :
    verdict c p ≠ 0 ↔ valid c p = true := by
  cases h : valid c p with
  | false => simp [verdict, h]
  | true =>
    obtain ⟨f, hf, _⟩ := local_head c p h
    cases f <;> simp [verdict, h, hf, Frame.kind]

namespace Sample

/-- Abstract token coordinates. Distinct readings of tokens 0,1 are explicit
countermodels to inferring a single head from source identity alone. -/
def atToken (i : Nat) : Span := ⟨1, 1, 1, 1, i, i+1⟩
def n : Frame := .nominal (atToken 0) (atToken 1)
def v : Frame := .verbal (atToken 0) (atToken 1)
def sub : Frame := .verbal (atToken 5) (atToken 6)
def d : Dependent := .prepositional (atToken 4)
def ctx : Context :=
  ⟨⟨1, 1, 1, 1, [10,11,12,13,14,15,16]⟩,
   [n.fact, v.fact, sub.fact,
    .related .restrictive (atToken 0) (atToken 2),
    .related .genitive (atToken 0) (atToken 3),
    .attached (atToken 1) d, .embedded (atToken 0) .relative sub]⟩
def modified : Parse := .modify (.core n) .musnadIlayh (.restriction (atToken 2))
def gen : Parse := .modify modified .musnadIlayh (.idafa (atToken 3))
def attached : Parse := .attach gen .musnad d
def nested : Parse := .embed attached .musnadIlayh .relative (.core sub)

theorem alternative_readings :
    valid ctx (.core n) = true ∧ valid ctx (.core v) = true ∧ n ≠ v := by
  decide +kernel

/-- Nominal, verbal, restriction, genitive, attached phrase, embedding,
inner scope, bare phrase, wrong anchor, unsupported position, repeated span. -/
def probes : List Parse :=
  [.core n, .core v, modified, gen, attached, nested, .core sub, .bare d,
   .attach gen .musnadIlayh d,
   .embed attached .musnadIlayh (.occupying .attribute) (.core sub),
   .attach attached .musnad d]

set_option maxRecDepth 4096 in
set_option maxHeartbeats 2000000 in
theorem probe_results :
    probes.map (verdict ctx) = [1,2,1,1,1,1,2,0,0,0,0] := by decide +kernel

end Sample

def exportSentences : IO Unit := IO.println (Sample.probes.map (verdict Sample.ctx))

/-!
A concrete conditional instance, not an oracle for parsing. The first eleven
coordinates are the segment line numbers of Quranic Arabic Corpus morphology
0.4, 18:23 (file sha256 a1d12923815341face765083805d2148ed2d9f5cc3f7d6665219d887675d8c46).
See https://corpus.quran.com/wordmorphology.jsp?location=(18:23:5)
and https://irobquran.com/al-kahf/23 . The last coordinate is a distinct
analysis slot, tagged zero and reserved for the supplied implicit subject.
No token is inserted into the source. Excluding that premise rejects the
outer frame. The demonstrative object's analysis and the rest of the
discourse require further evidence beyond this local predication test.
-/
namespace QuotedSpeech

def slot (lo hi : Nat) : Span := ⟨18, 4, 23, 1, lo, hi⟩
def provenance : Source Nat :=
  ⟨18, 4, 23, 1, [63067,63068,63069,63070,63071,63072,63073,63074,63075,63076,63077,0]⟩
def saying : Frame := .verbal (slot 2 4) (slot 11 12)
def content : Frame := .nominal (slot 7 8) (slot 8 9)
def about : Dependent := .prepositional (slot 4 6)
def tomorrow : Dependent := .adverbial (slot 10 11)
def outerClause : Parse := .attach (.core saying) .musnad about
def quotation : Parse := .attach (.core content) .musnad tomorrow
def embedded : Parse := ClauseEmbedding outerClause .musnad (.occupying .object) quotation
def support : List Evidence :=
  [saying.fact, content.fact, .attached saying.musnad about, .attached content.musnad tomorrow,
   .embedded saying.musnad (.occupying .object) content]
def record : Context := ⟨provenance, support⟩
def removeOne (e : Evidence) : Context := ⟨provenance, support.filter (fun x => decide (x ≠ e))⟩

theorem retained_coordinates :
    spanAtoms provenance content.musnad = [63075] ∧
    spanAtoms provenance content.musnadIlayh = [63074] ∧
    spanAtoms provenance saying.musnadIlayh = [0] ∧
    heads embedded = [saying] ∧ heads quotation = [content] := by
  decide +kernel

set_option maxRecDepth 8192 in
set_option maxHeartbeats 6000000 in
theorem minimal_for_this_parse :
    valid record embedded = true ∧
    support.map (fun e => valid (removeOne e) embedded) = [false,false,false,false,false] ∧
    valid (removeOne saying.fact) quotation = true ∧
    valid (removeOne content.fact) outerClause = true ∧
    valid record (.attach (.core content) .musnadIlayh tomorrow) = false := by
  decide +kernel

end QuotedSpeech

end Nabt.SentenceProof

#print axioms Nabt.SentenceProof.QuotedSpeech.minimal_for_this_parse

#print axioms Nabt.SentenceProof.head_unique
#print axioms Nabt.SentenceProof.head_evidence
#print axioms Nabt.SentenceProof.nested_head
#print axioms Nabt.SentenceProof.embedding_iff
#print axioms Nabt.SentenceProof.relative_no_position
