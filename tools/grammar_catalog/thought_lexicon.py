"""Authored micro-lexicon. Types license constructions, never facts about a person."""
from .genus_chains import ancestors

# An inherited property describes a class in this exercise. The last column
# names an admissible relation slot, not a verified physical disposition.
TYPES = {
    'person': ('human', 'إنسان', 'يمكن أن يسند إليه فعل أو قول', 'agent'),
    'kin_person': ('person', 'قريب', 'رابطة قرابة في الوصف', 'relative'),
    'drink': ('physical', 'شراب', 'مادة سائلة في القراءة المختارة', 'drinkable'),
    'food': ('physical', 'طعام', 'مادة غذائية في القراءة المختارة', 'edible'),
    'barrier': ('physical', 'حاجز', 'يفصل موضعين في النموذج', 'openable'),
    'physical': ('perceptible', 'جسم', 'ذو امتداد', 'physical_subject'),
    'value': ('intelligible', 'مفهوم تقويمي', 'يقبل الحمل في حكم تقويمي', 'value_subject'),
    'temperature': ('sensible_attribute', 'وصف حسي', 'كيفية محسوسة', 'physical_predicate'),
    'evaluation': ('abstract_attribute', 'وصف تقويمي', 'تقويم مقامي', 'value_predicate'),
    'organic': ('need', 'حاجة عضوية', 'وصف بدني أو غاية إشباعه', 'bodily_cue'),
    'survival': ('orientation', 'مظهر بقاء', 'دفع ضرر أو طلب أمن', 'safety_cue'),
    'kin': ('orientation', 'مظهر نوع', 'صلة أو رعاية أو ألفة', 'affiliation_cue'),
    'reverence': ('orientation', 'مظهر تقديس', 'تعظيم أو خشوع', 'reverence_cue'),
    'danger': ('perceptible', 'مصدر خطر محتمل', 'شيء موصوف في المشهد', 'feared'),
    'speech': ('operator', 'قول', 'نسبة كلام', 'quote'),
    'purpose': ('operator', 'تعليل', 'صلة معلنة في العبارة', 'reason'),
    'marker': ('operator', 'تعبير ثان', 'بيان تال', 'clarify'),
    'negative': ('operator', 'نفي', 'يقيّد الإسناد', 'negate'),
    'direction': ('operator', 'اتجاه', 'يقيّد متعلق الخوف', 'direct'),
    'complement': ('operator', 'متمم', 'مدخل إلى المقول', 'embed'),
    'action': ('predicate', 'حدث', 'يقبل إسنادًا', 'predicate'),
}
PARENTS = ancestors([(k, v[0]) for k, v in TYPES.items()], list(TYPES))
# A class property is inherited only across its actual, witnessed link.
GENERAL = {'human': 'طرف في خطاب إنساني محتمل', 'physical': 'ذو امتداد في النموذج',
           'intelligible': 'موضوع لتصور غير حسي', 'perceptible': 'موضوع إدراك حسي',
           'orientation': 'وجه مقترح لتفسير الدافع', 'need': 'حاجة مذكورة',
           'operator': 'قيد في التركيب', 'predicate': 'يطلب مسندًا إليه',
           'sensible_attribute': 'وصف لمحسوس', 'abstract_attribute': 'وصف لمعقول'}
