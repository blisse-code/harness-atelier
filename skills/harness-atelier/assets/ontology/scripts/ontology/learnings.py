"""Learnings: every problem a person resolves becomes a Learning (Problem -resolvedBy-> Resolution -yields-> Learning)
with three bindings: prevention (a deterministic check that blocks a repeat), foresight (a signal that warns before
it happens) and autoresolve (a safe, person-approved fix applied with pre/postconditions, or a suggestion).

Drafts live in learnings/drafts.jsonl; only a person (the resolver or the lead) makes one active
(learnings/active.jsonl). Reasoning is never invented: it comes from the person's words or Claude's
visible text, or stays empty and is flagged missing."""
import fnmatch
import json
import os
import re

import common
import reasoning

DRAFTS = "learnings/drafts.jsonl"
ACTIVE = "learnings/active.jsonl"
GENERIC = "learnings/generic-export.jsonl"
REGISTER = "docs/evolution.md"  # the failure register: a row moving to "fixed" is a resolution

QUESTIONS = [
    {"field": "why", "q": "Why did this fix win over the alternatives?",
     "options": ["It removes the cause, not the symptom", "It was the quickest safe fix", "A rule, the client or the lead required it", "Other (say)"]},
    {"field": "scope", "q": "Could this happen on other projects?", "options": ["Yes: generic", "No: this project only"]},
    {"field": "prevention", "q": "Can a check stop it recurring?",
     "options": ["Yes: a pattern in a file can be blocked", "An existing check already covers it", "No: it needs judgement"]},
    {"field": "autoresolve", "q": "Is the fix safe to apply automatically?",
     "options": ["Yes: always the same edit", "Suggest it to a person", "No"]},
]


def _p(root, rel):
    return os.path.join(root, rel)


def _read(root, rel):
    out = []
    for l in common.read(_p(root, rel)).splitlines():
        try:
            out.append(json.loads(l))
        except ValueError:
            pass
    return out


def _write(root, rel, items):
    os.makedirs(os.path.dirname(_p(root, rel)), exist_ok=True)
    with open(_p(root, rel), "w") as f:
        f.write("".join(json.dumps(x, ensure_ascii=False, sort_keys=True) + "\n" for x in items))


def load(root):
    return _read(root, DRAFTS) + _read(root, ACTIVE)


def active(root):
    """Learnings whose bindings are on: confirmed by a person here, or inherited from a master (seed-active)."""
    inherit(root)
    return [x for x in _read(root, ACTIVE) if x.get("status") in ("active", "seed-active")]


def inherit(root):
    """First run of a project copied from a master: the master's generic export becomes active.jsonl, so its
    prevention, foresight and autoresolve bindings are on from day one. A master never inherits from itself."""
    if common.harness_config(root).get("role") == "master" or os.path.exists(_p(root, ACTIVE)) or not os.path.exists(_p(root, GENERIC)):
        return []
    items = [dict(x, status="seed-active") for x in _read(root, GENERIC)]
    if items:
        _write(root, ACTIVE, items)
        _log(root, "inherited", ",".join(x["id"] for x in items), reasoning.block(why="Inherited from the master's generic learnings at first run.",
                                                                                   origin="inheritance"), file=GENERIC)
    return items


def get(root, lid):
    return next((x for x in load(root) if x.get("id") == lid), None)


def _next_id(root):
    return "L-%d" % (max([int(x["id"][2:]) for x in load(root) if re.match(r"L-\d+$", x.get("id", ""))] + [0]) + 1)


def _log(root, event, lid, reasoning_block=None, **kw):
    import gate
    gate.ledger(root, dict({"at": gate.now(), "gate": "learnings", "type": "learning", "event": event, "learning": lid,
                            "decision": "allow", "reasoning": reasoning_block or reasoning.block()}, **kw))


