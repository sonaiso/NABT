"""NTP diagnostic under relations.analyze; the only mutable input is retraction."""
from dataclasses import asdict
from hashlib import sha256

from nabt.alphabet import ALPHABET_ID
from . import causal_cases as cases, causal_models, causal_revision, genus_chains, masdar_matrix
from .causal_policy import evaluate
from .fiber116_open import encode
from .operations import exact_terms

LAW = 'nabt.causal-audit.v1'


def validate(text, opt):
    if type(opt) is dict and 'transition' in opt:
        from .transition_gates import validate as validate_chain
        return validate_chain(text, opt)
    if (type(opt) is not dict or set(opt) - {'dossier', 'withdraw', 'simulation', 'revision'}
            or len(text.encode()) > 8192):
        raise ValueError('Expected bounded source and fixed audit options')
    if 'dossier' in opt:
        name = opt['dossier']
        if type(name) is not str or cases.TEXTS.get(name) != text:
            raise ValueError('Dossier and exact text must agree')
    if 'simulation' in opt:
        name = opt['simulation']
        if type(name) is not str or name not in causal_models.SCENARIOS:
            raise ValueError('Expected an installed independent simulation')
    cuts = opt.get('withdraw', [])
    if (type(cuts) is not list or len(cuts) > 64
            or any(type(x) is not str or not x or len(x) > 64 for x in cuts)
            or len(set(cuts)) != len(cuts)):
        raise ValueError('Expected local witness names')
    if cuts or 'revision' in opt:
        base, roots, _, _ = _linguistic(text, 'input', ())
        extra, checks = cases.dossier(opt.get('dossier'))
        if 'revision' in opt:
            causal_revision.validate_goal(opt['revision'], roots + checks)
        if not set(cuts) <= {w.name for w in base + extra}:
            raise ValueError('Unknown witness for this text and dossier')


def _linguistic(text, source_id, cuts):
    """Exact readings are hypotheses. Indices are one-based occurrences in exact_terms."""
    w, g, frames, lookup = [], [], [], None
    premise, rule = cases.premise, cases.rule

    def reading(key, note):
        w.append(premise(key, note, 'authored_reading'))

    if text == cases.SEAT:
        ids = ('S01.2', 'S02.1')
        lookup = masdar_matrix.analyze(text, source_id,
                    dict(verb=1, noun=2, withdraw=[k for k in cuts if k in ids]))
        for item in lookup['reference_candidates']:
            key = item['case_id']
            if key not in ids or not (item['withdrawn'] or key in item['witness_ids']):
                raise ValueError('Missing pinned sitting reference')
            w.append(premise(key, item['noun'], 'lexicon'))
            g.append(rule(item['kind'], 1, key))
    elif text == cases.OPEN:
        lookup = masdar_matrix.analyze(text, source_id,
                    dict(verb=1, noun=4, withdraw=[k for k in cuts if k == 'T01.2']))
        if not any(r['case_id'] == 'T01.2' and
                   ('T01.2' in r['witness_ids'] or r['withdrawn'])
                   for r in lookup['reference_candidates']):
            raise ValueError('Missing pinned opening reference')
        w.append(premise('T01.2', 'فَتَحَ فَتْح، إحالة الجرد المثبت', 'lexicon'))
        reading('valency', 'قراءة فتح الحسي المتعدي، والمصدر للتوكيد')
        reading('analysis', 'فاعل ظاهر ومفعول به ومفعول مطلق')
        g.extend([rule('event_type', 1, 'T01.2', 'valency'),
                  rule('expressed_opening', 2, 'event_type', 'analysis')])
        frames.append(dict(id='e1', depends_on='expressed_opening', predicate=1, subject=2,
                           object=3, cognate=4, theme=3, actor=2, kind='ASSERTED_ACTION'))
    elif text == cases.LAMP:
        reading('syntax', 'تعيين الفاعل والمفعول وترتيب الذكر')
        reading('pronoun', 'مرجع المستتر في انكسر هو القنديل الثاني')
        g.extend([rule('cut_clause', 2, 'syntax'), rule('break_clause', 2, 'syntax', 'pronoun')])
        frames.extend([
            dict(id='e1', depends_on='cut_clause', predicate=1, subject=2, object=3, theme=3,
                 actor=2, kind='ASSERTED_ACTION'),
            dict(id='e2', depends_on='cut_clause', predicate=6, subject=7, theme=7,
                 kind='ASSERTED_CHANGE'),
            dict(id='e3', depends_on='break_clause', predicate=8, subject=None, implicit_ref=7,
                 theme=7, kind='ASSERTED_CHANGE')])
    elif text == cases.DEVICE:
        reading('syntax', 'العامل فاعل والجهاز مفعول به، وأثناء الإصلاح قيد زمان')
        g.append(rule('damage_clause', 2, 'syntax'))
        frames.append(dict(id='e1', depends_on='damage_clause', predicate=1, subject=2,
                           object=3, theme=3, time=[5, 6], kind='ASSERTED_ACTION'))
    elif text in (cases.PASTURE, cases.RAIN):
        reading('relation', 'قراءة المجاز المرسل كما في جواهر البلاغة')
        pasture = text == cases.PASTURE
        reading('cue', 'ما ترعاه الماشية' if pasture else 'قرينة الإنزال من السماء في هذا التأويل')
        g.append(rule('transfer', 3, 'relation', 'cue'))
        frames.append(dict(id='r1', depends_on='transfer', expression=3 if pasture else 5,
                           intended='النبات' if pasture else 'المطر',
                           kind='CAUSE_FOR_RESULT' if pasture else 'RESULT_FOR_CAUSE'))
    elif text == cases.BUILDER:
        reading('syntax', 'أسند البناء في العبارة إلى الأمير')
        g.append(rule('attribution', 2, 'syntax'))
        frames.append(dict(id='e1', depends_on='attribution', predicate=1, subject=2,
                           object=3, executor=None, alternatives=['تنفيذ', 'أمر بالبناء'],
                           kind='ATTRIBUTION'))
    else:
        opening = genus_chains.opening(text, 'الباب')
        if opening['kind'] != 'DEFER':
            w.append(premise('reading', opening['kind'], 'genus_chains.opening'))
            g.append(rule('clause', 2, 'reading'))
            frames.append(dict(id='e1', depends_on='clause', kind=opening['kind'],
                               bearer=opening['bearer'], voice=opening['voice'], executor=None))
    return w, g, frames, lookup


