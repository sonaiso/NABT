import Nabt.SignedSupportCertificate
import LinguisticTruthProtocol

namespace SignedSupportProtocol
open Lean ProbeJson Nabt.SemanticInference Nabt.LinguisticTruth Nabt.ComputedFDE Nabt.SignedSupport Nabt.SignedSupportCertificate

/-- Only checked values are exported. Rejected proposals have no verified payload. -/
def verifiedValues (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate) : Json :=
  if check f ds rs ps known budget c then
    Json.mkObj [("ready", toJson (c.rows.map Row.ready)),
      ("add_only_available", toJson (c.rows.map (fun r => r.addOnlySupport.isSome)))]
  else Json.null

theorem rejected_verified_values_are_null (f : Frame) (ds : List Designation) (rs : List Relation)
    (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate)
    (rejected : check f ds rs ps known budget c = false) :
    verifiedValues f ds rs ps known budget c = Json.null := by
  simp [verifiedValues, rejected]

theorem accepted_verified_values_match_checked_rows (f : Frame) (ds : List Designation)
    (rs : List Relation) (ps : List Candidate) (known : List Signed) (budget : Nat) (c : Certificate)
    (accepted : check f ds rs ps known budget c = true) :
    verifiedValues f ds rs ps known budget c =
      Json.mkObj [("ready", toJson (c.rows.map Row.ready)),
        ("add_only_available", toJson (c.rows.map (fun r => r.addOnlySupport.isSome)))] := by
  simp [verifiedValues, accepted]

def parseRow (j : Json) : ProbeM Row := do
  LinguisticTruthMain.exactKeys j ["candidate","required_atoms","required_support","missing_support","blocked_support","add_only_support","ready"]
  let a ← field j "add_only_support"
  return ⟨← LinguisticTruthMain.parseCandidate (← field j "candidate"),
    ← LinguisticTruthMain.boundedItems 4096 LinguisticTruthMain.parseAtom (← field j "required_atoms"),
    ← LinguisticTruthMain.boundedItems 4096 nat (← field j "required_support"), ← LinguisticTruthMain.boundedItems 4096 nat (← field j "missing_support"),
    ← LinguisticTruthMain.boundedItems 4096 nat (← field j "blocked_support"),
    ← if a == Json.null then pure none else some <$> LinguisticTruthMain.boundedItems 4096 nat a,
    ← boolean (← field j "ready")⟩

def parseCertificate (j : Json) : ProbeM Certificate := do
  LinguisticTruthMain.exactKeys j ["table","known_support","rows"]
  return ⟨← LinguisticTruthMain.boundedItems 4096 LinguisticTruthMain.parseAtom (← field j "table"),
    ← LinguisticTruthMain.boundedItems 4096 nat (← field j "known_support"), ← LinguisticTruthMain.boundedItems 256 parseRow (← field j "rows")⟩

/-- Reuse the installed owner's parsers directly; no copied JSON/atom parser. -/
def dispatch (j : Json) : ProbeM Json := do
  LinguisticTruthMain.exactKeys j ["schema","request","certificate"]
  let q ← field j "request"
  LinguisticTruthMain.exactKeys q ["frame","designations","relations","known","proposed","budget"]
  let f ← LinguisticTruthMain.parseFrame (← field q "frame")
  let ds ← LinguisticTruthMain.boundedItems 128 LinguisticTruthMain.parseDesignation (← field q "designations")
  let rs ← LinguisticTruthMain.boundedItems 128 LinguisticTruthMain.parseRelation (← field q "relations")
  let known ← LinguisticTruthMain.boundedItems 1024 LinguisticTruthMain.parseAtom (← field q "known")
  let ps ← LinguisticTruthMain.boundedItems 256 LinguisticTruthMain.parseCandidate (← field q "proposed")
  let budget ← nat (← field q "budget")
  if budget > 4096 then return ← limited "budget exceeds4096"
  let cert ← parseCertificate (← field j "certificate")
  return Json.mkObj [
    ("schema",toJson "nabt.signed-support.checked-output.v2"),
    ("status",toJson "CHECKED_CONDITIONAL_CERTIFICATE"),
    ("accepted",toJson (check f ds rs ps known budget cert)),
    ("candidate_count",toJson ps.length),
    ("row_count",toJson cert.rows.length),
    ("verified",verifiedValues f ds rs ps known budget cert),
    ("scope",toJson "FINITE_TYPED_REQUEST_CERTIFICATE_NOT_GENERAL_PYTHON_REFINEMENT"),
    ("ledger_freshness_verified",toJson false),
    ("raw_source_binding_verified",toJson false),
    ("world_truth",toJson false), ("ntp_admission",toJson false)]

end SignedSupportProtocol
