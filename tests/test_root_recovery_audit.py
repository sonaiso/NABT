"""Scope: proposal generation/replay, not lexical licensing or NTP acceptance."""
import unittest
try:
    from tools.root_recovery_audit import Inverse, align, replay, atoms, AUTHORITY
except ModuleNotFoundError:
    from root_recovery import Inverse, align, replay, atoms, AUTHORITY
class RootRecoveryAuditTest(unittest.TestCase):
    def test_initial_weak_productive_contrast(self):
        # Independent school witnesses: Ibn Jinni, Munsif, ch. initial waw.
        model=Inverse().fit([('يَعِدُ','وعد','V')])
        rs={r[0] for r in model.candidates('يَزِنُ','V')}
        self.assertIn('وزن',rs)
        self.assertNotIn('خزن',rs) # no arbitrary consonant insertion
    def test_middle_weak_preserve_both(self):
        model=Inverse().fit([('قَالَ','قول','V'),('بَاعَ','بيع','V')])
        rs={r[0] for r in model.candidates('سَارَ','V')}
        self.assertIn('سور',rs)
        self.assertIn('سير',rs)
    def test_final_weak(self):
        model=Inverse().fit([('رَمَى','رمي','V')])
        self.assertIn('هدي',{x[0] for x in model.candidates('هَدَى','V')})
    def test_gemination_span_does_not_duplicate_source(self):
        a=atoms('مَدَّ')
        self.assertEqual(a[1][2:4],a[2][2:4])
        self.assertEqual(a[1][0]+a[2][0],'دد')
    def test_shadda_root_trace(self):
        model=Inverse().fit([('مَدَّ','مدد','V')])
        r=next(x for x in model.candidates('رَدَّ','V') if x[0]=='ردد')
        d=model.describe('رَدَّ',r[-1]);self.assertEqual(d['state'],'DEFER')
        self.assertEqual(d['authority'],AUTHORITY)
        self.assertEqual(bytes.fromhex(d['raw_utf8_hex']).decode(),'رَدَّ')
        self.assertEqual(d['trace'][1]['source_utf8'],d['trace'][2]['source_utf8'])
    def test_removed_slot_no_fabricated_span(self):
        model=Inverse().fit([('يَعِدُ','وعد','V')])
        r=next(x for x in model.candidates('يَزِنُ','V') if x[0]=='وزن')
        d=model.describe('يَزِنُ',r[-1])
        self.assertIsNone(d['trace'][0]['source_utf8'])
        self.assertEqual(d['trace'][0]['radical'],'و')
        self.assertTrue(d['missing'])
    def test_nonweak_missing_not_invented(self):
        self.assertFalse(align('كَتَ','كتب','V'))
    def test_literal_guard(self):
        p=align('يَعِدُ','وعد','V')[0]
        self.assertIsNone(replay(p,'بَعِدُ'))
    def test_trace_decomposed_hamza(self):
        a=atoms('أَخَذَ')
        self.assertEqual(a[0][0],'ء')
        self.assertEqual(a[0][2:4],(0,3))
    def test_scope_assimilation_only_hypothesis(self):
        model=Inverse().fit([('اتَّصَلَ','وصل','V')])
        rs={r[0]:r for r in model.candidates('اتَّقَلَ','V')}
        self.assertIn('وقل',rs) # formal analogical hypothesis only, not attestation
        d=model.describe('اتَّقَلَ',rs['وقل'][-1])
        self.assertEqual(d['state'],'DEFER')
    def test_no_empty_pattern(self):
        self.assertFalse(align('','قول','V'))
if __name__=='__main__':unittest.main()
