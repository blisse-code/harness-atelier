"""Deterministic policy rules -> structured violation payloads.
Every violation: violation_type, rule_id, subject, expected_shape_or_policy, found, remediation_hint."""
import os
import re

import common
import fields
import ingest
import shapes
from common import DECISIONS, EVIDENCE, INSIGHTS


def payload(rule_id, subject, expected, found, hint, vtype="policy"):
    return {"violation_type": vtype, "rule_id": rule_id, "subject": subject,
            "expected_shape_or_policy": expected, "found": found, "remediation_hint": hint}


class Context:
    """What a check needs to know about the rest of the graph: evidence, claims, decisions, supersedes."""

    def __init__(self, evidence, claims, decisions, supersedes):
        self.evidence = evidence          # {"E-1": props}
        self.claims = claims              # {"I-1": node}
        self.decisions = decisions        # {decision id: node}
        self.superseded = {e["object"] for e in supersedes if e.get("confidence", 1.0) >= 1.0}  # fully superseded

    @classmethod
    def from_files(cls, root, overrides=None):
        overrides = overrides or {}
        txt = lambda rel: overrides[rel] if rel in overrides else common.read(os.path.join(root, rel))
        ev = {n["props"]["id"]: n["props"] for n in ingest.parse(EVIDENCE, txt(EVIDENCE))[0]}
        cl = {n["props"]["id"]: n for n in ingest.parse(INSIGHTS, txt(INSIGHTS))[0]}
        dn, de = ingest.parse(DECISIONS, txt(DECISIONS))
        return cls(ev, cl, {n["id"]: n for n in dn}, [e for e in de if e["predicate"] == "supersedes"])

    @classmethod
    def from_kg(cls, kg):
        ev = {n["props"].get("id"): n["props"] for n in kg.nodes(type_="Evidence")}
        # graph v2 holds points of view on decisions and claims from other files too: keep the record ones
        cl = {n["props"].get("id"): n for n in kg.nodes(type_="Claim", source_file=INSIGHTS) + kg.nodes(type_="PointOfView", source_file=INSIGHTS)}
        dec = {n["id"]: n for n in kg.nodes(type_="Decision", source_file=DECISIONS)}
        return cls(ev, cl, dec, kg.edges(predicate="supersedes"))


def evidence_status(root, ctx, eid, sources=None):
    """(ok, why) for one E- ID: it exists and its Source resolves to a repo file or a registered source."""
    row = ctx.evidence.get(eid)
    if row is None:
        return False, "%s is not in %s" % (eid, EVIDENCE)
    ref, why = common.resolve_source(root, row.get("source", ""), sources)
    if ref is None:
        return False, "%s source '%s' does not resolve: %s" % (eid, row.get("source", ""), why)
    return True, ref


def r001(root, onto, claim, ctx, sources=None):
    """R-CORE-001 for one claim row: dangling E- citations (any confidence) and unverified High claims."""
    p = claim["props"]
    pol = onto["policies"]["R-CORE-001"]
    cited = sorted(set(ingest.E_RE.findall(p.get("evidence", ""))))
    states = [(e,) + evidence_status(root, ctx, e, sources) for e in cited]
    out = []
    missing = [e for e, ok, why in states if not ok and e not in ctx.evidence]
    if missing:
        out.append(payload("R-CORE-001", claim["source_uri"], "Every E- ID a Claim cites exists in %s" % EVIDENCE,
                           "cites %s, not in %s" % (", ".join(missing), EVIDENCE),
                           "Add the evidence row(s) to %s or remove the citation." % EVIDENCE))
    stated = p.get("confidence", "").strip().lower() == "high" or p.get("in ux-context", "").strip().lower().startswith("yes")
    if claim.get("type") != "PointOfView" and stated and not any(ok for _, ok, _ in states):
        found = ("Evidence cell '%s' cites no E- ID" % p.get("evidence", "")) if not cited else "; ".join(why for _, ok, why in states)
        out.append(payload("R-CORE-001", claim["source_uri"], pol["expected"], found, pol["hint"]))
    return out


def shape_violations(onto, nodes, edges):
    pol = onto["policies"].get("SHAPE", {})
    out = []
    for n in nodes:
        for v in shapes.validate(n, edges, onto["shapes"]):
            out.append(payload("SHAPE", n["source_uri"], "%s %s: %s" % (v["shape"], v["constraint"], v["expected"]),
                               "%s = '%s'" % (v["path"], v["found"]), pol.get("hint", ""), "shape"))
    return out


def r002(onto, decision):
    pol = onto["policies"]["R-CORE-002"]
    return [payload("R-CORE-002", decision["source_uri"], pol["expected"],
                    "%s supersedes %s without a reason: %s" % (decision["label"], s["target"], s["bullet"][:140]), pol["hint"])
            for s in decision["props"].get("supersede", []) if not s["has_reason"]]


WHY_RE = re.compile(r"(?i)\bwhy\b\s*[:*]|\b(because|so that|since|to avoid|in order to|the reason)\b")


