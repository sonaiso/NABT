import Nabt.BoundedLaw
import Nabt.ProsodicUnits

/-!
The six shapes are exact for the explicit interpretation of the installed
word machine below. No assertion here gives a lexical or grammatical role
to a shape, or says that every Arabic spelling reaches the machine.
-/
namespace Nabt.ProgressiveArabic

open Nabt.ProsodicUnits

set_option autoImplicit false
set_option maxRecDepth 50000
set_option maxHeartbeats 5000000

/-- Actual groups in the pinned conflict law, indexed by canonical carrier. -/
def groupOf (c : Carrier) : Nat := Law.group (Law.toSlgeCarrier.getD c.val 29)

theorem group_range :
    (∀ c : Carrier, groupOf c < 15) ∧
    (∀ g : Fin 15, ∃ c : Carrier, groupOf c = g.val) := by decide +kernel

/-- A116 contains 29 still cells. Initial alif with a short mark is blocked
by this law, leaving 84 initially licensed single cells out of 87 moving. -/
theorem carrier_counts :
    canonicalCarriers.length = 29 ∧ cells.length = 29 * 4 ∧
    movingCells.length = 87 ∧ stillCells.length = 29 ∧
    (Law.alphabet.filter (fun a => decide (Law.step 0 a ≠ 96))).length = 84 := by
  exact ⟨canonical_carriers_size, carrier_mark_counts.1, carrier_mark_counts.2.1,
    carrier_mark_counts.2.2, by decide +kernel⟩

def families : List Shape :=
  [[.c, .v], [.c, .v, .v], [.c, .v, .c], [.c, .v, .v, .c],
   [.c, .v, .c, .c], [.c, .v, .v, .c, .c]]

/-- Local family tag for export. The injective shape key remains shapeEncode. -/
def shapeCode : Shape → Nat
  | [.c, .v] => 1
  | [.c, .v, .v] => 2
  | [.c, .v, .c] => 3
  | [.c, .v, .v, .c] => 4
  | [.c, .v, .c, .c] => 5
  | [.c, .v, .v, .c, .c] => 6
  | _ => 0

def permitted (wasl : Bool) : List Shape := if wasl then families.take 4 else families

/-- Meaning of one cell at its real entry state. A zero-cost still cell
lengthens the current vowel. The same carrier can elsewhere close a coda. -/
def atomSlots (q : Nat) (a : Atom) : Shape :=
  if a.val % 4 < 3 then [.c, .v] else if Law.cost q a = 0 then [.v] else [.c]

def slots : Nat → List Atom → Shape
  | _, [] => []
  | q, a :: xs => atomSlots q a ++ slots (Law.step q a) xs

/-- The live state carries the as-yet uncommitted suffix. Frontier states
for an external boundary are deliberately absent from the word alphabet. -/
private def pending (q : Nat) : Shape :=
  if 1 ≤ q ∧ q ≤ 3 then [.c, .v]
  else if q = 4 then [.c, .v, .v]
  else if 67 ≤ q ∧ q < 96 then [.c, .v, .c]
  else if 6 ≤ q ∧ q < 35 then [.c, .v, .v, .c]
  else if q = 35 then [.c, .v, .c, .c]
  else if q = 36 then [.c, .v, .v, .c, .c]
  else []

private def emit (q : Nat) (a : Atom) : List Shape :=
  if q ≠ 0 ∧ a.val % 4 < 3 then [pending q] else []

/-- Consume a licensed word from state zero. Invalid paths have no theorem
authorizing clients to interpret their partial traces. -/
def segments : Nat → List Atom → List Shape
  | q, [] => if q = 0 then [] else [pending q]
  | q, a :: xs => emit q a ++ segments (Law.step q a) xs

private abbrev Live (q : Nat) : Prop :=
  q < 96 ∧ (q ≤ 4 ∨ (6 ≤ q ∧ q ≤ 36) ∨ 67 ≤ q)

-- The upstream Slot derives BEq separately from DecidableEq. Use the
-- propositional equality decision for membership, with no BEq assumption.
private def memDec (s : Shape) : (xs : List Shape) → Decidable (s ∈ xs)
  | [] => isFalse (by simp)
  | x :: xs =>
    letI : Decidable (s ∈ xs) := memDec s xs
    decidable_of_iff (s = x ∨ s ∈ xs) List.mem_cons.symm

private instance (s : Shape) (xs : List Shape) : Decidable (s ∈ xs) := memDec s xs

private instance (q : Nat) : Decidable (Live q) := by
  unfold Live
  infer_instance

