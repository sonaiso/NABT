"""Offline projection of NABT fiber116_open.encode + operations.exact_terms."""
from unicodedata import category

ABC = 'ابتثجحخدذرزسشصضطظعغفقكلمنهويء'
MARK = 'َُِْ'


def encode(text):
    out = []
    i = 0
    while i < len(text):
        c = text[i]
        i += 1
        if c not in ABC:
            out.append(['scalar', ord(c)])
            continue
        base = ABC.index(c) * 4
        if i < len(text) and text[i] in MARK:
            out.append(['cell', base + MARK.index(text[i])])
            i += 1
        else:
            out.append(['mask', base])
    return out


def bits(text):
    # 00 + 7 bits, 01 + 7 bits, 10 + 21 bits. 11 is reserved.
    return ''.join(({'cell':'00','mask':'01','scalar':'10'}[tag] +
                    format(v, '021b' if tag == 'scalar' else '07b'))
                   for tag,v in encode(text))


def bare(text):
    return ''.join(c for c in text if category(c)[0] != 'M')


def terms(text):
    out, start = [], None
    for i,c in enumerate(text + ' '):
        if c.isalnum() or c == '_' or category(c)[0] == 'M':
            if start is None:
                start = i
        elif start is not None:
            out.append((text[start:i], [len(text[:start].encode()), len(text[:i].encode())]))
            start = None
    return out
