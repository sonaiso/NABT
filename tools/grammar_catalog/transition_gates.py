"""A controlled chain on one strike. D is a step index, not an evidence type."""
from . import causal_revision, masdar_matrix
from .causal_cases import norm, premise, rule
from .causal_policy import evaluate
from .operations import exact_terms

SOURCE = 'ضَرَبَ سليمٌ الكرةَ ضَرْبًا فانكسر الزجاجُ'
PROFILES = ('exercise', 'opposed', 'out_of_scope')
STEPS = (
    ('D0', 'مفهوم الحدث المفترض', None),
    ('D1', 'ضرب على فَعْل في المثال', 'FORMATION'),
    ('D2', 'سليم مسند إليه والكرة مفعول والمصدر توكيد', 'G1'),
    ('D3', 'حدث ضرب وتغيّر مذكور بعده', 'G2'),
    ('D4', 'اتجاه مرشح من الضرب إلى الكسر بوساطة الكرة', 'G3'),
    ('D5', 'فتح سؤال مسؤولية مشروط في لائحة التمرين', 'G4'),
    ('D6', 'فحص قرائن الواقعة المفترضة', 'G5'),
    ('D7', 'استيفاء شروط الإحالة إلى مراجعة تعليمية', 'G6'),
)


def source_class(heard, regular):
    if type(heard) is not bool or type(regular) is not bool:
        raise ValueError('Two independent Boolean evidence channels required')
    result = 'HEARD' if heard else 'ANALOGY' if regular else 'DEFER'
    return {'heard': heard, 'regular': regular, 'primary': result,
            'both': heard and regular, 'one_hot': [result == s for s in ('HEARD', 'ANALOGY', 'DEFER')]}


def adjacent(i, j, cap):
    if any(type(k) is not int or not 0 <= k <= 7 for k in (i, j, cap)):
        raise ValueError('D must be between 0 and 7')
    return j == i + 1 and j <= cap


def inventory(profile):
    facts = [
        premise('concept', 'افتراض نوع الحدث ضرب دون وقوعه', 'hypothesis'),
        premise('T01.1', 'إحالة الزوج في جرد المصادر المثبت', 'lexicon'),
        premise('form', 'محاذاة الضرب الأول بالمصدر في الموضع الرابع', 'alignment'),
        premise('syntax', 'قراءة مواضع الفاعل والمفعول والمصدر', 'authored_reading'),
        premise('impact', 'وجه الإصابة الحسية في هذا الاستعمال', 'context'),
        premise('report', 'فرض خبر مثبت عن حدثين في هذا المثال', 'authored_reading'),
        premise('direction', 'قرينة مقام تصف اتجاه حركة الكرة نحو الزجاج', 'context'),
        premise('scope', 'انطباق لائحة التدريب الخاصة على المشارِك والمكان',
                positive=profile != 'out_of_scope'),
        premise('duty', 'واجب مفترض بعدم التسديد باتجاه النافذة'),
        premise('identity', 'مطابقة هوية اللاعب بسجل التمرين', 'observation'),
        premise('path', 'تتبّع مستقل يثبت اصطدام الكرة بالزجاج بعد الضربة', 'observation'),
        premise('new_damage', 'مقارنة حالة الزجاج قبل الاصطدام وبعده', 'observation'),
        premise('choice', 'القدرة والاختيار مفترضان بدليل مستقل'),
        premise('no_contact', 'فحص مستقل ينفي كسر اللاعب الزجاج بيده',
                key='direct_glass', positive=False),
        premise('no_exception', 'فحص الاستثناءات ينفي الإذن الخاص في الفرض',
                key='exception', positive=False),
        premise('referral', 'وجه إحالة مؤيد وفق النص التعليمي'),
        norm('training_rule', 'قاعدة تجريبية توجب عرض الإخلال المفحوص على المدرّب للمراجعة'),
        premise('member', 'الكرة فرد من المعدات الكروية في تصنيف التمرين'),
        premise('shape', 'خاصية شكلية عامة في هذا الجنس المفترض'),
        premise('mobility', 'رخصة نقل قابلية التدحرج لهذه الفئة'),
        premise('surface', 'سطح صالح للحركة'),
        premise('unbound', 'فحص مستقل لغياب التثبيت', key='fixed', positive=False),
    ]
    if profile == 'opposed':
        facts.append(premise('opposition', 'تقرير معاكس للإحالة في المفتاح نفسه',
                             key='referral', positive=False))
    return facts


