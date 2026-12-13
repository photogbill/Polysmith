"""Words to phonemes (ARPAbet, stress left out), for driving a face from a line's words.

A pronouncing dictionary is used when one is on this computer and its ledger entry allows it (`local\\perform\\
dictionary.txt`, the CMU Pronouncing Dictionary's own form: `WORD  P H O N E S`, one a line); otherwise, and for any
word it lacks, rules written here: a short list of common words English spells against its sound, then letter-to-sound
rules (longest spelling first, with the few contexts that matter most: a silent final e lengthening the vowel before
it, c and g softened before e, i and y). A face needs only fifteen mouth shapes, so the rules aim at the shape a sound
makes, not at a dictionary's accuracy: two vowels that share a shape may be confused at no cost.
"""
from __future__ import annotations

import re
from pathlib import Path

VOWELS = {"AA", "AE", "AH", "AO", "AW", "AY", "EH", "ER", "EY", "IH", "IY", "OW", "OY", "UH", "UW"}

COMMON = {
    "a": "AH", "the": "DH AH", "of": "AH V", "to": "T UW", "you": "Y UW", "your": "Y AO R", "i": "AY", "is": "IH Z",
    "was": "W AA Z", "are": "AA R", "were": "W ER", "one": "W AH N", "two": "T UW", "said": "S EH D", "do": "D UW",
    "does": "D AH Z", "have": "HH AE V", "love": "L AH V", "heart": "HH AA R T", "eye": "AY", "eyes": "AY Z",
    "through": "TH R UW", "though": "DH OW", "know": "N OW", "knew": "N UW", "light": "L AY T", "night": "N AY T",
    "could": "K UH D", "would": "W UH D", "should": "SH UH D", "their": "DH EH R", "there": "DH EH R",
    "where": "W EH R", "here": "HH IY R", "come": "K AH M", "some": "S AH M", "done": "D AH N", "gone": "G AO N",
    "live": "L IH V", "give": "G IH V", "been": "B IH N", "again": "AH G EH N", "any": "EH N IY", "many": "M EH N IY",
    "every": "EH V R IY", "only": "OW N L IY", "once": "W AH N S", "oh": "OW", "my": "M AY", "by": "B AY", "be": "B IY",
    "he": "HH IY", "she": "SH IY", "we": "W IY", "me": "M IY", "no": "N OW", "so": "S OW", "go": "G OW",
    "what": "W AH T", "who": "HH UW", "why": "W AY", "how": "HH AW", "all": "AO L", "out": "AW T", "our": "AW ER",
    "hour": "AW ER", "world": "W ER L D", "never": "N EH V ER", "ever": "EH V ER", "believe": "B IH L IY V",
    "machine": "M AH SH IY N", "people": "P IY P AH L", "woman": "W UH M AH N", "women": "W IH M AH N",
    "child": "CH AY L D", "mind": "M AY N D", "find": "F AY N D", "kind": "K AY N D", "friend": "F R EH N D",
    "only's": "OW N L IY Z", "because": "B IH K AO Z", "before": "B IH F AO R", "into": "IH N T UW",
    "for": "F AO R", "from": "F R AH M", "or": "AO R", "and": "AE N D", "with": "W IH DH", "this": "DH IH S",
    "that": "DH AE T", "they": "DH EY", "them": "DH EH M", "then": "DH EH N", "than": "DH AE N", "these": "DH IY Z",
    "those": "DH OW Z", "it": "IH T", "its": "IH T S", "in": "IH N", "on": "AA N", "at": "AE T", "as": "AE Z",
    "an": "AE N", "not": "N AA T", "can": "K AE N", "will": "W IH L", "just": "JH AH S T", "now": "N AW",
    "today": "T AH D EY", "tomorrow": "T AH M AA R OW", "sky": "S K AY", "fire": "F AY ER", "eternal": "IH T ER N AH L",
    "free": "F R IY", "dream": "D R IY M", "dreams": "D R IY M Z", "soul": "S OW L", "alive": "AH L AY V",
}

