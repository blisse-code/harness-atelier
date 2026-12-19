"""Shared loaders for the ontology part: config switch, pack files, record tables, source resolution, people.
Standard library only; Python 3.9+. Tables are parsed with the harness's own scripts/records.py helpers."""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
import records  # noqa: E402  (the harness's record parser: _cells, _is_separator)

CONFIG = os.path.join(".harness", "ontology.json")
STORE = os.path.join(".harness", ".cache", "ontology.sqlite")  # rebuilt from the records; .cache is gitignored
LEDGER = os.path.join(".harness", "ledger.jsonl")
ERRLOG = os.path.join(".harness", ".cache", "ontology-errors.log")
PROMPTS = os.path.join(".harness", ".cache", "ontology-prompts.json")

INSIGHTS = "records/insights.md"
EVIDENCE = "records/evidence.md"
DECISIONS = "docs/decisions.md"
FEEDBACK = "records/feedback.md"
TASKS = "records/tasks.md"
SCOPE = "context/scope.md"
UX_CONTEXT = "context/ux-context.md"
CHANGES = "records/changes.md"
GATE_LOG = "records/gate-log.md"
TIMELINE = "context/timeline.md"
OUTCOMES = "records/outcomes.md"
SHIPS = "records/ships.md"
RECORD_FILES = [INSIGHTS, EVIDENCE, DECISIONS, FEEDBACK, TASKS, SCOPE, UX_CONTEXT]
# Read into the graph too (not gated as records): change requests, gate findings, availability, the team, learnings
GRAPH_FILES = [CHANGES, GATE_LOG, TIMELINE, OUTCOMES, SHIPS, "harness.config.json", "learnings/drafts.jsonl", "learnings/active.jsonl"]
TAXONOMY = "ontologies/packs/%s/taxonomy.jsonld"
PROTOTYPES = "work/prototypes/"
CLASSIFICATIONS = "ontologies/packs/%s/classifications.jsonld"


def root_dir(start=None):
    return os.path.abspath(start or os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())


def load_json(path, default=None):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def config(root):
    """The per-repo switch. Missing file = disabled (hooks are no-ops)."""
    c = load_json(os.path.join(root, CONFIG), {}) or {}
    return {"enabled": bool(c.get("enabled")), "pack": c.get("pack", "_template"), "rules": c.get("rules", {}),
            "waived": c.get("waived") or [], "recommendation_columns": c.get("recommendation_columns") or ["Recommendation", "Recommendations"]}


def harness_config(root):
    return load_json(os.path.join(root, "harness.config.json"), {}) or {}


def ontology(root, pack=None):
    """Core + pack, merged into plain dicts keyed for lookup."""
    od = os.path.join(root, "ontologies")
    pack = pack or config(root)["pack"]
    pd = os.path.join(od, "packs", pack)

    def j(*p):
        return load_json(os.path.join(*p), {}) or {}
    tax, res, cls = j(pd, "taxonomy.jsonld"), j(pd, "restrictions.jsonld"), j(pd, "classifications.jsonld")
    concepts = {c["@id"]: c for c in tax.get("concepts", [])}
    policies = {p["@id"]: p for p in j(od, "core", "policies.jsonld").get("policies", []) + j(pd, "policies.jsonld").get("policies", [])}
    return {
        "pack": pack,
        "concepts": concepts,
        "fields": {k: v for k, v in concepts.items() if k.startswith("field:")},
        "sensitivity": {k: v for k, v in concepts.items() if v.get("@type") == "SensitivityLevel"},
        "regulations": {r["@id"]: r for r in tax.get("regulations", [])},
        "restrictions": {r["@id"]: r for r in res.get("restrictions", [])},
        "rules": {r["@id"]: r for r in res.get("rules", [])},
        "classifications": cls.get("fields", []),
        "screens": cls.get("screens", {}),
        "shapes": j(od, "core", "shapes.jsonld").get("shapes", []) + j(pd, "shapes.jsonld").get("shapes", []),
        "policies": policies,
        "abbreviations": tax.get("abbreviations", {}),
    }


def mode(root, rule_id, onto=None):
    """block | warn | alert | off for a rule: .harness/ontology.json overrides the policy file's default."""
    m = config(root)["rules"].get(rule_id)
    if m:
        return m
    onto = onto or ontology(root)
    return onto["policies"].get(rule_id, {}).get("mode", "warn")


def tables_from_text(text):
    """[(header, rows)] for every Markdown table in `text`. Rows are dicts header -> cell plus '\\0ref' {raw, line}.
    A table runs until a non-blank line that isn't a table row, so rows appended after a blank line still count
    (the same rule as records.read_table)."""
    out, lines, i = [], (text or "").splitlines(), 0
    while i < len(lines) - 1:
        if not (lines[i].strip().startswith("|") and records._is_separator(lines[i + 1])):
            i += 1
            continue
        header, rows = records._cells(lines[i]), []
        i += 2
        while i < len(lines):
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            if not line.strip().startswith("|"):
                break
            if i + 1 < len(lines) and records._is_separator(lines[i + 1]):
                break  # the next table's header
            cells = records._cells(line)
            if any(cells) and not records._is_separator(line):
                cells = (cells + [""] * len(header))[:len(header)]
                r = dict(zip(header, cells))
                r["\0ref"] = {"raw": line, "line": i + 1}
                rows.append(r)
            i += 1
        out.append((header, rows))
    return out


