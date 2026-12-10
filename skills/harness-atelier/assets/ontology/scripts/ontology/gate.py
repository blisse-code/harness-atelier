"""The live gates behind .claude/hooks/ontology_pre.py and ontology_post.py, and the append-only ledger.
run_pre / run_post take the hook's JSON input and return (exit_code, stdout, stderr)."""
import hashlib
import json
import os
from datetime import datetime, timezone

import common
import ingest
import kg as kgmod
import policy

SNAP_DIR = os.path.join(".harness", ".cache", "ontology-pre")
CONTEXT_FILES = [common.DECISIONS, common.EVIDENCE, common.INSIGHTS]


def governed(rel, root=None):
    if (rel in common.RECORD_FILES or common.is_deliverable(rel) or rel == learnings_register()
            or (rel.startswith(common.PROTOTYPES) and rel.endswith((".html", ".htm", ".js")))):
        return True
    if root:  # a learned prevention/foresight/autoresolve rule can watch any file
        import fnmatch
        import learnings
        for L in learnings.active(root):
            for b in (L.get("prevention"), L.get("foresight"), L.get("autoresolve")):
                if b and b.get("file_glob") and fnmatch.fnmatch(rel, b["file_glob"]):
                    return True
    return False


def learnings_register():
    import learnings
    return learnings.REGISTER


def target(data, root):
    """(rel, abs path) of the file a Write/Edit/MultiEdit touches, or (None, None)."""
    if data.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return None, None
    p = (data.get("tool_input") or {}).get("file_path") or ""
    if not p:
        return None, None
    ap = os.path.abspath(os.path.join(root, p))
    rel = os.path.relpath(ap, root).replace(os.sep, "/")
    return (None, None) if rel.startswith("..") else (rel, ap)


def apply_edit(old, ti, tool):
    """The file text after the tool runs."""
    if tool == "Write":
        return ti.get("content", "")
    edits = ti.get("edits") if tool == "MultiEdit" else [ti]
    text = old
    for e in edits or []:
        o, n = e.get("old_string", ""), e.get("new_string", "")
        text = text.replace(o, n) if e.get("replace_all") else text.replace(o, n, 1)
    return text


def _snap(root, rel):
    return os.path.join(root, SNAP_DIR, hashlib.sha1(rel.encode()).hexdigest()[:16] + ".txt")


def now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def line_hash(line):
    return hashlib.sha256(line.rstrip("\n").encode("utf-8")).hexdigest()[:16]


def ledger(root, entry):
    """Append one entry. Each entry carries `prev`, the hash of the line before it, so an edited or deleted
    earlier line shows up in verify_ledger (a union merge keeps both sides, so `prev` may point to any earlier line)."""
    p = os.path.join(root, common.LEDGER)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    last = ""
    if os.path.exists(p):
        with open(p, "rb") as f:
            lines = f.read().decode("utf-8", "replace").rstrip("\n").split("\n")
        last = lines[-1] if lines and lines[-1] else ""
    entry = dict(entry, prev=line_hash(last) if last else "")
    with open(p, "a") as f:
        f.write(json.dumps(entry, ensure_ascii=False, sort_keys=True) + "\n")


def verify_ledger(root):
    """Warnings for ledger lines that changed or vanished after a later line chained to them."""
    p = os.path.join(root, common.LEDGER)
    if not os.path.exists(p):
        return []
    lines = [l for l in common.read(p).split("\n") if l.strip()]
    seen, out = set(), []
    for i, l in enumerate(lines, 1):
        try:
            prev = json.loads(l).get("prev", "")
        except ValueError:
            out.append("ledger line %d is not JSON" % i)
            prev = ""
        if prev and prev not in seen:
            out.append("ledger line %d chains to an earlier line that changed or was removed (append-only broken)" % i)
        seen.add(line_hash(l))
    return out


def _entry(gate, data, rel, blocks, warns, owners=()):
    e = {"at": now(), "gate": gate, "tool": data.get("tool_name"), "file": rel, "session_id": data.get("session_id", ""),
         "agent": "agent:claude", "created_by": "claude", "decision": "block" if blocks else "warn" if warns else "allow",
         "rule_ids": sorted({v["rule_id"] for v in blocks + warns}), "violations": blocks + warns,
         "type": "pov" if any(v["rule_id"] == "R-CORE-006" for v in blocks + warns) else "gate"}
    if owners:
        e["owned_by"] = sorted(set(owners))
    if blocks + warns or e["type"] == "pov":
        import reasoning
        e["reasoning"] = reasoning.from_transcript(data.get("transcript_path"), data.get("session_id", ""),
                                                   sources=sorted({v["subject"] for v in blocks + warns}))
    return e


def _warn_text(warns):
    head = "Ontology guardrail notes (logged, not blocking):"
    if any(v["rule_id"] == "R-CORE-006" for v in warns):
        head = "Ontology alert: logged as a person's point of view, not evidence (R-CORE-006). Other notes, if any, follow:"
    return head + "\n" + "\n".join(json.dumps(v, ensure_ascii=False) for v in warns)


