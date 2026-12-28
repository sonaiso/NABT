import Std
import Lean.Data.Json

/- A history of aggregate evaluations. This model concerns completed, sequential
   updates. Evidence validation and durability of storage are external obligations.
   An admissible measurement may report a failed research target. -/
namespace Nabt.Smart106

structure Header where
  key : String
  parent : String
  day : Nat
  deriving DecidableEq

inductive Outcome
  | notMeasured | missed | met
  deriving DecidableEq

structure Entry where
  hdr : Header
  outcome : Outcome
  counts : List Nat
  body : String
  deriving DecidableEq

abbrev History := List Entry

structure Policy where
  roots : List String
  -- An external check on the inputs, not an outcome supplied by a candidate.
  check : Header → Bool

def known (p : Policy) (h : History) : List String :=
  p.roots ++ h.map (fun e => e.hdr.key)

abbrev Allowed (p : Policy) (h : History) (x : Header) : Prop :=
  p.check x = true ∧ x.key ∉ known p h ∧ x.parent ∈ known p h ∧
  h.all (fun e => decide (e.hdr.day ≤ x.day)) = true

def update (p : Policy) (h : History) (e : Entry) : History :=
  if Allowed p h e.hdr then h ++ [e] else h

def Ordered (h : History) : Prop :=
  h.Pairwise fun a b => a.hdr.day ≤ b.hdr.day

def Invariant (p : Policy) (h : History) : Prop :=
  (known p h).Nodup ∧ Ordered h

variable {p : Policy} {h : History} {e : Entry}

theorem admitted (ok : Allowed p h e.hdr) :
    update p h e = h ++ [e] := ite_eq_left ok

theorem refused (bad : ¬Allowed p h e.hdr) :
    update p h e = h := ite_eq_right bad

theorem duplicate (seen : e.hdr.key ∈ known p h) :
    update p h e = h :=
  refused (fun ok => ok.2.1 seen)

theorem unknown_parent (missing : e.hdr.parent ∉ known p h) :
    update p h e = h :=
  refused (fun ok => missing ok.2.2.1)

theorem failed_measurement_recorded {x : Header} (ok : Allowed p h x) (counts : List Nat) :
    update p h ⟨x, .missed, counts, ""⟩ = h ++ [⟨x, .missed, counts, ""⟩] :=
  admitted ok

theorem known_snoc :
    known p (h ++ [e]) = known p h ++ [e.hdr.key] := by
  simp [known]

theorem replay_idempotent (p : Policy) (h : History) (e : Entry) :
    update p (update p h e) e = update p h e := by
  by_cases ok : Allowed p h e.hdr
  · rw [admitted ok]
    apply duplicate
    rw [known_snoc]
    simp
  · rw [refused ok, refused ok]

theorem invariant_step (inv : Invariant p h) (e : Entry) :
    Invariant p (update p h e) := by
  by_cases ok : Allowed p h e.hdr
  · rw [admitted ok]
    constructor
    · rw [known_snoc, List.nodup_append]
      refine ⟨inv.1, by simp, ?_⟩
      intro a ha b hb
      obtain rfl := List.mem_singleton.mp hb
      intro eq
      exact ok.2.1 (eq ▸ ha)
    · apply List.pairwise_append.mpr
      refine ⟨inv.2, by simp, ?_⟩
      intro a ha b hb
      obtain rfl := List.mem_singleton.mp hb
      exact of_decide_eq_true (List.all_eq_true.mp ok.2.2.2 a ha)
  · rw [refused ok]
    exact inv

-- Rejected updates never affect the stored prefix. Each step is evaluated
-- against the actual history left by the preceding step.
def run (p : Policy) (h : History) (xs : List Entry) : History :=
  xs.foldl (update p) h

def Admissible (p : Policy) : History → List Entry → Prop
  | _, [] => True
  | h, a :: rest => Allowed p h a.hdr ∧ Admissible p (h ++ [a]) rest

theorem append_all {xs : List Entry} (ok : Admissible p h xs) :
    run p h xs = h ++ xs := by
  induction xs generalizing h with
  | nil => simp [run]
  | cons a rest ih =>
    change run p (update p h a) rest = h ++ a :: rest
    rw [admitted ok.1, ih ok.2, List.append_assoc]
    rfl

theorem growth {xs : List Entry} (ok : Admissible p h xs) :
    (run p h xs).length = h.length + xs.length := by
  rw [append_all ok, List.length_append]

