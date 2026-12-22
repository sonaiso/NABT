import Init

/-! Conditional diagnostic, independent of the production licence. Fin 100
indexes the supplied inventory by number minus one. No claim that all Arabic
readings occur in a candidate list, or that a detector has correctly recovered
a slot, the extent of an utterance, its force, or the speaker's intention. -/
namespace GovernorLaw

inductive Link where
  | predicative | embedding | restrictive | operatorScope | unresolved
  deriving DecidableEq, Repr

inductive Force where
  | report | request | otherConstruction
  deriving DecidableEq, Repr

structure Reading where
  governor : Fin 100
  slot : Nat
  scope : Nat
  link : Link
  force : Force
  deriving DecidableEq, Repr

/-- Missing witnesses do not eliminate alternatives. An explicit witness
is restricted to its stated scope by the caller. -/
inductive Witness where
  | governor (g : Fin 100)
  | slot (i : Nat)
  | scope (s : Nat)
  | link (k : Link)
  | force (f : Force)
  deriving DecidableEq, Repr

def accepts (r : Reading) : Witness → Bool
  | .governor g => decide (r.governor = g)
  | .slot i => decide (r.slot = i)
  | .scope s => decide (r.scope = s)
  | .link k => decide (r.link = k)
  | .force f => decide (r.force = f)

def retain (rs : List Reading) (ws : List Witness) : List Reading :=
  rs.filter fun r => ws.all (accepts r)

theorem exact_filter (rs : List Reading) (ws : List Witness) (r : Reading) :
    r ∈ retain rs ws ↔ r ∈ rs ∧ ws.all (accepts r) = true := by
  simp only [retain, List.mem_filter]

theorem no_witness (rs : List Reading) : retain rs [] = rs := by
  simp [retain]

theorem refine_iff (rs : List Reading) (ws : List Witness) (r : Reading)
    (w : Witness) :
    r ∈ retain rs (w :: ws) ↔ r ∈ retain rs ws ∧ accepts r w = true := by
  simp only [exact_filter, List.all_cons, Bool.and_eq_true]
  exact ⟨fun h => ⟨⟨h.1, h.2.2⟩, h.2.1⟩, fun h => ⟨h.1.1, h.2, h.1.2⟩⟩

theorem withdrawal (rs : List Reading) (ws : List Witness) (w : Witness)
    (r : Reading) (h : r ∈ retain rs (w :: ws)) :
    r ∈ retain rs ws := ((refine_iff rs ws r w).mp h).1

theorem evidence_effect (rs : List Reading) (ws : List Witness) (w : Witness)
    (r : Reading) (h : r ∈ retain rs ws) :
    r ∈ retain rs (w :: ws) ↔ accepts r w = true :=
  ⟨fun k => ((refine_iff rs ws r w).mp k).2, fun k => (refine_iff rs ws r w).mpr ⟨h,k⟩⟩

theorem restore_with_witness (rs : List Reading) (ws : List Witness)
    (w : Witness) (r : Reading) :
    r ∈ retain rs (w :: ws) ↔ r ∈ (retain rs ws).filter (fun t => accepts t w) := by
  rw [refine_iff, List.mem_filter]

theorem claim_slot (rs : List Reading) (ws : List Witness)
    (r : Reading) (g : Fin 100) (i : Nat) :
    r ∈ retain rs (.governor g :: .slot i :: ws) ↔
      (r ∈ retain rs ws ∧ r.slot = i) ∧ r.governor = g := by
  simp only [refine_iff, accepts, decide_eq_true_eq]

/-- A shared governor, syntactic position and predicative link can occur
in both a report and a request. Force needs its own witness. -/
def pair (g : Fin 100) (i s : Nat) : List Reading :=
  [⟨g,i,s,.predicative,.report⟩, ⟨g,i,s,.predicative,.request⟩]

def common (g : Fin 100) (i s : Nat) : List Witness :=
  [.governor g, .slot i, .scope s, .link .predicative]

theorem force_ambiguous (g : Fin 100) (i s : Nat) :
    retain (pair g i s) (common g i s) = pair g i s := by
  simp [retain, pair, common, accepts]

theorem disambiguate_request (g : Fin 100) (i s : Nat) :
    retain (pair g i s) (.force .request :: common g i s) =
      [⟨g,i,s,.predicative,.request⟩] := by
  simp [retain, pair, common, accepts]

theorem disambiguate_report (g : Fin 100) (i s : Nat) :
    retain (pair g i s) (.force .report :: common g i s) =
      [⟨g,i,s,.predicative,.report⟩] := by
  simp [retain, pair, common, accepts]

