#!/usr/bin/env python3
"""Sensors: the deterministic checks that run before any human or AI review.

Guides (CLAUDE.md, the skills, ux-context.md) steer work before it happens.
Sensors notice what went wrong afterwards. This file is the cheap, fast,
computational half of the sensors: greps and table reads that need no
judgement. The expensive, inferential half (does this screen fit the users?)
is the `gate` skill and the `evaluator` agent, and it runs *after* this passes,
so judgement is never spent on something a grep could have caught.

Usage:
  python3 scripts/harness_check.py            # full report, exit 1 on any fail
  python3 scripts/harness_check.py --quick    # session-start subset
  python3 scripts/harness_check.py --json     # machine-readable, for the dashboard
  python3 scripts/harness_check.py --staged   # confidentiality only, on staged git changes
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import re
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records as R  # noqa: E402

FINDINGS: list[dict] = []

# Every sensor has a stable ID, so a finding can be counted, cited in docs/decisions.md and retired
# when it stops earning its place. Never reuse a retired ID; add new sensors at the end.
SENSOR_IDS = {
    "Confidentiality": "S-01", "Unfilled seed files": "S-02", "Open questions": "S-03", "Map": "S-04",
    "Map size": "S-05", "Map pointers": "S-06", "Record schema": "S-07", "Duplicate IDs": "S-08",
    "Work in the master": "S-09", "Session handover": "S-10", "Unplanned feedback": "S-11", "Blocked work": "S-12",
    "Overdue": "S-13", "Shipped without sign-off": "S-14", "Insight evidence": "S-15", "Spacing compliance": "S-16",
    "Token compliance": "S-17", "Ledger": "S-18", "Seen before": "S-19", "Ontology": "S-20", "Upgrade": "S-21",
    "Ship without outcome": "S-22", "Outcome reading overdue": "S-23", "Outcome claim without evidence": "S-24",
    "Quiet rules": "S-25", "Review overdue": "S-26", "Contradiction": "S-27",
    "Contrast": "S-28", "Target size": "S-29", "Push back pending": "S-30",
    "Handover test": "S-31",
}
RUBRIC_ID = re.compile(r"^\|\s*G-[A-Z]{3}-\d{2}\s*\|", re.M)


def add(check: str, severity: str, evidence: str, fix: str) -> None:
    FINDINGS.append({"id": SENSOR_IDS.get(check, ""), "check": check, "severity": severity, "evidence": evidence,
                     "fix": fix})


# ---------------------------------------------------------------- confidentiality
TERM_FILES = [R.ROOT / ".harness" / "confidential.txt", R.ROOT / ".harness" / "confidential.local.txt"]


def load_terms() -> list[tuple[str, re.Pattern]]:
    lines = []
    for path in TERM_FILES:
        if path.exists():
            lines += path.read_text(encoding="utf-8").splitlines()
    terms = []
    for raw in lines:
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("RE:"):
            terms.append((line, re.compile(line[3:])))
        elif line.startswith("CS:"):
            terms.append((line, re.compile(r"\b" + re.escape(line[3:]) + r"\b")))
        else:
            terms.append((line, re.compile(r"\b" + re.escape(line) + r"\b", re.IGNORECASE)))
    return terms


def scan_text(label: str, text: str, terms) -> None:
    for name, pat in terms:
        m = pat.search(text)
        if m:
            line_no = text[: m.start()].count("\n") + 1
            add("Confidentiality", "fail", f"{label}:{line_no} matches listed term '{name}'",
                "Remove or anonymise it. If the term is wrong, edit .harness/confidential.txt.")


def check_confidential(staged: bool = False) -> None:
    terms = load_terms()
    if not terms:
        add("Confidentiality", "warn", ".harness/confidential.txt (and .local.txt) list no terms",
            "Ask the owner what must never leak (rates, other clients' names) and list it.")
        return
    term_files = {f.resolve() for f in TERM_FILES}
    if staged:
        try:
            out = subprocess.run(
                ["git", "diff", "--cached", "--unified=0", "--", ".", ":(exclude).harness/confidential.txt",
                 ":(exclude).harness/confidential.local.txt"],
                cwd=R.ROOT, capture_output=True, text=True, timeout=20).stdout
        except Exception as exc:  # git missing or hung: say so, never pass silently
            add("Confidentiality", "fail", f"could not read staged changes: {exc}", "Check git is installed.")
            return
        added = "\n".join(l[1:] for l in out.splitlines() if l.startswith("+") and not l.startswith("+++"))
        scan_text("staged changes", added, terms)
        return
    derived = {(R.ROOT / "dashboard" / "data.js").resolve()}  # built from the records, which are scanned
    for p in R.text_files():
        if p.resolve() in term_files or p.resolve() in derived:
            continue
        try:
            scan_text(str(p.relative_to(R.ROOT)), p.read_text(encoding="utf-8"), terms)
        except UnicodeDecodeError:
            continue


# ---------------------------------------------------------------- structure
def check_seeds_and_asks(config: dict) -> None:
    seeds, asks = [], []
    master = config.get("role") == "master"
    for p in R.text_files():
        if p.suffix not in (".md", ".tmpl"):
            continue
        text = p.read_text(encoding="utf-8")
        rel = str(p.relative_to(R.ROOT))
        in_tooling = "skills" in p.parts or "agents" in p.parts
        # A master keeps per-project seeds on purpose; only harness-level files must be filled there.
        expected_seed = master and rel.startswith(("context/", "system/", "work/"))
        if R.SEED_MARKER.search(text) and not in_tooling and not expected_seed:
            seeds.append(rel)
        for m in R.ASK_MARKER.finditer(text):
            asks.append(f"{rel}: {m.group(1).strip()[:70]}")
    if seeds:
        add("Unfilled seed files", "warn", f"{len(seeds)} still seeded: " + ", ".join(seeds[:8]) +
            (" ..." if len(seeds) > 8 else ""),
            "Fill each when its stage starts, or delete it if this harness never uses that step.")
    if asks:
        add("Open questions", "warn", f"{len(asks)} [[ASK]] markers, e.g. " + "; ".join(asks[:3]),
            "Ask the named person. Never infer an [[ASK]] answer.")


def check_map() -> None:
    path = R.ROOT / "CLAUDE.md"
    if not path.exists():
        add("Map", "fail", "CLAUDE.md is missing", "Regenerate it from harness.config.json.")
        return
    text = path.read_text(encoding="utf-8")
    n = text.count("\n") + 1
    if n > 150:
        add("Map size", "warn", f"CLAUDE.md is {n} lines",
            "Move detail into docs/ and leave a pointer. A map past ~150 lines stops being read as a map.")
    for ref in sorted(set(re.findall(r"`((?:docs|context|system|records|work|scripts|dashboard|\.claude|\.harness)/[^`\s]*)`", text))):
        target = R.ROOT / ref.rstrip("/")
        if "<" in ref or "*" in ref:
            continue
        if not target.exists():
            add("Map pointers", "fail", f"CLAUDE.md points to `{ref}`, which does not exist",
                "Create it or fix the pointer; a dead pointer teaches the agent to ignore the map.")


def check_records(schema: dict) -> dict:
    data = {}
    for name in schema["records"]:
        rec = R.read_record(name, schema)
        data[name] = rec
        for w in rec["warnings"]:
            sev = "fail" if ("renamed" in w or "missing" in w or "no table" in w) else "warn"
            add("Record schema", sev, w, "Restore the exact header from .harness/schema.json.")
        id_col = schema["records"][name].get("id_column")
        if id_col:
            seen: dict[str, int] = {}
            for r in rec["rows"]:
                k = r.get(id_col, "")
                if k:
                    seen[k] = seen.get(k, 0) + 1
            dups = [k for k, c in seen.items() if c > 1]
            if dups:
                add("Duplicate IDs", "warn", f"{rec['path']}: {', '.join(dups)} used more than once",
                    "Two sessions allocated the same ID. Renumber your own rows and their references.")
    return data


def check_pushback(data: dict, config: dict) -> None:
    """A learning proposed for the master and left for 30 days is a learning lost when the project ends."""
    if config.get("role") == "master":
        return
    today = dt.date.today()
    stale = [r.get("ID", "?") for r in data.get("pushback", {}).get("rows", [])
             if r.get("Status", "").strip().lower() in ("proposed", "")
             and re.fullmatch(r"\d{4}-\d{2}-\d{2}", r.get("Date", "")) and (today - dt.date.fromisoformat(r["Date"])).days > 30]
    if stale:
        add("Push back pending", "warn", f"records/pushback.md: {', '.join(stale)} proposed more than 30 days ago",
            "Send them to the master's owner (python3 scripts/drift_report.py gives the list), then mark them sent.")


def check_handover_tests(data: dict) -> None:
    """A moment sorted into brief or harness is only fixed when the file it names exists."""
    for r in data.get("handover_tests", {}).get("rows", []):
        kind = r.get("Sorted into", "").strip().lower()
        if kind not in ("brief", "harness"):
            continue
        where = [w.strip("` ") for w in re.split(r"[,;]", r.get("Where it went", "")) if w.strip("` ")]
        missing = [w for w in where if not (R.ROOT / w.split("#")[0]).exists()]
        if not where or missing:
            add("Handover test", "warn", f"records/handover-tests.md ({r.get('Date', '?')}): '{r.get('Moment', '')[:60]}' sorted into "
                f"{kind} but " + (f"{', '.join(missing)} does not exist" if missing else "names no file"),
                "Write it into the file it belongs in (brief: context/; harness: a rule, skill, check or rubric line) and name that file.")


def check_master(data: dict, config: dict) -> None:
    if config.get("role") != "master":
        return
    used = [d["path"] for name, d in data.items() if d["rows"] and name not in ("timeline", "pushback", "handover_tests")]
    if used:
        add("Work in the master", "warn", "the master has project rows in: " + ", ".join(used),
            "Move them to the project's own copy; the master should stay a clean starting point.")


def check_handover_freshness(data: dict) -> None:
    """Catches lost context even without git: records dated after the newest handover."""
    path = R.ROOT / "records" / "handovers.md"
    if not path.exists():
        return
    dates = re.findall(r"^### (\d{4}-\d{2}-\d{2})", path.read_text(encoding="utf-8"), re.M)
    last = max(dates) if dates else None
    newest, where = None, ""
    for name in ("feedback", "changes", "approvals", "gates"):
        for r in data.get(name, {}).get("rows", []):
            d = r.get("Date", "")
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) and (newest is None or d > newest):
                newest, where = d, data[name]["path"]
    if last and newest and newest > last:
        add("Session handover", "warn", f"{where} has activity on {newest}, after the last handover ({last})",
            "Write a handover for that work so the next session doesn't start cold.")


def check_flow(data: dict, config: dict) -> None:
    tasks = data.get("tasks", {}).get("rows", [])
    feedback = data.get("feedback", {}).get("rows", [])
    task_text = " ".join(" ".join(t.values()) for t in tasks)
    for f in feedback:
        fid = f.get("ID", "")
        if f.get("Status", "").lower().startswith("open") and fid and not re.search(r"\b" + re.escape(fid) + r"\b", task_text):
            add("Unplanned feedback", "warn", f"{f['ID']} ({f.get('From','?')}) is open and no task cites it",
                "Run the next-steps skill so it gets an owner and a date.")
    today = dt.date.today().isoformat()
    for t in tasks:
        status = t.get("Status", "").lower()
        if status.startswith("blocked"):
            add("Blocked work", "warn", f"{t.get('ID')} {t.get('Task','')[:50]} is blocked ({t.get('Owner','?')})",
                "Name what unblocks it in the task's Source cell.")
        due = t.get("Due", "")
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", due) and due < today and not status.startswith("done"):
            add("Overdue", "warn", f"{t.get('ID')} was due {due} ({t.get('Owner','?')})",
                "Re-date it with a reason, or escalate in next-steps.")
    chain = config.get("approval_chain") or []
    final_gate = chain[-1].lower() if chain else None
    approvals = data.get("approvals", {}).get("rows", [])
    for s in data.get("ships", {}).get("rows", []):
        rnd = s.get("Approval round", "")
        ok = any(a.get("Round") == rnd and a.get("Verdict", "").lower().startswith("approved")
                 and (final_gate is None or a.get("Gate", "").lower() == final_gate) for a in approvals)
        if not ok:
            add("Shipped without sign-off", "fail",
                f"records/ships.md: '{s.get('Deliverable','?')}' cites round '{rnd}' with no Approved row at the "
                f"'{final_gate or 'final'}' gate",
                "Approval and shipping are separate events; log the approval round first.")
    for i in data.get("insights", {}).get("rows", []):
        ev = i.get("Evidence", "")
        if not ev:
            add("Insight evidence", "fail", f"{i.get('ID')} has no evidence", "Cite the work/research/ file it came from.")
        else:
            path = ev.split("#")[0].split(" ")[0].strip("`")
            if "/" in path and not (R.ROOT / path).exists():
                add("Insight evidence", "fail", f"{i.get('ID')} cites {path}, which does not exist", "Fix the citation.")
    sessions = R.ROOT / "records" / "handovers.md"
    if sessions.exists() and "### " not in sessions.read_text(encoding="utf-8"):
        add("Session handover", "warn", "records/handovers.md has no handover entries yet",
            "End each substantive session with the handover skill.")


OUTCOME_ID = re.compile(r"\bO-\d+\b")


def check_outcomes(data: dict, schema: dict) -> None:
    """The outcome thread: what shipped says what it was for, readings arrive when due, and a claimed move has evidence.
    A 1.0 harness has no outcomes record in its schema, so this stays silent there."""
    if "outcomes" not in schema["records"]:
        return
    outcomes = {r.get("ID", ""): r for r in data.get("outcomes", {}).get("rows", []) if r.get("ID")}
    if "Outcome" in schema["records"].get("ships", {}).get("columns", []):
        for s in data.get("ships", {}).get("rows", []):
            cited = OUTCOME_ID.findall(s.get("Outcome", ""))
            unknown = [o for o in cited if o not in outcomes]
            if not cited or unknown:
                add("Ship without outcome", "warn",
                    f"records/ships.md: '{s.get('Deliverable', '?')}' " + (f"cites {', '.join(unknown)}, not in records/outcomes.md"
                                                                         if unknown else "cites no outcome"),
                    "Cite the O- ID from the brief it is meant to move, or add the outcome to records/outcomes.md.")
    today = dt.date.today().isoformat()
    evidence = {r.get("ID", "") for r in data.get("evidence", {}).get("rows", [])}
    for oid, o in outcomes.items():
        when, reading, verdict = o.get("Read on", ""), o.get("Reading", "").strip(), o.get("Verdict", "").strip().lower()
        if re.fullmatch(r"\d{4}-\d{2}-\d{2}", when) and when < today and not reading and not verdict:
            add("Outcome reading overdue", "warn", f"{oid} could be read from {when} ({o.get('Read by') or 'no reader named'})",
                "Ask the person in Read by for the reading, or write 'unreadable' and why.")
        if verdict.startswith("moved"):
            cites = re.findall(r"\bE-\d+\b", reading)
            paths = [p.strip("`") for p in re.findall(r"`?((?:work|records|context|docs)/[^\s`,;|)]+)`?", reading)]
            ok = any(c in evidence for c in cites) or any((R.ROOT / p).exists() for p in paths) or "http" in reading
            if not ok:
                add("Outcome claim without evidence", "fail", f"{oid} says the signal moved but its Reading cites no evidence row, file or link",
                    "Cite what showed the move (an E- row, a file in this repo, or a link). Without it, the verdict is an opinion.")


HITS = R.ROOT / ".harness" / "rule-hits.jsonl"
QUIET_AFTER = 60  # active days (days the checker ran) with no hit before a rule is listed for review
REVIEW_EVERY = 35  # days between monthly reviews before the date in docs/evolution.md is overdue
META = {"Upgrade", "Quiet rules", "Review overdue", "Contradiction"}  # about the harness itself, never quiet-listed


def read_hits() -> list[dict]:
    out = []
    if HITS.exists():
        for line in HITS.read_text(encoding="utf-8").splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:
                continue
    return out


def log_hits(rule_ids: list[str], by: str = "check") -> None:
    """One line per rule per day, plus a '_run' line per day so quiet time is counted in active days, not calendar
    days. Committed; .gitattributes merges it with union, so two people's lines both survive."""
    today = dt.date.today().isoformat()
    seen = {(h.get("date"), h.get("rule")) for h in read_hits()}
    new = [{"date": today, "rule": r, "by": by} for r in dict.fromkeys(["_run"] + rule_ids) if (today, r) not in seen]
    if new:
        HITS.parent.mkdir(parents=True, exist_ok=True)
        with HITS.open("a", encoding="utf-8") as f:
            f.writelines(json.dumps(h) + "\n" for h in new)