theorem prefix_many (p : Policy) (h : History) (xs : List Entry) :
    ∃ tail, run p h xs = h ++ tail := by
  induction xs generalizing h with
  | nil => exact ⟨[], by simp [run]⟩
  | cons e es ih =>
    change ∃ tail, run p (update p h e) es = h ++ tail
    obtain ⟨tail, eq⟩ := ih (update p h e)
    rw [eq]
    by_cases ok : Allowed p h e.hdr
    · exact ⟨[e] ++ tail, by rw [admitted ok, List.append_assoc]⟩
    · exact ⟨tail, by rw [refused ok]⟩

theorem old_index_unchanged (p : Policy) (h : History) (xs : List Entry)
    (i : Nat) (lt : i < h.length) : (run p h xs)[i]? = h[i]? := by
  obtain ⟨tail, eq⟩ := prefix_many p h xs
  rw [eq]
  exact List.getElem?_append_left lt

theorem invariant_many (inv : Invariant p h) (xs : List Entry) :
    Invariant p (run p h xs) := by
  induction xs generalizing h with
  | nil => exact inv
  | cons e es ih => exact ih (invariant_step inv e)

theorem initial (base : p.roots.Nodup) : Invariant p [] := by
  simp [Invariant, Ordered, known, base]

theorem complete (inv : Invariant p h) (xs : List Entry) :
    Invariant p (run p h xs) ∧
    (∀ i : Nat, i < h.length → (run p h xs)[i]? = h[i]?) ∧
    (∀ a : Entry, a.hdr.key ∈ known p (run p h xs) →
      update p (run p h xs) a = run p h xs) :=
  ⟨invariant_many inv xs, old_index_unchanged p h xs, fun _ seen => duplicate seen⟩


end Nabt.Smart106


namespace Nabt.Smart106

/- The version is the number of entries in this append-only history. A request
   includes the version it observed. A storage implementation must linearize
   the entire comparison and installation, and exclude truncation and reset. -/
def cas (p : Policy) (expected : Nat) (h : History) (e : Entry) : Option History :=
  if expected = h.length ∧ Allowed p h e.hdr then some (h ++ [e]) else none

variable {p : Policy} {h next : History} {e : Entry} {v : Nat}

theorem cas_some_iff :
    cas p v h e = some next ↔
      v = h.length ∧ Allowed p h e.hdr ∧ next = h ++ [e] := by
  unfold cas
  split
  · rename_i ok
    exact ⟨fun eq => ⟨ok.1,ok.2,(Option.some.inj eq).symm⟩,
      fun a => congrArg some a.2.2.symm⟩
  · rename_i bad
    exact ⟨by simp, fun a => False.elim (bad ⟨a.1,a.2.1⟩)⟩

theorem cas_none_iff :
    cas p v h e = none ↔ v ≠ h.length ∨ ¬Allowed p h e.hdr := by
  constructor
  · intro eq
    exact if hv : v = h.length then
        Or.inr (fun ok => by rw [cas_some_iff.mpr ⟨hv,ok,rfl⟩] at eq; contradiction)
      else Or.inl hv
  · intro bad
    exact ite_eq_right (fun ok => bad.elim (· ok.1) (· ok.2))

theorem cas_refines_update :
    cas p v h e = some next ↔
      v = h.length ∧ Allowed p h e.hdr ∧ next = update p h e := by
  rw [cas_some_iff]
  by_cases ok : Allowed p h e.hdr
  · rw [admitted ok]
  · simp [ok]

theorem cas_total (p : Policy) (v : Nat) (h : History) (e : Entry) :
    (cas p v h e).getD h = if v = h.length then update p h e else h := by
  by_cases hv : v = h.length
  · rw [ite_eq_left hv]
    by_cases ok : Allowed p h e.hdr
    · rw [cas_some_iff.mpr ⟨hv,ok,rfl⟩, admitted ok]
      rfl
    · rw [cas_none_iff.mpr (Or.inr ok), refused ok]
      rfl
  · simp [cas, hv]

theorem cas_retry (ok : Allowed p h e.hdr) :
    cas p h.length h e = some (h ++ [e]) :=
  cas_some_iff.mpr ⟨rfl,ok,rfl⟩

theorem cas_stale (stale : v ≠ h.length) (p : Policy) (e : Entry) :
    cas p v h e = none := cas_none_iff.mpr (Or.inl stale)

theorem cas_version_step (won : cas p v h e = some next) :
    next.length = v + 1 := by
  obtain ⟨rfl,_,rfl⟩ := cas_some_iff.mp won
  simp

