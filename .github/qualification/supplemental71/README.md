# Supplemental qualification of 71 explicitly enumerated methods

This isolated verification branch must never be merged into the product.

Product commit: ce65a337b333486db427ace3bef9a1866658c917
Product tree: 411112c11f44a83dcf90c4cf64c4582664a0cfd5

The workflow copies this harness outside the checkout, then checks out the exact product commit into the original workspace. Normal product workflow definitions are omitted only from this harness commit to avoid triggering unrelated duplicate runs.

The selection contains the 35 skipped methods and 36 methods behind skipped fixture classes that lacked an observed PASS in the attached source matrix. The matrix distinguishes direct product jobs from PR merge-check jobs with the same source tree.

Each independent job uses Python 3.11.18, 3.12.16, or 3.13.18. Preparation installs version-bound, publisher-hash-verified binary dependencies and pinned Lean/source corpora, builds the needed native executables before test imports, and records identities. Python 3.12 must first satisfy the original product crypto lock. No Torch is required.

Success requires exactly the 71 selected method IDs, 71 PASS outcomes, no skipped/error/failed/unexpected outcomes, unchanged source and checked native/source/tool identities, and unchanged installed dependency versions. Dependency-version comparison does not rehash all site-packages after tests.

Raw command logs, test records, identities, resource-stop and final receipts are retained outside the product checkout. Missing final evidence is incomplete, never a pass. The bounded runner stops its owned process groups; it does not claim a security sandbox for escaped descendants.

A successful result qualifies only this cohort on its reported interpreter and dependencies. It does not replace the pending aggregate make check, erase historical failures, attest all Arabic, establish general Python/Lean refinement, promote semantic authority, register the independent Tarkib attachment, merge a release, or promote production weights.

Candidate assets:
- runner.py Git blob: 9f63ec6f593c5a3087fa1e0dba119e35c6e0b1bc
- selection.json Git blob: 1fbcf7e82e37935007b428a609a8eccc81066f31
- source_matrix.json Git blob: a4016ef9c8ec3ad1e470a5a5d3d5a92294077a52
- workflow Git blob: 09ebe0b309807ef16068338a905a8319c9971887

The static review is not an execution result. Only the captured run receipts can establish the outcome.