WORDS = {
    'person': 'مريم سلمى سليم خالد هند زيد فاطمة أحمد الحارس الطفل المؤمن أنا',
    'kin_person': 'أبي أمي ابني ابنتي أخي أبيه أمه ابنه ابنته أخاه أباه أخته أسرته أهلي',
    'drink': 'الماء ماء الحليب اللبن العصير',
    'food': 'الخبز الطعام التفاح التمر',
    'barrier': 'الباب النافذة',
    'physical': 'الحجر الحديد الثلج',
    'value': 'العدل العدالة الصدق الوفاء الأمانة المساواة الرحمة الحرية الظلم الكذب',
    'temperature': 'بارد باردة دافئ دافئة ساخن ساخنة حار حارة',
    'evaluation': 'فضيلة قيمة واجب رذيلة مبدأ',
    'organic': 'العطش الجوع الظمأ النعاس الارتواء الشبع عطش عطشان عطشى جائع جائعة',
    'survival': 'الخطر الخوف الأمان السلامة النجاة خوفا خائف خائفة',
    'kin': 'الشوق الحنين المودة الألفة الرعاية شوقي مشتاق مشتاقة',
    'reverence': 'الخشوع التقديس التعظيم العبادة الإجلال خاشع خاشعة',
    'danger': 'النار الغرق الذئب',
    'speech': 'قال قالت',
    'purpose': 'بسبب بدافع لأنني طلبا',
    'marker': 'أعني أقصد مرادي قصدي',
    'negative': 'لا لم لن ليس ليست',
    'direction': 'من على',
    'complement': 'أنني أن إن',
}
# Actor person, relation, required slot on the other term, compatible
# declared reason classes. The slot is checked before linking.
FRAMES = {}
for _relation, _first, _third, _slot, _reasons in [
    ('quenched', 'ارتويت', '', None, ()),
    ('satiated', 'شبعت', '', None, ()),
    ('escaped', 'نجوت', '', None, ()),
    ('connected', 'تواصلت', '', None, ()),
    ('humbled', 'خشعت', '', None, ()),
    ('drink', 'أشرب', 'شرب شربت يشرب تشرب', 'drinkable', ('organic',)),
    ('eat', 'آكل', 'أكل أكلت يأكل تأكل', 'edible', ('organic',)),
    ('run', 'أهرب', 'هرب هربت يهرب تهرب', None, ('survival',)),
    ('protect', 'أحمي', 'حمى يحمي تحمي', 'person', ('survival', 'kin')),
    ('embrace', 'أعانق', 'عانق عانقت يعانق تعانق', 'person', ('kin',)),
    ('prostrate', 'أسجد', 'سجد سجدت يسجد تسجد', None, ('reverence',)),
    ('pray', 'أصلي', 'صلى يصلي تصلي', None, ('reverence',)),
    ('fear', 'أخاف', 'خاف خافت يخاف تخاف', 'directed', ('survival', 'kin')),
    ('want', 'أريد', 'أراد أرادت يريد تريد', 'motive', ()),
    ('open', 'أفتح', 'فتح فتحت يفتح تفتح', 'openable', ()),
]:
    for _surface in [_first] + _third.split():
        FRAMES[_surface] = (_surface == _first, _relation, _slot, _reasons)
FRAMES['أرتو'] = FRAMES['ارتويت']  # licensed here only in لم أرتو
WORDS['action'] = ' '.join(FRAMES)
LEX = {w: k for k, values in WORDS.items() for w in values.split()}
MOTIVES = {'organic', 'survival', 'kin', 'reverence'}
# Only these forms have a checked vocalized branch. Unpointed text
# supplies a surface hypothesis, not a unique morphological reading.
POINTED = {'فَتَحَ': 'فتح', 'شَرِبَ': 'شرب', 'سَجَدَ': 'سجد', 'قَالَ': 'قال',
           'أَخَافُ': 'أخاف', 'أَشْرَبُ': 'أشرب', 'الْمَاءَ': 'الماء',
           'الْمَاءُ': 'الماء', 'بَارِدٌ': 'بارد', 'الْبَابَ': 'الباب'}

# Link an explicitly named goal to a mode of orientation. These bridges
# are hypotheses of the exercise. A later self-report is a separate fact.
GOAL = {
    ('drink', 'organic'): ('الارتواء', 'quenched'),
    ('eat', 'organic'): ('الشبع', 'satiated'),
    ('run', 'survival'): ('النجاة', 'escaped'),
    ('embrace', 'kin'): ('الصلة', 'connected'),
    ('pray', 'reverence'): ('الخشوع', 'humbled'),
    ('prostrate', 'reverence'): ('الخشوع', 'humbled')
}
REASONS = {
    'drink': 'العطش الظمأ عطشان عطشى الارتواء عطش',
    'eat': 'الجوع الشبع جائع جائعة',
    'run': 'الخطر الأمان السلامة النجاة الخوف خوفا خائف خائفة',
    'embrace': 'الشوق الحنين الألفة الرعاية المودة شوقي مشتاق مشتاقة',
    'pray': 'الخشوع العبادة الإجلال التقديس التعظيم خاشع خاشعة',
}
REASONS['prostrate'] = REASONS['pray']

