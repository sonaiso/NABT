# Aggregate qualification harness — do not merge

This branch runs one source-bound `make -j1 check` on product commit
`ce65a337b333486db427ace3bef9a1866658c917`, tree
`411112c11f44a83dcf90c4cf64c4582664a0cfd5`.

The GitHub check run belongs to the harness commit. The workflow checks out
the exact product in GITHUB_WORKSPACE before executing the unchanged GNUmakefile
entry point. Its child alone receives the explicitly recorded product GITHUB_SHA
needed by ProofLab; neither the parent event nor the GitHub check-run identity is
relabelled.

The normal 25 workflow definitions are absent only from this harness tree to avoid
launching duplicate product suites. They are restored by the exact product checkout.
Never open or merge a PR from this branch. The product branch and its tests are not
modified by the harness.

Reviewed immutable tool blobs:
- monitor: `d3f68a12336222bd5b992788770d2b1b4d054dcb`
- display reporter: `9a10e9f4d8397573434aba8d472cdab6bab36990`
- workflow: `cb68bf92dee2339ec2696fc932664a01a6ce9ece`

The monitor checks source and Python/Lean/Lake identities before and after, preserves
stdout/stderr and the actual make exit, and enforces a 315-minute wall budget,
512 MiB sampled raw-log limit and 256 MiB free-space reserve inside a 360-minute job.
Resource exhaustion, an observer failure, or a missing terminal receipt is INCOMPLETE.
No shell or recipe is overridden; the actual default GNUmakefile includes the product
integration gates. Test SKIP remains SKIP.

Python 3.12.16 and Lean 4.34.1 are used here. The separate product workflows provide
the Python 3.11/3.13 cohorts. The reporter displays the recorded result and bounded
raw-log summaries/tails; it is not an independent verifier. Full records are retained
as a 30-day Actions artifact.

The preceding make5 FAILED/MIXED_SOURCE, the 3c runtime/native assertion failures,
the preparation-harness failure before job creation and the interrupted local
15,814-case attempt remain historical. This is a fresh aggregate execution, not a
retry or replacement of that unknown local comparison. No semantic, release or
neural-weight authority is granted by this branch definition.
