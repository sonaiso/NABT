import Std

/-!
Progressive licensing. An atom may encode an exact occurrence, its reading,
its scope and its situation. A rule has finitely many positive predecessors.
Guards are evaluated against an independently retained external snapshot.
Missing evidence of clearance is represented by an unsatisfied demand.
This semantics has no test for the absence of a *derived* predecessor.

The closure is relative to supplied rules, guards and original seeds.
A passage from all real uses of a language to those inputs requires a
separate coverage theorem. No claim about the accuracy of a predictor
is needed in the fixed point argument.
-/
namespace Nabt.Fiber.Closure
set_option autoImplicit false

structure Rule (A W : Type) where
  out : A
  needs : List A
  demand : List W
  forbid : List W
  deriving Repr

variable {A W : Type}

abbrev Policy (A W : Type) := Rule A W → Prop
abbrev Snapshot (W : Type) := W → Bool
abbrev Facts (A : Type) := A → Prop

def Sub (X Y : Facts A) := ∀ a, X a → Y a

def On (e : Snapshot W) (r : Rule A W) : Prop :=
  (∀ w ∈ r.demand, e w = true) ∧ (∀ w ∈ r.forbid, e w = false)

def Ready (X : Facts A) (r : Rule A W) : Prop :=
  ∀ a ∈ r.needs, X a

def Closed (R : Policy A W) (e : Snapshot W) (X : Facts A) : Prop :=
  ∀ r, R r → On e r → Ready X r → X r.out

def Next (R : Policy A W) (e : Snapshot W) (X : Facts A) : Facts A :=
  fun a => X a ∨ ∃ r, R r ∧ On e r ∧ Ready X r ∧ r.out = a

inductive Derive (R : Policy A W) (e : Snapshot W) (X : Facts A) : A → Prop
  | seed {a : A} : X a → Derive R e X a
  | fire (r : Rule A W) : R r → On e r →
      (∀ a ∈ r.needs, Derive R e X a) → Derive R e X r.out

variable {R T : Policy A W} {e f : Snapshot W} {X Y : Facts A} {a : A}

theorem next_mono (h : Sub X Y) : Sub (Next R e X) (Next R e Y) := by
  rintro b (hb|⟨r,hr,ho,hn,eq⟩)
  · exact Or.inl (h b hb)
  · exact Or.inr ⟨r,hr,ho,fun p hp => h p (hn p hp),eq⟩

theorem fixed_iff : (∀ b, Next R e X b ↔ X b) ↔ Closed R e X := by
  constructor
  · intro h r hr ho hn
    exact (h _).mp (.inr ⟨r,hr,ho,hn,rfl⟩)
  · intro closed b
    refine ⟨?_, Or.inl⟩
    rintro (hb|⟨r,hr,ho,hn,rfl⟩)
    · exact hb
    · exact closed r hr ho hn

theorem extensive : Sub X (Derive R e X) := fun _ => Derive.seed

theorem saturated : Closed R e (Derive R e X) :=
  fun r hr ho hn => Derive.fire r hr ho hn

theorem fixed (b : A) : Next R e (Derive R e X) b ↔ Derive R e X b :=
  fixed_iff.mpr saturated b

theorem least (seed : Sub X Y) (closed : Closed R e Y) :
    Sub (Derive R e X) Y := by
  intro b proof
  induction proof with
  | seed hx => exact seed _ hx
  | fire r hr ho _ ih => exact closed r hr ho ih

theorem minimal_complete :
    Derive R e X a ↔ ∀ Z : Facts A, Sub X Z → Closed R e Z → Z a :=
  ⟨fun h _ s c => least s c _ h, fun h => h _ extensive saturated⟩

theorem monotone (h : Sub X Y) : Sub (Derive R e X) (Derive R e Y) :=
  least (fun b hb => Derive.seed (h b hb)) saturated

theorem idempotent : Derive R e (Derive R e X) a ↔ Derive R e X a :=
  ⟨least (fun _ h => h) saturated _, Derive.seed⟩

theorem transport (base : Sub X Y) (keep : ∀ r, R r → On e r → T r ∧ On f r) :
    Sub (Derive R e X) (Derive T f Y) := by
  apply least (fun b hb => Derive.seed (base b hb))
  intro r hr ho hn
  obtain ⟨ht,hf⟩ := keep r hr ho
  exact Derive.fire r ht hf hn

/-- The order, multiplicity and advisory scores of rules do not occur in
    the result. A schedule still has to demonstrate both its derivations
    and closure before claiming completeness. -/
theorem certified_schedule (base : Sub X Y) (sound : Sub Y (Derive R e X))
    (done : Closed R e Y) (b : A) : Y b ↔ Derive R e X b :=
  ⟨sound b,least base done b⟩

