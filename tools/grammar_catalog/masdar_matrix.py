"""Source-bound lookup under relations.analyze. A pairing is NOT a clause parse."""
from functools import lru_cache
from hashlib import sha256
import json

from tools.arabic_training.source_reading import compatible
from . import role_forms
from .fiber116_open import encode
from .operations import ROOT, exact_terms

FILE = ROOT / 'integrations/fiber116/masdar_inventory.json'
PIN = 'abc71c32e01e4ee98d1294c1afee2213f763c7b7222f7461617620fc8f50d993'


def decide(ready, blocked, attested, same_scope, regular):
    """Scalar reference policy, also enumerated by MasdarPolicy.lean."""
    if any(type(x) is not bool for x in (ready, blocked, attested, same_scope, regular)):
        raise ValueError('Policy flags must be boolean')
    if blocked:
        return 'CONFLICT' if attested else 'BLOCKED'
    if not ready:
        return 'DEFER'
    if attested:
        return 'ATTESTED'
    return 'DEFER' if same_scope or not regular else 'ANALOGY'


def realize(root, pattern):
    """Realize a supplied pattern. Neither licensing nor inverse root discovery."""
    if type(root) is not str or len(root) not in (3, 4) or not all('ء' <= c <= 'ي' and c.isalpha() for c in root):
        raise ValueError('Expected a 3- or 4-radical hypothesis')
    if pattern.endswith(' وَاحِدَة'):
        stem = realize(root, pattern.removesuffix(' وَاحِدَة'))
        if not stem.endswith('ة'):
            raise ValueError('Expected a feminine citation form')
        return once_from(stem)
    duplicate = pattern in ('اِفْعِلَال', 'اِفْعِلْلَال')
    if pattern.count('ف') != 1 or pattern.count('ع') != 1 or pattern.count('ل') != len(root)-2+int(duplicate):
        raise ValueError('Pattern arity differs from root')
    f, a, l = root[:3]
    # Visible templates are written before the listed sound/spelling operations.
    # Substitute radicals simultaneously, including literal ف ع ل in the root.
    slots = iter(root[2:] + (root[-1] if duplicate else ''))
    base = ''.join(next(slots) if c == 'ل' else {'ف': f, 'ع': a}.get(c, c) for c in pattern)
    if pattern in ('إِفْعَال', 'اِسْتِفْعَال') and a in 'وي':
        return ('إِ' if pattern.startswith('إ') else 'اِسْتِ') + f+'َا'+l+'َة'
    if pattern == 'تَفْعِلَة' and l in 'وي':
        return 'تَ'+f+'ْ'+a+'ِيَة'
    if pattern == 'مَفْعَلَة' and l in 'وي':
        return 'مَ'+f+'ْ'+a+'َاة'
    if pattern in ('فِعَال', 'فِعَالَة'):
        if f == 'أ':
            base = 'إ' + base[1:]
        if a == 'و':
            base = base[:2]+'ي'+base[3:]
        if l in 'وي' and pattern == 'فِعَال':
            base = base[:-1]+'ء'
    if pattern == 'فِعَالَة' and l == 'أ':
        base = f+'ِ'+a+'َاءَة'
    return base


def once_from(noun):
    if not isinstance(noun, str) or not noun:
        raise ValueError('Expected a citation form')
    return noun + (' وَاحِدَة' if noun.endswith('ة') else 'َة')


REGULAR = {
    'أَفْعَلَ': ('إِفْعَال',), 'تَفَعَّلَ': ('تَفَعُّل',),
    'تَفَاعَلَ': ('تَفَاعُل',), 'اِنْفَعَلَ': ('اِنْفِعَال',),
    'اِفْتَعَلَ': ('اِفْتِعَال',), 'اِفْعَلَّ': ('اِفْعِلَال',),
    'اِسْتَفْعَلَ': ('اِسْتِفْعَال',), 'فَعْلَلَ': ('فَعْلَلَة',),
    'تَفَعْلَلَ': ('تَفَعْلُل',), 'اِفْعَنْلَلَ': ('اِفْعِنْلَال',),
    'اِفْعَلَلَّ': ('اِفْعِلْلَال',),
}
MIMI = {
    'أَفْعَلَ': 'مُفْعَل', 'فَعَّلَ': 'مُفَعَّل', 'فَاعَلَ': 'مُفَاعَل',
    'اِسْتَفْعَلَ': 'مُسْتَفْعَل', 'اِنْفَعَلَ': 'مُنْفَعَل',
}
BARE = ('فَعَلَ', 'فَعِلَ', 'فَعُلَ')