# Domains of a lexical proposal, not of the speaker's actual experience.
DOMAINS = {
    'human': 'person', 'physical': 'world', 'perceptible': 'world',
    'sensible_attribute': 'world', 'intelligible': 'shared',
    'abstract_attribute': 'shared', 'need': 'person', 'orientation': 'person',
    'operator': 'discourse', 'predicate': 'event',
}
CUE_TYPES = {**{k: k for k in MOTIVES}, 'kin_person': 'kin',
             'temperature': 'sensory', 'value': 'abstract',
             'marker': 'clarification', 'negative': 'negation'}

# A bounded extension developed against needs_minimal. The second set of short
# clauses is reserved for evaluation. No sentence or model output is a rule.
def register(kind, forms):
    for surface in forms.split():
        if LEX.setdefault(surface, kind) != kind:
            raise ValueError('Ambiguous extension '+surface)


register('person', 'عمر علي يوسف محمد سعيد سامي ناصر ياسر خالد مازن فادي كريم سمير طارق زياد عادل بلال وليد آدم حازم مصطفى فارس رامي يونس يحيى أمين مالك أنس سالم سعد زين عمرو أيمن عمار باسم هاني رائد أسامة صالح إبراهيم أمجد حسان يزن بشير حمزة وسام معاذ حسام')
register('person', 'ليلى نور سعاد ندى رنا ريما ريم هدى نورة نورا هناء دينا رقية سمية أمل سارة سمر صفاء دلال رباب فاطمة حنان مها زينب لبنى منى سلوى خديجة رانيا دعاء خولة هالة مي لمى آمنة لينا ميساء وفاء علياء سحر نجلاء لمياء ملك أسماء جنى دانا عائشة رشا ناديا بثينة')
register('person', 'الرجل المرأة الصبي البنت الفتاة الطفلة الطالب الطالبة التلميذ التلميذة المعلم المعلمة الطبيب الطبيبة العابد العجوز المسافر السائق العامل العداء المصلي الجندي الصغير الرضيع الراعي الفلاح')
register('kin_person', 'الأب الأم الأخت الأخ الأبناء والده والدته والدتي والدي أخيها أخيه أخته أختها أمها أباها ابنها ابنتها طفلها طفله طفلتي طفلي أبنائي أبنائه جده جدته حفيده زوجته زوجها والدها والديه أولاده صغيرها صغيره أخاها أخي ابنته ولده ولدها أهله أهلها عائلته عائلتها صديقه صديقته صديقي صديقتي')
register('danger', 'الظلام العاصفة الكلب المرض الموت الخسارة الفشل العقاب الحرب الفقر السقوط الأسد اللص العدو المطر الرعد البرد الأذى')
register('physical', 'الجو الهواء الرمل الثوب الصخر المعدن السطح القماش الحرير الورق الجدار الزجاج الصوف التراب الحصى الحساء البحر الطقس الندى النسيم المساء النهار الليل الشمس السماء الصوت الضوء العطر الورد الزهرة الوردة الرائحة المسك الثلج العسل الفلفل الملح السكر الطريق المنظر الغرفة')
register('temperature', 'شديد خشن خشنة ناعم ناعمة أملس ملساء لين لينة صلب صلبة رقيق رقيقة مرتفع مرتفعة عال عالية عالٍ منخفض منخفضة خافتة مسموع مسموعة عذب عذبة حلو حلوة مالح مالحة مر مرة حامض حامضة طيب طيبة زكي زكية فواح فواحة عطرة قوي قوية لامع لامعة ساطع ساطعة أحمر حمراء أبيض بيضاء زرقاء أزرق صاف صافية شفاف شفافة باردة فاترة فاتر رطب رطبة جاف جافة معتدل معتدلة')
register('value', 'الإخلاص الكرم الشجاعة الصبر الكرامة الغدر الخيانة الجود التواضع الاحترام الظلم البخل العفو التعاون التسامح الإحسان العلم الحق السلام الأمانة')
register('evaluation', 'حسنة محمودة مذموم مذمومة عيب قبيح قبيحة ضرورة شرف خير شر حق ظلم واجبة نبيلة عدل')
register('drink', 'الشاي القهوة الشراب الليمون')
register('food', 'التفاحة تفاحة الرغيف رغيفا رغيف الخبزة اللحم الأرز السمك الفاكهة الفواكه التمرة تمرة تمرا طعاما خبزا العنب البرتقالة وجبته وجبتها الفطور الغداء العشاء التمرات')
register('drink', 'ماء حليبا لبنا عصيرا الدواء')
register('organic', 'جوعان ظمآن ظمأى متعب متعبة نعسان مرهق مرهقة')
register('purpose', 'لدافع بغرض رغبة لأجل اتقاء')
register('complement', 'لله إليه إليها منه منها به بها للرب')
for adjective in 'نبيل محمود حسن جميل أمين صادق عادل كريم شجاع رحيم صبور وفي مخلص متواضع حكيم نزيه صالح محترم طيب مجتهد ظالم كاذب'.split():
    for form in (adjective, adjective+'ة', adjective+'ا'):
        # A lexical name and an adjective may share the spelling. Do not
        # overwrite the stored reading or infer the intended one by score.
        if form not in LEX:
            LEX[form] = 'evaluation'

