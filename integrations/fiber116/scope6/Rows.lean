import Scope6
open Scope6

namespace Rows

def ops : List Op := [.le, .lt, .gt, .ge, .eq, .ne]

def tag : Op → String
  | .le => "LE" | .lt => "LT" | .gt => "GT"
  | .ge => "GE" | .eq => "EQ" | .ne => "NE"

def result : Verdict → String
  | .sufficient => "SUFFICIENT" | .blocked => "BLOCKED" | .incomplete => "INCOMPLETE"

def samples : List Int :=
  [-1000000000000000000000000000, -17, -2, -1, 0, 1, 2, 5, 6, 7, 17, 1000000000000000000000000000]

def ratios : List (Int × Int) :=
  [(-17,3), (-2,1), (-1,2), (0,1), (1,7), (1,2), (2,1), (5,1), (599,100),
   (6,1), (601,100), (7,1), (17,3)]

def emit : IO Unit := do
  for r in ops do
    IO.println s!"invert {tag r} {tag r.invert}"
    for k in samples do
      IO.println s!"point {tag r} {k} none {result (compareMeasured r k none)}"
      for v in samples do
        IO.println s!"point {tag r} {k} {v} {result (compareMeasured r k (some v))}"
    for f in ops do
      for (n, d) in ratios do
        for (m, e) in ratios do
          let actual := compareFact r (n * e) f (m * d)
          IO.println s!"fact {tag r} {n}/{d} {tag f} {m}/{e} {result actual}"

end Rows

def main : IO Unit := Rows.emit
