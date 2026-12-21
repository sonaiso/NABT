"""Pinned contextual role proposals for the existing Fiber116 owner.

The caller owns the raw source. All offsets in this module are half-open
UTF-8 byte ranges. No lexical decisions or license keys leave this observer.
"""
from base64 import b64decode
from functools import lru_cache
from hashlib import sha256
import json
from operator import mul
from pathlib import Path
from unicodedata import category
from zlib import crc32

SCHEMA = 'nabt.fiber116.raw.v1'
DATA = Path(__file__).with_name('data') / 'fiber116_raw_v1.json'
PIN = 'c58dccb151eef4939fbbde9ae1f6b75b803331b6c1861021251499314d761638'
ROLES = ('verb', 'subject', 'predicate', 'passive')
MAX_BYTES, MAX_TOKENS = 16384, 1024
VOCAB, WIDTH, FEATURES, HIDDEN = 12288, 8, 18, 32
LAYERS = ((HIDDEN, WIDTH * FEATURES), *((HIDDEN, 3 * HIDDEN),) * 3, (len(ROLES), HIDDEN))

# Character identities are shared across affix positions. IDs below 128
# are reserved for characters, length and position. Hashes never select them.
_CHAR = {ch: i for i, ch in enumerate(
    'ابتثجحخدذرزسشصضطظعغفقكلمنهويءأإآؤئٱةى،؟؛.,:!()-«»"/%', 1)}
_ALIF = str.maketrans('أإآٱ', 'اااا')


def _tokens(text):
    """Contiguous letters/numbers and attached marks, then single other symbols."""
    if type(text) is not str:
        raise ValueError('Expected Unicode source')
    if len(text) > MAX_BYTES or len(text.encode()) > MAX_BYTES:
        raise OverflowError('Fiber116 byte capacity')
    result = []
    start = offset = 0
    units = []
    for ch in text:
        size = len(ch.encode())
        tag = category(ch)[0]
        if tag in 'LN' or (units and tag == 'M'):
            if not units:
                start = offset
            units.append(ch)
        else:
            if units:
                result.append((start, offset, ''.join(units)))
                units.clear()
            if not ch.isspace():
                result.append((offset, offset + size, ch))
        offset += size
    if units:
        result.append((start, offset, ''.join(units)))
    if len(result) > MAX_TOKENS:
        raise OverflowError('Fiber116 token capacity')
    return result


def _features(word, index, count):
    base = ''.join(c for c in word if c != 'ـ' and category(c)[0] != 'M')
    ids = [_CHAR.get(c, 60 if c.isnumeric() else 61) for c in base]
    chars = (ids + [0] * 5)[:5] + (ids[::-1] + [0] * 5)[:5]
    norm = base.translate(_ALIF)
    stem = norm[1:] if len(norm) > 3 and norm[0] in 'وف' else norm
    parts = (base, norm, stem, norm[:3], norm[-3:], norm[:2])
    hashes = [128 + crc32((str(i) + p).encode()) % (VOCAB - 128)
              for i, p in enumerate(parts)]
    return chars + [64 + min(len(base), 12), 80 + min(index, 8) + 10 * (index + 1 == count)] + hashes


def _matrix(blob, rows, width):
    data = memoryview(b64decode(blob, validate=True)).cast('b')
    if len(data) != rows * width:
        raise ValueError('Wrong raw network dimensions')
    return tuple(tuple(data[i:i + width]) for i in range(0, len(data), width))


def _unpack(obj):
    if obj['schema'] != SCHEMA or tuple(obj['roles']) != ROLES:
        raise ValueError('Unexpected raw network schema')
    layers = [(_matrix(layer['w'], n, m), tuple(layer['b']))
              for layer, (n, m) in zip(obj['layers'], LAYERS, strict=True)]
    return (_matrix(obj['embedding'], VOCAB, WIDTH), layers, obj['divisor'],
            obj['sigmoid'], obj['thresholds'])


@lru_cache(maxsize=1)
def _model(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('Changed raw network')
    return _unpack(json.loads(raw))


def _scores(tokens, model):
    embedding, layers, divisor, sigmoid, _ = model
    stream = [[v for j in _features(w, i, len(tokens)) for v in embedding[j]]
              for i, (_, _, w) in enumerate(tokens)]
    border = [0] * HIDDEN
    for depth, (weights, bias) in enumerate(layers):
        final = depth == len(layers) - 1
        if depth and not final:
            pad = [border, *stream, border]
            stream = [pad[i] + row + pad[i + 2] for i, row in enumerate(stream)]
        out = []
        for row in stream:
            logits = [b + sum(map(mul, row, w)) for w, b in zip(weights, bias, strict=True)]
            if final:
                # Nearest 1/32, half ties toward positive infinity. Clip at +/-10.
                out.append([sigmoid[320 + min(320, max(-320, (64 * z + divisor) // (2 * divisor)))]
                            for z in logits])
            else:
                out.append([max(0, z) for z in logits])
        stream = out
    return stream


def analyze(text: str) -> dict:
    """Return bounded observations, without modifying the grammatical result."""
    tokens = _tokens(text)
    model = _model(DATA.read_bytes())
    entries = []
    for (start, end, _), row in zip(tokens, _scores(tokens, model), strict=True):
        scores = dict(zip(ROLES, row, strict=True))
        roles = [r for r, threshold in zip(ROLES, model[-1], strict=True)
                 if scores[r] >= threshold]
        entries.append(dict(start=start, end=end, scores=scores, roles=roles))
    return dict(schema=SCHEMA, advisory_only=True, model_sha256=PIN, tokens=entries)
