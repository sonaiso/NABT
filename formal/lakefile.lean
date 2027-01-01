import Lake
open Lake DSL

package nabt where
  version := v!"0.20.0"

@[default_target]
lean_lib Nabt

lean_exe updateMemoryProbe where
  root := `UpdateMemoryProbe

@[default_target]
lean_exe exportClassicalWeak where
  root := `ExportClassicalWeak

@[default_target]
lean_exe exportClassicalHamza where
  root := `ExportClassicalHamza

@[default_target]
lean_exe exportClassicalGemination where
  root := `ExportClassicalGemination

@[default_target]
lean_exe exportClassicalBoundaryAffixes where
  root := `ExportClassicalBoundaryAffixes

@[default_target]
lean_exe exportImperativeParadigm where
  root := `ExportImperativeParadigm

@[default_target]
lean_exe exportPhonologicalModes where
  root := `ExportPhonologicalModes

@[default_target]
lean_exe exportClassicalReferenceReadings where
  root := `ExportClassicalReferenceReadings

@[default_target]
lean_exe exportProductiveForms where
  root := `ExportProductiveForms

@[default_target]
lean_exe exportTable where
  root := `ExportTable

@[default_target]
lean_exe exportDerivation where
  root := `ExportDerivation

@[default_target]
lean_exe exportNominalEvidence where
  root := `ExportNominalEvidence

@[default_target]
lean_exe exportInflectionEvidence where
  root := `ExportInflectionEvidence

@[default_target]
lean_exe exportDiscourseEvidence where
  root := `ExportDiscourseEvidence

@[default_target]
lean_exe exportPersonEvidence where
  root := `ExportPersonEvidence

@[default_target]
lean_exe exportConstructionEvidence where
  root := `ExportConstructionEvidence

@[default_target]
lean_exe unitDiscoveryProbe where
  root := `UnitDiscoveryProbe

lean_lib ProofCatalogExport

lean_lib ProbeJson

@[default_target]
lean_exe progressiveUnitProbe where
  root := `ProgressiveUnitProbe

@[default_target]
lean_exe recursiveBridgeProbe where
  root := `RecursiveBridgeProbe

lean_exe exportRationalInquiry where
  root := `ExportRationalInquiry

lean_exe exportClassicalLanguageEvidence where
  root := `ExportClassicalLanguageEvidence

@[default_target]
lean_exe arabicInnaFragmentProbe where
  root := `ArabicInnaFragmentProbe

@[default_target]
lean_exe verifiedReading where
  root := `VerifiedReadingMain

@[default_target]
lean_exe classicalSemanticProbe where
  root := `ClassicalSemanticMain

@[default_target]
lean_exe qatrReading where
  root := `QatrReadingMain

@[default_target]
lean_lib RootSenseProfile

lean_exe lexicalDenotation where
  root := `LexicalDenotationMain

@[default_target]
lean_exe lexicalCompletion where
  root := `LexicalCompletionMain

@[default_target]
lean_exe lexicalGraph where
  root := `LexicalGraphMain

lean_exe exportRuleRouting where
  root := `ExportRuleRouting

lean_exe exportQualifiedInference where
  root := `ExportQualifiedInference

lean_exe linguisticTruth where
  root := `LinguisticTruthMain

lean_exe licensedInference where
  root := `LicensedInferenceMain

@[default_target]
lean_exe epistemicMeasurement where
  root := `EpistemicMeasurementMain

lean_exe alignedAcquisition where
  root := `AlignedAcquisitionMain

lean_exe alignedAcquisitionV2 where
  root := `AlignedAcquisitionV2Main

lean_exe connectedAcquisitionV3 where
  root := `ConnectedAcquisitionV3Main

lean_exe acquiredSyntaxV3 where
  root := `AcquiredSyntaxV3Main

lean_exe productiveClauseV1 where
  root := `ProductiveClauseV1Main

lean_exe evidenceLifecycleV1 where
  root := `EvidenceLifecycleV1Main

lean_exe meaningPreservationV1 where
  root := `MeaningPreservationV1Main

lean_exe groundedPassage where
  root := `GroundedPassageMain

lean_exe temporalContextProbe where
  root := `TemporalContextProbe

lean_exe exportCognitiveDispatch where
  root := `ExportCognitiveDispatch

lean_lib ScopedArithmetic
lean_lib ScopedQuantifier

lean_exe scopedCompositionProbe where
  root := `ScopedCompositionProbe

lean_lib SignedSupportProtocol

lean_lib LinguisticTruthProtocol

-- Exact known-target arithmetic; no witness/meaning admission.
lean_exe d30Completion where
  root := `D30CompletionMain
