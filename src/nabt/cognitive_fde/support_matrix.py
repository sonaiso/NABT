"""Boolean availability projection of installed signed support families.

This is a calculation view, not an evidence-admission or semantic authority.
Each column denotes an exact signed witness identity. Unknown and withdrawn
witnesses are absent; an explicit negative witness has its own column.
The FDE engine remains the owner of signed judgments and minimal-gap plans.
"""
from __future__ import annotations
from dataclasses import dataclass
from collections.abc import Mapping
from .core import Rejected, ResourceLimit

MAX_COLUMNS = 128
MAX_ROWS = 512
MAX_TERMS = 8192


def _identity(x):
    if type(x) is not str or not x or len(x) > 256:
        raise Rejected('exact bounded support identity required')
    return x


@dataclass(frozen=True)
class SupportMatrix:
    columns: tuple[str, ...]
    rows: tuple[frozenset[str], ...]
    outputs: tuple[tuple[str, tuple[int, ...]], ...]

    @classmethod
    def compile(cls, families):
        if not isinstance(families, Mapping) or not families:
            raise Rejected('nonempty installed family mapping required')
        if len(families) > MAX_ROWS:
            raise ResourceLimit('support output budget exceeded')
        cleaned = {}
        total = 0
        declared = set()
        for name, paths in families.items():
            _identity(name)
            if type(paths) not in (tuple, list):
                raise Rejected('support family must be a finite sequence')
            if len(paths) > MAX_ROWS:
                raise ResourceLimit('support family budget exceeded')
            unique = set()
            for path in paths:
                if type(path) not in (list, tuple, set, frozenset):
                    raise Rejected('support path must be a finite collection')
                total += len(path)
                if total > MAX_TERMS:
                    raise ResourceLimit('support term budget exceeded')
                checked = frozenset(_identity(w) for w in path)
                declared.update(checked)
                unique.add(checked)
            cleaned[name] = tuple(sorted(
                (s for s in unique if not any(t < s for t in unique)),
                key=lambda s: (len(s), tuple(sorted(s)))))
        rows = tuple(sorted(set(s for ps in cleaned.values() for s in ps),
                            key=lambda s: (len(s), tuple(sorted(s)))))
        columns = tuple(sorted(declared))
        if len(rows) > MAX_ROWS or len(columns) > MAX_COLUMNS:
            raise ResourceLimit('support matrix dimension budget exceeded')
        row_index = {s: i for i, s in enumerate(rows)}
        outputs = tuple((name, tuple(row_index[s] for s in cleaned[name]))
                        for name in sorted(cleaned))
        return cls(columns, rows, outputs)

    def validate_live(self, live):
        if type(live) not in (list, tuple, set, frozenset):
            raise Rejected('finite live witness IDs required')
        value = frozenset(_identity(x) for x in live)
        if not value <= set(self.columns):
            raise Rejected('live witness outside installed matrix domain')
        return value

    def evaluate(self, live):
        live = self.validate_live(live)
        counts = tuple(len(row & live) for row in self.rows)
        return self.from_counts(counts)

    def from_counts(self, counts):
        if (type(counts) not in (list, tuple) or len(counts) != len(self.rows)
                or any(type(n) is not int or not 0 <= n <= len(row)
                       for n, row in zip(counts, self.rows))):
            raise Rejected('bounded integer row counters required')
        fired = tuple(n == len(row) for n, row in zip(counts, self.rows))
        return {name: any(fired[i] for i in indices)
                for name, indices in self.outputs}

    def data(self):
        return {
            'schema': 'nabt.support-threshold-projection.v1',
            'columns': list(self.columns),
            'U': [[int(w in row) for w in self.columns] for row in self.rows],
            'thresholds': [len(row) for row in self.rows],
            'output_ids': [name for name, _ in self.outputs],
            'V': [[int(i in indices) for i in range(len(self.rows))]
                  for _, indices in self.outputs],
            'authority': 'SIGNED_WITNESS_AVAILABILITY_PROJECTION_ONLY',
            'empty_row': 'algebraic identity only; does not create a world fact',
            'negative_witness_is_separate_column': True,
        }


class IncrementalProjection:
    """Revisable counters; only rows incident to a changed column are visited."""
    def __init__(self, matrix, live=()):
        if not isinstance(matrix, SupportMatrix):
            raise Rejected('compiled support matrix required')
        self.matrix = matrix
        self.live = matrix.validate_live(live)
        self.counts = [len(row & self.live) for row in matrix.rows]
        self.incidence = {w: tuple(i for i, row in enumerate(matrix.rows) if w in row)
                          for w in matrix.columns}

    def update(self, live):
        live = self.matrix.validate_live(live)
        changed = sorted(self.live ^ live)
        visited = set()
        for w in changed:
            delta = 1 if w in live else -1
            for i in self.incidence[w]:
                self.counts[i] += delta
                visited.add(i)
        self.live = live
        return {'outputs': self.matrix.from_counts(self.counts),
                'changed_witnesses': changed, 'rows_visited': len(visited),
                'total_rows': len(self.matrix.rows),
                'counts': list(self.counts), 'wall_time_speedup_claimed': False}
