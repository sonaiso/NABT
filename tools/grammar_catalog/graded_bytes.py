"""Exact evidence fiber, separate from interpreted A116 sound cells."""
from hashlib import sha256


def encode(raw):
    if type(raw) is not bytes:
        raise ValueError("Expected bytes")
    n = 0
    for byte in raw:
        n = 256 * n + byte + 1
    return n


def decode(n):
    if type(n) is not int or n < 0:
        raise ValueError("Invalid byte address")
    raw = bytearray()
    while n:
        n, b = divmod(n-1, 256)
        raw.append(b)
    raw.reverse()
    return bytes(raw)


def identity(text):
    raw = text.encode("utf-8", "strict")
    n = encode(raw)
    if decode(n) != raw:
        raise ValueError("Lossy lexical payload")
    return {"codec": "bijective-256-utf8-v1", "decimal": str(n),
            "source_sha256": sha256(raw).hexdigest(), "byte_length": len(raw),
            "restored": True, "authority": "EXACT_BYTES_ONLY"}
