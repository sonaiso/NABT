import DocumentProof
import Lean.Data.Json

/-! Offline integration check. Raw developer output is never a gateway answer.
The reader checks the supplied graph, not how language facts were extracted.
Text, original spans, required paths and compound membership are compared
independently. A status field is an expected result only. -/

open Lean DocumentConcept
namespace DocumentConcept.Replay

structure Node where
  id : String
  rule : String
  requires : List String
  positive : List String
  negative : List String
  status : String
  deriving FromJson

structure Phrase where
  key : String
  status : String
  attachment_status : String
  semantic_status : String
  readiness_status : String
  utf8_span : List Nat
  span : List Nat
  surface : String
  operator : String
  cells : List Nat
  deriving FromJson

structure Clause where
  key : String
  status : String
  proposition_status : String
  application_status : String
  concept_id : Option String
  utf8_span : List Nat
  span : List Nat
  text : String
  phrases : List Phrase
  deriving FromJson

structure Between where
  key : String
  left : String
  right : String
  status : String
  relation : String
  causal_entailment : Bool
  projects_external_facts : Bool
  span : List Nat
  surface : String
  utf8_span : List Nat
  deriving FromJson

structure Document where
  alphabet : String
  source_sha256 : String
  references : Option (List Json) := none
  profiles : Json
  world_truth_established : Bool
  links : List Between
  text : String
  withdraw : List String
  graph : List Node
  compound : Json
  clauses : List Clause
  deriving FromJson

structure Result where
  row : Node
  state : State

def tag : State → String
  | .licensed => "LICENSED"
  | .deferred => "DEFER"
  | .rejected => "REJECT"
  | .conflict => "CONFLICT"

def find (rs : List Result) (id : String) : Except String Result := do
  let some row := rs.find? (·.row.id == id) | throw s!"absent predecessor {id}"
  return row

def unique (xs : List String) : Bool :=
  xs.all (!·.isEmpty) && xs.eraseDups.length == xs.length

def edge (rs : List Result) (id : String) (needs : List String)
    (exactSet := false) : Except String Unit := do
  let row ← find rs id
  if !(needs.all row.row.requires.contains) ||
      (exactSet && row.row.requires.length != needs.length) then
    throw s!"missing or unexpected edge {id}"

def segment (text surface : String) (span : List Nat) (low high : Nat) :
    Except String (Nat × Nat) := do
  let [a,b] := span | throw "bad span"
  if a < low || b > high || a ≥ b ||
      String.ofList ((text.toList.drop a).take (b-a)) != surface then
    throw "bad source slice"
  return (a,b)

def byteSpan (text : String) (a b : Nat) : List Nat :=
  [(String.ofList (text.toList.take a)).utf8ByteSize,
   (String.ofList (text.toList.take b)).utf8ByteSize]

def checkProfile (row : Json) : Except String (List Nabt.Atom) := do
  let alphabet ← row.getObjValAs? String "alphabet"
  let number ← row.getObjValAs? String "number"
  let codes ← row.getObjValAs? (List Nat) "cells"
  if alphabet != "nabt.a116.v1" || codes.isEmpty then throw "invalid profile alphabet"
  let sequence : List Nabt.Atom ← codes.mapM fun n =>
    if h : n < 116 then pure ⟨n,h⟩ else throw "invalid profile digit"
  if toString (Nabt.Sequence.encode sequence) != number then throw "profile number mismatch"
  return sequence

def checkResult (rows : List Result) (key sv : String) : Except String Unit := do
  if tag (← find rows key).state != sv then throw s!"display status mismatch {key}"

/-- Independent finite replay of a citation's projected cells and derivation
edges. The fact that this citation matches an Arabic span is a separate premise. -/
def checkForm (rows : List Result) (key : String) (form : Json) : Except String Nat := do
  if (← form.getObjValAs? String "law") != "nabt.document116.reference-forms.v1" then
    throw "wrong reference form law"
  let cells ← checkProfile form
  let stages ← form.getObjValAs? (List Json) "stages"
  if stages.length != 2*cells.length - 1 then throw "bad reference tree size"
  let mut seen := []
  for s in stages do
    let [a,b] ← s.getObjValAs? (List Nat) "cell_span" | throw "invalid reference span"
    if a ≥ b || b > cells.length then throw "invalid reference span"
    let width := b - a
    let unit := if width ≤ 4 then s!"{width}c" else "blocks"
    let id := s!"{key}.{a}-{b}"
    if (← s.getObjValAs? String "node") != id || seen.contains id ||
        (← s.getObjValAs? String "unit") != unit then throw "bad reference stage"
    let number := Nabt.Sequence.encode ((cells.drop a).take width)
    if (← s.getObjValAs? String "number") != toString number then throw "bad reference number"
    let row := (← find rows id).row
    if width == 1 then
      if row.rule != "A116_ATOM" || !row.requires.isEmpty then throw "bad reference atom"
    else
      -- A local prefix extends by one. Longer shapes append a block at a 4c boundary.
      let mid := if width ≤ 4 then b-1 else (b-1)/4*4
      let children := [s!"{key}.{a}-{mid}", s!"{key}.{mid}-{b}"]
      if a%4 != 0 || (width > 4 && a != 0) || row.rule != "A116_JOIN" ||
          row.requires != children || !children.all seen.contains then throw "bad reference join"
    seen := id :: seen
  let lift := key ++ ".form"
  let root := s!"{key}.0-{cells.length}"
  let row := (← find rows lift).row
  if (← form.getObjValAs? String "node") != lift || !seen.contains root ||
      row.rule != "LIFT_REFERENCE_FORM" || row.requires != [root] then throw "bad reference lift"
  return stages.length

