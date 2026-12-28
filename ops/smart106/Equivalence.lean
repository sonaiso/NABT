import Journal
namespace Nabt.Smart106

-- Independent list semantics of the typed Python checker. An item is
-- (key,parent,ordinal,canonical payload). Dates, names and counts have already
-- been decoded at this boundary. The payload stays opaque but equality is exact.
def scan (p : Policy) (past : History) : History → Bool
  | [] => true
  | r :: rest =>
    if !(p.check r.hdr) then false
    else if decide (r.hdr.key ∈ known p past) then false
    else if !(decide (r.hdr.parent ∈ known p past)) then false
    else if !(past.all (fun x => decide (x.hdr.day ≤ r.hdr.day))) then false
    else scan p (past ++ [r]) rest

theorem scan_exact (p : Policy) (h xs : History) :
    scan p h xs = true ↔ Admissible p h xs := by
  induction xs generalizing h with
  | nil => simp [scan, Admissible]
  | cons x xs ih =>
    simp only [scan, Admissible, Allowed]
    split <;> rename_i a
    · simp at a; simp [a]
    split <;> rename_i b
    · simp at b; simp [b]
    split <;> rename_i c
    · simp at c; simp [c]
    split <;> rename_i d
    · simp at d; simp; grind
    simp at a b c d
    simp [a,b,c,ih]; exact fun _ => d

theorem admissible_split (p : Policy) (h xs ys : History) :
    Admissible p h (xs ++ ys) ↔ Admissible p h xs ∧ Admissible p (h ++ xs) ys := by
  induction xs generalizing h with
  | nil => simp [Admissible]
  | cons a xs ih => simp [Admissible, ih, and_assoc]

-- Prefix and old items are read from storage, batch and version from
-- the current operation. Check the concatenation in a single forward pass.
def typedPython (r : Request) : Bool :=
  decide (r.expected = r.previous.length) &&
  decide (r.proposed.map Wire.entry = (r.previous ++ r.incoming).map Wire.entry) &&
  scan config [] ((r.previous ++ r.incoming).map Wire.entry)

theorem typed_python_iff (r : Request) :
    typedPython r = true ↔ checkRequest r = true := by
  rw [executable_iff]
  simp only [typedPython, Bool.and_eq_true, decide_eq_true_eq, scan_exact]
  have hm : r.proposed.map Wire.entry = (r.previous ++ r.incoming).map Wire.entry ↔
       r.proposed = r.previous ++ r.incoming :=
    ⟨wire_list_injective _ _, fun eq => congrArg _ eq⟩
  rw [hm, List.map_append, admissible_split, List.nil_append]
  exact ⟨fun ⟨⟨v,eq⟩,a,b⟩ => ⟨a,v,b,eq⟩, fun ⟨a,v,b,eq⟩ => ⟨⟨v,eq⟩,a,b⟩⟩

theorem typed_python_equivalent (r : Request) :
    typedPython r = checkRequest r := by
  exact Bool.eq_iff_iff.mpr (typed_python_iff r)

theorem cas_python_iff (r : Request) (single : r.incoming = [e]) :
    typedPython r = true ↔
      Admissible config [] (r.previous.map Wire.entry) ∧
      cas config r.expected (r.previous.map Wire.entry) e.entry =
        some (r.proposed.map Wire.entry) := by
  rw [typed_python_equivalent,checkRequest,single,List.map_singleton,certify_iff,cas_some_iff]
  simp [Admissible]

end Nabt.Smart106
