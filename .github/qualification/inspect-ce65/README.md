# Recorded benchmark inspection — never merge this harness branch

This workflow only downloads and reads the already-produced artifact
`18433049764` from run `53218252857`, product
`ce65a337b333486db427ace3bef9a1866658c917` / tree
`411112c11f44a83dcf90c4cf64c4582664a0cfd5`.
The ZIP is pinned to 3,534,919 bytes and SHA-256
`2649dc613998f12e3218b2a87bf7259fa7a16663127b5956a5912cff8ac4a5cf`.

There is no product checkout, import, build, benchmark replay, training or model
promotion. The purpose is to inspect the original actual/expected checks in L26,
M07/M08/M10/H06/N01–N06 and every other FAIL or UNMEASURED row. The raw JSON,
complete selected rows, ZIP inventory, source metadata and report are retained.
The bounded log view is labelled as a projection and preserves all case checks;
missing values are distinct from null/false. An oversized display fails visibly.

Reviewed inspector blob: `b1cf851afd01ee7fa4758e090bba585b2ef74827`.
Reviewed workflow blob: `683b7033f8d603ff131ec8a34523a3194b956ee2`.
The workflow verifies the embedded inspector bytes, uses GitHub GET operations
only, and has contents:read/actions:read permissions. Download stderr is suppressed
to avoid exposing transient redirect credentials. Archive member names, types,
sizes, CRC reads, raw ZIP digest and benchmark row denominators are checked.

This branch replaces the 25 normal workflow definitions only in its own tree, to
avoid rerunning product suites. No PR should be opened or merged from this branch.
The product branch, existing qualification runs and original diagnostic results
are unchanged. Even a successful inspection has `qualification_granted=false`.
