#!/usr/bin/env python3
"""Ontology CLI.
  python3 scripts/ontology/cli.py ingest                  rebuild .harness/ontology.sqlite from the records
  python3 scripts/ontology/cli.py check [--json]          run every rule over all current records and prototype files
  python3 scripts/ontology/cli.py query <text>            text search + 1-hop graph context
  python3 scripts/ontology/cli.py fields [--screen X]     field requirements checklist per screen
  python3 scripts/ontology/cli.py migrate-evidence [--apply]   propose (or write) E- rows from insights' Evidence cells
  python3 scripts/ontology/cli.py concepts <text>         which pack concepts a text maps to
  python3 scripts/ontology/cli.py about <concept>         the records tagged with a concept (id or label)
  python3 scripts/ontology/cli.py context <prompt>        what the context hook would inject, and why
  python3 scripts/ontology/cli.py discernment [--validate | --lens product-ui]   metrics, lens graph check, lens criteria
  More: claims-for, evidence-chain, constraints-on, decisions-about, search, coverage, pov, add-evidence,
  link-claim-evidence, classify-field, add-pov, ledger, new-pack, validate-pack, learnings (see docs/ontology.md).
"""
import argparse
import collections
import glob
import json
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common  # noqa: E402
import fields  # noqa: E402
import ingest  # noqa: E402
import kg as kgmod  # noqa: E402
import policy  # noqa: E402

EVIDENCE_HEAD = """# Evidence

One row per captured data point a claim can rest on, with a Source that resolves: a file in this repo (e.g. `work/research/interviews/p3.md`) or a source registered in `.harness/sources.json` (`source:<id>`). An insight in `records/insights.md` cites its evidence by `E-` ID in its Evidence cell. A high-confidence insight, or one marked In ux-context yes, must cite at least one `E-` row whose Source resolves (rule R-CORE-001, enforced by `.claude/hooks/ontology_pre.py`). Type: the kind of source, worded so its means of knowledge shows (rule R-CORE-008, `ontologies/core/discernment.jsonld`): `Observation: …` (usability session, analytics, audit capture), `Primary source: …` (statute, regulator, the client's own document, an interview), `Inference: …`, `Comparison: …` (benchmark), `Secondary source: …` (article, third-party statistic), `Absence: …` (with the search scope), `Presumption: …`. A research brief or plan is not evidence. Captured: YYYY-MM-DD.

| ID | Evidence | Source | Type | Captured | Notes |
|---|---|---|---|---|---|
"""


def store(root):
    return kgmod.KG(os.path.join(root, common.STORE))


def cmd_ingest(root, a):
    k = store(root)
    ingest.ingest_all(root, k, agent="agent:cli")
    print(json.dumps(k.counts()))
    k.close()


def cmd_concepts(root, a):
    import sdk
    _emit(sdk.concepts_for(root, " ".join(a.text)))


def cmd_about(root, a):
    import sdk
    r = _sdk_raw(sdk.about, root, " ".join(a.concept), a.limit)
    if isinstance(r, int):
        return r
    _emit({"concept": r["concept"], "label": r["label"], "count": r["count"],
           "nodes": [{"id": n["id"], "type": n["type"], "text": (n["text"] or n["label"])[:160], "source": n["source_uri"]} for n in r["nodes"]]})


def cmd_context(root, a):
    import context
    import concepts as C
    text = " ".join(a.text)
    k = store(root)
    try:
        ingest.refresh(root, k, ingest.graph_files(root), agent="agent:cli", prune=True)
        hits, q = context.rank(k, common.ontology(root), text, limit=5)
        q["inject"] = context.relevant(q, hits)
        q["hits"] = [{"id": h[2]["id"], "type": h[2]["type"], "concept_score": h[0], "term_score": h[1]} for h in hits]
        _emit(q)
        print(context.build(root, text, k) or "(nothing injected)")
    finally:
        k.close()


def _sdk_raw(fn, *a, **kw):
    import sdk
    try:
        return fn(*a, **kw)
    except sdk.Refused as e:
        sys.stderr.write(json.dumps(e.payload, ensure_ascii=False) + "\n")
        return 2


def all_violations(root, onto):
    vs = []
    ctx = policy.Context.from_files(root)
    for rel in common.RECORD_FILES:
        vs += policy.check_write(root, onto, rel, "", common.read(os.path.join(root, rel)), ctx)
    for p in sorted(glob.glob(os.path.join(root, "**", "*.md"), recursive=True)):
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        if common.is_deliverable(rel) and "node_modules" not in rel:
            vs += policy.check_write(root, onto, rel, "", common.read(p), ctx)
    for p in sorted(glob.glob(os.path.join(root, common.PROTOTYPES, "**", "*.*"), recursive=True)):
        rel = os.path.relpath(p, root).replace(os.sep, "/")
        if "node_modules" not in rel and rel.endswith((".html", ".js")):
            vs += policy.check_write(root, onto, rel, "", common.read(p))
    seen = set()  # a claim is re-checked from both insights.md and evidence.md: report it once
    return [v for v in vs if not ((v["rule_id"], v["subject"], v["found"]) in seen or seen.add((v["rule_id"], v["subject"], v["found"])))]