def checkReferences (d : Document) (rows : List Result) : Except String Nat := do
  let mut n := 0
  let mut ids := []
  let mut count := 0
  for ref in d.references.getD [] do
    let key ← ref.getObjValAs? String "node"
    if ids.contains key || (← ref.getObjValAs? String "id") != key then
      throw "bad reference identity"
    ids := key :: ids
    let [a,b] ← ref.getObjValAs? (List Nat) "span" | throw "bad reference slice"
    if a > b || b > d.text.length ||
        (← ref.getObjValAs? String "surface") != String.ofList ((d.text.toList.drop a).take (b-a)) ||
        (← ref.getObjValAs? (List Nat) "utf8_span") != byteSpan d.text a b then
      throw "bad reference slice"
    let state ← ref.getObjValAs? String "status"
    checkResult rows key state
    let selected ← ref.getObjVal? "selected"
    if (selected != .null) != (state == "LICENSED") then throw "bad reference selection"
    let readings ← ref.getObjValAs? (List Json) "readings"
    if state == "LICENSED" then
      let [slot, bound] := (← find rows key).row.requires | throw "bad reference binding"
      if readings.length != 1 || slot != key ++ ".slot" ||
          (← ref.getObjValAs? String "evidence_selection") != "RESOLVED" then
        throw "bad reference binding"
      edge rows slot [key ++ ".r0.form", (← ref.getObjValAs? String "host")]
      let cs ← ref.getObjValAs? (List Json) "candidates"
      let mut live := []
      for candidate in cs, i in [0:cs.length] do
        if let .ok name := candidate.getObjValAs? String "node" then
          if name != s!"{key}.t{i}" then throw "bad reference candidate"
          let proof := (← find rows (name ++ ".evidence")).row
          if active d.withdraw proof.positive then live := candidate :: live
      let [c] := live | throw "nonunique reference"
      if (← c.getObjValAs? String "node") != bound then throw "bad reference candidate"
      edge rows bound ([slot, bound ++ ".agreement", bound ++ ".evidence"] ++
        (← c.getObjValAs? (List String) "requires")) true
      if (← c.getObjValAs? String "agreement") != "confirmed" ||
          (← c.getObjValAs? String "status") != state then throw "bad reference agreement"
      let hidden := ["status","requires","scope","agreement","features","node"]
      let view := (← c.getObj?).toList.filter (fun p => !hidden.contains p.1)
      if selected != Json.mkObj view then throw "bad reference projection"
    for reading in readings, i in [0:readings.length] do
      n := n + (← checkForm rows s!"{key}.r{i}" (← reading.getObjVal? "derivation"))
      count := count + 1
  if (rows.filter (·.row.rule == "LIFT_REFERENCE_FORM")).length != count then
    throw "missing reference form"
  return n

def checkPhrase (text : String) (p : Phrase) (low high : Nat) : Except String Nat := do
  let (startPos,endPos) ← segment text p.surface p.span low high
  if byteSpan text startPos endPos != p.utf8_span then throw "bad phrase byte span"
  if p.operator.isEmpty || p.cells.isEmpty then throw "empty operator"
  let digits : List Nabt.Atom ← p.cells.mapM fun n =>
    if h : n < 116 then pure ⟨n,h⟩ else throw "bad A116 cell"
  let rebuilt := digits.map (fun a => (Nabt.Cell.decode a).encode)
  if rebuilt != digits then throw "bad cell transport"
  return endPos

