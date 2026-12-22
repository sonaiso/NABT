"""Explicit assumptions for isolated examples. No inferred events or legal conclusions."""
from .causal_policy import Goal, Path, Witness
from .genus_chains import ancestors

SEAT = 'جلس جلسة'
LAMP = 'قَطَعَ سالمٌ حبلَ قنديلٍ معلّقٍ فسقط القنديل وانكسر'
DEVICE = 'أتلف العامل جهاز العميل أثناء الإصلاح'
OPEN = 'فَتَحَ سليم الباب فَتْحًا'
GUARD = 'كسر الحارس زجاج السيارة لإنقاذ طفل'
REPORT = 'أبلغ الفني المشرف بوجود عيب'
PASTURE = 'رعت الماشية الغيث'
RAIN = 'وينزل لكم من السماء رزقا'
BUILDER = 'بنى الأمير المدينة'
TEXTS = {'count': SEAT, 'rival_cues': SEAT, 'lamp': LAMP, 'prior_crack': LAMP, 'device': DEVICE, 'door': OPEN,
         'necessity': GUARD, 'notice': REPORT, 'commission': BUILDER}


def premise(name, note, kind='assumption', *, key=None, positive=True):
    return Witness(name, key or name, kind, note, positive)


def norm(name, note):
    return premise(name, note, 'norm', key='norm.' + name)


def rule(name, grade, *keys, blockers=(), law=None):
    return Goal(name, grade, (Path(keys, blockers, 'norm.' + law if law else None),))


def lamp(disputed):
    witnesses = [
        premise('identity', 'تعيين قاطع الحبل في ملف الواقعة المفترض'),
        premise('cut', 'رصد القطع وتلف الحبل بالذات', 'observation'),
        premise('support', 'كان الحبل الدعامة الوحيدة للقنديل', 'mechanism'),
        premise('fall', 'رصد سقوط القنديل بعد القطع', 'observation'),
        premise('fresh', 'المعاينة الأولى تنفي سبق الكسر المعين', 'observation',
                key='old_crack', positive=False),
        premise('impact', 'تقرير يربط كسر القنديل بارتطامه بعد سقوطه', 'mechanism'),
        premise('usual', 'هذا المسار معتاد في شروط التعليق المفترضة', 'custom'),
        premise('other_owner', 'المالان للغير وفي حيازته'),
        premise('rope_excess', 'تجاوز الإذن المتعلق بالحبل'),
        premise('lamp_excess', 'التعدي بالنسبة إلى القنديل'),
        premise('intention', 'تعمد القطع وإحداث الكسر في الفرض الضيق'),
        premise('clear', 'فحص الفرض يستبعد مزاحمة مباشر آخر أو إكراه',
                key='exception', positive=False),
        norm('majalla_direct', 'مجلة الأحكام العدلية ٨٨٧ و٩٢ و٩١٢'),
        norm('majalla_indirect', 'مجلة الأحكام العدلية ٨٨٨ و٩٣ و٩٢٢ و٩٢٤'),
    ]
    if disputed:
        witnesses.append(premise('earlier_photo', 'تقرير ثان يثبت سبق الكسر نفسه',
                                  'observation', key='old_crack'))
    goals = [
        rule('rope_direct', 4, 'identity', 'cut'),
        rule('lamp_mediated', 5, 'rope_direct', 'support', 'fall', 'impact', blockers=('old_crack',)),
        rule('rope_review', 6, 'rope_direct', 'other_owner', 'rope_excess',
             blockers=('exception',), law='majalla_direct'),
        rule('lamp_review', 6, 'lamp_mediated', 'usual', 'other_owner', 'lamp_excess',
             'intention', blockers=('exception',), law='majalla_indirect'),
    ]
    return witnesses, goals


def device():
    return [
        premise('harm', 'أثبتت معاينة فرقًا ضارًا في جهاز الغير', 'observation'),
        premise('act', 'حدث من العامل معيّن الزمان والمحل', 'observation'),
        premise('direct', 'شهادة بمباشرة العامل للفعل الضار', 'observation'),
        premise('expert', 'تقرير فني مستقل بارتباط الفعل بالتلف', 'mechanism'),
        premise('review', 'لم يقم دليل مخالف في الفحص المحدود للقرينة',
                key='rebuttal', positive=False),
        premise('scope', 'افتراض شمول النص وغياب نص خاص في المثال'),
        premise('fault', 'خطأ معين مستقل عن النتيجة'),
        premise('capacity', 'افتراض تمييز العامل في هذا المسار'),
        premise('screen', 'استبعاد الأعذار والموانع والمساهمة في هذا الفرع البسيط',
                key='civil_exception', positive=False),
        premise('work', 'وقع الخطأ أثناء العمل أو بسببه'),
        premise('control', 'سلطة فعلية للمتبوع في الرقابة والتوجيه'),
        norm('sa121', 'نظام المعاملات المدنية السعودي م١٢١'),
        norm('sa120', 'المسار العادي في المواد ١١٨ و١٢٠ و١٢٢'),
        norm('sa129', 'شروط المتبوع في المادة ١٢٩ فقرة ٢')
    ], [
        rule('technical_link', 5, 'act', 'harm', 'expert'),
        rule('presumption', 6, 'act', 'harm', 'direct', 'scope', blockers=('rebuttal',), law='sa121'),
        Goal('civil_review', 6, tuple(
            Path((link, 'scope', 'fault', 'capacity'), ('civil_exception',), 'norm.sa120')
            for link in ('presumption', 'technical_link'))),
        rule('supervision_review', 6, 'civil_review', 'work', 'control', law='sa129')
    ]