theorem cas_first_writer_wins (won : cas p v h e = some next) (other : Entry) :
    cas p v next other = none := by
  apply cas_stale
  rw [cas_version_step won]
  omega

theorem cas_retry_preserves_both (won : cas p v h e = some next)
    {other : Entry} (ok : Allowed p next other.hdr) :
    cas p next.length next other = some (h ++ [e,other]) := by
  rw [cas_retry ok, (cas_some_iff.mp won).2.2, List.append_assoc]
  rfl

/- An arbitrary finite interleaving of atomic requests. Stale writers may retry
   with any observed version. The second projection records precisely the
   successful entries, in the order of linearization. -/
def casTrace (p : Policy) (h : History) : List (Nat × Entry) → History × List Entry
  | [] => (h, [])
  | (ver,item) :: rest =>
    match cas p ver h item with
    | none => casTrace p h rest
    | some h' =>
      let tail := casTrace p h' rest
      (tail.1, item :: tail.2)

theorem cas_trace_correct (p : Policy) (h : History) (ops : List (Nat × Entry)) :
    Admissible p h (casTrace p h ops).2 ∧
    (casTrace p h ops).1 = h ++ (casTrace p h ops).2 ∧
    (casTrace p h ops).2.Sublist (ops.map Prod.snd) := by
  induction ops generalizing h with
  | nil => exact ⟨True.intro, (List.append_nil h).symm, List.Sublist.slnil⟩
  | cons op rest ih =>
    obtain ⟨ver,item⟩ := op
    cases res : cas p ver h item with
    | none =>
      simp only [casTrace, res, List.map_cons]
      exact ⟨(ih h).1, (ih h).2.1, (ih h).2.2.cons item⟩
    | some after =>
      obtain ⟨_,ok,rfl⟩ := cas_some_iff.mp res
      obtain ⟨adm,eq,sub⟩ := ih (h ++ [item])
      simp only [casTrace, res, List.map_cons]
      exact ⟨⟨ok,adm⟩, by rw [eq, List.append_assoc]; rfl, sub.cons_cons item⟩

theorem cas_serializable (p : Policy) (h : History) (ops : List (Nat × Entry)) :
    (casTrace p h ops).1 = run p h (casTrace p h ops).2 := by
  obtain ⟨ok,eq,_⟩ := cas_trace_correct p h ops
  exact eq.trans (append_all ok).symm

theorem cas_trace_length (p : Policy) (h : History) (ops : List (Nat × Entry)) :
    (casTrace p h ops).1.length = h.length + (casTrace p h ops).2.length := by
  rw [(cas_trace_correct p h ops).2.1, List.length_append]

theorem cas_trace_preservation (inv : Invariant p h) (ops : List (Nat × Entry)) :
    Invariant p (casTrace p h ops).1 ∧
    (∀ i : Nat, i < h.length → (casTrace p h ops).1[i]? = h[i]?) ∧
    (∀ a : Entry, a.hdr.key ∈ known p (casTrace p h ops).1 →
      ∀ n, cas p n (casTrace p h ops).1 a = none) := by
  rw [cas_serializable]
  exact ⟨invariant_many inv _, old_index_unchanged p h _,
    fun _ seen _ => cas_none_iff.mpr (Or.inr (fun ok => ok.2.1 seen))⟩

theorem cas_no_aba (won : cas p v h e = some next) (ops : List (Nat × Entry))
    (other : Entry) : cas p v (casTrace p next ops).1 other = none := by
  apply cas_stale
  rw [cas_trace_length, cas_version_step won]
  omega

theorem cas_winner_survives (won : cas p v h e = some next)
    (ops : List (Nat × Entry)) : (casTrace p next ops).1[v]? = some e := by
  obtain ⟨rfl,_,rfl⟩ := cas_some_iff.mp won
  rw [cas_serializable, old_index_unchanged p (h ++ [e]) _ h.length (by simp)]
  simp


end Nabt.Smart106

namespace Nabt.Smart106

/- Processes an ordered batch as a transaction. On a failure the caller has no
   replacement state to install, even when an earlier prefix was valid. -/
def submit (p : Policy) (v : Nat) (h : History) : History → Option History
  | [] => if v = h.length then some h else none
  | x :: xs => (cas p v h x).bind (fun now => submit p (v+1) now xs)

