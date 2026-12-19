"""Discernment rules R-CORE-008 to 011, the means-of-knowledge (pramana) weighting of evidence, the solution and
path classes, discernment metrics and the lens graph integrity check. Generic: no client terms, reads its scheme
from ontologies/core/discernment.jsonld. Why each piece exists and what was left out: the skill's references/ontology.md,
"Discernment layer"."""
import datetime
import json
import os
import re

import common
import ingest
import policy

SCHEME = os.path.join("ontologies", "core", "discernment.jsonld")
N_RE = re.compile(r"\(n\s*=\s*(\d+)\)")
# Any record ID that can name the durable fix: T12, T-12, D4, C3, I-7 (records/tasks.md, docs/decisions.md, records/changes.md)
ID_RE = re.compile(r"\b[A-Z]{1,3}-?\d+\b")
INTERIM_RE = re.compile(r"(?i)\b(workarounds?|work-around|quick[- ]fix(?:es)?|stop-?gaps?|band-?aids?|hacks?|hacky|"
                        r"temporary (?:fix|solution|workaround|measure|patch)|temporarily|for now|interim (?:fix|solution))\b")
FOLLOW_RE = re.compile(r"(?i)\b(until|revisit|replaced? (?:by|with|when)|durable fix|long-term fix|follow-up|proper fix)\b"
                       r"[^|]{0,80}?\d{4}-\d{2}-\d{2}")
ABSENCE_RE = re.compile(r"(?i)(^|[.;:]\s+)(no|none of|nobody|no one|only)\b|\bnot found\b|\bnone of\b|\bno (?:study|source|evidence|legal basis)\b")
SCOPE_RE = re.compile(r"(?i)\bof (?:the )?\d+\b|\bacross \d+\b|\b\d+ (?:competitors?|providers?|products?|sites?|journeys?|sources?|studies)\b|"
                      r"\bsearched\b|\baudited\b|\bin (?:the|our) (?:audit|search|sample)\b")


def load(root):
    return common.load_json(os.path.join(root, SCHEME), {}) or {}


def pramana_of(ev, method="", scheme=None):
    """(pramana id, weight) for one evidence row: an explicit 'pramana:<id>' tag in Type or Notes wins, then the Type
    wording, then the citing claim's Method; otherwise unknown (scheme's unknown_weight). Testimony counts as primary
    only when the speaker owns the fact (see _owned)."""
    pid, w = _pramana_of(ev, method, scheme or {})
    return _owned(ev, pid, w, scheme or {})


def _owned(ev, pid, w, scheme):
    """A stakeholder speaking about users is testimony about others: primary drops to the scheme's downgrade
    (secondary, 0.5). Marked in Type or Notes ('about:others', 'stakeholder', 'on behalf of'); 'about:own' keeps it.
    A 1.0 scheme has no 'ownership' block, so nothing changes there."""
    p = next((x for x in scheme.get("pramanas", []) if x["@id"] == pid), {})
    own = p.get("ownership")
    if not own:
        return pid, w
    text = ("%s %s" % (ev.get("type", ""), ev.get("notes", ""))).lower()
    if any(t in text for t in own.get("own_terms", [])) or not any(re.search(r"\b%s\b" % re.escape(t), text)
                                                                     for t in own.get("others_terms", [])):
        return pid, w
    to = next((x for x in scheme.get("pramanas", []) if x["@id"] == own.get("downgrade_to")), None)
    return (to["@id"], to["weight"]) if to else (pid, w)


def _pramana_of(ev, method, scheme):
    pr = scheme.get("pramanas", [])
    tag = re.search(r"pramana:([\w-]+)", "%s %s" % (ev.get("type", ""), ev.get("notes", "")))
    if tag:
        for p in pr:
            if p["@id"] == "pramana:" + tag.group(1):
                return p["@id"], p["weight"]
    typ = (ev.get("type") or "").lower()
    order = [p for p in pr if p["@id"] == "pramana:none"] + [p for p in pr if p["@id"] != "pramana:none"]
    for p in order:  # "not evidence" first: a brief cited as evidence must never read as an observation
        if any(re.search(r"\b%s\b" % re.escape(t), typ) for t in p.get("type_terms", [])):
            return p["@id"], p["weight"]
    m = (method or "").strip().lower()
    for p in pr:
        if m and m in p.get("methods", []):
            return p["@id"], p["weight"]
    return "pramana:unknown", scheme.get("unknown_weight", 0.3)


def rank_evidence(rows, method="", scheme=None):
    """Evidence rows sorted strongest first by means-of-knowledge weight: [(weight, pramana, row)]."""
    out = [(pramana_of(r, method, scheme)[1], pramana_of(r, method, scheme)[0], r) for r in rows]
    return sorted(out, key=lambda x: -x[0])


