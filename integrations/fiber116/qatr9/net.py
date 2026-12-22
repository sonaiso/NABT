"""Optional regeneration inside the prior Scope116 workspace with its private ALLaM checkpoint."""

import hashlib, json, os, tempfile
from pathlib import Path
import numpy as np
from engine import Updated, run

D = Path(__file__).resolve().parent


def unit(x):
    return x / np.maximum(np.linalg.norm(x, axis=-1, keepdims=True), 1e-8)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main():
    src = [D / (k + ".json") for k in ["train", "diagnosis", "holdout"]]
    assert (
        digest(src[-1])
        == "834a5509169139a7344fb3365082dc62f35f5bfe84b680c59357442c8fc1e605"
    )
    texts = [r["base"] + "،" for f in src for r in json.loads(f.read_text())]
    assert len(texts) == len(set(texts)) == 116
    step = Path(os.environ["WORK6"]) / "step"
    model = Updated(Path("exp"), step)
    with tempfile.TemporaryDirectory() as temp:
        path = Path(temp) / "fresh.npz"
        run(model, texts, path)
        with np.load(path) as z:
            assert list(z["keys"]) == [
                hashlib.sha256(t.encode()).hexdigest() for t in texts
            ]
            h = unit(z["x"] * z["norm"])
            X = unit(
                np.stack(
                    [
                        np.r_[unit(h[a : b - 1].mean(0)), h[b - 2]]
                        for a, b in zip(z["words"][:-1], z["words"][1:])
                    ]
                )
            ).astype(float)
        kernel = X @ X[:64].T
        output = dict(
            inputs=[digest(p) for p in src],
            manifest=digest(step / "manifest.json"),
            gram=kernel.round(10).tolist(),
        )
        (D / "gram.json").write_text(json.dumps(output, separators=(",", ":")) + "\n")


if __name__ == "__main__":
    main()
