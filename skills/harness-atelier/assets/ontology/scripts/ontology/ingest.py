"""Records -> graph. Each record file becomes typed nodes and first-class edges (PROV metadata is stamped by kg.KG).
Graph v2: everything is one graph. Besides the records it reads change requests, gate findings, team availability, the
team roster, learnings, ledger events and the pack taxonomy; record IDs cited anywhere become edges; every node is
tagged `about` the pack concepts it names (concepts.py). parse() works on text so the PreToolUse gate can parse a write
before it lands."""
import hashlib
import json
import os
import re

import common
from common import CHANGES, DECISIONS, EVIDENCE, FEEDBACK, GATE_LOG, INSIGHTS, OUTCOMES, SCOPE, SHIPS, TASKS, TIMELINE, UX_CONTEXT

CONF = {"high": 0.9, "medium": 0.6, "low": 0.3}
E_RE = re.compile(r"\bE-\d+\b")
I_RE = re.compile(r"\bI-\d+\b")
O_RE = re.compile(r"\bO-\d+\b")
D_RE = re.compile(r"\bD\d+\b")
CONTRA_RE = re.compile(r"(?i)\bcontradicts\s+(I-\d+)")
SUPERSEDED_BY_RE = re.compile(r"(?i)superseded\s+(?:in\s+part\s+)?by\s+(D\d+)")
SUPERSEDES_RE = re.compile(r"(?i)\b(?:supersedes|replaces)\s+(?:in\s+part\s+)?(D\d+)")
POV_RE = re.compile(r"\[PoV:\s*([^;\]]*)(?:;\s*why:\s*([^;\]]*))?(?:;\s*revisit:\s*([^;\]]*))?\]", re.I)
REASON_RE = re.compile(r"(?i)\b(because|since|so that|reason|no longer|instead|after|replaced|now|changed)\b")
DATE_RE = re.compile(r"\b(\d{4}-\d{2}-\d{2})\b")
# Any record ID a cell can cite, and the node it points to. I-, E- and L- IDs keep their hyphen; tasks (T12, TK-3),
# feedback (F4, FB-2), changes (C1, CR-5) and decisions (D7) may have one or not: the cited text must match the ID cell.
ID_RE = re.compile(r"\b(?:(I|E|L|O)-(\d+)|(TK|FB|CR|T|F|C|D)(-?)(\d+))\b")
ID_NODE = {"I": "claim:", "E": "evidence:", "L": "learning:", "O": "outcome:", "D": "decision:", "T": "action:", "TK": "action:",
           "F": "feedback:", "FB": "feedback:", "C": "changerequest:", "CR": "changerequest:"}
ROSTER = []  # [{login, name, role}], loaded by ingest_paths so person ids match the roster logins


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
    if n["type"] in ("Artifact", "Decision"):
        for o in sorted(set(O_RE.findall(text))):
            edges.append(_edge(n["id"], "servesOutcome", "outcome:" + o, n["source_uri"]))


def ids_in(text):
    """Node ids for the record IDs a text cites (T12 -> action:T12, I-3 -> claim:I-3), in order, once each."""
    out = []
    for m in ID_RE.finditer(text or ""):
        p = m.group(1) or m.group(3)
        nid = ID_NODE[p] + m.group(0)
        if nid not in out:
            out.append(nid)
    return out


def _links(n, text, edges, pred="links"):
    for o in ids_in(text):
        if o != n["id"]:
            edges.append(_edge(n["id"], pred, o, n["source_uri"]))


