import Nabt.LafzRawCells
open Nabt.LafzRawCells

def joinN (xs : List Nat) : String := String.intercalate "," (xs.map toString)

def plainMarks : List (List Nat) :=
  [[]] ++ ([0x064E,0x064F,0x0650,0x0652].map (fun m => [m])) ++
  ([0x064E,0x064F,0x0650,0x0652].flatMap (fun m => [[shadda,m],[m,shadda]])) ++
  [[shadda],[0x064E,0x064E],[0x064E,0x064F],[shadda,shadda,0x064E],
   [0x064B],[0x064C],[0x064D],[0x0670],[0x0653],[0x200D],[0x064E,0x0654]]

def cases : List (List Nat) :=
  [[]] ++
  (((List.finRange 29 |>.map carrierScalar) ++ seats ++ [0x0629,0x0649,0x0622,0x0671,0x0640,0x20,0x1F642,0xFEFB]).flatMap
    (fun b => plainMarks.map (fun ms => b::ms))) ++
  ([0x0627,0x0648,0x064A,0x0628].flatMap (fun b =>
    [0x0654,0x0655].flatMap (fun h =>
      [0x064E,0x064F,0x0650,0x0652].flatMap (fun v =>
        [[b,h,v],[b,v,h],[b,h,shadda,v],[b,h,v,shadda],
         [b,shadda,h,v],[b,shadda,v,h],[b,v,h,shadda],[b,v,shadda,h]]))))

def main : IO Unit := do
  for input in cases do
    let encoded := match project input with
      | none => "-\t-"
      | some (a,b) => joinN (a.map Fin.val) ++ "\t" ++ joinN (b.map Fin.val)
    IO.println (joinN input ++ "\t" ++ encoded)
