"""NTP-only adapter to installed A116/FDE bounded owner and optional head."""
import json
from hashlib import sha256
from pathlib import Path
from nabt.cognitive_fde.joint_coverage import evaluate as exact, validate, PREMISES
from tools.lexical_training.train_a116_joint_missing import forward

MODEL = Path(__file__).resolve().parent.parent / "lexical_training/data/a116_joint_missing_v1.json"
MODEL_SHA256 = "d0f41554b06030eecc9b469a28a2f503977f45fa71b67eace56bab395d6ebcda"

def evaluate(payload):
    p = validate(payload)
    owner = exact(p)
    try:
        raw = MODEL.read_bytes()
        if sha256(raw).hexdigest() != MODEL_SHA256:
            raise ValueError("model integrity")
        m = json.loads(raw)
        if m["input_order"] != list(PREMISES) or m["authority"] != "PROPOSAL_ONLY":
            raise ValueError("model contract")
        probabilities=forward(m["weights"], [int(k not in p["withdraw"]) for k in PREMISES])
        proposal=sorted(k for k,v in zip(PREMISES,probabilities) if v>=0.5)
        matching=proposal in owner["minimal_missing_on_declared_support"]
        observation={"status":"CONFORMS_TO_EXACT_FDE" if matching else "REJECTED_BY_EXACT_FDE",
                     "model_sha256":MODEL_SHA256,"proposed_missing":proposal,
                     "exact_fde_agreement":matching,"authority":"PROPOSAL_ONLY"}
    except (OSError, ValueError, KeyError, TypeError):
        observation={"status":"MODEL_UNAVAILABLE_OR_INVALID","authority":"NONE"}
    return dict(owner, neural_observation=observation)
