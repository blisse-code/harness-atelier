"""Provenance audit: the ledger as JSONL, CSV or a Markdown report grouped by claim, decision and tool call,
with the reasoning next to each entry (for regulated client reviews)."""
import csv
import io
import json

import gate
import sdk

COLS = ["at", "type", "gate", "event", "action", "decision", "rule_ids", "file", "subject", "owned_by", "session_id", "why", "reasoning_missing"]


def entries(root, since=None):
    out = [e for e in sdk.read_ledger(root) if not since or (e.get("at") or "") >= since]
    for e in out:
        v = (e.get("violations") or [{}])[0]
        e["_subject"] = e.get("claim") or e.get("learning") or e.get("field") or v.get("subject") or e.get("file") or ""
        r = e.get("reasoning") or {}
        e["_why"] = r.get("why", "")
        e["_missing"] = bool(r) and r.get("missing", False)
    return out


def flat(e):
    return {"at": e.get("at", ""), "type": e.get("type", ""), "gate": e.get("gate", ""), "event": e.get("event", ""),
            "action": e.get("action", ""), "decision": e.get("decision", ""), "rule_ids": " ".join(e.get("rule_ids") or []),
            "file": e.get("file", ""), "subject": e["_subject"], "owned_by": " ".join(e.get("owned_by") or []) if isinstance(e.get("owned_by"), list) else e.get("owned_by", ""),
            "session_id": e.get("session_id", ""), "why": e["_why"], "reasoning_missing": "yes" if e["_missing"] else ""}


def export(root, fmt, since=None):
    es = entries(root, since)
    if fmt == "jsonl":
        return "".join(json.dumps({k: v for k, v in e.items() if not k.startswith("_")}, ensure_ascii=False, sort_keys=True) + "\n" for e in es)
    if fmt == "csv":
        buf = io.StringIO()
        w = csv.DictWriter(buf, fieldnames=COLS)
        w.writeheader()
        for e in es:
            w.writerow(flat(e))
        return buf.getvalue()
    groups = {"Claims and evidence": [], "Decisions": [], "Points of view": [], "Learnings": [], "Tool calls": []}
    for e in es:
        s = e["_subject"]
        key = ("Points of view" if e.get("type") == "pov" else "Learnings" if e.get("type") == "learning"
               else "Claims and evidence" if "insights.md" in s or "evidence.md" in s or s.startswith(("I-", "E-"))
               else "Decisions" if "decisions.md" in s else "Tool calls")
        groups[key].append(e)
    warn = gate.verify_ledger(root)
    md = ["# Provenance audit", "", "Ledger: `.harness/ledger.jsonl`, %d entries%s. Append-only check: %s." %
          (len(es), " since " + since if since else "", "passed" if not warn else "; ".join(warn)), ""]
    for g, items in groups.items():
        if not items:
            continue
        md += ["## %s (%d)" % (g, len(items)), "", "| When | What | Subject | Decision | Rules | Why | By |", "|---|---|---|---|---|---|---|"]
        for e in items:
            what = " ".join(x for x in (e.get("gate"), e.get("event") or e.get("action"), e.get("tool")) if x)
            why = e["_why"] or ("**reasoning missing**" if e["_missing"] else "")
            by = (e.get("reasoning") or {}).get("decided_by") or e.get("by") or e.get("agent", "")
            cell = lambda s: str(s).replace("|", "/").replace("\n", " ")[:200]
            md.append("| %s | %s | %s | %s | %s | %s | %s |" % (e.get("at", ""), cell(what), cell(e["_subject"]), e.get("decision", ""),
                                                             " ".join(e.get("rule_ids") or []), cell(why), cell(by)))
        md.append("")
    return "\n".join(md)