def cmd_check(root, a):
    onto = common.ontology(root)
    vs = all_violations(root, onto)
    if a.json:
        print(json.dumps(vs, indent=1))
    else:
        c = collections.Counter((v["rule_id"], common.mode(root, v["rule_id"], onto)) for v in vs)
        print("Ontology check: %d finding(s)" % len(vs) + "".join("\n  %s (%s): %d" % (r, m, n) for (r, m), n in sorted(c.items())))
        for v in vs[: a.limit]:
            print("- %s %s: %s" % (v["rule_id"], v["subject"], v["found"][:160]))
    return 0


def cmd_query(root, a):
    k = store(root)
    if not k.counts()["nodes"]:
        ingest.ingest_all(root, k)
    for nid in k.search(" ".join(a.text), a.limit):
        n = k.node(nid)
        print("%s [%s] %s  (%s)" % (nid, n["type"], (n["text"] or n["label"])[:120], n["source_uri"]))
        for e in k.neighbours(nid, 1)[:8]:
            print("    %s -%s-> %s" % (e["subject"], e["predicate"], e["object"]))
    k.close()


def cmd_fields(root, a):
    onto = common.ontology(root)
    screens = [a.screen] if a.screen else sorted({p for ps in onto["screens"].values() for p in ps})
    for s in screens:
        print(fields.format_checklist(fields.checklist(root, s, onto)))


def _captured(root, ref):
    if ref.startswith("source:"):
        return ""
    r = subprocess.run(["git", "log", "--diff-filter=A", "--format=%as", "--", ref], cwd=root, capture_output=True, text=True)
    lines = r.stdout.split()
    return lines[-1] if lines else ""


def _type(ref):
    if ref.startswith("source:"):
        return "Registered source"
    if ref.startswith("work/research/"):
        return "Research file"
    return "Repo file"


def migrate(root):
    """For adopting the part mid-project: proposed E- rows from the file citations in insights' Evidence cells,
    the new Evidence cells, and the citations that resolve to nothing (for a person to fix)."""
    import datetime
    text = common.read(os.path.join(root, common.INSIGHTS))
    existing = {n["props"]["id"]: n["props"] for n in ingest.parse(common.EVIDENCE, common.read(os.path.join(root, common.EVIDENCE)))[0]}
    by_text = {p.get("evidence"): i for i, p in existing.items()}
    nxt = max([int(i[2:]) for i in existing if i[2:].isdigit()] + [0]) + 1
    sources = common.registered_sources(root)
    rows, cells, unresolved = [], {}, []
    for r in common.table(text, ["id", "insight", "evidence"]):
        if ingest.E_RE.search(r.get("evidence", "")) or ingest.POV_RE.search(r.get("evidence", "")):
            continue  # already migrated, or a point of view
        eids = []
        for part in [p.strip() for p in r.get("evidence", "").split(";") if p.strip()]:
            ref, why = common.resolve_source(root, part, sources)
            if ref is None:
                unresolved.append({"insight": r["id"], "source": part, "why": why})
                continue
            if part not in by_text:
                eid = "E-%d" % nxt
                nxt += 1
                by_text[part] = eid
                rows.append({"ID": eid, "Evidence": part, "Source": ref, "Type": _type(ref), "Captured": _captured(root, ref),
                             "Notes": "Migrated %s from the Evidence cell of %s" % (datetime.date.today().isoformat(), r["id"])})
            elif by_text[part] not in existing:
                row = next(x for x in rows if x["ID"] == by_text[part])
                if r["id"] not in row["Notes"]:
                    row["Notes"] += ", " + r["id"]
            if by_text[part] not in eids:
                eids.append(by_text[part])
        if eids:
            cells[r["id"]] = ", ".join(eids)
    return rows, cells, unresolved


