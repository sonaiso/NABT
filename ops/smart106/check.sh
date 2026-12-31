#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
export LEAN_PATH="$temp"
lean -DwarningAsError=true -o "$temp/Journal.olean" Journal.lean
lean -DwarningAsError=true -o "$temp/Equivalence.olean" Equivalence.lean
{
  echo "import Equivalence"
  awk '/^theorem /{print "#print axioms Nabt.Smart106." $2}' Journal.lean Equivalence.lean
} > "$temp/Audit.lean"
lean -DwarningAsError=true "$temp/Audit.lean" > "$temp/check.log"
cat "$temp/check.log"
if grep -q 'sorryAx' "$temp/check.log"; then exit 1; fi
test "$(grep -c '^#print axioms ' "$temp/Audit.lean")" = "$(grep -c '^.Nabt.Smart106.' "$temp/check.log")"
