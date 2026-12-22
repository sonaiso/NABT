"""Finite contrast probes for relations.analyze. No independent admission or CLI."""
from dataclasses import asdict, dataclass
from hashlib import sha256
import json
from unicodedata import normalize

from nabt.learning.source_evidence import SourceStore
from tools.arabic_training.source_reading import compatible
from . import catalog, masdar_matrix
from .fiber116_open import encode
from .operations import exact_terms
from .retrieval import _text


# Arabic labels identify the relevant section of a book, not a verified occurrence.
_SHADHA = 'https://www.arabic-keyboard.info/books/ar/read-book/شذا-العرف-في-فن-الصرف'
_BOOK = 'الحملاوي، شذا العرف، '
_WEB = {
    'weak': (_BOOK + 'إسناد الأفعال إلى الضمائر', _SHADHA),
    'forms': (_BOOK + 'أوزان الرباعي وملحقاته', _SHADHA),
    'tense': (_BOOK + 'الجمود والتصريف', _SHADHA),
    'voice': (_BOOK + 'البناء للفاعل والمفعول', _SHADHA),
    'origin': (_BOOK + 'الجمود والاشتقاق', _SHADHA),
    'noun': (_BOOK + 'مصادر الثلاثي وغير الثلاثي وتنبيهاتها', _SHADHA),
    'when_where': (_BOOK + 'اسما الزمان والمكان', _SHADHA),
    'derived': (_BOOK + 'اسم الفاعل واسم المفعول والصفة المشبهة واسم الآلة', _SHADHA),
    'an': ('ابن هشام، مغني اللبيب، أن المفسرة', 'https://books.rafed.net/view/1842/page/33'),
    'past': ('ابن هشام، مغني اللبيب، الموصول الحرفي', 'https://ablibrary.net/book_content/b/11479/74?lang=ar'),
    'ma': ('محمود صافي، الجدول في إعراب القرآن، الدخان ٣٣', 'https://khzanah.com/books/22916/text/ar/337'),
    'time': ('أوضح المسالك، باب كان وأخواتها، مريم ٣١', 'https://khzanah.com/books/11825?pageIndex=92'),
    'ayn': ('العين، باب العين والكاف والباء', 'https://khzanah.com/books/1682?pageIndex=68'),
    'lisan': ('ابن منظور، لسان العرب، مادة بعك', 'https://www.islamweb.net/ar/library/content/122/568/بعك'),
    'quad': ('شرح ابن عقيل، أبنية المصادر', 'https://lib.rafed.net/view.php?b_id=1870&type=c_fbook'),
    'rest': ('الرازي، مختار الصحاح، ط م ن', 'https://d1.islamhouse.com/data/ar/ih_books/single_01/ar_Mukhtar_Assihah.pdf#page=200'),
}

# One-based physical lines, both ends included. Vocalization is editorial.
_WINDOWS = {
    'waw': ('sibawayhi', 16404, 16408),
    'replace': ('ibn_aqil', 10114, 10119),
    'gem': ('sibawayhi', 14385, 14411),
    'attach': ('sibawayhi', 19133, 19138),
    'added': ('sibawayhi', 21125, 21127),
    'extra_s': ('sibawayhi', 16687, 16690),
    'regular': ('ibn_aqil', 5618, 5623),
    'heard': ('ibn_aqil', 5578, 5580),
    'hamza': ('ibn_aqil', 5598, 5599),
    'calm': ('mukhtar_sihah', 7616, 7617),
    'an': ('mughni', 581, 624),
    'past': ('mughni', 9527, 9530),
    'ma': ('mughni', 13128, 13135),
    'time': ('ibn_aqil', 1881, 1883),
    'agent': ('qatr', 358, 359),
    'subjunctive': ('qatr', 100, 101),
    'patient': ('qatr', 365, 365),
    'passive': ('qatr', 240, 245),
}


