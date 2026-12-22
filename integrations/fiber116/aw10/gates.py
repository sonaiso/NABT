"""Internal replay of scoped governor and SLGE requirements. No authority."""
from __future__ import annotations

from dataclasses import asdict, dataclass, replace
from hashlib import sha256
import json
from pathlib import Path
from itertools import product

HERE = Path(__file__).resolve().parent
BANK = (HERE / "schemas.json").read_bytes()
TABLE = (HERE / "matrix.json").read_bytes()
if sha256(TABLE).hexdigest() != "ffeffb3cebd7ecd98f68ffe45289e35a00541f1b23417651985c4e5cf07a05d8":
    raise ValueError("Unexpected SLGE requirements")
SCHEMAS = json.loads(BANK)
MATRIX = {r["id"]: r for r in json.loads(TABLE)}
if set(SCHEMAS) != {str(i) for i in range(1, 101)} or tuple(MATRIX) != tuple(f"{i:02}" for i in range(1,16)):
    raise ValueError("Unexpected inventory")
VERSION = (sha256(BANK).hexdigest(), sha256(TABLE).hexdigest())
# Bits encode the set of remaining Boolean completions, not a probability.
CONFLICT, FALSE, TRUE, UNKNOWN = range(4)
NAMES = ["empty", "onlyFalse", "onlyTrue", "undetermined"]


def judge(required, blocker):
    """The order of the five verdicts matches GovernorLaw.judge."""
    if any(type(k) is not int or k not in range(4) for k in (required, blocker)):
        raise ValueError("invalid truth set")
    if CONFLICT in (required, blocker):
        return "conflict"
    if blocker == TRUE:
        return "vetoed"
    if required == FALSE:
        return "failedCondition"
    if (required, blocker) == (TRUE, FALSE):
        return "supported"
    return "awaitEvidence"


def aggregate(states, *, all_required):
    """Cartesian conjunction of conditions or disjunction of vetoes."""
    if not states:
        raise ValueError("empty premise family")
    if CONFLICT in states:
        return CONFLICT
    absorbing = FALSE if all_required else TRUE
    if absorbing in states:
        return absorbing
    if UNKNOWN in states:
        return UNKNOWN
    return TRUE if all_required else FALSE


@dataclass(frozen=True)
class Route:
    governor: int
    criterion: str
    scope: str
    alternative: str
    slot: int = 0
    occurrence: str = "fixture-1"

    def __post_init__(self):
        if type(self.governor) is not int or not 1 <= self.governor <= 100:
            raise ValueError("unknown governor")
        if self.criterion not in MATRIX or type(self.slot) is not int or not 0 <= self.slot < len(self.row["roles"]):
            raise ValueError("invalid criterion or slot")
        if not all(isinstance(k, str) and k.strip() for k in (self.scope, self.alternative, self.occurrence)):
            raise ValueError("empty evidence namespace")

    @property
    def row(self):
        return SCHEMAS[str(self.governor)]

    def atoms(self):
        req = {f"g{i}": label for i,label in enumerate(self.row["conditions"])}
        req["bind"] = "ثبوت انطباق سؤال المعيار على القراءة في هذا الموضع"
        req.update({f"m{i}": label for i,label in enumerate(MATRIX[self.criterion]["requirements"])})
        veto = {f"v{i}": label for i,label in enumerate(self.row["blockers"])}
        return req, veto

    def reference(self):
        row = self.row
        return dict(**asdict(self), version=VERSION, text_sha256=sha256(row["example"].encode()).hexdigest(),
                    cue_utf8=row["cue_utf8"], target_utf8=row["roles"][self.slot]["utf8"])


@dataclass(frozen=True)
class Witness:
    uid: str
    route: Route
    atom: str
    value: bool
    source: str

    def __post_init__(self):
        if type(self.value) is not bool or not all(isinstance(s,str) and s.strip() for s in (self.uid,self.source)):
            raise ValueError("a Boolean value, support identity and origin are required")
        if not any(self.atom in group for group in self.route.atoms()):
            raise ValueError("foreign requirement")


