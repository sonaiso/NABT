"""Fiber116 can enter only through NTP and the standard replay gate."""

from copy import deepcopy
from hashlib import sha256
import unittest

from tools.grammar_catalog import gateway, gateway_routes, ntp


OP = 'fiber116'
TEXT = 'يُكْرَمُ الْفَائِزُ إِلَّا الْغَائِبَ. الْفَائِزُ خَالِدٌ. الْغَائِبُ سَالِمٌ. خَالِدٌ، هَلْ يُكْرَمُ؟'
SCOPED = 'لِكُلِّ صِفَةٍ شَخْصٌ وَاحِدٌ وَالْأَسْمَاءُ مُتَمَايِزَةٌ. ' + TEXT


class Fiber116GatewayTests(unittest.TestCase):
    def test_no_public_alias_or_caller_granted_evidence(self):
        request = ntp.request(OP, {'text': TEXT})
        self.assertEqual(request, {'schema': 'nabt.io.request.v1', 'route': 'ntp',
                                   'payload': {'operation': OP, 'input': {'text': TEXT}}})
        with self.assertRaises(ValueError):
            gateway.validate_request(dict(request, route=OP, payload={'text': TEXT}))
        with self.assertRaises(ValueError):
            gateway_routes.execute(OP, {'text': TEXT})
        for key, value in (
            ('authority', 'LICENSED'), ('model_path', 'model'), ('weights', []),
            ('singleton', True), ('closed', True), ('withdraw', True),
            ('withdraw', ['identity', 'identity']), ('withdraw', [True]),
            ('withdraw', [' ']), ('withdraw', ['ص' * 65]),
            ('withdraw', [str(i) for i in range(33)]),
            ('text', '   '), ('text', True), ('text', 'ص' * 4097),
        ):
            with self.subTest(field=key), self.assertRaises(ValueError):
                ntp.request(OP, {'text': TEXT, key: value})

    def test_catalog_and_snapshot_cover_implementation_and_inputs(self):
        catalog = gateway.catalog()
        self.assertNotIn(OP, {r['id'] for r in catalog['routes']})
        ops = {r['id']: r['proof_families'] for r in catalog['ntp_only_operations']}
        links = catalog['proof_test_links']
        families = {f['family']: f for f in links['family_test_links']}
        self.assertIn('mantuq-mafhum', ops[OP])
        self.assertTrue(set(ops[OP]) <= families.keys())
        self.assertIn('tests/test_fiber116_gateway.py', families['mantuq-mafhum']['test_paths'])
        self.assertFalse(links['formal_application_established'])
        self.assertFalse(links['test_execution_performed'])
        files = gateway.snapshot()['files']
        for path in ('tools/grammar_catalog/fiber116.py', 'tools/grammar_catalog/fiber116_algebra.py', 'tools/grammar_catalog/fiber116_styles.py',
                     'tools/grammar_catalog/data/fiber116_v1.json', 'integrations/fiber116/Closure.lean',
                     'integrations/fiber116/Minimum.lean', 'integrations/fiber116/AllRequired.lean',
                     'integrations/fiber116/CellTree.lean', 'integrations/fiber116/instantiate.py',
                     'integrations/fiber116/rows.json', 'integrations/fiber116/Roles.lean',
                     'integrations/fiber116/compare.py'):
            self.assertEqual(files[path], sha256((gateway.ROOT / path).read_bytes()).hexdigest())

    def test_owner_binds_the_scope_and_premises(self):
        def status(text, withdraw=()):
            payload = ntp.request(OP, {'text': text, 'withdraw': list(withdraw)})['payload']
            envelope = gateway_routes.execute('ntp', payload)
            return envelope['owner_result']['status']

        self.assertEqual(status(TEXT), 'DEFER')
        self.assertEqual(status(SCOPED.replace('وَاحِدٌ', 'غَيْرُ وَاحِدٍ')), 'DEFER')
        self.assertEqual(status(SCOPED), 'LICENSED')
        blocked = SCOPED.replace('سَالِمٌ', 'خَالِدٌ')
        self.assertEqual(status(blocked), 'BLOCKED')
        for key in ('identity', 'context'):
            with self.subTest(blocker=key):
                self.assertEqual(status(blocked, [key]), 'DEFER')
        for key in ('text', 'rule', 'singleton', 'condition', 'identity', 'exception', 'query', 'context'):
            with self.subTest(key=key):
                self.assertEqual(status(SCOPED, [key]), 'DEFER')
        with self.assertRaises(ValueError):
            status(TEXT, ['singleton'])
        with self.assertRaises(ValueError):
            status(SCOPED, ['unknown'])
        self.assertEqual(status(SCOPED), 'LICENSED')

    def test_isolated_profiles_keep_repeated_occurrences_and_never_grant_a_sentence(self):
        text = 'العين عَيْنٌ. عين ABC ٣، عَيْنٌ!'
        result = gateway_routes.execute('ntp', ntp.request(OP, {'text': text})['payload'])
        view = result['lexical_projection']
        self.assertEqual(result['owner_result']['status'], 'DEFER')
        self.assertEqual(view['scope'], 'ISOLATED_CITATIONS_ONLY')
        self.assertEqual(view['source_sha256'], sha256(text.encode()).hexdigest())
        self.assertEqual(view['applications'], [])
        self.assertFalse(view['sentence_authority'])
        self.assertEqual(view['skipped_terms'], 2)
        self.assertEqual(view['summary']['ambiguous'], 2)
        rows = view['occurrences']
        self.assertEqual([r['surface'] for r in rows], ['العين', 'عَيْنٌ', 'عين', 'عَيْنٌ'])
        self.assertNotEqual(rows[1]['utf8_span'], rows[-1]['utf8_span'])
        for row in rows:
            self.assertEqual(text[slice(*row['codepoint_span'])], row['surface'])
            self.assertEqual(text.encode()[slice(*row['utf8_span'])], row['surface'].encode())
        self.assertEqual(rows[1]['takmil']['status'], 'LICENSED')
        self.assertIsNone(rows[1]['takmil']['chosen'])
        self.assertGreater(len(rows[1]['takmil']['readings']), 1)
        self.assertEqual(rows[2]['takmil']['status'], 'DEFER')
        self.assertIn('عَيْنٌ', rows[2]['takmil']['lookup_only'])

    def test_projection_withheld_on_retraction_or_budget_exhaustion(self):
        text = 'أَنَا كَتَبْتُ كِتَابًا أَمْسِ'
        def project(withdraw):
            req = ntp.request(OP, {'text': text, 'withdraw': withdraw})
            return gateway_routes.execute('ntp', req['payload'])['lexical_projection']

        self.assertGreater(project([])['summary']['live'], 0)
        cut = project(['rule'])
        self.assertEqual((cut['status'], cut['reason'], cut['occurrences']), ('DEFER', 'WITHDRAWAL', []))
        self.assertNotIn('summary', cut)
        for over in ('عَيْنٌ ' * 129, 'عَيْنٌ ' + 'س' * 193):
            paused = ntp._fiber_citations({'text': over})
            self.assertEqual((paused['status'], paused['reason']), ('DEFER', 'RESOURCE_LIMIT'))
            self.assertEqual(paused['occurrences'], [])

    def test_replay_rejects_other_requests_and_modified_results(self):
        example = gateway.ROOT / 'examples/io_gateway/fiber116.json'
        request = gateway.request_from_bytes(example.read_bytes())
        self.assertEqual(request, ntp.request(OP, {'text': SCOPED}))
        receipt = gateway.run(request)
        self.assertEqual(receipt['status'], 'EXECUTED')
        result = receipt['execution']['owner_result']
        self.assertEqual(result['operation'], OP)
        self.assertIs(result['neural_selection_permitted'], False)
        self.assertIs(result['world_truth_established'], False)
        self.assertEqual(result['observation_source_sha256'], sha256(SCOPED.encode()).hexdigest())
        self.assertEqual(result['lexical_projection']['source_sha256'], result['observation_source_sha256'])
        owner = result['owner_result']
        self.assertEqual(owner['status'], 'LICENSED')
        self.assertEqual(owner['authority'], 'SCOPED_RULES_ONLY')
        self.assertIs(owner['neural_selection_permitted'], False)
        self.assertIsNone(owner['world_truth'])
        self.assertIsNone(owner['chosen'])
        self.assertIs(owner['complete_arabic'], False)
        self.assertFalse(gateway.accept_output(owner, expected_request=request)['valid'])
        verdict = gateway.accept_output(receipt, expected_request=request)
        self.assertTrue(verdict['valid'], verdict)
        self.assertFalse(verdict['semantic_rank_promoted'])
        withdrawn = ntp.request(OP, {'text': SCOPED, 'withdraw': ['rule']})
        self.assertFalse(gateway.accept_output(receipt, expected_request=withdrawn)['valid'])
        other = ntp.request(OP, {'text': TEXT})
        self.assertFalse(gateway.accept_output(receipt, expected_request=other)['valid'])
        tampered = deepcopy(receipt)
        tampered['execution']['owner_result']['owner_result']['complete_arabic'] = True
        self.assertFalse(gateway.accept_output(tampered, expected_request=request)['valid'])