def _references(keys):
    result = {}
    for key in sorted(keys):
        result[key] = {}
        if key in _WEB:
            title, url = _WEB[key]
            result[key]['reading_guide'] = {'title': title, 'url': url, 'replayed': False}
    local = keys & _WINDOWS.keys()
    if not local:
        return result
    ids = {_WINDOWS[k][0] for k in local}
    pins = {}
    for registry, field in (('classical_rule_inventory_v1', 'raw_sha256'),
                            ('construction_supplementary_sources_v2', 'source_sha256')):
        path = f'{catalog.SOURCE_DIR}/{registry}.json'
        raw = catalog._read(catalog.ROOT, path)
        if sha256(raw).hexdigest() != catalog.INPUT_SHA256[path]:
            raise ValueError('Morphology source registry changed')
        for item in json.loads(raw)['sources']:
            if item['source_id'] in ids:
                pins[item['source_id']] = item[field]
    directory = catalog.ROOT / catalog.SOURCE_DIR
    if any((directory / f'{key}.txt').resolve() != directory / f'{key}.txt' for key in ids):
        raise ValueError('Unexpected morphology source path')
    books = SourceStore.from_directory(directory, pins)
    for key in sorted(local):
        book, first, last = _WINDOWS[key]
        stops = catalog._line_offsets(books.sources[book].raw_bytes)
        span = books.span(book, stops[first - 1], stops[last])
        result[key]['passage'] = dict(asdict(span), lines_inclusive=[first, last])
    return result


@dataclass(frozen=True)
class Probe:
    case_id: str
    exemplar: str
    reading: str
    condition: str
    refs: str
    # Only verb + citation-noun probes with independent morphological premises.
    comparison: tuple = ()


