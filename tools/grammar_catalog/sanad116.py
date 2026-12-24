"""Integer surface channel and frozen representation contract for the Sanad review."""

import re
import unicodedata
from collections import Counter
from hashlib import sha256
from pathlib import Path

LABELS3 = ("SUFFICIENT", "INCOMPLETE", "BLOCKED")
# Shared feature families, not votes. The sign and magnitude of each vote are learned.
FAMILIES = {
    "epistemic": "يعرف نعرف علم يعلم وضح يتضح يدر حسم مجهول مجهولة ندري غامض غامضة التباس شك شكك نجهل تأكد نتحقق تحقق يثبت ثبت يفصل تحقق زال تبين يبين يحدد يدري استبان يذكر ورد نتحقق معلق نعلم بيان معلوم اتضح ننتظر نعرف",
    "question": "هل إذا أم ما مدى إن أي بين ربما قيد بانتظار رهن علم محتمل يحتمل",
    "neg": "لم لا لن دون خلو خلا خال خالية يمتنع ليس ليست غير عدم انعدام غياب انتفى انتفاء أبدا",
    "obstacle": "مانع حظر منع اعتراض عطل معطل عائق تعارض استثناء إيقاف قائم سريان توقف يمنع رفض معارضة خالف نقص تلف حجب حجر نقض",
    "failure": "انتهى سقط فشل أخفق انقطع تجاوز انقضى بطل ألغى ملغى ملغاة متأخر متأخرة منتهية مردود معيب رد فقد انقضاء تلف غاب",
    "validity": "ساري سارية صحيح صحيحة نافذ نافذة صالح صالحة كامل كاملة مقبول مقبولة مؤكد مؤرخة مطابقة سليم سليمة مطابق معتمد ثبت صدق اكتمال استوفى استوفى اكتمل مستوفى حضر أجاز نجح",
    "document": "دليل قرينة سجل وثيقة شهادة محضر ورقة توقيع نص ملف تقرير",
    "removal": "رفع زال أزيل زوال سحب انقضى أسقط سقط رفعه انحسر فك انتهى استبعد تخطى زالت",
}
FAMILIES = {k: frozenset(v.split()) for k, v in FAMILIES.items()}


def segment(text):
    # Version 1 only covers postposed context, never claims scope across a quotation.
    level = 0
    seps = []
    for i, c in enumerate(text):
        if c == '"':
            return None
        if c == "«":
            level += 1
        if c == "»":
            level -= 1
        if level < 0:
            return None
        if not level and c in "،,؛;":
            seps.append(i)
    if level or len(seps) != 1:
        return None
    a = seps[0] + 1
    while a < len(text) and text[a].isspace():
        a += 1
    b = len(text.rstrip(" \r\n.؟!"))
    left = text[: a - 1].rstrip("،,؛; \t\n")
    if not left or b <= a or re.search(r"[.؟!\n]", text[:b]):
        return None
    return len(text[:a].encode()), len(text[:b].encode())


def clean_word(w):
    return "".join(
        c
        for c in unicodedata.normalize("NFC", w)
        if not unicodedata.category(c).startswith("M") and c != "ـ"
    )


def word_tags(w):
    roots = {w}
    for p in ("ال", "و", "ف", "وال", "بال", "ب", "لل"):
        if w.startswith(p) and len(w) > len(p) + 1:
            roots.add(w[len(p) :])
    for r in roots.copy():
        if len(r) >= 4 and r.endswith(("ه", "ت", "ة")):
            roots.add(r[:-1])
    return [k for k, v in FAMILIES.items() if roots & v]