def review(routes, evidence, withdrawn=()):
    """Each route is evaluated separately; no evidence migration or winner selection."""
    routes, evidence = tuple(routes), tuple(evidence)
    if not routes or len(routes) != len(set(routes)):
        raise ValueError("routes must be distinct and explicit")
    if not all(isinstance(e, Witness) for e in evidence):
        raise TypeError("expected Witness")
    index = {e.uid:e for e in evidence}
    removed = set(withdrawn)
    if len(index) != len(evidence) or not removed <= index.keys():
        raise ValueError("duplicate or missing witness ID")
    live = [e for e in evidence if e.uid not in removed]
    choices=[]
    for path in routes:
        req, veto = path.atoms()
        needs = {a:[] for a in {**req,**veto}}
        for e in live:
            if e.route == path:
                needs[e.atom].append(e)
        masks={}
        for key, rows in needs.items():
            masks[key] = UNKNOWN
            for row in rows:
                masks[key] &= TRUE if row.value else FALSE
        con = aggregate([masks[k] for k in req],all_required=True)
        block = aggregate([masks[k] for k in veto],all_required=False)
        choices.append(dict(alternative=path.alternative, route=path.reference(),
            state=judge(con,block), required=NAMES[con], blocker=NAMES[block],
            obligations={k:dict(label=label, state=NAMES[masks[k]],
                    supports=sorted(e.uid for e in needs[k] if e.value),
                    counters=sorted(e.uid for e in needs[k] if not e.value))
                for k,label in {**req,**veto}.items()}))
    return dict(authority="NONE", licensed=False, alternatives=choices, withdrawn=sorted(removed),
                unbound=sorted(e.uid for e in live if e.route not in routes),
                evidence={e.uid:dict(atom=e.atom,value=e.value,source=e.source,route=asdict(e.route))
                          for e in evidence})


def verify_shapes():
    for i,row in SCHEMAS.items():
        raw=row["example"].encode()
        if row["id"]!=int(i) or not row["conditions"] or not row["blockers"]:
            raise ValueError(i)
        spans=[(r["surface"],r["utf8"]) for r in row["roles"]]
        if row["cue_utf8"] is not None:
            spans.append((row["cue"],row["cue_utf8"]))
        elif row["cue"] or int(i) not in (99,100):
            raise ValueError("unlicensed implicit cue")
        for text,(a,b) in spans:
            if not 0<=a<b<=len(raw) or raw[a:b].decode()!=text:
                raise ValueError("stale role or cue bytes")


def condition_example():
    route=Route(37,"03","قول-المعلم","شرط-مباشر")
    base=route.row["example"]
    src={"g0":"المثال مضبوط بالسكون في الفعلين والجزاء مباشر",
         "bind":"السؤال عن تحقق طريق الشرط في مقولة المعلم وحدها",
         "m0":"تعلّق تظفر بتصبر في نفس المقولة",
         "m1":"فرض خارجي أول. سجلّ المتابعة يثبت الصبر في هذه المحاولة",
         "m2":"فرض المثال. سائر مقدمات الطريق داخل المقولة مستوفاة",
         "v0":"القراءة المعطاة شرطية مع جواب مباشر واستبعاد النفي والتشديد"}
    proofs=[Witness(k,route,k,k!="v0",v) for k,v in src.items()]
    second=Witness("corroboration",route,"m1",True,"فرض خارجي ثان. شهادة المشرف في المحاولة نفسها")
    def snapshot(items,withdraw=()):
        a=review([route],items,withdraw)["alternatives"][0]
        return dict(verdict=a["state"],condition=a["obligations"]["m1"])
    return dict(text=base, roles=route.row["roles"], refs=route.reference(),
                question="هل استوفى مسار الشرط هذا مقدماته في الفرض المعطى؟ لا يثبت تحقق الظفر في العالم.",
                supplied=review([route],proofs),
                text_without_observation=snapshot(proofs,["m1"]),
                two_supports=snapshot(proofs+[second]),
                one_left=snapshot(proofs+[second],["m1"]),
                both_removed=snapshot(proofs+[second],["m1",second.uid]),
                restored=snapshot(proofs+[second]))


