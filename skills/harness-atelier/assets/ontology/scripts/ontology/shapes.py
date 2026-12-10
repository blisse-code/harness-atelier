"""SHACL-subset validator: sh:targetClass, sh:path, sh:minCount, sh:maxCount, sh:in, sh:pattern, sh:datatype, sh:class.
Values come from a node's props (record cells) and its outgoing edges; the shapes stay exportable to real SHACL."""
import re

DATATYPES = {"xsd:date": r"^\d{4}-\d{2}-\d{2}$", "xsd:integer": r"^-?\d+$", "xsd:string": r"^.*$"}


def _values(node, edges, path):
    if path in node.get("props", {}):
        v = node["props"][path]
        vals = v if isinstance(v, list) else [v]
        return [x for x in vals if str(x).strip()]
    return [e["object"] for e in edges if e["subject"] == node["id"] and e["predicate"] == path]


def validate(node, edges, shapes, type_of=lambda _id: None):
    """Violations of every shape that targets the node's type: [{path, constraint, expected, found}]."""
    out = []
    for shape in shapes:
        if shape.get("sh:targetClass") != node.get("type"):
            continue
        for p in shape.get("sh:property", []):
            path = p["sh:path"]
            vals = _values(node, edges, path)
            bad = lambda c, exp, found: out.append({"shape": shape["@id"], "path": path, "constraint": c, "expected": exp, "found": found})
            if len(vals) < p.get("sh:minCount", 0):
                bad("sh:minCount", "%s needs at least %d value(s)" % (path, p["sh:minCount"]), "%d" % len(vals))
            if "sh:maxCount" in p and len(vals) > p["sh:maxCount"]:
                bad("sh:maxCount", "%s takes at most %d value(s)" % (path, p["sh:maxCount"]), "%d" % len(vals))
            for v in vals:
                v = str(v).strip()
                if "sh:in" in p and v.lower() not in [x.lower() for x in p["sh:in"]]:  # record words are case-insensitive
                    bad("sh:in", "%s is one of: %s" % (path, ", ".join(p["sh:in"])), v)
                if "sh:pattern" in p and not re.search(p["sh:pattern"], v):
                    bad("sh:pattern", "%s matches %s" % (path, p["sh:pattern"]), v)
                if "sh:datatype" in p and not re.match(DATATYPES.get(p["sh:datatype"], ".*"), v):
                    bad("sh:datatype", "%s is a %s" % (path, p["sh:datatype"]), v)
                if "sh:class" in p:
                    t = type_of(v)
                    if t is not None and t != p["sh:class"]:
                        bad("sh:class", "%s points to a %s" % (path, p["sh:class"]), "%s (%s)" % (v, t))
    return out
