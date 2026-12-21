"""Internal, source-relative audit of fixed teaching cases. No application authority."""
from dataclasses import dataclass
from itertools import product

from tools.licensed_inference.runtime import aggregate_evidence


@dataclass(frozen=True)
class Witness:
    name: str
    key: str
    kind: str
    note: str
    positive: bool = True


@dataclass(frozen=True)
class Path:
    requires: tuple[str, ...]
    blockers: tuple[str, ...] = ()
    norm: str | None = None


@dataclass(frozen=True)
class Goal:
    name: str
    grade: int
    paths: tuple[Path, ...]


def evidence_status(positive, negative):
    # One proposition within ONE reading. Other readings are separate ledgers.
    return aggregate_evidence([dict(positive=positive, negative=negative,
                                    clean_positive=positive and not negative,
                                    clean_negative=negative and not positive)])['status']


def _minimal(sets):
    unique = set(sets)
    return sorted((sorted(s) for s in unique if not any(t < s for t in unique)),
                  key=lambda s: (len(s), s))


def _status(states):
    if 'CONFLICT' in states:
        return 'CONFLICT'
    if 'BLOCKED' in states:
        return 'BLOCKED'
    if 'DEFER' in states:
        return 'DEFER'
    return 'PASS'


def _path(path, atoms, results):
    trace, options = [], []
    for key in (*path.requires, *path.blockers, *((path.norm,) if path.norm else ())):
        want = 'REFUTED' if key in path.blockers else 'SUPPORTED'
        if key in results:
            previous = results[key]
            state = previous['status']
            options.append(previous['supports'])
        else:
            item = atoms[key]
            signed = item['status']
            state = ('PASS' if signed == want else 'DEFER' if signed == 'UNKNOWN'
                     else 'CONFLICT' if signed == 'CONFLICT' else 'BLOCKED')
            options.append([[i] for i in item['negative' if want == 'REFUTED' else 'positive']])
        trace.append(dict(key=key, needed=want, status=state))
    status = _status({t['status'] for t in trace})
    proofs = []
    if status == 'PASS':
        proofs = _minimal(frozenset().union(*combo) for combo in product(*options))
    return dict(status=status, premises=trace, supports=proofs)


def evaluate(witnesses, goals, cuts=()):
    """Only for installed finite graphs. No rule, grade or fact comes from a request."""
    ids, atoms, results = set(), {}, {}
    for w in witnesses:
        if (not w.name or w.name in ids or type(w.positive) is not bool
                or w.key.startswith('norm.') != (w.kind == 'norm')):
            raise ValueError('Duplicate or mistyped witness')
        ids.add(w.name)
        item = atoms.setdefault(w.key, dict(positive=[], negative=[]))
        if w.name not in cuts:
            item['positive' if w.positive else 'negative'].append(w.name)
    if not set(cuts) <= ids or len(set(cuts)) != len(cuts):
        raise ValueError('Unknown or duplicate local witness')
    for item in atoms.values():
        item['status'] = evidence_status(bool(item['positive']), bool(item['negative']))
    for goal in goals:
        if (goal.name in atoms or goal.name in results or not goal.paths
                or goal.name.startswith('norm.') or type(goal.grade) is not int
                or goal.grade not in range(1, 7)):
            raise ValueError('Invalid or duplicate goal')
        paths = []
        for path in goal.paths:
            keys = path.requires + path.blockers
            if (not path.requires or len(set(keys)) != len(keys)
                    or any(k.startswith('norm.') for k in keys)
                    or not set(keys) <= atoms.keys() | results.keys()
                    or not set(path.blockers) <= atoms.keys()
                    or any(results[k]['grade'] > goal.grade for k in keys if k in results)
                    or (goal.grade == 6) != (path.norm is not None)
                    or (path.norm is not None and
                        (path.norm not in atoms or not path.norm.startswith('norm.')))):
                raise ValueError('Invalid rule, missing norm or forward dependency')
            paths.append(_path(path, atoms, results))
        states = {p['status'] for p in paths}
        # A blocked alternative is not a refutation of another path.
        status = next(s for s in ('PASS', 'CONFLICT', 'DEFER', 'BLOCKED') if s in states)
        results[goal.name] = dict(grade=goal.grade, status=status, paths=paths,
                                  supports=_minimal(frozenset(s) for p in paths for s in p['supports']))
    return dict(atoms=atoms, goals=results)
