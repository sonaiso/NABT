"""Offline concordance. No entry grants a reading, role, or lexical licence.

Reuse the three source files pinned by tools.lexical_training.verb_sources.
Also locate a narrow set of reviewed unvocalized examples in installed
dictionaries and grammatical works. Their line numbers refer to the exact
editions below. The lookup neither assumes that those texts exhaust Arabic
nor treats a missing entry as negative evidence. No external text fetched.
"""
import gzip
import json
import unicodedata
from hashlib import sha256
from pathlib import Path

SOURCE = 'src/nabt/data/source_evidence/'
PINS = {
    'L': ('evidence/verb_morphology_v1/lane/lane-masdar-v2.tsv',
          '6a82de0e56251c699aefa4e2851e5f7abe5fa4841c0edcc6249c2a98180c6989'),
    'F': ('evidence/ntl_pattern_learning_v1/masdar_studies.json.gz',
          'ac48e259c1fdb9cd8bffa96006ae9ee660fee99996e8ce6fcc214cb95b790aa7'),
    'M': (SOURCE+'mukhtar_sihah.txt',
          'e93f4054f3cddb826a7b3fafd01eac8c4b39b25ed2d92ece7ea093b755776691'),
    'P': ('evidence/classical_language/sources/maqayis.txt',
          '7f71af0dfe056cb84e7da24657fa13edc6e8061ca1980eed7f6c196bd18b5689'),
    'A': (SOURCE+'ibn_aqil.txt',
          '661e43ea265eca8c72b9e4ab7a46cd9182b34e834105b595241bc7787b471f09'),
    'S': (SOURCE+'sibawayhi.txt',
          'a160f940bb194e6fe7e6655d2c7f28e41f1fc648c4c5e340cc4e42306d5cb625'),
    'B': (SOURCE+'sabban.txt',
          '8b9e86da786cf65e7b32498b2524ee48a8dcf9f61b59e1bbc32b99ce7db5b396'),
}

# Each locator is (edition, start line, end line inclusive, reading note).
# The past can occur inflected in the passage. These are manually located
# illustrations, never assertions that a bare homograph determines its vowels.
CONTEXTS = {
    'ضرب ضرب': [('M', 7266, 7266, 'OBJECT_CLITIC')],
    'فتح فتح': [('P', 32946, 32946, 'INFLECTED_VERB')],
    'أخذ أخذ': [('P', 1052, 1052, 'INFLECTED_VERB')],
    'خاط خياطة': [('M', 3850, 3850, 'CRAFT')],
    'صاغ صياغة': [('M', 7171, 7172, 'CRAFT_NAME')],
    'جلس جلوس': [('M', 2185, 2185, 'DICTIONARY')],
    'قعد قعود': [('A', 5556, 5556, 'GRAMMAR')],
    'مر مرور': [('P', 8104, 8104, 'USAGE')],
    'صام صوم': [('S', 16398, 16398, 'INFLECTED_VERB')],
    'صام صيام': [('S', 16391, 16391, 'GRAMMAR')],
    'قام قيام': [('S', 16391, 16391, 'GRAMMAR')],
    'مال ميل': [('P', 38677, 38677, 'DICTIONARY')],
    'جال جولان': [('A', 5564, 5564, 'GRAMMAR')],
    'غلى غليان': [('M', 9098, 9098, 'INFLECTED_VERB')],
    'هاج هيجان': [('M', 13183, 13183, 'DICTIONARY')],
    'سهل سهولة': [('A', 5575, 5575, 'GRAMMAR')],
    'عذب عذوبة': [('A', 5575, 5575, 'GRAMMAR')],
    'فصح فصاحة': [('A', 5576, 5576, 'GRAMMAR')],
    'فرح فرح': [('A', 5549, 5549, 'GRAMMAR')],
    'حزن حزن': [('M', 2717, 2717, 'VARIANTS')],
    'وجل وجل': [('M', 13325, 13325, 'DICTIONARY')],
    'فهم فهم': [('M', 9712, 9712, 'DICTIONARY')],
    'علم علم': [('M', 8583, 8584, 'DICTIONARY')],
    'أمن أمن': [('P', 2055, 2055, 'INFLECTED_VERB')],
    'عظم عظامة': [('S', 16164, 16164, 'GRAMMAR')],
    'قرأ قراءة': [('M', 9951, 9951, 'DICTIONARY')],
    'غفر غفران': [('P', 31505, 31505, 'VARIANTS')],
    'أكرم إكرام': [('A', 5600, 5600, 'GRAMMAR')],
    'أخرج إخراج': [('S', 16683, 16683, 'INFLECTED_VERB')],
    'أحسن إحسان': [('B', 31381, 31382, 'GRAMMAR')],
    'علم تعليم': [('M', 8586, 8586, 'OBJECT_CLITIC')],
    'كسر تكسير': [('M', 10752, 10752, 'EXPLICIT_SHADDA_NOTE')],
    'زكى تزكية': [('M', 5346, 5346, 'DICTIONARY')],
    'نمى تنمية': [('M', 12756, 12757, 'INFLECTED_VERB_REPORTING_SENSE')],
    'قاتل قتال': [('A', 5626, 5626, 'GRAMMAR')],
    'قاتل مقاتلة': [('A', 5626, 5626, 'GRAMMAR')],
    'جاهد جهاد': [('M', 2330, 2331, 'VARIANTS')],
    'جاهد مجاهدة': [('M', 2330, 2331, 'VARIANTS')],
    'تعلم تعلم': [('A', 5610, 5611, 'GRAMMAR')],
    'انطلق انطلاق': [('A', 5613, 5613, 'GRAMMAR')],
    'استخرج استخراج': [('A', 5613, 5613, 'GRAMMAR')],
    'استعان استعانة': [('S', 16729, 16729, 'INFLECTED_VERB')],
    'دحرج دحرجة': [('A', 5623, 5623, 'GRAMMAR')],
    'زلزل زلزلة': [('S', 16751, 16751, 'INFLECTED_VERB')],
    'زلزل زلزال': [('S', 16753, 16753, 'INFLECTED_VERB')],
    'تدحرج تدحرج': [('A', 5619, 5619, 'GRAMMAR')],
    'احرنجم احرنجام': [('S', 16759, 16760, 'INFLECTED_VERB')],
    'ضرب ضربة': [('A', 5639, 5640, 'ONCE_ONLY_FATHA_NOT_MANNER')],
    'جلس جلسة': [('P', 7667, 7669, 'BOTH_ONCE_AND_MANNER')],
    'أكل أكلة': [('M', 459, 459, 'ONCE_FATHA')],
    'مشى مشية': [('P', 8103, 8104, 'MANNER_USAGE')],
}