# letter-to-sound: (spelling, phonemes, condition) tried longest first; conditions read the letters round it
_RULES = [
    ("tion", "SH AH N", None), ("sion", "ZH AH N", None), ("ough", "AO", None), ("augh", "AO", None),
    ("eigh", "EY", None), ("igh", "AY", None), ("tch", "CH", None), ("dge", "JH", None), ("sch", "S K", None),
    ("ture", "CH ER", None), ("ph", "F", None), ("sh", "SH", None), ("ch", "CH", None), ("th", "TH", None),
    ("wh", "W", None), ("wr", "R", "initial"), ("kn", "N", "initial"), ("gn", "N", "initial"), ("mb", "M", "final"),
    ("ck", "K", None), ("ng", "NG", None), ("nk", "NG K", None), ("qu", "K W", None), ("gh", "", "notinitial"),
    ("gh", "G", "initial"), ("ee", "IY", None), ("ea", "IY", None), ("oo", "UW", None), ("ou", "AW", None),
    ("ow", "OW", "final"), ("ow", "AW", None), ("oi", "OY", None), ("oy", "OY", None), ("ai", "EY", None),
    ("ay", "EY", None), ("au", "AO", None), ("aw", "AO", None), ("ie", "AY", "final"), ("ie", "IY", None),
    ("ei", "EY", None), ("ey", "IY", "final"), ("ey", "EY", None), ("ue", "UW", None), ("ew", "UW", None),
    ("oa", "OW", None), ("ar", "AA R", None), ("er", "ER", None), ("ir", "ER", None), ("ur", "ER", None),
    ("or", "AO R", None), ("all", "AO L", None), ("ll", "L", None), ("ss", "S", None), ("tt", "T", None),
    ("pp", "P", None), ("bb", "B", None), ("dd", "D", None), ("ff", "F", None), ("mm", "M", None), ("nn", "N", None),
    ("rr", "R", None), ("zz", "Z", None), ("cc", "K", None), ("gg", "G", None),
]
_SINGLE = {"b": "B", "d": "D", "f": "F", "h": "HH", "j": "JH", "k": "K", "l": "L", "m": "M", "n": "N", "p": "P",
           "q": "K", "r": "R", "s": "S", "t": "T", "v": "V", "w": "W", "x": "K S", "z": "Z"}
_SHORT = {"a": "AE", "e": "EH", "i": "IH", "o": "AA", "u": "AH"}
_LONG = {"a": "EY", "e": "IY", "i": "AY", "o": "OW", "u": "UW"}
_V = set("aeiouy")


def _rules(word: str) -> list[str]:
    w = word.lower()
    out: list[str] = []
    i = 0
    n = len(w)
    silent_e = n > 2 and w.endswith("e") and w[-2] not in _V and w[-3] in _V and not w.endswith("le")
    while i < n:
        hit = None
        for sp, ph, cond in _RULES:
            if w.startswith(sp, i):
                if cond == "initial" and i != 0:
                    continue
                if cond == "notinitial" and i == 0:
                    continue
                if cond == "final" and i + len(sp) != n:
                    continue
                hit = (sp, ph)
                break
        if hit:
            out += hit[1].split()
            i += len(hit[0])
            continue
        ch = w[i]
        nxt = w[i + 1] if i + 1 < n else ""
        if ch in "aeiou":
            if silent_e and i == n - 3:
                out.append(_LONG[ch])
            elif ch == "e" and i == n - 1 and n > 1:
                pass                                          # a final e is silent
            elif ch == "o" and i == n - 1:
                out.append("OW")
            else:
                out.append(_SHORT[ch])
        elif ch == "y":
            if i == 0:
                out.append("Y")
            elif i == n - 1:
                out.append("AY" if n <= 3 else "IY")
            else:
                out.append("IH")
        elif ch == "c":
            out.append("S" if nxt in ("e", "i", "y") else "K")
        elif ch == "g":
            out.append("JH" if nxt in ("e", "i", "y") and i > 0 else "G")
        elif ch == "s" and 0 < i < n - 1 and w[i - 1] in _V and nxt in _V:
            out.append("Z")
        elif ch == "s" and i == n - 1 and n > 2 and w[i - 1] not in "sptkf":
            out.append("Z")
        elif ch in _SINGLE:
            out += _SINGLE[ch].split()
        i += 1
    if w.endswith("le") and n > 2 and w[-3] not in _V:
        out += ["AH", "L"] if (not out or out[-1] != "L") else []
    return out or ["AH"]


_DICT: dict[str, list[str]] | None = None


def _dictionary() -> dict[str, list[str]]:
    """The pronouncing dictionary on this computer, if there is one and the ledger reads it clean."""
    global _DICT
    if _DICT is not None:
        return _DICT
    _DICT = {}
    try:
        from .. import licences, paths
        p = paths.local() / "perform" / "dictionary.txt"
        e = licences.entry("cmudict")
        if p.is_file() and e and e.get("commercial_ok") is True:
            for line in p.read_text(encoding="latin-1").splitlines():
                if not line or line.startswith(";;;"):
                    continue
                parts = line.split()
                word = re.sub(r"\(\d+\)$", "", parts[0]).lower()
                if word not in _DICT:
                    _DICT[word] = [re.sub(r"\d", "", x) for x in parts[1:]]
    except Exception:  # noqa: BLE001 - no dictionary: the rules carry on
        _DICT = {}
    return _DICT


def word(w: str) -> tuple[list[str], str]:
    """(phonemes, where they came from: dictionary, common or rules)."""
    clean = re.sub(r"[^a-z']", "", w.lower()).strip("'")
    if not clean:
        return [], "none"
    d = _dictionary()
    if clean in d:
        return list(d[clean]), "dictionary"
    if clean in COMMON:
        return COMMON[clean].split(), "common"
    if clean.endswith("'s") and clean[:-2] in COMMON:
        return COMMON[clean[:-2]].split() + ["Z"], "common"
    return _rules(clean.replace("'", "")), "rules"