def apply_migration(root, rows, cells):
    ep = os.path.join(root, common.EVIDENCE)
    body = common.read(ep) or EVIDENCE_HEAD
    body = body.rstrip("\n") + "\n" + "".join("| %s |\n" % " | ".join(r[k] for k in ("ID", "Evidence", "Source", "Type", "Captured", "Notes")) for r in rows)
    with open(ep, "w") as f:
        f.write(body)
    ip = os.path.join(root, common.INSIGHTS)
    lines = common.read(ip).split("\n")
    header = None
    for i, l in enumerate(lines):
        if not l.startswith("|"):
            header = None if not l.strip() else header
            continue
        c = [x.strip() for x in l.strip().strip("|").split("|")]
        if header is None:
            header = [x.lower() for x in c]
            continue
        if "evidence" in header and c and c[0] in cells:
            c[header.index("evidence")] = cells[c[0]]
            lines[i] = "| " + " | ".join(c) + " |"
    with open(ip, "w") as f:
        f.write("\n".join(lines))


def cmd_migrate(root, a):
    rows, cells, unresolved = migrate(root)
    if a.apply:
        apply_migration(root, rows, cells)
    print(json.dumps({"applied" if a.apply else "proposed": {"evidence_rows": rows, "insight_cells": cells},
                      "unresolved": unresolved}, indent=1))


def _emit(x):
    print(json.dumps(x, indent=1, ensure_ascii=False, default=str))


def _sdk(fn, *a, **kw):
    """Run an SDK action; a refused precondition prints the structured payload on stderr and exits 2."""
    import sdk
    try:
        _emit(fn(*a, **kw))
        return 0
    except sdk.Refused as e:
        sys.stderr.write(json.dumps(e.payload, ensure_ascii=False) + "\n")
        return 2
    except sdk.PostconditionFailed as e:
        sys.stderr.write("postcondition failed: %s\n" % e)
        return 3


def cmd_sdk(root, a):
    import sdk
    c = a.cmd
    if c == "claims-for":
        return _emit([{"id": n["id"], "type": n["type"], "text": n["text"], "source": n["source_uri"]} for n in sdk.claims_for(root, " ".join(a.text))])
    if c == "evidence-chain":
        return _sdk(sdk.evidence_chain, root, a.claim)
    if c == "constraints-on":
        return _emit([{"id": n["id"], "text": n["text"], "source": n["source_uri"]} for n in sdk.constraints_on(root, " ".join(a.text))])
    if c == "decisions-about":
        return _emit([{"id": n["id"], "title": n["label"], "superseded_by": n.get("superseded_by"), "source": n["source_uri"]}
                      for n in sdk.decisions_about(root, " ".join(a.text))])
    if c == "search":
        return _emit([{"id": r["node"]["id"], "type": r["node"]["type"], "text": r["node"]["text"][:200], "source": r["node"]["source_uri"],
                       "related": ["%s -%s-> %s" % (e["subject"], e["predicate"], e["object"]) for e in r["edges"][:6]]}
                      for r in sdk.search(root, " ".join(a.text))])
    if c == "coverage":
        return _emit(sdk.evidence_coverage(root))
    if c == "pov":
        return _emit(sdk.pov_calls(root))
    if c == "add-evidence":
        return _sdk(sdk.add_evidence, root, a.evidence, a.source, a.type, a.captured, a.notes, why=a.why)
    if c == "link-claim-evidence":
        return _sdk(sdk.link_claim_evidence, root, a.claim, a.evidence, a.confidence, why=a.why)
    if c == "classify-field":
        return _sdk(sdk.classify_field, root, a.file, a.key, a.concept, why=a.why)
    if c == "add-pov":
        return _sdk(sdk.add_pov, root, a.insight, a.owner, a.why_pov, a.revisit)


def cmd_ledger(root, a):
    import audit
    import gate
    if a.verify:
        w = gate.verify_ledger(root)
        print("\n".join(w) if w else "Ledger append-only check passed.")
        return 1 if w else 0
    out = audit.export(root, a.export, a.since)
    if a.out:
        with open(a.out, "w") as f:
            f.write(out)
        print("Wrote %s" % a.out)
    else:
        sys.stdout.write(out)


def cmd_pack(root, a):
    import packs
    if a.cmd == "new-pack":
        try:
            dst, errs = packs.new_pack(root, a.name, a.src)
        except ValueError as e:
            print(e)
            return 2
        print("Created %s" % os.path.relpath(dst, root))
    else:
        errs = packs.validate(root, a.name)
    print("Valid." if not errs else "Errors:\n- " + "\n- ".join(errs))
    return 1 if errs else 0


