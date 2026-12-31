import Nabt.ComputedFDEPythonSemantics

/- Generated from exact accepted Python AST; do not hand-edit. -/
namespace Nabt.ComputedFDEPythonSource
open Nabt.ComputedFDEPythonSemantics
def pythonSourceSha256 : String := "6d95e0f50a182f52ec4c744adf6c4108a853c31411453c1b922fabb617ba0bb5"
def pythonASTSha256 : String := "f02b810c12829f048d3d1311ba87999fe8dca7268fe2ae3e2047cc88380675fa"
def extractedKernel : KernelCode := {
  negation := ⟨(.get 0 1), (.get 0 0)⟩
  conjunction := ⟨(.band (.get 0 0) (.get 1 0)), (.bor (.get 0 1) (.get 1 1))⟩
  disjunction := ⟨(.bor (.get 0 0) (.get 1 0)), (.band (.get 0 1) (.get 1 1))⟩
  fold := ⟨true, ⟨.conjunction, false, true⟩, ⟨.disjunction, false, true⟩⟩
  goalClean := (.band (.get 0 0) (.bnot (.get 0 1)))
}
end Nabt.ComputedFDEPythonSource
