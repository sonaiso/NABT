"""Pinned ALLaM inference for the optional installed checkpoint, never an NTP route.

Keep the original Sanad116 rank-8 residual, head and source features. An
installed full step also feeds the joint readout from the pre-adapter states.
"""

import ctypes as ct
import gzip
import io
import itertools
import json
import unicodedata as uni
from collections import defaultdict
from functools import lru_cache
from hashlib import file_digest, sha256
from pathlib import Path

import numpy as np
import sentencepiece as sp
from scipy.sparse import csr_matrix
from scipy.special import logsumexp

from nabt.alphabet import CARRIERS

from . import sanad116 as policy
from .fiber116_open import _scopes, _uncertain_marks, decode, encode
from .genus_chains import ancestors
from .operations import exact_terms
from .slge15 import spelling

UNIT = 1000000
LABELS = [f"{i:02}" for i in range(1, 16)]
WHY = ["OK", "NONE", "NEGATED", "MENTION", "INCOMPLETE"]
# Training order: five boundary tags, followed by the three clause states.
HEAD_ROWS = [3303, 5046, 2418, 4263, 4254, 11879, 21668, 23738]
pins = json.loads(policy.read_asset("pins.json"))


def sha(path):
    with path.open("rb") as f:
        return file_digest(f, "sha256").hexdigest()


try:
    blas = ct.CDLL("libdnnl.so.3.6")
    gemm = blas.dnnl_gemm_bf16bf16f32
    ptr = ct.c_void_p
    flag = ct.c_char
    dim = ct.c_long
    scale = ct.c_float
    gemm.argtypes = [
        flag,
        flag,
        dim,
        dim,
        dim,
        scale,
        ptr,
        dim,
        ptr,
        dim,
        scale,
        ptr,
        dim,
    ]
except (OSError, AttributeError):
    gemm = None


def bf(x):
    i = np.ascontiguousarray(x, dtype=np.float32).view(np.uint32)
    return ((i + 0x7FFF + ((i >> 16) & 1)) >> 16).astype(np.uint16)


def fp(x):
    return (x.astype(np.uint32) << 16).view(np.float32)


def linear(x, w):
    m, k = x.shape
    n, d = w.shape
    assert (
        k == d
        and x.flags.c_contiguous
        and w.flags.c_contiguous
        and x.dtype == w.dtype == np.uint16
    )
    if gemm is None:
        # Bound temporary FP32 storage on installations without oneDNN.
        xf = fp(x)
        y = np.empty((m, n), np.float32)
        for start in range(0, n, 1024):
            rows = slice(start, start + 1024)
            y[:, rows] = xf @ fp(w[rows]).T
        return y
    y = np.empty((m, n), np.float32)
    err = gemm(
        b"N",
        b"T",
        m,
        n,
        k,
        1.0,
        x.ctypes.data,
        k,
        w.ctypes.data,
        k,
        0.0,
        y.ctypes.data,
        n,
    )
    if err:
        raise RuntimeError("oneDNN gemm " + str(err))
    return y


def rms_norm(x, g):
    return x * (1 / np.sqrt((x * x).mean(axis=-1, keepdims=True) + 1e-5)) * g


def rotate(x, c, s):
    a, b = np.split(x, 2, axis=-1)
    return np.concatenate([c * a - s * b, c * b + s * a], axis=-1)


def attention(q, k, v, bounds):
    result = np.empty_like(v)
    for start, end in itertools.pairwise(bounds):
        a, b, c = [y[start:end].transpose(1, 0, 2) for y in (q, k, v)]
        logits = (a @ b.transpose(0, 2, 1)) * np.float32(128**-0.5)
        t = np.triu_indices(end - start, k=1)
        logits[:, t[0], t[1]] = -np.inf
        u = np.exp(logits - logits.max(-1, keepdims=True))
        u /= u.sum(-1, keepdims=True)
        result[start:end] = (u @ c).transpose(1, 0, 2)
    return result.reshape(len(q), -1)


