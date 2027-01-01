import Nabt.CanonicalLegacy
import Nabt.PatternMinimalCover

namespace Nabt.CertifiedPatternBoundary
open Nabt.PatternDictionary Nabt.CompletionMask Nabt.CanonicalLegacy

/-- A catalogue candidate has a canonical reply and a minimal sub-completion. -/
theorem candidate_reply_has_minimal (catalogue : List Nat) (known forbidden target : Nat)
    (ha : known < limit) (hc : target < limit)
    (ht : target ∈ candidates catalogue known forbidden) :
    ∃ m ∈ minimalAdditions catalogue known forbidden,
      SubsetMask m (gapMask known target) ∧
      answer (known.repr ++ "\t" ++ target.repr) =
        s!"OK\t{known}\t{target}\t{gapMask known target}" := by
  obtain ⟨m, hm, hg⟩ := every_candidate_has_a_minimal_addition ht
  exact ⟨m, hm, hg, canonical_ok known target ha hc ((candidate_iff _ _ _ _).mp ht).2.1⟩

/-- Each returned minimum realizes a reply for some compatible catalogue candidate. -/
theorem returned_minimal_has_canonical_target (catalogue : List Nat) (known forbidden m : Nat)
    (ha : known < limit) (bounded : ∀ target ∈ catalogue, target < limit)
    (hm : m ∈ minimalAdditions catalogue known forbidden) :
    ∃ target ∈ candidates catalogue known forbidden,
      known ||| m = target ∧
      answer (known.repr ++ "\t" ++ target.repr) = s!"OK\t{known}\t{target}\t{m}" := by
  obtain ⟨target, ht, hgap, hsolve⟩ := minimal_addition_has_candidate hm
  have info := (candidate_iff _ _ _ _).mp ht
  have reply := canonical_ok known target ha (bounded target info.1) info.2.1
  rw [← hgap] at reply
  exact ⟨target, ht, hsolve, reply⟩

end Nabt.CertifiedPatternBoundary
