# A116 import identity repair preparation — do not merge this branch

This isolated branch runs one preparation job for product commit
`3c269706fd8e51a63a2e2cfdd549b654db337b00`, tree
`2691caf44afe50bbb01d044dd34703fcdb2dcdc9`.

The product's 25 ordinary workflow files are absent from this harness tree solely
to avoid triggering duplicate product jobs. The workflow first saves its reviewed
preparation inputs outside the workspace, then checks out the exact product into
the original workspace root. That checkout restores all normal product source
bytes before any candidate edits.

The preparator retains the historical A116 import record, D30 v10 migration and
dependency freeze v15. It repairs the current test through the existing exact
D30 predecessor mapping, adds counterexamples, and prepares a source-identity
successor and freeze v16. The original failed native-gateway log remains failed.

Only four existing product files may change and six evidence files may be added.
The exporter binds candidate bytes and modes before and after the selected tests,
requires both the test process and raw-log writer to succeed, and checks the new
dependency inventory. Failed and partial candidates remain UNQUALIFIED and their
available bytes are retained for diagnosis.

A successful preparation is not release qualification. It does not attest a new
product commit, complete Python/Lean refinement, universal Arabic coverage,
external truth, live witness-ledger admission, or a semantic/neural promotion.
The exported files must be independently reviewed and published to the authorized
product branch before fresh product CI and the aggregate release gate can qualify
that successor. Existing failures and skipped tests remain separate evidence.

Do not open or merge a pull request from this harness branch.

Preparation attempt history:
- Harness commit `29937a57e657237830c3363c6a1987f444945390`,
  [run 53216618311](https://github.com/sonaiso/NABT/actions/runs/53216618311),
  failed before any job was instantiated (zero jobs). No builder or tests ran.
  Review found unsupported `runner.temp` expressions in job-level `env`.
  The successor initializes these paths from `RUNNER_TEMP` inside a runner
  step and retains the failed attempt as historical evidence.
