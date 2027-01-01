"""Boundary/counterexample tests; no native owner or archive code is imported."""
from copy import deepcopy
import random,unittest
from nabt import lafz_raw_cells as r
from nabt import alphabet,bridges,codec

def request(text,source_id='document',source_version='1'):
    raw=text.encode('utf-8')
    return raw,{'source_id':source_id,'source_version':source_version,'occurrences':[{'id':'word','byte_start':0,'byte_end':len(raw)}] if raw else []}

def run(text):
    raw,kw=request(text);return r.project(raw,**kw)

class RawProjectionTests(unittest.TestCase):
    def test_exact_fully_marked_word_in_two_named_alphabets(self):
        value=run('كَتَبَ');occ=value['occurrences'][0]
        self.assertEqual(occ['cells'],{r.NABT_ID:[84,8,4],r.MASHRU_ID:[32,72,104]})
        self.assertEqual(value['authority'],'ENCODING_ONLY');self.assertFalse(value['morphological_license'])
        self.assertEqual(r.restore(value),'كَتَبَ'.encode())
    def test_byte_codepoint_grapheme_and_cell_counts_are_distinct(self):
        value=run('شَّ');self.assertEqual(value['source']['byte_length'],6)
        self.assertEqual(len(value['codepoints']),3);self.assertEqual(len(value['profile_graphemes']),1)
        self.assertEqual(value['occurrences'][0]['cells'][r.NABT_ID],[51,48])
        self.assertEqual(value['Trace'][0]['byte_span'],[0,6]);self.assertEqual(value['Trace'][0]['cp_span'],[0,3])
    def test_mark_order_fold_retains_exact_raw_distinction(self):
        left,right=run('شَّ'),run('شَّ')
        self.assertEqual(left['occurrences'][0]['cells'],right['occurrences'][0]['cells'])
        self.assertNotEqual(left['source']['sha256'],right['source']['sha256'])
        self.assertNotEqual(left['Trace'],right['Trace'])
        self.assertEqual(r.restore(left),'شَّ'.encode());self.assertEqual(r.restore(right),'شَّ'.encode())
    def test_precomposed_and_decomposed_seats_preserve_source(self):
        for compact,expanded in [('أَ','أَ'),('إِ','إِ'),('ؤُ','ؤُ'),('ئِ','ئِ')]:
            with self.subTest(compact=compact):
                a,b=run(compact),run(expanded)
                self.assertEqual(a['occurrences'][0]['cells'],b['occurrences'][0]['cells'])
                self.assertEqual(r.restore(a),compact.encode());self.assertEqual(r.restore(b),expanded.encode())
                self.assertNotEqual(a['source']['sha256'],b['source']['sha256'])
    def test_hamza_mark_order_has_explicit_trace(self):
        a,b=run('أَ'),run('أَ');self.assertEqual(a['occurrences'][0]['cells'],b['occurrences'][0]['cells'])
        self.assertIn('EXPLICIT_HAMZA_DECOMPOSITION',b['Trace'][0]['operation'])
        self.assertEqual(r.restore(b),'أَ'.encode())
    def test_alif_and_hamza_are_never_silently_identified(self):
        self.assertEqual(run('اَ')['occurrences'][0]['cells'][r.NABT_ID],[0])
        self.assertEqual(run('ءَ')['occurrences'][0]['cells'][r.NABT_ID],[112])
    def test_no_unmarked_sukun_default(self):
        value=run('كتب');self.assertEqual(value['status'],'DEFER');self.assertIsNone(value['occurrences'][0]['cells'])
        self.assertTrue(all('MISSING_EXPLICIT_STATE' in a['needs'] for a in value['occurrences'][0]['atoms']))
    def test_missing_hamza_seat_mark_does_not_imply_kasra(self):
        self.assertEqual(run('إ')['status'],'DEFER')
    def test_ta_maqsura_madda_wasl_tanwin_are_explicit_open_rules(self):
        for text,need in [('ةَ','TA_MARBUTA_READING_RULE'),('ىَ','MAQSURA_READING_RULE'),('آ','MADDA_READING_RULE'),('ٱ','WASL_READING_RULE'),('بٌ','TANWIN_READING_RULE')]:
            with self.subTest(text=text):
                value=run(text);self.assertEqual(value['status'],'DEFER')
                self.assertIn(need,value['occurrences'][0]['atoms'][0]['needs'])
                self.assertEqual(r.restore(value),text.encode())
    def test_tatwil_and_quranic_marks_are_not_deleted(self):
        for text in ['بَـ','بَۖ','بَٰ','بَٓ']:
            value=run(text);self.assertEqual(value['status'],'DEFER');self.assertEqual(r.restore(value),text.encode())
    def test_conflicting_duplicate_marks_and_shadda_defer(self):
        for text in ['بَُ','بََ','بّ','بّْ','بَّّ','أَٔ','بَٔ','َبَ']:
            with self.subTest(text=text):self.assertEqual(run(text)['status'],'DEFER')
    def test_partial_projection_never_becomes_complete_cells(self):
        value=run('كَتبَ');occ=value['occurrences'][0]
        self.assertIsNone(occ['cells']);self.assertEqual(occ['status'],'DEFER')
        self.assertEqual(occ['atoms'][0]['status'],'PROJECTED_LOCAL')
        self.assertTrue(value['Residuals'])
    def test_no_automatic_word_boundaries(self):
        value=run('بَ تَ');self.assertEqual(value['status'],'DEFER')
        self.assertIsNone(value['occurrences'][0]['cells'])
    def test_explicit_occurrences_preserve_punctuation_and_whitespace(self):
        raw='بَ،\nتَ'.encode();kw={'source_id':'doc','source_version':'v','occurrences':[{'id':'first','byte_start':0,'byte_end':4},{'id':'second','byte_start':7,'byte_end':11}]}
        value=r.project(raw,**kw);self.assertEqual(value['status'],'PROJECTED_LOCAL')
        self.assertFalse(value['source_fully_selected']);self.assertEqual(value['Residuals'][0]['raw_hex'],'،\n'.encode().hex())
        self.assertEqual(r.restore(value),raw)
    def test_repeated_surfaces_have_distinct_occurrence_keys(self):
        raw='بَ بَ'.encode();kw={'source_id':'doc','source_version':'1','occurrences':[{'id':'a','byte_start':0,'byte_end':4},{'id':'b','byte_start':5,'byte_end':9}]}
        value=r.project(raw,**kw);a,b=value['occurrences']
        self.assertEqual(a['cells'],b['cells']);self.assertNotEqual(a['key'],b['key'])
    def test_source_id_and_version_participate_in_occurrence_identity(self):
        raw,kw=request('بَ');a=r.project(raw,**kw)
        for field in ('source_id','source_version'):
            changed={**kw,field:'different'};b=r.project(raw,**changed)
            self.assertNotEqual(a['occurrences'][0]['key'],b['occurrences'][0]['key'])
            self.assertFalse(r.verify_receipt(a,raw,**changed))
    def test_occurrence_cannot_split_utf8_scalar(self):
        raw,kw=request('بَ');kw['occurrences'][0]['byte_start']=1
        with self.assertRaisesRegex(r.ProjectionError,'SPLITS_UTF8'):r.project(raw,**kw)
    def test_occurrence_cannot_cut_profile_grapheme(self):
        raw,kw=request('بَ');kw['occurrences'][0]['byte_end']=2
        with self.assertRaisesRegex(r.ProjectionError,'SPLITS_PROFILE_GRAPHEME'):r.project(raw,**kw)
    def test_occurrence_ids_and_ranges_are_validated(self):
        raw,kw=request('بَتَ')
        for spans in [[{'id':'a','byte_start':0,'byte_end':4},{'id':'a','byte_start':4,'byte_end':8}],
                      [{'id':'a','byte_start':0,'byte_end':8},{'id':'b','byte_start':4,'byte_end':8}],
                      [{'id':'a','byte_start':False,'byte_end':8}],
                      [{'id':'a','byte_start':0,'byte_end':0}],
                      [{'id':'a','byte_start':0,'byte_end':8,'licensed':True}]]:
            with self.assertRaises(r.ProjectionError):r.project(raw,**{**kw,'occurrences':spans})
    def test_malformed_utf8_rejected_without_replacement(self):
        for raw in [b'\xff',b'\xc0\xaf',b'\xed\xa0\x80',b'\xf4\x90\x80\x80',b'\xe2\x82']:
            with self.assertRaisesRegex(r.ProjectionError,'INVALID_UTF8'):r.project(raw,source_id='d',source_version='1',occurrences=[])
    def test_raw_type_and_profile_cannot_be_guessed(self):
        for raw in ['بَ',bytearray(b'x'),True]:
            with self.assertRaises(r.ProjectionError):r.project(raw,source_id='d',source_version='1',occurrences=[])
        raw,kw=request('بَ')
        with self.assertRaisesRegex(r.ProjectionError,'UNKNOWN_PROFILE'):r.project(raw,**kw,profile_id='nabt.default')
    def test_resource_limit_is_not_linguistic_rejection(self):
        with self.assertRaises(r.ProjectionError) as found:r.project(b'x'*(r.MAX_BYTES+1),source_id='d',source_version='1',occurrences=[])
        self.assertEqual(found.exception.status,'RESOURCE_LIMIT')
    def test_expanded_cells_respect_installed_sequence_budget(self):
        with self.assertRaises(r.ProjectionError) as found:run('شَّ'*2049)
        self.assertEqual(found.exception.status,'RESOURCE_LIMIT')
        self.assertEqual(found.exception.code,'CELL_RESOURCE_LIMIT')
    def test_empty_input_has_no_fabricated_reading(self):
        value=run('');self.assertEqual(value['status'],'DEFER');self.assertEqual(r.restore(value),b'')
    def test_unknown_symbols_preserved_without_global_normalization(self):
        for text in ['ﻻَ','ﷲ','🙂','\u200d','بَ\u200f','بَ\u0000']:
            value=run(text);self.assertEqual(value['status'],'DEFER');self.assertEqual(r.restore(value),text.encode())
    def test_typed_receipt_and_trace_tampering_fail_replay(self):
        raw,kw=request('أَ');value=r.project(raw,**kw)
        mutations=[lambda x:x['source'].__setitem__('byte_length',4.0),lambda x:x.__setitem__('external_truth_established',0),lambda x:x['Trace'][0].__setitem__('input_text','ءَ'),lambda x:x['occurrences'][0]['cells'][r.NABT_ID].__setitem__(0,0),lambda x:x['profile'].__setitem__('no_missing_mark_default',False)]
        for mutate in mutations:
            changed=deepcopy(value);mutate(changed)
            self.assertFalse(r.verify_receipt(changed,raw,**kw))
            with self.assertRaises(r.ProjectionError):r.restore(changed)
    def test_rehashed_foreign_raw_request_is_not_original_source(self):
        raw,kw=request('أَ');value=run('ءَ')
        self.assertFalse(r.verify_receipt(value,raw,**kw))
    def test_fixed_seed_roundtrip_including_unsupported_unicode(self):
        rng=random.Random(480116);symbols='ابتءأإىةَُِّْ🙂 \n\u200d'
        for _ in range(200):
            text=''.join(rng.choice(symbols) for _ in range(rng.randrange(1,40)))
            raw,kw=request(text);value=r.project(raw,**kw)
            self.assertEqual(r.restore(value),raw);self.assertTrue(r.verify_receipt(value,raw,**kw))
    def test_all_direct_cells_have_independent_identity_oracle(self):
        expected_nabt='ابتثجحخدذرزسشصضطظعغفقكلمنهويء'
        expected_mashru='ءهاعحغخقكجشيضلنرطدتزسصظذثفبمو'
        for i,carrier in enumerate(expected_nabt):
            for state,mark in enumerate('َُِْ'):
                atom=r.project_cluster(carrier+mark)
                self.assertEqual(atom['cells'][r.NABT_ID],[4*i+state])
                self.assertEqual(atom['cells'][r.MASHRU_ID],[4*expected_mashru.index(carrier)+state])
    def test_installed_transports_reuse_current_codecs(self):
        value=run('شَّأَ');occ=value['occurrences'][0];transport=occ['nabt_transport']
        self.assertEqual(transport['number_codec'],bridges.NABT_NUMBER_CODEC)
        self.assertEqual(list(codec.decode_number(int(transport['number_hex'],16))),occ['cells'][r.NABT_ID])
        self.assertEqual(list(bridges.decode_bytes(bytes.fromhex(transport['utf8_pairs_hex']),transport['byte_codec'])),occ['cells'][r.NABT_ID])
        self.assertEqual(transport['authority'],'ENCODING_ONLY')
    def test_unfinished_occurrence_has_no_complete_transport(self):
        value=run('شَّب');self.assertIsNone(value['occurrences'][0]['nabt_transport'])
    def test_installed_registry_is_used_for_both_alphabets(self):
        self.assertEqual(r.ALPHABETS[r.NABT_ID],''.join(alphabet.CARRIERS))
        self.assertEqual(r.ALPHABETS[r.MASHRU_ID],''.join(bridges.get_alphabet(bridges.MASHRU_ALPHABET_ID).carriers))
        self.assertEqual(r.MAX_OUTPUT_CELLS,alphabet.MAX_CELLS)
    def test_codec_or_prototype_field_tampering_is_rejected(self):
        raw,kw=request('بَ');value=r.project(raw,**kw)
        changed=deepcopy(value);changed['occurrences'][0]['nabt_transport']['number_hex']='0x0'
        self.assertFalse(r.verify_receipt(changed,raw,**kw))
        changed=deepcopy(value);changed['prototype_sha256']='0'*64
        self.assertFalse(r.verify_receipt(changed,raw,**kw))
    def test_no_semantic_or_native_license_is_created(self):
        value=run('كَتَبَ')
        for key in ('morphological_license','ntp_native_receipt','general_python_lean_refinement','external_truth_established'):self.assertIs(value[key],False)
        self.assertEqual(value['formal_status'],'UNVERIFIED');self.assertEqual(value['semantic_authority'],'NONE')

if __name__=='__main__':unittest.main()
