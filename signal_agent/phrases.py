"""Counts every one-, two- and three-word phrase in titles and abstracts. No list of topics."""
from __future__ import annotations

import hashlib
import re
from collections import Counter
from pathlib import Path

# Function words and stock words of abstracts. They cannot start or end a phrase.
STOP = frozenset("""a about above achieve achieved achieves across additional additionally address after against aim all
allow allows along already also although among an and another any approach approaches are as at available based be
because been before being below best better between beyond both but by can case cases challenge challenges code
common compare compared comparison complex consider could current currently data demonstrate demonstrated
demonstrates despite develop developed did different do does due during each effect effective effectively either
enable enables enabling even every evaluate existing experiment experiments extensive few find finding findings first
five for found four framework from full fully further furthermore general given good had has have here high higher
highly how however i if important improve improved improvement improves in including increase increasing instead
into investigate is it its itself just key known lack large larger last later lead leading leads less like limited
low lower made main make makes many may method methods more moreover most much multiple must namely near need new no
non nor not novel now number obtain obtained of often on one only open or order other others our out over overall
own paper part particular per perform performance possible potential present presented presents previous problem
problems propose proposed proposes provide provides providing rather real recent recently related remain remains
report require requires respectively result results same second several show showing shown shows significant
significantly similar simple since single small so some specific state-of-the-art still strong studies study such
suggest than that the their them then there therefore these they third this those three through thus to together
too total toward towards two type types under understanding unlike until up upon us use used useful uses using
various very via was way we well were what when where whether which while who whose why wide widely will with within
without work works would yet you your github com https http et al e.g i.e""".split())
KEEP_S = frozenset("lens series species physics analysis basis bias gas gps nas aws ios sas ros dynamics".split())

MIDDLE = frozenset("of and to in on".split())  # "internet of things", but not "models for robots"

_TEX = re.compile(r"\$[^$]*\$|\\[a-zA-Z]+|\S*(?:https?:|www\.|\.com|\.io)\S*")
_BREAK = re.compile(r"[.;:,()\[\]?!\"“”]+(?=\s|$)|[()\[\]\"“”]")
_WORD = re.compile(r"[a-z0-9]+(?:(?:-|(?<=\d)\.(?=\d))[a-z0-9]+)*\+*")


def rules() -> str:
    """Names this version of the counting rules. Counts made under different rules must never be mixed."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()[:12]


def singular(word: str) -> str:
    if len(word) < 4 or word[-1] != "s" or word in KEEP_S or word.endswith(("ss", "us", "is", "ics", "as")):
        return word
    if word.endswith(("sses", "shes", "ches", "xes")) and word != "caches":
        return word[:-2]
    return word[:-3] + "y" if word.endswith("ies") and len(word) > 5 else word[:-1]


def pieces(token: str) -> list[str]:
    """"language-model" is "language model", because writers use both. "gpt-6" and "qwen3.5-9b" stay whole."""
    out = [""]
    for part in token.split("-"):
        word = part.isalpha()
        if out[-1] and not (word and (len(part) > 2 or len(part) == 2 and out[-1].isalpha() and len(out[-1]) > 1)):
            out[-1] += "-" + part
        elif out[-1]:
            out.append(part)
        else:
            out[-1] = part
    return out


def extract(title: str, text: str, four: set[str] | frozenset = frozenset(), maybe: set[str] | None = None) -> set[str]:
    """Four words count only as a known name, or every sentence would make new ones. A hyphen shows a name.

    `four` holds names already known. Names of four words without a hyphen go to `maybe`, for the caller to decide.
    """
    found: set[str] = set()
    for sentence in _BREAK.split(_TEX.sub(" . ", f"{title}. {text}".lower())):
        words: list[str] = []
        glued: list[bool] = []  # joined to the word before it by a hyphen
        for token in _WORD.findall(sentence):
            for k, piece in enumerate(pieces(token)):
                words.append(piece)
                glued.append(k > 0)
        glued.append(False)
        stop = [w in STOP or w.replace("-", "").replace(".", "").isdigit() for w in words]
        for i in range(len(words)):
            # "on-policy" may start with "on", but "based on policy" is not a name.
            if stop[i] and not glued[i + 1]:
                continue
            for n in (1, 2, 3, 4):
                j = i + n - 1
                if j >= len(words):
                    break
                if n == 1 and (stop[i] or len(words[i]) < 3):
                    continue
                if stop[j] and not glued[j]:
                    continue
                if any(stop[m] and words[m] not in MIDDLE and not glued[m] and not glued[m + 1] for m in range(i + 1, j)):
                    continue
                phrase = " ".join(words[i:j] + [singular(words[j])])
                if n == 4 and not any(glued[i + 1:j + 1]) and phrase not in four:
                    if maybe is not None:
                        maybe.add(phrase)
                    continue
                found.add(phrase)
    return found


def fields_of(category: str) -> list[str]:
    """"cs.RO" belongs to "cs.RO" and to "cs". "quant-ph" has no parts."""
    return [category, category.split(".")[0]] if "." in category else [category]


def count_week(papers: list[dict], vocabulary: set[str] | frozenset = frozenset(), fields: dict[str, set[str]] | None = None,
               minimum: int = 3, field_minimum: int = 3) -> tuple[dict, dict]:
    """Counts for all of arXiv, and the same for each field in `fields` (field -> its known phrases)."""
    fields = fields or {}
    counts, categories = Counter(), Counter()
    inside = {f: Counter() for f in fields}
    sizes: Counter = Counter()
    # "root mean square error" and "root-mean-square error" are one name, so a hyphen anywhere this week, or in the past, is enough.
    four = {v for v in vocabulary if v.count(" ") == 3}.union(*({v for v in words if v.count(" ") == 3} for words in fields.values()))
    rows = []
    for p in papers:
        maybe: set[str] = set()
        found = extract(p["title"], p["text"], four, maybe)
        rows.append((p, found, maybe))
    four = {f for _, found, _ in rows for f in found if f.count(" ") == 3}
    for p, found, maybe in rows:
        found |= maybe & four
        counts.update(found)
        categories[p["category"]] += 1
        for f in fields_of(p["category"]):
            if f in inside:
                inside[f].update(found)
                sizes[f] += 1
    whole = {"papers": len(papers), "by_category": dict(categories),
             "counts": {k: v for k, v in counts.items() if v >= minimum or k in vocabulary}}
    parts = {f: {"papers": sizes[f], "counts": {k: v for k, v in c.items() if v >= field_minimum or k in fields[f]}}
             for f, c in inside.items()}
    return whole, parts


def week_stats(papers: list[dict], vocabulary: set[str] | frozenset = frozenset(), minimum: int = 3) -> dict:
    return count_week(papers, vocabulary, None, minimum)[0]
