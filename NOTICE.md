# Third-party code and source material

The native `nabt.learning` modules and the `Nabt.RuleLearning` and
`Nabt.PropertyEvidence` Lean modules adapt code from `sonaiso/Qeyas`, commit
`0ac045125f3d4ed9a984ab2f78a787fe9d014cd9` (including its predecessor
`6af5840128f685e45ed5ae1070e606303985fb9a`). The original MIT notice follows.
NABT's own MIT license does not replace this notice.

MIT License

Copyright (c) 2024 sonaiso

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Arabic source data

The unchanged OpenITI book fixtures under `src/nabt/data/source_evidence/`
have their own **CC BY-NC-SA 4.0** attribution and data license. Read the
`LICENSE-DATA.md` and source manifest there. These texts are not relicensed as
MIT, and their inclusion is not a verification of historical transmission.

## Prior mathematical designs

The versioned upstream definitions consulted and their scopes are recorded
in `docs/PROVENANCE.md` and `docs/INTEGRATION.md`. Reimplementation or a
reference to a theorem does not import an upstream runtime, authority or
unproved linguistic premise into NABT.

## Mashru inference design

`formal/Nabt/SemanticInference.lean` adapts the generic licensed-rule and replay
pattern from `Saleh1967/Mashru` commit
`e4c801ffe9171dadedcc3aae23051ea0953ae361`, `Aql/Qaida.lean`.
The source-relative contracts are reimplemented in native NABT; no upstream
runtime or source-truth authority is imported. Its MIT notice is retained:

`formal/Nabt/Governors.lean` and the finite inventory in
`src/nabt/data/governors.json` also adapt the governor equations and table from
the same pinned repository: `Jisr/Awamil.lean`, `Jisr/AwamilJadwal.lean`,
`SLGE/Awamil.lean`, `SLGE/AwamilTable.lean`, and `SLGE/Wad.lean`.
Their native re-proved contracts preserve the original scope and the same
MIT notice below. Historical source attribution and inventory limits are
recorded separately in `docs/MASHRU_AWAMIL_AUDIT.md`.

`formal/Nabt/Words.lean` and `src/nabt/data/words.json` adapt the conditional
single-word classification, ending relation, and candidate-refinement design
from `Saleh1967/Alghanem`, commit
`9d8fa03a51f894416e0abaf3b6821c5ae6441dcd`, under `formal/a116/A116/`:
`Mufrad.lean`, `Qism.lean`, `QismKhanat.lean`, and `QismAwamil.lean`.
The original MIT copyright is also `(c) 2026 Saleh1967`; the full license below
applies to these adaptations. No source-correctness or unrestricted Arabic
parsing claim is transferred by that reuse. See `docs/RELATED_WORD_CONTRACTS.md`.

MIT License

Copyright (c) 2026 Saleh1967

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.

## Fiber116 research inputs and weights

The active and archived sets of eight modified ALLaM BF16 rows use the attribution and Apache 2.0
license in integrations/fiber116/rows.json and LICENSE-ALLaM.txt.
The separate contextual observer is for noncommercial research. The
PADT-trained tools/grammar_catalog/data/fiber116_raw_v1.json, its
raw_metrics.json and raw_selection.json are distributed under
[CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/)
with attribution to the [Prague Arabic Dependency Treebank and UD contributors](https://universaldependencies.org/treebanks/ar_padt/).
Training, quantization, selection, provenance and changes are documented
in [RAW_AR.md](integrations/fiber116/RAW_AR.md). The unmodified
[UD Arabic PUD](https://universaldependencies.org/treebanks/ar_pud/)
input for external evaluation is credited to the CoNLL 2017 PUD and UD
contributors, CC BY-SA 3.0. The transfer report gives evaluation counts
and scores. Neither treebank text is bundled here. These materials are
separate from the MIT license of NABT code.

## Arabic verbal noun experiments

The two offline probes under `integrations/fiber116/train_masdar*.py`
use the existing [Lane subset](evidence/verb_morphology_v1/lane/LICENSE.md)
from the Perseus Digital Library, Tufts University, with Alpheios
corrections. Arabic spellings are grouped and converted to shape labels.
Lane-derived data and experimental outputs are attributed under
[CC BY-SA 3.0 US](https://creativecommons.org/licenses/by-sa/3.0/us/).
No ALLaM checkpoint is included. Lexicographic references and paraphrased
usage notes are listed per case in `masdar_inventory.json`.

The Thought116 experiment uses the HUMAIN ALLaM Fiber116-v2 checkpoint
identified in integrations/fiber116/needs_run/metrics.json. Its eight cue
categories, synthetic sentences, predictions and evaluation protocol are
described in docs/THOUGHT116_AR.md. The learned readout and last-block
RMSNorm deltas are experimental, and are not distributed in this repository.

The full-step study records aggregate training and evaluation outputs.
No model shards or parameter deltas are included. See docs/FULLSTEP_AR.md.
For the natural-corpus audit the two independently attributed, text-free
sets of locations and provisional codes retain their respective source
terms as documented in integrations/fiber116/MOTIVES_UD_AR.md.

The full ALLaM serving adapter uses the same pinned HUMAIN checkpoint.
The new comparison, test cases and integer margin reports are in the
repository. No model shards, trained probe or private update are included.
See docs/ALLAM_RUNTIME_AR.md for the deployment boundary.
