"""Concept tagging: which pack concepts (skos:Concept) a text is about, from prefLabel, altLabel and hiddenLabel with
light normalisation (case, plurals, hyphens, the pack's abbreviations). Ingest tags every node with `about` edges;
search and the context hook rank by concept overlap first. Standard library only."""
import re

IRREGULAR = {"children": "child", "wives": "wife", "people": "person", "men": "man", "women": "woman"}
TOKEN_RE = re.compile(r"[A-Za-z0-9]+")


def singular(w):
    if w in IRREGULAR:
        return IRREGULAR[w]
    if len(w) > 4 and w.endswith("ies"):
        return w[:-3] + "y"
    if len(w) > 4 and w.endswith(("sses", "xes", "ches", "shes")):
        return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")):
        return w[:-1]
    return w


def tokens(text, abbr=None):
    """[(normalised, original)]: lower case, singular, digits as '#', hyphens split, pack abbreviations expanded.
    All-caps words keep their plural form (an acronym ending in S is not a plural)."""
    out = []
    for o in TOKEN_RE.findall((text or "").replace("&", " and ")):
        if o.isdigit():
            out.append(("#", o))
            continue
        w = o.lower()
        w = w if o.isupper() and len(o) > 1 else singular(w)
        for x in (abbr or {}).get(w, w).split():
            out.append((x, o))
    return out


def words(text, abbr=None):
    return [t for t, _ in tokens(text, abbr)]


class Tagger:
    def __init__(self, onto):
        self.onto = onto
        self.abbr = {k.lower(): v.lower() for k, v in (onto.get("abbreviations") or {}).items()}
        self.broader = {}
        self.index = {}
        for cid, c in onto["concepts"].items():
            if c.get("@type") == "SensitivityLevel":
                continue
            if c.get("broader"):
                self.broader[cid] = c["broader"]
            labels = [c.get("label", "")] + list(c.get("altLabel", []))
            if not cid.startswith("field:"):  # a field's hiddenLabels are code keys (name, tel), too loose for prose
                labels += list(c.get("hiddenLabel", []))
            for l in labels:
                toks = tokens(l, self.abbr)
                if not toks:
                    continue
                cs = len(toks) == 1 and l.strip().isupper() and len(l.strip()) <= 2  # two-letter acronyms match only as capitals
                self.index.setdefault(toks[0][0], set()).add((tuple(t for t, _ in toks), cid, l.strip() if cs else ""))

    def tag(self, text, expand=True):
        """Concept ids the text is about (with their broader concepts when expand)."""
        toks = tokens(text, self.abbr)
        norm = [t for t, _ in toks]
        found = set()
        for i, (t, o) in enumerate(toks):
            for phrase, cid, cs in self.index.get(t, ()):
                if cs and o != cs:
                    continue
                if tuple(norm[i:i + len(phrase)]) == phrase:
                    found.add(cid)
        if expand:
            for cid in list(found):
                seen = set()
                while cid in self.broader and cid not in seen:
                    seen.add(cid)
                    cid = self.broader[cid]
                    found.add(cid)
        return found

    def resolve(self, name):
        """A concept id from an id or any of its labels ('checkout', 'dom:Checkout')."""
        if name in self.onto["concepts"]:
            return name
        hit = self.tag(name, expand=False)
        return sorted(hit, key=lambda c: -len(c))[0] if hit else None

    def label(self, cid):
        return (self.onto["concepts"].get(cid) or {}).get("label", cid)