def propose(root, statement, fix, derived_from, signal="", context=None, why_block=None, resolver="", source="capture"):
    """A draft Learning, unless one already derives from the same record. Returns the id or None."""
    key = sorted(derived_from)
    if any(sorted(x.get("derivedFrom", [])) == key for x in load(root)):
        return None
    lid = _next_id(root)
    rb = why_block or reasoning.block()
    item = {"id": lid, "status": "draft", "source": source,
            "problem": {"statement": statement.strip()[:400], "signal": signal.strip()[:300]},
            "resolution": {"fix": (fix or "").strip()[:400], "resolver": resolver},
            "context": dict({"project": os.path.basename(os.path.abspath(root))}, **(context or {})),
            "reasoning": rb, "scope": "", "prevention": None, "foresight": None, "autoresolve": {"mode": "none"},
            "derivedFrom": key, "questions": QUESTIONS, "created_by": "claude", "created_at": _now()}
    _write(root, DRAFTS, _read(root, DRAFTS) + [item])
    _log(root, "drafted", lid, rb, derivedFrom=key)
    return lid


def _now():
    import gate
    return gate.now()


def _person_ok(root, by, item):
    """Only a person activates or answers: the resolver, or the project lead."""
    who = common.person(root, by)
    if not who:
        raise ValueError("'%s' is not a person on the team in harness.config.json; a learning is confirmed by a person, never by Claude." % by)
    res = common.person(root, (item.get("resolution") or {}).get("resolver", ""))
    if who["login"] not in common.leads(root) and (not res or res["login"] != who["login"]):
        raise ValueError("Only the resolver or the lead confirms %s." % item["id"])
    return who


def update(root, lid, by, **fields):
    """Record a person's answers (multiple-choice or their own words) and bindings on a draft."""
    items = _read(root, DRAFTS)
    item = next((x for x in items if x["id"] == lid), None)
    if not item:
        raise ValueError("%s is not a draft." % lid)
    who = _person_ok(root, by, item)
    r = item["reasoning"]
    for k in ("why", "options_considered", "constraints", "considerations"):
        if fields.get(k):
            r[k] = fields[k]
    if fields.get("why"):
        r.update(missing=False, decided_by=who["login"], origin="person_answer")
    for k in ("scope", "prevention", "foresight", "autoresolve", "fix"):
        if fields.get(k) is not None:
            if k == "fix":
                item["resolution"]["fix"] = fields[k]
            else:
                item[k] = fields[k]
    if (item.get("autoresolve") or {}).get("mode") == "safe":
        item["autoresolve"]["approved_by"] = who["login"]  # only a person marks a fix safe to apply automatically
    _write(root, DRAFTS, items)
    _log(root, "answered", lid, r, by=who["login"])
    return item


def approve(root, lid, by):
    items = _read(root, DRAFTS)
    item = next((x for x in items if x["id"] == lid), None)
    if not item:
        raise ValueError("%s is not a draft." % lid)
    who = _person_ok(root, by, item)
    item.update(status="active", approved_by=who["login"], approved_at=_now())
    if item.get("prevention") and not item["prevention"].get("rule_id"):
        item["prevention"]["rule_id"] = lid
    if (item.get("autoresolve") or {}).get("mode") == "safe":
        item["autoresolve"]["approved_by"] = who["login"]  # the person approving it is the one marking it safe
    _write(root, DRAFTS, [x for x in items if x["id"] != lid])
    _write(root, ACTIVE, _read(root, ACTIVE) + [item])
    _log(root, "approved", lid, item["reasoning"], by=who["login"])
    return item


def reject(root, lid, by, note=""):
    items = _read(root, DRAFTS)
    item = next((x for x in items if x["id"] == lid), None)
    if not item:
        raise ValueError("%s is not a draft." % lid)
    who = _person_ok(root, by, item)
    item.update(status="rejected", rejected_by=who["login"])
    _write(root, DRAFTS, items)
    _log(root, "rejected", lid, reasoning.from_text(note, who["login"], "person_note"), by=who["login"])
    return item


# ------------------------------------------------------------------ use: prevention, foresight, autoresolve

def _matches(rel, glob):
    return bool(glob) and fnmatch.fnmatch(rel, glob)


def _added(old, new):
    o = set(old.splitlines())
    return [l for l in new.splitlines() if l not in o]


