"""Typed tool layer over the graph: queries, deterministic evaluators, and write-back actions.
Every action checks its preconditions first (refusing with the same structured payload as the gates),
writes the record file, re-ingests it, verifies its postconditions, and appends to the ledger."""
import datetime
import json
import os
import re

import common
import fields
import gate
import ingest
import kg as kgmod
import policy
from common import EVIDENCE, INSIGHTS


class Refused(Exception):
    def __init__(self, rule_id, subject, expected, found, hint):
        self.payload = policy.payload(rule_id, subject, expected, found, hint, "precondition")
        Exception.__init__(self, json.dumps(self.payload))


class PostconditionFailed(Exception):
    pass


def open_kg(root):
    """The store, with any graph file changed since its last ingest (a pull, a Bash edit) re-read first."""
    k = kgmod.KG(os.path.join(root, common.STORE))
    ingest.refresh(root, k, ingest.graph_files(root), agent="agent:sdk", prune=True)
    return k


def today():
    return datetime.date.today().isoformat()


# ------------------------------------------------------------------ dates (working days only)

def away(root, k=None):
    """(from, to, who, what) per team availability row, read from the graph's Absence nodes."""
    own = k is None
    k = k or open_kg(root)
    try:
        return [(n["props"]["from"], n["props"]["to"], n["props"].get("who", "").lower(), n["props"].get("what", ""))
                for n in k.nodes(type_="Absence")]
    finally:
        if own:
            k.close()


def unavailable(root, person, k=None):
    """Dates a stakeholder is unavailable (Stakeholder -unavailableOn-> date:…)."""
    own = k is None
    k = k or open_kg(root)
    try:
        pid = person if person.startswith(("person:", "stakeholder:")) else ingest.person_id(person)
        return sorted(e["object"][5:] for e in k.edges(subject=pid, predicate="unavailableOn"))
    finally:
        if own:
            k.close()


def _non_working(day, off):
    """A weekend, or a day a team-wide availability row (who: team, all or everyone) covers."""
    if datetime.date.fromisoformat(day).weekday() >= 5:
        return True
    return any(a <= day <= b and re.search(r"\b(team|all|everyone)\b", who) for a, b, who, _ in off)


def _workdays(day, n, off):
    d = datetime.date.fromisoformat(day)
    while n:
        d += datetime.timedelta(days=1)
        n -= not _non_working(d.isoformat(), off)
    return d.isoformat()


def add_workdays(root, day, n, k=None):
    """`day` plus n working days (no weekends, and none of the team-wide days off in context/timeline.md's
    Team availability table, via the graph)."""
    d, off = datetime.date.fromisoformat(day), away(root, k)
    while n:
        d += datetime.timedelta(days=1)
        n -= not _non_working(d.isoformat(), off)
    return d.isoformat()


# ------------------------------------------------------------------ queries

def _typed(k, ids, types):
    out = []
    for i in ids:
        n = k.node(i)
        if n and n["type"] in types:
            out.append(n)
    return out


def ranked(root, text, types=None, limit=10, k=None):
    """Nodes for `text`, ranked by concept overlap first, then IDF-weighted terms (context.rank)."""
    import context
    own = k is None
    k = k or open_kg(root)
    try:
        hits, _ = context.rank(k, common.ontology(root), text, types=set(types) if types else None, limit=limit)
        return [h[2] for h in hits]
    finally:
        if own:
            k.close()


def search(root, text, limit=8, k=None):
    """Hybrid search: concept overlap, then terms, expanded 1 hop along the ontology's relations."""
    own = k is None
    k = k or open_kg(root)
    try:
        return [{"node": n, "edges": k.neighbours(n["id"], 1)} for n in ranked(root, text, None, limit, k)]
    finally:
        if own:
            k.close()


def concepts_for(root, text):
    """[{id, label}] the pack concepts a text maps to (with their broader concepts)."""
    import concepts
    t = concepts.Tagger(common.ontology(root))
    return [{"id": c, "label": t.label(c), "direct": c in t.tag(text, expand=False)} for c in sorted(t.tag(text))]


def about(root, concept, limit=50):
    """The nodes tagged `about` a concept (id or any label), most specific type first."""
    import concepts
    t = concepts.Tagger(common.ontology(root))
    cid = t.resolve(concept)
    if not cid:
        raise Refused("SDK-about", concept, "a concept id or label from the pack taxonomy", "no concept matches", "Try `cli.py concepts <text>`.")
    k = open_kg(root)
    try:
        ids = sorted(k.about([cid]))
        return {"concept": cid, "label": t.label(cid), "count": len(ids), "nodes": [k.node(i) for i in ids[:limit]]}
    finally:
        k.close()