def run():
    verify_shapes()
    cells=withdrawals=after_veto=after_condition=0
    def require(b):
        if not b:raise RuntimeError("counterexample to a declared gate invariant")
    for k,c in product(range(1,101), MATRIX):
        path=Route(k,c,"main","A")
        alt=replace(path,alternative="B")
        req,veto=path.atoms()
        ev=[Witness(a,path,a,a in req,"synthetic-positive-route") for a in {**req,**veto}]
        first=review([path,alt],ev)
        def states(d):return [a["state"] for a in d["alternatives"]]
        require(states(first)==["supported","awaitEvidence"])
        for e in ev:
            cut=review([path,alt],ev,[e.uid])
            require(states(cut)==["awaitEvidence","awaitEvidence"])
            require(review([path,alt],ev,[])==first)
            withdrawals+=1
            if e.atom in veto:after_veto+=1
            else:after_condition+=1
        ref=ev[0]
        veto_row=ev[-1]
        reversal=replace(veto_row,uid="bar",value=True)
        require(states(review([path,alt],ev+[reversal]))==["conflict","awaitEvidence"])
        require(states(review([path,alt],ev+[reversal],[veto_row.uid]))==["vetoed","awaitEvidence"])
        require(states(review([path,alt],[replace(ref,value=False)]+ev[1:]))==["failedCondition","awaitEvidence"])
        duplicate=replace(ref,uid="also",source="synthetic-independent-corroboration")
        require(states(review([path,alt],ev+[duplicate],[ref.uid]))==["supported","awaitEvidence"])
        require(states(review([path,alt],ev+[duplicate],[ref.uid,duplicate.uid]))==["awaitEvidence","awaitEvidence"])
        for foreign in (alt,replace(path,scope="quote"),replace(path,occurrence="fixture-2")):
            other=replace(duplicate,route=foreign)
            require(states(review([path,alt],ev+[other],[ref.uid]))==["awaitEvidence","awaitEvidence"])
        copies=[replace(e,route=alt,uid="B-"+e.uid) for e in ev]
        require(states(review([path,alt],ev+copies,[ref.uid]))==["awaitEvidence","supported"])
        require(states(review([path,alt],ev+copies+[reversal],[veto_row.uid]))==["vetoed","supported"])
        cells+=1
    require(cells==1500)
    return dict(scope="Synthetic evidence algebra only. A cross-product tests wiring, never the semantic relevance of all 1500 pairs.",
                authority="NONE", input_digests=dict(schemas=VERSION[0],matrix=VERSION[1]),
                governors=len(SCHEMAS),criteria=len(MATRIX),schema_criterion_pairs=cells,
                single_support_withdrawals=withdrawals,restorations=withdrawals,
                required_withdrawals=after_condition,blocker_clearance_withdrawals=after_veto,
                conflicts=cells,vetoes=cells,failed_conditions=cells,
                wrong_scope=cells,wrong_occurrence=cells,wrong_alternative=cells,
                redundant_support_pairs=cells,independent_alternative_pairs=cells,
                example=condition_example())


if __name__=="__main__":
    result=json.loads(json.dumps(run(),ensure_ascii=False))
    target=HERE/"gates.json"
    if target.exists():
        if json.loads(target.read_text(encoding="utf-8"))!=result:
            raise ValueError("gate replay drift")
    else:
        target.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print(json.dumps({k:v for k,v in result.items() if k!="example"},indent=2))
