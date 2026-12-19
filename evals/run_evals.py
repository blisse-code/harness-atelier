#!/usr/bin/env python3
"""Deterministic evals for harness-atelier: the parts that can be tested without a model.

For every fixture config in evals/fixtures/ it generates a harness in a temp folder, verifies it,
then plants known problems and checks the right sensor catches each one. It also checks the
scaffold's safety promises (never overwrite, refuse protected paths) and the repo's own hygiene
(one SKILL.md, visuals rebuilt from source, reduced-motion support).

Behavioural evals (does the skill interview well, does it stop at the map?) need a model and a
person; they are described in docs/EVALS.md.

    python3 evals/run_evals.py          # exit 1 if anything fails
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SKILL = REPO / "skills" / "harness-atelier"
SCAFFOLD = SKILL / "scripts" / "scaffold.py"
VERIFY = SKILL / "scripts" / "verify_harness.py"
RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))


def run(cmd, cwd=None, stdin=None):
    p = subprocess.run([str(c) for c in cmd], cwd=cwd, input=stdin, capture_output=True, text=True, timeout=120)
    return p.returncode, p.stdout + p.stderr


def sensors(root: Path) -> list[dict]:
    _, out = run([sys.executable, "scripts/harness_check.py", "--json"], cwd=root)
    return json.loads(out)["findings"]


def fired(root: Path, check_name: str, severity: str | None = None) -> bool:
    return any(f["check"] == check_name and (severity is None or f["severity"] == severity) for f in sensors(root))


def fixture_suite(cfg_path: Path, tmp: Path) -> None:
    tag = cfg_path.stem
    cfg = json.loads(cfg_path.read_text())
    out = tmp / tag
    code, txt = run([sys.executable, SCAFFOLD, "--config", cfg_path, "--out", out])
    report = json.loads(txt) if code in (0, 1) else {}
    check(f"{tag}: scaffold runs", code == 0, txt[-300:] if code else "")
    check(f"{tag}: no unrendered template variables", not report.get("unrendered_variables"), str(report.get("unrendered_variables")))

    code, txt = run([sys.executable, VERIFY, out])
    check(f"{tag}: verify passes with no PROBLEM lines", code == 0 and "PROBLEM" not in txt, txt[-400:])
    check(f"{tag}: fresh harness has zero sensor fails", "0 fail(s)" in txt, txt[-300:])
    rule_ids(tag, out)
    calibration(tag, out)

    # The generated harness checks itself: eval kit present, its script evals pass, and they catch a planted break.
    kit = ["evals/README.md", "evals/EVALS.md", "evals/run.py", "evals/cases.json", "evals/tests/test_harness.py",
           ".claude/skills/evals/SKILL.md"]
    check(f"{tag}: eval kit and evals skill generated", all((out / f).exists() for f in kit),
          str([f for f in kit if not (out / f).exists()]))
    code, txt = run([sys.executable, "-m", "unittest", "discover", "-s", "evals/tests"], cwd=out)
    check(f"{tag}: generated script evals pass", code == 0, txt[-300:])
    json.loads((out / "evals" / "cases.json").read_text())
    check(f"{tag}: dashboard has the animated 'How this harness works'",
          "how-box" in (out / "dashboard" / "index.html").read_text())
    broken = tmp / (tag + "-broken")
    shutil.copytree(out, broken)
    (broken / ".claude" / "hooks" / "confidential_guard.py").write_text("import sys\nsys.exit(0)\n")
    code, txt = run([sys.executable, "-m", "unittest", "discover", "-s", "evals/tests"], cwd=broken)
    check(f"{tag}: generated evals catch a disabled guard", code != 0 and "A3" in txt, txt[-300:])

    ontology_suite(tag, cfg, out)

    code, txt = run([sys.executable, SCAFFOLD, "--config", cfg_path, "--out", out])
    check(f"{tag}: re-running never overwrites", json.loads(txt)["written"] == 0)

    code, _ = run([sys.executable, SCAFFOLD, "--config", cfg_path, "--out", out / "inside", "--protect", out])
    check(f"{tag}: refuses to write inside a protected path", code == 2)

    # Planted problems -> the right sensor fires.
    term = (cfg.get("confidential_terms") or cfg.get("confidential_terms_local") or [None])[0]
    if term:
        word = term.split(":", 1)[1] if term.startswith(("CS:", "RE:")) else term
        leak = out / "work" / "leak.md"
        leak.parent.mkdir(parents=True, exist_ok=True)
        leak.write_text(f"notes about {word}\n")
        check(f"{tag}: leaked term is a Confidentiality fail", fired(out, "Confidentiality", "fail"))
        event = json.dumps({"tool_name": "Write", "tool_input": {"file_path": "x.md", "content": word}})
        code, _ = run([sys.executable, ".claude/hooks/confidential_guard.py"], cwd=out, stdin=event)
        check(f"{tag}: write guard blocks the term", code == 2)
        leak.unlink()

    ships = out / "records" / "ships.md"
    ships_clean = ships.read_text()
    ships.write_text(ships_clean + "| 2026-01-10 | Deck | v1 | Client | link | R9 | |\n")
    check(f"{tag}: ship without final approval fails", fired(out, "Shipped without sign-off", "fail"))
    outcome_suite(tag, out, ships_clean)
    prune_suite(tag, out)
    sync_suite(tag, out, cfg)
    handover_suite(tag, out)
    value_suite(tag, out, tmp)

    tasks = out / "records" / "tasks.md"
    tasks.write_text(tasks.read_text() + "| T1 | a | x | s | todo | 2099-01-01 | y |\n| T1 | b | x | s | todo | 2099-01-01 | y |\n")
    check(f"{tag}: duplicate IDs warn", fired(out, "Duplicate IDs", "warn"))

    fb = out / "records" / "feedback.md"
    fb.write_text(fb.read_text().replace("| ID | Date | From |", "| Ref | Date | From |"))
    check(f"{tag}: renamed record column fails", fired(out, "Record schema", "fail"))

    if "design" in (cfg.get("tracks") or []):
        (out / "system" / "tokens.md").write_text(
            "# Tokens\n\n## Colour\n\n| Token | Value | Use |\n|---|---|---|\n| ink | #111111 | text |\n\n"
            "## Spacing scale\n\n| Token | Value |\n|---|---|\n| s1 | 4px |\n| s2 | 8px |\n| s3 | 16px |\n\n## Type scale\n")
        proto = out / "work" / "prototypes" / "p"
        proto.mkdir(parents=True, exist_ok=True)
        (proto / "index.html").write_text('<div style="padding:8px 13px;color:#ff0000"></div>')
        check(f"{tag}: off-scale spacing warns", fired(out, "Spacing compliance", "warn"))
        check(f"{tag}: off-system colour warns", fired(out, "Token compliance", "warn"))
    design_checks(tag, out)

    if cfg.get("role") == "master":
        check(f"{tag}: project rows in a master warn", fired(out, "Work in the master", "warn"))


RUBRIC_ROW = re.compile(r"^\|\s*(G-[A-Z]{3}-\d{2})\s*\|\s*([^|]+?)\s*\|", re.M)


def rule_ids(tag: str, out: Path) -> None:
    """G3: every finding and every rubric criterion carries a stable ID, and a 1.0 rubric gets one upgrade warning."""
    found = sensors(out)
    check(f"{tag}: every sensor finding carries an S- ID", bool(found) and all(re.fullmatch(r"S-\d{2}", f.get("id", "")) for f in found),
          str([(f["check"], f.get("id")) for f in found]))
    rubric = out / "docs" / "gate-rubric.md"
    text = rubric.read_text()
    rows = RUBRIC_ROW.findall(text)
    criteria = [l for l in text.splitlines() if l.startswith("| ") and not l.startswith(("| ID ", "|---"))]
    check(f"{tag}: every gate-rubric criterion has a unique G- ID", len(rows) == len(criteria) and
          len({i for i, _ in rows}) == len(rows), f"{len(rows)} ids for {len(criteria)} rows")
    check(f"{tag}: a current rubric draws no upgrade warning", not fired(out, "Upgrade"))
    rubric.write_text(re.sub(r"^\| G-[A-Z]{3}-\d{2} ", "", text.replace("| ID | Check |", "| Check |")
                             .replace("|---|---|---|---|", "|---|---|---|"), flags=re.M))
    check(f"{tag}: a 1.0 rubric without IDs warns once, and only warns", [
        f["severity"] for f in sensors(out) if f["check"] == "Upgrade"] == ["warn"])
    rubric.write_text(text)


def outcome_suite(tag: str, out: Path, ships_clean: str) -> None:
    """G1: what shipped names the outcome it serves; readings arrive when due; a claimed move cites evidence."""
    ships, outs = out / "records" / "ships.md", out / "records" / "outcomes.md"
    head = outs.read_text()
    check(f"{tag}: ship with no outcome warns", fired(out, "Ship without outcome", "warn"))
    ships.write_text(ships_clean + "| 2026-01-10 | Deck | v1 | Client | link | R9 | O-7 |\n")
    check(f"{tag}: ship citing an unknown outcome warns", fired(out, "Ship without outcome", "warn"))
    outs.write_text(head + "| O-7 | Fewer support calls | Calls per week | 120 | down | Client analytics lead | 2026-02-01 | | |\n")
    check(f"{tag}: ship citing a known outcome is quiet", not fired(out, "Ship without outcome"))
    check(f"{tag}: a reading past its date warns", fired(out, "Outcome reading overdue", "warn"))
    outs.write_text(head + "| O-7 | Fewer support calls | Calls per week | 120 | down | Client analytics lead | 2026-02-01 | Down to 90 | moved |\n")
    check(f"{tag}: 'moved' with no evidence fails", fired(out, "Outcome claim without evidence", "fail"))
    outs.write_text(head + "| O-7 | Fewer support calls | Calls per week | 120 | down | Client analytics lead | 2026-02-01 | "
                    "Down to 90, https://example.org/report | moved |\n")
    check(f"{tag}: 'moved' with a cited source is quiet", not fired(out, "Outcome claim without evidence")
          and not fired(out, "Outcome reading overdue"))
    outs.write_text(head)
    ships.write_text(ships_clean)


def value_suite(tag: str, out: Path, tmp: Path) -> None:
    """G9: the export counts delivery from records and tokens from transcripts, once per message; spend stays blank
    unless a person recorded it."""
    gl, sh = out / "records" / "gate-log.md", out / "records" / "ships.md"
    gl0, sh0 = gl.read_text(), sh.read_text()
    gl.write_text(gl0 + "| 2027-01-10 | Deck | 0 fail | 1 fail | 1 | 0 | not ready |\n| 2027-01-12 | Deck | 0 fail | pass | 0 | 0 | ready |\n")
    sh.write_text(sh0 + "| 2027-01-13 | Deck | v2 | Client | link | R1 | |\n")
    tr = tmp / (tag + "-transcripts")
    tr.mkdir(exist_ok=True)
    msg = {"timestamp": "2027-01-11T10:00:00Z", "message": {"id": "m1", "usage": {"input_tokens": 100, "output_tokens": 40,
           "cache_read_input_tokens": 5, "cache_creation_input_tokens": 10}}}
    (tr / "s.jsonl").write_text(json.dumps(msg) + "\n" + json.dumps(msg) + "\n")  # streamed twice, counted once
    code, txt = run([sys.executable, "scripts/export_value.py", "--transcripts", str(tr), "--out", ".harness/exports-test"], cwd=out)
    data = json.loads((out / ".harness" / "exports-test" / "value.json").read_text())
    jan = next((m for m in data["months"] if m["month"] == "2027-01"), {})
    check(f"{tag}: export counts gate runs, fails and ships from records", code == 0 and (jan.get("gate_runs"), jan.get("gate_fails"), jan.get("ships")) == (2, 1, 1), txt)
    check(f"{tag}: export counts tokens once per message", (jan.get("input_tokens"), jan.get("output_tokens"), jan.get("cache_read_tokens")) == (110, 40, 5))
    check(f"{tag}: spend is blank when nobody recorded it", jan.get("spend") == "" and (out / ".harness" / "exports-test" / "value.csv").exists())
    cfg = out / "harness.config.json"
    c0 = cfg.read_text()
    cfg.write_text(json.dumps(dict(json.loads(c0), ai_spend={"2027-01": 120.0, "currency": "USD"})))
    run([sys.executable, "scripts/export_value.py", "--no-usage", "--out", ".harness/exports-test"], cwd=out)
    jan = next(m for m in json.loads((out / ".harness" / "exports-test" / "value.json").read_text())["months"] if m["month"] == "2027-01")
    check(f"{tag}: recorded spend is reported as recorded, and --no-usage leaves tokens at zero",
          (jan["spend"], jan["currency"], jan["input_tokens"]) == (120.0, "USD", 0))
    cfg.write_text(c0)
    gl.write_text(gl0)
    sh.write_text(sh0)
    shutil.rmtree(out / ".harness" / "exports-test")


def handover_suite(tag: str, out: Path) -> None:
    """G8: handover-test moments sorted into brief or harness must name a file that exists."""
    ht = out / "records" / "handover-tests.md"
    clean = ht.read_text()
    check(f"{tag}: judgement calls are listed in docs/evolution.md", "Judgement calls left out on purpose" in (out / "docs" / "evolution.md").read_text())
    ht.write_text(clean + "| 2027-01-10 | New designer | Small brief | Sign-off order for this client | harness | |\n")
    check(f"{tag}: a harness moment with no file warns", fired(out, "Handover test", "warn"))
    ht.write_text(clean + "| 2027-01-10 | New designer | Small brief | Sign-off order | harness | docs/nowhere.md |\n")
    check(f"{tag}: a harness moment naming a missing file warns", fired(out, "Handover test", "warn"))
    ht.write_text(clean + "| 2027-01-10 | New designer | Small brief | Sign-off order | harness | CLAUDE.md |\n"
                  "| 2027-01-10 | New designer | Small brief | Which option feels right | judgement | docs/evolution.md |\n")
    check(f"{tag}: sorted moments with real files are quiet", not fired(out, "Handover test"))
    ht.write_text(clean)


def sync_suite(tag: str, out: Path, cfg: dict) -> None:
    """G7: the scaffold stamps what it made; drift_report shows what moved and what should travel; stale push-back warns."""
    origin = json.loads((out / ".harness" / "origin.json").read_text())
    check(f"{tag}: origin.json records version, date and harness file hashes",
          origin.get("version") and origin.get("generated") and "CLAUDE.md" in origin["files"]
          and not any(f.startswith(("records/", "context/", "work/")) for f in origin["files"]))
    def drift():
        return json.loads(run([sys.executable, "scripts/drift_report.py", "--json"], cwd=out)[1])
    d0 = drift()
    cm = out / "CLAUDE.md"
    clean = cm.read_text()
    cm.write_text(clean + "\n- A local rule.\n")
    d1 = drift()
    cm.write_text(clean)
    check(f"{tag}: drift report lists a changed harness file and nothing else", set(d1["changed"]) - set(d0["changed"]) == {"CLAUDE.md"}, str((d0["changed"], d1["changed"])))
    pb = out / "records" / "pushback.md"
    pb_clean = pb.read_text()
    pb.write_text(pb_clean + "| P-1 | 2026-01-05 | Sign-off chased twice | CLAUDE.md | Saves a round | proposed |\n")
    if cfg.get("role") == "master":
        check(f"{tag}: a master does not nag about push back", not fired(out, "Push back pending"))
    else:
        check(f"{tag}: push back proposed over 30 days ago warns", fired(out, "Push back pending", "warn"))
        check(f"{tag}: drift report lists the open push-back row", drift()["pushback_open"][0]["ID"] == "P-1")
    pb.write_text(pb_clean + "| P-1 | 2026-01-05 | Sign-off chased twice | CLAUDE.md | Saves a round | sent |\n")
    check(f"{tag}: a sent row is quiet", not fired(out, "Push back pending"))
    pb.write_text(pb_clean)
    (out / ".harness" / "origin.json").rename(out / ".harness" / "origin.bak")
    code, txt = run([sys.executable, "scripts/drift_report.py"], cwd=out)
    (out / ".harness" / "origin.bak").rename(out / ".harness" / "origin.json")
    check(f"{tag}: a harness without origin.json (1.0) still gets a report", code == 0 and "made before 1.1" in txt)


def prune_suite(tag: str, out: Path) -> None:
    """G2: rule hits are logged, quiet rules and an overdue review are flagged, a plain contradiction is flagged."""
    import datetime as dt
    hits = out / ".harness" / "rule-hits.jsonl"
    check(f"{tag}: a check run logs its hits", hits.exists() and '"rule": "_run"' in hits.read_text())
    check(f"{tag}: .gitattributes merges the hit log with union", "rule-hits.jsonl merge=union" in (out / ".gitattributes").read_text())
    before = hits.read_text()
    run([sys.executable, "scripts/harness_check.py", "--json", "--no-log"], cwd=out)
    check(f"{tag}: --no-log writes nothing", hits.read_text() == before)
    code, _ = run([sys.executable, "scripts/harness_check.py", "--log-hit", "G-DES-06"], cwd=out)
    code2, _ = run([sys.executable, "scripts/harness_check.py", "--log-hit", "Accessibility"], cwd=out)
    check(f"{tag}: the gate can log a rubric hit, and a non-ID is refused", code == 0 and '"G-DES-06"' in hits.read_text() and code2 == 2)
    check(f"{tag}: fewer than 60 active days lists no quiet rules", not fired(out, "Quiet rules"))
    today = dt.date.today()
    days = [(today - dt.timedelta(days=i)).isoformat() for i in range(70)]
    hits.write_text("".join(json.dumps({"date": d, "rule": "_run"}) + "\n" for d in days)
                    + json.dumps({"date": days[0], "rule": "S-02"}) + "\n")
    quiet = [f for f in sensors(out) if f["check"] == "Quiet rules"]
    check(f"{tag}: rules with no hit in 60 active days are listed, a recent hit is not",
          len(quiet) == 1 and quiet[0]["severity"] == "warn" and "S-08" in quiet[0]["evidence"] and "S-02," not in quiet[0]["evidence"])
    hits.write_text(before)
    evo = out / "docs" / "evolution.md"
    clean = evo.read_text()
    check(f"{tag}: a fresh harness is reviewed today (quiet)", f"Last reviewed: {today.isoformat()}" in clean and not fired(out, "Review overdue"))
    evo.write_text(clean.replace(f"Last reviewed: {today.isoformat()}", "Last reviewed: 2026-01-01"))
    check(f"{tag}: a review older than 35 days warns", fired(out, "Review overdue", "warn"))
    evo.write_text(clean.replace(f"Last reviewed: {today.isoformat()}\n", ""))
    check(f"{tag}: a 1.0 evolution doc without the date gets the Upgrade warning", any(
        f["check"] == "Upgrade" and "Last reviewed" in f["evidence"] for f in sensors(out)))
    evo.write_text(clean)
    check(f"{tag}: a clean harness has no contradiction", not fired(out, "Contradiction"))
    cm, ux = out / "CLAUDE.md", out / "context" / "ux-context.md"
    cm_clean, ux_clean = cm.read_text(), ux.read_text() if ux.exists() else None
    cm.write_text(cm_clean + "\n- Always use modal dialogs for confirmation.\n")
    ux.write_text((ux_clean or "") + "\n- Never use a modal dialog for confirmation; it breaks the flow.\n")
    c = [f for f in sensors(out) if f["check"] == "Contradiction"]
    check(f"{tag}: always vs never on the same thing warns", len(c) == 1 and c[0]["severity"] == "warn" and "CLAUDE.md:" in c[0]["evidence"])
    cm.write_text(cm_clean)
    if ux_clean is None:
        ux.unlink()
    else:
        ux.write_text(ux_clean)


def design_checks(tag: str, out: Path) -> None:
    """G6: contrast and target size from declared CSS, quiet without HTML or CSS, honest about what it can't measure."""
    proto = out / "work" / "prototypes" / "g6"
    proto.mkdir(parents=True, exist_ok=True)
    page = proto / "index.html"
    check(f"{tag}: no HTML or CSS, no contrast or target finding",
          not any(f["check"] in ("Contrast", "Target size") for f in sensors(out)) or
          any(p.suffix in (".html", ".css") for p in (out / "work").rglob("*") if p.parent != proto))
    page.write_text('<style>:root{--ink:#1a1a1a;--paper:#ffffff}.hint{color:#999999;background:#ffffff}'
                    '.h1{color:#949494;background-color:#fff;font-size:24px}.ok{color:var(--ink);background:var(--paper)}'
                    'button.close{width:16px;height:16px}</style><p class="ok">fine</p>')
    c = [f for f in sensors(out) if f["check"] == "Contrast"]
    check(f"{tag}: grey on white body text fails contrast, large text at 3:1 passes, a resolved variable passes",
          len(c) == 1 and c[0]["severity"] == "fail" and ".hint" in c[0]["evidence"] and ".h1" not in c[0]["evidence"]
          and ".ok" not in c[0]["evidence"])
    check(f"{tag}: a 16 px button warns on target size", fired(out, "Target size", "warn"))
    page.write_text('<style>.a{color:#ffffff;background:linear-gradient(#000,#333)}</style>'
                    '<button style="min-width:44px;min-height:44px;color:#ffffff;background:#1a1a1a">x</button>')
    c = [f for f in sensors(out) if f["check"] == "Contrast"]
    check(f"{tag}: a gradient is reported as unmeasured (warn), not passed or failed",
          len(c) == 1 and c[0]["severity"] == "warn" and "could not be measured" in c[0]["evidence"])
    check(f"{tag}: a 44 px button with good contrast is quiet on target size", not fired(out, "Target size"))
    shutil.rmtree(proto)


