import Lean
import Nabt.AcousticAlignment

open Lean Nabt.ProsodicUnits Nabt.AcousticAlignment

def segmentJson : Segment → Json
  | .consonant n => Json.arr #[toJson "C",toJson n]
  | .vowel q k => Json.arr #[toJson "V",toJson q,toJson (if k = .short then 1 else 2 : Nat)]

def groupJson (g : Group) : Json := Json.mkObj [
  ("label",toJson g.label),("start",toJson g.startTick),("stop",toJson g.stopTick),
  ("material",toJson (g.material.map segmentJson))]

def witnessJson (w : Witness) : Json := Json.mkObj [
  ("source_id",toJson w.sourceId),("revision",toJson w.revision),
  ("audio_sha256",toJson w.audioSha256),("annotation_sha256",toJson w.annotationSha256),
  ("time_scale",toJson w.timeScale),("sample_rate",toJson w.sampleRate),("frames",toJson w.frames),
  ("source_end",toJson w.sourceEnd),("occurrence_start",toJson w.occurrenceStart),
  ("occurrence_stop",toJson w.occurrenceStop),("cells",toJson (w.cells.map Fin.val)),
  ("groups",toJson (w.groups.map groupJson))]

def receiptJson : Option Receipt → Json
  | none => Json.null
  | some r => Json.mkObj [
    ("witness",witnessJson r.witness),("parts",toJson (r.parts.map (List.map Fin.val))),
    ("material",toJson (r.material.map (List.map segmentJson))),
    ("boundaries",toJson r.boundaries)]

def main : IO Unit := IO.println <| (Json.mkObj [
  ("present",receiptJson (certify [sample] sample)),
  ("withdrawn",receiptJson (certify [] sample)),
  ("altered_time_rejected",toJson (certify [sample] changedTime == none)),
  ("altered_quantity_rejected",toJson (certify [sample] changedMaterial == none))]).compress