def person_id(name):
    """person:<roster login> for a roster name, first name or login; else person:<first word>."""
    w = (name or "").strip().lower()
    if not w:
        return ""
    for r in ROSTER:
        if w in ({r["login"], r["name"].lower(), (r["name"].split() or [""])[0].lower()} - {""}):
            return "person:" + r["login"]
    return "person:" + common.slug(w.split()[0])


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
            edges.append(_edge(n["id"], "authoredBy", person_id(pov["owner"]), n["source_uri"]))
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
    for n in list(nodes):  # a point of view held on a decision: [PoV: owner; why: …; revisit: …] in its Decision or Basis
        p = n["props"]
        m = POV_RE.search(p.get("decision", "") + " " + p.get("basis", ""))
        if not m:
            continue
        g = [(x or "").strip() for x in m.groups()]
        pv = _node("pov:" + p["id"], "PointOfView", rel, p["id"], p["id"], POV_RE.sub("", p.get("decision", "")).strip(),
                   {"id": "pov:" + p["id"], "owner": g[0], "rationale": g[1], "revisit_by": g[2], "on": n["source_uri"],
                    "date": p.get("date", ""), "status": p.get("status", "")}, m.group(0))
        nodes.append(pv)
        edges.append(_edge(pv["id"], "concerns", n["id"], pv["source_uri"]))
        if g[0]:
            edges.append(_edge(pv["id"], "authoredBy", person_id(g[0]), pv["source_uri"]))
    return nodes, edges


def parse_outcomes(rel, text):
    """One Outcome per row of records/outcomes.md; its Signal becomes a Metric and cited E- rows its evidence
    (measuredBy). A shipment citing an O- ID serves it (servesOutcome)."""
    nodes, edges = [], []
    if rel == SHIPS:
        for r in common.table(text, ["deliverable", "outcome"]):
            for o in sorted(set(O_RE.findall(r.get("outcome", "")))):
                edges.append(_edge("artifact:" + common.slug(r.get("deliverable", ""), 60), "servesOutcome", "outcome:" + o,
                                   "%s#%s" % (rel, common.slug(r.get("deliverable", ""), 60))))
        return nodes, edges
    for r in common.table(text, ["id", "outcome"]):
        if not r.get("id"):
            continue
        n = _node("outcome:" + r["id"], "Outcome", rel, r["id"], r["id"], r.get("outcome", ""), _props(r), r["_raw"])
        nodes.append(n)
        if r.get("signal"):
            m = _node("metric:" + common.slug(r["signal"], 60), "Metric", rel, r["id"], r["signal"][:80], r["signal"],
                      {"signal": r["signal"]}, r["_raw"])
            nodes.append(m)
            edges.append(_edge(n["id"], "measuredBy", m["id"], n["source_uri"]))
        for e in sorted(set(E_RE.findall(r.get("reading", "")))):
            edges.append(_edge(n["id"], "measuredBy", "evidence:" + e, n["source_uri"]))
    return nodes, edges


def parse_rows(rel, text, must, id_col, type_, prefix, text_col):
    nodes, edges = [], []
    for r in common.table(text, must):
        rid = r.get(id_col) or h(r["_raw"])[:8]
        n = _node(prefix + common.slug(rid, 60) if prefix == "artifact:" else prefix + rid, type_, rel, rid, rid,
                  r.get(text_col, ""), _props(r), r["_raw"])
        nodes.append(n)
        _cites(n, r["_raw"], edges)
        if type_ == "Action" and r.get("source"):  # a task's Source names the feedback or change it answers
            for o in ids_in(r["source"]):
                if o != n["id"]:
                    edges.append(_edge(n["id"], "addresses" if o.startswith("feedback:") else "implements", o, n["source_uri"]))
        rest = " ".join(v for k, v in r.items() if k not in ("id", "source") and not k.startswith("_"))
        _links(n, rest, edges)
        for col in ("owner", "requested by", "from"):
            if r.get(col) and person_id(r[col]):
                edges.append(_edge(n["id"], "ownedBy" if col == "owner" else "authoredBy", person_id(r[col]), n["source_uri"]))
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
    s = v.get("subject") or e.get("file") or "unknown"
    return (ids_in(s.split("#", 1)[1]) or ["record:" + s])[0] if "#" in s else "record:" + s


