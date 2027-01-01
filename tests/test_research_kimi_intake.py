import unittest
import io
from zipfile import ZipFile
from tools.research_kimi_intake import classify, validate_binding, check_source, sha_text, unique, sha, verified_payloads, CONSUMED_PAYLOADS, PREFIX, projected_occurrences

class TestResearchReplay(unittest.TestCase):
    def setUp(self):
        self.c={"candidateId":"c","candidateForm":"فعل","rootId":"r","derivativeCode":"masdar",
                "evidenceRevision":"v","evidenceIds":["form","role"],"finalStatus":"attested"}
        self.e={}
        for name,role in [("form",False),("role",True)]:
            self.e[name]={k:self.c[k] for k in ("candidateId","candidateForm","rootId","derivativeCode","evidenceRevision")}
            self.e[name].update(evidenceId=name,attestsDerivativeRole=role,senseBoundToBloomDomain=False,
                roleRuleId="direct_entry_masdar" if role else "form_occurrence_only")
    def test_withdraw_restore(self):
        self.assertEqual(classify(self.c,self.e,{"form","role"}),"attested")
        self.assertEqual(classify(self.c,self.e,{"form"}),"form_attested_role_unconfirmed")
        self.assertEqual(classify(self.c,self.e,set()),"not_found_in_source")
        self.assertEqual(classify(self.c,self.e,{"form","role"}),"attested")
    def test_status_not_authority(self):
        self.c["finalStatus"]="attested"
        self.assertEqual(classify(self.c,self.e,set()),"not_found_in_source")
    def test_cross_owner(self):
        for key in ("candidateId","rootId","derivativeCode","candidateForm","evidenceRevision"):
            with self.subTest(key=key):
                bad=dict(self.e["role"],**{key:"other"})
                with self.assertRaises(ValueError): validate_binding(self.c,bad)
    def test_role_boolean(self):
        with self.assertRaises(ValueError): validate_binding(self.c,dict(self.e["role"],attestsDerivativeRole=1))
    def test_promotion(self):
        with self.assertRaises(ValueError): validate_binding(self.c,dict(self.e["role"],senseBoundToBloomDomain=True))
    def test_nisba(self):
        self.e["role"]["roleRuleId"]="direct_entry_nisba"
        self.assertEqual(classify(self.c,self.e,{"role"}),"attested_nisba_only")
    def test_no_candidate(self):
        self.c["candidateForm"]="—";self.c["evidenceIds"]=[]
        self.assertEqual(classify(self.c,self.e,set()),"ghiyab_la_hukm")
    def test_duplicate(self):
        with self.assertRaises(ValueError): unique([{"id":1},{"id":1}],"id")
    def source_fixture(self, text, candidate="فعل", occurrence=0):
        s={"entryId":1,"definition":text,"definitionSha256":sha_text(text),"root":"r","dictionaryName":"D","dictionaryId":1}
        start,end,ns,ne,matched,kind=list(projected_occurrences(text,candidate))[occurrence]
        e=dict(self.e["role"],candidateForm=candidate,sourceDataset="snapshot",entryId=1,definitionSha256=s["definitionSha256"],
               rawStart=start,rawEnd=end,normalizedStart=ns,normalizedEnd=ne,matchedForm=matched,matchType=kind,
               entryRoot="r",dictionaryName="D",dictionaryId=1,vocalizationCompatible=True)
        return e,{1:s}
    def test_position_hash(self):
        e,s=self.source_fixture("قال فعل ثم ذهب")
        check_source(e,s,{})
        for change in ({"rawStart":-2},{"rawEnd":200},{"rawStart":True},{"matchedForm":"قال"},
                       {"normalizedStart":99},{"normalizedStart":True},{"matchType":"definite_or_clitic_form"},
                       {"definitionSha256":"other"},{"dictionaryId":2},{"vocalizationCompatible":False}):
            with self.subTest(change=change), self.assertRaises(ValueError): check_source(dict(e,**change),s,{})
    def test_unrelated_occurrence_rejected(self):
        e,s=self.source_fixture("قال فعل ثم ذهب")
        # All byte/source metadata is genuine, but the candidate is not the observed token.
        with self.assertRaisesRegex(ValueError,"unrelated"):
            check_source(dict(e,candidateForm="كتب"),s,{})
    def test_substring_not_word_occurrence(self):
        e,s=self.source_fixture("قال فعل ثم مفعول")
        start=s[1]["definition"].index("فعل")
        # Forge a candidate suffix contained inside the actual word.
        with self.assertRaisesRegex(ValueError,"unrelated"):
            check_source(dict(e,candidateForm="عل",matchedForm="عل",rawStart=start+1,normalizedStart=start+1),s,{})
    def test_explicit_spelling_projections(self):
        for text,candidate,kind in [("ذكر والإحسان","إِحْسَان","definite_or_clitic_form"),
                                     ("ذكر فعلاً","فِعْل","accusative_tanwin_alif"),
                                     ("ذكر أتباع","اتباع","exact_indefinite")]:
            e,s=self.source_fixture(text,candidate); self.assertEqual(e["matchType"],kind); check_source(e,s,{})
        self.assertEqual(list(projected_occurrences("ذكر فعلا","فعل")),[])
    def test_role_shadda_recomputed(self):
        e,s=self.source_fixture("ذكر فَعَلَ","فَعَّل")
        with self.assertRaisesRegex(ValueError,"vocalization"): check_source(e,s,{})
        # Same spelling may supply form-only evidence, not the role.
        check_source(dict(e,attestsDerivativeRole=False,vocalizationCompatible=False),s,{})
    def test_web_binding(self):
        excerpt="ذكر فعل في المدخل"
        obs={"targetType":"candidate","targetId":"c","excerpt":excerpt,"excerptSha256":sha_text(excerpt),
             "sourceUrl":"https://example.invalid","roleRuleId":"direct_entry_masdar"}
        e=dict(self.e["role"],sourceDataset="independent_web_observation",excerpt=excerpt,matchedForm="فعل",matchType="direct_entry_excerpt",
               definitionSha256=sha_text(excerpt),entryUrl=obs["sourceUrl"])
        check_source(e,{}, {"role":obs})
        with self.assertRaises(ValueError): check_source(e,{}, {"role":dict(obs,targetId="other")})
        with self.assertRaisesRegex(ValueError,"unrelated"): check_source(dict(e,matchedForm="كتب"),{}, {"role":obs})
        unrelated="ذكر كتب في المدخل"
        with self.assertRaisesRegex(ValueError,"absent"):
            check_source(dict(e,excerpt=unrelated,definitionSha256=sha_text(unrelated)),{}, {"role":dict(obs,excerpt=unrelated,excerptSha256=sha_text(unrelated))})
    def test_manifest_requires_all_consumed_payloads(self):
        buf=io.BytesIO(); raw=b"{}"; paths=sorted(CONSUMED_PAYLOADS)
        files=[{"path":p,"bytes":len(raw),"sha256":sha(raw)} for p in paths]
        with ZipFile(buf,"w") as z:
            for p in paths: z.writestr(PREFIX+p,raw)
        with ZipFile(buf) as z:
            self.assertEqual(set(verified_payloads(z,files)),CONSUMED_PAYLOADS)
            for omitted in paths:
                with self.subTest(omitted=omitted), self.assertRaisesRegex(ValueError,"missing consumed payload"):
                    verified_payloads(z,[f for f in files if f["path"]!=omitted])
            bad=[dict(f,sha256="wrong") if f["path"]=="evidence/lexical_attestations.jsonl" else f for f in files]
            with self.assertRaisesRegex(ValueError,"payload hash"): verified_payloads(z,bad)
if __name__=="__main__": unittest.main()