def strength(root, claim, ctx, scheme, sources=None):
    """What a claim's evidence is worth: best weight and means among resolvable rows, n, plans cited as evidence."""
    p = claim["props"]
    cited = sorted(set(ingest.E_RE.findall(p.get("evidence", ""))))
    ok = [ctx.evidence[e] for e in cited if policy.evidence_status(root, ctx, e, sources)[0]]
    ranked = rank_evidence(ok, p.get("method", ""), scheme)
    plans = [r[2]["id"] for r in ranked if r[1] == "pramana:none"]
    n = max([int(x) for x in N_RE.findall(p.get("evidence", ""))] or [0])
    best = ranked[0] if ranked else (0.0, "pramana:none", {})
    return {"weight": best[0], "pramana": best[1], "n": n, "cited": cited, "resolvable": [r[2]["id"] for r in ranked], "plans": plans}


def solution_type(root, claim, ctx, scheme, sources=None):
    """('Proven_Real' | 'Pseudo_Hype', why) for one cited claim id's node (None = missing)."""
    if claim is None:
        return "Pseudo_Hype", "missing"
    p = claim["props"]
    if p.get("status", "").strip().lower() == "rejected":
        return "Pseudo_Hype", "rejected"
    if claim.get("type") == "PointOfView" or p.get("confidence", "").strip().lower() in ("pov", "low", ""):
        return "Pseudo_Hype", "confidence %s" % (p.get("confidence") or "missing")
    s = strength(root, claim, ctx, scheme, sources)
    if s["weight"] < scheme.get("thresholds", {}).get("proven_min_weight", 0.5):
        return "Pseudo_Hype", "evidence weight %.1f (%s)" % (s["weight"], s["pramana"])
    return "Proven_Real", "%s, weight %.1f" % (s["pramana"], s["weight"])


def r008(root, onto, claim, ctx, scheme, sources=None):
    p = claim["props"]
    if claim.get("type") == "PointOfView" or p.get("confidence", "").strip().lower() != "high":
        return []
    pol = onto["policies"]["R-CORE-008"]
    th = scheme.get("thresholds", {})
    s = strength(root, claim, ctx, scheme, sources)
    found = []
    if s["plans"]:
        found.append("cites %s as evidence, but it is a plan or brief (not evidence)" % ", ".join(s["plans"]))
    if s["weight"] < th.get("high_min_weight", 0.8) and s["n"] < th.get("high_corroboration_n", 3):
        found.append("strongest means of knowledge is %s (weight %.1f) with n=%d" % (s["pramana"], s["weight"], s["n"]))
    if not found:
        return []
    return [policy.payload("R-CORE-008", claim["source_uri"], pol["expected"], "%s: %s" % (p.get("id"), "; ".join(found)), pol["hint"])]


def r011(onto, claim):
    p = claim["props"]
    text = p.get("insight", "")
    if p.get("status", "").strip().lower() == "rejected" or not ABSENCE_RE.search(text):
        return []
    if N_RE.search(p.get("evidence", "")) or SCOPE_RE.search(text):
        return []
    pol = onto["policies"]["R-CORE-011"]
    return [policy.payload("R-CORE-011", claim["source_uri"], pol["expected"],
                           "%s claims an absence with no search scope: %s" % (p.get("id"), text[:120]), pol["hint"])]


def r009(root, onto, rel, old_text, new_text, ctx, scheme, sources=None):
    """A recommendation whose every cited claim is Pseudo_Hype. Block when they are all missing or Rejected."""
    pol = onto["policies"]["R-CORE-009"]
    old = set(old_text.splitlines())
    out = []
    for i, line in policy.recommendations(new_text, common.config(root)["recommendation_columns"]):
        ids = sorted(set(ingest.I_RE.findall(line)))
        if line in old or not ids:
            continue  # uncited recommendations are R-CORE-003's
        types = {c: solution_type(root, ctx.claims.get(c), ctx, scheme, sources) for c in ids}
        if any(t == "Proven_Real" for t, _ in types.values()):
            continue
        v = policy.payload("R-CORE-009", "%s#L%d" % (rel, i), pol["expected"],
                           "recommendation rests only on unproven claims (%s): %s" % (
                               "; ".join("%s %s" % (c, why) for c, (_, why) in sorted(types.items())), line.strip()[:120]),
                           pol["hint"])
        if all(why in ("missing", "rejected") for _, why in types.values()):
            v["_mode"] = "block"
        out.append(v)
    return out


