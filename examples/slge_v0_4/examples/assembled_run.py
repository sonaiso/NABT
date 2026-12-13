from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from assembly import SLGEAssembly
from process_runtime import Scope

source = (ROOT / "example.slge").read_text(encoding="utf-8")
result = SLGEAssembly(Scope("demo", "fixture", "actual", "v0.3")).compile_and_run(
    source, {"x": 3, "y": 4}
)
print({
    "result": result.result,
    "compiled_output_node": result.output_node,
    "graph_node_count": len(result.graph["nodes"]),
    "control_trace": result.control_trace,
})
