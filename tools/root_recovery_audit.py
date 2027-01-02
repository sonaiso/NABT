"""Internal inverse-template proposal diagnostic, not a NABT license or gateway.
Raw span carrier expansion retains origin. A learned pattern is a hypothesis,
not proof of a rule or claim that a word/root is lexically attested.
"""
from collections import Counter, defaultdict
from functools import lru_cache
from itertools import combinations
import unicodedata as U
import math
HAMZA=str.maketrans('أإؤئآٱى','ءءءءءاي')
WEAK='وي'
CARRIERS=set('ابتثجحخدذرزسشصضطظعغفقكلمنهويءة')
MARKS='َُِْ'
RULES={
 'R00':('direct_root_slots','الميزان الصرفي؛ تعيين الأصل يتطلب شاهدًا'),
 'R01':('explicit_shadda_expansion','فك بنية الشدة الصريحة؛ لا يثبت موضع الجذر'),
 'R02':('weak_deletion','إعلال بالحذف؛ موضع المحذوف وباب التصريف شاهدان لازمان'),
 'R03':('weak_replacement','إعلال بالقلب؛ الأصالة الواوية/اليائية وشرط الحركة'),
 'R04':('iftial_assimilation','إبدال فاء افتعل/الواو وتاء الافتعال؛ الوزن والإدغام'),
 'R05':('orthographic_projection','طي رسم الهمزة/الألف الصغيرة؛ ليس تمثيل الصوت'),
}
AUTHORITY='PROPOSAL_ONLY'
def norm_root(s):return s.translate(HAMZA)
@lru_cache(maxsize=100000)
def atoms(raw):
    """Projected carriers and marks; explicit provenance includes scalar spans.
    A dagger alif is projected to a distinct virtual carrier; no source rewrite."""
    groups=[]
    for i,c in enumerate(raw):
        if U.category(c).startswith('M') and groups:groups[-1][1]=i+1
        else:groups.append([i,i+1])
    output=[]
    for a,b in groups:
        g=raw[a:b];base=g[0];m=g[1:]
        if base=='ـ' and ('ٔ' in m or 'ٕ' in m):base='ء'
        elif base=='ـ':continue
        if 'ٔ' in m or 'ٕ' in m:
            if base in 'اويـ':base='ء'
        base=base.translate(HAMZA)
        if base not in CARRIERS:continue
        v=next((x for x in m if x in MARKS),'')
        if not v:v=next(({'ً':'َ','ٌ':'ُ','ٍ':'ِ'}[x] for x in m if x in 'ًٌٍ'),'')
        if 'ّ' in m:output.append((base,'ْ',a,b,'R01'))
        output.append((base,v,a,b,'R05' if base!=g[0] else 'R00'))
        if 'ٰ' in m:output.append(('ا','',a,b,'R05'))
    return tuple(output)
def key(raw):
    a=atoms(raw);return ''.join(x[0] for x in a),tuple(x[1] for x in a)
# Pattern is (surface length, literal constraints, root sequence slots,
# operations). Root slot 'S' copies one actual carrier, 'F' retains a weak
# or assimilated radical explicitly; no enumeration of arbitrary radicals.
@lru_cache(maxsize=100000)
def align(raw,root,tag):
    chars,marks=key(raw);root=norm_root(root);n=len(chars)
    if len(root) not in (3,4) or n>14 or n<1:return ()
    if any(x not in CARRIERS for x in root):return ()
    best=99; out=set()
    def search(i,start,slots,used,ops,cost):
        nonlocal best,out
        if cost>best or cost>4:return
        if i==len(root):
            if cost<best:best=cost;out=set()
            lit=tuple((j,c) for j,c in enumerate(chars) if j not in used)
            out.add((n,lit,tuple(slots),tuple(ops)))
            return
        r=root[i]
        for j in range(start,n):
            ch=chars[j]
            if ch==r:
                search(i+1,j+1,slots+[('S',j)],used|{j},ops,cost)
            elif r in WEAK and ch in 'اوي' and not (i==0 and tag=='V' and j==0 and ch=='ي' and marks[0] in ('َ','ُ','')):
                # The replacement carrier must be literal on surface.
                # In a verb, initial ya with a potential imperfect-prefix state
                # is not a root replacement in this diagnostic profile. Preserve
                # the deleted initial weak radical instead; the actual tense remains a premise.
                search(i+1,j+1,slots+[('F',r)],used,ops+[(i,'R03',j,ch)],cost+1)
            elif i==0 and tag=='V' and r in 'ويذثطد' and ch in 'تدثط' and j+1<n and chars[j+1]==ch:
                # Specific assimilation of first root radical in apparent double.
                search(i+1,j+1,slots+[('F',r)],used,ops+[(i,'R04',j,ch)],cost+2)
        if r in WEAK:
            search(i+1,start,slots+[('F',r)],used,ops+[(i,'R02',-1,'')],cost+2)
    search(0,0,[],set(),[],0)
    # Do not let deletion of two weak radicals produce an unconstrained root
    # without at least one surviving root carrier (e.g. قِ may be a candidate).
    return tuple(sorted(p for p in out if any(k=='S' for k,_ in p[2]))[:24])