def checkStructure (d : Document) (rows : List Result) : Except String Unit := do
  let members := (List.range d.clauses.length).map (fun i => s!"c{i}.concept")
  let links := (List.range (d.clauses.length - 1)).map (fun i => s!"link{i+1}")
  if (← d.compound.getObjValAs? (List String) "members") != members then
    throw "compound members differ from the ordered clause list"
  edge rows "compound" (members ++ links) true
  if d.links.length != links.length then throw "missing links"
  let mut expression := []
  let mut next := 0
  for c in d.clauses, i in [0:d.clauses.length] do
    let (a,b) ← segment d.text c.text c.span next d.text.length
    if c.key != s!"c{i}" || byteSpan d.text a b != c.utf8_span then throw "invalid clause identity"
    if i > 0 then
      let some link := d.links[i-1]? | throw "missing link"
      if link.causal_entailment || link.projects_external_facts then throw "external link overclaim"
      if link.key != s!"link{i}" || link.left != s!"c{i-1}.concept" || link.right != s!"c{i}.concept" then
        throw "link endpoints"
      if link.span != [next, a] || link.surface != String.ofList ((d.text.toList.drop next).take (a-next))
          || link.utf8_span != byteSpan d.text next a then throw "bad link slice"
      checkResult rows link.key link.status
      expression := expression ++ [Json.mkObj [("link",toJson link.key), ("operator",toJson link.relation)]]
    expression := expression ++ [Json.mkObj [("member",toJson (c.key ++ ".concept")), ("id",toJson c.concept_id)]]
    next := b
    checkResult rows (c.key ++ ".concept") c.status
    if c.concept_id.isSome != (c.status == "LICENSED") then throw "bad clause selection"
    checkResult rows (c.key ++ ".proposition") c.proposition_status
    let mut ppStart := a
    for p in c.phrases, j in [0:c.phrases.length] do
      ppStart ← checkPhrase d.text p ppStart b
      if p.key != s!"c{i}.p{j}" then throw "bad phrase key"
      let k := p.key
      checkResult rows (k ++ ".phrase") p.status
      checkResult rows (k ++ ".attachment") p.attachment_status
      checkResult rows (k ++ ".semantic") p.semantic_status
      checkResult rows (k ++ ".ready") p.readiness_status
      edge rows (k ++ ".attachment") [c.key ++ ".frame", k ++ ".phrase"]
      edge rows (k ++ ".semantic") [k ++ ".attachment"]
      edge rows (k ++ ".ready") [k ++ ".semantic"]
    let phrases := (List.range c.phrases.length).map (fun j => s!"c{i}.p{j}")
    if !phrases.isEmpty then
      checkResult rows (c.key ++ ".application") c.application_status
      edge rows (c.key ++ ".application") ((c.key ++ ".concept") :: phrases.map (· ++ ".ready"))
    edge rows s!"c{i}.proposition" (s!"c{i}.frame" :: phrases.map (· ++ ".attachment"))
    edge rows s!"c{i}.concept" (s!"c{i}.proposition" :: phrases.map (· ++ ".semantic"))
    if i > 0 then edge rows s!"link{i}" [s!"c{i-1}.concept",s!"c{i}.concept"]
  if expression != (← d.compound.getObjValAs? (List Json) "expression") then throw "bad ordered expression"
  let outcome := (← find rows "compound").state
  if (← d.compound.getObjValAs? String "status") != tag outcome then
    throw "compound decision mismatch"
  let identity ← fromJson? (α := Option String) (← d.compound.getObjVal? "id")
  if identity.isSome != (select outcome "test").isSome ||
      identity == some "" then throw "bad selection"
  if (← d.compound.getObjVal? "external_cause") != .null ||
      (← d.compound.getObjVal? "external_occurrence") != .null ||
      (← d.compound.getObjValAs? Bool "adopted") then throw "external overclaim"

structure Count where
  cases : Nat := 0
  clauses : Nat := 0
  phrases : Nat := 0
  profiles : Nat := 0
  referenceStages : Nat := 0
  decisions : Nat := 0
  nativeSteps : Nat := 0
  licensed : Nat := 0
  deferred : Nat := 0
  rejected : Nat := 0
  conflict : Nat := 0
  staleRejected : Nat := 0
  deriving ToJson

