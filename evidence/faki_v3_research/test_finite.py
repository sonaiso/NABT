import unittest
from faki import Rule,closure,solve,binding,simulate_case,validate_proposal
from spec import CASES
class FAKIFinite(unittest.TestCase):
    def test_scope(self):
        r=[Rule('r',frozenset({'a'}),'g',scope='other')]
        self.assertNotIn('g',closure({'a'},r)[0])
    def test_authority(self):
        r=[Rule('r',frozenset({'a'}),'g',authority='CLAIMED_CERTIFIED')]
        self.assertNotIn('g',closure({'a'},r)[0])
    def test_multistep(self):
        r=[Rule('r1',frozenset({'a'}),'m'),Rule('r2',frozenset({'m','b'}),'g')]
        self.assertEqual(solve({'a'},r,'g',{'b','c'})['minimal'],[['b']])
    def test_weak(self): 
        self.assertEqual(simulate_case(CASES[0])['minimal'],[['representation_receipt'],['width']])
    def test_existing(self): 
        self.assertEqual(simulate_case(CASES[2])['minimal'],[[]])
    def test_bad_target(self): 
        self.assertEqual(simulate_case(CASES[3])['status'],'REJECTED_TARGET_SCOPE')
    def test_conflict(self):
        self.assertEqual(simulate_case(CASES[7],['proof_token'])['minimal'],[])
    def test_withdrawal(self):
        r=[Rule('r',frozenset({'a','witness'}),'g')]
        self.assertIn('g',closure({'a','witness'},r)[0])
        self.assertNotIn('g',closure({'a'},r)[0])
        self.assertNotIn('g',closure({'a','witness'},r,negative={'witness'})[0])
    def test_a_b_not_same_as_a(self):
        r=[Rule('r',frozenset({'a','b'}),'g')]
        self.assertEqual(solve(set(),r,'g',{'a','b','c'})['minimal'],[['a','b']])
    def test_target_leak(self):
        with self.assertRaises(ValueError):solve({'g'},[],'g',set())
        with self.assertRaises(ValueError):solve(set(),[],'g',{'g'})
    def test_no_solution_never_birth(self):
        self.assertEqual(solve(set(),[],'g',{'a'})['status'],'RESIDUAL_NO_SOLUTION_IN_SCOPE')
    def test_proposal_only(self):
        q=dict(title='t',origin='PK',goal='g',residual='r',proposed_change='x')
        self.assertEqual(validate_proposal(q,{'PK'})['state'],'CANDIDATE')
        self.assertFalse(validate_proposal(q,{'PK'})['pk_admission'])
        self.assertEqual(validate_proposal(dict(q,authority='CERTIFIED'),{'PK'})['state'],'REJECTED_STRUCTURE')
    def test_proposal_missing_origin(self):
        self.assertEqual(validate_proposal(dict(title='t',origin='other',goal='g',residual='r',proposed_change='x'),{'PK'})['state'],'REJECTED_STRUCTURE')
if __name__=='__main__':unittest.main()