def sparse(text, terms, encoder):
    focus = segment(text)
    if focus is None:
        return {}
    base = [clean_word(t["surface"]) for t in terms if t["utf8_span"][1] <= focus[0]]
    words = [clean_word(t["surface"]) for t in terms if t["utf8_span"][0] >= focus[0]]
    if not 2 <= len(words) <= 15 or len(base) < 2:
        return {}
    feats = Counter()
    cats = []
    for i, w in enumerate(words):
        feats["w/" + w] += 5
        if i < 2:
            feats["begin/" + w] += 2
        key = [str(n // 4 if k != "scalar" else -1 - n) for k, n in encoder(w)]
        key = ["^"] + key + ["$"]
        for size in (2, 3, 4):
            for j in range(len(key) - size + 1):
                feats["cv/" + ",".join(key[j : j + size])] += 1
        tags = word_tags(w)
        for tag in tags:
            feats["t/" + tag] += 6
            if i < 2:
                feats["early/" + tag] += 2
            for old in cats[-3:]:
                feats["pair/" + old + "/" + tag] += 4
        cats.extend(tags)
    for i, w in enumerate(words[:-1]):
        feats["bigram/" + w + "/" + words[i + 1]] += 3
    for b in {tag for w in base for tag in word_tags(w)}:
        for c in set(cats):
            feats["scope/" + b + "/" + c] += 2
    return dict(feats)


def logits(feats, params):
    return [
        params["bias"][i]
        + sum(v * params["weights"].get(k, (0, 0, 0))[i] for k, v in feats.items())
        for i in range(3)
    ]


def state(values):
    return (
        LABELS3[values.index(max(values))]
        if values.count(max(values)) == 1
        else "DEFER_TIE"
    )


def neural_features(np, h, focus, terms):
    # Read the adapting layer after the rank-eight update, using the frozen final normalization.
    ids = [i for i, t in enumerate(terms) if t["utf8_span"][0] >= focus[0]]
    a = h[ids].astype("float64")

    def unit(x):
        return x / max(float(np.linalg.norm(x)), 1e-8)

    return np.concatenate(
        [unit(a.mean(0)), unit(a[0]), unit(a[-1]), unit(h[-1].astype("float64"))]
    )


# Installed artifacts only. No request parameter selects a path or supplies a premise.

DATA = Path(__file__).resolve().parent / "data" / "sanad116"
CHECKPOINT = Path(__file__).resolve().parents[2] / "artifacts/local/sanad116"
PINS = {
    "adapted.npz": "7c6d15c48d4e1fde24324a24573d9b67ad914aff82fb5e5f7af3ee8b66b02f32",
    "contrast.json": "d58d4db76447af01c5263603c8e7d944fc31f1c4caa634bdc21e6dbe1be85d7a",
    "genera.tsv": "0e52266adad4a28f867a47c93d8cb2edea510d778aee48b7e4ccb6e4f6895c4b",
    "pins.json": "fd78874b83dffe988e48ffd946d30b0765898c9cd6296c360ba923daf25abbcd",
    "prior.json.gz": "1046316b5288aed513fe1e202e742f3c3e889845f6e9f5777af97abc88afc278",
    "projection_safe.npz": "b832780dcf8c1ac2766315426c3ef68647820f99285b65b3466e9cf6c51f18cf",
    "projection.npz": "c6c2e0be430fae52db4dcf11aed9929621e0e06cf009698226f13cb70d3c02c4",
}


def read_asset(name):
    path = DATA / name
    if (
        DATA.is_symlink()
        or path.is_symlink()
        or path.resolve().parent != DATA
        or path.stat().st_size > 4_000_000
    ):
        raise ValueError("Bad model path")
    blob = path.read_bytes()
    if sha256(blob).hexdigest() != PINS[name]:
        raise ValueError("Model digest mismatch")
    return blob


def guarded_state(incumbent, candidate):
    """Within the two-head path, a SUFFICIENT proposal must have both votes."""
    if candidate == "SUFFICIENT":
        return incumbent
    return candidate


def hybrid_state(cpu, deep, params):
    return state([
        s + params["neural_multiplier"] * round(float(t) * params["unit"])
        for s, t in zip(cpu, deep, strict=True)
    ])


def review(text, terms):
    import json

    from .fiber116_open import encode

    base = {
        "schema": "nabt.sanad116.review.v1",
        "authority": "NONE",
        "chosen": None,
        "source_sha256": sha256(text.encode()).hexdigest(),
        "licensed": False,
        "application": "PENDING",
        "coverage": "ONE_POSTPOSED_CLAUSE",
        "predicted_state": None,
        "model_sha256": PINS["contrast.json"],
    }
    if not terms or len(terms) > 128 or any(len(t["surface"]) > 128 for t in terms):
        return dict(base, status="DEFER", reason="SOURCE_LIMIT")
    try:
        params = json.loads(read_asset("contrast.json"))
        f = sparse(text, terms, encode)
        focus = segment(text) if f else None
        if not focus:
            return dict(base, status="DEFER", reason="OUTSIDE_CONTRAST_SCOPE")
        start, end = focus
        tail = text.encode()[start:end].decode()
        if (
            tail.startswith(("«", "“", "‘", "هل ", "أين ", "متى "))
            or any(c in text for c in "؟?")
            or not all(
                re.search(r"[ء-غف-ي]", s)
                for s in (text.encode()[:start].decode(), tail)
            )
        ):
            return dict(base, status="DEFER", reason="SCOPE_REVIEW")
        base["qualifier"] = {
            "utf8_span": list(focus),
            "surface": text.encode()[start:end].decode(),
        }
        cpu = logits(f, params)
        base["surface_state"] = state(cpu)
    except (ValueError, OSError):
        return dict(base, status="DEFER", reason="MODEL_UNAVAILABLE")

    # Server installation is distinct from a client request and from semantic authority.
    deep = None
    neural = {"status": "CHECKPOINT_NOT_INSTALLED"}
    if CHECKPOINT.exists() or CHECKPOINT.is_symlink():
        try:
            if CHECKPOINT.resolve() != CHECKPOINT or not CHECKPOINT.is_dir():
                raise ValueError("Invalid ALLaM directory")
            from .sanad_allam import infer

            neural, deep = infer(text, terms, focus, CHECKPOINT)
        except ImportError:
            neural = {"status": "DEPENDENCY_UNAVAILABLE"}
        except (MemoryError, OverflowError):
            neural = {"status": "RESOURCE_LIMIT"}
        except (ValueError, OSError, IndexError, RuntimeError, KeyError, StopIteration):
            neural = {"status": "CHECKPOINT_UNAVAILABLE"}
    neural["adapter_sha256"] = PINS["adapted.npz"]
    neural["incumbent_sha256"] = PINS["projection.npz"]
    neural["refit_sha256"] = PINS["projection_safe.npz"]
    neural["contrast_sha256"] = (
        neural["refit_sha256"] if neural.get("refit_status") == "RAN"
        else neural["incumbent_sha256"]
    )
    base["allam"] = neural
    prediction = base["surface_state"]
    if deep is not None:
        incumbent = hybrid_state(cpu, deep[0], params)
        candidate = hybrid_state(cpu, deep[1], params) if deep[1] is not None else None
        prediction = incumbent if candidate is None else guarded_state(incumbent, candidate)
        neural.update(
            incumbent_state=incumbent,
            candidate_state=candidate,
            guard_applied=(candidate is not None and prediction != candidate),
        )
    return dict(
        base,
        status="REVIEW_ONLY" if prediction != "DEFER_TIE" else "DEFER",
        predicted_state=prediction,
        disagreement=(prediction != base["surface_state"])
        if deep is not None
        else None,
        channel="ALLAM_CV116" if deep is not None else "CV116",
        evidence_conclusion=None,
    )