def parse_ledger(rel, text):
    """Every ledger entry -> a GateEvent about its subject; entries that carry reasoning also -> a Rationale node,
    linked explainedBy / prov:wasInformedBy."""
    nodes, edges = [], []
    for i, l in enumerate(text.splitlines(), 1):
        try:
            e = json.loads(l)
        except ValueError:
            continue
        subj = _subject(e)
        ev = "event:%d-%s" % (i, h(l)[:8])
        what = e.get("event") or e.get("action") or e.get("decision") or ""
        rules = ", ".join(e.get("rule_ids") or [])
        gn = _node(ev, "GateEvent", rel, "L%d" % i, "%s %s" % (e.get("gate", ""), what),
                   "%s %s %s%s" % (e.get("gate", ""), what, subj.split(":", 1)[-1], (" (%s)" % rules) if rules else ""),
                   {k: e.get(k) for k in ("at", "gate", "type", "event", "action", "decision", "rule_ids", "file", "session_id", "by")
                    if e.get(k) not in (None, "", [])}, l)
        nodes.append(gn)
        edges.append(_edge(ev, "about", subj, gn["source_uri"]))
        r = e.get("reasoning")
        if not isinstance(r, dict):
            continue
        nid = "rationale:" + h(l)
        n = _node(nid, "Rationale", rel, "L%d" % i, "why: " + (e.get("action") or e.get("gate") or ""),
                  r.get("why") or "reasoning missing", dict(r, at=e.get("at"), entry_type=e.get("type")), l)
        nodes.append(n)
        edges.append(_edge(subj, "explainedBy", nid, n["source_uri"]))
        edges.append(_edge(ev, "explainedBy", nid, n["source_uri"]))
        edges.append(_edge(subj, "wasInformedBy", nid, n["source_uri"]))
    return nodes, edges


def parse_learnings(rel, text):
    """Each learning -> Problem -resolvedBy-> Resolution -yields-> Learning, explainedBy its Rationale, derivedFrom the
    records it came from, ownedBy its resolver. The Learning node carries the whole item (status, bindings) in props."""
    nodes, edges = [], []
    for l in text.splitlines():
        try:
            L = json.loads(l)
        except ValueError:
            continue
        lid = L.get("id") if isinstance(L, dict) else None
        if not lid:
            continue
        uri = "%s#%s" % (rel, lid)
        pb, res, rs = L.get("problem") or {}, L.get("resolution") or {}, L.get("reasoning") or {}
        props = {k: v for k, v in L.items() if k != "questions"}
        nodes += [
            _node("learning:" + lid, "Learning", rel, lid, lid, "%s Fixed by: %s" % (pb.get("statement", ""), res.get("fix", "")), props, l),
            _node("problem:" + lid, "Problem", rel, lid, lid, (pb.get("statement", "") + " " + pb.get("signal", "")).strip(), pb, l),
            _node("resolution:" + lid, "Resolution", rel, lid, lid, res.get("fix", ""), res, l),
            _node("rationale:" + lid, "Rationale", rel, lid, "why: " + lid, rs.get("why") or "reasoning missing", rs, l)]
        edges += [_edge("problem:" + lid, "resolvedBy", "resolution:" + lid, uri), _edge("resolution:" + lid, "yields", "learning:" + lid, uri),
                  _edge("learning:" + lid, "explainedBy", "rationale:" + lid, uri)]
        if res.get("resolver"):
            edges.append(_edge("resolution:" + lid, "ownedBy", person_id(res["resolver"]), uri))
        if L.get("approved_by"):
            edges.append(_edge("learning:" + lid, "approvedBy", person_id(L["approved_by"]), uri))
        for d in L.get("derivedFrom") or []:
            ref = d.split("#", 1)[-1]
            edges.append(_edge("learning:" + lid, "derivedFrom", (ids_in(ref) or [d if d.startswith("commit:") else "record:" + d])[0], uri))
    return nodes, edges


