"""Metamorphic and negative tests. Passing a frame is never a truth decision."""
from itertools import product
import unittest

from nabt.alphabet import CARRIERS, HARAKAT
from tools.grammar_catalog import relational, thought116 as t


def read(text, *cuts):
    return t.analyze(text, 'example', dict(withdraw=list(cuts)))


class Thought116(unittest.TestCase):
    def test_every_cell(self):
        for n, (c, v) in enumerate(product(CARRIERS, HARAKAT)):
            self.assertEqual(read(c+v)['tape'], [['cell', n]])
            self.assertEqual(t.decode([['cell', n]]), c+v)
        self.assertEqual(read('ب')['tape'], [['mask', 4]])
        self.assertEqual(read('أ')['tape'], [['scalar', 1571]])
        self.assertNotEqual(read('ب')['tape'], read('بَ')['tape'])

    def test_roundtrip_unknown_and_marks(self):
        for line in ('أَشْرَبُ الْمَاءَ', 'ذهب زيد', 'رقم ٣\n🙂', 'أأَ ُ', 'بَُ', 'الماء بارد'):
            a = read(line)
            self.assertEqual(t.decode(a['tape']), line)
            for token in a['terms']:
                self.assertEqual(line.encode()[slice(*token['utf8_span'])].decode(), token['surface'])
        self.assertEqual(read('أَشْرَبُ الْمَاءَ')['active_judgments'], ['j1'])
        self.assertFalse(read('الماء باردَُ')['active_roots'])

    def test_bad_gate_and_boundaries(self):
        for bad in (True, 1.0, -1, 0, 10):
            self.assertFalse(t.gate(bad, [(0, True)], False, True, False))
        self.assertFalse(t.gate(1, [(0, True), (1, False)], True, True, False))
        self.assertFalse(t.gate(2, [], False, True, False))
        self.assertFalse(t.gate(1, [(0, True)], False, True, True))
        self.assertFalse(t.gate(1, [(0, 1)], False, True, False))
        source = t.Node(0, (), {'block': 0})
        with self.assertRaises(ValueError):
            t.fold({'a': source, 'b': t.Node(1, ('a','b'), {}, 'w', True)})
        with self.assertRaises(ValueError):
            t.fold({'a': source, 'p': t.Node(3, ('a',), {}, 'w')})

    def test_conflict_is_not_confirmation(self):
        chain = {'a': t.Node(0, (), {'block': 0}),
                 'b': t.Node(1, ('a',), {}, 'pro', opposed='con')}
        for cuts, expected in (([], 'CONFLICT'), (['con'], 'PASS'),
                               (['pro'], 'BLOCKED'), (['pro','con'], 'DEFER')):
            self.assertEqual(t.fold(chain, cuts)['b'], expected)

    def test_substitutions(self):
        # Cross a separate set of example fillers. This is a grammar check,
        # not an external generalization score.
        for actor, verb, good, bad in product(
                ['مريم', 'خالد', 'هند', 'أحمد', 'سلمى', 'زيد'],
                ['يشرب', 'شرب'], ['الماء', 'الحليب', 'العصير'],
                ['الخبز', 'الباب', 'الحجر']):
            self.assertTrue(read(f'{verb} {actor} {good}')['active_judgments'])
            self.assertFalse(read(f'{verb} {actor} {bad}')['active_judgments'])
        self.assertFalse(read('شرب الحجر الماء')['active_judgments'])

    def test_subjects_and_attributes(self):
        for text, domain, relation in [('الماء بارد','world','sensation'),
                                       ('العدل قيمة','shared','evaluation'),
                                       ('مريم خائفة','person','reported_state')]:
            d = read(text)
            self.assertEqual(d['nodes']['c1']['data']['domain'], domain)
            self.assertEqual(d['statements'][0]['relation'], relation)
            self.assertFalse(d['nodes']['p1']['data']['contextual_attribute_inherited'])
            self.assertFalse(d['nodes']['s1']['data']['event_established'])
        self.assertFalse(read('العدل ساخن')['active_roots'])
        self.assertFalse(read('الماء فضيلة')['active_roots'])

    def test_inheritance_and_blocker(self):
        line = 'أعانق أبي بسبب الشوق'
        x = read(line)
        self.assertIn('person', x['nodes']['p2']['data']['lineage'])
        for w in ['span:2','lex:2','inherit:kin_person','slot:relative',
                  'fit:1','clear:p2','clear:s2','clear:r1','clear:n1','clear:j1']:
            self.assertFalse(read(line, w)['active_judgments'])
        self.assertFalse(x['witnesses']['clear:r1']['positive'])
        self.assertEqual(read(line,'clear:r1')['nodes']['r1']['status'], 'DEFER')

    def test_no_need_by_action(self):
        for line in ('أشرب الماء', 'أسجد', 'أهرب', 'أعانق أبي', 'أحمي أمي'):
            d = read(line)
            self.assertEqual(d['active_roots'], ['remember:j1'])
            self.assertIsNone(d['actual_motive'])
        self.assertNotIn('why1', read('أشرب الماء بسبب الجوع')['nodes'])
        self.assertNotIn('why1', read('أسجد بسبب الخوف')['nodes'])
        self.assertNotIn('why2', read('لم أشرب الماء بسبب العطش')['nodes'])
        for w, k in [('الخوف','survival'), ('المودة','kin')]:
            self.assertEqual(read('أحمي أمي بدافع '+w)['nodes']['why1']['data']['kind'], k)

    def test_goals_and_report(self):
        for text, family, goal in [
                ('أشرب الماء بسبب العطش. ارتويت', 'organic', 'الارتواء'),
                ('آكل الخبز بسبب الجوع. شبعت', 'organic', 'الشبع'),
                ('أهرب بسبب الخطر. نجوت', 'survival', 'النجاة'),
                ('أعانق أبي بسبب الشوق. تواصلت', 'kin', 'الصلة'),
                ('أسجد بدافع التعظيم. خشعت', 'reverence', 'الخشوع'),
                ('أصلي بدافع التقديس. خشعت', 'reverence', 'الخشوع')]:
            d = read(text)
            self.assertEqual(d['nodes']['why1']['data']['kind'], family)
            self.assertEqual(d['nodes']['aim1']['data']['desired'], goal)
            self.assertIn('compare:aim1', d['active_roots'])
            self.assertIsNone(d['actual_satisfaction'])
            self.assertIsNone(d['world_truth'])
            self.assertEqual(d['authority'], 'NONE')
            self.assertNotIn('compare:aim1', read(text,'bridge:1')['active_roots'])

    def test_need_selects_compatible_branches(self):
        for cue, expected in [('الشبع', ['eat']), ('الارتواء', ['drink']),
                              ('النجاة', ['run']), ('المودة', ['embrace']),
                              ('الخشوع', ['pray','prostrate'])]:
            x = read('أريد '+cue)
            routes = x['nodes']['routes1']['data']
            self.assertEqual([r['relation'] for r in routes['candidates']], expected)
            self.assertIsNone(routes['chosen'])
            self.assertEqual(read('أريد '+cue,'relevance:1')['active_roots'], ['remember:j1'])
        self.assertNotIn('routes2', read('لا أريد الجوع')['nodes'])
        self.assertNotIn('routes1', read('أريد النعاس')['nodes'])

    def test_report_is_not_the_event(self):
        line = 'أشرب الماء بسبب العطش. لم أرتو'
        d = read(line)
        self.assertEqual(d['nodes']['compare:aim1']['data']['answer'], 'negated')
        self.assertNotIn('compare:aim1', read(line,'span:5')['active_roots'])
        self.assertIn('remember:aim1', read(line,'span:5')['active_roots'])
        for other in ['شبعت','كلمة مجهولة. ارتويت','«ارتويت»','ارتويت؟']:
            self.assertFalse(read('أشرب الماء بسبب العطش. '+other)['comparisons'])

    def test_quote(self):
        line = 'قالت سلمى «أشرب الماء بسبب العطش. ارتويت»'
        d = read(line)
        self.assertTrue(d['nodes']['j3']['data']['scope'].startswith('QUOTE:'))
        self.assertEqual(d['statements'][1]['speaker'], 'n1')
        self.assertEqual(d['statements'][1]['subject'], 'implicit:1')
        self.assertEqual(read(line, 'span:6')['active_roots'],
                         ['remember:j1','remember:j3','remember:j7'])
        self.assertFalse(read(line, 'span:1')['active_roots'])
        self.assertEqual(read(line), d)
        nested = read('قالت سلمى «قالت هند «أشرب الماء»»')
        self.assertEqual(nested['statements'][-1]['speaker'], 'n3')
        self.assertNotEqual(nested['statements'][1]['scope'], nested['statements'][2]['scope'])

    def test_empty_scope_and_punctuation(self):
        for s in ['«أشرب الماء»', 'قالت سلمى «أشرب الماء', 'أشرب الماء؟', '»أهرب«']:
            self.assertFalse(read(s)['active_roots'])
        self.assertEqual(read('قالت سلمى. «أشرب الماء»')['active_roots'], ['remember:j1'])

    def test_second_expression(self):
        line = 'أخاف من أبي، أعني أنني أخاف على أبي'
        d = read(line)
        self.assertEqual(d['nodes']['second6']['data']['distinctions'], ['relation'])
        self.assertFalse(d['nodes']['second6']['data']['overrides_first'])
        self.assertEqual(read(line, 'span:4')['active_roots'], ['remember:j1','remember:j6'])
        self.assertFalse(read(line, 'span:4')['chosen'])
        self.assertNotIn('remember:second6', read(line, 'span:2')['active_roots'])
        self.assertNotIn('second3', read('أعني أنني أشرب الماء')['nodes'])

    def test_predicate_and_reason_changes(self):
        example = read('الماء بارد، أعني الماء دافئ')
        self.assertEqual(example['nodes']['second4']['data']['distinctions'], ['predicate'])
        utterance = 'أحمي أمي بدافع الخوف، أعني أحمي أمي بدافع المودة'
        x = read(utterance)
        self.assertEqual(x['nodes']['second6']['data']['distinctions'], ['stated_reason'])
        d = read(utterance, 'span:9')
        self.assertEqual(d['nodes']['second6']['status'], 'DEFER')
        self.assertEqual(d['active_judgments'], ['j1','j6'])

    def test_alternative_remains(self):
        line = 'أشرب الماء. أشرب اللبن'
        self.assertIn('any:j1', read(line, 'span:1')['active_roots'])
        self.assertFalse(read(line, 'span:1','span:4')['active_roots'])
        self.assertFalse(read(line, 'slot:drinkable')['active_roots'])

    def test_no_authority_input(self):
        for opts in [None, {'predictions': []}, {'authority':'PASS'}, {'withdraw': True},
                     {'withdraw':['unknown']}, {'withdraw':['span:1']*2}, {'withdraw':[1]}]:
            with self.assertRaises(ValueError):
                relational.validate(dict(text='أهرب', thought116=opts))
        with self.assertRaises(ValueError):
            relational.validate(dict(text='أهرب', thought116={}, causal_audit={}))
        for text in ('', 'أ ' * 49, 'ب' * 1025):
            with self.assertRaises(ValueError):
                t.validate(text, {})


if __name__ == '__main__':
    unittest.main()