def propose(root, form, kind='ordinary', usage=None, condition=None, drops_waw=None):
    """Generate templates without using the proposed noun. These are hypotheses only."""
    if len(root) not in (3, 4) or (form in ('فَعْلَلَ','تَفَعْلَلَ','اِفْعَنْلَلَ','اِفْعَلَلَّ')) != (len(root) == 4):
        return ()
    if form not in (*BARE, *REGULAR, 'فَعَّلَ', 'فَاعَلَ'):
        return ()
    if kind == 'manner':
        return ('فِعْلَة',) if form in BARE else ()
    if kind == 'once':
        if form in BARE:
            return ('فَعْلَة',)
        return tuple(p + (' وَاحِدَة' if realize(root, p).endswith('ة') else 'َة')
                     for p in propose(root, form))
    if kind == 'mimi':
        if form not in BARE:
            return (MIMI[form],) if form in MIMI else ()
        if root[0] == 'و' and root[2] not in 'وي':
            if drops_waw is None:
                return ()
            return ('مَفْعِل',) if drops_waw else ('مَفْعَل',)
        return ('مَفْعَل',)
    if kind != 'ordinary':
        return ()
    if form == 'فَعَّلَ':
        return ('تَفْعِلَة',) if root[-1] in 'وي' else ('تَفْعِيل',)
    if form == 'فَاعَلَ':
        return ('مُفَاعَلَة',) if root[0] == 'ي' else ('فِعَال', 'مُفَاعَلَة')
    if form in REGULAR:
        return REGULAR[form]
    if form == 'فَعُلَ':
        return ('فُعُولَة', 'فَعَالَة') if usage == 'لازم' else ()
    semantic = {'حرفة أو صناعة': ('فِعَالَة',), 'حركة واضطراب': ('فَعَلَان',),
                'داء أو عَرَض': ('فُعَال',), 'صوت': ('فُعَال','فَعِيل'),
                'سير': ('فَعِيل',), 'امتناع أو نفور': ('فِعَال','فُعُول')}
    if condition in semantic:
        return semantic[condition]
    if usage == 'متعدٍّ':
        return ('فَعْل',)
    if usage != 'لازم':
        return ()
    if form == 'فَعِلَ':
        return ('فَعَل',)
    return ('فَعْل','فِعَال') if root[1] in 'وي' else ('فُعُول',)


def support_id(r):
    # One and the same entry سَهُلَ in two rows must disappear in one withdrawal.
    return 'T06.1' if r['id'] == 'T09.1' else r['id']


@lru_cache(maxsize=1)
def checked(raw):
    if sha256(raw).hexdigest() != PIN:
        raise ValueError('Masdar reference changed')
    return json.loads(raw)


def inventory():
    if FILE.is_symlink():
        raise ValueError('Unexpected reference path')
    return checked(FILE.read_bytes())


def validate(opt):
    if (type(opt) is not dict or set(opt) - {'verb', 'noun', 'withdraw'}
            or not (opt.keys() & {'verb', 'noun'})):
        raise ValueError('Expected a verb or noun position')
    indices = [opt[k] for k in ('verb', 'noun') if k in opt]
    if any(type(n) is not int or not 1 <= n <= 512 for n in indices) or len(set(indices)) != len(indices):
        raise ValueError('Expected distinct one-based positions')
    cuts = opt.get('withdraw', [])
    if type(cuts) is not list or len(cuts) > 128 or any(type(c) is not str for c in cuts):
        raise ValueError('Expected a bounded list of evidence IDs')
    valid = {support_id(r) for r in inventory()['cases'] if r['reference']}
    if len(cuts) != len(set(cuts)) or not set(cuts) <= valid:
        raise ValueError('Only installed evidence IDs can be withdrawn')