def parse_timeline(rel, text):
    """The 'Team availability' table (Date | What | Who) -> an Absence node per row, and Stakeholder -unavailableOn->
    date:YYYY-MM-DD per day. Who 'team' or 'all' means everyone on the roster."""
    import datetime
    nodes, edges = [], []
    for r in common.table(text, ["date", "what", "who"]):
        ds = DATE_RE.findall(r.get("date", ""))
        if not ds:
            continue
        a, b = min(ds), max(ds)
        n = _node("absence:%s-%s" % (a, common.slug(r.get("what", ""), 30)), "Absence", rel, a, r.get("what", ""),
                  "%s unavailable %s%s (leave, holiday or offsite): %s" % (r.get("who", ""), a, " to " + b if b != a else "", r.get("what", "")),
                  {"from": a, "to": b, "who": r.get("who", ""), "what": r.get("what", "")}, r["_raw"])
        nodes.append(n)
        who = [w for w in re.split(r",|&|\band\b", r.get("who", "")) if w.strip()]
        people = [person_id(w) for w in who]
        if any(re.search(r"(?i)\b(team|all|everyone)\b", w) for w in who):
            people = ["person:" + x["login"] for x in ROSTER] or ["stakeholder:team"]
        d, end = datetime.date.fromisoformat(a), datetime.date.fromisoformat(b)
        while d <= end and (d - datetime.date.fromisoformat(a)).days < 366:
            for p in people:
                edges.append(_edge(p, "unavailableOn", "date:" + d.isoformat(), n["source_uri"]))
            d += datetime.timedelta(days=1)
        for p in people:
            edges.append(_edge(n["id"], "appliesTo", p, n["source_uri"]))
    return nodes, edges


def parse_roster(rel, text):
    """harness.config.json's team -> Stakeholder nodes (person:<login>)."""
    try:
        cfg = json.loads(text or "{}")
    except ValueError:
        return [], []
    nodes = []
    for r in cfg.get("team") or []:
        if not isinstance(r, dict):
            continue
        pid = person_id(r.get("login") or r.get("name") or "")
        if pid:
            nodes.append(_node(pid, "Stakeholder", rel, pid.split(":", 1)[1], r.get("name", ""), "%s, %s" % (r.get("name", ""), r.get("role", "")),
                               {k: r.get(k) for k in ("name", "role", "login") if r.get(k)}, json.dumps(r, sort_keys=True)))
    return nodes, []


def parse_gate_log(rel, text):
    """records/gate-log.md -> a Finding per gate run that -checks-> the deliverable, and -links-> any record it cites."""
    nodes, edges = [], []
    for r in common.table(text, ["date", "deliverable", "verdict"]):
        fid = "finding:%s-%s" % (r.get("date", ""), h(r["_raw"])[:6])
        n = _node(fid, "Finding", rel, fid.split(":", 1)[1], "%s %s" % (r.get("date", ""), r.get("deliverable", "")),
                  "%s: %s (fails %s, warns %s)" % (r.get("deliverable", ""), r.get("verdict", ""), r.get("fails", ""), r.get("warns", "")),
                  _props(r), r["_raw"])
        nodes.append(n)
        if r.get("deliverable"):
            edges.append(_edge(fid, "checks", "artifact:" + common.slug(r["deliverable"], 60), n["source_uri"]))
        _links(n, " ".join(v for k, v in r.items() if not k.startswith("_")), edges)
    return nodes, edges


def parse_taxonomy(rel, text):
    """Pack concepts -> Concept nodes (skos:Concept) with broader edges; the `about` tags point at these ids."""
    try:
        tax = json.loads(text or "{}")
    except ValueError:
        return [], []
    nodes, edges = [], []
    for c in tax.get("concepts", []):
        if c.get("@type") == "SensitivityLevel" or not c.get("@id"):
            continue
        labels = [c.get("label", "")] + c.get("altLabel", []) + c.get("hiddenLabel", [])
        nodes.append(_node(c["@id"], "Concept", rel, common.slug(c["@id"]), c.get("label", c["@id"]), "; ".join(x for x in labels if x),
                           {"inScheme": c.get("inScheme", "")}, json.dumps(c, sort_keys=True)))
        if c.get("broader"):
            edges.append(_edge(c["@id"], "broader", c["broader"], nodes[-1]["source_uri"]))
    return nodes, edges