/-- This is a projection to a matrix claim, not a truth judgement. -/
def matrixReport (r : Reading) (main : Nat) : Bool :=
  decide (r.scope = main) && decide (r.link = .predicative) && decide (r.force = .report)

theorem no_projection_from_embedding (r : Reading) (s : Nat)
    (h : r.scope ≠ s) : matrixReport r s = false := by
  simp [matrixReport, h]

theorem no_request_as_report (r : Reading) (s : Nat)
    (h : r.force = .request) : matrixReport r s = false := by
  simp [matrixReport,h]

/-- Truth sets for a single proposition. Empty is distinct from false.
Products below assume independent feasible completions of supplied inputs. -/
inductive Bounds where
  | empty | onlyFalse | undetermined | onlyTrue
  deriving DecidableEq, Repr

def choices : Bounds → List Bool
  | .empty => []
  | .onlyFalse => [false]
  | .undetermined => [false,true]
  | .onlyTrue => [true]

def lower : Bounds → Bool
  | .empty | .onlyTrue => true
  | _ => false
def upper : Bounds → Bool
  | .empty | .onlyFalse => false
  | _ => true

def meet (a b : Bounds) : Bounds :=
  if a == .empty || b == .empty then .empty
  else if a == .onlyFalse || b == .onlyFalse then .onlyFalse
  else if a == .onlyTrue && b == .onlyTrue then .onlyTrue
  else .undetermined

theorem exact_interval (a : Bounds) (z : Bool) :
    z ∈ choices a ↔ (lower a = true → z = true) ∧ (z = true → upper a = true) := by
  cases a <;> cases z <;> decide

theorem meet_exact (a b : Bounds) (z : Bool) :
    z ∈ choices (meet a b) ↔
      (choices a).any (fun x => (choices b).any (fun y => (x && y) == z)) = true := by
  cases a <;> cases b <;> cases z <;> decide

theorem meet_endpoints (a b : Bounds) (ha : a ≠ .empty) (hb : b ≠ .empty) :
    lower (meet a b) = (lower a && lower b) ∧
    upper (meet a b) = (upper a && upper b) := by
  cases a <;> cases b <;> simp_all [meet,lower,upper]

theorem meet_associative (a b c : Bounds) :
    meet (meet a b) c = meet a (meet b c) := by
  cases a <;> cases b <;> cases c <;> decide

def conjunction : List Bounds → Bounds
  | [] => .onlyTrue
  | a :: xs => meet a (conjunction xs)

theorem true_iff (a b : Bounds) :
    meet a b = .onlyTrue ↔ a = .onlyTrue ∧ b = .onlyTrue := by
  cases a <;> cases b <;> decide

theorem conjunction_true (xs : List Bounds) :
    conjunction xs = .onlyTrue ↔ xs.all (fun x => decide (x = .onlyTrue)) = true := by
  induction xs with
  | nil => decide
  | cons x xs ih =>
    simp only [conjunction, true_iff, ih, List.all_cons, Bool.and_eq_true, decide_eq_true_eq]

inductive Verdict where
  | conflict | vetoed | failedCondition | awaitEvidence | supported
  deriving DecidableEq, Repr

/-- The second argument is evidence of a *blocker*. A known absent
blocker and an unknown blocker are distinct. -/
def judge (required blocker : Bounds) : Verdict :=
  if required == .empty || blocker == .empty then .conflict
  else if blocker == .onlyTrue then .vetoed
  else if required == .onlyFalse then .failedCondition
  else if required == .onlyTrue && blocker == .onlyFalse then .supported
  else .awaitEvidence

theorem support_iff (a b : Bounds) :
    judge a b = .supported ↔ a = .onlyTrue ∧ b = .onlyFalse := by
  cases a <;> cases b <;> decide

theorem conflict_iff (a b : Bounds) :
    judge a b = .conflict ↔ a = .empty ∨ b = .empty := by
  cases a <;> cases b <;> decide

theorem veto_iff (a b : Bounds) :
    judge a b = .vetoed ↔ a ≠ .empty ∧ b = .onlyTrue := by
  cases a <;> cases b <;> decide

theorem withdraw_blocker_clearance :
    judge .onlyTrue .onlyFalse = .supported ∧
    judge .onlyTrue .undetermined = .awaitEvidence ∧
    judge .onlyTrue .onlyTrue = .vetoed := by decide

theorem requirements_iff (xs : List Bounds) (b : Bounds) :
    judge (conjunction xs) b = .supported ↔
      xs.all (fun x => decide (x = .onlyTrue)) = true ∧ b = .onlyFalse := by
  rw [support_iff, conjunction_true]

end GovernorLaw
