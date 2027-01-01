import Nabt.A116PackingPythonSemantics

/- Generated from accepted codec.py AST; do not hand-edit. -/
namespace Nabt.A116PackingPythonSource
open Nabt.A116PackingPythonSemantics
def pythonSourceSha256 : String := "6f0c5a9dd7a04a340e3d28fa74b6ec18dd4e24e875ddc933c37e3aaf568756b1"
def pythonASTSha256 : String := "c33b74b6cfd9f96a92c37ab9962427295603f6945c81033b208f79675a834ece"
def extractedCode : Code := {
  append := (.bor (.shl .buffer (.lit 7)) .atom)
  increment := (.add .bits (.lit 7))
  threshold := 8
  decrement := (.sub .bits (.lit 8))
  emission := (.band (.shr .buffer .bits) (.lit 255))
  retain := (.band .buffer (.sub (.shl (.lit 1) .bits) (.lit 1)))
  padding := (.shl .buffer (.sub (.lit 8) .bits))
}
end Nabt.A116PackingPythonSource