def r007(onto, node):
    """A new decision row states why: a Basis cell, or a 'Why:' / 'because' in the Decision text."""
    pol = onto["policies"]["R-CORE-007"]
    if node["type"] != "Decision" or NOT_EMPTY(node["props"].get("basis", "")) or WHY_RE.search(node.get("text", "")):
        return []
    return [payload("R-CORE-007", node["source_uri"], pol["expected"], "decision %s has an empty Basis and gives no why" % node["label"], pol["hint"])]


def r005(onto, node, edges, ctx):
    pol = onto["policies"]["R-CORE-005"]
    out = []
    active = lambda c: c is not None and c["props"].get("status", "").lower() != "rejected"
    if node["type"] == "Claim" and active(node):
        me = node["props"].get("id")
        others = {e["object"].split(":", 1)[1] for e in edges if e["subject"] == node["id"] and e["predicate"] == "contradicts"}
        others |= {i for i, c in ctx.claims.items() if me and ingest.CONTRA_RE.search(c["props"].get("insight", "")) and
                   me in ingest.CONTRA_RE.findall(c["props"].get("insight", ""))}
        for o in sorted(others):
            if active(ctx.claims.get(o)):
                out.append(payload("R-CORE-005", node["source_uri"], pol["expected"], "%s contradicts active claim %s" % (me, o), pol["hint"]))
    for e in edges:
        if e["subject"] != node["id"] or e["predicate"] != "governedBy":
            continue
        if e["object"] in ctx.superseded:
            out.append(payload("R-CORE-005", node["source_uri"], pol["expected"],
                               "cites superseded decision %s" % e["object"].split(":", 1)[1], pol["hint"]))
    return out


def r004(root, onto, rel, old_text, new_text):
    pol = onto["policies"]["R-CORE-004"]
    out = []
    for f in fields.unclassified(onto, rel, old_text, new_text):
        out.append(payload("R-CORE-004", "%s#%s" % (rel, f["key"]), pol["expected"],
                           "sensitive field '%s' (%s, label '%s') has no classification" % (f["key"], f["concept"], f["label"]),
                           "Add a DataField to ontologies/packs/%s/classifications.jsonld with appearsIn '%s#%s', concept %s and the missing tags: %s."
                           % (onto["pack"], rel, f["key"], f["concept"], ", ".join(f["missing"]))))
    return out


def changed(old_nodes, new_nodes):
    old = {n["raw"] for n in old_nodes}
    return [n for n in new_nodes if n["raw"] not in old]


def r006(root, onto, node, session=None):
    """A point of view: block when nobody on the roster owns it, it has no rationale, or Claude made it up for someone
    who isn't running the session and wasn't named in the prompt; otherwise an alert so the owner owns it."""
    pol = onto["policies"]["R-CORE-006"]
    p = node["props"]
    who = common.person(root, p.get("owner", ""))
    blk = lambda found, hint=pol["hint"]: [dict(payload("R-CORE-006", node["source_uri"], pol["expected"], found, hint), _mode="block")]
    if not p.get("owner"):
        return blk("point of view with no owner")
    if not who:
        return blk("owner '%s' is not a person on the roster (Claude or an agent can't own a point of view)" % p["owner"])
    if not p.get("rationale"):
        return blk("point of view by %s with no rationale (why: …)" % who["name"])
    if session is not None:
        me, prompt = session.get("login", ""), (session.get("prompt") or "").lower()
        names = {who["login"], who["name"].lower(), (who["name"].split() or [""])[0].lower()} - {""}
        if me != who["login"] and not any(re.search(r"\b%s\b" % re.escape(n), prompt) for n in names):
            return blk("point of view attributed to %s, but %s is not running this session (%s) and was not named in the prompt"
                       % (who["name"], who["name"], me or "unknown user"),
                       "Ask %s whether this is their point of view; write it only when they run the session or name themselves "
                       "as its owner in the prompt." % who["name"])
    revisit = p.get("revisit_by") or "not set (default: 14 working days from today)"
    return [dict(payload("R-CORE-006", node["source_uri"], pol["expected"],
                         "point of view by %s (%s): %s; revisit %s" % (who["name"], who["login"], p["rationale"], revisit),
                         "Logged as %s's point of view, not evidence. Back it later with "
                         "`python3 scripts/ontology/cli.py link-claim-evidence %s E-n`." % (who["name"], p.get("id", ""))),
                 _owner=who["login"])]


LABEL_RE = re.compile(r"(?i)point of view|\bPoV\b|our view|we believe|our hunch")
REC_HEAD_RE = re.compile(r"(?i)^#{1,6}\s.*\brecommendations?\b")
REC_LINE_RE = re.compile(r"(?i)^\s*(?:[-*]\s+)?\**recommendations?\b[^:|]{0,30}:")
NOT_EMPTY = lambda c: c.strip() not in ("", "-", "\u2014", "n/a", "N/A", "None")