def rubric_ids() -> list[str]:
    p = R.ROOT / "docs" / "gate-rubric.md"
    return re.findall(r"^\|\s*(G-[A-Z]{3}-\d{2})\s*\|", p.read_text(encoding="utf-8"), re.M) if p.exists() else []


def check_quiet_rules() -> None:
    """A rule that never fires in 60 active days may guard nothing. Listed for the monthly review, never removed here."""
    hits = read_hits()
    days = sorted({h["date"] for h in hits if h.get("rule") == "_run" and h.get("date")})
    if len(days) < QUIET_AFTER:
        return
    since = days[-QUIET_AFTER]
    recent = {h.get("rule") for h in hits if h.get("date", "") >= since}
    rules = [i for n, i in SENSOR_IDS.items() if n not in META] + rubric_ids()
    quiet = [r for r in rules if r not in recent]
    if quiet:
        add("Quiet rules", "warn", f"{len(quiet)} rule(s) with no hit in the last {QUIET_AFTER} active days (since {since}): "
            + ", ".join(quiet[:12]) + (" ..." if len(quiet) > 12 else ""),
            "At the monthly review, keep each one (say what it still guards) or retire it with a row in docs/decisions.md.")


def check_review_date() -> None:
    p = R.ROOT / "docs" / "evolution.md"
    if not p.exists():
        return
    m = re.search(r"(?im)^Last reviewed:\s*(\d{4}-\d{2}-\d{2})", p.read_text(encoding="utf-8"))
    if not m:
        add("Upgrade", "warn", "docs/evolution.md has no 'Last reviewed: YYYY-MM-DD' line, so nobody can see when the harness was last reviewed",
            "Add 'Last reviewed: <date of your last monthly review>' under Rituals, as in harness-atelier 1.1.")
        return
    age = (dt.date.today() - dt.date.fromisoformat(m.group(1))).days
    if age > REVIEW_EVERY:
        add("Review overdue", "warn", f"docs/evolution.md: last reviewed {m.group(1)}, {age} days ago",
            "Run the monthly review in docs/evolution.md (decisions, quiet rules, contradictions), then update the date.")