def graph():
    return [
        rule('D0', 1, 'concept'),
        rule('D1', 1, 'D0', 'T01.1', 'form'),
        rule('D2', 2, 'D1', 'syntax', 'impact'),
        rule('D3', 2, 'D2', 'report'),
        rule('D4', 3, 'D3', 'direction'),
        rule('D5', 3, 'D4', 'scope', 'duty'),
        rule('D6', 5, 'D5', 'identity', 'path', 'new_damage', 'choice',
             blockers=('direct_glass', 'exception')),
        rule('D7', 6, 'D6', 'referral', law='training_rule'),
        rule('property', 3, 'shape', 'member'),
        rule('can_roll', 3, 'property', 'mobility', 'surface', blockers=('fixed',))
    ]


def validate(text, req):
    if (text != SOURCE or type(req) is not dict or set(req) - {'transition', 'withdraw', 'revision'}
            or type(req.get('transition')) is not str or req['transition'] not in PROFILES):
        raise ValueError('Expected a fixed strike example with local withdrawals only')
    if 'revision' in req:
        causal_revision.validate_goal(req['revision'], graph())
    cuts = req.get('withdraw', [])
    known = {w.name for w in inventory(req['transition'])}
    if (type(cuts) is not list or len(cuts) > len(known)
            or any(type(k) is not str or k not in known for k in cuts) or len(cuts) != len(set(cuts))):
        raise ValueError('Invalid local witness')


def run(text, source_id, req):
    validate(text, req)
    cuts = sorted(req.get('withdraw', []))
    profile = req['transition']
    matrix = masdar_matrix.analyze(text, source_id, dict(verb=1, noun=4,
                                      withdraw=['T01.1'] if 'T01.1' in cuts else []))
    entry, = matrix['reference_candidates']
    heard = 'T01.1' in entry['witness_ids'] and entry['status'] == 'ATTESTED'
    if entry['case_id'] != 'T01.1' or heard != ('T01.1' not in cuts):
        raise ValueError('Mismatch in pinned source')
    # A shape can match the template even after loss of its attested valency.
    regular = bool(entry['matches_default'] and entry['frame_hypothesis'] and 'impact' not in cuts)
    forms = source_class(heard, regular)
    facts = inventory(profile)
    chain = graph()
    result = evaluate(facts, chain, cuts)
    if 'revision' in req:
        result['revision'] = causal_revision.diagnose(facts, chain, cuts, req['revision'])
    goals = result['goals']
    passed = lambda key: goals[key]['status'] == 'PASS'
    trace = []
    for i, (key, label, gate) in enumerate(STEPS):
        if i and (not adjacent(i-1, i, 7)
                  or any('D'+str(i-1) not in p.requires for p in chain[i].paths)):
            raise ValueError('Nonadjacent route')
        trace.append(dict(step=key, description=label, via=gate, status=goals[key]['status']))
    highest = next((t['step'] for t in reversed(trace) if passed(t['step'])), None)
    roles = []
    if passed('D2'):
        roles.extend([['سليم', 'فاعل الضرب في الخبر'], ['الكرة', 'مفعول به']])
    if passed('D3'):
        roles.append(['الزجاج', 'متأثر في الخبر'])
    if passed('D4'):
        roles.append(['الكرة', 'واسطة مرشحة'])
    if passed('D6'):
        roles.extend([['سليم', 'مباشر الضرب في الفرض'], ['سليم', 'متسبب في الكسر في الفرض']])
    if profile == 'out_of_scope' and 'scope' not in cuts:
        review = 'NOT_APPLICABLE'
    elif goals['D7']['status'] == 'CONFLICT':
        review = 'CONFLICT'
    elif passed('D7'):
        review = 'REVIEW_ONLY'
    else:
        review = 'DEFER'
    gates = {t['via']: t['status'] for t in trace[2:]}
    gates.update(G7=dict(maximum=7, reached=highest), G8=goals['property']['status'],
                 G9=goals['can_roll']['status'], G10=forms['primary'],
                 G11=dict(coincidence=forms['both'], exclusive_primary=sum(forms['one_hot']) == 1),
                 G12=roles, G13=review, G14='TRANSITIVE' if passed('D2') else 'DEFER',
                 G15=dict(direct_hit='الكرة' if passed('D6') else None,
                          mediated_damage='الزجاج' if passed('D6') else None,
                          direct_glass=result['atoms']['direct_glass']['status']),
                 G16=next((t['step'] for t in trace if t['status'] != 'PASS'), None),
                 G17='ATTESTED_FIRST' if heard else 'DEFER',
                 G18=result['atoms']['referral']['status'], G19='NO_INVERSE_WITNESS')
    return dict(schema='nabt.strike-transitions.v1', profile=profile, trace=trace, gates=gates,
                highest=highest, source_class=forms, matrix=matrix, terms=exact_terms(text),
                witnesses={w.name: dict(key=w.key, positive=w.positive, kind=w.kind, note=w.note,
                                        active=w.name not in cuts) for w in facts},
                evidence=result, scope='SIMULATED_TRAINING_POLICY_ONLY', authority='NONE',
                world_truth=None, responsibility=None, action=None)
