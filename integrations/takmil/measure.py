"""Developer measurements from installed data. No user text, training or deployment."""
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]


def run():
    sys.path[:0] = [str(ROOT), str(ROOT / "src")]
    from tools.grammar_catalog import ntp, gateway_routes
    from tools.grammar_catalog.document116 import takmil
    db = takmil._load()
    readings, spellings, scored, usage = (Counter() for _ in range(4))
    for word, entry in db["forms"].items():
        strict = ntp._recursive_observation({"text": word})
        spellings[strict["status"]] += 1
        for mode, form in entry["modes"].items():
            p = {"text": word, "mode": mode, "left": form["left"]}
            result = gateway_routes.execute("ntp", ntp.request("takmil.evaluate", p)["payload"])
            owner = result["owner_result"]
            readings[owner["status"]] += 1
            obs = result.get("takmil_observation", {})
            scored[obs.get("status", "NO_OBSERVATION")] += 1
            if obs.get("status") == "PROPOSED" and not (
                obs["cells"] == obs["restored"] == form["cells"] and
                obs["authority"] == "NONE" and not result["neural_selection_permitted"]
            ):
                raise ValueError("Neural authority or carrier drift")
    for f in db["usage"]:
        req = {k: f[k] for k in ("text", "authority", "scene")}
        a, = [r for r in takmil.evaluate(req)["applications"]
              if (r["source"], r["goal"]) == (f["source"], f["goal"])]
        usage[a["status"]] += 1
    return dict(schema="nabt.takmil.measure.v1", owner=readings, direct_text_observer=spellings,
                packed_observer=scored, applications=usage, registry_sha256=takmil.PIN,
                counts_are_accuracy=False, mode="DEVELOPER_REPLAY", raw_input_retained=False)


if __name__ == "__main__":
    print(json.dumps(run(), sort_keys=True))
