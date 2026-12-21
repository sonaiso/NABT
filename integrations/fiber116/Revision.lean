import Std

/-!
# Conditional PASS and reversible revision

Each level consumes one independent Boolean evidence flag in a fixed order.
A skipped level still consumes its flag. A leaf ignores all remaining flags.
The result is a supplied decision predicate's PASS bit. Translating an owner's
receipt to this predicate and justifying changes in evidence are separate tasks.
-/

namespace Nabt.Revision

def Flags : Nat → Type
  | 0 => Unit
  | n + 1 => Bool × Flags n

inductive Tree : Nat → Type where
  | leaf (result : Bool) : Tree n
  | skip (next : Tree n) : Tree (n + 1)
  | test (low high : Tree n) : Tree (n + 1)
  deriving DecidableEq

variable {n : Nat}

def pass : {m : Nat} → Tree m → Flags m → Bool
  | _, .leaf b, _ => b
  | _, .skip t, (_, xs) => pass t xs
  | _, .test l h, (b, xs) => if b then pass h xs else pass l xs

/-- Dropping the test preserves the coordinate order of its children. -/
def reduce (l h : Tree n) : Tree (n + 1) :=
  if l = h then .skip l else .test l h

theorem pass_reduce (l h : Tree n) (b : Bool) (xs : Flags n) :
    pass (reduce l h) (b, xs) = if b then pass h xs else pass l xs := by
  unfold reduce
  split
  · subst h
    simp [pass]
  · rfl

def child : Tree (n + 1) → Bool → Tree n
  | .leaf b, _ => .leaf b
  | .skip t, _ => t
  | .test l h, b => if b then h else l

theorem pass_child (t : Tree (n + 1)) (b : Bool) (xs : Flags n) :
    pass (child t b) xs = pass t (b, xs) := by
  cases t <;> cases b <;> rfl

/-- Pointwise Boolean combination, with a common flag ordering. -/
def combine (op : Bool → Bool → Bool) : {m : Nat} → Tree m → Tree m → Tree m
  | 0, l, r => .leaf (op (pass l ()) (pass r ()))
  | _ + 1, l, r =>
    reduce (combine op (child l false) (child r false))
      (combine op (child l true) (child r true))

theorem pass_combine (op : Bool → Bool → Bool) (l r : Tree n) (xs : Flags n) :
    pass (combine op l r) xs = op (pass l xs) (pass r xs) := by
  induction n with
  | zero => cases xs; rfl
  | succ n ih =>
    obtain ⟨b, xs⟩ := xs
    cases b <;> simp [combine, pass_reduce, ih, pass_child]

def change (a b : Bool) : Nat := if a = b then 0 else 1

def hamming : {m : Nat} → Flags m → Flags m → Nat
  | 0, _, _ => 0
  | _ + 1, (a, xs), (b, ys) => change a b + hamming xs ys

theorem hamming_self (xs : Flags n) : hamming xs xs = 0 := by
  induction n with
  | zero => rfl
  | succ n ih => obtain ⟨a, xs⟩ := xs; simp [hamming, change, ih]

/-- A successful answer carries its exact edit count and the whole new assignment. -/
abbrev Answer (m : Nat) := Option (Nat × Flags m)

def extend (a b : Bool) (r : Answer n) : Answer (n + 1) :=
  r.map fun (cost, ys) => (change a b + cost, (b, ys))

/-- Either answer is admissible on a tie. Here we return the low branch. -/
def choose : Answer n → Answer n → Answer n
  | none, r => r
  | l, none => l
  | some l, some r => if l.1 ≤ r.1 then some l else some r

def nearest (target : Bool) : {m : Nat} → Tree m → Flags m → Answer m
  | _, .leaf b, xs => if b = target then some (0, xs) else none
  | _, .skip t, (a, xs) => extend a a (nearest target t xs)
  | _, .test l h, (a, xs) =>
    choose (extend a false (nearest target l xs)) (extend a true (nearest target h xs))

private theorem choose_eq (l r : Answer n) : choose l r = l ∨ choose l r = r := by
  obtain _ | l := l
  · exact Or.inr rfl
  obtain _ | r := r
  · exact Or.inl rfl
  rw [choose]
  split <;> simp