RULE_SOURCES = ["CLAUDE.md", "docs/gate-rubric.md", "context/ux-context.md"]
ALWAYS_NEVER = re.compile(r"(?i)\b(always|never|do not|don't)\s+((?:[a-z][a-z'-]*\s+){2,}[a-z][a-z'-]*)")
STOP = {"a", "an", "the", "to", "of", "for", "in", "on", "it", "any", "your", "our", "be"}


def check_contradictions() -> None:
    """A heuristic: the same 3 key words after 'always' in one rule and 'never' / 'do not' in another. It catches the
    plain case only, so it warns and quotes both lines for a person to judge."""
    said = {}
    for rel in RULE_SOURCES:
        p = R.ROOT / rel
        if not p.exists():
            continue
        for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
            for m in ALWAYS_NEVER.finditer(line):
                words = [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w  # dialogs = dialog
                         for w in m.group(2).lower().split() if w not in STOP]
                key = tuple(words[:3])
                if len(key) == 3:
                    said.setdefault(key, {}).setdefault("always" if m.group(1).lower() == "always" else "never", f"{rel}:{n}")
    for key, sides in said.items():
        if len(sides) == 2:
            add("Contradiction", "warn", f"'always {' '.join(key)}' ({sides['always']}) and 'never {' '.join(key)}' ({sides['never']})",
                "Settle which rule wins, fix the other line, and log it in docs/decisions.md.")


