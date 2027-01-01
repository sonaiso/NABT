"""Finite independent guards and native negative certificate checks."""
from copy import deepcopy
from itertools import product
import json
import os
from pathlib import Path
import subprocess
import unittest

from tests.test_lafz_semantic_projection import fixture
from tools.cognitive_fde import signed_support as support


def requests():
    request, atoms = fixture()
    base = [atoms['established:qur_tuhr'], atoms['established:qur_hayd']]
    names = ('used:qur_tuhr', 'not-used:qur_tuhr', 'used:qur_hayd', 'not-used:qur_hayd')
    for flags in product((False, True), repeat=4):
        row = deepcopy(request)
        row['known'] = base + [atoms[n] for n, present in zip(names, flags) if present]
        yield flags, row


class SignedSupportProposal(unittest.TestCase):
    def test_signed_finite_domain_against_boolean_guard_oracle(self):
        for flags, request in requests():
            pu, nu, ph, nh = flags
            expected = [pu and not nu and nh and not ph, ph and not nh and nu and not pu]
            cert = support.propose(request)
            self.assertEqual([r['ready'] for r in cert['rows']], expected)
            self.assertEqual([r['candidate'] for r in cert['rows']], request['proposed'])
            self.assertEqual(len(cert['table']), len({support.owner.canonical_json(a) for a in cert['table']}))

    def test_each_gap_is_necessary_under_fixed_requirements(self):
        for _, request in requests():
            cert = support.propose(request)
            known = set(cert['known_support'])
            for row in cert['rows']:
                required = set(row['required_support'])
                gap = set(row['missing_support'])
                self.assertEqual(gap, required - known)
                self.assertLessEqual(required, known | gap)
                for removed in gap:
                    self.assertFalse(required <= known | (gap - {removed}))
                self.assertEqual(row['add_only_support'] is None, bool(row['blocked_support']))

    def test_scope_and_polarity_are_distinct_identities(self):
        _, request = next(requests())
        _, atoms = fixture()
        atom = deepcopy(atoms['used:qur_tuhr'])
        opposite = {**atom, 'positive': False}
        other_scope = {**atom, 'scope': 'unrelated'}
        request['known'] += [atom, opposite, other_scope]
        cert = support.propose(request)
        positions = [cert['table'].index(a) for a in (atom, opposite, other_scope)]
        self.assertEqual(len(set(positions)), 3)


@unittest.skipUnless(os.environ.get('NABT_RUN_SIGNED_SUPPORT_NATIVE') == '1',
                     'explicit native replay required; not PASS when skipped')
class NativeSignedSupport(unittest.TestCase):
    def test_all_signed_states_checked_by_lean(self):
        for flags, request in requests():
            with self.subTest(flags=flags):
                result = support.check_for_owner(request)
                self.assertTrue(result['checked']['accepted'])
                self.assertFalse(result['checked']['ntp_admission'])
                self.assertFalse(result['checked']['world_truth'])

    def test_each_certificate_field_tamper_is_rejected_without_verified_payload(self):
        request = list(requests())[9][1]
        cert = support.propose(request)
        mutants = []
        for field in ('required_support', 'missing_support', 'blocked_support'):
            changed = deepcopy(cert); changed['rows'][0][field].append(9999); mutants.append(changed)
        changed = deepcopy(cert); changed['known_support'].append(9999); mutants.append(changed)
        changed = deepcopy(cert); changed['rows'][0]['ready'] = not changed['rows'][0]['ready']; mutants.append(changed)
        changed = deepcopy(cert); changed['rows'].reverse(); mutants.append(changed)
        changed = deepcopy(cert); changed['table'][0]['scope'] = 'forged'; mutants.append(changed)
        changed = deepcopy(cert); changed['rows'][0]['add_only_support'] = [9999]; mutants.append(changed)
        for mutant in mutants:
            checked = support.verify(request, mutant)
            self.assertFalse(checked['accepted'])
            self.assertIsNone(checked['verified'])

    def test_changed_request_cannot_reuse_certificate(self):
        request = list(requests())[9][1]
        cert = support.propose(request)
        changed = deepcopy(request); changed['frame']['occurrence']['source'] = 'another-source'
        checked = support.verify(changed, cert)
        self.assertFalse(checked['accepted'])
        self.assertIsNone(checked['verified'])

    def test_native_budget_and_malformed_input(self):
        request = list(requests())[9][1]
        cert = support.propose(request)
        for changed, expected in (({**cert, 'rows': cert['rows'] * 129}, 'RESOURCE_LIMIT'),
                                  ({**cert, 'known_support': [True]}, 'INVALID_INPUT')):
            raw = json.dumps({'schema': 'nabt.signed-support.request.v1', 'request': request, 'certificate': changed}) + '\n'
            result = subprocess.run([str(support.ROOT / 'formal/.lake/build/bin/linguisticTruth')],
                                    input=raw, text=True, capture_output=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            checked = json.loads(result.stdout)
            self.assertEqual(checked['status'], expected)
            self.assertNotIn('verified', checked)


if __name__ == '__main__':
    unittest.main()