def door():
    # The genus graph is only a schema. Each edge also needs an active witness.
    hierarchy = ancestors([('باب', 'حاجز')], ['باب'])
    if 'حاجز' not in hierarchy['باب']:
        raise ValueError('Unrelated genus')
    return [
        premise('subclass', 'الباب في نموذج التجربة نوع من الحاجز', 'taxonomy'),
        premise('member', 'هذا الباب فرد من ذلك النوع', 'taxonomy'),
        premise('separation', 'الحاجز في هذا التصنيف يفصل حيزين', 'property'),
        premise('design', 'نوع الباب المفصلي مصمم للفتح', 'disposition'),
        premise('hinge', 'المفصل صالح للحركة', 'observation'),
        premise('clearance', 'فحص العوائق يستبعد الانسداد', 'observation',
                key='obstruction', positive=False),
        premise('sensor', 'سجل مستقل يثبت تغير الحالة في هذه الفترة', 'observation'),
        premise('align', 'الشاهد يطابق الباب وزمن الحدث المشار إليه', 'alignment'),
        premise('actor_match', 'التحقق من هوية الفاعل في سجل التشغيل'),
        premise('link', 'التقرير الفني يعزو تحرك الباب لفعل ذلك المشغل', 'mechanism'),
        premise('duty', 'المشغل مكلف بإبقاء هذا الباب مغلقا خلال الفترة'),
        premise('capacity', 'استطاعة الامتثال وحرية الاختيار'),
        premise('exception_check', 'فحص مستقل يستبعد إذن فتح استثنائي أو ظرف إنقاذ',
                key='permission', positive=False),
        norm('door_policy', 'معيار تدريبي لمراجعة خرق تعليمات التشغيل في هذه الفترة')
    ], [
        rule('partition', 3, 'subclass', 'member', 'separation'),
        rule('can_open', 3, 'member', 'design', 'hinge', blockers=('obstruction',)),
        rule('observed_opening', 4, 'sensor', 'align'),
        rule('matched_report', 4, 'expressed_opening', 'observed_opening'),
        rule('attributed_change', 5, 'matched_report', 'actor_match', 'link'),
        rule('duty_review', 6, 'attributed_change', 'duty', 'capacity',
             blockers=('permission',), law='door_policy')
    ]


def dossier(name):
    if name is None:
        return [], []
    if name in ('lamp', 'prior_crack'):
        return lamp(name == 'prior_crack')
    if name in ('count', 'rival_cues'):
        cues = [premise('count_cue', 'سجل المقام يعيّن سؤال كم مرة', 'context', key='asks_count')]
        if name == 'rival_cues':
            cues.append(premise('manner_cue', 'سجل آخر ينفي سؤال العدد لنفس الوقوع',
                                'context', key='asks_count', positive=False))
        return cues, [rule('once_in_context', 3, 'once', 'asks_count')]
    if name == 'door':
        return door()
    if name == 'device':
        return device()
    if name == 'notice':
        return [
            premise('sent', 'سجل إرسال التنبيه', 'observation'),
            premise('received', 'وصوله إلى المشرف', 'observation'),
            premise('understood', 'فهم المشرف الخطر'),
            premise('duty', 'واجب الإيقاف مسند إلى المشرف'),
            premise('opportunity', 'الوقت والقدرة على الإيقاف'),
            premise('omitted', 'ترك الإيقاف الممكن مع بقاء الخطر', 'observation'),
            premise('free', 'فحص مستقل يستبعد الإكراه', key='coercion', positive=False),
            norm('ethics', 'معيار تجريبي للوفاء بالواجب المعلوم')
        ], [
            rule('delivery', 4, 'sent', 'received'),
            rule('aware', 4, 'delivery', 'understood'),
            rule('ethical_review', 6, 'duty', 'opportunity', 'aware', 'omitted',
                 blockers=('coercion',), law='ethics')
        ]
    if name == 'necessity':
        return [
            premise('danger', 'خطر جسيم وشيك على الطفل لم تسهم فيه إرادة الحارس'),
            premise('rescue', 'إجراء بقصد وقاية الطفل'),
            premise('minimum', 'الفعل بالقدر اللازم'),
            premise('proportion', 'التناسب مع الخطر'),
            premise('no_exit', 'تعذّر طريق بديل في الوقت المتاح', key='alternative', positive=False),
            norm('ae65', 'قانون الجرائم والعقوبات الإماراتي، فرضية الضرورة، م٦٥')
        ], [rule('necessity_review', 6, 'danger', 'rescue', 'minimum', 'proportion',
                 blockers=('alternative',), law='ae65')]
    if name == 'commission':
        return [
            premise('order', 'قرينة الأمر بالبناء في سياق العبارة', 'context'),
            premise('labor', 'السياق يصرح بانفراد البنائين بالتنفيذ', 'context',
                    key='manual', positive=False)
        ], [rule('figurative_attribution', 3, 'attribution', 'order', blockers=('manual',))]
    raise ValueError('Unknown dossier')
