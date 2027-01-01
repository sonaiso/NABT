import LinguisticTruthProtocol
import SignedSupportProtocol

def main (args : List String) : IO Unit := do
  let output ← IO.getStdout
  if args == ["--export"] then LinguisticTruthMain.exportFixtures
  else if args.isEmpty then
    ProbeJson.readLoop (fun j => if (j.getObjValAs? String "schema").toOption == some "nabt.signed-support.request.v1"
      then SignedSupportProtocol.dispatch j else LinguisticTruthMain.dispatch j) LinguisticTruthMain.errorJson
      (← IO.getStdin) output (ByteArray.emptyWithCapacity 0) false
  else throw (IO.userError "usage: linguisticTruth [--export]")