theorem merge_closed_summaries (b : A) :
    Derive R e (fun x => Derive R e X x ∨ Derive R e Y x) b ↔
    Derive R e (fun x => X x ∨ Y x) b := by
  constructor
  · apply least _ saturated b
    rintro x (h|h)
    · exact monotone (Y := fun a => X a ∨ Y a) (fun _ => Or.inl) x h
    · exact monotone (Y := fun a => X a ∨ Y a) (fun _ => Or.inr) x h
  · apply monotone _ b
    exact fun _ h => h.imp Derive.seed Derive.seed

/-- Old answers may serve as seeds after a snapshot change exactly when
    every one of them still has a fresh derivation from the original seeds. -/
theorem cache_criterion :
    (∀ x, Derive R f (Derive R e X) x ↔ Derive R f X x) ↔
    Sub (Derive R e X) (Derive R f X) := by
  constructor
  · exact fun h x hx => (h x).mp (Derive.seed hx)
  · exact fun h x => ⟨least h saturated x,monotone extensive x⟩

/-- Changes to irrelevant witnesses are harmless. This also proves
    restoration after any number of cuts, provided every witness mentioned
    in a rule again has the same value as in the original snapshot. -/
theorem replay (agree : ∀ r, R r → ∀ w, w ∈ r.demand ∨ w ∈ r.forbid → e w = f w) :
    Derive R e X a ↔ Derive R f X a := by
  constructor
  · apply transport (fun _ h => h) _ a
    intro r hr ho
    refine ⟨hr,?_,?_⟩
    · exact fun w hw => (agree r hr w (Or.inl hw)).symm.trans (ho.1 w hw)
    · exact fun w hw => (agree r hr w (Or.inr hw)).symm.trans (ho.2 w hw)
  · apply transport (fun _ h => h) _ a
    intro r hr ho
    refine ⟨hr,?_,?_⟩
    · exact fun w hw => (agree r hr w (Or.inl hw)).trans (ho.1 w hw)
    · exact fun w hw => (agree r hr w (Or.inr hw)).trans (ho.2 w hw)

/-- A barrier also covers mutually dependent cycles. Every active path to
    the region would have to use an earlier atom in that same region. -/
theorem no_ungrounded (U : Facts A)
    (clear : ∀ b, X b → ¬ U b)
    (barrier : ∀ r, R r → On e r → U r.out → ∃ b ∈ r.needs, U b)
    (hx : Derive R e X a) : ¬ U a := by
  apply least (Y := fun b => ¬ U b) clear _ a hx
  intro r hr ho hn hu
  obtain ⟨b,hb,bu⟩ := barrier r hr ho hu
  exact hn b hb bu

theorem withdrawal_cut (U : Facts A) (w : W)
    (clear : ∀ b, X b → ¬ U b) (lost : e w = false)
    (routes : ∀ r, R r → U r.out → w ∈ r.demand ∨ ∃ b ∈ r.needs, U b)
    (hu : U a) : ¬ Derive R e X a := by
  intro proof
  apply no_ungrounded U clear _ proof hu
  intro r hr ho out
  rcases routes r hr out with h|h
  · have hw := ho.1 w h
    simp [lost] at hw
  · exact h

theorem blocker_cut (U : Facts A) (w : W)
    (clear : ∀ b, X b → ¬ U b) (live : e w = true)
    (routes : ∀ r, R r → U r.out → w ∈ r.forbid ∨ ∃ b ∈ r.needs, U b)
    (hu : U a) : ¬ Derive R e X a := by
  intro proof
  apply no_ungrounded U clear _ proof hu
  intro r hr ho out
  rcases routes r hr out with h|h
  · have hw := ho.2 w h
    simp [live] at hw
  · exact h

/-! Every derivation has a finite level even for infinitely many possible
    rules, atoms or witnesses. There is no uniform bound for that case. -/
def stage (R : Policy A W) (e : Snapshot W) (X : Facts A) : Nat → Facts A
  | 0 => X
  | n+1 => Next R e (stage R e X n)

theorem stage_increasing {m n : Nat} (h : m ≤ n) :
    Sub (stage R e X m) (stage R e X n) := by
  induction h with
  | refl => exact fun _ z => z
  | step _ ih => exact fun b z => Or.inl (ih b z)