def learnings(root, status=None, k=None):
    """Learnings (drafts and active) from the graph's Learning nodes; each carries the whole item in props."""
    own = k is None
    k = k or open_kg(root)
    try:
        out = [n["props"] for n in k.nodes(type_="Learning")]
        return sorted([x for x in out if not status or x.get("status") == status], key=lambda x: int(x["id"][2:]) if x["id"][2:].isdigit() else 0)
    finally:
        if own:
            k.close()


def claims_for(root, topic, limit=10):
    return ranked(root, topic, ("Claim", "PointOfView"), limit)


def evidence_chain(root, claim_id):
    """The claim, each evidence row it cites, and whether that row's source resolves."""
    ctx = policy.Context.from_files(root)
    c = ctx.claims.get(claim_id)
    if not c:
        raise Refused("SDK", "%s#%s" % (INSIGHTS, claim_id), "an existing claim ID", "%s not found" % claim_id, "Use an I- ID from %s." % INSIGHTS)
    chain = []
    for e in sorted(set(ingest.E_RE.findall(c["props"].get("evidence", "")))):
        ok, why = policy.evidence_status(root, ctx, e)
        chain.append({"evidence": e, "row": ctx.evidence.get(e), "resolves": ok, "source": why})
    return {"claim": c["props"], "type": c["type"], "evidence": chain}


def constraints_on(root, subject, limit=10):
    k = open_kg(root)
    try:
        hits = ranked(root, subject, ("Constraint", "Regulation"), limit, k)
        gov = [k.node(e["object"]) for h in ranked(root, subject, None, limit, k) for e in k.edges(subject=h["id"], predicate="governedBy")]
        seen, out = set(), []
        for n in hits + [g for g in gov if g]:
            if n["id"] not in seen:
                seen.add(n["id"]); out.append(n)
        return out[:limit]
    finally:
        k.close()


def decisions_about(root, topic, limit=10):
    k = open_kg(root)
    try:
        sup = {e["object"]: e["subject"] for e in k.edges(predicate="supersedes")}
        out = []
        for n in ranked(root, topic, ("Decision",), limit, k):
            n["superseded_by"] = sup.get(n["id"])
            out.append(n)
        return out
    finally:
        k.close()


def fields_for_screen(root, screen):
    return fields.checklist(root, screen)


# ------------------------------------------------------------------ logic evaluators

def evidence_coverage(root):
    """Per insight theme: claims, claims with at least one resolving E- row, points of view, and the score."""
    ctx = policy.Context.from_files(root)
    by = {}
    for c in ctx.claims.values():
        t = by.setdefault(c["props"].get("theme") or "(no theme)", {"claims": 0, "evidenced": 0, "pov": 0})
        t["claims"] += 1
        t["pov"] += c["type"] == "PointOfView"
        if any(policy.evidence_status(root, ctx, e)[0] for e in ingest.E_RE.findall(c["props"].get("evidence", ""))):
            t["evidenced"] += 1
    for t in by.values():
        t["score"] = round(t["evidenced"] / float(t["claims"]), 2) if t["claims"] else 0.0
    return dict(sorted(by.items(), key=lambda kv: kv[1]["score"]))


