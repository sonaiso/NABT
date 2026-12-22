"""Independent contrasts, provenance checks and negative controls."""
from hashlib import sha256
import json
from unittest import TestCase

from tools.grammar_catalog import morph_limits as m
from tools.grammar_catalog.fiber116_open import decode
from tools.grammar_catalog.operations import ROOT


def ids(text):
    return {x['case_id'] for x in m.diagnose(text)['alternatives']}


def comparison(text):
    row, = m.diagnose(text)['alternatives']
    return row['matrix_comparison']


class MorphLimitsTests(TestCase):
    def test_particles_and_inflection(self):
        prefix = 'أشرت إليه أن لا تفعل'
        self.assertEqual(ids(prefix), {'an_subj', 'an_ind', 'an_juss'})
        for mark, answer in [('َ', 'an_subj'), ('ُ', 'an_ind'), ('ْ', 'an_juss')]:
            self.assertEqual(ids(prefix + mark), {answer})
        self.assertEqual(ids('أعجبني ما صنعت'), {'ma_relative', 'ma_source', 'ma_indefinite'})
        self.assertEqual(ids('ما دمت حيا'), {'ma_time'})
        self.assertEqual(ids('أن يغفر لي'), {'an_present'})
        self.assertEqual(ids('أعجبني أن قمت'), {'an_past'})
        self.assertFalse(ids('أن يغفرُ لي'))

    def test_voice_does_not_identify_agent(self):
        self.assertEqual(ids('حفظ الدرس'), {'active', 'passive'})
        self.assertEqual(ids('حفظ الدرسَ'), {'active'})
        self.assertEqual(ids('حُفظ الدرس'), {'passive'})
        self.assertFalse(ids('حُفظ الدرسَ'))
        self.assertEqual(ids('مُختار'), {'chooser', 'chosen'})
        self.assertEqual(ids('مكرِم'), {'honor'})
        self.assertEqual(ids('مكرَم'), {'honored', 'honoring', 'honor_place', 'honor_time'})

    def test_template_and_spelling(self):
        self.assertEqual(comparison('وعد وعد')['citation_matches'], ['فَعْل'])
        self.assertEqual(comparison('وعد عدة')['citation_matches'], [])
        self.assertEqual(comparison('استقام استقامة')['citation_matches'], ['اِسْتِفْعَال'])
        self.assertEqual(comparison('جزأ تجزيء')['template_proposals'], ['تَفْعِيل'])
        for text in ('جزأ تجزئة', 'جزأ تجزيء', 'رد رد', 'اطمأن اطمئنان', 'دحرج دحراج',
                     'ذكر تذكرة', 'شكر شكر', 'قضى قضاء'):
            self.assertEqual(comparison(text)['citation_matches'], [], text)
        self.assertFalse(ids('وعد عُدّة'))
        self.assertFalse(ids('جزأ تجزيأ'))

    def test_paradigms_and_analogues(self):
        for text, expected in (
            ('وقى يقي', 'separated'), ('طوى يطوي', 'adjacent'),
            ('أخذ خذ', 'initial_hamza'), ('سأل سل', 'medial_hamza'),
            ('لم يردد', 'unfold'), ('لم يردّ', 'merge'), ('زلزل زلزلة', 'repeat'),
            ('دحرج دحرجة', 'q0'), ('تدحرج تدحرج', 'q1'), ('احرنجم احرنجام', 'q2_n'),
            ('اطمأن طمأنينة', 'q2_other'), ('جلبب جلببة', 'attached'),
            ('تجلبب تجلبب', 'attached_t'), ('اقعنسس اقعنساس', 'attached_s'),
            ('ليس', 'fixed'), ('كاد يكاد', 'partial'), ('نصر ينصر انصر', 'full'),
            ('مفتاح', 'tool'), ('فأس', 'axe'), ('غفور', 'intensive'), ('كريم', 'quality'),
        ):
            self.assertEqual(ids(text), {expected}, text)
        self.assertIsNone(comparison('اقعنسس اقعنساس'))
        self.assertEqual(ids('فهم فهم'), {'basra', 'kufa'})

    def test_dictionary_scope_and_nonmatches(self):
        probe = m.diagnose('بعك')
        self.assertEqual(ids('بعك'), {'neglected', 'recorded'})
        self.assertEqual(set(probe['references']), {'ayn', 'lisan'})
        self.assertTrue(all(not ref['reading_guide']['replayed'] for ref in probe['references'].values()))
        for text in ('', 'سياق آخر', 'حَُفظ الدرس', 'لم يردد.', 'لم  يردد',
                     'لم\nيردد', 'قال لم يردد', 'لم يردد لم يردد', 'ان يغفر لي', '\u200fبعك'):
            result = m.diagnose(text)
            self.assertEqual(decode(result['tape']), text)
            self.assertFalse(result['matched'])
            self.assertEqual(result['status'], 'DEFER')
            self.assertEqual(result['alternatives'], [])
            self.assertEqual(result['references'], {})
        for value in (True, {}, 1, None, 'ع' * 4097, '\ud800'):
            with self.assertRaises(ValueError):
                m.diagnose(value)

    def test_boundaries_and_source_replay(self):
        for text in ('أشرت إليه أن لا تفعل', 'أعجبني ما صنعت', 'جلبب جلببة', 'ما دمت حيا',
                     'اطمأن اطمئنان', 'حُفِظَ الدرسُ', 'بعك', 'مُخْتَار'):
            report = m.diagnose(text)
            self.assertTrue(report['matched'])
            self.assertEqual(json.loads(json.dumps(report)), report)
            self.assertEqual(report['status'], 'DEFER')
            self.assertFalse(report['exhaustive'] or report['grammar_certified'])
            self.assertIsNone(report['chosen'])
            self.assertIsNone(report['event_occurred'])
            self.assertIsNone(report['causality'])
            self.assertEqual(report['semantic_roles'], [])
            self.assertEqual(report['source_sha256'], sha256(text.encode()).hexdigest())
            for term in report['occurrences']:
                a, b = term['utf8_span']
                self.assertEqual(text.encode()[a:b].decode(), term['surface'])
            for alternative in report['alternatives']:
                self.assertFalse(alternative['selected'])
                self.assertTrue(alternative['references'])
                for key in alternative['references']:
                    span = report['references'][key].get('passage')
                    if span:
                        raw = (ROOT / 'src/nabt/data/source_evidence' / (span['source_id']+'.txt')).read_bytes()
                        passage = raw[span['start']:span['end']]
                        self.assertEqual(sha256(passage).hexdigest(), span['span_sha256'])
                        self.assertEqual(sha256(raw).hexdigest(), span['source_sha256'])
                        if key == 'an':
                            self.assertIn('أشرت إليه أن لا تفعل', passage.decode())
                        if key == 'ma':
                            self.assertIn('أعجبني ما صنعت', passage.decode())