def _interim(onto, subject, text, own=""):
    if not INTERIM_RE.search(text):
        return []
    others = set(ID_RE.findall(text)) - {own}
    if others or FOLLOW_RE.search(text):
        return []
    pol = onto["policies"]["R-CORE-010"]
    return [policy.payload("R-CORE-010", subject, pol["expected"],
                           "'%s' with no durable fix named: %s" % (INTERIM_RE.search(text).group(0), text.strip()[:140]), pol["hint"])]


def r010_node(onto, node):
    p = node["props"]
    if node["type"] == "Decision":
        return _interim(onto, node["source_uri"], " | ".join(p.get(k, "") for k in ("decision", "basis")), p.get("id", ""))
    if node["type"] == "Action" and node["source_uri"].startswith(common.TASKS):
        return _interim(onto, node["source_uri"], " | ".join(p.get(k, "") for k in ("task", "source")), p.get("id", ""))
    return []


def r010_deliverable(root, onto, rel, old_text, new_text):
    old = set(old_text.splitlines())
    out = []
    for i, line in policy.recommendations(new_text, common.config(root)["recommendation_columns"]):
        if line not in old:
            out += _interim(onto, "%s#L%d" % (rel, i), line)
    return out


def check_records(root, onto, rel, changed, ctx, sources=None):
    """Discernment rules over the changed record nodes (called from policy.check_write)."""
    if "R-CORE-008" not in onto["policies"]:
        return []
    scheme = load(root)
    out = []
    if rel == common.INSIGHTS:
        for n in changed:
            out += r008(root, onto, n, ctx, scheme, sources) + r011(onto, n)
    elif rel == common.EVIDENCE:
        touched = {n["props"].get("id") for n in changed}
        for c in ctx.claims.values():
            if touched & set(ingest.E_RE.findall(c["props"].get("evidence", ""))):
                out += r008(root, onto, c, ctx, scheme, sources)
    elif rel in (common.DECISIONS, common.TASKS):
        for n in changed:
            out += r010_node(onto, n)
    return out


def check_deliverable(root, onto, rel, old_text, new_text, ctx):
    if "R-CORE-009" not in onto["policies"]:
        return []
    return r009(root, onto, rel, old_text, new_text, ctx, load(root)) + r010_deliverable(root, onto, rel, old_text, new_text)


# ---- metrics (measurable, reported by `cli.py discernment` and read into Proof as evidence) ----

def metrics(root, today=None):
    today = today or datetime.date.today()
    scheme = load(root)
    ctx = policy.Context.from_files(root)
    sources = common.registered_sources(root)
    th = scheme.get("thresholds", {})
    highs = [c for c in ctx.claims.values() if c.get("type") != "PointOfView" and c["props"].get("confidence", "").lower() == "high"]
    meet = [c for c in highs if not r008(root, common.ontology(root), c, ctx, scheme, sources)]
    pram = {}
    for e in ctx.evidence.values():
        k = pramana_of(e, "", scheme)[0]
        pram[k] = pram.get(k, 0) + 1
    stale = []
    for e in ctx.evidence.values():
        try:
            age = (today - datetime.date.fromisoformat(e.get("captured", ""))).days
        except ValueError:
            continue
        if age > th.get("stale_days", 90):
            stale.append("%s (%d days)" % (e["id"], age))
    recs = proven = 0
    for rel in deliverables(root):
        for _, line in policy.recommendations(common.read(os.path.join(root, rel)), common.config(root)["recommendation_columns"]):
            ids = set(ingest.I_RE.findall(line))
            if not ids:
                continue
            recs += 1
            proven += any(solution_type(root, ctx.claims.get(c), ctx, scheme, sources)[0] == "Proven_Real" for c in ids)
    fb = feedback_acceptance(root)
    return {
        "high_claims": len(highs), "high_claims_meeting_bar": len(meet),
        "evidence_by_pramana": pram, "evidence_older_than_%d_days" % th.get("stale_days", 90): stale,
        "recommendations_citing_claims": recs, "recommendations_proven": proven,
        "feedback_acceptance": fb,
    }


def deliverables(root):
    out = []
    for d, _, files in os.walk(root):
        if "node_modules" in d or "/." in d.replace(root, ""):
            continue
        for f in files:
            rel = os.path.relpath(os.path.join(d, f), root).replace(os.sep, "/")
            if f.endswith(".md") and common.is_deliverable(rel):
                out.append(rel)
    return sorted(out)


ACCEPTED = ("planned", "resolved")


