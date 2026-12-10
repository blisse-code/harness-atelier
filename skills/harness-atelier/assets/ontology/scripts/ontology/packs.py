"""Pack scaffolder and validator: new-pack copies a starter pack and validates it in one step."""
import json
import os
import re
import shutil

import common

FILES = ["pack.json", "taxonomy.jsonld", "restrictions.jsonld", "classifications.jsonld", "shapes.jsonld", "policies.jsonld"]


def core_classes(root):
    core = common.load_json(os.path.join(root, "ontologies", "core", "core.jsonld"), {}) or {}
    return {c["@id"] for c in core.get("classes", [])}


def validate(root, name):
    """Errors (list of strings) in a pack: JSON, required files, taxonomy references, restrictions, classifications, shapes."""
    pd = os.path.join(root, "ontologies", "packs", name)
    errs = []
    if not os.path.isdir(pd):
        return ["pack '%s' does not exist" % name]
    docs = {}
    for f in FILES:
        p = os.path.join(pd, f)
        if not os.path.exists(p):
            errs.append("%s: missing" % f)
            continue
        try:
            with open(p, encoding="utf-8") as fh:
                docs[f] = json.load(fh)
        except ValueError as e:
            errs.append("%s: not valid JSON (%s)" % (f, e))
    if errs:
        return errs
    if docs["pack.json"].get("name") != name:
        errs.append("pack.json: name is '%s', folder is '%s'" % (docs["pack.json"].get("name"), name))
    tax = docs["taxonomy.jsonld"]
    concepts = {}
    for c in tax.get("concepts", []):
        if not c.get("@id") or not c.get("label"):
            errs.append("taxonomy: a concept needs @id and label (%s)" % json.dumps(c)[:80])
            continue
        if c["@id"] in concepts:
            errs.append("taxonomy: %s defined twice" % c["@id"])
        concepts[c["@id"]] = c
    schemes = {s.get("@id") for s in tax.get("schemes", [])}
    regs = {r.get("@id") for r in tax.get("regulations", [])}
    res = {r.get("@id"): r for r in docs["restrictions.jsonld"].get("restrictions", [])}
    rules = {r.get("@id") for r in docs["restrictions.jsonld"].get("rules", [])}
    hidden = {}
    for cid, c in concepts.items():
        if c.get("inScheme") and c["inScheme"] not in schemes:
            errs.append("taxonomy: %s is in unknown scheme %s" % (cid, c["inScheme"]))
        if c.get("broader") and c["broader"] not in concepts:
            errs.append("taxonomy: %s has unknown broader %s" % (cid, c["broader"]))
        for s in c.get("hasSensitivity", []):
            if concepts.get(s, {}).get("@type") != "SensitivityLevel":
                errs.append("taxonomy: %s has unknown sensitivity %s" % (cid, s))
        for r in c.get("hasRestriction", []):
            if r not in res:
                errs.append("taxonomy: %s has unknown restriction %s" % (cid, r))
        for g in c.get("governedBy", []):
            if g not in regs:
                errs.append("taxonomy: %s is governedBy unknown regulation %s" % (cid, g))
        for hl in c.get("hiddenLabel", []):
            other = hidden.setdefault(hl.lower(), cid)
            if other != cid:
                errs.append("taxonomy: synonym '%s' is on both %s and %s" % (hl, other, cid))
    for rid, r in res.items():
        for rel in ("requiresDisplay", "triggersError", "requiresInstruction"):
            if r.get(rel) and r[rel] not in rules:
                errs.append("restrictions: %s %s points to unknown rule %s" % (rid, rel, r[rel]))
    for c in docs["classifications.jsonld"].get("fields", []):
        cid = c.get("@id", "?")
        if c.get("concept") not in concepts:
            errs.append("classifications: %s has unknown concept %s" % (cid, c.get("concept")))
        if not c.get("hasSensitivity"):
            errs.append("classifications: %s has no hasSensitivity" % cid)
        for t in c.get("hasSensitivity", []) + c.get("hasRestriction", []):
            if t not in concepts and t not in res:
                errs.append("classifications: %s has unknown tag %s" % (cid, t))
        for a in c.get("appearsIn", []):
            if "#" not in a:
                errs.append("classifications: %s appearsIn '%s' needs <file>#<key>" % (cid, a))
    classes = core_classes(root)
    for sh in docs["shapes.jsonld"].get("shapes", []):
        if sh.get("sh:targetClass") not in classes:
            errs.append("shapes: %s targets unknown class %s" % (sh.get("@id"), sh.get("sh:targetClass")))
        for p in sh.get("sh:property", []):
            if not p.get("sh:path"):
                errs.append("shapes: %s has a property without sh:path" % sh.get("@id"))
            if "sh:pattern" in p:
                try:
                    re.compile(p["sh:pattern"])
                except re.error as e:
                    errs.append("shapes: %s bad sh:pattern (%s)" % (sh.get("@id"), e))
    for po in docs["policies.jsonld"].get("policies", []):
        if po.get("mode") not in ("block", "warn", "alert", "off"):
            errs.append("policies: %s mode must be block, warn, alert or off" % po.get("@id"))
    return errs


def new_pack(root, name, src="_template"):
    if not re.match(r"^[a-z0-9][a-z0-9_-]{1,40}$", name):
        raise ValueError("Pack names are lower-case letters, digits, - and _.")
    dst = os.path.join(root, "ontologies", "packs", name)
    if os.path.exists(dst):
        raise ValueError("ontologies/packs/%s already exists." % name)
    shutil.copytree(os.path.join(root, "ontologies", "packs", src), dst)
    p = os.path.join(dst, "pack.json")
    d = common.load_json(p, {})
    d.update(name=name, version="0.1.0", extends="core", based_on=src)
    with open(p, "w") as f:
        f.write(json.dumps(d, indent=2) + "\n")
    return dst, validate(root, name)