SPACING_PROPS = re.compile(
    r"(?:margin|padding|gap|row-gap|column-gap|inset|top|right|bottom|left)(?:-[a-z]+)?\s*:\s*([^;\"'}{]+)", re.I)


def check_spacing() -> None:
    """The classic agent habit: a 13px gap that exists nowhere in the system."""
    tokens = R.ROOT / "system" / "tokens.md"
    if not tokens.exists():
        return
    text = tokens.read_text(encoding="utf-8")
    if R.SEED_MARKER.search(text):
        return
    m = re.search(r"##\s*Spacing[^\n]*\n(.*?)(?:\n##\s|\Z)", text, re.S | re.I)
    if not m:
        return
    scale = {float(v) for v in re.findall(r"(\d+(?:\.\d+)?)\s*px", m.group(1))} | {0.0}
    if len(scale) < 3:
        return
    stray: dict[str, str] = {}
    for p in (R.ROOT / "work").rglob("*"):
        if p.suffix.lower() in {".html", ".css", ".scss", ".jsx", ".tsx", ".vue"} and "node_modules" not in p.parts:
            for decl in SPACING_PROPS.findall(p.read_text(encoding="utf-8", errors="ignore")):
                for v in re.findall(r"(-?\d+(?:\.\d+)?)px", decl):
                    if abs(float(v)) not in scale:
                        stray.setdefault(v + "px", str(p.relative_to(R.ROOT)))
    if stray:
        sample = "; ".join(f"{v} in {f}" for v, f in list(stray.items())[:5])
        add("Spacing compliance", "warn", f"{len(stray)} spacing value(s) off the scale in system/tokens.md: {sample}",
            "Use the nearest scale step, or register the value through system-update if it was approved.")