def check (d : Document) (total : Count) : Except String Count := do
  if d.text.isEmpty || d.clauses.isEmpty || d.graph.isEmpty then throw "empty document"
  if d.alphabet != "nabt.a116.v1" then throw "wrong alphabet"
  if d.world_truth_established then throw "external truth overclaim"
  let profiles := (← d.profiles.getObj?).toList
  for (_, profile) in profiles do discard (checkProfile profile)
  if !unique d.withdraw then throw "bad withdrawal list"
  let known := d.graph.flatMap (fun row => row.positive ++ row.negative)
  if !d.withdraw.all known.contains then throw "unbound withdrawal"
  let mut rows : List Result := []
  let mut positive : List Kept := []
  for r in d.graph do
    if r.id.isEmpty || r.rule.isEmpty || rows.any (·.row.id == r.id) then
      throw "duplicate or empty node identity"
    if !unique r.requires || !unique r.positive || !unique r.negative then
      throw "malformed premise or witness list"
    let prereqs ← r.requires.mapM (find rows)
    let decision := resolve d.withdraw r.positive r.negative (prereqs.map (·.state))
    if tag decision != r.status then throw s!"decision mismatch {r.id}"
    rows := ⟨r,decision⟩ :: rows
    if decision == .licensed then
      let some support := r.positive.find? (!d.withdraw.contains ·) |
        throw "empty licensed support"
      -- The supplied digest is checked by the Python harness before replay.
      positive := ⟨r.id, r.requires, ⟨support, d.source_sha256, d.text⟩, r.rule⟩ :: positive
  let final :: _ := rows | throw "missing compound"
  if final.row.id != "compound" then throw "compound must be last"
  checkStructure d rows
  let stages ← checkReferences d rows
  let retained := positive.reverse
  let accepted := acceptsCompound d.text retained
  if accepted != (final.state == .licensed) then throw "native signed replay mismatch"
  if accepted then
    let some last := retained.getLast? | throw "no native final rule"
    if Nabt.SemanticInference.accepts
      (Nabt.SemanticInference.withdraw (program retained) last.source)
      (atom d.text "compound") (steps retained) then throw "stale certificate accepted"
  return {
    cases := total.cases + 1
    profiles := total.profiles + profiles.length
    clauses := total.clauses + d.clauses.length
    phrases := total.phrases + (d.clauses.map (·.phrases.length)).sum
    referenceStages := total.referenceStages + stages
    decisions := total.decisions + d.graph.length
    nativeSteps := total.nativeSteps + retained.length
    licensed := total.licensed + (if accepted then 1 else 0)
    deferred := total.deferred + (if final.state == .deferred then 1 else 0)
    rejected := total.rejected + (if final.state == .rejected then 1 else 0)
    conflict := total.conflict + (if final.state == .conflict then 1 else 0)
    staleRejected := total.staleRejected + (if accepted then 1 else 0)
  }

def replayAll (ds : List Document) : Except String Count := do
  if ds.isEmpty then throw "no documents"
  let mut result : Count := {}
  for d in ds, i in [0:ds.length] do
    match check d result with
    | .error e => throw s!"document {i}: {e}"
    | .ok count => result := count
  return result

structure Mutation where
  reason : String
  document : Document
  deriving FromJson

def rejectEach (attacks : List Mutation) : Except String Json := do
  if attacks.isEmpty then throw "no counterexamples"
  for attack in attacks do
    match check attack.document {} with
    | .error e =>
      if !e.startsWith attack.reason then
        throw s!"expected {attack.reason}, received {e}"
    | .ok _ => throw s!"undetected tampering {attack.reason}"
  return Json.mkObj [("rejected", toJson attacks.length)]

/-- Check the complete authored reference inventory separately from document use. -/
def checkInventory (data : List Json) : Except String Nat := do
  let mut n := 0
  for r in data, i in [0:data.length] do
    let graph ← r.getObjValAs? (List Node) "graph"
    let mut rows := []
    for node in graph do
      let deps ← node.requires.mapM (find rows)
      let state := resolve [] node.positive node.negative (deps.map (·.state))
      if state != .licensed || tag state != node.status then throw "bad inventory stage"
      rows := ⟨node,state⟩ :: rows
    n := n + (← checkForm rows s!"r{i}" (← r.getObjVal? "trace"))
  return n

end DocumentConcept.Replay

def main (args : List String) : IO Unit := do
  let (mode, file) ← match args with
    | [file] => pure ("documents", file)
    | ["--mutations", file] => pure ("mutations", file)
    | ["--inventory", file] => pure ("inventory", file)
    | _ => throw (IO.userError "expected one JSON replay list")
  let raw ← IO.FS.readFile file
  let result :=
    if mode == "inventory" then
      (Json.parse raw >>= fromJson? >>= DocumentConcept.Replay.checkInventory).map toJson
    else if mode == "mutations" then
      Json.parse raw >>= fromJson? >>= DocumentConcept.Replay.rejectEach
    else (Json.parse raw >>= fromJson? >>= DocumentConcept.Replay.replayAll).map toJson
  match result with
  | .ok reply => IO.println reply.compress
  | .error msg => throw (IO.userError msg)
