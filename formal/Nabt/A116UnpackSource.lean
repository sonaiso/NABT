import Nabt.A116UnpackSemantics

namespace Nabt.A116UnpackSource
open A116PackingPythonSemantics A116UnpackSemantics
def sourceSha256 : String := "6f0c5a9dd7a04a340e3d28fa74b6ec18dd4e24e875ddc933c37e3aaf568756b1"
def astSha256 : String := "a3800e690d5e17f6f5a0b4926e1efeec40c9ead75e831acbac2752c68b5cf03a"
def extractedCode : A116UnpackSemantics.Code := {
  append := (.bor (.shl .buffer (.lit 8)) .atom)
  increment := (.add .bits (.lit 8))
  threshold := 7
  decrement := (.sub .bits (.lit 7))
  emission := (.band (.shr .buffer .bits) (.lit 127))
  retain := (.band .buffer (.sub (.shl (.lit 1) .bits) (.lit 1)))
}
end Nabt.A116UnpackSource