def calibration(tag: str, out: Path) -> None:
    """G4: every rubric criterion has a pass and a fail example; the evaluator reads them; a behaviour case checks it."""
    cal = (out / "evals" / "rubrics" / "calibration.md").read_text()
    rows = {m.group(1): (m.group(2).strip(), m.group(3).strip())
            for m in re.finditer(r"^\|\s*(G-[A-Z]{3}-\d{2})\s*\|([^|]*)\|([^|]*)\|", cal, re.M)}
    crit = set(re.findall(r"^\|\s*(G-(?:ALL|RES|DES)-\d{2})\s*\|", (out / "docs" / "gate-rubric.md").read_text(), re.M))
    missing = sorted(c for c in crit if c not in rows or not all(rows[c]))
    check(f"{tag}: every core rubric criterion has a pass and a fail example", crit and not missing, str(missing))
    check(f"{tag}: no calibration example for a criterion the rubric lacks", not set(rows) - crit, str(set(rows) - crit))
    check(f"{tag}: the evaluator reads calibration and cites the closest example",
          "calibration.md" in (out / ".claude" / "agents" / "evaluator.md").read_text() and "closest:" in
          (out / ".claude" / "agents" / "evaluator.md").read_text())
    check(f"{tag}: behaviour case B9 checks calibration", any(c["id"] == "B9" for c in json.loads(
        (out / "evals" / "cases.json").read_text())["cases"]))


