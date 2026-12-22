"""Book witnesses, attestations, source perturbation and numerical minimal pairs."""

from itertools import product
from adjudicate import *
from evaluate import get


def book():
    anchors = [
        ("nun", "لم تفعلوا", "lam", True, "removed", ["jazm"]),
        ("nun", "لن تفعلوا", "lan", True, "removed", ["nasb"]),
        ("free", "يقوم زيد", "free", False, "unknown", ["raf"]),
        ("lan", "لن نبرح", "lan", False, "unknown", ["nasb"]),
        ("an", "أن يغفر لي", "an", False, "unknown", ["nasb"]),
        ("an", "أن لا تكون فتنة", "conjecture", False, "unknown", ["nasb", "raf"]),
        ("lam", "لم يلد", "lam", False, "unknown", ["jazm"]),
    ]
    raw = SRC.read_bytes()
    records = []
    for rid, text, g, f, n, expected in anchors:
        a, b = EVIDENCE[rid]["utf8"]
        j = raw.index(text.encode(), a, b)
        sub = raw[j : j + len(text.encode())].decode()
        assert sub == text
        # Disambiguate the textual governors; verb class is a declared premise.
        detected = {"لم": "lam", "لن": "lan", "يقوم": "free", "أن": "an"}[
            sub.split()[0]
        ]
        if detected == "an" and "حسبوا" in raw[a:j].decode():
            detected = "conjecture"
        assert detected == g and moods(detected, f, n) == expected
        records.append(
            dict(
                ref=rid,
                utf8=[j, j + len(text.encode())],
                governor=g,
                five=f,
                mark=n,
                candidates=expected,
                withdrawn=moods("unknown", f, n),
            )
        )
    return records


def controls():
    assert len(laws([])) == 16 and laws(OBS) == [(0, 1, 1, 0)]
    assert all(len(laws(OBS[:i] + OBS[i + 1 :])) == 2 for i in range(4))
    assert not laws(OBS + [(1, 1, 1)])
    for rel in ("LT", "LE", "GT", "GE", "EQ", "NE"):
        assert derive(rel, False) == rel and derive(rel, True) == invert(rel)
        assert derive(rel, True, OBS[:-1]) is None
    anchors = book()
    try:
        sources(SRC.read_bytes() + b" ")
    except ValueError:
        pass
    else:
        raise AssertionError("accepted altered source")
    assert moods("unknown", True, "removed") == ["nasb", "jazm"]
    assert moods("lam", True, "retained") == []
    assert moods("knowledge") == ["raf"] and set(moods("conjecture")) == {"raf", "nasb"}
    assert moods("unknown", False, "removed") == list(ALL)
    rows = []
    for prefix, correct, incorrect in [
        ("إذا لم", "ْ", "َ"),
        ("لن", "َ", "ْ"),
        ("يشترط ألا", "َ", "ْ"),
    ]:
        for verb, op in [
            ("يبلغ", "LT"),
            ("يتجاوز", "LE"),
            ("ينقص", "GE"),
            ("تبلغ", "LT"),
            ("تتجاوز", "LE"),
            ("تنقص", "GE"),
        ]:
            subject = "الطول" if verb[0] == "ي" else "المدة"
            unit = "مترا" if verb[0] == "ي" else "دقيقة"
            phrase = subject + (" عن" if "نقص" in verb else "")

            def make(mark):
                return f"{prefix} {verb}{mark} {phrase} 25 {unit}"

            positive = profile(make(correct))
            assert positive["operator"] == op, (make(correct), positive)
            negative = profile(make(incorrect))
            assert negative["reason"] == "mood_conflict", negative
            assert judgment(negative, 25, binding=True) == "CONFLICT"
            assert profile(make(incorrect), use_mood=False)["operator"] == op
            assert profile(make(""))["operator"] == op
            for removed in ("lexicon", "scope", "source", "governor"):
                assert profile(make(correct), [removed])["operator"] is None
                assert profile(make(correct)) == positive
            assert (
                judgment(positive, 25) == "DEFER"
                and judgment(positive, True, binding=True) == "DEFER"
            )
            rows.append(
                dict(
                    valid=make(correct),
                    invalid=make(incorrect),
                    op=op,
                    governor=positive["governor"],
                    moods=positive["moods"],
                )
            )
    for t in [
        "ألا يبلغ عمره 25 عاما",
        "إلا يبلغ عمره 25 عاما",
        "لم نعلم هل يتجاوز الطول 25 مترا",
        "لم يتجاوز 25 أو 26 مترا",
        "لم يقل عمره عن ٢٥٫٥ سنة",
        "هل يتجاوز طوله 25 مترا؟",
        "لم يتجاوز عمره 25 أو يزيد على 30",
        "حسبوا أن لا يتجاوز طولها 25 مترا",
    ]:
        assert profile(t)["operator"] is None, t
    assert profile("يشترط ألّا يَبْلُغَ ارتفاعه ٢٥ مترا")["operator"] == "LT"
    return dict(
        book=anchors,
        paired=rows,
        unique_transition=laws(OBS)[0],
        withdrawals=len(rows) * 4,
    )


if __name__ == "__main__":
    o = controls()
    print(
        "source passages",
        len(o["book"]),
        "controlled pairs",
        len(o["paired"]),
        "withdrawals",
        o["withdrawals"],
    )
    if (D / "controls.json").exists():
        assert json.loads(json.dumps(o)) == get("controls")
    else:
        (D / "controls.json").write_text(
            json.dumps(o, ensure_ascii=False, indent=1) + "\n"
        )