def pov_calls(root, on=None):
    """Every point of view (on an insight row, or on a decision row in docs/decisions.md) with its owner, rationale,
    revisit date and state: open, overdue, dropped, or backed (evidence linked since; the ledger keeps the original).
    Read from the graph's PointOfView nodes. An overdue one is the owner's to back with evidence, or the lead's to keep
    (move the revisit date) or drop (delete the marker)."""
    on = on or today()
    k = open_kg(root)
    try:
        povs = {n["props"].get("id"): n for n in k.nodes(type_="PointOfView")}
        claims = {n["props"].get("id"): n for n in k.nodes(type_="Claim", source_file=INSIGHTS)}
        claims.update({i: n for i, n in povs.items() if n["source_file"] == INSIGHTS})
    finally:
        k.close()
    backed = {}
    for l in read_ledger(root):
        if l.get("type") == "pov" and l.get("event") == "backed":
            backed[l.get("claim")] = l
    out = []
    key = lambda kv: (kv[1]["source_file"] != INSIGHTS, int(kv[0][2:]) if kv[0][2:].isdigit() else 0, kv[0])
    for cid, c in sorted(povs.items(), key=key):
        p = c["props"]
        who = common.person(root, p.get("owner", "")) or {}
        revisit = p.get("revisit_by") or ""
        state = "dropped" if p.get("status", "").strip().lower() in ("rejected", "superseded") else "open"
        if state == "open" and revisit and revisit < on:
            state = "overdue"
        out.append({"id": cid, "insight": c["text"], "owner": p.get("owner"), "owner_login": who.get("login", ""),
                    "rationale": p.get("rationale"), "revisit_by": revisit, "state": state, "theme": p.get("theme", ""),
                    "on": p.get("on") or "%s#%s" % (INSIGHTS, cid)})
    for cid, l in backed.items():
        if cid not in claims or claims[cid]["type"] != "PointOfView":
            out.append({"id": cid, "insight": (claims.get(cid) or {}).get("text", ""), "owner": l.get("owned_by_name", ""),
                        "owner_login": (l.get("owned_by") or [""])[0], "rationale": l.get("rationale", ""), "revisit_by": "",
                        "state": "backed", "backed_by": l.get("evidence", [])})
    return out


# ------------------------------------------------------------------ ledger

def read_ledger(root):
    out = []
    for l in common.read(os.path.join(root, common.LEDGER)).splitlines():
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def why_block(root, why=None, by="claude", sources=None):
    """Reasoning for an action: the words passed with it (--why), else Claude's visible text in the current turn
    of the latest session the context hook saw, else an empty block flagged as missing."""
    import reasoning
    if why:
        return reasoning.from_text(why, by, "stated_with_action", sources)
    sid, tp = common.last_transcript(root)
    return reasoning.from_transcript(tp, sid, by, sources)


def _log(root, action, why=None, **kw):
    srcs = [x for x in (kw.get("claim"), kw.get("evidence") if isinstance(kw.get("evidence"), str) else None, kw.get("field")) if x]
    gate.ledger(root, dict({"at": gate.now(), "gate": "sdk", "type": "action", "action": action, "agent": "agent:claude",
                            "created_by": "claude", "decision": "allow", "reasoning": why_block(root, why, sources=srcs)}, **kw))


# ------------------------------------------------------------------ record writes

def _append_row(path, row_cells):
    lines = common.read(path).rstrip("\n").split("\n")
    last = max(i for i, l in enumerate(lines) if l.startswith("|"))
    lines.insert(last + 1, "| " + " | ".join(row_cells) + " |")
    with open(path, "w") as f:
        f.write("\n".join(lines) + "\n")


def _set_row(path, rid, updates):
    """Set named cells (lower-case header -> value) on the table row whose first cell is rid."""
    lines = common.read(path).split("\n")
    header, hit = None, False
    for i, l in enumerate(lines):
        if not l.startswith("|"):
            header = None if not l.strip() else header
            continue
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if header is None:
            header = [x.lower() for x in c]
            continue
        if c and c[0] == rid and all(k in header for k in updates):
            for k, v in updates.items():
                c[header.index(k)] = v
            lines[i] = "| " + " | ".join(c) + " |"
            hit = True
    with open(path, "w") as f:
        f.write("\n".join(lines))
    return hit


def _clean(s):
    return (s or "").replace("|", "/").replace("\n", " ").strip()


def _ingest(root, rels):
    k = kgmod.KG(os.path.join(root, common.STORE))
    try:
        ingest.ingest_paths(root, rels, k, agent="agent:claude")
    finally:
        k.close()


def _no_blocks(root, rel, old, new, sess=None):
    onto = common.ontology(root)
    blocks, _ = policy.split(root, onto, policy.check_write(root, onto, rel, old, new, None, sess))
    return blocks


