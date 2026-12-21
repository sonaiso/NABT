import Std

/-!
Finite, one-step policy for a single scoped conclusion. As in
Nabt.QualifiedInference, an absent blocker needs explicit negative support.
We study disjunction over complete paths and changes to their active evidence.
Inputs are already interpreted and scoped. This does not establish a reading,
source reliability, causal truth, normative authority or runtime refinement.
A failed gate means no accepted path, never a proof of the opposite conclusion.
-/
namespace CausalPolicy
set_option autoImplicit false

/-- Disjoint keys prevent a descriptive observation from serving as a norm. -/
inductive Key where
  | fact (id : String)
  | norm (id : String)
  deriving DecidableEq

structure Bits where
  pos : Bool
  neg : Bool
  deriving DecidableEq

/-- 00 unknown, 01 refuted, 11 conflicted, 10 clean. -/
def Bits.clean (b : Bits) : Bool := b.pos && !b.neg
def Bits.clear (b : Bits) : Bool := b.neg && !b.pos

abbrev View := Key → Bits

structure Rule where
  required : List String
  blockers : List String
  deriving DecidableEq

/-- At least one positive premise is mandatory. A blocker is a proposition
whose explicit clean refutation is required. -/
def allows (v : View) (r : Rule) : Bool :=
  !r.required.isEmpty &&
    r.required.all (fun p => (v (.fact p)).clean) &&
    r.blockers.all (fun p => (v (.fact p)).clear)

def gate (v : View) (paths : List Rule) : Bool :=
  paths.any (allows v)

theorem allows_iff (v : View) (r : Rule) :
    allows v r = true ↔
      r.required ≠ [] ∧
      (∀ p ∈ r.required, v (.fact p) = ⟨true, false⟩) ∧
      (∀ p ∈ r.blockers, v (.fact p) = ⟨false, true⟩) := by
  have clean : ∀ b : Bits, b.clean = true ↔ b = ⟨true, false⟩ := by
    rintro ⟨p,n⟩
    cases p <;> cases n <;> decide
  have clear : ∀ b : Bits, b.clear = true ↔ b = ⟨false, true⟩ := by
    rintro ⟨p,n⟩
    cases p <;> cases n <;> decide
  simp [allows, List.all_eq_true, clean, clear, and_assoc]

theorem gate_iff (v : View) (paths : List Rule) :
    gate v paths = true ↔ ∃ r ∈ paths, allows v r = true := by
  exact List.any_eq_true

theorem gate_or (v : View) (a b : List Rule) :
    gate v (a ++ b) = (gate v a || gate v b) := by
  simp [gate]

theorem conflict_blocks_local (v : View) (r : Rule) (p : String)
    (used : p ∈ r.required ∨ p ∈ r.blockers) (both : v (.fact p) = ⟨true, true⟩) :
    allows v r = false := by
  apply Bool.eq_false_iff.mpr
  intro h
  obtain ⟨_,req,blk⟩ := (allows_iff _ _).mp h
  cases used with
  | inl hp => cases both.symm.trans (req p hp)
  | inr hp => cases both.symm.trans (blk p hp)

theorem missing_positive_blocks (v : View) (r : Rule) (p : String)
    (hp : p ∈ r.required) (missing : (v (.fact p)).pos = false) :
    allows v r = false := by
  apply Bool.eq_false_iff.mpr
  intro h
  rw [((allows_iff _ _).mp h).2.1 p hp] at missing
  cases missing

theorem missing_negative_blocks (v : View) (r : Rule) (p : String)
    (hp : p ∈ r.blockers) (missing : (v (.fact p)).neg = false) :
    allows v r = false := by
  apply Bool.eq_false_iff.mpr
  intro h
  rw [((allows_iff _ _).mp h).2.2 p hp] at missing
  cases missing

/-- A premise shared by every path is necessary for the entire gate. -/
theorem necessary_premise (v : View) (paths : List Rule) (p : String)
    (allPaths : ∀ r ∈ paths, p ∈ r.required) (h : gate v paths = true) :
    v (.fact p) = ⟨true, false⟩ := by
  obtain ⟨r,hr,ok⟩ := (gate_iff _ _).mp h
  exact ((allows_iff _ _).mp ok).2.1 p (allPaths r hr)

/-- A ranking may reorder paths. Arbitrary score changes that retain the
same alternatives cannot change acceptance, even with duplicates. -/
def ranked {Score : Type} (v : View) (xs : List (Rule × Score)) : Bool :=
  gate v (xs.map Prod.fst)

theorem no_score_promotion {Score : Type} (v : View) (xs ys : List (Rule × Score))
    (same : (xs.map Prod.fst).Perm (ys.map Prod.fst)) :
    ranked v xs = ranked v ys := by
  apply Bool.eq_iff_iff.mpr
  simp only [ranked, gate_iff, same.mem_iff]

/-- This abstract second gate tests an independent normative premise.
It confers no authorization to act. -/
def normative (v : View) (paths : List Rule) (n : String) : Bool :=
  gate v paths && (v (.norm n)).clean

theorem normative_iff (v : View) (paths : List Rule) (n : String) :
    normative v paths n = true ↔ gate v paths = true ∧ v (.norm n) = ⟨true, false⟩ := by
  unfold normative
  rw [Bool.and_eq_true]
  generalize v (.norm n) = b
  rcases b with ⟨p,m⟩
  cases p <;> cases m <;> simp [Bits.clean]

structure Entry where
  sourceRef : String
  key : Key
  positive : Bool
  deriving DecidableEq

