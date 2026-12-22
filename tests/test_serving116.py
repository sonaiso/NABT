"""Fast deterministic boundary tests. No synthetic forward is counted as real inference."""
from copy import deepcopy
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

from tools.grammar_catalog import gateway, thought116 as owner, allam116 as join

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT/'integrations/fiber116'
sys.path.insert(0,str(HERE))
from compare_serving import audit, decision, read, gold_spans, evaluate, RUN


def reference(row):
    return [dict(label=k,start=a,end=b,surface=row['text'].encode()[a:b].decode())
            for k,a,b in sorted(gold_spans(row),key=lambda x:x[1])]


class Serving(unittest.TestCase):
    def setUp(self):
        self.request = read(ROOT/'examples/io_gateway/allam116.json')
        self.struct = read(HERE/'serving_structural.json')
        self.text = self.struct[0]['text']

    def test_experiment_parent_is_separate_and_tamper_evident(self):
        import experiment_parent as archive
        from tools.grammar_catalog import fiber116
        from tempfile import TemporaryDirectory
        import base64
        import hashlib
        old = archive.ledger()
        current = read(fiber116.DATA)
        self.assertEqual(old['model']['weights_sha256'], archive.WEIGHTS)
        self.assertEqual(hashlib.sha256(base64.b64decode(archive.rows()['data'])).hexdigest(),
                         archive.WEIGHTS)
        self.assertNotEqual(archive.WEIGHTS, current['model']['weights_sha256'])
        from check_fullstep import margins
        # The live forward uses different hidden states from the v2 calibration cache.
        for trial in [read(HERE/'fullstep_results/base_margins.json'), read(RUN/'base_cells.json')]:
            self.assertEqual(trial['weights_sha256'], archive.WEIGHTS)
            pairs = list(zip(margins(old['model']), margins(trial), strict=True))
            self.assertEqual(sum(a == b for a,b in pairs), 463)
            self.assertEqual(sum(a*b > 0 for a,b in pairs), 822)
        old.pop('model')
        current.pop('model')
        self.assertEqual(old, current)
        with TemporaryDirectory() as folder, patch.object(archive, 'HERE', Path(folder)):
            (Path(folder)/'rows.json').write_bytes((HERE/'rows.json').read_bytes())
            with self.assertRaises(ValueError):
                archive.rows()

    def test_cannot_choose_weights_or_supply_proposals(self):
        self.assertTrue(join.requested(gateway.validate_request(self.request)))
        for name,data in [('allam',1),('allam','base'),('profile','candidate'),
                          ('model','x'),('predictions',[]),('path','/tmp')]:
            r = deepcopy(self.request)
            r['payload']['input']['thought116'][name]=data
            with self.assertRaises(ValueError):
                gateway.validate_request(r)
        r = dict(self.request,route='relations.analyze',payload=self.request['payload']['input'])
        with self.assertRaises(ValueError):
            gateway.validate_request(r)
        with patch.dict('os.environ',{},clear=True), self.assertRaises(ValueError):
            join.infer(self.text)

    def test_legacy_no_dependency(self):
        req = read(ROOT/'examples/io_gateway/thought116.json')
        self.assertFalse(join.requested(gateway.validate_request(req)))
        with patch.object(join,'infer',side_effect=AssertionError):
            self.assertIsNone(join.attach(req,{}))

    def test_counterfactuals(self):
        perfect = audit(self.struct,{r['id']:reference(r) for r in self.struct},join.bind)
        missed = audit(self.struct,{r['id']:[] for r in self.struct},join.bind)
        self.assertEqual(perfect['revision']['correct'],16)
        self.assertEqual(perfect['maintenance']['correct'],12)
        self.assertEqual(missed['revision']['correct'],4)
        self.assertEqual(perfect['revision']['restored'],45)
        self.assertTrue(all(perfect['guards'].values()))

    def test_repeated_occurrence_and_actor(self):
        text = 'أشرب الماء بسبب العطش. أشرب الماء بسبب العطش'
        g = owner.analyze(text,'a',{})
        term = g['terms'][-1]
        a,b = term['utf8_span']
        span = dict(label='organic',start=a,end=b,surface='العطش')
        self.assertEqual([s['judgment'] for s in join.bind(text,g,[span])],['j5'])
        self.assertEqual(join.bind(text,g,[dict(span,label='survival')]),[])
        self.assertEqual(join.bind(text,owner.analyze(text,'a',{'withdraw':['reason:5']}),[span]),[])
        with self.assertRaises(ValueError):
            join.bind(text+'x',g,[span])
        for forgery in [dict(span,end=b-1),dict(span,surface='الجوع'),dict(span,start=True)]:
            with self.assertRaises(ValueError):
                join.bind(text,g,[forgery])

    def test_scope_and_judgment(self):
        r = self.struct[7]
        spans = reference(r)
        g = owner.analyze(r['text'],r['id'],{})
        before = deepcopy(g)
        out = join.project(r['text'],g,spans)
        self.assertEqual(out['grounds'],r['reasons'])
        self.assertTrue(out['grounds'][0]['scope'].startswith('QUOTE:'))
        self.assertEqual(g,before)
        self.assertIsNone(out['world_truth'])
        for witness in ('reading:'+r['reasons'][0]['judgment'][1:],'span:1'):
            cut = owner.analyze(r['text'],r['id'],{'withdraw':[witness]})
            self.assertEqual(join.bind(r['text'],cut,spans),[])

    def test_second_expression_and_open_reading(self):
        text = 'أخاف من أبي، أعني أنني أخاف على أبي'
        graph = owner.analyze(text,'s',{})
        idx = graph['terms'][3]['utf8_span']
        span = dict(label='clarification',start=idx[0],end=idx[1],surface='أعني')
        self.assertEqual(join.project(text,graph,[span])['links'][0]['node'],'second6')
        cut = owner.analyze(text,'s',{'withdraw':['clarify:4']})
        self.assertEqual(join.project(text,cut,[span])['links'],[])
        text = 'العطش'
        spans = [dict(label='organic',start=0,end=len(text.encode()),surface=text)]
        self.assertFalse(join.project(text,owner.analyze(text,'s',{}),spans)['links'])

    def test_no_links_on_unlicensed_tails(self):
        for t,w,l in [('لم أشرب الماء بسبب العطش','العطش','organic'),
                      ('أشرب الماء بسبب الخوف','الخوف','survival')]:
            graph = owner.analyze(t,'ungrounded',{})
            a,b = graph['terms'][-1]['utf8_span']
            span = dict(label=l,surface=w,start=a,end=b)
            self.assertTrue(graph['active_judgments'])
            self.assertFalse(join.project(t,graph,[span])['links'])

    def test_incomplete_receipt_never_admitted(self):
        graph = owner.analyze(self.text,'structure-01',{})
        with self.assertRaises(ValueError):
            join.validate_report(dict(profile='base',blocks=32,parameters=7000559616,
                                      vocabulary=64000,proposals=[]),graph)
        # A model failure must withhold the partial owner's receipt.
        fake = dict(execution_status='EXECUTED',
                    owner_result=dict(owner_result=dict(thought116=graph)))
        with patch.dict('os.environ',{},clear=True), patch.object(gateway,'snapshot',return_value={}), \
                patch.object(gateway.gateway_links,'build',return_value={}), \
                patch.object(gateway,'invoke_bounded',return_value=fake):
            result = gateway.run(self.request)
            self.assertEqual(result['status'],'WORKER_ERROR')
            self.assertNotIn('owner_result',result['execution'])
            self.assertFalse(gateway.accept_output(result,expected_request=self.request)['valid'])

    def test_no_hidden_upgrade(self):
        policy = read(HERE/'serving_policy.json')
        checks = dict.fromkeys(policy['required'],True)
        a = {k:[1,2] for k in policy['strict_gains']+policy['preserve']}
        b = dict(a,learning=[2,3],transfer=[3,4])
        self.assertTrue(decision(a,b,checks)['comparison_passed'])
        for name in b:
            self.assertFalse(decision(a,{**b,name:[0,1]},checks)['comparison_passed'])
        for name in policy['strict_gains']:
            self.assertFalse(decision(a,{**b,name:[2,4]},checks)['comparison_passed'])
        for name in checks:
            self.assertFalse(decision(a,b,{**checks,name:False})['comparison_passed'])
        for fake in ({}, {**checks,'projection':1}):
            with self.assertRaises(ValueError):
                decision(a,b,fake)

    def test_report(self):
        self.assertEqual(evaluate(),read(RUN/'comparison.json'))