def check_tokens() -> None:
    tokens = R.ROOT / "system" / "tokens.md"
    if not tokens.exists() or R.SEED_MARKER.search(tokens.read_text(encoding="utf-8")):
        return
    known = {h.lower() for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", tokens.read_text(encoding="utf-8"))}
    stray: dict[str, set] = {}
    for p in (R.ROOT / "work").rglob("*"):
        if p.suffix.lower() in {".html", ".css", ".svg", ".jsx", ".tsx", ".vue"} and "node_modules" not in p.parts:
            for h in re.findall(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b", p.read_text(encoding="utf-8", errors="ignore")):
                if h.lower() not in known:
                    stray.setdefault(h.lower(), set()).add(str(p.relative_to(R.ROOT)))
    if stray:
        sample = "; ".join(f"{h} in {sorted(f)[0]}" for h, f in list(stray.items())[:4])
        add("Token compliance", "warn", f"{len(stray)} colour value(s) not in system/tokens.md: {sample}",
            "Use the token, or register the new value through system-update if it was approved.")


# ---------------------------------------------------------------- measurable design checks (WCAG 2.2 AA)
WEB_EXT = {".html", ".htm", ".css"}
NAMED = {"white": "#ffffff", "black": "#000000", "red": "#ff0000", "gray": "#808080", "grey": "#808080",
         "silver": "#c0c0c0", "blue": "#0000ff", "green": "#008000", "yellow": "#ffff00", "orange": "#ffa500"}
BLOCK = re.compile(r"([^{}@]+)\{([^{}]*)\}")
INLINE = re.compile(r"<(\w+)([^>]*?)\sstyle\s*=\s*\"([^\"]*)\"", re.I)
INTERACTIVE = re.compile(r"(?i)(^|[\s,>+~])(button|a|input|select|textarea|summary)\b|\[role=.?(button|link|checkbox|tab)|\.btn\b|\.button\b")


def _decls(body: str) -> dict:
    out = {}
    for d in body.split(";"):
        if ":" in d:
            k, v = d.split(":", 1)
            out[k.strip().lower()] = v.replace("!important", "").strip()
    return out


def _rgb(value: str, var: dict):
    """(r, g, b) 0-255 for a solid colour, or None when it can't be resolved without a browser."""
    v = value.strip().lower()
    for _ in range(5):
        m = re.fullmatch(r"var\(\s*(--[\w-]+)\s*(?:,\s*(.+))?\)", v)
        if not m:
            break
        v = (var.get(m.group(1)) or m.group(2) or "").strip().lower()
    v = NAMED.get(v, v)
    m = re.fullmatch(r"#([0-9a-f]{3}|[0-9a-f]{6})", v)
    if m:
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    m = re.fullmatch(r"rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)\s*(?:[,/]\s*([\d.]+%?))?\s*\)", v)
    if m and (m.group(4) is None or m.group(4) in ("1", "1.0", "100%")):
        return tuple(int(m.group(i)) for i in (1, 2, 3))
    return None


def _lum(rgb) -> float:
    c = [x / 255 for x in rgb]
    c = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
    return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]


def contrast(a, b) -> float:
    hi, lo = sorted((_lum(a), _lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _px(value: str):
    m = re.match(r"\s*([\d.]+)\s*(px|pt|rem|em)?", value or "")
    if not m:
        return None
    n = float(m.group(1))
    return {"pt": n * 4 / 3, "rem": n * 16, "em": n * 16}.get(m.group(2) or "px", n)


def _web_rules():
    """(file, selector, declarations) for every CSS block and inline style under work/, plus the custom properties."""
    rules, var = [], {}
    for p in (R.ROOT / "work").rglob("*") if (R.ROOT / "work").exists() else []:
        if p.suffix.lower() not in WEB_EXT or "node_modules" in p.parts:
            continue
        text = p.read_text(encoding="utf-8", errors="ignore")
        rel = str(p.relative_to(R.ROOT))
        css = text if p.suffix.lower() == ".css" else " ".join(re.findall(r"(?is)<style[^>]*>(.*?)</style>", text))
        css = re.sub(r"(?s)/\*.*?\*/", "", css)
        for sel, body in BLOCK.findall(css):
            d = _decls(body)
            var.update({k: v for k, v in d.items() if k.startswith("--")})
            rules.append((rel, sel.strip(), d))
        if p.suffix.lower() != ".css":
            for tag, _, style in INLINE.findall(text):
                rules.append((rel, f"<{tag.lower()}>", _decls(style)))
    return rules, var


def check_contrast_and_targets() -> None:
    """Text contrast against its own declared background (4.5:1, or 3:1 for large text) and the size of interactive
    targets (24 by 24 px minimum, 44 comfortable). Static: it reads declared values only. A pair it can't resolve
    (a gradient, transparency, an unknown variable) is reported once as a warn so a person checks it in a browser."""
    rules, var = _web_rules()
    low, unresolved, small = [], [], []
    for rel, sel, d in rules:
        fg, bg = d.get("color"), d.get("background-color") or d.get("background")
        if fg and bg:
            a, b = _rgb(fg, var), _rgb(bg, var)
            if a is None or b is None:
                unresolved.append(f"{sel} in {rel}")
            else:
                size = _px(d.get("font-size", "")) or 16
                bold = d.get("font-weight", "").lower() in ("bold", "bolder", "700", "800", "900")
                large = size >= 24 or (bold and size >= 18.66)
                need, got = (3.0 if large else 4.5), contrast(a, b)
                if got < need:
                    low.append(f"{sel} in {rel}: {fg} on {bg} is {got:.2f}:1, needs {need}:1"
                               + (" (large text)" if large else ""))
        if INTERACTIVE.search(" " + sel):
            for dim in ("width", "height"):
                v = _px(d.get(f"min-{dim}", "")) or _px(d.get(dim, ""))
                if v is not None and v < 24 and d.get(dim, d.get(f"min-{dim}", "")).strip().endswith(("px", "pt", "rem", "em")):
                    small.append(f"{sel} in {rel}: {dim} {v:g}px")
                    break
    if low:
        add("Contrast", "fail", f"{len(low)} text/background pair(s) below WCAG AA: " + "; ".join(low[:4]),
            "Use a darker text token or a lighter background from system/tokens.md until the pair passes.")
    if unresolved:
        add("Contrast", "warn", f"{len(unresolved)} colour pair(s) could not be measured from the code (gradient, "
            "transparency or an unknown variable): " + "; ".join(unresolved[:4]),
            "Check these in a browser with a contrast tool, or give the element a solid background token.")
    if small:
        add("Target size", "warn", f"{len(small)} interactive element(s) under 24 by 24 px: " + "; ".join(small[:4]),
            "Make the hit area at least 24 by 24 px (44 by 44 is comfortable on touch), with padding if the icon stays small.")


def check_upgrade() -> None:
    """A harness made by 1.0 keeps working; this says once, in one finding, what 1.1 adds and how to take it."""
    todo = []
    rubric = R.ROOT / "docs" / "gate-rubric.md"
    if rubric.exists() and "| Fail when |" in rubric.read_text(encoding="utf-8") \
            and not RUBRIC_ID.search(rubric.read_text(encoding="utf-8")):
        todo.append("docs/gate-rubric.md criteria have no IDs: add an ID column (G-ALL-01, G-RES-01, G-DES-01...) "
                    "in front of the names, as in harness-atelier 1.1")
    if todo:
        add("Upgrade", "warn", "; ".join(todo), "Optional. Each item is additive; nothing breaks if you leave it.")


# ---------------------------------------------------------------- report
def check_ontology() -> None:
    """Only when the Ontology part is installed and on: the ledger is still append-only, and active learnings'
    foresight patterns that match a file now."""
    if not (R.ROOT / "scripts" / "ontology" / "gate.py").exists():
        return
    sys.path.insert(0, str(R.ROOT / "scripts" / "ontology"))
    try:
        import common as OC
        import gate as OG
        import learnings as OL
        if not OC.config(str(R.ROOT))["enabled"]:
            return
        for w in OG.verify_ledger(str(R.ROOT)):
            add("Ledger", "warn", w, "Restore .harness/ledger.jsonl from git; never edit earlier lines.")
        for a in OL.foresight_alerts(str(R.ROOT)):
            add("Seen before", "warn", f"{a['file']}: {a['message']} ({a['learning']})", a["fix"])
    except Exception as e:  # a bug here must never hide the other sensors
        add("Ontology", "warn", f"ontology checks did not run: {e}", "Run python3 scripts/ontology/cli.py check to see why.")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--staged", action="store_true")
    ap.add_argument("--no-log", action="store_true", help="don't write .harness/rule-hits.jsonl (verify, tests)")
    ap.add_argument("--log-hit", nargs="+", metavar="ID", help="log rule IDs that fired outside this script (the gate's "
                    "G- findings), then exit")
    args = ap.parse_args()
    if args.log_hit:
        bad = [i for i in args.log_hit if not re.fullmatch(r"(G-[A-Z]{3}|S)-\d{2}", i)]
        if bad:
            print(f"Not a rule ID: {', '.join(bad)}. Use the IDs printed in findings (G-DES-06, S-12).")
            return 2
        log_hits(args.log_hit, by="gate")
        return 0

    if args.staged:
        check_confidential(staged=True)
    else:
        schema = R.load_schema()
        cfg_path = R.ROOT / "harness.config.json"
        config = json.loads(cfg_path.read_text(encoding="utf-8")) if cfg_path.exists() else {}
        check_confidential()
        check_map()
        data = check_records(schema)
        check_flow(data, config)
        check_outcomes(data, schema)
        check_pushback(data, config)
        check_handover_tests(data)
        check_master(data, config)
        check_handover_freshness(data)
        check_ontology()
        check_upgrade()
        check_review_date()
        check_quiet_rules()
        if not args.quick:
            check_contradictions()
            check_contrast_and_targets()
            check_seeds_and_asks(config)
            check_tokens()
            check_spacing()

    fails = [f for f in FINDINGS if f["severity"] == "fail"]
    if not args.staged and not args.no_log:
        try:
            log_hits([f["id"] for f in FINDINGS if f["id"] and f["check"] not in META])
        except OSError:
            pass  # a read-only checkout still gets its findings
    if args.json:
        print(json.dumps({"findings": FINDINGS, "fails": len(fails),
                          "warns": len(FINDINGS) - len(fails),
                          "checked_at": dt.datetime.now().isoformat(timespec="seconds")}, indent=2))
    else:
        if not FINDINGS:
            print("Sensors: clean.")
        else:
            print("| ID | Check | Severity | Evidence | Fix |\n|---|---|---|---|---|")
            for f in sorted(FINDINGS, key=lambda f: f["severity"] != "fail"):
                print(f"| {f['id']} | {f['check']} | {f['severity']} | {f['evidence']} | {f['fix']} |")
            print(f"\nVerdict: {len(fails)} fail(s), {len(FINDINGS) - len(fails)} warn(s)."
                  + (" Not ready for review." if fails else " Ready for the gate."))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