def feedback_acceptance(root):
    """Share of decided feedback (records/feedback.md Status planned, resolved or declined) that was accepted. A very
    high share with almost no 'declined' is a sycophancy signal for the owner to look at, not a verdict: the feedback
    may simply have been right."""
    rows = common.table(common.read(os.path.join(root, common.FEEDBACK)), ["id", "status"])
    dec = [r["status"].strip().lower() for r in rows if r["status"].strip().lower() in ACCEPTED + ("declined",)]
    if not dec:
        return {"decided": 0}
    act = sum(1 for d in dec if d in ACCEPTED)
    return {"decided": len(dec), "accepted": act, "declined": dec.count("declined"), "accepted_share": round(act / len(dec), 3)}


# ---- graph integrity: every principle, criterion and lens points at something that exists ----

def _ids_in(path, pattern):
    return set(re.findall(pattern, common.read(path) or "", re.M))


def validate(root):
    """Errors (one per line) when the discernment graph points at a rule, check, rubric row or slop rule that doesn't exist."""
    s = load(root)
    if not s:
        return ["%s missing or unreadable" % SCHEME]
    errs = []
    pol = {p["@id"] for p in (common.load_json(os.path.join(root, "ontologies", "core", "policies.jsonld"), {}) or {}).get("policies", [])}
    rub = {
        # a 1.1 rubric puts the criterion ID first (| G-DES-06 | Accessibility |); a 1.0 rubric starts with the name
        "gate-rubric": {common.slug(x) for x in _ids_in(os.path.join(root, "docs", "gate-rubric.md"),
                                                       r"^\|\s*(?:G-[A-Z]{3}-\d{2}\s*\|\s*)?([A-Z][^|]*?)\s*\|")}
                       | {common.slug(x) for x in _ids_in(os.path.join(root, "docs", "gate-rubric.md"), r"^\|\s*(G-[A-Z]{3}-\d{2})\s*\|")},
        "discernment": _ids_in(os.path.join(root, "evals", "rubrics", "discernment.md"), r"^\|\s*((?:NN|SP)\d+)\s*\|"),
        "sensor": {common.slug(x) for x in re.findall(r'\badd\(\s*"([^"]+)"', common.read(os.path.join(root, "scripts", "harness_check.py")))},
    }
    metric_ids = {"metric:feedback-acceptance", "metric:proven-recommendations", "metric:high-claims-meeting-bar"}
    for p in s.get("principles", []):
        if not p.get("operationalisedBy"):
            errs.append("%s has no operationalisedBy (a principle with no rule, check or metric is poetry: drop it)" % p["@id"])
        for o in p.get("operationalisedBy", []):
            if not (o in pol or o in rub["discernment"] or o in metric_ids):
                errs.append("%s operationalisedBy %s, which is not a policy, a check in evals/rubrics/discernment.md or a metric" % (p["@id"], o))
    crit = {c["@id"] for c in s.get("criteria", [])}
    for c in s.get("criteria", []):
        if not c.get("coveredBy"):
            errs.append("%s is covered by nothing" % c["@id"])
        for ref in c.get("coveredBy", []):
            src, _, rid = ref.partition("#")
            if (common.slug(rid) if src in ("gate-rubric", "sensor") else rid) not in rub.get(src, set()):
                errs.append("%s coveredBy %s, which does not exist" % (c["@id"], ref))
    for lens in s.get("lenses", []):
        for c in lens.get("appliesCriterion", []):
            if c not in crit:
                errs.append("%s applies %s, which is not a criterion" % (lens["@id"], c))
    seen = set()
    for p in s.get("pramanas", []):
        if p["@id"] in seen:
            errs.append("duplicate pramana %s" % p["@id"])
        seen.add(p["@id"])
        if not 0.0 <= float(p.get("weight", -1)) <= 1.0:
            errs.append("%s weight must be 0 to 1" % p["@id"])
    return errs


def lens(root, lens_id):
    """The criteria and where each is checked, for one lens (product-ui, visual-brand, strategy-writing)."""
    s = load(root)
    crit = {c["@id"]: c for c in s.get("criteria", [])}
    for l in s.get("lenses", []):
        if l["@id"] in (lens_id, "lens:" + lens_id):
            return {"lens": l["label"], "gate_sections": l.get("gate_sections", []),
                    "criteria": [{"criterion": crit[c]["label"], "question": crit[c]["question"], "checked_by": crit[c]["coveredBy"]}
                                 for c in l["appliesCriterion"] if c in crit]}
    return None


def main(root, a):
    if getattr(a, "validate", False):
        errs = validate(root)
        print("Valid." if not errs else "Errors:\n- " + "\n- ".join(errs))
        return 1 if errs else 0
    if getattr(a, "lens", None):
        r = lens(root, a.lens)
        print(json.dumps(r, indent=1) if r else "No lens %s (product-ui, visual-brand, strategy-writing)" % a.lens)
        return 0 if r else 2
    print(json.dumps(metrics(root), indent=1))
    return 0