def check_write(root, rel, old, new):
    """Gate payloads for a write: prevention blocks (unless a person-approved safe autoresolve will fix it after the
    write) and foresight warnings ('Seen before')."""
    import policy
    out = []
    added = "\n".join(_added(old, new))
    for L in active(root):
        pv, fs, ar = L.get("prevention") or {}, L.get("foresight") or {}, L.get("autoresolve") or {}
        seen = "Seen before (%s): %s Fixed by: %s%s" % (L["id"], L["problem"]["statement"], L["resolution"]["fix"],
                                                       (" Because: " + L["reasoning"]["why"]) if L["reasoning"].get("why") else "")
        if pv.get("pattern") and _matches(rel, pv.get("file_glob")) and re.search(pv["pattern"], added, re.M):
            if ar.get("mode") == "safe" and ar.get("approved_by"):
                continue
            out.append(dict(policy.payload(pv.get("rule_id") or L["id"], rel, pv.get("message") or "the learned fix holds",
                                           "the write repeats %s" % L["problem"]["statement"][:160], seen), _mode="block"))
        elif fs.get("pattern") and _matches(rel, fs.get("file_glob")) and re.search(fs["pattern"], added, re.M):
            out.append(dict(policy.payload(L["id"], rel, fs.get("message") or "foresight signal", "signal matched: %s" % fs["pattern"], seen),
                            _mode="warn"))
    return out


def foresight_alerts(root):
    """Current-state signals: each active learning whose foresight pattern matches a file now (for harness check
    and the dashboard's Needs attention)."""
    import glob as g
    out = []
    for L in active(root):
        fs = L.get("foresight") or {}
        if not fs.get("pattern") or not fs.get("file_glob"):
            continue
        for p in sorted(g.glob(_p(root, fs["file_glob"]), recursive=True))[:200]:
            rel = os.path.relpath(p, root).replace(os.sep, "/")
            if re.search(fs["pattern"], common.read(p), re.M):
                out.append({"learning": L["id"], "file": rel, "message": fs.get("message") or L["problem"]["statement"],
                            "fix": L["resolution"]["fix"]})
    return out


def autoresolve(root, rel, lid=None):
    """Apply each person-approved safe fix whose pattern is in `rel` (precondition: active, mode safe, approved_by a
    person; postcondition: the pattern is gone). Unsafe learnings return a suggestion only. Every run is logged."""
    applied, suggested = [], []
    path = _p(root, rel)
    for L in active(root):
        ar = L.get("autoresolve") or {}
        if lid and L["id"] != lid or not ar.get("find") or not _matches(rel, ar.get("file_glob")):
            continue
        text = common.read(path)
        if not re.search(ar["find"], text, re.M):
            continue
        if ar.get("mode") != "safe" or not common.person(root, ar.get("approved_by", "")):
            suggested.append({"learning": L["id"], "file": rel, "suggestion": L["resolution"]["fix"],
                              "edit": {"find": ar["find"], "replace": ar.get("replace", "")}})
            _log(root, "suggested", L["id"], L["reasoning"], file=rel)
            continue
        new = re.sub(ar["find"], ar.get("replace", ""), text, flags=re.M)
        if re.search(ar["find"], new, re.M):
            continue  # postcondition would fail: leave the file untouched
        with open(path, "w") as f:
            f.write(new)
        applied.append({"learning": L["id"], "file": rel})
        _log(root, "autoresolved", L["id"], L["reasoning"], file=rel, approved_by=ar.get("approved_by"))
    return applied, suggested


# ------------------------------------------------------------------ capture at resolution time

RESOLVED_RE = re.compile(r"(?i)^(resolved|fixed|done|closed)\b")