_PROBES = (
    Probe('waw_keep', 'وَعَدَ وَعْد', 'مثال واوي', 'بقاء الواو في مصدر الوعد', 'weak waw',
          ('وعد', 'فَعَلَ', 'متعدٍّ')),
    Probe('waw_drop', 'وَعَدَ عِدَة', 'مثال واوي', 'حذف الفاء وتعويضها بالتاء في هذا الوجه', 'weak replace',
          ('وعد', 'فَعَلَ', 'متعدٍّ')),
    Probe('hollow', 'اِسْتَقَامَ اِسْتِقَامَة', 'أجوف مزيد', 'تعويض التاء في مصدر استفعل', 'noun',
          ('قوم', 'اِسْتَفْعَلَ', None)),
    Probe('defective', 'قَضَى قَضَاء', 'ناقص', 'سماعي في تقسيم الحملاوي', 'noun',
          ('قضي', 'فَعَلَ', 'متعدٍّ')),
    Probe('separated', 'وَقَى يَقِي', 'لفيف مفروق', 'يتغير أوله وآخره بحسب الصيغة', 'weak'),
    Probe('adjacent', 'طَوَى يَطْوِي', 'لفيف مقرون', 'تجري اللام مجرى الناقص', 'weak'),
    Probe('initial_hamza', 'أَخَذَ خُذْ', 'مهموز الفاء', 'حذف خاص بأمر أخذ', 'weak'),
    Probe('medial_hamza', 'سَأَلَ سَلْ', 'مهموز العين', 'إسقاط الهمزة في الأمر عند الابتداء', 'weak'),
    Probe('final_hamza', 'جَزَّأَ تَجْزِئَة', 'مهموز اللام', 'معاملة المهموز معاملة المعتل في تفعلة', 'noun hamza',
          ('جزأ', 'فَعَّلَ', None)),
    Probe('final_hamza_long', 'جَزَّأَ تَجْزِيء', 'مهموز اللام', 'تفعيل مع ضبط كرسي الهمزة بحسب موضعها', 'noun hamza',
          ('جزأ', 'فَعَّلَ', None)),
    Probe('doubled', 'رَدَّ رَدّ', 'مضعف ثلاثي', 'وزن فَعْل قبل الإدغام', 'noun',
          ('ردد', 'فَعَلَ', 'متعدٍّ')),
    Probe('unfold', 'لَمْ يَرْدُدْ', 'فك التضعيف', 'مع الجزم بالسكون', 'weak gem'),
    Probe('merge', 'لَمْ يَرُدَّ', 'إدغام', 'وجه في جزم المضعف', 'weak gem'),
    Probe('repeat', 'زَلْزَلَ زَلْزَلَة', 'مضعف رباعي', 'أصلان يتكرران على الترتيب', 'forms noun',
          ('زلزل', 'فَعْلَلَ', None)),
    Probe('q0', 'دَحْرَجَ دَحْرَجَة', 'رباعي مجرد', 'فعللة قياسي', 'regular quad',
          ('دحرج', 'فَعْلَلَ', None)),
    Probe('q0_heard', 'دَحْرَجَ دِحْرَاج', 'رباعي مجرد', 'فعلال مسموع في شرح ابن عقيل', 'regular quad',
          ('دحرج', 'فَعْلَلَ', None)),
    Probe('q1', 'تَدَحْرَجَ تَدَحْرُج', 'رباعي مزيد بحرف', 'زيادة التاء', 'regular forms',
          ('دحرج', 'تَفَعْلَلَ', None)),
    Probe('q2_n', 'اِحْرَنْجَمَ اِحْرِنْجَام', 'رباعي مزيد بحرفين', 'الجيم والميم أصليتان', 'forms added',
          ('حرجم', 'اِفْعَنْلَلَ', None)),
    Probe('q2_double', 'اِطْمَأَنَّ اِطْمِئْنَان', 'رباعي مزيد بحرفين', 'تكرير اللام الأخيرة وتغير كرسي الهمزة', 'forms rest calm',
          ('طمأن', 'اِفْعَلَلَّ', None)),
    Probe('q2_other', 'اِطْمَأَنَّ طُمَأْنِينَة', 'لفظ آخر للسكون', 'مذكور مع الاطمئنان في المختار', 'rest calm'),
    Probe('attached', 'جَلْبَبَ جَلْبَبَة', 'ملحق بدحرج', 'الباء الثانية للإلحاق', 'forms attach'),
    Probe('attached_t', 'تَجَلْبَبَ تَجَلْبُب', 'ملحق بتدحرج', 'المصدر مقترح بالقياس على وزن الملحق به', 'forms added noun'),
    Probe('attached_s', 'اِقْعَنْسَسَ اِقْعِنْسَاس', 'ملحق باحرنجم', 'إحدى السينين للإلحاق', 'forms added extra_s'),
    Probe('rare', 'ذَكَّرَ تَذْكِرَة', 'نادر في بابه', 'تفعلة من فعّل صحيح اللام عند الحملاوي', 'noun',
          ('ذكر', 'فَعَّلَ', None)),
    Probe('heard', 'شَكَرَ شُكْر', 'سماعي', 'مصدر المتعدي في هذا المثال', 'heard noun',
          ('شكر', 'فَعَلَ', 'متعدٍّ')),
    Probe('neglected', 'بعك', 'تقليب مهمل', 'في باب العين والكاف والباء من العين فقط', 'ayn'),
    Probe('recorded', 'بعك', 'مادة معجمية', 'ذكر ابن منظور استعمال الفعل في الضرب بالسيف', 'lisan'),
    Probe('basra', 'فَهِمَ فَهْم', 'المصدر أصل', 'مذهب البصريين في أصل الاشتقاق', 'origin'),
    Probe('kufa', 'فَهِمَ فَهْم', 'الفعل أصل', 'مذهب الكوفيين في أصل الاشتقاق', 'origin'),
    Probe('fixed', 'لَيْسَ', 'فعل جامد', 'الملازم لصيغة الماضي في باب النفي', 'tense'),
    Probe('partial', 'كَادَ يَكَادُ', 'ناقص التصرف', 'معنى المقاربة', 'tense'),
    Probe('full', 'نَصَرَ يَنْصُرُ اُنْصُرْ', 'تام التصرف', 'ماض ومضارع وأمر', 'tense'),
    Probe('an_present', 'أَنْ يَغْفِرَ لِي', 'أن مصدرية', 'نصب المضارع في المثال المقيد', 'subjunctive'),
    Probe('an_past', 'أَعْجَبَنِي أَنْ قُمْتَ', 'أن مصدرية', 'سبك الماضي مع أن من غير نصب للماضي', 'past'),
    Probe('an_subj', 'أَشَرْتُ إِلَيْهِ أَنْ لَا تَفْعَلَ', 'أن مصدرية', 'النصب مع لا النافية', 'an'),
    Probe('an_ind', 'أَشَرْتُ إِلَيْهِ أَنْ لَا تَفْعَلُ', 'أن تفسيرية', 'الرفع مع لا النافية عند مثبتي التفسيرية', 'an'),
    Probe('an_juss', 'أَشَرْتُ إِلَيْهِ أَنْ لَا تَفْعَلْ', 'أن تفسيرية', 'الجزم مع لا الناهية عند مثبتي التفسيرية', 'an'),
    Probe('ma_source', 'أَعْجَبَنِي مَا صَنَعْتَ', 'ما مصدرية', 'تقدير الصنع بلا عائد على القول بالحرفية', 'ma'),
    Probe('ma_relative', 'أَعْجَبَنِي مَا صَنَعْتَ', 'ما موصولة', 'تقدير الذي صنعته بعائد محذوف', 'ma'),
    Probe('ma_indefinite', 'أَعْجَبَنِي مَا صَنَعْتَ', 'ما نكرة موصوفة', 'تقدير شيء صنعته عند مجيزي هذا الوجه', 'ma'),
    Probe('ma_time', 'مَا دُمْتُ حَيًّا', 'ما مصدرية ظرفية', 'تقدير المدة في سياق مريم ٣١', 'time'),
    Probe('active', 'حَفِظَ الدَّرْسَ', 'بناء للمعلوم', 'الدرس مفعول به على تقدير فاعل مستتر', 'voice'),
    Probe('passive', 'حُفِظَ الدَّرْسُ', 'بناء للمجهول', 'الدرس نائب فاعل، ولا تعيين للحافظ', 'voice passive'),
    Probe('chooser', 'مُخْتَار', 'اسم فاعل', 'من يختار', 'derived'),
    Probe('chosen', 'مُخْتَار', 'اسم مفعول', 'من وقع عليه الاختيار', 'derived'),
    Probe('honor', 'مُكْرِم', 'اسم فاعل', 'كسر ما قبل الآخر', 'agent derived'),
    Probe('honored', 'مُكْرَم', 'اسم مفعول', 'فتح ما قبل الآخر على قراءة المكرَم', 'patient derived'),
    Probe('honoring', 'مُكْرَم', 'مصدر ميمي', 'إذا قصد الإكرام نفسه', 'noun'),
    Probe('honor_time', 'مُكْرَم', 'اسم زمان', 'زمن الإكرام بقرينة', 'when_where'),
    Probe('honor_place', 'مُكْرَم', 'اسم مكان', 'موضع الإكرام بقرينة', 'when_where'),
    Probe('sold', 'مَبِيع', 'اسم مفعول', 'إعلال الأجوف اليائي', 'derived'),
    Probe('quality', 'كَرِيم', 'صفة مشبهة', 'عند قصد الثبوت في الوصف', 'derived'),
    Probe('intensive', 'غَفُور', 'صيغة مبالغة', 'عند قصد المبالغة في المغفرة', 'derived'),
    Probe('tool', 'مِفْتَاح', 'اسم آلة مشتق', 'على مفعال في استعمال الأداة', 'derived'),
    Probe('axe', 'فَأْس', 'اسم آلة جامد', 'التسمية بالآلة مستقلة عن الاشتقاق', 'derived'),
)


