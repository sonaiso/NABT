"""Compare the independently evaluated Lean suffix vector against Python's forward DP."""
import sys
from nabt.cognitive_fde.joint_coverage import coverage
expected=[(r["cells"],r["wasl"],r["waqf"]) for r in coverage()["lengths"]]
actual=[tuple(map(int,line.strip().split(","))) for line in sys.stdin if line.strip()]
if actual!=expected:
    raise SystemExit(f"joint count mismatch: {actual!r} != {expected!r}")
print("PASS exact 1..5 cell count comparison (Lean suffix DP / Python forward DP)")