def analyze(text, source_id, opt):
    from .morph_limits import diagnose
    validate(text, opt)
    cuts = sorted(opt.get('withdraw', []))
    if 'transition' in opt:
        from .transition_gates import run
        return dict(schema=LAW, source_id=source_id, source_sha256=sha256(text.encode()).hexdigest(),
                    alphabet=ALPHABET_ID, tape=encode(text), withdrawn=cuts, status='DEFER',
                    transition_trace=run(text, source_id, opt), authority='NONE', responsibility=None,
                    action=None, world_truth=None, empirical_cause=None, human_review=False,
                    chosen=None, exhaustive=False)
    name = opt.get('dossier')
    base, goals, frames, lookup = _linguistic(text, source_id, cuts)
    extra, checks = cases.dossier(name)
    inventory = base + extra
    result = evaluate(inventory, goals + checks, cuts)
    if 'revision' in opt:
        result['revision'] = causal_revision.diagnose(inventory, goals + checks, cuts, opt['revision'])
    for frame in frames:
        frame['status'] = result['goals'][frame['depends_on']]['status']
    # Within the two installed readings only. Losing an alternative does
    # not supply contextual evidence for its rival.
    priority = []
    if text == cases.SEAT:
        rows = result['goals']
        for label in ('once', 'manner'):
            supported = rows[label]['status'] == 'PASS'
            qualified = label == 'once' and rows.get('once_in_context', {}).get('status') == 'PASS'
            priority.append(dict(reading=label, tier=2 if qualified else 1 if supported else 0))
        priority.sort(key=lambda row: -row['tier'])
    simulation = causal_models.probe(opt['simulation']) if 'simulation' in opt else None
    return dict(schema=LAW, source_id=source_id, source_sha256=sha256(text.encode()).hexdigest(),
                alphabet=ALPHABET_ID, tape=encode(text), terms=exact_terms(text),
                dossier=name, withdrawn=cuts, assumptions=[dict(asdict(w), active=w.name not in cuts)
                                                           for w in inventory],
                **result, reading_hypotheses=frames, review_order=priority, chosen=None,
                masdar=lookup, morphology_probe=diagnose(text),
                independent_simulation=simulation, simulation_used_as_evidence=False,
                scope='EXACT_TEXT_AND_SEPARATE_FICTIONAL_PREMISES', authority='NONE',
                status='DEFER', responsibility=None, world_truth=None, empirical_cause=None,
                exhaustive=False, human_review=False, action=None)