def noun_forms(citation):
    yield citation
    for ending in 'ٌٍَُِ':
        yield citation + ending
    if citation.endswith(('ة','اء')):
        yield citation+'ً'
    else:
        yield citation+'ًا'
        yield citation+'اً'


def _match(surface, kind, value):
    if kind == 'verb':
        return compatible(surface, value)
    return any(compatible(surface, form) for form in noun_forms(value))


def _scope(r):
    # The first 3 columns identify a lexeme and kind. The sense key splits
    # homographs. Additional alternatives use the same declared sense.
    return (r['verb'], r['kind'], r['sense_id'])


def assessment(case, rows, cuts):
    support = support_id(case)
    def live(x):
        return x['reference'] and x['reference']['verified'] and support_id(x) not in cuts
    active = [x for x in rows if _scope(x) == _scope(case) and live(x)]
    exact = sorted({support_id(x) for x in active if x['noun'] == case['noun']})
    veto = case['id'] == 'S03.2' and support not in cuts
    hypotheses = propose(case['root'], case['form'], case['kind'], case['usage_frame'],
                         case['condition'], case.get('drops_waw'))
    regular = case['mode'] == 'productive' and case['pattern'] in hypotheses
    ready = ((support not in cuts or bool(exact)) and
             (case['reference'] or {}).get('scope') != 'GRAMMAR_EXAMPLE_ONLY' and
             realize(case['root'], case['pattern']) == case['noun'])
    status = decide(ready, veto, bool(exact), bool(active), regular)
    others = []
    if case['kind'] == 'mimi':
        others = ['زمان','مكان']
        if case['form'] not in BARE:
            others.append('اسم مفعول بحسب التعدية والسياق')
    return dict(case_id=case['id'], verb=case['verb'], noun=case['noun'],
                kind=case['kind'], root_hypothesis=case['root'], form=case['form'],
                pattern=case['pattern'], rule=case['rule'], status=status,
                matches_default=case['pattern'] in hypotheses, rule_hypotheses=list(hypotheses),
                witness_ids=exact, blocker_id=support if veto else None,
                reference=dict(case['reference']) if case['reference'] and support not in cuts else None,
                frame_hypothesis=case['usage_frame'] if exact else None,
                check_separately=others,
                withdrawn=support in cuts, selected=False)


def analyze(text, source_id, opt):
    validate(opt)
    terms = exact_terms(text)
    bounds, cuts = {}, set(opt.get('withdraw', []))
    for key in ('verb', 'noun'):
        if key not in opt:
            continue
        idx = opt[key]
        if idx > len(terms):
            raise ValueError('Occurrence outside original text')
        term = terms[idx-1]
        if len(term['surface']) > 128:
            raise ValueError('Expected a bounded spelling')
        bounds[key] = dict(term, occurrence=idx, tape=encode(term['surface']))
    rows = inventory()['cases']
    results, used = [], set()
    for r in rows:
        if not all(_match(t['surface'], k, r[k]) for k,t in bounds.items()):
            continue
        sid = support_id(r)
        if sid in used:
            continue
        used.add(sid)
        results.append(assessment(r, rows, cuts))
    # Independent inherited frames. No conjunction of different senses or roles.
    prior = {} if cuts & used else {k: [a['entry'] for a in role_forms.candidates(t['surface'])]
                             for k,t in bounds.items()}
    return dict(schema='nabt.masdar.matrix.v1', source_id=source_id, inventory_sha256=PIN,
                source_sha256=sha256(text.encode()).hexdigest(), occurrences=bounds,
                reference_candidates=results, inherited_entries=prior,
                authority='REFERENCE_ONLY', chosen=None, exhaustive=False,
                context_status='DEFER', semantic_roles=[], human_review=False,
                causality=None, responsibility=None, intention=None, event_occurred=None,
                missing=['CONTEXTUAL_SENSE','ARGUMENT_EVIDENCE','EXTERNAL_EVENT_EVIDENCE'])
