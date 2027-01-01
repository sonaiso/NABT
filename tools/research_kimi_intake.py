"""Internal offline research replay. Not an NTP route or semantic authority.

Reads C107 from the owner-supplied aggregate ZIP. Never extracts or executes
archive contents. Recomputes structural bindings and role-support withdrawal;
the alleged dictionary role cues remain hypotheses pending owner verification.
"""
from __future__ import annotations
from collections import Counter
import argparse
import gzip
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

PREFIX = "NABT_Lexical_Induction_C107/"
SCHEMA = "nabt.research.c107.structural-replay.v1"
MAX_MEMBER = 16 * 1024 * 1024

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def sha_text(s):
    return sha(s.encode("utf-8"))

def require(condition, message):
    if not condition:
        raise ValueError(message)

def unique(rows, key):
    result = {}
    for row in rows:
        k = row[key]
        require(k not in result, f"duplicate {key}: {k}")
        result[k] = row
    return result

def read_member(z, name):
    info = z.getinfo(PREFIX + name)
    require(info.file_size <= MAX_MEMBER, f"oversize {name}")
    return z.read(info)

def read_rows(z, name):
    raw = read_member(z,name)
    if name.endswith(".gz"):
        import io
        with gzip.GzipFile(fileobj=io.BytesIO(raw)) as f:
            raw = f.read(MAX_MEMBER+1)
        require(len(raw)<=MAX_MEMBER, f"oversize inflated {name}")
    return [json.loads(line) for line in raw.splitlines() if line.strip()]

def validate_binding(candidate, evidence):
    for key in ("candidateId", "candidateForm", "rootId", "derivativeCode", "evidenceRevision"):
        require(evidence[key] == candidate[key],
                f"evidence owner mismatch {key}: {evidence['evidenceId']}")
    require(type(evidence['attestsDerivativeRole']) is bool, "role flag not boolean")
    require(evidence["senseBoundToBloomDomain"] is False, "sense promotion")
    if evidence["attestsDerivativeRole"]:
        require(evidence["roleRuleId"] != "form_occurrence_only", "role without cue")

def check_source(item, snapshots, observations):
    if item["sourceDataset"] == "independent_web_observation":
        ob = observations[item["evidenceId"]]
        require(ob["targetType"] == "candidate" and ob["targetId"] == item["candidateId"],
                "observation target mismatch")
        require(ob["excerpt"] == item["excerpt"] and sha_text(ob["excerpt"]) == ob["excerptSha256"] == item["definitionSha256"],
                "observation hash mismatch")
        require(ob["sourceUrl"] == item["entryUrl"] and ob["roleRuleId"] == item["roleRuleId"],
                "observation locator/cue mismatch")
    else:
        entry = snapshots[item["entryId"]]
        definition = entry["definition"]
        require(sha_text(definition) == entry["definitionSha256"] == item["definitionSha256"], "definition hash mismatch")
        start,end = item["rawStart"],item["rawEnd"]
        require(type(start) is int and type(end) is int and 0 <= start < end <= len(definition), "position bounds")
        require(definition[start:end] == item["matchedForm"], "position mismatch")
        require(item["entryRoot"] == entry["root"] and item["dictionaryName"] == entry["dictionaryName"]
                and item["dictionaryId"] == entry["dictionaryId"], "entry identity mismatch")
        if item["attestsDerivativeRole"]:
            require(item["vocalizationCompatible"] is True, "role vocalization mismatch")

def classify(candidate, evidence_by_id, active_ids):
    """Recompute from active evidence scoped to the candidate, not finalStatus.
    The output describes support in the supplied snapshot, NOT linguistic truth.
    """
    own = []
    for eid in candidate["evidenceIds"]:
        e = evidence_by_id[eid]
        validate_binding(candidate,e)
        if eid in active_ids:
            own.append(e)
    roles = [e for e in own if e["attestsDerivativeRole"]]
    if candidate["candidateForm"] == "—":
        require(not own, "evidence on absent candidate")
        return "ghiyab_la_hukm"
    if not own:
        return "not_found_in_source"
    if not roles:
        return "form_attested_role_unconfirmed"
    if all(e["roleRuleId"] == "direct_entry_nisba" for e in roles):
        return "attested_nisba_only"
    return "attested"