def add_evidence(root, evidence, source, type_="", captured=None, notes="", why=None):
    captured = captured or today()
    subj = EVIDENCE + "#new"
    if not _clean(evidence):
        raise Refused("SDK-add_evidence", subj, "evidence text is given", "empty evidence", "Say what the data point is.")
    ref, kind = common.resolve_source(root, source)
    if ref is None:
        raise Refused("R-CORE-001", subj, "Evidence source resolves to a repo file or a registered source",
                      "source '%s' does not resolve: %s" % (source, kind), "Use a repo path (e.g. work/research/interviews/p3.md) or source:<id> from .harness/sources.json.")
    if not re.match(r"^\d{4}-\d{2}-\d{2}$", captured):
        raise Refused("SHAPE", subj, "captured is a date (YYYY-MM-DD)", captured, "Give the capture date as YYYY-MM-DD.")
    ctx = policy.Context.from_files(root)
    dup = [i for i, r in ctx.evidence.items() if r.get("evidence") == _clean(evidence) and r.get("source") == ref]
    if dup:
        raise Refused("SDK-add_evidence", subj, "no duplicate evidence row", "already recorded as %s" % dup[0], "Cite %s instead." % dup[0])
    path = os.path.join(root, EVIDENCE)
    if not os.path.exists(path):
        import cli
        with open(path, "w") as f:
            f.write(cli.EVIDENCE_HEAD)
    eid = "E-%d" % (max([int(i[2:]) for i in ctx.evidence if i[2:].isdigit()] + [0]) + 1)
    old = common.read(path)
    _append_row(path, [eid, _clean(evidence), ref, _clean(type_) or "Repo file", captured, _clean(notes)])
    ok, got = policy.evidence_status(root, policy.Context.from_files(root), eid)
    blocks = _no_blocks(root, EVIDENCE, old, common.read(path))
    if not ok or blocks:
        with open(path, "w") as f:
            f.write(old)
        raise PostconditionFailed("%s did not land cleanly: %s" % (eid, got if not ok else blocks))
    _ingest(root, [EVIDENCE])
    _log(root, "add_evidence", why=why, file=EVIDENCE, evidence=eid, source=ref)
    return {"id": eid, "source": ref}


def link_claim_evidence(root, claim_id, eids, confidence=None, why=None):
    """Cite evidence on a claim. A point of view becomes an evidenced claim (its alert closes; the ledger keeps the PoV)."""
    ctx = policy.Context.from_files(root)
    subj = "%s#%s" % (INSIGHTS, claim_id)
    c = ctx.claims.get(claim_id)
    if not c:
        raise Refused("SDK-link_claim_evidence", subj, "an existing claim", "%s not found" % claim_id, "Use an I- ID from %s." % INSIGHTS)
    if not eids:
        raise Refused("SDK-link_claim_evidence", subj, "at least one E- ID", "none given", "Pass E- IDs from %s." % EVIDENCE)
    for e in eids:
        ok, reason = policy.evidence_status(root, ctx, e)
        if not ok:
            raise Refused("R-CORE-001", subj, "linked evidence exists and resolves", reason, "Add it first with `cli.py add-evidence`.")
    p = c["props"]
    cur = sorted(set(ingest.E_RE.findall(p.get("evidence", ""))) | set(eids), key=lambda x: int(x[2:]))
    n = re.search(r"\(n=(\d+)\)", p.get("evidence", "")) or re.match(r"^\s*(\d+)\s*$", p.get("evidence", ""))
    cell = ", ".join(cur) + (" (n=%s)" % n.group(1) if n else "")
    upd = {"evidence": cell}
    was_pov = c["type"] == "PointOfView"
    if was_pov or confidence:
        upd["confidence"] = confidence or ("medium" if p.get("confidence", "").lower() == "pov" else p.get("confidence"))
    path = os.path.join(root, INSIGHTS)
    old = common.read(path)
    if not _set_row(path, claim_id, upd):
        raise Refused("SDK-link_claim_evidence", subj, "the row is in the insights table", "row not found", "Check the ID.")
    after = policy.Context.from_files(root).claims.get(claim_id)
    blocks = _no_blocks(root, INSIGHTS, old, common.read(path))
    if not after or after["type"] != "Claim" or not set(eids) <= set(ingest.E_RE.findall(after["props"]["evidence"])) or blocks:
        with open(path, "w") as f:
            f.write(old)
        raise PostconditionFailed("%s was not linked cleanly: %s" % (claim_id, blocks))
    _ingest(root, [INSIGHTS])
    if was_pov:
        who = common.person(root, p.get("owner", "")) or {}
        _log(root, "link_claim_evidence", why=why, type="pov", event="backed", claim=claim_id, evidence=eids,
             owned_by=[who.get("login", "")], owned_by_name=who.get("name", p.get("owner")), rationale=p.get("rationale"),
             previous={"confidence": p.get("confidence"), "evidence": p.get("evidence")}, file=INSIGHTS)
    else:
        _log(root, "link_claim_evidence", why=why, claim=claim_id, evidence=eids, file=INSIGHTS)
    return {"claim": claim_id, "evidence": cell, "was_pov": was_pov}


