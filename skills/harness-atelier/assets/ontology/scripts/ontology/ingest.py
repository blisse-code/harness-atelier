"""Records -> graph. Each record file becomes typed nodes and first-class edges (PROV metadata is stamped by kg.KG).
parse() works on text so the PreToolUse gate can parse a write before it lands."""
import hashlib
import json
import os
import re

import common
from common import DECISIONS, EVIDENCE, FEEDBACK, INSIGHTS, SCOPE, TASKS, UX_CONTEXT

CONF = {"high": 0.9, "medium": 0.6, "low": 0.3}
E_RE = re.compile(r"\bE-\d+\b")
I_RE = re.compile(r"\bI-\d+\b")
D_RE = re.compile(r"\bD\d+\b")
CONTRA_RE = re.compile(r"(?i)\bcontradicts\s+(I-\d+)")
SUPERSEDED_BY_RE = re.compile(r"(?i)superseded\s+(?:in\s+part\s+)?by\s+(D\d+)")
SUPERSEDES_RE = re.compile(r"(?i)\b(?:supersedes|replaces)\s+(?:in\s+part\s+)?(D\d+)")
POV_RE = re.compile(r"\[PoV:\s*([^;\]]*)(?:;\s*why:\s*([^;\]]*))?(?:;\s*revisit:\s*([^;\]]*))?\]", re.I)
REASON_RE = re.compile(r"(?i)\b(because|since|so that|reason|no longer|instead|after|replaced|now|changed)\b")


def h(s):
    return hashlib.sha1(s.encode("utf-8", "replace")).hexdigest()[:12]


def _node(id_, type_, rel, anchor, label, text, props, raw):
    return {"id": id_, "type": type_, "label": label, "text": text, "props": props,
            "source_uri": "%s#%s" % (rel, anchor), "raw": raw, "hash": h(raw)}


def _edge(s, p, o, uri, conf=1.0, ev=None):
    return {"subject": s, "predicate": p, "object": o, "source_uri": uri, "confidence": conf, "evidence_ids": ev or []}


def _props(r):
    return {k: v for k, v in r.items() if not k.startswith("_")}


def _cites(n, text, edges):
    """Citations any record row can carry: insights (derivedFrom) and decisions by ID (governedBy)."""
    for i in sorted(set(I_RE.findall(text))):
        if "claim:" + i != n["id"]:
            edges.append(_edge(n["id"], "derivedFrom", "claim:" + i, n["source_uri"]))
    for d in sorted(set(D_RE.findall(text))):
        if "decision:" + d != n["id"]:
            edges.append(_edge(n["id"], "governedBy", "decision:" + d, n["source_uri"]))


def pov_of(props):
    """{owner, rationale, revisit_by} when an insight row is a point of view (Confidence pov or a [PoV: …] marker), else None."""
    m = POV_RE.search(props.get("evidence", ""))
    if not m and props.get("confidence", "").strip().lower() != "pov":
        return None
    g = [(x or "").strip() for x in (m.groups() if m else ("", "", ""))]
    return {"owner": g[0], "rationale": g[1], "revisit_by": g[2]}


def parse_insights(rel, text):
    nodes, edges = [], []
    for r in common.table(text, ["id", "insight", "confidence"]):
        if not r.get("id"):
            continue
        props = _props(r)
        pov = pov_of(props)
        if pov:
            props.update(pov)
        n = _node("claim:" + r["id"], "PointOfView" if pov else "Claim", rel, r["id"], r["id"], r.get("insight", ""), props, r["_raw"])
        nodes.append(n)
        if pov and pov["owner"]:
            edges.append(_edge(n["id"], "authoredBy", "person:" + common.slug(pov["owner"]), n["source_uri"]))
        conf = CONF.get(r.get("confidence", "").lower(), 0.5)
        for e in sorted(set(E_RE.findall(r.get("evidence", "")))):
            edges.append(_edge(n["id"], "supportedBy", "evidence:" + e, n["source_uri"], conf, [e]))
        for c in sorted(set(CONTRA_RE.findall(r.get("insight", "")))):
            edges.append(_edge(n["id"], "contradicts", "claim:" + c, n["source_uri"], conf))
    return nodes, edges