def replay(pattern,raw):
    chars,_=key(raw);n,lit,slots,ops=pattern
    if len(chars)!=n or any(chars[j]!=c for j,c in lit):return None
    return ''.join(chars[v] if k=='S' else v for k,v in slots)
class Inverse:
    def __init__(self):
        self.exact=defaultdict(Counter);self.coarse=defaultdict(Counter);self.prefix=defaultdict(set);self.suffix=defaultdict(set);self.stats=Counter()
    def add(self,raw,root,tag):
        chars,marks=key(raw)
        for p in align(raw,root,tag):
            assert replay(p,raw)==norm_root(root)
            self.exact[tag,len(chars),marks][p]+=1;self.coarse[tag,len(chars)][p]+=1
            self.stats['aligned_patterns']+=1
        self.stats['rooted_stems']+=1
    def fit(self,examples):
        for raw,root,tag in examples:self.add(raw,root,tag)
        return self
    @lru_cache(maxsize=60000)
    def candidates(self,raw,tag):
        chars,marks=key(raw);n=len(chars);result={}
        def use(table,mode):
            for p,s in table.items():
                root=replay(p,raw)
                if root is None:continue
                ops=p[3];rule_ids=sorted({'R00'}|{x[1] for x in ops}|{x[4] for x in atoms(raw) if x[4]!='R00'})
                # Distinct derivations retained as IDs? Keep all applicable signatures count;
                # best feature path for ranking plus complete rule family union.
                score=math.log1p(s)+2*mode-.75*len(ops)
                x=result.get(root)
                if x is None:
                    result[root]=[score,s,mode,len(ops),set(rule_ids),1,p]
                else:
                    x[4].update(rule_ids);x[5]+=1
                    if score>x[0]:x[0:4]=[score,s,mode,len(ops)];x[6]=p
        use(self.exact.get((tag,n,marks),{}),1)
        # Always retain coarse as proposals; missing mark not evidence of a vowel.
        use(self.coarse.get((tag,n),{}),0)
        return tuple((rt,x[0],x[1],x[2],x[3],tuple(sorted(x[4])),x[5],x[6]) for rt,x in sorted(result.items()))
    def paths(self,raw,tag,root):
        # Retrieve all matching learned paths for a root; the best rank path
        # is not the only possible derivation. No grammar completeness claim.
        chars,marks=key(raw);n=len(chars);result={}
        for mode,table in (('coarse',self.coarse.get((tag,n),{})),('exact',self.exact.get((tag,n,marks),{}))):
            for pattern,support in table.items():
                if replay(pattern,raw)==root:result.setdefault(pattern,{})[mode]=support
        return tuple((p,dict(m)) for p,m in sorted(result.items()))
    def describe(self,raw,pattern):
        a=atoms(raw);r=replay(pattern,raw)
        if r is None:return None
        # Original raw is retained independently. Each copied root slot binds
        # to one or more exact source scalars; deleted slot has no false span.
        traces=[]
        for i,(k,v) in enumerate(pattern[2]):
            if k=='S':
                ch,mark,s,e,op=a[v];traces.append({'slot':i+1,'radical':ch,'source_scalar':[s,e],'source_utf8':[len(raw[:s].encode()),len(raw[:e].encode())],'projection':op})
            else:
                op=next(x for x in pattern[3] if x[0]==i)
                j=op[2];sp=[a[j][2],a[j][3]] if j>=0 else None
                traces.append({'slot':i+1,'radical':v,'source_scalar':sp,'source_utf8':[len(raw[:sp[0]].encode()),len(raw[:sp[1]].encode())] if sp else None,'projection':op[1],'missing':'lexeme/class/conditioning witness'})
        return {'raw':raw,'root':r,'raw_utf8_hex':raw.encode().hex(),'trace':traces,'authority':AUTHORITY,'state':'DEFER','missing':['independent_root_and_lexeme_witness','template_and_rule_conditions','context_if_ambiguous']}