private theorem extend_some {a b : Bool} {r : Answer n} {d : Nat} {zs : Flags (n + 1)}
    (e : extend a b r = some (d, zs)) :
    ∃ c ys, r = some (c, ys) ∧ d = change a b + c ∧ zs = (b, ys) := by
  obtain _ | ⟨c, ys⟩ := r
  · cases e
  · simp [extend] at e
    cases e
    exact ⟨c, ys, rfl, rfl, rfl⟩

variable {target : Bool} {t : Tree n} {xs ys : Flags n} {cost : Nat}

/-- An answer replays to the requested bit and reports its Hamming distance. -/
theorem nearest_sound (found : nearest target t xs = some (cost, ys)) :
    pass t ys = target ∧ cost = hamming xs ys := by
  induction t generalizing cost with
  | leaf b =>
    simp [nearest] at found
    obtain ⟨rfl, rfl, rfl⟩ := found
    exact ⟨rfl, (hamming_self _).symm⟩
  | skip t ih =>
    obtain ⟨a, xs⟩ := xs
    rw [nearest] at found
    obtain ⟨c, zs, e, rfl, rfl⟩ := extend_some found
    obtain ⟨ok, rfl⟩ := ih e
    exact ⟨ok, rfl⟩
  | test l h il ih =>
    obtain ⟨a, xs⟩ := xs
    rw [nearest] at found
    rcases choose_eq (extend a false (nearest target l xs))
        (extend a true (nearest target h xs)) with eq | eq
    · rw [eq] at found
      obtain ⟨c, zs, e, rfl, rfl⟩ := extend_some found
      obtain ⟨ok, rfl⟩ := il e
      exact ⟨ok, rfl⟩
    · rw [eq] at found
      obtain ⟨c, zs, e, rfl, rfl⟩ := extend_some found
      obtain ⟨ok, rfl⟩ := ih e
      exact ⟨ok, rfl⟩

def Within (k : Nat) : Answer n → Prop
  | none => False
  | some (c, _) => c ≤ k

private theorem within_choose (k : Nat) (l r : Answer n) :
    Within k (choose l r) ↔ Within k l ∨ Within k r := by
  obtain _ | l := l
  · simp [choose, Within]
  obtain _ | r := r
  · simp [choose, Within]
  rw [choose]
  split
  · rename_i le
    exact ⟨Or.inl, fun h => h.elim id (Nat.le_trans le)⟩
  · rename_i gt
    exact ⟨Or.inr, fun h => h.elim (Nat.le_trans (Nat.le_of_not_ge gt)) id⟩

private theorem within_extend {k : Nat} {r : Answer n} {a b d : Bool}
    (step : change a b ≤ change a d) (tail : Within k r) :
    Within (change a d + k) (extend a b r) := by
  cases r with
  | none => cases tail
  | some v => exact Nat.add_le_add step tail

/-- Every successful competitor bounds the cost of a returned witness. -/
theorem nearest_bound (xs : Flags n) (ok : pass t ys = target) :
    Within (hamming xs ys) (nearest target t xs) := by
  induction t with
  | leaf b =>
    change b = target at ok
    simp [nearest, ok, Within]
  | skip t ih =>
    obtain ⟨a, xs⟩ := xs
    obtain ⟨b, ys⟩ := ys
    rw [nearest, hamming]
    exact within_extend (by simp [change]) (ih xs ok)
  | test l h il ih =>
    obtain ⟨a, xs⟩ := xs
    obtain ⟨b, ys⟩ := ys
    rw [nearest, hamming, within_choose]
    cases b
    · exact .inl (within_extend (Nat.le_refl _) (il xs ok))
    · exact .inr (within_extend (Nat.le_refl _) (ih xs ok))

theorem nearest_minimal (found : nearest target t xs = some (cost, ys))
    (zs : Flags n) (ok : pass t zs = target) : cost ≤ hamming xs zs := by
  have bound := nearest_bound xs ok
  rw [found] at bound
  exact bound

/-- Failure is equivalent to unreachability in this Boolean domain. -/
theorem nearest_none_iff : nearest target t xs = none ↔ ∀ zs, pass t zs ≠ target := by
  constructor
  · intro missing zs ok
    have bound := nearest_bound xs ok
    rw [missing] at bound
    exact bound
  · intro impossible
    cases found : nearest target t xs with
    | none => rfl
    | some v => exact (impossible v.2 (nearest_sound found).1).elim

