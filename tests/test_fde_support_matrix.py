"""Independent set-membership checks of the attachment's availability projection."""
from pathlib import Path
import json, random, unittest
from nabt.cognitive_fde.support_matrix import SupportMatrix, IncrementalProjection
from nabt.cognitive_fde.core import Rejected, ResourceLimit
ROOT = Path(__file__).resolve().parents[1]
def source():
    return json.loads((ROOT/'evidence/fde_goals_v1/source/store.json').read_text())

class SupportMatrixTests(unittest.TestCase):
    def test_pl_exact_source_union_is_twelve_not_seventeen(self):
        defs = source()['defs']
        p, l, pl = (defs[k]['support'][0] for k in ('P','L','PL'))
        self.assertEqual((len(p)+len(l)+1, len(set(pl))), (17,12))
        self.assertEqual(set(p)|set(l)|{'same.object'},set(pl))
    def test_all_4096_pl_assignments_with_independent_oracle(self):
        defs=source()['defs'];families={k:defs[k]['support'] for k in ('V','H','P','L','PL')}
        matrix=SupportMatrix.compile(families);self.assertEqual(len(matrix.columns),12)
        for bits in range(4096):
            live={w for i,w in enumerate(matrix.columns) if bits & (1<<i)}
            expected={k:any(set(row)<=live for row in rows) for k,rows in families.items()}
            self.assertEqual(matrix.evaluate(live),expected,(bits,live))
    def test_incremental_gray_walk_4096_states_matches_full_counts(self):
        defs=source()['defs'];matrix=SupportMatrix.compile({k:defs[k]['support'] for k in ('V','H','P','L','PL')})
        state=IncrementalProjection(matrix)
        for n in range(4096):
            gray=n^(n>>1);live={w for i,w in enumerate(matrix.columns) if gray & (1<<i)}
            result=state.update(live)
            self.assertEqual(result['outputs'],matrix.evaluate(live))
            self.assertEqual(result['counts'],[len(s&live) for s in matrix.rows])
            self.assertLessEqual(len(result['changed_witnesses']),1)
        self.assertFalse(result['wall_time_speedup_claimed'])
    def test_all_ten_goals_and_eleven_layer_families(self):
        data=source();rng=random.Random(116)
        families={**{'definition:'+k:v['support'] for k,v in data['defs'].items()},**{'layer:'+k:v for k,v in data['formula'].items()}}
        matrix=SupportMatrix.compile(families);self.assertEqual(len(matrix.outputs),21)
        for _ in range(256):
            live={w for w in matrix.columns if rng.getrandbits(1)}
            oracle={k:any(all(w in live for w in row) for row in rows) for k,rows in families.items()}
            self.assertEqual(matrix.evaluate(live),oracle)
    def test_negative_witness_not_unknown_zero(self):
        matrix=SupportMatrix.compile({'eligible':[['registered','-.reserved']]})
        self.assertFalse(matrix.evaluate({'registered'})['eligible'])
        self.assertTrue(matrix.evaluate({'registered','-.reserved'})['eligible'])
    def test_distinct_goal_meanings_share_rows_without_collapsing_ids(self):
        m=SupportMatrix.compile({'sense-a':[['x']],'sense-b':[['x']]})
        self.assertEqual(len(m.rows),1)
        self.assertEqual(m.evaluate({'x'}),{'sense-a':True,'sense-b':True})
    def test_duplicate_and_redundant_paths_preserve_declared_domain(self):
        m=SupportMatrix.compile({'x':[['a','a'],['a'],['a','b']]})
        self.assertEqual(m.columns,('a','b'));self.assertEqual(len(m.rows),1)
        self.assertFalse(m.evaluate({'b'})['x']);self.assertTrue(m.evaluate({'a','b'})['x'])
    def test_algebraic_zero_and_identity_are_distinct(self):
        m=SupportMatrix.compile({'zero':[],'identity':[[]]})
        self.assertEqual(m.evaluate(set()),{'identity':True,'zero':False})
        self.assertIn('does not create a world fact',m.data()['empty_row'])
    def test_uv_t_projection(self):
        m=SupportMatrix.compile({'a':[['x','y'],['z']],'b':[['y']]});d=m.data();x=[1,0,1]
        h=[int(sum(u_i*x_i for u_i,x_i in zip(row,x))>=t) for row,t in zip(d['U'],d['thresholds'])]
        y={k:bool(sum(v_i*h_i for v_i,h_i in zip(row,h))) for k,row in zip(d['output_ids'],d['V'])}
        self.assertEqual(y,m.evaluate({w for w,bit in zip(m.columns,x) if bit}))
    def test_unknown_identity_rejected(self):
        with self.assertRaises(Rejected):SupportMatrix.compile({'a':[['x']]}).evaluate({'y'})
    def test_boolean_counter_is_not_integer_measurement(self):
        with self.assertRaises(Rejected):SupportMatrix.compile({'a':[['x']]}).from_counts([True])
    def test_resource_limit_is_distinct_from_false(self):
        with self.assertRaises(ResourceLimit):SupportMatrix.compile({'a':[[str(i) for i in range(129)]]})
    def test_restore_without_review_keeps_availability_zero(self):
        from nabt.cognitive_fde.core import Atom, Node, Stage, Ledger, ReviewPolicy, EvidenceRef
        scope='matrix:test';node=Node(Stage.INPUT,Atom('x',('fixture',)),scope)
        ledger=Ledger(ReviewPolicy(frozenset({('source','FACT','reviewer',scope)})))
        ledger.submit('x',kind='FACT',scope=scope,source='source',source_revision=1,node=node)
        ledger.approve('x','reviewer',1);m=SupportMatrix.compile({'g':[['x']]})
        def live():return {'x'} if ledger.valid(EvidenceRef('x',ledger.records['x'].revision)) else set()
        self.assertTrue(m.evaluate(live())['g'])
        ledger.withdraw('x');self.assertFalse(m.evaluate(live())['g'])
        ledger.restore('x');self.assertFalse(m.evaluate(live())['g'])
        ledger.approve('x','reviewer',3);self.assertTrue(m.evaluate(live())['g'])
