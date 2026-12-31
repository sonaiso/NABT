import Nabt.ComputedFDEPythonSemantics

/- Generated from exact accepted Python AST; do not hand-edit. -/
namespace Nabt.ComputedFDEPythonSource
open Nabt.ComputedFDEPythonSemantics
def pythonSourceSha256 : String := "ace6ca6c2dcf58fdb834e9d185607cf3bc1e5ed5aa14b7812d1e4c99e0284e72"
def pythonASTSha256 : String := "4d7cb7f45522af46a28c729753de34d90f87f9b99ae060f26df0594c3726bcdf"
def extractedKernel : KernelCode := {
  negation := ⟨(.get 0 1), (.get 0 0)⟩
  conjunction := ⟨(.band (.get 0 0) (.get 1 0)), (.bor (.get 0 1) (.get 1 1))⟩
  disjunction := ⟨(.bor (.get 0 0) (.get 1 0)), (.band (.get 0 1) (.get 1 1))⟩
  fold := ⟨true, ⟨.conjunction, false, true⟩, ⟨.disjunction, false, true⟩⟩
}
end Nabt.ComputedFDEPythonSource