# Related references are kept separate. They never count as pair matches.
CAUTIONS = {
    'ضرب مضرب': [('M', 7266, 7266, 'FATHA_ON_RA_FOR_TRAVEL'),
                 ('S', 16784, 16787, 'CHECK_PLACE_VS_EVENT')],
    'وعد موعد': [('M', 13645, 13646, 'TIME_PLACE_OR_PROMISE'),
                 ('S', 16844, 16845, 'PLACE_EXAMPLE')],
    'استخرج مستخرج': [('S', 16880, 16885, 'PATTERN_ONLY_PLACE_EVENT_OR_PASSIVE')],
    'كرم كرامة': [('M', 10721, 10723, 'NAME_WITH_OTHER_FORMS_REVIEW_SENSE')],
    'انكسر انكسار': [('S', 16719, 16719, 'CROSS_FORM_SUBSTITUTION')],
    'اجتهد اجتهاد': [('M', 2331, 2331, 'NOUN_ONLY')],
}


def _nfc(text):
    return unicodedata.normalize('NFC', text)


def _noun(text):
    # NFC orders nominative tanwin before a final shadda (as in مَرٌّ).
    word = _nfc(text)
    if word.endswith('\u064c\u0651'):
        return word[:-2] + '\u0651'
    return word.removesuffix('ٌ')


def _bare(text):
    return ''.join(c for c in _nfc(text) if not unicodedata.combining(c))


def _load(root):
    sources, failures = {}, {}
    for code, (path, digest) in PINS.items():
        try:
            data = (root / path).read_bytes()
        except OSError:
            failures[code] = 'SOURCE_UNAVAILABLE'
            continue
        if sha256(data).hexdigest() != digest:
            failures[code] = 'SOURCE_MISMATCH'
            continue
        sources[code] = data
    return sources, failures


def audit(root: Path, pairs: list[tuple[str, str]]) -> list[dict]:
    """Return candidate references in input order, with half-open byte ranges."""
    sources, failures = _load(root)
    lane, nouns = {}, {}
    offset = 0
    for i, line in enumerate(sources.get('L', b'').splitlines(keepends=True), 1):
        start = offset
        offset += len(line)
        if i == 1:
            continue
        _, file, entry, _, _, verb, trans, words = line.decode().rstrip().split('\t')
        lemma = _nfc(verb)
        if trans == '1':
            lemma = lemma.removesuffix('هُ')
        forms = [_noun(w) for w in words.split()]
        lane.setdefault(lemma, []).append((forms, dict(
            path=PINS['L'][0], line=i, entry=entry, file=file,
            utf8_span=[start, start+len(line.rstrip(b'\r\n'))],
            transitive_marker=int(trans))))
    if 'F' in sources:
        for i, (form, _, pattern) in enumerate(json.loads(gzip.decompress(sources['F']))['form_II']):
            nouns.setdefault(_noun(form), []).append(
                dict(path=PINS['F'][0], table='form_II', index=i,
                     note='NOUN_ONLY', pattern=pattern))
    starts = {}
    for code, content in sources.items():
        if code not in ('L', 'F'):
            starts[code] = [0]
            for ln in content.splitlines(keepends=True):
                starts[code].append(starts[code][-1]+len(ln))

    def refs(records):
        return [dict(path=PINS[code][0], lines=[first, last], note=note,
                     utf8_span=[starts[code][first-1], starts[code][last]])
                for code, first, last, note in records if code in starts]

    out = []
    for verb, form in pairs:
        if not all(isinstance(s, str) and s and not any(c.isspace() for c in s)
                   for s in (verb, form)):
            raise ValueError('Expected two nonempty words')
        lemma, noun = _nfc(verb), _nfc(form)
        exact, alternatives = [], []
        for forms, ref in lane.get(lemma, ()):
            if noun in forms:
                exact.append(ref)
            if any(w != noun for w in forms):
                alternatives.append(ref)
        key = _bare(lemma)+' '+_bare(noun)
        context = refs(CONTEXTS.get(key, ()))
        caution = refs(CAUTIONS.get(key, ())) + nouns.get(noun, [])
        if key == 'ضرب ضربة' and noun != 'ضَرْبَة':
            caution += context
            context = []
        status = ('VOCALIZED_PAIR' if exact else
                  'UNVOCALIZED_PAIR_CONTEXT' if context else
                  'SOURCE_UNAVAILABLE' if failures else 'NO_PAIR_MATCH')
        out.append(dict(status=status, authority='NONE', exact=exact,
                        contexts=context, related_only=caution,
                        alternative_forms=alternatives, source_failures=failures))
    return out
