"""Fixed, bounded external annotation transport; no acquisition or linguistic license."""
from fractions import Fraction
from hashlib import sha256, file_digest
from io import BytesIO
import json
from pathlib import Path
import re
import subprocess
import wave

from nabt.alphabet import parse_word
from .document116.takmil import sound

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "src/nabt/data/acoustic/altamimi_v1"
NATIVE = ROOT / "formal/.lake/build/bin/acousticAlignmentProbe"
SCHEMA = "nabt.acoustic-alignment.request.v1"
WITNESS = "altamimi.ballash.01"
REVISION = "f7b28674adf35f6dc73d4d0e00a496f9ac3a181d"
MANIFEST_HASH = "bf694a206e8f0fcfbc5ea346ffd05bee01fe72c9756b1af594007bd0dec27196"
SCALE = 10**17
LABELS = {"b": [["C", 1]], "a": [["V", 0, 1]], "ll": [["C", 22], ["C", 22]], "sh": [["C", 12]]}


def validate(p):
    if (type(p) is not dict or not {"schema", "witness_id", "source_revision"} <= p.keys()
            or set(p) - {"schema", "witness_id", "source_revision", "withdraw"}
            or p["schema"] != SCHEMA or p["witness_id"] != WITNESS
            or type(p["source_revision"]) is not str
            or re.fullmatch(r"[0-9a-f]{40}", p["source_revision"]) is None
            or type(p.get("withdraw", [])) is not list
            or p.get("withdraw", []) not in ([], [WITNESS])):
        raise ValueError("Expected the fixed acoustic witness and optional exact withdrawal")


def _read(path, digest):
    if path.is_symlink() or not path.is_file() or path.stat().st_size > 100000:
        raise ValueError("Missing or unbounded installed witness")
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError("Installed witness integrity failure")
    return data


def _tick(value):
    n = Fraction(value) * SCALE
    if n.denominator != 1 or n < 0:
        raise ValueError("Unrepresentable annotation time")
    return int(n)


def _grid(raw):
    # Strict subset for this immutable source, not a general Praat reader.
    lines = [line.strip() for line in raw.decode("utf-8").splitlines() if line.strip()]
    def pop(expected=None):
        value = lines.pop(0)
        if expected is not None and value != expected:
            raise ValueError("Unexpected TextGrid structure")
        return value
    def field(name):
        value = pop()
        if not value.startswith(name + " = "):
            raise ValueError("Missing TextGrid field")
        return value[len(name)+3:]
    def quoted(name):
        value = field(name)
        if not re.fullmatch(r'"[A-Za-z0-9]*"', value):
            raise ValueError("Unexpected TextGrid label")
        return value[1:-1]
    pop('File type = "ooTextFile"')
    pop('Object class = "TextGrid"')
    if _tick(field("xmin")) != 0:
        raise ValueError("Nonzero origin")
    end = _tick(field("xmax"))
    pop("tiers? <exists>")
    pop("size = 3")
    pop("item []:")
    tiers = {}
    for j, name in enumerate(("Word", "CVPhonemes", "phoneme"), 1):
        pop(f"item [{j}]:")
        pop('class = "IntervalTier"')
        pop(f'name = "{name}"')
        if _tick(field("xmin")) != 0 or _tick(field("xmax")) != end:
            raise ValueError("Tier extent mismatch")
        n = 3 if j == 1 else 7
        pop(f"intervals: size = {n}")
        rows, cursor = [], 0
        for i in range(1, n+1):
            pop(f"intervals [{i}]:")
            a, b, label = _tick(field("xmin")), _tick(field("xmax")), quoted("text")
            if a != cursor or not a < b <= end:
                raise ValueError("Broken interval coverage")
            rows.append((a, b, label))
            cursor = b
        if cursor != end or rows[0][2] or rows[-1][2] or any(not x[2] for x in rows[1:-1]):
            raise ValueError("Incomplete tier")
        tiers[name] = rows[1:-1]
    if lines:
        raise ValueError("Unexpected trailing data")
    return end, tiers


def _source():
    manifest = json.loads(_read(SOURCE / "manifest.json", MANIFEST_HASH))
    audio = _read(SOURCE / manifest["audio_file"], manifest["audio_sha256"])
    grid = _read(SOURCE / manifest["annotation_file"], manifest["annotation_sha256"])
    with wave.open(BytesIO(audio)) as wav:
        rate, frames = wav.getframerate(), wav.getnframes()
        if (wav.getnchannels(), wav.getsampwidth(), wav.getcomptype()) != (1, 2, "NONE"):
            raise ValueError("Unexpected recording encoding")
        pcm = wav.readframes(frames)
    if len(pcm) != 2*frames:
        raise ValueError("Truncated waveform")
    end, tiers = _grid(grid)
    start, stop, word = tiers["Word"][0]
    phones, cv = tiers["phoneme"], tiers["CVPhonemes"]
    if (word != manifest["word_label"] or phones[0][0] != start or phones[-1][1] != stop
            or [x[:2] for x in phones] != [x[:2] for x in cv]
            or [x[2] for x in cv] != ["C1", "V1", "CC2", "V2", "C3"]
            or not 0 <= frames*SCALE-end*rate <= SCALE):
        raise ValueError("Source alignment discrepancy")
    groups, sample_windows = [], []
    for a, b, label in phones:
        groups.append(dict(label=label, start=a, stop=b, material=LABELS[label]))
        lo, hi = a*rate//SCALE, b*rate//SCALE
        if not 0 <= lo < hi <= frames:
            raise ValueError("Empty waveform interval")
        sample_windows.append(dict(start_frame=lo, stop_frame=hi, frame_count=hi-lo,
                                   pcm_sha256=sha256(pcm[2*lo:2*hi]).hexdigest()))
    cells = list(parse_word(manifest["controlled_a116"]))
    w = dict(source_id=WITNESS, revision=REVISION, audio_sha256=manifest["audio_sha256"],
             annotation_sha256=manifest["annotation_sha256"], time_scale=SCALE,
             sample_rate=rate, frames=frames, source_end=end, occurrence_start=start,
             occurrence_stop=stop, cells=cells, groups=groups)
    return manifest, w, sample_windows


