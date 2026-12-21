"""One recursive, evidence-gated fold over a typed Arabic reading forest.

Leaves refer to the reversible source, not to propositions. Rule evidence is
installed locally. No client or neural label may supply a premise or authority.
"""
from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256

from nabt.alphabet import ALPHABET_ID
from . import thought_lexicon as lex
from .causal_policy import evidence_status, _status
from .fiber116_open import encode, decode, _scopes, _uncertain_marks
from .operations import exact_terms

SCHEMA = 'nabt.thought116.v1'
STAGES = ('surface', 'occurrence', 'concept', 'property', 'slot', 'relation',
          'predication', 'judgment', 'interpretation', 'reusable_reading')
MAX_TERMS = 48
# A negative witness is for this finite *structural* blocker only. It is
# emitted by a successful check, never by failure to find an outside event.
BLOCKERS = {3: 'UNRELATED_GENUS', 4: 'SLOT_NOT_DECLARED',
            5: 'FRAME_MISMATCH', 6: 'UNRESOLVED_SCOPE_OR_QUESTION',
            7: 'NO_LOCAL_TESTIMONY'}


@dataclass(frozen=True)
class Node:
    grade: int
    children: tuple
    data: dict
    witness: str = ''
    alternative: bool = False
    opposed: str = ''
    clearance: str = ''


def gate(grade, children, alternative, support, oppose):
    """Strict formation and the PASS projection shared with Thought116.lean."""
    if (type(grade) is not int or not 1 <= grade <= 9 or not children or
            any(type(b) is not bool for b in (alternative, support, oppose)) or
            any(type(g) is not int or not 0 <= g < grade or type(p) is not bool
                for g, p in children)):
        return False
    return support and not oppose and (any if alternative else all)(p for _, p in children)


def fold(nodes, cuts=()):
    """Retain child edges, including suspended paths. A cut never changes text."""
    cuts = frozenset(cuts)

    @lru_cache(None)
    def visit(key):
        node = nodes[key]
        if type(node.grade) is not int or not 0 <= node.grade < len(STAGES):
            raise ValueError('Invalid grade')
        if node.grade == 0:
            if node.children or node.witness or node.opposed or node.clearance or 'block' not in node.data:
                raise ValueError('Invalid occurrence leaf')
            return 'PASS'
        if (not node.children or not node.witness or node.witness == node.opposed
                or (node.grade in BLOCKERS) != bool(node.clearance)
                or (node.clearance and node.clearance in (node.witness, node.opposed))
                or any(k not in nodes or nodes[k].grade >= node.grade for k in node.children)):
            raise ValueError('Invalid forward link, witness or empty construction')
        states = [visit(k) for k in node.children]
        support = node.witness not in cuts and node.clearance not in cuts
        oppose = bool(node.opposed and node.opposed not in cuts)
        premise = evidence_status(support, oppose)
        guard = dict(SUPPORTED='PASS', REFUTED='BLOCKED', UNKNOWN='DEFER',
                     CONFLICT='CONFLICT')[premise]
        if node.alternative:
            children = next(s for s in ('PASS', 'CONFLICT', 'DEFER', 'BLOCKED') if s in states)
        else:
            children = _status(set(states))
        result = _status({guard, children})
        bits = [(nodes[k].grade, s == 'PASS') for k, s in zip(node.children, states)]
        if (result == 'PASS') != gate(node.grade, bits, node.alternative, support, oppose):
            raise ValueError('PASS and signed projections diverged')
        return result

    return {k: visit(k) for k in nodes}


def validate(text, options):
    if (type(options) is not dict or set(options) - {'withdraw','allam'}
            or ('allam' in options and options['allam'] is not True)
            or not isinstance(text, str) or not text.strip() or len(text.encode()) > 2048
            or len(exact_terms(text)) > MAX_TERMS):
        raise ValueError('Expected a bounded utterance with local withdrawals only')
    cuts = options.get('withdraw', [])
    if (type(cuts) is not list or len(cuts) > 128
            or any(type(i) is not str or not i or len(i) > 96 for i in cuts)
            or len(cuts) != len(set(cuts))):
        raise ValueError('Invalid local withdrawal list')
    if cuts:
        ledger = Builder(text)
        if not set(cuts) <= ledger.witnesses.keys():
            raise ValueError('Unknown witness for this utterance')


