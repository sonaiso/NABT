"""Check the serving contract and audit each theorem's Lean dependencies."""
import argparse
import json
from pathlib import Path
import re
import subprocess

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SOURCE = HERE / 'Serving116.lean'
ALLOWED = {'propext', 'Quot.sound'}


def verify(lean='lean'):
    text = SOURCE.read_text(encoding='utf-8')
    names = re.findall(r'^theorem (\w+)', text, re.M)
    if len(set(names)) != 13 or len(names) != 13:
        raise ValueError('changed serving proof inventory')
    result = subprocess.run(
        [lean, '-j1', '-DwarningAsError=true', str(SOURCE)],
        cwd=ROOT / 'formal', stdout=subprocess.PIPE, text=True, check=True)
    deps = set()
    for name, line in zip(names, result.stdout.splitlines(), strict=True):
        prefix = f"'Serving116.{name}' "
        if not line.startswith(prefix):
            raise ValueError('unexpected audit output for ' + name)
        report = line.removeprefix(prefix)
        if report == 'does not depend on any axioms':
            continue
        match = re.fullmatch(r'depends on axioms: \[([^\]]+)\]', report)
        if match is None or not set(match[1].split(', ')) <= ALLOWED:
            raise ValueError('unexpected dependencies for ' + name + ' ' + report)
        deps.update(match[1].split(', '))
    return {'serving_theorems': len(names), 'dependencies': sorted(deps)}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--lean', default='lean')
    print(json.dumps(verify(parser.parse_args().lean), sort_keys=True))