/-- This finite check covers every successor from the invariant, including
every still cell. Induction below removes all restrictions on word length. -/
private theorem edge : ∀ q : Fin 96, ∀ a : Atom,
    Live q.val → Law.step q.val a ≠ 96 →
    Live (Law.step q.val a) ∧
    (emit q.val a).flatten ++ pending (Law.step q.val a) =
      pending q.val ++ atomSlots q.val a ∧
    consonants (atomSlots q.val a) = Law.cost q.val a ∧
    (emit q.val a).all (fun s => decide (s ∈ families.take 4)) = true := by
  decide +kernel

private theorem finish (wasl : Bool) : ∀ q : Fin 96,
    Live q.val → (Law.machine wasl).final q.val = true →
    q.val ≠ 0 ∧ pending q.val ∈ permitted wasl := by
  cases wasl <;> decide +kernel

private theorem internal_allowed (wasl : Bool) :
    ∀ s ∈ families.take 4, s ∈ permitted wasl := by
  have valid : (families.take 4).all (fun s => decide (s ∈ permitted wasl)) = true := by
    cases wasl <;> decide +kernel
  exact fun s hs => of_decide_eq_true (List.all_eq_true.mp valid s hs)

private theorem cover_aux (wasl : Bool) (xs : List Atom) (q : Nat)
    (live : Live q) (ok : (Law.machine wasl).Licensed q xs) :
    (segments q xs).flatten = pending q ++ slots q xs ∧
    (∀ s ∈ segments q xs, s ∈ permitted wasl) ∧
    consonants (slots q xs) = (Law.machine wasl).weight q xs := by
  induction xs generalizing q with
  | nil =>
    have last : q ≠ 0 ∧ pending q ∈ permitted wasl := finish wasl ⟨q, live.1⟩ live ok
    simp [segments, slots, last.1, last.2, consonants, Machine.weight]
  | cons a xs ih =>
    have tail : (Law.machine wasl).Licensed (Law.step q a) xs := ok
    have alive : Law.step q a ≠ 96 := by
      intro dead
      have h := Law.licensed_alive wasl (Law.step q a) xs tail
      rw [dead, Law.run_dead] at h
      exact h rfl
    obtain ⟨nextLive, joined, cost, inside⟩ := edge ⟨q, live.1⟩ a live alive
    obtain ⟨flat, valid, weight⟩ := ih (Law.step q a) nextLive tail
    refine ⟨?_, ?_, ?_⟩
    · rw [segments, slots, List.flatten_append, flat, ← List.append_assoc, joined,
        List.append_assoc]
    · intro s hs
      rw [segments, List.mem_append] at hs
      exact hs.elim (fun he => internal_allowed wasl s
        (of_decide_eq_true (List.all_eq_true.mp inside s he))) (valid s)
    · change consonants (slots q (a :: xs)) =
        Law.cost q a + (Law.machine wasl).weight (Law.step q a) xs
      rw [slots, consonants_append, cost, weight]

theorem licensed_cover (wasl : Bool) (xs : List Atom)
    (ok : (Law.machine wasl).Licensed 0 xs) :
    (segments 0 xs).flatten = slots 0 xs ∧
    (∀ s ∈ segments 0 xs, s ∈ permitted wasl) ∧
    consonants (slots 0 xs) = (Law.machine wasl).weight 0 xs :=
  cover_aux wasl xs 0 (by decide) ok

theorem licensed_decomposition (wasl : Bool) (xs : List Atom)
    (ok : (Law.machine wasl).Licensed 0 xs) :
    segments 0 xs ∈ decompositions (slots 0 xs) := by
  obtain ⟨flat, valid, _⟩ := licensed_cover wasl xs ok
  have nonempty : ∀ s ∈ permitted wasl, s ≠ [] := by cases wasl <;> decide +kernel
  exact decomposition_complete _ _ flat (fun s hs => nonempty s (valid s hs))

def witnesses : List (List Atom) :=
  [[84], [84, 3], [84, 11], [84, 3, 11], [84, 11, 11], [84, 3, 11, 11]]

/-- Six distinct families are necessary at pause. The last two are terminal
only. These are law witnesses, without a dictionary or sound recording. -/
theorem six_attained :
    families.Nodup ∧ families.map shapeCode = [1, 2, 3, 4, 5, 6] ∧
    witnesses.map (segments 0) = families.map (fun s => [s]) ∧
    witnesses.map (fun xs => (Law.machine false).final ((Law.machine false).run 0 xs)) =
      [true, true, true, true, true, true] ∧
    witnesses.map (fun xs => (Law.machine true).final ((Law.machine true).run 0 xs)) =
      [true, true, true, true, false, false] := by decide +kernel