def parse_evidence(rel, text):
    nodes = []
    for r in common.table(text, ["id", "evidence", "source"]):
        if r.get("id"):
            nodes.append(_node("evidence:" + r["id"], "Evidence", rel, r["id"], r["id"], r.get("evidence", ""), _props(r), r["_raw"]))
    return nodes, []


def parse_decisions(rel, text):
    """One Decision per row of docs/decisions.md (ID | Date | Decision | Decided by | Basis | Status).
    Superseding is written either on the old row (Status 'Superseded by D7') or on the new one ('supersedes D3' in
    its Decision text); both become `D7 supersedes D3`, partial when 'in part'."""
    nodes, by_id = [], {}
    for r in common.table(text, ["id", "decision"]):
        if not r.get("id"):
            continue
        n = _node("decision:" + r["id"], "Decision", rel, r["id"], r["id"], r.get("decision", ""),
                  dict(_props(r), supersede=[]), r["_raw"])
        nodes.append(n)
        by_id[r["id"]] = n
    edges = []

    def link(new, old, partial):
        if new in by_id and old != new:
            nd = by_id[new]
            why = " ".join([nd["props"].get("decision", ""), nd["props"].get("basis", "")])
            nd["props"]["supersede"].append({"target": old, "partial": partial, "has_reason": bool(REASON_RE.search(why)),
                                             "bullet": nd["props"].get("decision", "")[:300]})
        edges.append(_edge("decision:" + new, "supersedes", "decision:" + old, "%s#%s" % (rel, new), 0.5 if partial else 1.0))

    for n in nodes:
        p = n["props"]
        for m in SUPERSEDED_BY_RE.finditer(p.get("status", "")):
            link(m.group(1), p["id"], "in part" in m.group(0).lower())
        for m in SUPERSEDES_RE.finditer(p.get("decision", "")):
            link(p["id"], m.group(1), "in part" in m.group(0).lower())
    for n in nodes:  # 'supersedes D3' is not a citation of D3
        _cites(n, SUPERSEDES_RE.sub("", n["props"].get("decision", "")) + " " + n["props"].get("basis", ""), edges)
    return nodes, edges


def parse_rows(rel, text, must, id_col, type_, prefix, text_col):
    nodes, edges = [], []
    for r in common.table(text, must):
        rid = r.get(id_col) or h(r["_raw"])[:8]
        n = _node(prefix + common.slug(rid, 60) if prefix == "artifact:" else prefix + rid, type_, rel, rid, rid,
                  r.get(text_col, ""), _props(r), r["_raw"])
        nodes.append(n)
        _cites(n, r["_raw"], edges)
    return nodes, edges


def parse_bullets(rel, text, type_, prefix, section):
    """Top-level bullets under one '## section' as nodes (e.g. the research constraints in ux-context.md)."""
    nodes, edges, cur = [], [], None
    for line in text.splitlines():
        if line.startswith("## "):
            cur = line[3:].strip()
            continue
        if line.startswith("- ") and cur and cur.lower().startswith(section.lower()):
            label = re.sub(r"[*~`]", "", line[2:]).split(" — ")[0][:80]
            n = _node(prefix + h(line)[:10], type_, rel, h(line)[:10], label, line[2:],
                      {"section": cur, "superseded": line[2:].startswith("~~")}, line)
            nodes.append(n)
            _cites(n, line, edges)
    return nodes, edges


def parse_classifications(rel, text):
    """Pack field classifications -> DataField nodes with appearsIn / hasSensitivity / hasRestriction / governedBy edges."""
    try:
        doc = json.loads(text or "{}")
    except ValueError:
        return [], []
    nodes, edges = [], []
    for c in doc.get("fields", []):
        nid = c.get("@id") or "datafield:" + h(json.dumps(c, sort_keys=True))
        tags = c.get("hasSensitivity", []) + c.get("hasRestriction", [])
        n = _node(nid, "DataField", rel, common.slug(nid), c.get("label", nid),
                  "%s (%s): %s" % (c.get("label", ""), c.get("concept", ""), ", ".join(t.split(":")[-1] for t in tags)),
                  {k: v for k, v in c.items() if not k.startswith("@")}, json.dumps(c, sort_keys=True))
        nodes.append(n)
        for pred in ("hasSensitivity", "hasRestriction", "governedBy"):
            for o in c.get(pred, []):
                edges.append(_edge(nid, pred, o, n["source_uri"]))
        for a in c.get("appearsIn", []):
            edges.append(_edge(nid, "appearsIn", "artifact:" + a.split("#")[0], n["source_uri"]))
    return nodes, edges


