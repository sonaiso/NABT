"""Four-outcome projection of a fixed ledger. Never infer facts or change the ledger."""
from functools import lru_cache

from .causal_policy import evaluate

# The owner gives conflict precedence inside a conjunction, but a clean
# independent alternative succeeds even if a different route is contested.
ALL = ('CONFLICT', 'BLOCKED', 'DEFER', 'PASS')
ANY = ('PASS', 'CONFLICT', 'DEFER', 'BLOCKED')
LIMIT = 8


def validate_goal(name, goals):
    if type(name) is not str or name not in {g.name for g in goals}:
        raise ValueError('Expected an installed local goal')


def _combine(op, left, right):
    if op == 'evidence':
        if left == 'PASS':
            return 'CONFLICT' if right == 'PASS' else 'PASS'
        return 'BLOCKED' if right == 'PASS' else 'DEFER'
    return min(left, right, key=(ALL if op == 'all' else ANY).index)


class Fold:
    """Ordered decision DAG. Terminal strings are disjoint from integer node IDs."""

    def __init__(self, witnesses, goals):
        # Validate forward dependencies, grade, norm types and local identity at source.
        evaluate(witnesses, goals)
        self.names = sorted(w.name for w in witnesses)
        if len(self.names) > 64:
            raise ValueError('Ledger exceeds the diagnostic bound')
        self.nodes, self.unique, self.memo = [], {}, {}
        atoms = {}
        for w in witnesses:
            pair = atoms.setdefault(w.key, {True: 'DEFER', False: 'DEFER'})
            bit = self._node(self.names.index(w.name), 'DEFER', 'PASS')
            pair[w.positive] = self._apply('any', pair[w.positive], bit)
        signed = {(key, want): self._apply('evidence', pair[want], pair[not want])
                  for key, pair in atoms.items() for want in (True, False)}
        self.roots = {}
        for goal in goals:
            result = 'BLOCKED'
            for path in goal.paths:
                need = 'PASS'
                keys = path.requires + path.blockers + ((path.norm,) if path.norm else ())
                for key in keys:
                    unit = self.roots[key] if key in self.roots else signed[key, key not in path.blockers]
                    need = self._apply('all', need, unit)
                result = self._apply('any', result, need)
            self.roots[goal.name] = result

    def _node(self, level, low, high):
        if low == high:
            return low
        key = (level, low, high)
        if key not in self.unique:
            if len(self.nodes) >= 16384:
                raise ValueError('Revision graph exceeds the diagnostic bound')
            self.unique[key] = len(self.nodes)
            self.nodes.append(key)
        return self.unique[key]

    def _level(self, node):
        return self.nodes[node][0] if type(node) is int else len(self.names)

    def _apply(self, op, left, right):
        key = (op, left, right)
        if key in self.memo:
            return self.memo[key]
        level = min(self._level(left), self._level(right))
        if level == len(self.names):
            return _combine(op, left, right)
        a, b = self.nodes[left][1:] if self._level(left) == level else (left, left)
        c, d = self.nodes[right][1:] if self._level(right) == level else (right, right)
        value = self._node(level, self._apply(op, a, c), self._apply(op, b, d))
        self.memo[key] = value
        return value

    def read(self, goal, cuts):
        node = self.roots[goal]
        while type(node) is int:
            level, low, high = self.nodes[node]
            node = low if self.names[level] in cuts else high
        return node

    def distances(self, goal, cuts, mode='both'):
        """Exact nearest-mask counts and a bounded prefix. Skip irrelevant bits at zero cost."""
        if mode not in ('both', 'restore', 'withdraw'):
            raise ValueError('Unknown revision mode')
        cuts = frozenset(cuts)

        @lru_cache(None)
        def visit(node):
            if type(node) is str:
                return {node: (0, 1, [()])}
            level, low, high = self.nodes[node]
            name = self.names[level]
            current, flipped = (low, high) if name in cuts else (high, low)
            best = visit(current).copy()
            if mode == 'both' or mode == ('restore' if name in cuts else 'withdraw'):
                for end, (cost, count, examples) in visit(flipped).items():
                    cost += 1
                    masks = [(name,) + tail for tail in examples]
                    if end not in best or cost < best[end][0]:
                        best[end] = cost, count, masks
                    elif cost == best[end][0]:
                        _, n, prev = best[end]
                        best[end] = cost, count+n, sorted(prev+masks)[:LIMIT]
            return best

        return visit(self.roots[goal])

    def counts(self, goal):
        """Count distinct valuations, including all values of skipped witness bits."""
        visited = set()

        @lru_cache(None)
        def visit(node):
            if type(node) is str:
                return {node: 1}
            visited.add(node)
            level, low, high = self.nodes[node]
            totals = {}
            for child in (low, high):
                gap = self._level(child) - level - 1
                for value, n in visit(child).items():
                    totals[value] = totals.get(value, 0) + (n << gap)
            return totals

        root = self.roots[goal]
        totals = {s: n << self._level(root) for s, n in visit(root).items()}
        return totals, len(visited)


def diagnose(witnesses, goals, cuts, name):
    """Replay displayed changes against the owner, retaining all original alternatives."""
    validate_goal(name, goals)
    original = evaluate(witnesses, goals, cuts)
    cuts = frozenset(cuts)
    current = original['goals'][name]
    fold = Fold(witnesses, goals)
    counts, nodes = fold.counts(name)
    if (fold.read(name, cuts) != current['status']
            or sum(counts.values()) != 1 << len(witnesses)):
        raise ValueError('Revision projection mismatch')
    nearest = fold.distances(name, cuts)
    restore = fold.distances(name, cuts, 'restore')
    withdraw = fold.distances(name, cuts, 'withdraw')
    outcomes = {}
    for status in ANY:
        cost, n, masks = nearest.get(status, (None, 0, []))
        examples = []
        for mask in masks:
            changed = cuts.symmetric_difference(mask)
            after = evaluate(witnesses, goals, changed)
            if (after['goals'][name]['status'] != status or len(changed ^ cuts) != cost
                    or evaluate(witnesses, goals, changed.symmetric_difference(mask)) != original):
                raise ValueError('Failed replay or undo')
            examples.append(dict(restore=sorted(cuts - changed), withdraw=sorted(changed - cuts),
                                 changed_goals=sorted(k for k, g in after['goals'].items()
                                                      if g['status'] != original['goals'][k]['status']),
                                 replayed=True, undo_verified=True))
        outcomes[status] = dict(valuations=counts.get(status, 0), distance=cost,
                                restore_only=restore[status][0] if status in restore else None,
                                withdraw_only=withdraw[status][0] if status in withdraw else None,
                                nearest_count=n, examples=examples, truncated=n > len(examples))
    # A stable grade and status can conceal a lost explanation.
    sensitivity = {'status_changed': [], 'supports_only': [], 'neither': []}
    for w in fold.names:
        other = evaluate(witnesses, goals, cuts ^ {w})['goals'][name]
        if other['status'] != fold.read(name, cuts ^ {w}):
            raise ValueError('Single-change projection mismatch')
        key = ('status_changed' if current['status'] != other['status'] else
               'supports_only' if current['supports'] != other['supports'] else 'neither')
        sensitivity[key].append(w)
    return dict(schema='nabt.revision.v1', goal=name, current=current['status'],
                projection='GOAL_STATUS_ONLY', valuations=1 << len(witnesses),
                decision_nodes=nodes, single_toggle=sensitivity, outcomes=outcomes,
                scope='COUNTERFACTUAL_ONLY', authority='NONE', action=None,
                evidence_changed=False, independent_resolution_required=True)
