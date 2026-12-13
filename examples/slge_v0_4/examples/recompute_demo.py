from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from process_runtime import ProcessEngine, Scope, default_operations

scope = Scope("engineering", "pilot", "actual", "v1", "UTC", "amman", "building-A")
engine = ProcessEngine()

for operation in default_operations():
    engine.register(operation)

engine.register_evidence("survey-v1", "sha256:survey-v1")
engine.register_evidence("design-v1", "sha256:design-v1")

engine.add_source("length", 12, "Int", scope, ("survey-v1",))
engine.add_source("width", 8, "Int", scope, ("design-v1",))
engine.add_operation("floor-area", "math.multiply",
                     {"left": "length", "right": "width"}, scope)

engine.recompute_all()
print("initial:", engine.nodes["floor-area"].value)

engine.register_evidence("survey-v2", "sha256:survey-v2")
engine.revise_source("length", 15, ("survey-v2",))
print("after revised survey:", engine.nodes["floor-area"].value)
print("trace:", engine.nodes["floor-area"].trace)

engine.revoke_evidence("design-v1", "design witness withdrawn")
print("after witness withdrawal:", engine.nodes["floor-area"].status,
      engine.nodes["floor-area"].error)