def capture_write(root, rel, old, new, data=None):
    """Drafts from a write that resolves something: a feedback row moving to resolved with a Resolution, or a
    failure-register row moving to fixed with its fix. Returns the new draft ids."""
    data = data or {}
    out = []
    spec = {common.FEEDBACK: (["id", "feedback", "status"], "feedback", "resolution"),
            REGISTER: (["id", "what went wrong", "status"], "what went wrong", "fix (rail, memory or check)")}.get(rel)
    if not spec:
        return out
    must, what, fix_col = spec
    before = {r.get("id"): r for r in common.table(old, must)}
    me = common.session_user(root)
    for r in common.table(new, must):
        b = before.get(r.get("id")) or {}
        fix = r.get(fix_col, "").strip()
        if RESOLVED_RE.match(r.get("status", "")) and not RESOLVED_RE.match(b.get("status", "")) and fix and not fix.startswith("[[ASK"):
            rb = reasoning.from_text("", me, "record_comment", [r["id"]], {"session_id": data.get("session_id", "")})
            lid = propose(root, r.get(what) or r["id"], fix, [rel + "#" + r["id"]],
                          context={"artifact": rel, "from": r.get("from", "")}, why_block=rb, resolver=me)
            out += [lid] if lid else []
    return out


def seed(root):
    """Draft learnings from problems already fixed in the failure register (docs/evolution.md). Nothing is activated."""
    out = []
    for r in common.table(common.read(_p(root, REGISTER)), ["id", "what went wrong", "status"]):
        fix = r.get("fix (rail, memory or check)", "")
        if not RESOLVED_RE.match(r.get("status", "")) or not fix or fix.startswith("[[ASK"):
            continue
        lid = propose(root, r["what went wrong"], fix, [REGISTER + "#" + r["id"]], signal="failure register",
                      context={"artifact": REGISTER}, why_block=reasoning.block(sources=[REGISTER]), source="seed:register")
        out += [lid] if lid else []
    return out


# ------------------------------------------------------------------ master inheritance (export only)

FIGURE_RE = re.compile(r"(?i)(?:[$\u20ac\u00a3\u00a5\u20b9]|\b(?:USD|EUR|GBP|AUD|CAD|SGD|MYR|INR|JPY|RM)\b)\s?\d[\d,.]*|\b\d[\d,.]*\s?(?:%|k\b)")
TERM_FILES = [".harness/confidential.txt", ".harness/confidential.local.txt"]


def terms(root):
    """(term, pattern) from the harness's confidential lists, same syntax as the guard: plain words match whole and
    case-insensitive, CS: case-sensitive, RE: a regex."""
    out = []
    for rel in TERM_FILES:
        for raw in common.read(_p(root, rel)).splitlines():
            t = raw.strip()
            if not t or t.startswith("#"):
                continue
            if t.startswith("RE:"):
                out.append((t, re.compile(t[3:])))
            elif t.startswith("CS:"):
                out.append((t, re.compile(r"\b%s\b" % re.escape(t[3:]))))
            else:
                out.append((t, re.compile(r"\b%s\b" % re.escape(t), re.I)))
    return out


def strip_text(root, s):
    names = []
    for r in common.roster(root):
        names += [r["name"], r["login"]] + r["name"].split()
    cfg = common.harness_config(root)
    names += [cfg.get("owner", ""), cfg.get("harness_name", "")]
    for _, pat in terms(root):
        s = pat.sub("[redacted]", s)
    for t in sorted(set(x for x in names if x and len(x) > 1), key=len, reverse=True):
        s = re.sub(r"\b%s\b" % re.escape(t), "[redacted]", s, flags=re.I)
    return FIGURE_RE.sub("[figure]", s)


def export_generic(root):
    """Active learnings with scope 'generic', stripped of client names, people and figures, in the shape a harness
    generated from the master would seed as active at first run. Then checked with the same term lists as the
    write guard. Returns (path, count, leaks)."""
    out = []
    for L in active(root):
        if L.get("scope") != "generic":
            continue
        g = json.loads(strip_text(root, json.dumps(L, ensure_ascii=False)))
        for k in ("derivedFrom", "context", "approved_by", "approved_at"):
            g.pop(k, None)
        g["reasoning"].update(decided_by="", transcript_ref={}, sources=[])
        g["resolution"]["resolver"] = ""
        g.update(id="G-" + L["id"][2:], status="seed-active", origin="exported from a project harness")
        out.append(g)
    _write(root, GENERIC, out)
    return GENERIC, len(out), leaks(root, common.read(_p(root, GENERIC)))


def leaks(root, text):
    """The confidential terms (the same lists the write guard and commit hook use) found in text."""
    return [t for t, pat in terms(root) if pat.search(text)]