def session(data, root):
    return {"login": common.session_user(root), "prompt": common.last_prompt(root, data.get("session_id"))}


def _judge(root, onto, rel, old, new, ctx, data):
    import learnings
    raw = policy.check_write(root, onto, rel, old, new, ctx, session(data, root)) + learnings.check_write(root, rel, old, new)
    owners = [v["_owner"] for v in raw if v.get("_owner")]
    blocks, warns = policy.split(root, onto, raw)
    return blocks, warns, owners


def run_pre(data, root):
    rel, ap = target(data, root)
    if not rel or not common.config(root)["enabled"] or not governed(rel, root):
        return 0, "", ""
    onto = common.ontology(root)
    old = common.read(ap)
    new = apply_edit(old, data.get("tool_input") or {}, data.get("tool_name"))
    sp = _snap(root, rel)
    os.makedirs(os.path.dirname(sp), exist_ok=True)
    with open(sp, "w") as f:
        f.write(old)
    blocks, warns, owners = _judge(root, onto, rel, old, new, None, data)
    ledger(root, _entry("pre", data, rel, blocks, warns, owners))
    if blocks:
        return 2, "", "\n".join(json.dumps(v, ensure_ascii=False) for v in blocks)
    if warns:
        return 0, json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": _warn_text(warns)}}), ""
    return 0, "", ""


def run_post(data, root):
    rel, ap = target(data, root)
    if not rel or not common.config(root)["enabled"] or not governed(rel, root):
        return 0, "", ""
    onto = common.ontology(root)
    new = common.read(ap)
    sp = _snap(root, rel)
    if os.path.exists(sp):
        old = common.read(sp)
        os.remove(sp)
    else:  # no pre snapshot: undo the edit on the new text (Write without one = treat every row as new)
        ti = data.get("tool_input") or {}
        edits = ti.get("edits") if data.get("tool_name") == "MultiEdit" else [ti]
        old = new if data.get("tool_name") != "Write" else ""
        for e in reversed(edits or []):
            old = old.replace(e.get("new_string", ""), e.get("old_string", ""), 1)
    ctx = None
    if rel in common.RECORD_FILES:
        k = kgmod.KG(os.path.join(root, common.STORE))
        try:
            sid = data.get("session_id", "")
            ingest.refresh(root, k, [r for r in CONTEXT_FILES + ingest.graph_files(root)[-1:] if r != rel], session=sid)
            ingest.ingest_paths(root, [rel], k, agent="agent:claude", session=sid)
            ctx = policy.Context.from_kg(k)
        finally:
            k.close()
    blocks, warns, owners = _judge(root, onto, rel, old, new, ctx, data)
    # post re-judges the same change: the session-owner check already ran before the write
    blocks = [b for b in blocks if not (b["rule_id"] == "R-CORE-006" and "not running this session" in b["found"])]
    ledger(root, _entry("post", data, rel, blocks, warns, owners))
    warns = [w for w in warns if w["rule_id"] != "R-CORE-006" and not w["rule_id"].startswith("L-")]  # pre already said these
    notes = learning_notes(root, rel, old, new, data)
    if blocks:
        reason = "\n".join(json.dumps(v, ensure_ascii=False) for v in blocks)
        return 0, json.dumps({"decision": "block", "reason": reason}), ""
    if warns or notes:
        text = "\n\n".join(x for x in [_warn_text(warns) if warns else "", notes] if x)
        return 0, json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": text}}), ""
    return 0, "", ""


def learning_notes(root, rel, old, new, data):
    """After a write: apply person-approved safe fixes, offer unsafe ones, and draft learnings from resolutions."""
    import learnings
    out = []
    applied, suggested = learnings.autoresolve(root, rel)
    for a in applied:
        out.append("Learning %s fixed a known problem in %s automatically (logged). Re-read the file before editing it again." % (a["learning"], rel))
    for s in suggested:
        out.append("Learning %s suggests a known fix in %s (not applied; ask a person): %s" % (s["learning"], rel, s["suggestion"]))
    for lid in learnings.capture_write(root, rel, old, new, data):
        L = learnings.get(root, lid)
        res = (L.get("resolution") or {}).get("resolver") or "the person who resolved it"
        qs = "; ".join("%s (%s)" % (q["q"], " / ".join(q["options"])) for q in L["questions"])
        out.append("Draft learning %s proposed from this resolution (learnings/drafts.jsonl). Ask %s, as multiple choice: %s. "
                   "Record answers with `cli.py learnings answer %s --by <login> ...`; it becomes active only when %s or the lead "
                   "approves it. Don't fill in reasoning they didn't give." % (lid, res, qs, lid, res))
    return "\n".join(out)


def log_error(root, where):
    import traceback
    try:
        p = os.path.join(root, common.ERRLOG)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "a") as f:
            f.write("%s %s\n%s\n" % (datetime.now(timezone.utc).isoformat(), where, traceback.format_exc()))
    except Exception:
        pass