structure Ledger where
  entries : List Entry
  active : Entry → Bool

def hit (d : Ledger) (k : Key) (s : Bool) : Bool :=
  d.entries.any fun e => d.active e && decide (e.key = k) && decide (e.positive = s)

def view (d : Ledger) : View := fun k => ⟨hit d k true, hit d k false⟩

theorem hit_iff (d : Ledger) (k : Key) (s : Bool) :
    hit d k s = true ↔ ∃ e ∈ d.entries, d.active e = true ∧ e.key = k ∧ e.positive = s := by
  simp [hit, List.any_eq_true, and_assoc]

theorem norm_needs_separate_witness (d : Ledger) (paths : List Rule) (n : String)
    (ok : normative (view d) paths n = true) :
    ∃ e ∈ d.entries, d.active e = true ∧ e.key = .norm n ∧ e.positive = true := by
  exact (hit_iff _ _ _).mp (congrArg Bits.pos ((normative_iff _ _ _).mp ok).2)

def setActive (d : Ledger) (e : Entry) (b : Bool) : Ledger :=
  { d with active := fun w => if w = e then b else d.active w }

def withdraw (d : Ledger) (e : Entry) : Ledger := setActive d e false

theorem withdrawal_iff (d : Ledger) (e : Entry) (k : Key) (s : Bool) :
    hit (withdraw d e) k s = true ↔
      ∃ w ∈ d.entries, w ≠ e ∧ d.active w = true ∧ w.key = k ∧ w.positive = s := by
  simp [hit_iff, withdraw, setActive, and_assoc]

theorem withdrawal_creates_no_sign (d : Ledger) (e : Entry) (k : Key) (s : Bool)
    (h : hit (withdraw d e) k s = true) : hit d k s = true := by
  obtain ⟨w,hw,_,rest⟩ := (withdrawal_iff _ _ _ _).mp h
  exact (hit_iff _ _ _).mpr ⟨w,hw,rest⟩

/-- If every path needs p and only e can supply p, none can pass after
withdrawal. This remains true when other requirements were already missing. -/
theorem last_support_removed (d : Ledger) (e : Entry) (paths : List Rule) (p : String)
    (allPaths : ∀ r ∈ paths, p ∈ r.required)
    (sole : ∀ w ∈ d.entries, d.active w = true → w.key = .fact p → w.positive = true → w = e) :
    gate (view (withdraw d e)) paths = false := by
  apply Bool.eq_false_iff.mpr
  intro ok
  have pos := congrArg Bits.pos (necessary_premise _ _ _ allPaths ok)
  obtain ⟨w,hw,ne,live,key,sign⟩ := (withdrawal_iff _ _ _ _).mp pos
  exact ne (sole w hw live key sign)

theorem unrelated_unchanged (d : Ledger) (e : Entry) (k : Key) (hne : e.key ≠ k) :
    view (withdraw d e) k = view d k := by
  have eq : ∀ s, hit (withdraw d e) k s = hit d k s := by
    intro s
    apply Bool.eq_iff_iff.mpr
    refine ⟨withdrawal_creates_no_sign _ _ _ _, ?_⟩
    intro h
    obtain ⟨w,hw,live,key,sign⟩ := (hit_iff _ _ _).mp h
    refine (withdrawal_iff _ _ _ _).mpr ⟨w,hw,?_,live,key,sign⟩
    intro he
    exact hne (he ▸ key)
  simp [view, eq]

theorem surviving_alternative (d : Ledger) (e : Entry) (paths : List Rule) (r : Rule)
    (hr : r ∈ paths) (ok : allows (view d) r = true)
    (independent : ∀ p, p ∈ r.required ∨ p ∈ r.blockers → e.key ≠ .fact p) :
    gate (view (withdraw d e)) paths = true := by
  obtain ⟨nonempty,req,blk⟩ := (allows_iff _ _).mp ok
  refine (gate_iff _ _).mpr ⟨r,hr,(allows_iff _ _).mpr ⟨nonempty,?_,?_⟩⟩
  · intro p hp
    rw [unrelated_unchanged d e _ (independent p (.inl hp)), req p hp]
  · intro p hp
    rw [unrelated_unchanged d e _ (independent p (.inr hp)), blk p hp]

/-- Reactivation restores the entire inventory and activity function, hence
all signs, alternatives and decisions for the same inputs. -/
theorem restore_exact (d : Ledger) (e : Entry) (live : d.active e = true) :
    setActive (withdraw d e) e true = d := by
  have h : (setActive (withdraw d e) e true).active = d.active := by
    funext w
    by_cases hw : w = e
    · subst w
      simp [setActive, live]
    · simp [setActive, withdraw, hw]
  exact congrArg (fun a => Ledger.mk d.entries a) h

theorem replay (d : Ledger) (e : Entry) (live : d.active e = true) (paths : List Rule) :
    gate (view (setActive (withdraw d e) e true)) paths = gate (view d) paths := by
  rw [restore_exact d e live]

/-- One JSON array of rows [premise+, premise-, blocker+, blocker-, pass]. -/
def emit : IO Unit := do
  let bits := [false, true]
  let mut rows : Array (List Bool) := #[]
  for p in bits do
    for n in bits do
      for bp in bits do
        for bn in bits do
          let v : View := fun k =>
            if k = .fact "premise" then ⟨p,n⟩ else ⟨bp,bn⟩
          rows := rows.push [p,n,bp,bn,gate v [⟨["premise"], ["blocker"]⟩]]
  IO.println (toString rows.toList)

end CausalPolicy

def main : IO Unit := CausalPolicy.emit
