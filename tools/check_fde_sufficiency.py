"""Run the fixed sufficiency cases through NTP and independent gateway replay."""
from copy import deepcopy
import argparse
import json
from pathlib import Path

from tools.cognitive_fde import owner
from nabt.cognitive_fde import evidence_sufficiency as es
from tools.grammar_catalog import gateway
from tools.grammar_catalog.ntp import request


def cases():
    def fde(initial, events=(), target='scoped_sufficiency'):
        return request('cognitive.fde', {'schema': owner.SCHEMA, 'profile': es.PROFILE_ID,
            'initial': list(initial), 'events': list(events), 'target': target})
    witness = es.SOURCE_WITNESSES[-1]
    return {
        'missing': (fde([]), ['N'], 4),
        'source_only': (fde([es.SOURCE_WITNESSES[0]]), ['N'], 3),
        'complete': (fde(es.SOURCE_WITNESSES), ['T'], 0),
        'withdraw_restore': (fde(es.SOURCE_WITNESSES, [
            {'action': 'withdraw', 'witness': witness},
            {'action': 'restore', 'witness': witness},
            {'action': 'approve', 'witness': witness, 'expected_revision': 3}]), ['T', 'N', 'N', 'T'], 0),
        'neural_blocked': (fde(es.SOURCE_WITNESSES, target='neural_promotion'), ['N'], 5),
    }


def run(output):
    output.mkdir(parents=True, exist_ok=True)
    results = {}
    for name, (req, expected, minimum) in cases().items():
        report = gateway.run(req)
        replay = gateway.accept_output(report, expected_request=req)
        assert report['status'] == 'EXECUTED' and replay['valid'], (name, report.get('execution'), replay)
        native = report['execution']['owner_result']['owner_result']
        observed = [row['target']['value']['name'] for row in native['timeline']]
        assert observed == expected, (name, observed)
        assert native['completion']['minimum_cardinality'] == minimum
        assert native['sufficiency']['neural_promotion_eligible'] is False
        assert native['world_truth_established'] is False
        if name == 'withdraw_restore':
            assert all(not valid for valid in native['timeline'][-1]['previous_receipts_valid'])
        forged = deepcopy(report)
        forged['execution']['owner_result']['owner_result']['world_truth_established'] = True
        denied = gateway.accept_output(forged, expected_request=req)
        assert denied['valid'] is False
        for suffix, value in [('request', req), ('receipt', report), ('verification', replay)]:
            (output / (name + '_' + suffix + '.json')).write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n')
        results[name] = {'states': observed, 'minimum_missing': minimum, 'replay_valid': replay['valid'],
                         'tamper_rejected': not denied['valid'], 'snapshot_sha256': report['snapshot_sha256']}
    result = {'schema': 'nabt.fde-sufficiency.gateway-validation.v1', 'status': 'PASSED', 'cases': results,
              'full_python_refinement': False, 'general_arabic_complete': False, 'weights_promoted': False}
    (output / 'summary.json').write_text(json.dumps(result, indent=2) + '\n')
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    print(json.dumps(run(parser.parse_args().output), indent=2))
