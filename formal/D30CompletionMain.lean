import Nabt.CompletionMask

namespace Nabt.CompletionMask

partial def readLoop (input output : IO.FS.Stream) : IO Unit := do
  let line ← input.getLine
  if line.isEmpty then return
  output.putStrLn (answer line)
  readLoop input output
end Nabt.CompletionMask

def main : IO Unit := do
  Nabt.CompletionMask.readLoop (← IO.getStdin) (← IO.getStdout)