def parse(rel, text):
    if rel == common.LEDGER.replace(os.sep, "/"):
        return parse_ledger(rel, text)
    if re.match(r"ontologies/packs/[^/]+/classifications\.jsonld$", rel):
        return parse_classifications(rel, text)
    if re.match(r"ontologies/packs/[^/]+/taxonomy\.jsonld$", rel):
        return parse_taxonomy(rel, text)
    if rel == CHANGES:
        nodes, edges = parse_rows(rel, text, ["id", "change"], "id", "ChangeRequest", "changerequest:", "change")
        return nodes, edges
    if rel == GATE_LOG:
        return parse_gate_log(rel, text)
    if rel in (OUTCOMES, SHIPS):
        return parse_outcomes(rel, text)
    if rel == TIMELINE:
        return parse_timeline(rel, text)
    if rel == "harness.config.json":
        return parse_roster(rel, text)
    if rel.startswith("learnings/") and rel.endswith(".jsonl"):
        return parse_learnings(rel, text)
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


NO_TAGS = {"Concept", "GateEvent", "Stakeholder"}


def tag(nodes, tagger):
    """`about` edges from each node to the pack concepts its label and text name."""
    out = []
    for n in nodes:
        if n["type"] in NO_TAGS:
            continue
        for c in sorted(tagger.tag(n.get("label", "") + " \n " + n.get("text", ""))):
            out.append(_edge(n["id"], "about", c, n["source_uri"]))
    return out


def load_roster(root):
    global ROSTER
    ROSTER = common.roster(root)


def ingest_paths(root, rels, kg, agent="agent:claude", session=""):
    """Parse each graph file, tag its nodes with pack concepts, and replace its slice of the graph.
    Returns {rel: (nodes, edges)}."""
    import concepts
    load_roster(root)
    files = set(graph_files(root))
    tagger, done = None, {}
    for rel in rels:
        if rel not in files and not rel.endswith("/classifications.jsonld"):
            continue
        path = os.path.join(root, rel)
        nodes, edges = parse(rel, common.read(path))
        tagger = tagger or concepts.Tagger(common.ontology(root))
        edges = edges + tag(nodes, tagger)
        kg.replace_file(rel, nodes, edges, agent, session, mtime=_mtime(path))
        done[rel] = (nodes, edges)
    return done


def _mtime(path):
    try:
        return os.path.getmtime(path)
    except OSError:
        return None


def refresh(root, kg, rels, agent="agent:claude", session="", prune=False):
    """Ingest the files in `rels` whose mtime differs from the last ingest (a pull or a Bash edit). A changed taxonomy
    re-tags everything. prune (pass the full graph_files list) drops files that are no longer graph files."""
    tax = common.TAXONOMY % common.config(root)["pack"]
    known = set(kg.files())  # a missing file is ingested once (as empty), not on every call
    stale = [r for r in rels if r not in known or kg.file_mtime(r) != _mtime(os.path.join(root, r))]
    if tax in stale:
        stale = graph_files(root)
    if prune:
        keep = set(rels)
        for f in kg.files():
            if f not in keep:
                kg.drop_file(f)
    return ingest_paths(root, stale, kg, agent, session) if stale else {}


def graph_files(root):
    """Every file the graph is built from, taxonomy first (its change re-tags every node): the records, the other
    project files, the ledger and the active pack's classifications (last)."""
    pack = common.config(root)["pack"]
    return ([common.TAXONOMY % pack] + list(common.RECORD_FILES) + list(common.GRAPH_FILES)
            + [common.LEDGER.replace(os.sep, "/"), common.CLASSIFICATIONS % pack])


def ingest_all(root, kg, agent="agent:cli", session=""):
    order = graph_files(root)
    for f in kg.files():
        if f not in order:
            kg.drop_file(f)
    return ingest_paths(root, order, kg, agent, session)