def _compare(probe):
    root, form, usage = probe.comparison
    templates = masdar_matrix.propose(root, form, usage=usage)
    noun = probe.exemplar.split()[1]
    return dict(root_hypothesis=root, form=form, usage=usage,
                template_proposals=list(templates),
                citation_matches=[p for p in templates
                                  if normalize('NFC', masdar_matrix.realize(root, p)) == normalize('NFC', noun)])


def diagnose(text: str) -> dict:
    """Match only whole examples. Missing marks allow alternatives, never a choice."""
    _text(text, 'text', maximum=8192)
    terms = exact_terms(text)
    words = [term['surface'] for term in terms]
    rows, keys = [], set()
    if ' '.join(words) == text:
        for probe in _PROBES:
            example = probe.exemplar.split()
            if len(words) != len(example) or not all(map(compatible, words, example)):
                continue
            refs = probe.refs.split()
            keys.update(refs)
            rows.append(dict(case_id=probe.case_id, exemplar=probe.exemplar,
                             reading=probe.reading, condition=probe.condition,
                             references=refs, selected=False,
                             matrix_comparison=_compare(probe) if probe.comparison else None))
    return dict(schema='nabt.morph.limits.v1', source_sha256=sha256(text.encode()).hexdigest(),
                occurrences=terms, tape=encode(text), matched=bool(rows),
                alternatives=rows, references=_references(keys),
                authority='DIAGNOSTIC_ONLY', status='DEFER', exhaustive=False, chosen=None,
                human_review=False, semantic_roles=[], event_occurred=None, causality=None,
                intention=None, responsibility=None, grammar_certified=False,
                missing=['CONTEXTUAL_READING', 'INDEPENDENT_EVIDENCE'] if rows else ['NO_MATCH_IN_PROBES'])