/-- A mask marks exactly the coordinates where two assignments differ. -/
def toggle : {m : Nat} → Flags m → Flags m → Flags m
  | 0, _, _ => ()
  | _ + 1, (a, xs), (b, ys) => (a ^^ b, toggle xs ys)

theorem toggle_twice (xs mask : Flags n) : toggle (toggle xs mask) mask = xs := by
  induction n with
  | zero => cases xs; rfl
  | succ n ih =>
    obtain ⟨a, xs⟩ := xs
    obtain ⟨b, mask⟩ := mask
    rw [toggle, toggle, ih]
    cases a <;> cases b <;> rfl

theorem toggle_diff (xs ys : Flags n) : toggle xs (toggle xs ys) = ys := by
  induction n with
  | zero => cases ys; rfl
  | succ n ih =>
    obtain ⟨a, xs⟩ := xs
    obtain ⟨b, ys⟩ := ys
    rw [toggle, toggle, ih]
    cases a <;> cases b <;> rfl

/-- A fixed owner outcome is projected to one bit. The correspondence for
all assignments must be supplied independently, including for negative cases. -/
def Projects {α : Type} (owner : Flags n → α) (goal : α) (tree : Tree n) : Prop :=
  ∀ zs, pass tree zs = true ↔ owner zs = goal

variable {α : Type} {owner : Flags n → α} {goal : α}

/-- Exhaustive reference construction for a fixed, total evaluator. This
construction can take exponential time. An optimized compiler needs its own
proof of the same projection property. -/
def tabulate [DecidableEq α] (goal : α) : {m : Nat} → (Flags m → α) → Tree m
  | 0, f => .leaf (decide (f () = goal))
  | _ + 1, f =>
    reduce (tabulate goal (fun zs => f (false, zs)))
      (tabulate goal (fun zs => f (true, zs)))

theorem tabulate_projects [DecidableEq α] (owner : Flags n → α) (goal : α) :
    Projects owner goal (tabulate goal owner) := by
  unfold Projects
  induction n with
  | zero =>
    intro zs
    cases zs
    simp [tabulate, pass]
  | succ n ih =>
    intro zs
    obtain ⟨b, zs⟩ := zs
    cases b <;> simp [tabulate, pass_reduce, ih]

/-- For the same evaluator and ordering, the mask replays a minimum-cost
targeted change and undo restores the entire input and original outcome. -/
theorem revision_replay (bridge : Projects owner goal t)
    (found : nearest true t xs = some (cost, ys)) :
    let mask := toggle xs ys
    let revised := toggle xs mask
    let undone := toggle revised mask
    revised = ys ∧ owner revised = goal ∧ cost = hamming xs revised ∧
      (∀ zs, owner zs = goal → cost ≤ hamming xs zs) ∧
      undone = xs ∧ owner undone = owner xs := by
  dsimp only
  have valid := nearest_sound found
  rw [toggle_twice, toggle_diff]
  exact ⟨rfl, (bridge ys).mp valid.1, valid.2,
    fun zs ok => nearest_minimal found zs ((bridge zs).mpr ok), rfl, rfl⟩

theorem revision_unreachable (bridge : Projects owner goal t) :
    nearest true t xs = none ↔ ∀ zs, owner zs ≠ goal := by
  rw [nearest_none_iff]
  exact ⟨fun h zs ok => h zs ((bridge zs).mpr ok),
    fun h zs ok => h zs ((bridge zs).mp ok)⟩

/-- Either flag suffices. From two false flags the low branch wins a tie. -/
private def eitherFlag : Tree 2 :=
  .test (.test (.leaf false) (.leaf true)) (.leaf true)

example : nearest true eitherFlag (false, false, ()) = some (1, (false, true, ())) := by
  rfl

example : nearest false eitherFlag (true, true, ()) = some (2, (false, false, ())) := by
  rfl

example : nearest true (.leaf false : Tree 2) (false, true, ()) = none := by
  rfl

#print axioms pass_reduce
#print axioms pass_combine
#print axioms nearest_sound
#print axioms nearest_minimal
#print axioms nearest_none_iff
#print axioms tabulate_projects
#print axioms revision_replay
#print axioms revision_unreachable

end Nabt.Revision
