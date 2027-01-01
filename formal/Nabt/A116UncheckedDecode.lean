import Nabt.A116UnpackDeterminism

/- Proof-only validation erasure. The same append/pop transitions are reused;
   success of the checked decoder is derived, never assumed. -/
namespace Nabt.A116Roundtrip
open A116UnpackSemantics A116UnpackProof A116UnpackCorrectness A116UnpackValue A116UnpackDeterminism

inductive UWhile (count : Nat) : State → State → Prop where
  | done (s) (stopped : ¬ active arithmeticMachine count s) : UWhile count s s
  | more (s final) (go : active arithmeticMachine count s)
      (tail : UWhile count (arithmeticMachine.pop s).1 final) : UWhile count s final

def uDrain (count : Nat) : Nat → State → State
  | 0,s => s
  | fuel+1,s => if active arithmeticMachine count s then uDrain count fuel (arithmeticMachine.pop s).1 else s

theorem uwhile_total (fuel count : Nat) (s : State) (enough : s.width < fuel) :
    UWhile count s (uDrain count fuel s) := by
  induction fuel generalizing s with
  | zero => omega
  | succ fuel ih =>
    by_cases go : active arithmeticMachine count s
    · simp only [uDrain,ite_eq_left go]
      apply UWhile.more s _ go
      apply ih
      have hw : 7 ≤ s.width := go.1
      change s.width-7 < fuel
      omega
    · simpa only [uDrain,ite_eq_right go] using UWhile.done s go

inductive ULoop (count : Nat) : State → List (Fin 256) → State → Prop where
  | nil (s) : ULoop count s [] s
  | next (s mid final b rest) (head : UWhile count (arithmeticMachine.append s b) mid)
      (tail : ULoop count mid rest final) : ULoop count s (b::rest) final

def uRun (count : Nat) (s : State) : List (Fin 256) → State
  | [] => s
  | b::rest =>
    let next := arithmeticMachine.append s b
    uRun count (uDrain count (next.width+1) next) rest

theorem uloop_total (count : Nat) (s : State) (bytes : List (Fin 256)) :
    ULoop count s bytes (uRun count s bytes) := by
  induction bytes generalizing s with
  | nil => exact ULoop.nil s
  | cons b rest ih =>
    exact ULoop.next s _ _ b rest (uwhile_total _ count _ (by omega)) (ih _)

theorem uwhile_keeps_members (count : Nat) (s final : State) (h : UWhile count s final) :
    ∀ a ∈ s.cells, a ∈ final.cells := by
  induction h with
  | done => exact fun _ h => h
  | more s final go tail ih =>
    intro a ha
    apply ih a
    change a ∈ s.cells ++ [_]
    exact List.mem_append_left _ ha

theorem uloop_keeps_members (count : Nat) (s : State) (bytes : List (Fin 256))
    (final : State) (h : ULoop count s bytes final) : ∀ a ∈ s.cells, a ∈ final.cells := by
  induction h with
  | nil => exact fun _ h => h
  | next s mid final b rest head tail ih =>
    intro a ha
    exact ih a (uwhile_keeps_members count _ mid head a ha)

/-- The final value bound proves every erased validation at its actual step. -/
theorem uwhile_checks (count : Nat) (s final : State) (h : UWhile count s final)
    (safe : ∀ a ∈ final.cells, a < 116) : While arithmeticMachine count s (.ok final) := by
  induction h with
  | done s stopped => exact While.done s stopped
  | more s final go tail ih =>
    apply While.more s _ go
    · apply safe
      apply uwhile_keeps_members count _ final tail
      change (arithmeticMachine.pop s).2 ∈ s.cells ++ [(arithmeticMachine.pop s).2]
      exact List.mem_append_right _ (by simp)
    · exact ih safe

theorem uloop_checks (count : Nat) (s : State) (bytes : List (Fin 256)) (final : State)
    (h : ULoop count s bytes final) (safe : ∀ a ∈ final.cells, a < 116) :
    Loop arithmeticMachine count s bytes (.ok final) := by
  induction h with
  | nil s => exact Loop.nil s
  | next s mid final b rest head tail ih =>
    apply Loop.next s mid _ b rest
    · apply uwhile_checks count _ mid head
      intro a ha
      exact safe a (uloop_keeps_members count mid rest final tail a ha)
    · exact ih safe

def Good (count : Nat) (s : State) : Prop :=
  Bounded s ∧ s.cells.length ≤ count ∧ (∀ a ∈ s.cells, a < 128)

theorem pop_good (count : Nat) (s : State) (h : Good count s)
    (go : active arithmeticMachine count s) : Good count (arithmeticMachine.pop s).1 := by
  refine ⟨pop_bounded s,?_,?_⟩
  · rw [pop_count];have := go.2;omega
  · intro a ha
    change a ∈ s.cells ++ [(arithmeticMachine.pop s).2] at ha
    rcases List.mem_append.mp ha with old | new
    · exact h.2.2 a old
    · simp only [List.mem_singleton] at new
      subst a
      exact Nat.mod_lt _ (by decide)

theorem uwhile_preserves (count : Nat) (s final : State) (h : UWhile count s final)
    (good : Good count s) : Good count final ∧ Ready count final ∧
      bitCount final = bitCount s ∧ value final = value s := by
  induction h with
  | done s stopped =>
    refine ⟨good,?_,rfl,rfl⟩
    have hh : ¬ (7 ≤ s.width ∧ s.cells.length < count) := stopped
    have := good.2.1
    unfold Ready
    omega
  | more s final go tail ih =>
    have out := ih (pop_good count s good go)
    exact ⟨out.1,out.2.1,out.2.2.1.trans (pop_bit_count s go.1),
      out.2.2.2.trans (pop_value s good.1 go.1)⟩

theorem uloop_preserves (count : Nat) (s : State) (bytes : List (Fin 256)) (final : State)
    (h : ULoop count s bytes final) (good : Good count s) (ready : Ready count s) :
    Good count final ∧ Ready count final ∧ bitCount final = bitCount s+8*bytes.length ∧
      value final = bytesValue bytes (value s) := by
  induction h with
  | nil s => exact ⟨good,ready,by simp,rfl⟩
  | next s mid final b rest head tail ih =>
    have appended : Good count (arithmeticMachine.append s b) :=
      ⟨appended_bounded s b good.1,good.2.1,good.2.2⟩
    have a := uwhile_preserves count _ mid head appended
    have out := ih a.1 a.2.1
    refine ⟨out.1,out.2.1,?_,?_⟩
    · have hi := out.2.2.1
      have ha := a.2.2.1
      have step : bitCount (arithmeticMachine.append s b) = bitCount s+8 := by
        simp [bitCount,arithmeticMachine,Nat.add_assoc]
      simp only [List.length_cons]
      omega
    · have equal := a.2.2.2.trans (appended_value s b)
      simpa only [bytesValue,List.foldl_cons,equal] using out.2.2.2

end Nabt.A116Roundtrip