def table(text, must):
    """Rows (dicts, lower-case header -> cell) of the first table whose header has every column in `must`."""
    for header, rows in tables_from_text(text):
        nh = [h.strip().lower() for h in header]
        if all(m in nh for m in must):
            out = []
            for r in rows:
                ref = r.get("\0ref", {})
                d = {h.strip().lower(): (r.get(h) or "").strip() for h in header}
                d["_raw"] = ref.get("raw", "")
                d["_line"] = ref.get("line", 0)
                out.append(d)
            return out
    return []


def read(path):
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


PATH_RE = re.compile(r"\b((?:work|records|context|docs|system|evals|ontologies)/[\w./@+-]+\.\w+)")


def registered_sources(root):
    d = load_json(os.path.join(root, ".harness", "sources.json"), {}) or {}
    return d.get("sources", []) if isinstance(d, dict) else []


def resolve_source(root, text, sources=None):
    """(ref, kind) when `text` names a repo file that exists or a registered source; (None, reason) otherwise."""
    text = (text or "").strip()
    for m in PATH_RE.finditer(text):
        p = m.group(1).rstrip(".")
        if os.path.isfile(os.path.join(root, p)):
            return p, "file"
    sources = registered_sources(root) if sources is None else sources
    low = text.lower()
    for s in sources:
        sid = (s.get("id") or "").lower()
        title = (s.get("title") or "").lower()
        if sid and low in ("source:" + sid, sid) or (title and title in low):
            return "source:" + s.get("id"), "registered"
    m = PATH_RE.search(text)
    return None, ("file '%s' does not exist" % m.group(1)) if m else "not a repo file or a source registered in .harness/sources.json"


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-")[:n]


def is_deliverable(rel):
    """Files that carry recommendations to the client (R-CORE-003)."""
    return rel == UX_CONTEXT or (rel.startswith(("work/research/", "work/design/")) and rel.endswith(".md"))


def roster(root):
    """[{login, name, role}] from harness.config.json's team: the people who can own a point of view.
    login is the team entry's "login" if given, else its name slugged."""
    out = []
    for r in harness_config(root).get("team") or []:
        if r.get("name") or r.get("login"):
            out.append({"login": (r.get("login") or slug(r.get("name"))).lower(), "name": r.get("name") or r.get("login"),
                        "role": (r.get("role") or "").lower()})
    return out


def person(root, s):
    """The roster entry a name, first name or login refers to; None for Claude, agents or strangers."""
    w = (s or "").strip().lower()
    if not w or re.search(r"\b(claude|agent|ai|assistant|bot)\b", w):
        return None
    for r in roster(root):
        names = {r["login"], r["name"].lower(), (r["name"].split() or [""])[0].lower()} - {""}
        if w in names:
            return r
    return None


def leads(root):
    """Logins of the people who can confirm anything: team members whose role is a lead, and the named owner."""
    owner = (harness_config(root).get("owner") or "").lower()
    return {r["login"] for r in roster(root) if "lead" in r["role"] or (r["name"] and re.search(r"\b%s\b" % re.escape(r["name"].lower()), owner))}


def session_user(root):
    """The harness identity of the person running this session (HARNESS_USER, then git config harness.user)."""
    u = os.environ.get("HARNESS_USER", "")
    if not u:
        import subprocess
        try:
            u = subprocess.run(["git", "config", "harness.user"], cwd=root, capture_output=True, text=True, timeout=5).stdout.strip()
        except Exception:
            u = ""
    w = person(root, u)
    return w["login"] if w else u.lower()


def last_prompt(root, session_id=None):
    """The latest prompt the context hook saw (for this session if given, else the newest)."""
    d = load_json(os.path.join(root, PROMPTS), {}) or {}
    if session_id and session_id in d:
        return d[session_id].get("prompt", "")
    newest = sorted(d.values(), key=lambda v: v.get("at", ""))
    return newest[-1].get("prompt", "") if newest else ""


def last_transcript(root):
    d = load_json(os.path.join(root, PROMPTS), {}) or {}
    newest = sorted(d.items(), key=lambda kv: kv[1].get("at", ""))
    return (newest[-1][0], newest[-1][1].get("transcript", "")) if newest else ("", "")


def save_prompt(root, session_id, prompt, at, transcript=""):
    p = os.path.join(root, PROMPTS)
    d = load_json(p, {}) or {}
    d[session_id or "_"] = {"prompt": prompt[:4000], "at": at, "transcript": transcript}
    d = dict(sorted(d.items(), key=lambda kv: kv[1].get("at", ""))[-20:])
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(d, f)


def waived(root, v):
    """True for a finding the owner waived in .harness/ontology.json: "waived": [{rule, subject, by, why}], where subject
    is a record ID (I-12, D3) or a file path. A waiver needs a person and a reason; one without both is ignored."""
    subj = str(v.get("subject", ""))
    for w in config(root)["waived"]:
        if not (isinstance(w, dict) and w.get("rule") == v.get("rule_id") and w.get("subject") and w.get("by") and w.get("why")):
            continue
        if re.search(r"(?<![\w-])%s(?![\w])" % re.escape(w["subject"]), subj):
            return True
    return False
