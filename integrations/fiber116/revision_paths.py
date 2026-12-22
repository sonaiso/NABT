"""Post hoc representation analysis. No held-out labels enter fitting or encoding.

Only installed DAGs here. The path expansion is diagnostic and can grow
exponentially. Runtime revision uses the shared decision graph instead.
"""
from collections import Counter
from itertools import combinations, product
import json
import numpy as np

from revision_probe import SPLITS, examples, fit, graph, scores
from tools.grammar_catalog.causal_policy import Goal, Path, Witness, evaluate
from tools.grammar_catalog.causal_revision import Fold


def routes(goals):
    """A disjunction of conjunctions for PASS membership, not for conflict precedence."""
    out = {}
    for goal in goals:
        clauses = set()
        for p in goal.paths:
            local = {(key, False) for key in p.blockers}
            if p.norm:
                local.add((p.norm, True))
            parents = []
            for key in p.requires:
                if key in out:
                    parents.append(out[key])
                else:
                    local.add((key, True))
            for selected in product(*parents):
                clauses.add(frozenset(local).union(*selected))
        out[goal.name] = sorted(tuple(sorted(s)) for s in clauses)
    return out


def profile(clause, active, target=None):
    # Each entry records the requested polarity, the two live evidence counts
    # and whether the witness under scrutiny belongs to this requirement.
    return tuple(sorted((sign, active[k, True], active[k, False], target == k)
                        for k, sign in clause))


def route_vector(clause, active):
    # Only statistics of local evidence, before the owner chooses any status.
    pairs = [(active[k, sign], active[k, not sign]) for k, sign in clause]
    return (min(a for a, _ in pairs), max(b for _, b in pairs))


def collision(labels):
    by_value = Counter(x for x, y in labels if y)
    opposite = Counter(x for x, y in labels if not y)
    return dict(distinct=len(by_value.keys() | opposite.keys()),
                conflicting=len(by_value & opposite), forced_errors=sum((by_value & opposite).values()))


def collect(name):
    _, witnesses, goals = graph(name)
    paths, fold = routes(goals), Fold(witnesses, goals)
    ids = [w.name for w in witnesses]
    states = {}
    train = []
    for n in (0, 1, 2):
        for cut in combinations(ids, n):
            key = frozenset(cut)
            labels = evaluate(witnesses, goals, key)['goals']
            active = Counter((w.key, w.positive) for w in witnesses if w.name not in key)
            states[key] = active, labels
            for g, clauses in paths.items():
                if labels[g]['status'] != fold.read(g, key):
                    raise ValueError('Decision diagram disagrees with the owner')
                # Only one alternative in training. No branch label is inferred
                # from a multi-branch aggregate.
                if name in SPLITS['train']:
                    if len(clauses) != 1:
                        raise ValueError('Ambiguous training supervision')
                    train.append((route_vector(clauses[0], active), labels[g]['status'] == 'PASS'))
    return witnesses, goals, paths, states, train


def stress(model):
    # Synthetic, predeclared multiplicity sweep. No source-family scores mixed in.
    # A shared requirement, opposing evidence and a blocker on only one path.
    group = [Goal('u', 2, (Path(('a', 'b'), ('c',)), Path(('a', 'd'))))]
    cases = [Witness(str(i), key, 'probe', '', sign) for i, (key, sign) in
             enumerate([('a', True), ('a', True), ('a', False), ('b', True), ('b', True),
                        ('c', False), ('c', False), ('c', True), ('d', True), ('d', False)])]
    clauses = routes(group)['u']
    names = [w.name for w in cases]
    fold = Fold(cases, group)
    data = {}
    for i in range(len(names)+1):
        for members in combinations(names, i):
            cut = frozenset(members)
            active = Counter((w.key, w.positive) for w in cases if w.name not in cut)
            state = evaluate(cases, group, cut)['goals']['u']['status']
            if fold.read('u', cut) != state:
                raise ValueError('Synthetic projection mismatch')
            X = np.asarray([route_vector(p, active) for p in clauses])
            exact = any(a > 0 and b == 0 for a, b in X)
            if exact != (state == 'PASS'):
                raise ValueError('Signed conjunctive control mismatch')
            data[cut] = (int(exact), any(model(X)), any(model(np.minimum(X, 1))))
    delta, raw, clipped = [], [], []
    for cut, start in data.items():
        for w in set(names) - cut:
            end = data[cut | {w}]
            delta.append(end[0] - start[0])
            raw.append(end[1] != start[1])
            clipped.append(end[2] != start[2])
    return dict(states=len(data), withdrawals=len(delta), folded_status_errors=0,
                signed_conjunction_errors=0, route_mlp=scores(np.array(delta), np.array(raw)),
                presence_mlp=scores(np.array(delta), np.array(clipped)),
                count_table=[dict(min_same=i, max_opposing=j, rule=i > 0 and j == 0,
                                  predicted=bool(model(np.array([[i, j]]))[0]))
                             for i, j in product(range(5), repeat=2)])


def run():
    data = {name: collect(name) for names in SPLITS.values() for name in names}
    training = [r for name in SPLITS['train'] for r in data[name][-1]]
    X, y = map(np.asarray, zip(*training))
    head = {}
    model = fit(X, y, checkpoint=head)
    result = {}
    for split, names in SPLITS.items():
        records, truth, guesses, by_case = [[], [], []], [], [], {}
        for name in names:
            start = len(truth)
            witnesses, goals, paths, states, _ = data[name]
            labels = iter(examples(witnesses, goals))
            predicted = {}
            for cut, (active, _) in states.items():
                for g, clauses in paths.items():
                    predicted[cut, g] = any(model(np.asarray([route_vector(p, active) for p in clauses])))
            for old in (None, *witnesses):
                cut = frozenset([old.name]) if old else frozenset()
                active, before = states[cut]
                for goal in goals:
                    g = goal.name
                    for w in witnesses:
                        if w is old:
                            continue
                        changed = cut | {w.name}
                        after = states[changed][1]
                        delta = int(after[g]['status'] == 'PASS') - int(before[g]['status'] == 'PASS')
                        pooled, observed, _, _ = next(labels)
                        if delta != observed:
                            raise ValueError('Row order mismatch')
                        membership = sum(any(k == w.key for k, _ in p) for p in paths[g])
                        separated = tuple(sorted(profile(p, active, w.key) for p in paths[g]))
                        for rows, key in zip(records, (pooled, (pooled, membership),
                                                       (w.positive, separated)), strict=True):
                            rows.append((key, bool(delta)))
                        truth.append(delta)
                        guesses.append(predicted[cut, g] != predicted[changed, g])
            by_case[name] = scores(np.asarray(truth[start:]), np.asarray(guesses[start:]))
        result[split] = dict(rows=len(truth), pooled=collision(records[0]),
                             pooled_with_route_count=collision(records[1]),
                             signed_route_multiset=collision(records[2]),
                             shared_route_mlp=scores(np.asarray(truth), np.asarray(guesses)),
                             by_case=by_case)
    return dict(schema='nabt.revision.paths.v1', post_hoc=True, authority='NONE',
                scope='Same exposed graph split, not a new independent test', route_head=head,
                multiplicity_stress=stress(model), training_states_by_goal=len(y), training_vector_counts=[
                    dict(min_same=int(a), max_opposing=int(b), count=n)
                    for (a, b), n in sorted(Counter(map(tuple, X)).items())], results=result)


if __name__ == '__main__':
    print(json.dumps(run(), indent=2, sort_keys=True, allow_nan=False))