theorem finite_level (ps : List A) (h : ∀ b ∈ ps, ∃ n, stage R e X n b) :
    ∃ n, ∀ b ∈ ps, stage R e X n b := by
  induction ps with
  | nil => exact ⟨0,by simp⟩
  | cons b bs ih =>
    obtain ⟨m,hm⟩ := h b (by simp)
    obtain ⟨n,hn⟩ := ih (fun x hx => h x (List.mem_cons_of_mem _ hx))
    refine ⟨max m n,?_⟩
    intro x hx
    rcases List.mem_cons.mp hx with rfl|hz
    · exact stage_increasing (Nat.le_max_left _ _) _ hm
    · exact stage_increasing (Nat.le_max_right _ _) _ (hn x hz)

theorem stage_sound (n : Nat) : Sub (stage R e X n) (Derive R e X) := by
  induction n with
  | zero => exact extensive
  | succ n ih =>
    intro b hb
    exact (fixed b).mp (next_mono ih b hb)

theorem finite_iff : Derive R e X a ↔ ∃ n, stage R e X n a := by
  constructor
  · intro h
    induction h with
    | seed hx => exact ⟨0,hx⟩
    | fire r hr ho _ ih =>
      obtain ⟨n,hn⟩ := finite_level r.needs ih
      exact ⟨n+1,Or.inr ⟨r,hr,ho,hn,rfl⟩⟩
  · rintro ⟨n,hn⟩
    exact stage_sound n _ hn

/-! Finite evaluator. Duplicate rule rows and alternative derivations are
    harmless for membership. Keep original proof identities separately. -/
def members (xs : List A) : Facts A := fun x => x ∈ xs

variable [DecidableEq A]

def enabled (snap : Snapshot W) (xs : List A) (r : Rule A W) : Bool :=
  r.demand.all snap && r.forbid.all (fun w => !(snap w)) &&
  r.needs.all (fun x => decide (x ∈ xs))

def wave (rs : List (Rule A W)) (snap : Snapshot W) (xs : List A) : List A :=
  xs ++ (rs.filter (enabled snap xs)).map Rule.out

def done (rs : List (Rule A W)) (snap : Snapshot W) (xs : List A) : Bool :=
  (wave rs snap xs).all (fun x => decide (x ∈ xs))

def gap (rs : List (Rule A W)) (xs : List A) : Nat :=
  match rs with
  | [] => 0
  | r::tail => (if r.out ∈ xs then 0 else 1) + gap tail xs

def run (rs : List (Rule A W)) (snap : Snapshot W) : Nat → List A → List A
  | 0,xs => xs
  | n+1,xs => if done rs snap xs then xs else run rs snap n (wave rs snap xs)

def close (rs : List (Rule A W)) (snap : Snapshot W) (xs : List A) : List A :=
  run rs snap rs.length xs

variable {rs ts : List (Rule A W)} {xs ys : List A}

theorem enabled_spec (r : Rule A W) :
    enabled e xs r = true ↔ On e r ∧ Ready (members xs) r := by
  simp [enabled,On,Ready,members,List.all_eq_true]

theorem wave_spec (b : A) :
    b ∈ wave rs e xs ↔ Next (members rs) e (members xs) b := by
  simp only [wave,List.mem_append,List.mem_map,List.mem_filter,enabled_spec,Next,members]
  simp only [and_assoc]

theorem wave_extends : Sub (members xs) (members (wave rs e xs)) :=
  fun b hb => (wave_spec b).mpr (Or.inl hb)

theorem done_spec : done rs e xs = true ↔ Closed (members rs) e (members xs) := by
  rw [done,List.all_eq_true,← fixed_iff]
  constructor
  · intro h b
    exact ⟨fun z => show b ∈ xs from of_decide_eq_true (h _ ((wave_spec b).mpr z)),Or.inl⟩
  · intro h b hb
    exact decide_eq_true ((h b).mp ((wave_spec b).mp hb))

theorem gap_le : gap rs xs ≤ rs.length := by
  induction rs with
  | nil => simp [gap]
  | cons r rs ih =>
    simp only [gap,List.length_cons]
    split <;> omega

theorem gap_mono (more : Sub (members xs) (members ys)) :
    gap rs ys ≤ gap rs xs := by
  induction rs with
  | nil => simp [gap]
  | cons r rs ih =>
    have h : r.out ∈ xs → r.out ∈ ys := more _
    simp only [gap]
    split <;> split <;> first | contradiction | omega | exact False.elim (by solve_by_elim)

theorem gap_strict (more : Sub (members xs) (members ys))
    (new : ∃ r ∈ rs, r.out ∈ ys ∧ r.out ∉ xs) :
    gap rs ys < gap rs xs := by
  induction rs with
  | nil => simp at new
  | cons r rs ih =>
    obtain ⟨s,hs,hy,hx⟩ := new
    rcases List.mem_cons.mp hs with rfl|tail
    · have smaller : gap rs ys ≤ gap rs xs := gap_mono more
      simp only [gap,ite_eq_left hy,ite_eq_right hx]
      omega
    · have smaller := ih ⟨s,tail,hy,hx⟩
      have h : r.out ∈ xs → r.out ∈ ys := more _
      simp only [gap]
      split <;> split <;> first | contradiction | omega | exact False.elim (by solve_by_elim)

