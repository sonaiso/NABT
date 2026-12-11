import Nabt.Cell
import Nabt.ProsodicUnits
import Nabt.RecursiveLicensedAlgebra

/-!
# Recursive NABT–NTL–NTP composition over A116

This module composes the existing licensed recursive algebra with the
versioned A116 carrier/mark domain. The domain contains 116 representational
cells (`Fin 29 × Fin 4`); it is not asserted to be a complete phonetic or
Arabic-language inventory.

The predicates for NABT acceptance, NTL evidence/licensing, NTP receipt
replay, and guardian clearance are supplied by the installed component
contracts. `RealizationContracts` requires the leaf, unary, and binary
operations to establish their conjunction. The theorem below lifts those
checked primitive contracts over every finite certified operation tree.
It does not silently assert that an arbitrary Python implementation satisfies
the contracts; runtime conformance is checked through the existing NTP/native
integration gate.
-/
namespace Nabt.NabtNtlNtpComposition

open Nabt.RecursiveLicensedAlgebra

def a116SurfaceValid (surface : Surface) : Prop :=
  ∀ value, value ∈ surface → value < 116

def encodeA116Surface (cells : List Atom) : Surface := cells.map Fin.val

theorem encodeA116Surface_valid (cells : List Atom) :
    a116SurfaceValid (encodeA116Surface cells) := by
  intro value member
  rcases List.mem_map.mp member with ⟨cell, _cellMem, encodedEq⟩
  rw [← encodedEq]
  exact cell.isLt

theorem declared_a116_cell_count :
    Nabt.ProsodicUnits.cells.length = 116 ∧
      Nabt.ProsodicUnits.movingCells.length = 87 ∧
      Nabt.ProsodicUnits.stillCells.length = 29 :=
  Nabt.ProsodicUnits.carrier_mark_counts

/-- The cross-component claims that must hold at every operation node. -/
structure ComponentInvariants where
  nabtOutcomeAccepted : Face → Surface → Prop
  ntlEvidenceLicensed : Face → Surface → Prop
  ntpReceiptReplayable : Face → Surface → Prop
  guardianObligationsDischarged : Face → Surface → Prop

/-- A node carries A116-bounded values and the four installed-owner contracts. -/
def invariant (components : ComponentInvariants) (face : Face) (surface : Surface) : Prop :=
  a116SurfaceValid surface ∧
    components.nabtOutcomeAccepted face surface ∧
    components.ntlEvidenceLicensed face surface ∧
    components.ntpReceiptReplayable face surface ∧
    components.guardianObligationsDischarged face surface

/-- Primitive-owner contracts plus recursive licensing imply the root contract. -/
theorem nabt_ntl_ntp_recursive_composition
    (grammar : Grammar)
    (components : ComponentInvariants)
    (contracts : RealizationContracts grammar (invariant components))
    {tree : Tree} (licensed : Certified grammar tree) :
    a116SurfaceValid (tree.surface grammar) ∧
      components.nabtOutcomeAccepted (tree.face grammar) (tree.surface grammar) ∧
      components.ntlEvidenceLicensed (tree.face grammar) (tree.surface grammar) ∧
      components.ntpReceiptReplayable (tree.face grammar) (tree.surface grammar) ∧
      components.guardianObligationsDischarged (tree.face grammar) (tree.surface grammar) := by
  exact certified_realization_sound grammar (invariant components) contracts licensed

end Nabt.NabtNtlNtpComposition
