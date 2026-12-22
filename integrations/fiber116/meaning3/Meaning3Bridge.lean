import Meaning3

/-!
Emit the executable semantic table for Python comparison. Integers are already on a common scale. Rows marked M
carry unequal unit IDs. The six analogy inputs represent normalized
premise checks in the public API order. "same" verifies that the source's
property is the one in question and "scoped" verifies the scope of the
branch. A mismatched raw input is screened before this interface.
-/
open Meaning3

namespace Meaning3Bridge

def outcome : Verdict → String
  | .enough => "SUFFICIENT"
  | .blocked => "BLOCKED"
  | .incomplete => "INCOMPLETE"
  | .deferred => "DEFER"

def tag : Check → String
  | .verified => "T"
  | .denied => "F"
  | .unknown => "?"

def ops : List (String × Op) :=
  [("GT",.GT), ("GE",.GE), ("LT",.LT), ("LE",.LE), ("EQ",.EQ)]

def checks : List Check := [.denied,.unknown,.verified]

def ints : List Int :=
  [-1000000000000000000000000000001,-9007199254740993,-9007199254740992,
   -10,-9,-8,-7,-6,-5,-4,-3,-2,-1,0,1,2,3,4,5,6,7,8,9,10,
   9007199254740992,9007199254740993,1000000000000000000000000000001]

def dumpComparisons : IO Unit := do
  for (name,op) in ops do
    for n in ints do
      let t : Threshold := ⟨op,n,0⟩
      for x in ints do
        IO.println s!"C,{name},{n},{x},{outcome (evaluate t (.reading x 0))}"
        IO.println s!"M,{name},{n},{x},{outcome (evaluate t (.reading x 1))}"
      IO.println s!"C,{name},{n},?,{outcome (evaluate t .absent)}"

def dumpAnalogy : IO Unit := do
  for s in checks do
    for t in checks do
      for same in checks do
        for scopeCheck in checks do
          for a in checks do
            for b in checks do
              let source : Side := ⟨fun _ => s, same, a⟩
              let target : Side := ⟨fun _ => t, scopeCheck, b⟩
              let v := analogy 0 source target
              IO.println s!"A,{tag s},{tag t},{tag same},{tag scopeCheck},{tag a},{tag b},{outcome v}"

end Meaning3Bridge

def main : IO Unit := do
  Meaning3Bridge.dumpComparisons
  Meaning3Bridge.dumpAnalogy