def cmd_learn(root, a):
    import learnings as L
    try:
        if a.action == "seed":
            return _emit({"drafted": L.seed(root)})
        if a.action == "list":
            return _emit([{"id": x["id"], "status": x["status"], "problem": x["problem"]["statement"], "fix": x["resolution"]["fix"],
                           "why": x["reasoning"].get("why") or "(reasoning missing)", "scope": x.get("scope")}
                          for x in __import__("sdk").learnings(root) if not a.status or x["status"] == a.status])
        if a.action == "answer":
            fields = {k: getattr(a, k) for k in ("why", "scope", "fix") if getattr(a, k)}
            for k in ("prevention", "foresight", "autoresolve"):
                if getattr(a, k):
                    fields[k] = json.loads(getattr(a, k))
            if a.options:
                fields["options_considered"] = a.options
            if a.constraints:
                fields["constraints"] = a.constraints
            return _emit(L.update(root, a.id, a.by, **fields))
        if a.action == "approve":
            return _emit(L.approve(root, a.id, a.by))
        if a.action == "reject":
            return _emit(L.reject(root, a.id, a.by, a.why or ""))
        if a.action == "alerts":
            return _emit(L.foresight_alerts(root))
        if a.action == "autoresolve":
            applied, suggested = L.autoresolve(root, a.file, a.id)
            return _emit({"applied": applied, "suggested": suggested})
        if a.action == "export-generic":
            path, n, leaks = L.export_generic(root)
            _emit({"file": path, "learnings": n, "confidential_terms_found": leaks})
            return 1 if leaks else 0
    except ValueError as e:
        sys.stderr.write(str(e) + "\n")
        return 2


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=None)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("ingest")
    c = sub.add_parser("check"); c.add_argument("--json", action="store_true"); c.add_argument("--limit", type=int, default=40)
    q = sub.add_parser("query"); q.add_argument("text", nargs="+"); q.add_argument("--limit", type=int, default=5)
    f = sub.add_parser("fields"); f.add_argument("--screen")
    m = sub.add_parser("migrate-evidence"); m.add_argument("--apply", action="store_true")
    for name in ("claims-for", "constraints-on", "decisions-about", "search"):
        sub.add_parser(name).add_argument("text", nargs="+")
    sub.add_parser("evidence-chain").add_argument("claim")
    sub.add_parser("coverage")
    sub.add_parser("concepts").add_argument("text", nargs="+")
    x = sub.add_parser("about"); x.add_argument("concept", nargs="+"); x.add_argument("--limit", type=int, default=50)
    sub.add_parser("context").add_argument("text", nargs="+")
    sub.add_parser("pov")
    x = sub.add_parser("add-evidence"); x.add_argument("evidence"); x.add_argument("source"); x.add_argument("--type", default="")
    x.add_argument("--captured"); x.add_argument("--notes", default=""); x.add_argument("--why")
    x = sub.add_parser("link-claim-evidence"); x.add_argument("claim"); x.add_argument("evidence", nargs="+"); x.add_argument("--confidence"); x.add_argument("--why")
    x = sub.add_parser("classify-field"); x.add_argument("file"); x.add_argument("key"); x.add_argument("--concept"); x.add_argument("--why")
    x = sub.add_parser("add-pov"); x.add_argument("insight"); x.add_argument("--owner", required=True)
    x.add_argument("--why", dest="why_pov", required=True); x.add_argument("--revisit")
    x = sub.add_parser("ledger"); x.add_argument("--export", choices=["jsonl", "csv", "md"], default="md"); x.add_argument("--since")
    x.add_argument("--out"); x.add_argument("--verify", action="store_true")
    x = sub.add_parser("new-pack"); x.add_argument("name"); x.add_argument("--from", dest="src", default="_template")
    sub.add_parser("validate-pack").add_argument("name")
    x = sub.add_parser("discernment"); x.add_argument("--validate", action="store_true"); x.add_argument("--lens")
    x = sub.add_parser("learnings")
    x.add_argument("action", choices=["seed", "list", "answer", "approve", "reject", "alerts", "autoresolve", "export-generic"])
    x.add_argument("id", nargs="?"); x.add_argument("--by"); x.add_argument("--why"); x.add_argument("--scope", choices=["project", "generic"])
    x.add_argument("--fix"); x.add_argument("--options", nargs="*"); x.add_argument("--constraints", nargs="*")
    x.add_argument("--prevention"); x.add_argument("--foresight"); x.add_argument("--autoresolve"); x.add_argument("--file")
    x.add_argument("--status")
    a = ap.parse_args(argv)
    root = common.root_dir(a.root)
    table = {"ingest": cmd_ingest, "check": cmd_check, "query": cmd_query, "fields": cmd_fields, "migrate-evidence": cmd_migrate,
             "ledger": cmd_ledger, "new-pack": cmd_pack, "validate-pack": cmd_pack, "learnings": cmd_learn,
             "concepts": cmd_concepts, "about": cmd_about, "context": cmd_context,
             "discernment": lambda r, a: __import__("discernment").main(r, a)}
    return table.get(a.cmd, cmd_sdk)(root, a) or 0


if __name__ == "__main__":
    sys.exit(main())
