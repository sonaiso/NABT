"""Bounded coverage of the installed A116 law, never a new language owner.

Exact identity, declared sound-shape, partition candidates and linguistic evidence
are distinct. The FDE ledger supports only the installed finite law result.
"""
from functools import lru_cache, reduce
from hashlib import sha256
from itertools import product
from math import comb
from .core import Atom, Node, Stage, Ledger, ReviewPolicy
from .fde import FDEEngine, FDERule, Ref, And, receipt_data
from ..alphabet import ALPHABET_ID, LAW_ID, render_word
from ..codec import encode_cells, decode_number, pack_cells, unpack_cells
from ..machine import _load_table

VERSION = "nabt.a116-joint-coverage.v1"
FACTS = ("identity", "entry", "mode", "trace")
PREMISES = (*FACTS, "rule")
MODES = ("wasl", "waqf")
MISSING_LANGUAGE = (
    "source_utf8_spans_and_reading_alignment",
    "independent_lexical_or_conventional_witness",
    "root_slot_and_derivational_template",
    "morphological_and_syntactic_binding",
    "semantic_relation_and_independent_warrant",
    "exhaustive_phenomenon_domain_and_counterevidence",
)

def shape_trace(cells):
    t = _load_table()
    q = 0
    states = [q]
    for a in cells:
        q = t.transitions[q][a][0]
        states.append(q)
    return states

def _partitions(cells):
    n = len(cells)
    for mask in range(1 << (n-1)):
        cuts = [0] + [i for i in range(1,n) if mask & (1 << (i-1))] + [n]
        yield [{"cell_span":[a,b], "native_number":encode_cells(cells[a:b]),
                "role":"DEFER_UNTYPED_PARTITION"} for a,b in zip(cuts,cuts[1:])]

def validate(payload):
    if type(payload) is not dict or set(payload) - {"cells","mode","withdraw"}:
        raise ValueError("A116 joint coverage accepts cells, mode and withdrawals only")
    if type(payload.get("cells")) is not list or not 1 <= len(payload["cells"]) <= 5:
        raise ValueError("Expected one to five canonical cells")
    if any(type(x) is not int or not 0 <= x < 116 for x in payload["cells"]):
        raise ValueError("Invalid A116 identity")
    if type(payload.get("mode")) is not str or payload["mode"] not in MODES:
        raise ValueError("Expected wasl or waqf")
    w = payload.get("withdraw", [])
    if type(w) is not list or any(type(x) is not str or x not in PREMISES for x in w) or len(set(w)) != len(w):
        raise ValueError("Only fixed premise withdrawals are allowed")
    return {"cells":list(payload["cells"]), "mode":payload["mode"], "withdraw":list(w)}

@lru_cache(maxsize=1)
def _coverage():
    t = _load_table()
    counts = [0]*97
    counts[0] = 1
    lengths = []
    for n in range(1,6):
        nxt = [0]*97
        for q,count in enumerate(counts):
            for r,_ in t.transitions[q]:
                nxt[r] += count
        counts = nxt
        total = 116**n
        if sum(counts) != total:
            raise ValueError("Unclosed finite transition partition")
        lengths.append({"cells":n,"identities":total,"fixed_bits":(total-1).bit_length(),
                        "wasl":sum(c for q,c in enumerate(counts) if t.wasl[q]),
                        "waqf":sum(c for q,c in enumerate(counts) if t.waqf[q]),
                        "dead":counts[96],"state_histogram":list(counts),
                        "partition_candidates_per_identity":2**(n-1)})
    # State-conditioned single-syllable *candidates*, not all accepted words.
    # q1..3: short nucleus; q4: matching madd; q67..95: first coda
    # after short nucleus; q6..34: first coda after long; q35/36: second coda.
    starts = [a for a in range(116) if 1 <= t.transitions[0][a][0] <= 3]
    shapes = dict.fromkeys(("CV","CVV","CVC","CVVC","CVCC","CVVCC"),0)
    shapes["CV"] = len(starts)
    for a in starts:
        q=t.transitions[0][a][0]
        for b in range(116):
            r=t.transitions[q][b][0]
            if r==4:
                shapes["CVV"] += 1
                for c in range(116):
                    s=t.transitions[r][c][0]
                    if 6<=s<=34:
                        shapes["CVVC"] += 1
                        shapes["CVVCC"] += sum(z==36 for z,_ in t.transitions[s])
            elif 67<=r<=95:
                shapes["CVC"] += 1
                shapes["CVCC"] += sum(z==35 for z,_ in t.transitions[r])
    # These inventories distinguish carriers from phonemes; V here is a short
    # vowel quality. Quantity and Arabic admissibility are separate contracts.
    slots=[{"c":n,"carrier_sequences":29**n,"non_alif_carrier_candidates":28**n,
            "v_short_quality_sequences":3**n,"mark_sequences_including_sukun":4**n,
            "carrier_multisets":comb(28+n,n)} for n in range(1,6)]
    quotas=[{"c":c,"v":v,"ordered_binary_shapes":comb(c+v,c)}
            for c,v in product(range(1,6),repeat=2)]
    return {"law_table_sha256":t.digest,"lengths":lengths,"slot_domains":slots,
            "ordered_cv_quotas":quotas,"single_syllable_candidates":shapes,
            "terminal_modes":{"CV":"BOTH","CVV":"BOTH","CVC":"BOTH","CVVC":"BOTH",
                              "CVCC":"WAQF_ONLY","CVVCC":"WAQF_ONLY"},
            "mathematical_domain_closed":True,"arabic_phenomena_closed":False}