theorem discover {ts : List A}
    (h : ts.all (fun z => decide (z ∈ xs)) = false) :
    ∃ z ∈ ts, z ∉ xs := by
  induction ts with
  | nil => simp at h
  | cons z zs ih =>
    by_cases hz : z ∈ xs
    · have h' : zs.all (fun b => decide (b ∈ xs)) = false := by simpa [hz] using h
      obtain ⟨w,hw,hn⟩ := ih h'
      exact ⟨w,List.mem_cons_of_mem _ hw,hn⟩
    · exact ⟨z,by simp,hz⟩

theorem progress (h : ¬ done rs e xs = true) :
    gap rs (wave rs e xs) < gap rs xs := by
  have h' : done rs e xs = false := Bool.eq_false_iff.mpr h
  unfold done at h'
  obtain ⟨b,hb,notOld⟩ := discover h'
  rcases (wave_spec b).mp hb with old | ⟨r,hr,_,_,rfl⟩
  · exact False.elim (notOld old)
  · exact gap_strict wave_extends ⟨r,hr,hb,notOld⟩

theorem run_closed (n : Nat) (bound : gap rs xs ≤ n) :
    Closed (members rs) e (members (run rs e n xs)) := by
  induction n generalizing xs with
  | zero =>
    simp only [run]
    intro r hr _ _
    show r.out ∈ xs
    apply Decidable.byContradiction
    intro missing
    have h : gap rs (r.out :: xs) < gap rs xs :=
      gap_strict (fun _ z => List.mem_cons_of_mem _ z) ⟨r,hr,by simp,missing⟩
    omega
  | succ n ih =>
    rw [run]
    split
    · exact done_spec.mp (by assumption)
    · exact ih (by have p := progress (e := e) (rs := rs) (xs := xs) (by assumption); omega)

theorem run_extends (n : Nat) : Sub (members xs) (members (run rs e n xs)) := by
  induction n generalizing xs with
  | zero => exact fun _ z => z
  | succ n ih =>
    rw [run]
    split
    · exact fun _ z => z
    · exact fun b hb => ih (xs := wave rs e xs) b (wave_extends b hb)

theorem run_sound (n : Nat) :
    Sub (members (run rs e n xs)) (Derive (members rs) e (members xs)) := by
  induction n generalizing xs with
  | zero => exact extensive
  | succ n ih =>
    rw [run]
    split
    · exact extensive
    · intro b hb
      have fired : Sub (members (wave rs e xs)) (Derive (members rs) e (members xs)) := by
        intro p hp
        exact (fixed p).mp (next_mono extensive p ((wave_spec p).mp hp))
      exact least fired saturated b (ih (xs := wave rs e xs) b hb)

theorem close_spec (b : A) :
    b ∈ close rs e xs ↔ Derive (members rs) e (members xs) b :=
  certified_schedule (run_extends _) (run_sound _) (run_closed _ gap_le) b

theorem order_independent (same : ∀ r, r ∈ rs ↔ r ∈ ts) (b : A) :
    b ∈ close rs e xs ↔ b ∈ close ts e xs := by
  rw [close_spec,close_spec]
  exact ⟨transport (fun _ h => h) (fun r hr ho => ⟨(same r).mp hr,ho⟩) b,
         transport (fun _ h => h) (fun r hr ho => ⟨(same r).mpr hr,ho⟩) b⟩

namespace Example

def lab : List (Rule Nat Nat) :=
  [⟨2,[1],[12],[30]⟩, ⟨1,[0],[11],[]⟩, ⟨3,[4],[],[]⟩, ⟨4,[3],[],[]⟩]

def openLedger (w : Nat) := decide (w = 11 ∨ w = 12)
def retract (w : Nat) := decide (w = 12)
def veto (w : Nat) := openLedger w || decide (w = 30)

example : 2 ∈ close lab openLedger [0] := by decide +kernel
example : 2 ∉ close lab retract [0] := by decide +kernel
example : 1 ∈ close lab veto [0] ∧ 2 ∉ close lab veto [0] := by decide +kernel
example : 3 ∉ close lab openLedger [0] ∧ 4 ∉ close lab openLedger [0] := by decide +kernel
example : 2 ∈ close lab retract (close lab openLedger [0]) := by decide +kernel

end Example
end Nabt.Fiber.Closure