class Builder:
    """Parse only complete local constructions. Keep unknown and rejected spans."""

    def __init__(self, text):
        self.text, self.tape = text, encode(text)
        if decode(self.tape) != text:
            raise ValueError('Source roundtrip failed')
        self.terms = exact_terms(text)
        self.words, self.kinds, self.nodes, self.witnesses = {}, {}, {}, {}
        self.failures, self.statements, self.roots = [], [], []
        self.answers = []
        self.scopes = _scopes(text)
        self._surface()
        if not self.scopes['balanced'] or _uncertain_marks(text):
            self.reject('UNSTABLE_SCOPE_OR_MARKS', list(self.words))
        else:
            self._clauses()
            self._reuse()

    def add(self, key, grade, children, witness, *, alternative=False, opposed='', **data):
        if key in self.nodes:
            raise ValueError('Duplicate local node')
        clearance = 'clear:'+key if grade in BLOCKERS else ''
        if clearance:
            self.witnesses[clearance] = dict(positive=False, targets=[key],
                                              blocker=BLOCKERS[grade], structural_only=True)
        self.nodes[key] = Node(grade, tuple(children), data, witness, alternative, opposed, clearance)
        for name, positive in ((witness, True), (opposed, False)):
            if name:
                self.witnesses.setdefault(name, dict(positive=positive, targets=[]))['targets'].append(key)
        return key

    def reject(self, code, items):
        self.failures.append(dict(reason=code, terms=list(items)))

    def _surface(self):
        offset = 0
        starts = {}
        for j, block in enumerate(self.tape):
            unit = decode([block])
            end = offset + len(unit.encode())
            starts[offset] = j
            self.nodes[f'b{j}'] = Node(0, (), dict(block=j, utf8_span=[offset, end]))
            offset = end
        starts[offset] = len(self.tape)
        for i, term in enumerate(self.terms, 1):
            a, b = term['utf8_span']
            lo, hi = starts[a], starts[b]
            # Only a reconstruction from the archived A116 blocks enters lookup.
            surface = decode(self.tape[lo:hi])
            if surface != term['surface']:
                raise ValueError('Wrong byte alignment')
            word = lex.POINTED.get(surface, surface)
            kind = lex.LEX.get(word)
            self.words[i], self.kinds[i] = word, kind
            self.add(f'w{i}', 1, [f'b{j}' for j in range(lo, hi)], f'span:{i}',
                     term=i, utf8_span=[a, b], blocks=[lo, hi])
            if kind is None:
                self.reject('UNRESOLVED_WORD', [i])
                continue
            parent, genus, trait, slot = lex.TYPES[kind]
            origin = parent
            while origin not in lex.GENERAL:
                origin = lex.TYPES[origin][0]
            if origin not in lex.PARENTS[kind]:
                raise ValueError('Unrelated genus')
            self.add(f'c{i}', 2, [f'w{i}'], f'lex:{i}', kind=kind, genus=genus, domain=lex.DOMAINS[origin], term=i,
                     unique_vocalization=False)
            self.add(f'p{i}', 3, [f'c{i}'], 'inherit:'+kind, origin=origin,
                     lineage=sorted(lex.PARENTS[kind]), inherited=lex.GENERAL[origin],
                     description=trait, contextual_attribute_inherited=False)
            if not slot:
                raise ValueError('Unregistered slot')
            self.add(f's{i}', 4, [f'p{i}'], 'slot:'+slot, slot=slot, event_established=False)

    def _clauses(self):
        # Quote boundaries and sentence punctuation cannot silently collapse.
        # Only a direct, immediately adjacent speaker frame binds a quote.
        stack, part, previous, speaker, mode = [], [], None, None, 'ROOT'
        last = 0
        for i in range(1, len(self.terms)+2):
            start = self.terms[i-1]['codepoint_span'][0] if i <= len(self.terms) else len(self.text)
            gap = self.text[last:start]
            marker = self.kinds.get(i) == 'marker'
            for ch in gap:
                if ch.isspace():
                    continue
                if ch not in '«»،,.؛;:!؟?。':
                    self.reject('UNSUPPORTED_BOUNDARY', list(self.words))
                    return
            if gap.strip() or marker or i > len(self.terms):
                if part:
                    previous = self._sentence(part, mode, speaker, previous,
                                              any(c in gap for c in '؟?'))
                    part = []
                for ch in gap:
                    if ch == '«':
                        stack.append((mode, speaker))
                        mode = f'QUOTE:{len(stack)}:{i}'
                        speaker = (previous['node'] if previous and previous['relation'] == 'say'
                                   and previous['polarity'] == 'affirmed' else None)
                        previous = None
                    elif ch == '»':
                        mode, speaker = stack.pop()
                        previous = None
                    elif ch in '؟?؛;!.。':
                        previous = None
            if i <= len(self.terms):
                part.append(i)
                last = self.terms[i-1]['codepoint_span'][1]

    def _sentence(self, ids, scope, speaker, previous, question):
        if not ids or any(not self.kinds[i] for i in ids):
            self.reject('PARTIAL_CLAUSE', ids)
            return None
        rest = list(ids)
        marker = rest.pop(0) if self.kinds[rest[0]] == 'marker' else None
        link = [marker] if marker else []
        if marker and rest and self.words[rest[0]] in ('أنني', 'أن', 'إن'):
            link.append(rest.pop(0))
        negative = rest.pop(0) if rest and self.kinds[rest[0]] == 'negative' else None
        reason = next((j for j, t in enumerate(rest) if self.kinds[t] == 'purpose'
                       or (j > 0 and self.words[t] in lex.ATTACHED and
                           self._frame(rest[:j]) is not None)), len(rest))
        core, tail = rest[:reason], rest[reason:]
        frame = self._frame(core)
        if (not frame or question or (scope != 'ROOT' and not speaker)
                or (self.words[core[0]] == 'أرتو' and self.words.get(negative) != 'لم')
                or (self.words[core[0]] in ('يصل','تصل') and
                    (self.words.get(negative) != 'لم' or
                     self.terms[core[0]-1]['surface'] not in lex.POINTED))):
            self.reject('QUESTION' if question else 'UNRESOLVED_SCOPE_OR_FRAME', ids)
            return None
        relation, subject, predicate, obj, allowed = frame
        start = str(core[0])
        r = self.add('r'+start, 5, [f's{i}' for i in core], 'fit:'+start,
                     relation=relation, subject=subject, predicate=predicate, object=obj,
                     compatible_orientations=list(allowed))
        polarity = 'negated' if negative else 'affirmed'
        deps = [r] + ([f's{negative}'] if negative else [])
        p = self.add('n'+start, 6, deps, 'syntax:'+start, polarity=polarity, scope=scope)
        j = self.add('j'+start, 7, [p] + ([speaker] if speaker else []),
                     'reading:'+start, scope=scope, speaker=speaker, polarity=polarity,
                     interpretation='QUOTED_CONTENT' if speaker else 'TEXT_ONLY')
        row = dict(first=ids[0], last=ids[-1], node=p, judgment=j, scope=scope, subject=subject,
                   predicate=predicate, object=obj, relation=relation, polarity=polarity,
                   motive=None, second=None, speaker=speaker)
        roots = [j]
        # A named need can also index earlier knowledge in the forward direction.
        # This yields compatible *candidates*, never the selection or occurrence
        # of an action. The same genus alone cannot equate thirst with hunger.
        if relation == 'want' and not negative and not tail:
            choices = [dict(relation=rel, desired=goal, outcome=outcome)
                       for (rel, kind), (goal, outcome) in lex.GOAL.items()
                       if kind == self.kinds[obj] and
                       (self.words[obj] == goal or self.words[obj] in lex.REASONS[rel].split())]
            if choices:
                routes = self.add('routes'+start, 8, [j, f's{obj}'], 'relevance:'+start,
                                  form='COMPATIBLE_ONLY', candidates=choices, chosen=None,
                                  cue=obj, scope=scope, actual_satisfaction=None)
                row['routes'] = routes
                roots.append(routes)
            else:
                self.reject('NO_MATCHING_GOAL_BRIDGE', [obj])
        if tail:
            connector = tail[0] if self.kinds[tail[0]] == 'purpose' else None
            cues = tail[1:] if connector else tail
            cue = cues[0] if cues else None
            complement = self.words[cues[1]] if len(cues) == 2 else ''
            extra_ok = ((relation == 'embrace' and complement in ('إليه','إليها'))
                        or (relation in ('pray','prostrate') and complement in ('لله','للرب')))
            valid = (cue and (len(cues) == 1 or extra_ok) and self.kinds[cue] in allowed
                     and (relation not in lex.REASONS or
                          self.words[cue] in lex.REASONS[relation].split())
                     and (self.words.get(connector) != 'لأنني' or subject == 'implicit:1'))
            if valid and not negative:
                reason_type = self.kinds[cue]
                why = self.add('why'+start, 7, [p] + [f's{i}' for i in tail]
                               + ([speaker] if speaker else []), 'reason:'+start,
                               kind=reason_type, connector=connector, cue=cue, terms=tail,
                               scope=scope, reading='STATED_LINK_ONLY')
                row['motive'] = why
                roots.append(why)
                pair = lex.GOAL.get((relation, reason_type))
                if pair:
                    goal, outcome = pair
                    expected = self.add('aim'+start, 8, [why, j], 'bridge:'+start,
                                        form='HYPOTHESIZED_GOAL', desired=goal, outcome=outcome,
                                        actual_satisfaction=None)
                    row['goal'] = expected
                    roots.append(expected)
            else:
                self.reject('NEGATED_OR_UNRESOLVED_REASON', tail)
        if marker:
            if previous and previous['scope'] == scope:
                first = previous['judgment']
                changes = [k for k in ('relation', 'polarity', 'subject', 'predicate', 'object')
                           if self._meaning(row[k]) != self._meaning(previous[k])]
                reasons = [entry['motive'] for entry in (previous, row) if entry['motive']]
                if len({self.words[self.nodes[k].data['cue']] for k in reasons}) > 1 or len(reasons) == 1:
                    changes.append('stated_reason')
                second = self.add('second'+start, 8, [first, j] + reasons + [f's{i}' for i in link],
                                  'clarify:'+str(marker), before=first, after=j, scope=scope,
                                  form='CLARIFICATION', distinctions=changes, overrides_first=False)
                row['second'] = second
                roots.append(second)
            else:
                self.reject('NO_LOCAL_ANTECEDENT', link)
        for item in roots:
            self.roots.append(self.add('remember:'+item, 9, [item], 'recall:'+item,
                                       source=item, status_scope='REUSABLE_AS_SCOPED_READING'))
        self.statements.append(row)
        return row

    def _reuse(self):
        # A new question uses a previous scoped path. Only adjacent, first-person
        # accounts in the same scope are compared. Time and truth stay unresolved.
        for earlier, later in zip(self.statements, self.statements[1:]):
            if ('goal' not in earlier or earlier['scope'] != later['scope']
                    or earlier['last'] + 1 != later['first']
                    or earlier['subject'] != 'implicit:1' or later['subject'] != 'implicit:1'):
                continue
            aim = earlier['goal']
            if self.nodes[aim].data['outcome'] == later['relation']:
                result = self.add('compare:'+aim, 9, [aim, later['judgment']], 'compare:'+aim,
                                  source=aim, answer=later['polarity'],
                                  modality='FOLLOWING_SELF_REPORT_ONLY', actual_satisfaction=None)
                self.answers.append(result)
                self.roots.append(result)
        groups = {}
        for s in self.statements:
            # This query asks for a mention, never a count of events.
            groups.setdefault((s['scope'], s['relation'], s['polarity']), []).append(s['judgment'])
        for (_, relation, polarity), members in groups.items():
            if len(members) > 1:
                key = 'any:'+members[0]
                self.roots.append(self.add(key, 9, members, 'index:'+members[0], alternative=True,
                                           relation=relation, polarity=polarity, query='ANY_MENTION'))

    def _meaning(self, ref):
        return self.words[ref] if type(ref) is int else ref

    def _frame(self, ids):
        if not ids:
            return None
        first = ids[0]
        kind = self.kinds[first]
        def person(i):
            return 'person' in lex.PARENTS[self.kinds[i]]
        if kind == 'speech' and len(ids) == 2 and person(ids[1]):
            return 'say', ids[1], first, None, ()
        if len(ids) == 2:
            other = self.kinds[ids[1]]
            if 'physical' in lex.PARENTS[kind] and other == 'temperature':
                return 'sensation', first, ids[1], None, ()
            if kind == 'value' and other == 'evaluation':
                return 'evaluation', first, ids[1], None, ()
            if person(first) and other == 'evaluation':
                return 'evaluation', first, ids[1], None, ()
            if person(first) and other == 'organic' and self.words[ids[1]] in (
                    'عطشان','عطشى','جائع','جائعة','جوعان','ظمآن','ظمأى','متعب',
                    'متعبة','نعسان','مرهق','مرهقة'):
                return 'sensation', first, ids[1], None, ()
            if person(first) and other in lex.MOTIVES and self.words[ids[1]] in (
                    'خائف','خائفة','خاشع','خاشعة','مشتاق','مشتاقة'):
                return 'reported_state', first, ids[1], None, ()
        if kind != 'action':
            return None
        implicit, relation, need, allowed = lex.FRAMES[self.words[first]]
        if not implicit and (len(ids) < 2 or not person(ids[1])):
            return None
        subject = 'implicit:1' if implicit else ids[1]
        args = ids[1 if implicit else 2:]
        if need is None and not args:
            return relation, subject, first, None, allowed
        if need == 'directed' and len(args) == 1 and self.kinds[args[0]] == 'danger':
            return 'fear_source', subject, first, args[0], allowed
        if need == 'directed' and len(args) == 2 and self.kinds[args[0]] == 'direction':
            if self.words[args[0]] == 'من' and (person(args[1]) or self.kinds[args[1]] == 'danger'):
                return 'fear_source', subject, first, args[1], allowed
            if self.words[args[0]] == 'على' and person(args[1]):
                return 'fear_for', subject, first, args[1], allowed
        if len(args) == 1:
            k = self.kinds[args[0]]
            if (need == lex.TYPES[k][3] or (need == 'person' and person(args[0]))
                    or (need == 'motive' and k in lex.MOTIVES)):
                return relation, subject, first, args[0], allowed
        return None


