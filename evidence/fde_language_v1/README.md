# Bounded FDE language evidence

`external_pud/first32.conllu` contains the first 32 complete sentences, in
original order, from **UD Arabic-PUD** at commit
`e9ec673028dacac27bf2acef3e1a80013e670a96`. Attribution, source URL, full-file
and excerpt hashes, sentence IDs and selection procedure are in
`external_pud/manifest.json`. The original upstream README and CC BY-SA 3.0
license accompany the unchanged excerpt. The annotation belongs to its
upstream contributors, listed in that README.

The selection preceded runtime evaluation. These external annotations are
separate from the authored contract tests in `tests/test_fde_language_analysis.py`.
No model is trained or tuned on this excerpt. It is a small boundary and
surface-alignment audit, with a separately reported selective noun/verb/particle
comparison on exact UD spans. Only 15 of 539 eligible units receive a singleton
kind prediction; 15/15 agree with the limited crosswalk. This is not an estimate
of general Arabic morphology or parsing accuracy.

`external_initial_surface_unit_diagnostic.json` preserves the initial
UD-surface-unit comparison, whose metric was initially labeled orthography.
`external_first_run.json` separates spacing-joined orthography from finer UD
surface/clitic units. `external_final_run.json`, when present, binds the final
adapter and all relevant owners to their measured source hashes.

Every audited sentence currently defers grammatical admission. The audit
reports that lack of coverage explicitly; abstention is not correct parsing.
No source statement is admitted as world evidence. See
`docs/FDE_LANGUAGE_SUFFICIENCY_V1_AR.md` for the precise contract and results.