def recommendations(text, cols=None):
    """(line_no, line) for every recommendation a deliverable makes: rows of a table with a Recommend… column
    (cell filled), bullets under a Recommendation(s) heading, and lines starting 'Recommendation:'."""
    out, header, rec_col, under = [], None, None, False
    for i, line in enumerate(text.splitlines(), 1):
        if line.startswith("#"):
            under, header = bool(REC_HEAD_RE.match(line)), None
            continue
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line):
                continue
            if header is None:
                header = cells
                # conservative: only the named columns (.harness/ontology.json "recommendation_columns"; default
                # Recommendation). A "Recommended action" column holds internal to-dos: matching it raised dozens of
                # false alarms in the pilot. A to-be table can add its own, e.g. "To-be fix".
                names = {c.strip().lower() for c in (cols or ["Recommendation", "Recommendations"])}
                rec_col = next((k for k, c in enumerate(cells) if c.strip("* ").lower() in names), None)
                continue
            if rec_col is not None and rec_col < len(cells) and NOT_EMPTY(cells[rec_col]):
                out.append((i, line))
            continue
        header = None
        if (under and re.match(r"^\s{0,1}(?:[-*]|\d+\.)\s+\S", line)) or REC_LINE_RE.match(line):
            out.append((i, line))
    return out


def r003(root, onto, rel, old_text, new_text, ctx):
    pol = onto["policies"]["R-CORE-003"]
    old = set(old_text.splitlines())
    out = []
    for i, line in recommendations(new_text, common.config(root)["recommendation_columns"]):
        if line in old:
            continue
        if not ingest.I_RE.search(line):
            out.append(payload("R-CORE-003", "%s#L%d" % (rel, i), pol["expected"],
                               "recommendation cites no claim: %s" % line.strip()[:140], pol["hint"]))
        if "R-CORE-012" in onto["policies"] and not ingest.O_RE.search(line):  # absent in a 1.0 harness's policies
            p12 = onto["policies"]["R-CORE-012"]
            out.append(payload("R-CORE-012", "%s#L%d" % (rel, i), p12["expected"],
                               "recommendation serves no named outcome: %s" % line.strip()[:140], p12["hint"]))
    for i, line in enumerate(new_text.splitlines(), 1):
        if line in old:
            continue
        povs = [c for c in ingest.I_RE.findall(line) if ctx.claims.get(c, {}).get("type") == "PointOfView"]
        if povs and not LABEL_RE.search(line):
            p = ctx.claims[povs[0]]["props"]
            out.append(payload("R-CORE-003", "%s#L%d" % (rel, i), pol["expected"],
                               "cites point of view %s as fact: %s" % (", ".join(povs), line.strip()[:120]),
                               "Label it as our point of view, e.g. \"Our point of view (%s, to revisit %s): …\", or back %s with evidence first."
                               % (p.get("owner"), p.get("revisit_by") or "soon", povs[0])))
    return out


def check_write(root, onto, rel, old_text, new_text, ctx=None, session=None):
    """All violations a change from old_text to new_text in `rel` introduces (unchanged rows are never judged)."""
    if rel.startswith(common.PROTOTYPES) and rel.endswith((".html", ".js", ".htm")):
        return r004(root, onto, rel, old_text, new_text)
    import discernment  # lazy: it imports this module
    if common.is_deliverable(rel):
        ctx = ctx or Context.from_files(root)
        return [v for v in r003(root, onto, rel, old_text, new_text, ctx) + discernment.check_deliverable(root, onto, rel, old_text, new_text, ctx)
                if not common.waived(root, v)]
    if rel not in common.RECORD_FILES:
        return []
    ctx = ctx or Context.from_files(root, {rel: new_text})
    old_nodes = ingest.parse(rel, old_text)[0]
    new_nodes, edges = ingest.parse(rel, new_text)
    ch = changed(old_nodes, new_nodes)
    out = shape_violations(onto, [n for n in ch if n["type"] in ("Claim", "PointOfView", "Evidence")], edges)
    sources = common.registered_sources(root)
    if rel == INSIGHTS:
        for n in ch:
            out += r001(root, onto, n, ctx, sources)
            if n["type"] == "PointOfView":
                out += r006(root, onto, n, session)
    elif rel == EVIDENCE:
        touched = {n["props"].get("id") for n in ch} | ({n["props"].get("id") for n in old_nodes} - {n["props"].get("id") for n in new_nodes})
        for c in ctx.claims.values():
            if touched & set(ingest.E_RE.findall(c["props"].get("evidence", ""))):
                out += r001(root, onto, c, ctx, sources)
    elif rel == DECISIONS:
        for n in ch:
            out += r002(onto, n) + r007(onto, n)
    for n in ch:
        out += r005(onto, n, edges, ctx)
    return [v for v in out + discernment.check_records(root, onto, rel, ch, ctx, sources) if not common.waived(root, v)]


def split(root, onto, violations):
    """(blocks, warns) after the per-repo modes; 'off' drops a rule."""
    b, w = [], []
    for v in violations:
        v = dict(v)
        m = v.pop("_mode", None) or common.mode(root, v["rule_id"], onto)
        v.pop("_owner", None)
        if common.mode(root, v["rule_id"], onto) == "off":
            continue
        (b if m == "block" else w if m in ("warn", "alert") else []).append(v)
    return b, w