/-- Equal shape keys can hide a blocked contact. Recheck the actual payload. -/
theorem shape_cannot_license :
    slots 0 [4, 7, 8] = slots 0 [4, 7, 92] ∧
    (Law.machine false).Licensed 0 [4, 7, 8] ∧
    ¬ (Law.machine false).Licensed 0 [4, 7, 92] := by decide +kernel

/-- The caller's independently reviewed obligations must include the
domain, source, counterexamples and completeness standard for each stage. -/
def Gate (cleared : Nat → Prop) : Nat → Prop
  | 0 => cleared 0
  | n + 1 => Gate cleared n ∧ cleared (n + 1)

theorem gate_iff (cleared : Nat → Prop) (n : Nat) :
    Gate cleared n ↔ ∀ k ≤ n, cleared k := by
  induction n with
  | zero =>
    constructor
    · intro h k hk
      have eq : k = 0 := by omega
      subst k
      exact h
    · intro h
      exact h 0 (by decide)
  | succ n ih =>
    rw [Gate, ih]
    constructor
    · rintro ⟨before, here⟩ k hk
      by_cases eq : k = n + 1
      · rw [eq]; exact here
      · exact before k (by omega)
    · intro h
      exact ⟨fun k hk => h k (by omega), h (n + 1) (by omega)⟩

theorem gap_blocks (cleared : Nat → Prop) (k n : Nat) (hk : k ≤ n)
    (missing : ¬ cleared k) : ¬ Gate cleared n :=
  fun h => missing ((gate_iff cleared n).mp h k hk)

/-- The two projections of the cited noun n39448. This decides only the
machine paths. The source and its spans are checked independently. -/
theorem najsh_contact :
    Law.step 76 49 = 96 ∧
    (Law.machine true).run 0 [96, 19, 49, 99] = 96 ∧
    ¬ (Law.machine true).Licensed 0 [96, 19, 49, 99] ∧
    (Law.machine false).Licensed 0 [96, 19, 51] := by decide +kernel

def prefixOK (cleared : Nat → Bool) : Nat → Bool
  | 0 => cleared 0
  | n + 1 => prefixOK cleared n && cleared (n + 1)

theorem prefix_spec (cleared : Nat → Bool) (n : Nat) :
    prefixOK cleared n = true ↔ ∀ k ≤ n, cleared k = true := by
  rw [← gate_iff (fun k => cleared k = true) n]
  induction n with
  | zero => rfl
  | succ n ih => simp only [prefixOK, Gate, Bool.and_eq_true, ih]

/-- A proposed contact break puts two *separate* accepted runs side by
side. It preserves slots and weight. It does not grant the concatenated
word a license. The counterexample above is a reason for the distinction. -/
theorem replayed_contact (left right : List Atom)
    (hl : (Law.machine true).Licensed 0 left)
    (hr : (Law.machine true).Licensed 0 right) :
    (segments 0 left ++ segments 0 right).flatten = slots 0 left ++ slots 0 right ∧
    (∀ s ∈ segments 0 left ++ segments 0 right, s ∈ permitted true) ∧
    consonants (slots 0 left ++ slots 0 right) =
      (Law.machine true).weight 0 left + (Law.machine true).weight 0 right := by
  obtain ⟨lf, lv, lw⟩ := licensed_cover true left hl
  obtain ⟨rf, rv, rwgt⟩ := licensed_cover true right hr
  refine ⟨?_, ?_, ?_⟩
  · rw [List.flatten_append, lf, rf]
  · intro s hs
    exact (List.mem_append.mp hs).elim (lv s) (rv s)
  · rw [consonants_append, lw, rwgt]

/-- The missing bridge is explicit: independent surface readings must
have a faithful, accepted projection. The induction on licensed words
then transfers to the externally specified sound sequences. -/
theorem cover_of_total_alignment {Source : Type} (wasl : Bool)
    (domain : Source → Prop) (sounds : Source → Shape)
    (align : Source → List Atom → Prop)
    (total : ∀ x, domain x → ∃ xs, align x xs ∧ (Law.machine wasl).Licensed 0 xs ∧
      slots 0 xs = sounds x) :
    ∀ x, domain x → ∃ xs, align x xs ∧ segments 0 xs ∈ decompositions (sounds x) ∧
      (∀ s ∈ segments 0 xs, s ∈ permitted wasl) ∧
      consonants (sounds x) = (Law.machine wasl).weight 0 xs := by
  intro x hx
  obtain ⟨xs, aligned, ok, faithful⟩ := total x hx
  obtain ⟨_, valid, weight⟩ := licensed_cover wasl xs ok
  refine ⟨xs, aligned, ?_, valid, ?_⟩
  · rw [← faithful]
    exact licensed_decomposition wasl xs ok
  · rw [← faithful]
    exact weight

end Nabt.ProgressiveArabic