def _native():
    if NATIVE.is_symlink() or not NATIVE.is_file():
        raise OSError("Native acoustic probe absent")
    with NATIVE.open("rb") as f:
        before = file_digest(f, "sha256").hexdigest()
    run = subprocess.run([str(NATIVE)], capture_output=True, timeout=20, check=True)
    with NATIVE.open("rb") as f:
        after = file_digest(f, "sha256").hexdigest()
    if len(run.stdout) > 65536 or after != before:
        raise ValueError("Native executable changed or oversized response")
    result = json.loads(run.stdout)
    if (set(result) != {"present", "withdrawn", "altered_time_rejected", "altered_quantity_rejected"}
            or result["withdrawn"] is not None or result["altered_time_rejected"] is not True
            or result["altered_quantity_rejected"] is not True):
        raise ValueError("Native lifecycle mismatch")
    return result["present"], before


def _wire_exact(value):
    """Canonical decimal strings for ticks/scale; no IEEE-754 truncation.
    Keep normal indices, cell IDs and sample counts as bounded JSON integers."""
    if isinstance(value, list):
        return [_wire_exact(x) for x in value]
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in {"time_scale", "source_end", "occurrence_start", "occurrence_stop", "start", "stop"}:
                out[k] = str(v)
            elif k == "boundaries":
                out[k] = [None if tick is None else str(tick) for tick in v]
            else:
                out[k] = _wire_exact(v)
        return out
    return value


def evaluate(p):
    validate(p)
    base = dict(schema="nabt.acoustic-alignment.result.v1", witness_id=WITNESS,
                source_revision=REVISION, authority="NONE", status="DEFER",
                material_transport_verified=False, independent_annotation_bound=False,
                exact_syllable_time_complete=False, phonetic_license=False,
                morphological_license=False, general_arabic_complete=False)
    if p["source_revision"] != REVISION:
        return dict(base, reason="STALE_SOURCE_REVISION")
    if p.get("withdraw"):
        return dict(base, reason="WITNESS_WITHDRAWN")
    try:
        manifest, w, windows = _source()
    except (OSError, ValueError, KeyError, IndexError, wave.Error, EOFError):
        return dict(base, reason="SOURCE_INTEGRITY_OR_FORMAT")
    try:
        native, native_hash = _native()
    except (OSError, ValueError, subprocess.SubprocessError, TypeError):
        return dict(base, reason="NATIVE_UNAVAILABLE_OR_INVALID")
    shape = sound(w["cells"], "waqf")
    if shape.get("status") != "SOUND_SHAPE_ONLY":
        return dict(base, reason="CELL_PARTITION_MISMATCH")
    parts = [w["cells"][a:b] for a, b in shape["cell_spans"]]
    flat = [t for g in w["groups"] for t in g["material"]]
    if not isinstance(native, dict) or set(native) != {"witness", "parts", "material", "boundaries"}:
        return dict(base, reason="NATIVE_RECEIPT_SCHEMA")
    # Fixed source has exactly two 3-slot symbolic syllables; no independent syllable tier.
    expected = dict(witness=w, parts=parts, material=[flat[:3], flat[3:]],
                    boundaries=[w["occurrence_start"], None, w["occurrence_stop"]])
    if json.dumps(native, sort_keys=True) != json.dumps(expected, sort_keys=True):
        return dict(base, reason="NATIVE_RUNTIME_DIVERGENCE")
    return dict(base, authority="SCOPED_ANNOTATION_TRANSPORT_ONLY",
                reason="INDEPENDENT_SYLLABLE_BOUNDARY_UNOBSERVED",
                material_transport_verified=True, independent_annotation_bound=True,
                receipt=_wire_exact(native), waveform_sample_windows=windows,
                native_sha256=native_hash, source_provenance=_wire_exact(manifest),
                time_wire="CANONICAL_DECIMAL_INTEGER_STRINGS",
                symbolic_shapes=shape["shapes"], source_phone_intervals=len(w["groups"]),
                typed_material_slots=len(flat), independent_syllable_intervals=0,
                residuals=[{"kind": "UNOBSERVED_INTERNAL_BOUNDARY", "material_offset": 3,
                            "observed_group": _wire_exact(w["groups"][2])},
                           {"kind": "INDEPENDENT_ARABIC_SCRIPT_TRANSCRIPT_ABSENT"},
                           {"kind": "INDEPENDENT_ANNOTATION_VALIDATION_ABSENT"}])
