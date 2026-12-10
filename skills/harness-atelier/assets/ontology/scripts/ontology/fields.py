"""Sensitive fields: find them in prototype code, match them to the pack's field concepts (SKOS labels),
and turn their sensitivity/restriction relations into a requirements checklist per screen."""
import os
import re

import common

TAG_RE = re.compile(r"<(input|select|textarea)\b([^>]*)>", re.I)
ATTR_RE = re.compile(r"""\b(name|id|autocomplete|aria-label)\s*=\s*["']([^"']*)["']""", re.I)
LABEL_RE = re.compile(r"""<label\b[^>]*\bfor\s*=\s*["']([\w-]+)["'][^>]*>([^<]{1,80})</label>""", re.I)
# Prototypes that build forms in JS: input("national-id", "ID number", …), field("dob", "Date of birth", …).
# Add your prototype's own helper names here if it uses others.
HELPER_RE = re.compile(r"""\b(?:input|select|field|textField)\(\s*["']([\w-]+)["']\s*,\s*["']([^"']*)["']""")
STATIC = re.compile(r"^[\w-]+$")


def words(s):
    s = re.sub(r"([a-z])([A-Z])", r"\1 \2", s or "")
    return " ".join(re.findall(r"[a-z0-9]+", s.lower()))


def _has_phrase(hay, phrase):
    return bool(phrase) and (" %s " % phrase) in (" %s " % hay)


def detect(text):
    """[(key, label, autocomplete)] for every form control the text defines."""
    out = []
    for _tag, attrs in TAG_RE.findall(text or ""):
        a = {k.lower(): v for k, v in ATTR_RE.findall(attrs)}
        key = next((a[k] for k in ("id", "name") if STATIC.match(a.get(k, ""))), "")
        out.append((key or a.get("autocomplete", ""), a.get("aria-label", ""), a.get("autocomplete", "")))
    labels = {k: v for k, v in LABEL_RE.findall(text or "")}
    out = [(k, l or labels.get(k, ""), ac) for k, l, ac in out]
    out += [(k, l, "") for k, l in HELPER_RE.findall(text or "")]
    return [f for f in out if f[0] or f[1]]


def concept_for(field, onto):
    """The field concept a control matches (longest synonym wins), or None."""
    key, label, ac = field
    kw, lw = words(key), words(label)
    best = (0, None)
    for cid, c in onto["fields"].items():
        for syn in c.get("hiddenLabel", []) + c.get("altLabel", []) + [c.get("label", "")]:
            s = words(syn)
            hit = kw == s or _has_phrase(kw, s) if syn in c.get("hiddenLabel", []) else (kw == s or _has_phrase(lw, s))
            if hit and len(s) > best[0]:
                best = (len(s), cid)
        if ac and ac.lower() in [x.lower() for x in c.get("autocomplete", [])] and best[0] < 99:
            best = (99, cid)
    return best[1]


def sensitive_fields(text, onto):
    """{key: (concept_id, label)} for sensitive controls in `text`."""
    out = {}
    for f in detect(text):
        cid = concept_for(f, onto)
        if cid and onto["fields"][cid].get("hasSensitivity"):
            out[f[0] or words(f[1]).replace(" ", "-")] = (cid, f[1])
    return out


def classification(onto, rel, key):
    for c in onto["classifications"]:
        if (rel + "#" + key) in c.get("appearsIn", []):
            return c
    return None


def missing_tags(onto, cid, cls):
    """Tags the concept requires that the classification does not carry."""
    want = onto["fields"].get(cid, {})
    have = set((cls or {}).get("hasSensitivity", [])) | set((cls or {}).get("hasRestriction", []))
    return [t for t in want.get("hasSensitivity", []) + want.get("hasRestriction", []) if t not in have]


def unclassified(onto, rel, old_text, new_text):
    """Sensitive fields that `new_text` adds to prototype file `rel` without a classification (R-CORE-004)."""
    before = sensitive_fields(old_text, onto)
    out = []
    for key, (cid, label) in sorted(sensitive_fields(new_text, onto).items()):
        if key in before:
            continue
        cls = classification(onto, rel, key)
        if not cls or not cls.get("hasSensitivity"):
            out.append({"key": key, "label": label, "concept": cid, "missing": missing_tags(onto, cid, cls)})
    return out


def checklist(root, screen, onto=None):
    """Field requirements for one screen (an HTML page or a source file): one item per sensitive field,
    with the display, error and build rules its restrictions require, and whether the field is still there."""
    onto = onto or common.ontology(root)
    classified = {ref.partition("#")[0] for c in onto["classifications"] for ref in c.get("appearsIn", [])}
    files = sorted({f for f, pages in onto["screens"].items() if screen in pages or f.endswith(screen)} |
                   {f for f in classified if f.endswith("/" + screen) or f == screen})
    items = []
    for c in onto["classifications"]:
        for ref in c.get("appearsIn", []):
            f, _, key = ref.partition("#")
            if f not in files:
                continue
            present = key in sensitive_fields(common.read(os.path.join(root, f)), onto)
            reqs = []
            for rid in c.get("hasRestriction", []):
                r = onto["restrictions"].get(rid, {})
                for rel, kind in (("requiresDisplay", "Display"), ("triggersError", "Error"), ("requiresInstruction", "Build")):
                    if r.get(rel):
                        reqs.append({"restriction": r.get("label", rid), "kind": kind,
                                     "text": onto["rules"].get(r[rel], {}).get("text", r[rel])})
            items.append({"field": c.get("label", key), "ref": ref, "concept": c.get("concept"),
                          "sensitivity": [onto["sensitivity"].get(s, {}).get("label", s) for s in c.get("hasSensitivity", [])],
                          "governedBy": c.get("governedBy", []), "present_in_code": present, "requirements": reqs})
    return {"screen": screen, "files": files, "fields": items}


def format_checklist(cl):
    lines = ["Field requirements: %s (%s)" % (cl["screen"], ", ".join(cl["files"]) or "no classified files")]
    for it in cl["fields"]:
        lines.append("- %s [%s] %s%s" % (it["field"], ", ".join(it["sensitivity"]), it["ref"].split("/")[-1],
                                         "" if it["present_in_code"] else "  (NOT FOUND in code: stale classification)"))
        for r in it["requirements"]:
            lines.append("    [ ] %s / %s: %s" % (r["restriction"], r["kind"], r["text"]))
    return "\n".join(lines)