def coverage():
    from copy import deepcopy
    return deepcopy(_coverage())

def evidence(payload):
    p=validate(payload)
    xs=p["cells"]; mode=p["mode"];trace=shape_trace(xs);t=_load_table()
    final=bool(getattr(t,mode)[trace[-1]])
    scope=VERSION+":"+mode+":"+":".join(map(str,xs))
    def node(key,args=(),stage=Stage.INPUT):
        return Node(stage,Atom(key,tuple(map(str,args))),scope)
    facts={"identity":node("exact_a116_identity",xs),
           "entry":node("declared_start_state",(0,)),
           "mode":node("declared_terminal_mode",(mode,)),
           "trace":node("installed_joint_trace",(t.digest,*trace,final))}
    claim=node("installed_sound_shape_licensed",stage=Stage.CONCEPTION)
    chosen=claim if final else claim.opposite()
    rule=FDERule("a116-joint",reduce(And,map(Ref,facts.values())),chosen,"rule")
    reviewer="installed-finite-law"
    l=Ledger(ReviewPolicy(frozenset({(VERSION,"FACT",reviewer,scope),(VERSION,"RULE",reviewer,scope)})))
    for k,v in facts.items():
        l.submit(k,kind="FACT",scope=scope,source=VERSION,source_revision=1,node=v)
        l.approve(k,reviewer,1)
    l.submit("rule",kind="RULE",scope=scope,source=VERSION,source_revision=1,rule_commitment=rule.commitment)
    l.approve("rule",reviewer,1)
    for k in p["withdraw"]:l.withdraw(k)
    return p,final,l,FDEEngine(l,[rule]),Ref(claim),Ref(chosen),facts,trace

def evaluate(payload):
    p,final,l,e,claim,chosen,facts,trace=evidence(payload)
    xs=p["cells"];n=len(xs)
    receipt=e.evaluate(claim)
    if not e.verify_receipt(receipt):raise ValueError("FDE replay mismatch")
    missing=e.missing_sets(chosen)
    missing_keys=[]
    for subset in missing:
        keys=[]
        for item in subset:
            if item.kind=="RULE":
                keys.append("rule")
            else:
                keys.extend(k for k,v in facts.items() if item.node==v)
        missing_keys.append(sorted(keys))
    if p["withdraw"] and receipt.status!="UNVERIFIED":
        raise ValueError("Withdrawal did not fail closed")
    numerator=0
    for a in xs:numerator=numerator*128+a+1
    # 2^(7n)*5^(7n)=10^(7n); exact decimal with no binary float.
    decimal="0."+str(numerator*5**(7*n)).zfill(7*n)
    native=encode_cells(xs); packed=pack_cells(xs)
    if decode_number(native)!=tuple(xs) or unpack_cells(packed)!=tuple(xs):
        raise ValueError("Installed identity failed restoration")
    return {"schema":VERSION,"alphabet":ALPHABET_ID,"law":LAW_ID,
            "scope":"CANONICAL_A116_START_STATE_AND_DECLARED_ENDING_ONLY",
            "identity":{"cells":xs,"native_number":native,"packed_hex":packed.hex(),
                        "prefix_numerator":numerator,"prefix_denominator":128**n,
                        "exact_decimal":decimal,"canonical_rendering":render_word(xs)},
            "state_trace":trace,"fde_status":receipt.status,"fde_receipt":receipt_data(receipt),
            "minimal_missing_on_declared_support":missing_keys,
            "span_candidates":list(_partitions(xs)),"span_scope":"CELL_INDEX_ONLY_NOT_SOURCE_UTF8",
            "coverage":coverage(),"linguistic_role":"DEFER","linguistic_missing":list(MISSING_LANGUAGE),
            "source_alignment_established":False,"lexicon_exhausted":False,
            "arabic_phenomena_closed":False,"neural_selection_permitted":False,
            "world_truth_established":False}