def _subject(e):
    if e.get("claim"):
        return "claim:" + e["claim"]
    if e.get("evidence") and isinstance(e["evidence"], str):
        return "evidence:" + e["evidence"]
    if e.get("learning"):
        return "learning:" + e["learning"]
    v = (e.get("violations") or [{}])[0]
    return "record:" + (v.get("subject") or e.get("file") or "unknown")


def parse_ledger(rel, text):
    """Ledger entries that carry reasoning -> Rationale nodes, linked explainedBy / prov:wasInformedBy."""
    nodes, edges = [], []
    for i, l in enumerate(text.splitlines(), 1):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        r = e.get("reasoning")
        if not isinstance(r, dict):
            continue
        nid = "rationale:" + h(l)
        subj = _subject(e)
        n = _node(nid, "Rationale", rel, "L%d" % i, "why: " + (e.get("action") or e.get("gate") or ""),
                  r.get("why") or "reasoning missing", dict(r, at=e.get("at"), entry_type=e.get("type")), l)
        nodes.append(n)
        edges.append(_edge(subj, "explainedBy", nid, n["source_uri"]))
        edges.append(_edge(subj, "wasInformedBy", nid, n["source_uri"]))
    return nodes, edges


def parse(rel, text):
    if rel == common.LEDGER.replace(os.sep, "/"):
        return parse_ledger(rel, text)
    if re.match(r"ontologies/packs/[^/]+/classifications\.jsonld$", rel):
        return parse_classifications(rel, text)
    if rel == INSIGHTS:
        return parse_insights(rel, text)
    if rel == EVIDENCE:
        return parse_evidence(rel, text)
    if rel == DECISIONS:
        return parse_decisions(rel, text)
    if rel == FEEDBACK:
        return parse_rows(rel, text, ["id", "feedback"], "id", "Feedback", "feedback:", "feedback")
    if rel == TASKS:
        return parse_rows(rel, text, ["id", "task", "status"], "id", "Action", "action:", "task")
    if rel == SCOPE:
        a, ae = parse_rows(rel, text, ["deliverable"], "deliverable", "Artifact", "artifact:", "deliverable")
        c, ce = parse_rows(rel, text, ["not ours", "owned by"], "not ours", "Constraint", "constraint:scope-", "not ours")
        for n in c:
            n["id"] = "constraint:scope-" + common.slug(n["label"])
        return a + c, ae + ce
    if rel == UX_CONTEXT:
        return parse_bullets(rel, text, "Constraint", "constraint:ux-", "Constraints from research")
    return [], []


def ingest_paths(root, rels, kg, agent="agent:claude", session=""):
    """Parse each record file and replace its slice of the graph. Returns {rel: (nodes, edges)}."""
    done = {}
    for rel in rels:
        if rel not in common.RECORD_FILES and not rel.endswith("/classifications.jsonld") and rel != common.LEDGER:
            continue
        path = os.path.join(root, rel)
        nodes, edges = parse(rel, common.read(path))
        kg.replace_file(rel, nodes, edges, agent, session, mtime=_mtime(path))
        done[rel] = (nodes, edges)
    return done


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def refresh(root, kg, rels, agent="agent:claude", session=""):
    """Ingest the files in `rels` whose mtime differs from the last ingest (a pull or a Bash edit)."""
    stale = [r for r in rels if kg.file_mtime(r) != _mtime(os.path.join(root, r)) or kg.file_mtime(r) is None]
    return ingest_paths(root, stale, kg, agent, session) if stale else {}


def graph_files(root):
    """Every file the graph is built from: the records, the ledger and the active pack's classifications."""
    return list(common.RECORD_FILES) + [common.LEDGER, common.CLASSIFICATIONS % common.config(root)["pack"]]


def ingest_all(root, kg, agent="agent:cli", session=""):
    return ingest_paths(root, graph_files(root), kg, agent, session)