theorem submit_iff (p : Policy) (v : Nat) (h xs out : History) :
    submit p v h xs = some out ↔
    v = h.length ∧ Admissible p h xs ∧ out = h ++ xs := by
  induction xs generalizing v h with
  | nil =>
    simp only [submit, Admissible, List.append_nil]
    by_cases hv : v = h.length <;> simp [hv, eq_comm]
  | cons x xs ih =>
    simp only [submit, Admissible]
    cases hc : cas p v h x with
    | none =>
      simp only [Option.bind_none, reduceCtorEq, false_iff]
      exact fun yes => by
        have good : cas p v h x = some (h ++ [x]) :=
          cas_some_iff.mpr ⟨yes.1, yes.2.1.1, rfl⟩
        rw [hc] at good
        contradiction
    | some now =>
      obtain ⟨rfl,ok,rfl⟩ := cas_some_iff.mp hc
      simp [ih, List.append_assoc]
      exact fun _ _ => ok

def certify (p : Policy) (v : Nat) (old delta proposed : History) : Bool :=
  decide (submit p 0 [] old = some old ∧ submit p v old delta = some proposed)

theorem certify_iff (p : Policy) (v : Nat) (old delta proposed : History) :
    certify p v old delta proposed = true ↔
      Admissible p [] old ∧ v = old.length ∧ Admissible p old delta ∧
      proposed = old ++ delta := by
  simp [certify, submit_iff]

theorem certified_no_weaker {p : Policy} {v : Nat} {old delta proposed : History}
    (ok : certify p v old delta proposed = true) :
    proposed.length = v + delta.length ∧ ∀ i : Nat, i < v → proposed[i]? = old[i]? := by
  obtain ⟨_,rfl,_,rfl⟩ := (certify_iff ..).mp ok
  exact ⟨List.length_append, fun _ hi => List.getElem?_append_left hi⟩

theorem fresh_step_iff (p : Policy) (v : Nat) (old proposed : History) (e : Entry) :
    certify p v old [e] proposed = true ↔
      Admissible p [] old ∧ v = old.length ∧ Allowed p old e.hdr ∧
      proposed = update p old e := by
  rw [certify_iff]
  by_cases ok : Allowed p old e.hdr
  · simp [Admissible, admitted ok]
  · simp [Admissible, ok]

open Lean
structure Wire where
  key : String
  parent : String
  day : Nat
  body : String
  deriving FromJson

structure Request where
  expected : Nat
  previous : List Wire
  incoming : List Wire
  proposed : List Wire
  deriving FromJson

def Wire.entry (r : Wire) : Entry :=
  ⟨⟨r.key,r.parent,r.day⟩,.notMeasured,[],r.body⟩

theorem wire_injective (x y : Wire) : x.entry = y.entry → x = y := by
  cases x; cases y; simp [Wire.entry]; grind

def config : Policy :=
  ⟨["warm","step","cal","recovered","seed"],
    fun x => !x.key.isEmpty && !x.parent.isEmpty && x.day > 0⟩

def checkRequest (r : Request) : Bool :=
  certify config r.expected (r.previous.map Wire.entry) (r.incoming.map Wire.entry)
    (r.proposed.map Wire.entry)

theorem wire_list_injective (x y : List Wire) :
    x.map Wire.entry = y.map Wire.entry → x = y := by
  induction x generalizing y with
  | nil => cases y <;> simp
  | cons a xs ih =>
    cases y with
    | nil => simp
    | cons b ys =>
      simp only [List.map_cons, List.cons.injEq]
      exact fun h => ⟨wire_injective a b h.1, ih ys h.2⟩

theorem executable_iff (r : Request) :
    checkRequest r = true ↔
      Admissible config [] (r.previous.map Wire.entry) ∧
      r.expected = r.previous.length ∧
      Admissible config (r.previous.map Wire.entry) (r.incoming.map Wire.entry) ∧
      r.proposed = r.previous ++ r.incoming := by
  rw [checkRequest, certify_iff, List.length_map, ← List.map_append]
  exact and_congr_right fun _ => and_congr_right fun _ =>
    and_congr_right fun _ => ⟨wire_list_injective _ _, fun eq => congrArg _ eq⟩

end Nabt.Smart106

def main : IO UInt32 := do
  let text ← (← IO.getStdin).readToEnd
  match Lean.Json.parse text >>= Lean.fromJson? (α := Nabt.Smart106.Request) with
  | .ok r =>
    if Nabt.Smart106.checkRequest r then
      IO.println "ACCEPT"
      return 0
    IO.println "REJECT"
    return 1
  | .error _ => return 2