# Verb lexemes inherit the declared argument slot and permitted *candidate*
# orientations. The form has to be in the declared person paradigm as well.
for src, singular, explicit in [
        ('أشرب', 'أرتشف', 'ارتشف ارتشفت يرتشف ترتشف'),
        ('آكل', 'أتناول', 'تناول تناولت يتناول تتناول أكلت تأكل يأكل'),
        ('أهرب', 'أركض أجري أفر أعدو', 'ركض ركضت يركض تركض جرى جرت يجري تجري فر فرت يفر تفر عدا يعدو تعدو'),
        ('أعانق', 'أحتضن أضم', 'احتضن احتضنت يحتضن تحتضن ضم ضمت يضم تضم'),
        ('أخاف', 'أخشى', 'خشي خشيت يخشى تخشى'),
        ('أصلي', '', 'صلت يصل تصل'),
        ('أسجد', '', 'يسجد تسجد'),
    ]:
    for first, forms in [(True, singular), (False, explicit)]:
        for form in forms.split():
            register('action', form)
            FRAMES[form] = (first, *FRAMES[src][1:])
POINTED.update({'يصلِّ': 'يصل', 'تصلِّ': 'تصل'})
# A direct accusative reason or a lexical prepositional phrase can bind
# without an independent connector. Bare nominative cues cannot do so.
ATTACHED = {}
for rel, words in {
    'drink': 'عطشا ظمأ للارتواء للعطش للظمأ ليرتوي لترتوي لأرتوي',
    'eat': 'جوعا للجوع للشبع ليشبع لتشبع لأشبع',
    'run': 'خوفا هربا فزعا للنجاة للأمان للسلامة للخوف للهرب',
    'embrace': 'شوقا حبا حنانا محبة للشوق للمودة للحنين',
    'pray': 'تعبدا خشوعا تعظيما إجلالا تقربا للعبادة للخشوع للتقرب',
}.items():
    family, = [f for action,f in GOAL if action == rel]
    register(family, words)
    REASONS[rel] += ' '+words
    for form in words.split():
        ATTACHED[form] = family
REASONS['prostrate'] = REASONS['pray']
