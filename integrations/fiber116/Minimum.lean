import Std

/-!
A version of the minimal complete state theorem for a licensed reader.
A state can include a reading forest, an evidence ledger, and the current
context. Commands may insert or withdraw facts, change the context, or use
the state as an operand. Failed operations must have observable outcomes
if the application distinguishes them. All commands here are total.

The minimum is relative to the declared commands, observations and domain.
The theorem does not infer how faithfully these model Arabic usage. It
bounds the number of behavior states, not the number of model parameters.
-/
namespace Nabt.Fiber.Minimum
set_option autoImplicit false

structure Machine (S A Q O : Type) where
  step : S → A → S
  read : S → Q → O

variable {S A Q O C : Type}

def run (M : Machine S A Q O) (s : S) (w : List A) : S := w.foldl M.step s

def profile (M : Machine S A Q O) (s : S) (w : List A) : Q → O :=
  M.read (run M s w)

/-- A code need only preserve observations after every allowed future use. -/
def Sufficient (M : Machine S A Q O) (c : S → C) : Prop :=
  ∀ x y, c x = c y → profile M x = profile M y

def Image (c : S → C) := {k : C // ∃ x, c x = k}
def pack (c : S → C) (x : S) : Image c := ⟨c x,x,rfl⟩
abbrev State (M : Machine S A Q O) := Image (profile M)
abbrev reduce (M : Machine S A Q O) := pack (profile M)

theorem pack_eq (c : S → C) (x y : S) : pack c x = pack c y ↔ c x = c y :=
  ⟨fun h => congrArg Subtype.val h, fun h => Subtype.ext h⟩

theorem pack_onto (c : S → C) : Function.Surjective (pack c) := by
  intro v
  obtain ⟨x,h⟩ := v.property
  exact ⟨x,Subtype.ext h⟩

theorem complete_minimum (M : Machine S A Q O) :
    Sufficient M (reduce M) ∧
    ∀ (c : S → C), Sufficient M c → ∀ x y, c x = c y → reduce M x = reduce M y :=
  ⟨fun x y => (pack_eq _ x y).mp,
   fun _ hc x y e => (pack_eq _ x y).mpr (hc x y e)⟩

/-- There is exactly one map from any sufficient reachable code space
onto the minimum commuting with encoding. The map need not be computable. -/
theorem factor_iff (M : Machine S A Q O) (c : S → C) :
    Sufficient M c ↔
    ∃ f : Image c → State M, Function.Surjective f ∧
      (∀ x, f (pack c x) = reduce M x) ∧
      ∀ g : Image c → State M, (∀ x, g (pack c x) = reduce M x) → g = f := by
  constructor
  · intro hc
    let f : Image c → State M := fun v => reduce M (Classical.choose v.property)
    have h : ∀ x, f (pack c x) = reduce M x := by
      intro x
      apply (pack_eq _ _ _).mpr
      exact hc _ _ (Classical.choose_spec (pack c x).property)
    refine ⟨f, ?_, h, ?_⟩
    · intro state
      obtain ⟨x,rfl⟩ := pack_onto (profile M) state
      exact ⟨pack c x,h x⟩
    · intro g hg
      funext v
      obtain ⟨x,rfl⟩ := pack_onto c v
      exact (hg x).trans (h x).symm
  · rintro ⟨f,_,h,_⟩ x y eq
    apply (pack_eq (profile M) x y).mp
    exact ((h x).symm.trans (congrArg f ((pack_eq c x y).mpr eq))).trans (h y)

theorem visible (M : Machine S A Q O) {x y : S}
    (h : profile M x = profile M y) : M.read x = M.read y :=
  congrFun h []

theorem after_one (M : Machine S A Q O) {x y : S}
    (h : profile M x = profile M y) (a : A) :
    profile M (M.step x a) = profile M (M.step y a) := by
  funext w
  exact congrFun h (a :: w)

theorem after_many (M : Machine S A Q O) {x y : S}
    (h : profile M x = profile M y) (w : List A) :
    profile M (run M x w) = profile M (run M y w) := by
  induction w generalizing x y with
  | nil => exact h
  | cons a w ih => exact ih (after_one M h a)

/-- The quotient runs by taking a derivative of the response function. -/
def compressed (M : Machine S A Q O) : Machine (State M) A Q O where
  step v a := ⟨fun w => v.val (a :: w), by
    obtain ⟨x,h⟩ := v.property
    refine ⟨M.step x a, ?_⟩
    funext w
    exact congrFun h (a :: w)⟩
  read v := v.val []

theorem exact_run (M : Machine S A Q O) (x : S) (w : List A) :
    run (compressed M) (reduce M x) w = reduce M (run M x w) := by
  induction w generalizing x with
  | nil => rfl
  | cons a w ih => exact ih (M.step x a)

theorem exact_read (M : Machine S A Q O) (x : S) :
    profile (compressed M) (reduce M x) = profile M x := by
  funext w
  unfold profile
  rw [exact_run]
  rfl

theorem no_further_merge (M : Machine S A Q O) (c : State M → C)
    (hc : Sufficient (compressed M) c) : Function.Injective c := by
  intro u v same
  obtain ⟨x,rfl⟩ := pack_onto (profile M) u
  obtain ⟨y,rfl⟩ := pack_onto (profile M) v
  have h := hc _ _ same
  change profile (compressed M) (reduce M x) = profile (compressed M) (reduce M y) at h
  rw [exact_read,exact_read] at h
  exact (pack_eq _ _ _).mpr h

/-- Supplying commands for use in both argument positions gives a
congruence, even for ordered noncommutative composition. -/
theorem compose (M : Machine S A Q O) (op : S → S → S)
    (left right : S → A)
    (hl : ∀ x y, M.step y (left x) = op x y)
    (hr : ∀ x y, M.step x (right y) = op x y)
    {x x' y y' : S} (hx : profile M x = profile M x') (hy : profile M y = profile M y') :
    profile M (op x y) = profile M (op x' y') := by
  have a := after_one M hx (right y)
  have b := after_one M hy (left x')
  rw [hr,hr] at a
  rw [hl,hl] at b
  exact a.trans b

/-- Any observation-respecting stable relation can only identify pairs
that already have identical profiles. -/
theorem coinduction (M : Machine S A Q O) (R : S → S → Prop)
    (obs : ∀ x y, R x y → M.read x = M.read y)
    (next : ∀ x y, R x y → ∀ a, R (M.step x a) (M.step y a))
    {x y : S} (h : R x y) : profile M x = profile M y := by
  funext w
  induction w generalizing x y with
  | nil => exact obs x y h
  | cons a w ih => exact ih (next x y h a)

/-- Finite-depth agreement is a certificate for all finite future lengths
only once the partition is stable. -/
def Agree (M : Machine S A Q O) : Nat → S → S → Prop
  | 0, x, y => M.read x = M.read y
  | n+1, x, y => M.read x = M.read y ∧ ∀ a, Agree M n (M.step x a) (M.step y a)

theorem stable_iff (M : Machine S A Q O) (n : Nat)
    (stable : ∀ x y, Agree M n x y → Agree M (n+1) x y) (x y : S) :
    Agree M n x y ↔ profile M x = profile M y := by
  constructor
  · exact coinduction M (Agree M n)
      (fun a b e => (stable a b e).1) (fun a b e => (stable a b e).2)
  · clear stable
    intro h
    induction n generalizing x y with
    | zero => exact visible M h
    | succ n ih => exact ⟨visible M h,fun a => ih _ _ (after_one M h a)⟩

theorem separating_test (M : Machine S A Q O) (n : Nat) (x y : S) (h : ¬Agree M n x y) :
    ∃ w : List A, w.length ≤ n ∧ ∃ q, profile M x w q ≠ profile M y w q := by
  classical
  by_cases now : M.read x = M.read y
  · induction n generalizing x y with
    | zero => exact False.elim (h now)
    | succ n ih =>
      have bad : ¬∀ a, Agree M n (M.step x a) (M.step y a) := fun k => h ⟨now,k⟩
      obtain ⟨a,hn⟩ := Classical.not_forall.mp bad
      by_cases eq : M.read (M.step x a) = M.read (M.step y a)
      · obtain ⟨w,hw,q,diff⟩ := ih _ _ hn eq
        exact ⟨a::w,Nat.succ_le_succ hw,q,diff⟩
      · obtain ⟨q,e⟩ := Classical.not_forall.mp (show ¬∀ q, M.read (M.step x a) q =
            M.read (M.step y a) q from fun k => eq (funext k))
        exact ⟨[a],by simp,q,e⟩
  · obtain ⟨q,e⟩ := Classical.not_forall.mp
      (show ¬∀ q, M.read x q = M.read y q from fun k => now (funext k))
    exact ⟨[],Nat.zero_le n,q,e⟩

/-- Delete a hole from a finite ordinal in increasing order. -/
def remove {n : Nat} (hole x : Fin (n+1)) (hx : x ≠ hole) : Fin n :=
  ⟨if x.val < hole.val then x.val else x.val - 1,by
    have ne : x.val ≠ hole.val := fun h => hx (Fin.ext h)
    split <;> omega⟩

theorem remove_injective {n : Nat} (hole x y : Fin (n+1))
    (hx : x ≠ hole) (hy : y ≠ hole) (eq : remove hole x hx = remove hole y hy) : x = y := by
  have nx : x.val ≠ hole.val := fun h => hx (Fin.ext h)
  have ny : y.val ≠ hole.val := fun h => hy (Fin.ext h)
  have v := congrArg Fin.val eq
  simp only [remove] at v
  apply Fin.ext
  split at v <;> split at v <;> omega

theorem injective_bound {n k : Nat} (f : Fin n → Fin k)
    (hf : Function.Injective f) : n ≤ k := by
  induction n generalizing k with
  | zero => exact Nat.zero_le _
  | succ n ih =>
    cases k with
    | zero => exact Fin.elim0 (f 0)
    | succ k =>
      have skip : ∀ i : Fin n, f i.succ ≠ f 0 := fun i h => Fin.succ_ne_zero i (hf h)
      let g : Fin n → Fin k := fun i => remove (f 0) (f i.succ) (skip i)
      apply Nat.succ_le_succ
      apply ih g
      intro i j h
      exact Fin.succ_inj.mp (hf (remove_injective _ _ _ (skip i) (skip j) h))

/-- A finite separating family gives a lower bound even if the full
behavior space is infinite. -/
theorem lower_bound (M : Machine S A Q O) {n k : Nat}
    (rep : Fin n → S)
    (separated : ∀ i j, profile M (rep i) = profile M (rep j) → i = j)
    (c : S → Fin k) (hc : Sufficient M c) : n ≤ k := by
  apply injective_bound (fun i => c (rep i))
  exact fun i j h => separated i j (hc _ _ h)

/-- Covering every state by a behaviorally equivalent representative
makes the lower bound attainable. There is no finiteness hypothesis on
the inputs, commands, observations or continuation length. -/
theorem state_count (M : Machine S A Q O) {n : Nat}
    (rep : Fin n → S)
    (separated : ∀ i j, profile M (rep i) = profile M (rep j) → i = j)
    (covers : ∀ x, ∃ i, profile M x = profile M (rep i))
    (k : Nat) : (∃ c : S → Fin k, Sufficient M c) ↔ n ≤ k := by
  constructor
  · rintro ⟨c,hc⟩
    exact lower_bound M rep separated c hc
  · intro le
    let index : S → Fin n := fun s => Classical.choose (covers s)
    have hi (x : S) : profile M x = profile M (rep (index x)) :=
      Classical.choose_spec (covers x)
    refine ⟨fun x => Fin.castLE le (index x), ?_⟩
    intro x y h
    have e : index x = index y := Fin.ext (congrArg (@Fin.val k) h)
    exact (hi x).trans ((congrArg (fun i => profile M (rep i)) e).trans (hi y).symm)

/-- Expanding the question family cannot merge previously distinguishable
states if every old observation is still exactly recoverable. -/
theorem extension_refines {Q' O' : Type} (M : Machine S A Q O) (N : Machine S A Q' O')
    (unchanged : M.step = N.step)
    (retrieve : (Q' → O') → (Q → O))
    (old : ∀ s, retrieve (N.read s) = M.read s)
    {x y : S} (h : profile N x = profile N y) : profile M x = profile M y := by
  funext w
  change M.read (w.foldl M.step x) = M.read (w.foldl M.step y)
  rw [unchanged,←old,←old]
  exact congrArg retrieve (congrFun h w)

namespace TwoWitnesses

/-- Two interchangeable live proofs of one statement. Commands specify
which proof to update, followed by its new availability. -/
def reader : Machine (Bool × Bool) (Bool × Bool) Unit Bool where
  step s a := if a.1 then (s.1,a.2) else (a.2,s.2)
  read s _ := s.1 || s.2

theorem now_is_insufficient :
    reader.read (true,false) = reader.read (false,true) ∧
      profile reader (true,false) ≠ profile reader (false,true) := by
  refine ⟨rfl,fun h => ?_⟩
  have e : false = true := congrFun (congrFun h [(false,false)]) ()
  cases e

theorem each_bit {x y : Bool × Bool} (h : profile reader x = profile reader y) : x = y := by
  have a := congrFun (congrFun h [(true,false)]) ()
  have b := congrFun (congrFun h [(false,false)]) ()
  apply Prod.ext
  · simpa [profile,reader,run] using a
  · simpa [profile,reader,run] using b

def rep (i : Fin 4) : Bool × Bool := (decide (i.val < 2),decide (i.val % 2 = 0))

theorem four_states (k : Nat) :
    (∃ c : Bool × Bool → Fin k, Sufficient reader c) ↔ 4 ≤ k := by
  apply state_count reader rep
  · have inj : ∀ i j, rep i = rep j → i = j := by decide +kernel
    exact fun i j h => inj i j (each_bit h)
  · rintro ⟨a,b⟩
    have full : ∃ i, (a,b) = rep i := by cases a <;> cases b <;> decide +kernel
    obtain ⟨i,h⟩ := full
    exact ⟨i,congrArg (profile reader) h⟩

end TwoWitnesses

/-- Minimal storage of all future answers is distinct from minimizing
one proof's evidence cost. This second problem also has an exact optimum
when the costs are natural numbers and some evidence suffices. -/
def MinimumCost {E : Type} (ok : E → Prop) (cost : E → Nat) (x : E) : Prop :=
  ok x ∧ ∀ y, ok y → cost x ≤ cost y

def Irredundant {E : Type} (ok : E → Prop) (smaller : E → E → Prop) (x : E) : Prop :=
  ok x ∧ ∀ y, smaller y x → ¬ ok y

theorem cost_attained {E : Type} (ok : E → Prop) (cost : E → Nat)
    (live : ∃ e, ok e) : ∃ e, MinimumCost ok cost e := by
  classical
  have aux (n : Nat) : ∀ x, ok x → cost x = n → ∃ e, MinimumCost ok cost e := by
    induction n using Nat.strongRecOn with
    | ind n ih =>
      intro x hx eq
      by_cases opt : ∀ y, ok y → cost x ≤ cost y
      · exact ⟨x,hx,opt⟩
      obtain ⟨y,hy⟩ := Classical.not_forall.mp opt
      have oy : ok y := Classical.byContradiction fun h => hy (fun p => False.elim (h p))
      have lt : cost y < n := by
        have : ¬ cost x ≤ cost y := fun h => hy (fun _ => h)
        omega
      exact ih _ lt y oy rfl
  obtain ⟨x,hx⟩ := live
  exact aux _ x hx rfl

theorem optimum_irredundant {E : Type} (ok : E → Prop) (cost : E → Nat)
    (smaller : E → E → Prop) (strict : ∀ x y, smaller x y → cost x < cost y)
    {x : E} (h : MinimumCost ok cost x) : Irredundant ok smaller x := by
  refine ⟨h.1,fun y hy oy => ?_⟩
  exact Nat.not_lt_of_ge (h.2 y oy) (strict y x hy)

namespace Evidence

abbrev Record := Bool × Bool × Bool
def ok (s : Record) : Prop := (s.1 || (s.2.1 && s.2.2)) = true
def cost (s : Record) : Nat := s.1.toNat + s.2.1.toNat + s.2.2.toNat
def part (x y : Record) : Prop :=
  (x.1 = true → y.1 = true) ∧ (x.2.1 = true → y.2.1 = true) ∧
  (x.2.2 = true → y.2.2 = true)
def proper (x y : Record) : Prop := part x y ∧ x ≠ y
def long : Record := (false,true,true)
def short : Record := (true,false,false)

theorem monotone : ∀ x y, part x y → ok x → ok y := by
  rintro ⟨a,b,c⟩ ⟨d,e,f⟩
  cases a <;> cases b <;> cases c <;> cases d <;> cases e <;> cases f <;>
    simp [part,ok]

/-- Removing the first witness from a fully supported case may leave a
proof from which no more deletions are possible, despite a shorter proof. -/
theorem deletion_is_not_optimization :
    Irredundant ok proper long ∧ ¬MinimumCost ok cost long ∧
      MinimumCost ok cost short ∧ cost long = 2 ∧ cost short = 1 := by
  refine ⟨⟨rfl,?_⟩,?_,⟨rfl,?_⟩,rfl,rfl⟩
  · rintro ⟨a,b,c⟩
    cases a <;> cases b <;> cases c <;> simp [long,proper,part,ok]
  · exact fun h => absurd (h.2 short rfl) (by decide +kernel)
  · rintro ⟨a,b,c⟩
    cases a <;> cases b <;> cases c <;> simp [short,cost,ok]

end Evidence

/- A depth bound follows even when the underlying domain is infinite,
as soon as a finite sufficient code is available. -/
def Stable (M : Machine S A Q O) (n : Nat) : Prop :=
  ∀ x y, Agree M n x y → Agree M (n+1) x y

theorem agrees (M : Machine S A Q O) {x y : S} (h : profile M x = profile M y) (n : Nat) :
    Agree M n x y := by
  induction n generalizing x y with
  | zero => exact visible M h
  | succ _ ih => exact ⟨visible M h,fun a => ih (after_one M h a)⟩

theorem agree_less (M : Machine S A Q O) {x y : S} {n : Nat}
    (h : Agree M (n+1) x y) : Agree M n x y := by
  induction n generalizing x y with
  | zero => exact h.1
  | succ _ ih => exact ⟨h.1,fun a => ih (h.2 a)⟩

theorem agree_symm (M : Machine S A Q O) {x y : S} {n : Nat}
    (h : Agree M n x y) : Agree M n y x := by
  induction n generalizing x y with
  | zero => exact Eq.symm h
  | succ _ ih => exact ⟨h.1.symm,fun a => ih (h.2 a)⟩

theorem agree_trans (M : Machine S A Q O) {x y z : S} {n : Nat}
    (h : Agree M n x y) (k : Agree M n y z) : Agree M n x z := by
  induction n generalizing x y z with
  | zero => exact Eq.trans h k
  | succ _ ih => exact ⟨h.1.trans k.1,fun a => ih (h.2 a) (k.2 a)⟩

theorem stable_next (M : Machine S A Q O) {n : Nat} (st : Stable M n) : Stable M (n+1) :=
  fun x y h => agrees M ((stable_iff M n st x y).mp (agree_less M h)) (n+2)

def Separated (M : Machine S A Q O) (depth : Nat) {k : Nat} (rep : Fin k → S) : Prop :=
  ∀ i j, Agree M depth (rep i) (rep j) → i = j

theorem add_new (M : Machine S A Q O) {n k : Nat} {rep : Fin k → S}
    (h : Separated M n rep) (x : S) (new : ∀ i, ¬Agree M n x (rep i)) :
    ∃ rep' : Fin (k+1) → S, Separated M n rep' := by
  refine ⟨Fin.cases x rep,?_⟩
  intro i j
  cases i using Fin.cases with
  | zero =>
    cases j using Fin.cases with
    | zero => exact fun _ => rfl
    | succ b => exact fun a => False.elim (new b a)
  | succ a =>
    cases j using Fin.cases with
    | zero => exact fun b => False.elim (new a (agree_symm M b))
    | succ b => exact fun eq => congrArg Fin.succ (h a b eq)

theorem partition_grows (M : Machine S A Q O) {n k : Nat} {rep : Fin k → S}
    (h : Separated M n rep) (bad : ¬Stable M n) :
    ∃ rep' : Fin (k+1) → S, Separated M (n+1) rep' := by
  classical
  unfold Stable at bad
  obtain ⟨x,hx⟩ := Classical.not_forall.mp bad
  obtain ⟨y,hy⟩ := Classical.not_forall.mp hx
  have eq : Agree M n x y := Classical.byContradiction fun p => hy (fun a => False.elim (p a))
  have diff : ¬Agree M (n+1) x y := fun a => hy (fun _ => a)
  have h' : Separated M (n+1) rep := fun i j e => h i j (agree_less M e)
  by_cases test : ∃ i, Agree M (n+1) x (rep i)
  · obtain ⟨i,hi⟩ := test
    apply add_new M h' y
    intro j hj
    have same : i = j := h i j
      (agree_trans M (agree_symm M (agree_less M hi)) (agree_trans M eq (agree_less M hj)))
    subst j
    exact diff (agree_trans M hi (agree_symm M hj))
  · exact add_new M h' x (fun i hi => test ⟨i,hi⟩)

theorem unstable_bound (M : Machine S A Q O) (n : Nat) (bad : ¬Stable M n) :
    ∃ rep : Fin (n+2) → S, Separated M (n+1) rep := by
  induction n with
  | zero =>
    have inhabited : Nonempty S := Classical.byContradiction
      fun h => bad (fun x => False.elim (h ⟨x⟩))
    obtain ⟨x⟩ := inhabited
    have hs : Separated M 0 (fun _ : Fin 1 => x) := fun i j _ => Fin.ext (by omega)
    exact partition_grows M hs bad
  | succ n ih =>
    obtain ⟨rep,h⟩ := ih (fun stable => bad (stable_next M stable))
    exact partition_grows M h bad

/-- After k rounds, any further split would require at least k+2
distinguishable states. A sufficient code with k+1 states forbids this. -/
theorem finite_depth (M : Machine S A Q O) {k : Nat} (c : S → Fin (k+1))
    (hc : Sufficient M c) (x y : S) : Agree M k x y ↔ profile M x = profile M y := by
  apply stable_iff
  apply Classical.byContradiction
  intro bad
  obtain ⟨rep,h⟩ := unstable_bound M k bad
  have le := lower_bound M rep (fun i j e => h i j (agrees M e _)) c hc
  omega

theorem finite_counterexample (M : Machine S A Q O) {k : Nat} (c : S → Fin (k+1))
    (hc : Sufficient M c) (x y : S) (h : profile M x ≠ profile M y) :
    ∃ w : List A, w.length ≤ k ∧ ∃ q, profile M x w q ≠ profile M y w q :=
  separating_test M k x y (fun ok => h ((finite_depth M c hc x y).mp ok))

end Nabt.Fiber.Minimum