def add_pov(root, insight, owner, rationale, revisit=None, sess=None, why=None):
    """A new insight row held as a person's point of view (Confidence pov), revisit default 14 working days."""
    revisit = revisit or add_workdays(root, today(), 14)
    ctx = policy.Context.from_files(root)
    rid = "I-%d" % (max([int(i[2:]) for i in ctx.claims if i[2:].isdigit()] + [0]) + 1)
    path = os.path.join(root, INSIGHTS)
    old = common.read(path)
    if not common.table(old, ["id", "insight", "confidence"]):
        raise Refused("SDK-add_pov", INSIGHTS, "the insights table exists", "no table in %s" % INSIGHTS, "Add the research track's insights table first.")
    who = common.person(root, owner) or {"name": owner}
    row = [rid, _clean(insight), "[PoV: %s; why: %s; revisit: %s]" % (who["name"], _clean(rationale), revisit), "pov", "no"]
    new = old.rstrip("\n").split("\n")
    last = max(i for i, l in enumerate(new) if l.startswith("|"))
    new.insert(last + 1, "| " + " | ".join(row) + " |")
    new = "\n".join(new) + "\n"
    sess = sess if sess is not None else {"login": common.session_user(root), "prompt": common.last_prompt(root)}
    blocks = _no_blocks(root, INSIGHTS, old, new, sess)
    if blocks:
        b = blocks[0]
        raise Refused(b["rule_id"], b["subject"], b["expected_shape_or_policy"], b["found"], b["remediation_hint"])
    with open(path, "w", encoding="utf-8") as f:
        f.write(new)
    _ingest(root, [INSIGHTS])
    _log(root, "add_pov", why=why or rationale, type="pov", event="created", claim=rid, owned_by=[who.get("login", "")], rationale=rationale,
         revisit_by=revisit, file=INSIGHTS)
    return {"id": rid, "revisit_by": revisit}


def classify_field(root, rel, key, concept=None, why=None):
    onto = common.ontology(root)
    subj = "%s#%s" % (rel, key)
    path = os.path.join(root, rel)
    if not rel.startswith(common.PROTOTYPES) or not os.path.isfile(path):
        raise Refused("SDK-classify_field", subj, "a prototype file that exists", rel, "Give the path under %s." % common.PROTOTYPES)
    found = fields.sensitive_fields(common.read(path), onto)
    concept = concept or (found.get(key) or (None,))[0]
    if key not in found and not concept:
        raise Refused("SDK-classify_field", subj, "a sensitive field with this key in the file", "no such field", "Check the key (the input's id).")
    if concept not in onto["fields"]:
        raise Refused("SDK-classify_field", subj, "a field concept from the pack taxonomy", str(concept), "Use one of: %s." % ", ".join(sorted(onto["fields"])))
    if fields.classification(onto, rel, key):
        raise Refused("SDK-classify_field", subj, "not classified yet", "already classified", "Nothing to do.")
    cp = os.path.join(root, common.CLASSIFICATIONS % onto["pack"])
    doc = common.load_json(cp, {}) or {}
    c = onto["fields"][concept]
    entry = {"@id": "datafield:%s" % common.slug(rel.split("/")[-1] + "-" + key, 60), "@type": "DataField",
             "label": (found.get(key) or ("", c.get("label")))[1] or c.get("label"), "concept": concept,
             "hasSensitivity": c.get("hasSensitivity", []), "hasRestriction": c.get("hasRestriction", []),
             "governedBy": c.get("governedBy", []), "appearsIn": [subj]}
    old = json.dumps(doc)
    doc.setdefault("fields", []).append(entry)
    with open(cp, "w") as f:
        f.write(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    onto2 = common.ontology(root)
    if not fields.classification(onto2, rel, key) or any(u["key"] == key for u in fields.unclassified(onto2, rel, "", common.read(path))):
        with open(cp, "w") as f:
            f.write(old)
        raise PostconditionFailed("%s did not classify cleanly" % subj)
    _ingest(root, [common.CLASSIFICATIONS % onto["pack"]])
    _log(root, "classify_field", why=why, file=common.CLASSIFICATIONS % onto["pack"], field=subj, concept=concept)
    return entry