def gate(root: Path, which: str, rel: str, **tool_input):
    """Run an ontology hook with real hook JSON, as Claude Code would."""
    data = {"session_id": "eval", "cwd": str(root), "tool_name": "Write" if "content" in tool_input else "Edit",
            "tool_input": dict(file_path=str(root / rel), **tool_input)}
    p = subprocess.run([sys.executable, str(root / ".claude" / "hooks" / f"ontology_{which}.py")], input=json.dumps(data),
                       capture_output=True, text=True, timeout=60, env=dict(os.environ, CLAUDE_PROJECT_DIR=str(root)))
    return p.returncode, p.stdout + p.stderr


def ontology_suite(tag: str, cfg: dict, out: Path) -> None:
    """The Ontology part: present and wired only when enabled; its gates block real rule breaks and stay out of the way
    when switched off."""
    settings = (out / ".claude" / "settings.json").read_text()
    if not cfg.get("ontology"):
        check(f"{tag}: ontology part absent when not enabled", not (out / "scripts" / "ontology").exists() and "ontology_" not in settings)
        return
    hooks = json.loads(settings)["hooks"]
    wired = all(any(f"test ! -f \"$CLAUDE_PROJECT_DIR/.claude/hooks/{s}\" ||" in h["command"] for e in hooks.get(ev, []) for h in e["hooks"])
                for ev, s in (("UserPromptSubmit", "ontology_context.py"), ("PreToolUse", "ontology_pre.py"), ("PostToolUse", "ontology_post.py")))
    check(f"{tag}: ontology hooks registered after the harness's own, guarded", wired and
          "confidential_guard" in json.dumps(hooks["PreToolUse"][0]), settings[-300:])
    code, txt = run([sys.executable, "scripts/ontology/cli.py", "check"], cwd=out)
    check(f"{tag}: ontology check is clean on a fresh harness", code == 0 and "0 finding(s)" in txt, txt[-300:])
    code, txt = run([sys.executable, "scripts/ontology/cli.py", "discernment", "--validate"], cwd=out)
    check(f"{tag}: every discernment principle, criterion and lens points at a real rule or check", code == 0, txt[-300:])
    if "research" in (cfg.get("tracks") or []):
        ins = out / "records" / "insights.md"
        row = "| I-1 | People stop at the ID step. | 4 interviews | high | no |"
        code, txt = gate(out, "pre", "records/insights.md", content=ins.read_text() + row + "\n")
        check(f"{tag}: ontology gate blocks a high-confidence claim with no evidence (R-CORE-001)", code == 2 and "R-CORE-001" in txt, txt[-300:])
    html = '<label for="national-id">National ID number</label><input id="national-id" name="national_id">\n'
    code, txt = gate(out, "pre", "work/prototypes/p/form.html", content=html)
    check(f"{tag}: ontology gate blocks an unclassified sensitive field (R-CORE-004)", code == 2 and "R-CORE-004" in txt, txt[-300:])
    sw = out / ".harness" / "ontology.json"
    on = sw.read_text()
    sw.write_text(on.replace('"enabled": true', '"enabled": false'))
    code, txt = gate(out, "pre", "work/prototypes/p/form.html", content=html)
    check(f"{tag}: ontology switched off is a no-op", code == 0 and not txt, txt[-300:])
    sw.write_text(on)
    for p in (out / ".harness" / "ledger.jsonl", out / ".harness" / ".cache"):  # leave the copy as generated
        shutil.rmtree(p, ignore_errors=True) if p.is_dir() else p.unlink() if p.exists() else None