def audit(archive):
    archive = Path(archive)
    with archive.open("rb") as f:
        archive_sha = hashlib.file_digest(f,"sha256").hexdigest()
    with ZipFile(archive) as z:
        names=z.namelist()
        require(len(names)==len(set(names)), "duplicate archive member")
        manifest=json.loads(read_member(z,"PACKAGE_MANIFEST.json"))
        require(manifest["adoptionAuthorized"] is False, "manifest attempts adoption")
        files=manifest["payloadFiles"]; unique(files,"path")
        for file in files:
            path=file["path"]
            require(not Path(path).is_absolute() and ".." not in Path(path).parts,"invalid payload path")
            raw=read_member(z,path)
            require(len(raw)==file["bytes"] and sha(raw)==file["sha256"],f"payload hash {path}")
        candidates=unique(read_rows(z,"data/lexical_induction.jsonl"),"candidateId")
        evidence=unique(read_rows(z,"evidence/lexical_attestations.jsonl"),"evidenceId")
        snapshots=unique(read_rows(z,"sources/selected_entries.jsonl.gz"),"entryId")
        roots=unique(read_rows(z,"data/root_resolutions.jsonl"),"rootId")
        root_ev=unique(read_rows(z,"evidence/root_attestations.jsonl"),"evidenceId")
        discoveries=unique(read_rows(z,"data/discovered_forms.jsonl.gz"),"discoveryId")
        observations=unique(json.loads(read_member(z,"sources/independent_observations.hashed.json")),"observationId")
        require(not (set(root_ev)&set(evidence)), "overlapping evidence namespaces")
        revision=manifest["evidenceRevision"]
        for row in [*candidates.values(),*evidence.values(),*root_ev.values(),*discoveries.values()]:
            require(row["evidenceRevision"] == revision, "revision mismatch")
        for e in evidence.values():
            validate_binding(candidates[e["candidateId"]],e)
            check_source(e,snapshots,observations)
        referenced_root=set()
        for root in roots.values():
            require(root["nonexistenceClaimed"] is False,"root absence promoted to negation")
            require(len(set(root["evidenceIds"]))==len(root["evidenceIds"]),"duplicate root evidence")
            for eid in root["evidenceIds"]:
                if eid in root_ev:
                    e=root_ev[eid]; entry=snapshots[e["entryId"]]
                    require(e["rootId"]==root["rootId"] and e["originalRoot"]==root["originalRoot"],"root owner mismatch")
                    require(entry["root"]==e["entryRoot"] and entry["dictionaryId"]==e["dictionaryId"] and
                            entry["dictionaryName"]==e["dictionaryName"],"root entry mismatch")
                    require(sha_text(entry["definition"])==entry["definitionSha256"]==e["definitionSha256"],"root hash")
                    referenced_root.add(eid)
                else:
                    ob=observations[eid]
                    require(ob["targetType"]=="root" and ob["targetId"]==root["rootId"] and
                            sha_text(ob["excerpt"])==ob["excerptSha256"],"root observation binding")
        require(referenced_root==set(root_ev),"orphan root evidence")
        active=set(evidence); referenced=set(); baseline=Counter(); weakened=Counter()
        withdrawn=restored=0
        for c in candidates.values():
            require(c["rootId"] in roots and c["originalRoot"] == roots[c["rootId"]]["originalRoot"],"candidate root owner")
            require(c["adoptionAuthorized"] is False and c["semanticCorrectnessClaimed"] is False
                    and c["notFoundMeansNonexistent"] is False and
                    c["domainSenseStatus"] == "pending_context_evidence","candidate promotion")
            ids=c["evidenceIds"]; roles=c["roleEvidenceIds"]
            require(len(set(ids))==len(ids) and len(set(roles))==len(roles),"duplicate candidate evidence")
            require(not referenced.intersection(ids),"evidence reused across candidates")
            referenced.update(ids)
            require(set(roles)=={i for i in ids if evidence[i]["attestsDerivativeRole"]},"role references incomplete or foreign")
            status=classify(c,evidence,active); baseline[status]+=1
            require(status==c["finalStatus"],f"status disagreement {c['candidateId']}")
            if roles:
                weaker=classify(c,evidence,active-set(roles))
                require(weaker not in ("attested","attested_nisba_only"),"role resurrected")
                weakened[weaker]+=1; withdrawn+=1
                require(classify(c,evidence,active)==status,"restore failed"); restored+=1
        require(referenced==active,"orphan lexical evidence")
        for d in discoveries.values():
            require(d["rootId"] in roots and d["domainSenseClaimed"] is False and d["derivativeRoleClaimed"] is False,
                    "discovery scope promotion")
        require(dict(baseline)==manifest["finalStatusCounts"],"status totals")
        actual={"rootCount":len(roots),"candidateCount":len(candidates),"evidenceCount":len(evidence),
                "rootEvidenceCount":len(root_ev),"selectedEntryCount":len(snapshots),"discoveryCount":len(discoveries)}
        for key,count in actual.items(): require(manifest[key]==count,f"count mismatch: {key}")
        return {"schema":SCHEMA,"archive_sha256":archive_sha,"revision":revision,"payload_hashes_verified":len(files),
                **actual,"snapshot_status_counts":dict(sorted(baseline.items())),
                "role_withdrawals":withdrawn,"role_restorations":restored,"withdrawn_status_counts":dict(sorted(weakened.items())),
                "proof_or_semantic_authority":False,"external_sources_reacquired":False,"adoption_authorized":False,
                "scope":"structural candidate binding and supplied snapshot replay only"}

if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("archive")
    print(json.dumps(audit(p.parse_args().archive),ensure_ascii=False,indent=2))
