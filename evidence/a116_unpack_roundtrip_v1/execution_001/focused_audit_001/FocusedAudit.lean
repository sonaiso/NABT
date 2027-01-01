import Nabt.A116Roundtrip
import Lean
open Lean Elab Command
def theoremManifest : List Name := [
  ``Nabt.A116UnpackProof.extracted_append_exact,
  ``Nabt.A116UnpackProof.mask_seven,
  ``Nabt.A116UnpackProof.extracted_pop_exact,
  ``Nabt.A116UnpackProof.extracted_machine_exact,
  ``Nabt.A116UnpackProof.extracted_payload_refines,
  ``Nabt.A116UnpackProof.drain_while,
  ``Nabt.A116UnpackProof.while_not_exhausted,
  ``Nabt.A116UnpackProof.while_cell_range,
  ``Nabt.A116UnpackProof.full_loop,
  ``Nabt.A116UnpackProof.extracted_actual_loop,
  ``Nabt.A116UnpackCorrectness.pop_count,
  ``Nabt.A116UnpackCorrectness.pop_bit_count,
  ``Nabt.A116UnpackCorrectness.while_shape,
  ``Nabt.A116UnpackCorrectness.loop_shape,
  ``Nabt.A116UnpackCorrectness.loop_cell_range,
  ``Nabt.A116UnpackCorrectness.loop_not_exhausted,
  ``Nabt.A116UnpackCorrectness.length_supplies_all_bits,
  ``Nabt.A116UnpackCorrectness.full_payload_contract,
  ``Nabt.A116UnpackValue.cells_append,
  ``Nabt.A116UnpackValue.appended_bounded,
  ``Nabt.A116UnpackValue.appended_value,
  ``Nabt.A116UnpackValue.pop_bounded,
  ``Nabt.A116UnpackValue.quotient_seven_bound,
  ``Nabt.A116UnpackValue.pop_value,
  ``Nabt.A116UnpackValue.while_value,
  ``Nabt.A116UnpackValue.loop_value,
  ``Nabt.A116UnpackValue.extracted_preserves_payload_value,
  ``Nabt.A116UnpackDeterminism.while_deterministic,
  ``Nabt.A116UnpackDeterminism.loop_deterministic,
  ``Nabt.A116UnpackDeterminism.every_extracted_loop_trace,
  ``Nabt.A116Roundtrip.uwhile_total,
  ``Nabt.A116Roundtrip.uloop_total,
  ``Nabt.A116Roundtrip.uwhile_keeps_members,
  ``Nabt.A116Roundtrip.uloop_keeps_members,
  ``Nabt.A116Roundtrip.uwhile_checks,
  ``Nabt.A116Roundtrip.uloop_checks,
  ``Nabt.A116Roundtrip.pop_good,
  ``Nabt.A116Roundtrip.uwhile_preserves,
  ``Nabt.A116Roundtrip.uloop_preserves,
  ``Nabt.A116Roundtrip.reversed_digits_unique,
  ``Nabt.A116Roundtrip.digits_unique,
  ``Nabt.A116Roundtrip.packed_arithmetic,
  ``Nabt.A116Roundtrip.pack_state_valid,
  ``Nabt.A116Roundtrip.pack_state_count,
  ``Nabt.A116Roundtrip.pack_state_value,
  ``Nabt.A116Roundtrip.typed_bytes_values,
  ``Nabt.A116Roundtrip.typed_bytes_length,
  ``Nabt.A116Roundtrip.typed_bytes_fold,
  ``Nabt.A116Roundtrip.packed_safe,
  ``Nabt.A116Roundtrip.padding_bits_bound,
  ``Nabt.A116Roundtrip.packed_bit_count,
  ``Nabt.A116Roundtrip.packed_length,
  ``Nabt.A116Roundtrip.packed_numeric_value,
  ``Nabt.A116Roundtrip.unchecked_roundtrip,
  ``Nabt.A116Roundtrip.extracted_pack_unpack_roundtrip,
  ``Nabt.A116Roundtrip.padding_formula
]
run_cmd do
  let env ← getEnv
  let allowed : Array Name := #[``propext, ``Classical.choice, ``Quot.sound]
  let mut observed : Array Name := #[]
  for name in theoremManifest do
    match env.find? name with
    | some (.thmInfo _) => pure ()
    | _ => throwError "Manifest entry is not a compiled theorem: {name}"
    let axioms ← collectAxioms name
    for axiomName in axioms do
      unless allowed.contains axiomName do
        throwError "Unapproved axiom {axiomName} in theorem {name}"
      unless observed.contains axiomName do observed := observed.push axiomName
    logInfo m!"NABT_THEOREM {name} AXIOMS {axioms}"
  for (name, _) in env.constants.toList do
    if name.toString.startsWith "Nabt." then
      let axioms ← collectAxioms name
      for axiomName in axioms do
        unless allowed.contains axiomName do
          throwError "Unapproved axiom {axiomName} in declaration {name}"
  logInfo m!"NABT_THEOREM_COUNT {theoremManifest.length}"
  logInfo m!"NABT_OBSERVED_AXIOMS {observed}"
  logInfo "NABT_AUDIT_OK"