def version_in_step() -> None:
    import importlib.util
    spec = importlib.util.spec_from_file_location("scaffold", SCAFFOLD)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mk = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())["metadata"]["version"]
    top = re.search(r"^## (\d+\.\d+\.\d+)", (REPO / "CHANGELOG.md").read_text(), re.M).group(1)
    check("scaffold VERSION, marketplace.json and the newest CHANGELOG entry agree", mod.VERSION == mk == top, f"{mod.VERSION} {mk} {top}")


def repo_hygiene(tmp: Path) -> None:
    skill_mds = [p for p in SKILL.rglob("SKILL.md")]
    check("package holds exactly one SKILL.md", len(skill_mds) == 1, ", ".join(map(str, skill_mds)))
    head = (SKILL / "SKILL.md").read_text().split("---")[1]
    desc = re.search(r"description:\s*(.+)", head).group(1)
    check("description is under 1024 characters", len(desc) < 1024, str(len(desc)))
    check("SKILL.md stays under 500 lines", (SKILL / "SKILL.md").read_text().count("\n") < 500)

    vis = REPO / "docs" / "visuals"
    copy = tmp / "visuals"
    shutil.copytree(vis, copy)
    run([sys.executable, copy / "build_visuals.py"])
    same = all((copy / f.name).read_text() == f.read_text() for f in vis.glob("*.svg"))
    check("visuals match their generator (no hand edits)", same)
    for f in vis.glob("*.svg"):
        t = f.read_text()
        check(f"{f.name}: honours reduced motion", "prefers-reduced-motion: reduce" in t)
        check(f"{f.name}: has title and description", "<title" in t and "<desc" in t)
        check(f"{f.name}: no SMIL (CSS-only motion)", "<animate" not in t)

    # The hero ring can never fall behind the parts: every part in SKILL.md's table is a label and is named in the alt text.
    parts = re.findall(r"^\| \*\*([^*]+)\*\*", (SKILL / "SKILL.md").read_text().split("## What gets built", 1)[1].split("\n## ", 1)[0], re.M)
    hero = (vis / "hero.svg").read_text()
    labels = re.findall(r'class="label">([^<]+)<', hero)
    alt = re.search(r'src="docs/visuals/hero.svg" alt="([^"]+)"', (REPO / "README.md").read_text())
    alt = alt.group(1) if alt else ""
    desc = re.search(r"<desc[^>]*>([^<]+)<", hero).group(1)
    missing = [p for p in parts if p not in labels or not re.search(r"\b%s\b" % p, alt) or not re.search(r"\b%s\b" % p, desc)]
    check("hero.svg labels and alt text name every part in SKILL.md", len(parts) >= 7 and labels == parts and not missing,
          "parts=%s labels=%s missing=%s" % (parts, labels, missing))

    src = (SKILL / "assets" / "harness-template" / "scripts" / "harness_check.py").read_text()
    names = set(re.findall(r'\badd\(\s*"([^"]+)"', src))
    ids = dict(re.findall(r'"([^"]+)": "(S-\d{2})"', src.split("SENSOR_IDS = {", 1)[1].split("}", 1)[0]))
    check("every sensor in harness_check.py has a unique S- ID", names <= set(ids) and len(set(ids.values())) == len(ids),
          "no id: %s" % sorted(names - set(ids)))

    plugin = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
    paths = [s for p in plugin["plugins"] for s in p.get("skills", [])]
    check("marketplace skill paths exist", all((REPO / s).exists() for s in paths), str(paths))


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for cfg in sorted((REPO / "evals" / "fixtures").glob("*.json")):
            fixture_suite(cfg, tmp)
        repo_hygiene(tmp)
        version_in_step()
    width = max(len(n) for n, _, _ in RESULTS)
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}" + (f"   {detail.strip()[:200]}" if not ok and detail else ""))
    fails = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f"\n{len(RESULTS) - fails}/{len(RESULTS)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