class _Step6:
    """Read the pinned signed step one tensor at a time, without merging shards."""

    def __init__(self, folder, weights):
        if not folder.is_dir() or folder.is_symlink() or folder.resolve() != folder:
            raise ValueError("Invalid step directory")
        self.folder = folder
        manifest = json.loads(policy.read_asset("step6.json"))
        self.tensors = manifest["tensors"]
        if manifest["base_pins"] != pins or set(self.tensors) != set(weights):
            raise ValueError("Step does not match the installed checkpoint")
        # Catch missing files before running any layers. Each digest is checked
        # on the actual bytes used, including the vocabulary projection.
        for key, spec in self.tensors.items():
            self._path(key + ".bits", spec["size"] // 8)
            if spec["zeros"]:
                self._path(key + ".zero", 4 * spec["zeros"])

    def _path(self, name, size):
        path = self.folder / name
        if (
            path.is_symlink()
            or not path.is_file()
            or path.resolve().parent != self.folder
            or path.stat().st_size != size
        ):
            raise ValueError("Invalid step file " + name)
        return path

    def _read(self, name, size, digest):
        blob = self._path(name, size).read_bytes()
        if sha256(blob).hexdigest() != digest:
            raise ValueError("Step digest mismatch " + name)
        return blob

    def signs(self, key, shape, rows=None):
        spec = self.tensors[key]
        if tuple(spec["shape"]) != shape:
            raise ValueError("Step shape mismatch " + key)
        size = spec["size"] // 8
        raw = self._read(key + ".bits", size, spec["sha256"])
        packed = np.frombuffer(raw, dtype="u1")
        if rows is not None:
            # Select before expanding. Embedding and output tables each have
            # 64,000 rows, often only a handful of which are requested.
            rows = np.asarray(rows)
            packed = packed.reshape(shape[0], -1)[rows]
            shape = (len(rows), shape[1])
        # Bit 1 stores a negative gradient and hence an additive +1 in BF16.
        bits = np.unpackbits(packed, bitorder="little").astype(np.uint16)
        bits <<= 15
        bits ^= np.uint16(0xBF80)
        signs = bits.reshape(shape)
        if spec["zeros"]:
            mask = self._read(key + ".zero", 4 * spec["zeros"], spec["zero_sha256"])
            indices = np.frombuffer(mask, dtype="<u4")
            if rows is None:
                bits[indices] = 0
            else:
                for index in indices:
                    row, col = divmod(int(index), shape[1])
                    signs[rows == row, col] = 0
        return signs, np.float32(spec["step"])


class Checkpoint:
    def __init__(self, folder):
        self.folder = Path(folder)
        self.loaded = {}
        for key, pin in pins.items():
            path = self.folder / key
            if (
                path.is_symlink()
                or path.resolve().parent != self.folder
                or path.stat().st_size != pin["size"]
            ):
                raise ValueError("Unpinned shard path or size")
        for f in ("model.safetensors.index.json", "config.json", "tokenizer.model"):
            if sha(self.folder / f) != pins[f]["sha256"]:
                raise ValueError(f)
        self.weights = json.loads(
            (self.folder / "model.safetensors.index.json").read_bytes()
        )["weight_map"]
        step = self.folder / "step6"
        self.step = (
            _Step6(step, self.weights) if step.exists() or step.is_symlink() else None
        )
        self.sp = sp.SentencePieceProcessor(
            model_file=str(self.folder / "tokenizer.model")
        )

    def get(self, k):
        name = self.weights[k]
        f = self.folder / name
        if name not in self.loaded:
            if (
                not f.exists()
                or f.stat().st_size != pins[name]["size"]
                or sha(f) != pins[name]["sha256"]
            ):
                raise ValueError(name)
            with open(f, "rb") as h:
                length = int.from_bytes(h.read(8), "little")
                self.loaded[name] = (8 + length, json.loads(h.read(length)))
        start, hd = self.loaded[name]
        info = hd[k]
        assert info["dtype"] == "BF16"
        return np.memmap(
            f,
            mode="r",
            dtype="<u2",
            offset=start + info["data_offsets"][0],
            shape=tuple(info["shape"]),
        )

    def tokenize(self, texts):
        flat = []
        keep = []
        bounds = [0]
        words = [0]
        for t in texts:
            if decode(encode(t)) != t:
                raise ValueError("tape")
            terms = chars(t)
            p = self.sp.encode_as_proto(t).pieces
            if not terms or not len(p) or len(p) > 512:
                raise ValueError("empty or long")
            flat.append(1)
            for term in terms:
                a, b = term["utf8_span"]
                # The last SentencePiece overlapping each raw word. Offsets are bytes.
                keep.append(
                    len(flat)
                    + max(i for i, e in enumerate(p) if e.begin < b and e.end > a)
                )
            flat.extend(piece.id for piece in p)
            keep.append(len(flat))
            flat.append(2)
            bounds.append(len(flat))
            words.append(len(keep))
        return np.array(flat), np.array(bounds), np.array(keep), np.array(words)

    def values(self, key, rows=None):
        w = self.get(key)
        result = fp(w if rows is None else w[rows])
        if self.step is not None:
            signs, rate = self.step.signs(key, w.shape, rows)
            result += rate * fp(signs)
        return result

    def project(self, x, key, rows=None):
        w = self.get(key)
        result = linear(x, w if rows is None else w[rows])
        if self.step is not None:
            # Accumulate the correction in FP32. Folding such a small update
            # into the BF16 base weight first would round many updates away.
            signs, rate = self.step.signs(key, w.shape, rows)
            result += rate * linear(x, signs)
        return result

    def forward(self, texts):
        ids, bounds, keep, words = self.tokenize(texts)
        x = self.values("model.embed_tokens.weight", ids)
        pos = np.concatenate([np.arange(n, dtype=np.float32) for n in np.diff(bounds)])
        t = pos[:, None, None] * ((1e6) ** (-np.arange(64, dtype=np.float32) / 64))
        c, s = np.cos(t), np.sin(t)
        for layer in range(32):

            def w(n, layer=layer):
                return f"model.layers.{layer}.{n}.weight"

            r = bf(rms_norm(x, self.values(w("input_layernorm"))))

            def proj(n, r=r, w=w):
                key = w("self_attn." + n + "_proj")
                return self.project(r, key).reshape(len(r), 32, 128)

            q = rotate(proj("q"), c, s)
            k = rotate(proj("k"), c, s)
            o = attention(q, k, proj("v"), bounds)
            del q, k, r
            x += self.project(bf(o), w("self_attn.o_proj"))
            del o
            if layer == 31:
                x = x[keep].copy()
            r = bf(rms_norm(x, self.values(w("post_attention_layernorm"))))
            # Bound workspace even for the whole training batch.
            if layer == 31:
                z = np.empty((len(x), 11008), np.uint16)
            down = w("mlp.down_proj")
            up = w("mlp.up_proj")
            gate = w("mlp.gate_proj")
            for a in range(0, len(r), 2048):
                sl = slice(a, a + 2048)
                g = self.project(r[sl], gate)
                denom = 1 + np.exp(np.clip(-g, -80, 80))
                if self.step is None:
                    g /= denom
                else:
                    # Preserve the full-step training graph's rounding order.
                    g *= 1 / denom
                g *= self.project(r[sl], up)
                tmp = bf(g)
                if layer == 31:
                    z[sl] = tmp
                x[sl] += self.project(tmp, down)
                del g, tmp, denom
            del r, up, gate, down
            if not np.isfinite(x).all():
                raise ValueError(layer)
        result = {
            "x": x,
            "z": z,
            "norm": self.values("model.norm.weight"),
            "words": words,
            "keys": np.array([sha256(t.encode()).hexdigest() for t in texts]),
        }
        if self.step is not None:
            h = bf(rms_norm(x, result["norm"]))
            result["logits"] = self.project(h, "lm_head.weight", HEAD_ROWS)
        return result


def clean(x):
    return "".join(c for c in spelling(x) if not uni.category(c).startswith("M"))


def norm(x):
    return " ".join(clean(x).split())


def bspan(t, l, r):
    return (len(t[:l].encode()), len(t[:r].encode()))


def chars(t):
    if not isinstance(t, str) or not t.strip() or len(t.encode()) > 8192:
        raise ValueError("input")
    tape = encode(t)
    if decode(tape) != t or _uncertain_marks(t) or not _scopes(t)["balanced"]:
        raise ValueError("surface review")
    a = exact_terms(t)
    if len(a) > 128 or any(len(w["surface"]) > 128 for w in a):
        raise ValueError("budget")
    return a


def senses_lexicon():
    parents = []
    base = {}
    words = defaultdict(set)
    for line in policy.read_asset("genera.tsv").decode().splitlines():
        if not line or line.startswith("#"):
            continue
        name, pars, attr, ability, forms = line.split("|")
        if name in base:
            raise ValueError(name)
        base[name] = (attr, ability)
        if pars != "-":
            parents.extend((name, n) for n in pars.split())
        for w in forms.split():
            words[clean(w)].add(name)
    if any(p not in base for _, p in parents):
        raise ValueError("missing parent")
    return base, ancestors(parents, base), dict(words)


BASE, UP, LEX = senses_lexicon()
PREFIXES = (
    "و",
    "ف",
    "ب",
    "ل",
    "ك",
    "وب",
    "وف",
    "وك",
    "ول",
    "فب",
    "فل",
    "لل",
    "وال",
    "بال",
    "فال",
    "كال",
    "ال",
)


def strips(w):
    yield "", w
    for pre in PREFIXES:
        if w.startswith(pre) and len(w) > len(pre) + 1:
            z = w[len(pre) :]
            yield pre, z
            if pre == "لل":
                yield pre, "ال" + z
            if z.startswith("ال") and len(z) > 4:
                yield pre + "ال", z[2:]


@lru_cache(12000)
def senses(w):
    found = set()
    for pre, k in strips(clean(w)):
        if k in LEX:
            found.update(LEX[k])
        if len(k) > 3:
            for sf in (
                "هما",
                "هم",
                "ها",
                "ه",
                "ة",
                "ي",
                "ات",
                "ون",
                "ين",
                "وا",
                "نا",
                "كم",
                "ا",
            ):
                if k.endswith(sf) and len(k) - len(sf) >= 3:
                    found.update(LEX.get(k[: -len(sf)], ()))
    if w.isdecimal():
        found.add("عدد")
    return tuple(sorted(found))


@lru_cache(32000)
def feat(w, mode):
    # Preserve the unaltered tape and use a separate mask backoff for sparse contexts.
    x = {}
    if mode in ("cells", "joint"):
        tape = encode(w)
        unmarked = tuple(
            n if k == "mask" else n - n % 4 if k == "cell" else -n - 1
            for k, n in tape
            if k != "scalar" or (uni.category(chr(n))[0] != "M" and n != 1600)
        )

        def name(s):
            return ",".join(map(str, s))

        for kind, n in tape:
            if kind == "scalar":
                if uni.category(chr(n))[0] != "M":
                    x["u" + str(n)] = 0.26
                continue
            if kind == "cell":
                x["v" + str(n)] = 0.5
            # A mask distributes unit mass over the four possible states.
            for j in range(n, n + 4) if kind == "mask" else (n,):
                x["cv" + str(j)] = 0.08 if kind == "mask" else 0.32
        seq = (200,) + unmarked + (201,)
        x["w" + name(unmarked)] = 1.9
        for k, rate in ((2, 0.29), (3, 0.42), (4, 0.42)):
            for i in range(len(seq) - k + 1):
                x["g" + name(seq[i : i + k])] = rate
        for _, form in strips(clean(w)):
            if len(form) >= 2:
                x[
                    "m"
                    + name(tuple(n if k == "mask" else -n - 1 for k, n in encode(form)))
                ] = 1.1
    # Shrink lexical identities relative to reusable properties. Same scale in ablations.
    x = {k: 0.38 * v for k, v in x.items()}
    if mode in ("genus", "joint"):
        for c in senses(w):
            x["d" + c] = 1.3
            for parent in sorted(UP[c]):
                at, aff = BASE[parent]
                x["p" + at] = 0.52 if parent == c else 0.18
                x["a" + aff] = 0.73 if parent == c else 0.21
    return x


def starts(w):
    # Optional contiguous proclitics, never cut between a base and its marks.
    yield 0
    i = 0
    for n in range(2):
        if i >= len(w) or w[i] not in ("وبفلك" if n == 0 else "بلك"):
            break
        i += 1
        while i < len(w) and uni.category(w[i]).startswith("M"):
            i += 1
        if len(clean(w[i:])) >= 2:
            yield i


def spans(t, terms, maxlen=6):
    words = [e["surface"] for e in terms]
    pos = [e["codepoint_span"] for e in terms]
    for i, w in enumerate(words):
        for cut in starts(w):
            for j in range(i, min(len(words), i + maxlen)):
                if j > i and not t[pos[j - 1][1] : pos[j][0]].isspace():
                    break
                vals = [w[cut:]] + words[i + 1 : j + 1]
                a, b = bspan(t, pos[i][0] + cut, pos[j][1])
                yield a, b, vals, i, j, cut


def features(t, mode, drop=None):
    """Candidate generation cannot see a label, question ID or reference span."""
    terms = chars(t)
    words = [z["surface"] for z in terms]

    def vector(word, index):
        m = mode
        if drop and drop[0] <= index <= drop[1] and mode in ("joint", "genus"):
            m = "cells" if mode == "joint" else "geometry"
        return feat(word, m)

    def mix(d, items, scale, pre=""):
        for k, r in items.items():
            d[pre + k] = d.get(pre + k, 0.0) + scale * r

    for l, r, vals, i, j, off in spans(t, terms):
        n = len(vals)
        v = [vector(w, i + h) for h, w in enumerate(vals)]
        x = {}
        z = {"bias": 1.0, "n" + str(n): 0.95, "prefix" if off else "intact": 0.65}
        for h in v:
            mix(x, h, n ** (-0.76))
        for idx, h in enumerate([v[0], v[-1]]):
            mix(z, h, 0.57, "SE"[idx])
            mix(x, h, 0.23, "LR"[idx])
        for idx, pos in enumerate([i - 1, j + 1]):
            if pos < 0 or pos >= len(words):
                z["edge" + str(idx)] = 0.56
            else:
                h = vector(words[pos], pos)
                mix(z, h, 0.4, "XY"[idx])
                mix(x, h, 0.14, "XY"[idx])
        if i == 0:
            z["initial"] = 0.42
        if j + 1 == len(words):
            z["final"] = 0.42
        if off and mode in ("joint", "cells"):
            z["pe" + str(CARRIERS.index(words[i][0]) * 4)] = 0.65
        if mode in ("joint", "genus"):
            # A relation is a feature of two candidate arguments, never a licensed fact.
            roles = [sorted(k[1:] for k in h if k.startswith("a")) for h in v]
            for u, vv in itertools.pairwise(roles):
                for a in u:
                    for b in vv:
                        x["pair" + a + "/" + b] = 0.28
                        z["pair" + a + "/" + b] = 0.23
            z["known-left"] = 0.57 * bool(roles[0])
            z["known-right"] = 0.57 * bool(roles[-1])
        if not x:
            x = {"length" + str(n): 0.45}
        yield (l, r, i, j), x, z


def matrix(ds, ids, fit=False):
    sv = []
    cols = []
    row = [0]
    for d in ds:
        for f, v in d.items():
            if fit and f not in ids:
                ids[f] = len(ids)
            if f in ids:
                cols.append(ids[f])
                sv.append(v)
        row.append(len(sv))
    return csr_matrix((sv, cols, row), shape=(len(row) - 1, len(ids)))


class Decoder:
    def __init__(self, packet):
        self.packet = packet
        self.mode = packet["mode"]
        self.ids = packet["ids"]
        self.border = packet["border"]
        self.W = np.array(packet["W"], dtype=float) / UNIT
        self.b = np.array(packet["b"], dtype=float) / UNIT
        self.threshold = packet["threshold"] / UNIT

    def raw(self, t, drop=None):
        rows = list(features(t, self.mode, drop))
        if not rows:
            return [], np.empty((0, 15))
        opts, x, z = zip(*rows)
        logits = (
            matrix(x, self.ids) @ self.W + (matrix(z, self.border) @ self.b)[:, None]
        )
        return opts, logits


def forward(x, z, g, p):
    a = (z @ p["A"]) * p["scale"]
    v = x + a @ p["B"]
    inv = 1 / np.sqrt(np.mean(v * v, axis=1, keepdims=True) + 1e-5)
    # Normalize the fixed model-wide gain by a constant folded into the readout.
    gain = g / np.sqrt(np.mean(g * g))
    h = (v * inv) * gain
    return h @ p["head"] + p["bias"], (z, a, v, inv, gain, h)


def design(t):
    terms = chars(t)
    options = list(spans(t, terms))
    n = len(terms) + 1
    a = np.zeros((len(options), 4 * n), "f")
    b = np.zeros(len(options), int)
    c = np.zeros(len(options), int)
    pool = np.zeros(n, "f")
    pool[-1] = 0.55
    pool[:-1] = 0.45 / (n - 1)
    for h, (l, r, w, i, j, cut) in enumerate(options):
        a[h, i] = 1
        a[h, n + j] = 1
        a[h, 2 * n + i : 2 * n + j + 1] = 0.85 / (1 + j - i)
        a[h, 3 * n :] = 0.75 * pool
        b[h] = i
        c[h] = sum(x.isalpha() for x in terms[i]["surface"][:cut])
    return [(v[0], v[1], v[3], v[4]) for v in options], (a, b, c, pool)


def scores(u, d):
    a, b, c, pool = d
    joint = a @ u[:, :72].copy().reshape(len(u), 4, 18).transpose(1, 0, 2).reshape(
        -1, 18
    )
    joint += u[b, c + 72, None] * 0.55
    return joint, pool @ u[:, 75:80]


def array_asset(name):
    with np.load(io.BytesIO(policy.read_asset(name)), allow_pickle=False) as data:
        return dict(data)


def infer(text, terms, focus, folder):
    packet = json.loads(gzip.decompress(policy.read_asset("prior.json.gz")))
    net = Checkpoint(folder)
    raw = net.forward([text])
    if raw["words"].tolist() != [0, len(terms) + 1] or terms != chars(text):
        raise ValueError("Word alignment mismatch")
    u, ctx = forward(raw["x"], fp(raw["z"]), raw["norm"], array_asset("adapted.npz"))
    options, design_matrix = design(text)
    joint, reason = scores(u, design_matrix)
    prior_options, prior = Decoder(packet).raw(text)
    if list(prior_options) != options:
        raise ValueError("Prior span mismatch")
    combined = joint[:, :15] + 0.5 * prior
    # The first release threshold stays identical to the approved checkpoint.
    propose = float(reason[0] - logsumexp(reason[1:])) >= 4.170100688934326
    why = 0 if propose else int(reason[1:].argmax()) + 1

    def candidate(h, k):
        a, b = options[h][:2]
        return {
            "criterion": LABELS[k] if k is not None else None,
            "utf8_span": [a, b],
            "surface": text.encode()[a:b].decode(),
        }

    if propose:
        pick = candidate(*divmod(int(combined.argmax()), 15))
    elif why == 1:
        pick = None
    else:
        pick = candidate(int(joint[:, why + 13].argmax()), None)
    info = {
        "status": "RAN",
        "source": "ALLaM-7B-Instruct-preview",
        "backbone": "STEP6" if net.step is not None else "BASE",
        "layers": 32,
        "rank": 8,
        "reason": WHY[why],
        "proposal": pick,
        "action_authority": "NONE",
    }
    extra = None
    if focus is not None:
        # Keep a topical witness distinct from the evidence qualifying it.
        anchors = [i for i, v in enumerate(options) if v[1] <= focus[0]]
        if anchors:
            h, k = divmod(int(combined[anchors].argmax()), 15)
            info["topic_for_review"] = candidate(anchors[h], k)
        projection = array_asset("projection.npz")
        vector = policy.neural_features(np, ctx[-1], focus, terms)
        extra = vector @ projection["W"] + projection["B"]
        if not np.isfinite(extra).all():
            raise ValueError("Nonfinite contrast score")
    if net.step is not None:
        from .counsel6 import merge, prepare

        if focus is None or extra is None:
            raise ValueError("Missing scope")
        info["step6_sha256"] = policy.PINS["step6.json"]
        params = json.loads(policy.read_asset("contrast.json"))
        calibration = json.loads(policy.read_asset("calibration6.json"))
        unit = params["unit"]
        surface = policy.logits(policy.sparse(text, terms, encode), params)
        dense = params["neural_multiplier"] * np.rint(extra * unit) / unit
        current = prepare(
            text,
            terms,
            focus,
            options,
            combined,
            np.asarray(surface) / unit,
            dense,
            raw["x"],
            raw["norm"],
            array_asset("joint6.npz"),
            np,
        )
        if current is None:
            raise ValueError("Cue could not be bound")
        old_topic, old_state = None, None
        # Preserve the approved span when there is no explicit relation anchor.
        if not current["linked"] or current["meaning"]["relation"] not in (
            "QUANTITY",
            "ORDER",
            "ANALOGY",
        ):
            net.step = None
            frozen = net.forward([text])
            u0, ctx0 = forward(
                frozen["x"], fp(frozen["z"]), frozen["norm"], array_asset("adapted.npz")
            )
            scores0, _ = scores(u0, design_matrix)
            rank0 = scores0[:, :15] + 0.5 * prior
            if not anchors:
                raise ValueError("Missing original span")
            h0, k0 = divmod(int(rank0[anchors].argmax()), 15)
            old_topic = candidate(anchors[h0], k0)
            v0 = policy.neural_features(np, ctx0[-1], focus, terms)
            dense = v0 @ projection["W"] + projection["B"]
            if not np.isfinite(dense).all():
                raise ValueError("Invalid base score")
            params = json.loads(policy.read_asset("contrast.json"))
            surface = policy.logits(policy.sparse(text, terms, encode), params)
            old_state = policy.state(
                [
                    a + params["neural_multiplier"] * round(float(b) * params["unit"])
                    for a, b in zip(surface, dense, strict=True)
                ]
            )
        info["scope6"] = merge(current, old_topic, old_state, calibration, np)
        info["base_replayed"] = old_state is not None
    return info, extra