def analyze(text, source_id, options):
    validate(text, options)
    ledger = Builder(text)
    cuts = sorted(options.get('withdraw', []))
    now = fold(ledger.nodes, cuts)
    original = fold(ledger.nodes) if cuts else now
    nodes = {k: dict(grade=n.grade, stage=STAGES[n.grade], children=list(n.children),
                     data=n.data, status=now[k], witness=n.witness or None,
                     opposed=n.opposed or None, clearance=n.clearance or None,
                     alternative=n.alternative)
             for k, n in ledger.nodes.items()}
    return dict(schema=SCHEMA, alphabet=ALPHABET_ID, source_id=source_id,
                source_sha256=sha256(text.encode()).hexdigest(), tape=ledger.tape, terms=ledger.terms,
                statements=ledger.statements, roots=ledger.roots, nodes=nodes,
                changed=[k for k in original if now[k] != original[k]], withdrawn=cuts,
                active_roots=[k for k in ledger.roots if now[k] == 'PASS'],
                witnesses={k: dict(v, active=k not in cuts) for k, v in ledger.witnesses.items()},
                comparisons=ledger.answers, actual_satisfaction=None,
                active_judgments=[s['judgment'] for s in ledger.statements
                                  if now[s['judgment']] == 'PASS'],
                residuals=ledger.failures, scopes=ledger.scopes, source_restored=True,
                status='DEFER', authority='NONE', actual_motive=None, world_truth=None,
                chosen=None, action=None, exhaustive=False, human_adjudication=False)
