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
    ships.write_text(ships.read_text() + "| 2026-01-10 | Deck | v1 | Client | link | R9 |\n")
    check(f"{tag}: ship without final approval fails", fired(out, "Shipped without sign-off", "fail"))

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

    if cfg.get("role") == "master":
        check(f"{tag}: project rows in a master warn", fired(out, "Work in the master", "warn"))


def interpreters() -> list[str]:
    """This Python, the default python3 and a 3.9 if the machine has one (older Macs), each once by version."""
    seen, out = set(), []
    for c in [sys.executable, shutil.which("python3"), shutil.which("python3.9"), "/usr/bin/python3"]:
        if not c or not Path(c).exists():
            continue
        code, ver = run([c, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"])
        if code == 0 and ver.strip() not in seen:
            seen.add(ver.strip())
            out.append(c)
    return out


def git(cwd: Path, *args: str) -> None:
    run(["git", "-c", "user.name=eval", "-c", "user.email=eval@example.com", *args], cwd=cwd)


def tiers_suite(tmp: Path) -> None:
    """A Core harness reports growth signals, and add_part.py grows it into Core + Automation + Ontology through the
    harness's own scripts/add_part.py, without touching existing records; the added parts' tests then pass."""
    cfg = json.loads((REPO / "evals" / "fixtures" / "agency-full.json").read_text())
    cfg.update(automation=False, ontology=False)
    cfg_path = tmp / "core.json"
    cfg_path.write_text(json.dumps(cfg))
    out = tmp / "core"
    run([sys.executable, SCAFFOLD, "--config", cfg_path, "--out", out])
    code, txt = run([sys.executable, VERIFY, out])
    check("tiers: a Core harness verifies, with no add-on files", code == 0 and "Tier: Core." in txt
          and not (out / "scripts" / "ontology").exists() and not (out / "scripts" / "automation").exists(), txt[-300:])

    def growth() -> list[str]:
        return [g["part"] for g in json.loads(run([sys.executable, "scripts/harness_check.py", "--json"], cwd=out)[1])["growth"]]
    check("tiers: a team of 3 is a growth signal for Automation", "Automation" in growth())
    brief = out / "context" / "brief.md"
    brief.write_text("# Brief\n\n## Hard constraints\n\nThe flow collects national ID numbers and must pass the "
                     "client's compliance review.\n")
    check("tiers: a regulated brief is a growth signal for Ontology", "Ontology" in growth())

    git(out, "init", "-q", "-b", "main")
    git(out, "add", "-A")
    git(out, "commit", "-q", "-m", "core")
    run(["git", "init", "-q", "--bare", tmp / "core-remote.git"])
    git(out, "remote", "add", "origin", str(tmp / "core-remote.git"))
    git(out, "push", "-q", "-u", "origin", "main")
    before = {p.name: p.read_bytes() for p in (out / "records").glob("*.md")}
    env = dict(os.environ, HARNESS_ATELIER=str(SKILL))
    adds = {}
    for part in ("ontology", "automation", "ontology"):  # the second ontology run proves re-running is safe
        p = subprocess.run([sys.executable, "scripts/add_part.py", part], cwd=out, capture_output=True, text=True,
                           env=env, timeout=120)
        adds.setdefault(part, []).append(json.loads(p.stdout) if p.returncode == 0 else {"error": p.stderr[-300:]})
    after = {p.name: p.read_bytes() for p in (out / "records").glob("*.md")}
    check("add_part: adds Ontology and Automation through the harness's own script",
          all("error" not in r for rs in adds.values() for r in rs) and adds["ontology"][0]["written"]
          and adds["automation"][0]["written"], str(adds)[:300])
    check("add_part: existing records untouched (only the new evidence record added)",
          all(after[n] == b for n, b in before.items()) and set(after) - set(before) == {"evidence.md"},
          str(sorted(set(after) - set(before))))
    again = adds["ontology"][1]
    hooks = json.loads((out / ".claude" / "settings.json").read_text())["hooks"]
    pre = json.dumps(hooks["PreToolUse"])
    wired = sum(1 for e in hooks["PreToolUse"] for h in e["hooks"] if "ontology_pre.py" in h["command"])
    check("add_part: ontology hooks wired once, after the harness's own; re-running writes nothing",
          not again["written"] and not again["changed"] and wired == 1
          and pre.index("confidential_guard") < pre.index("ontology_pre.py"),
          "written=%s changed=%s wired=%d" % (again["written"], again["changed"], wired))
    claude = (out / "CLAUDE.md").read_text()
    conf = json.loads((out / "harness.config.json").read_text())
    check("add_part: CLAUDE.md and the config name both parts",
          "<!-- part: ontology -->" in claude and "<!-- part: automation -->" in claude and "None yet" not in claude
          and conf.get("ontology") is True and conf.get("automation") is True)
    git(out, "add", "-A")
    git(out, "commit", "-q", "-m", "add parts")
    git(out, "push", "-q")
    for py in interpreters():
        _, ver = run([py, "-c", "import sys; print('%d.%d' % sys.version_info[:2])"])
        code, txt = run([py, "-m", "unittest", "discover", "-s", "evals/tests"], cwd=out)
        check(f"add_part: the harness's tests pass with the Ontology part (python {ver.strip()})", code == 0, txt[-300:])
        code, txt = run([py, "-m", "unittest", "discover", "-s", "scripts/automation"], cwd=out)
        check(f"add_part: the Automation part's tests pass (python {ver.strip()})", code == 0, txt[-300:])
    code, txt = run([sys.executable, VERIFY, out])
    check("add_part: verify passes and reports Core + Automation + Ontology",
          code == 0 and "Tier: Core + Automation + Ontology." in txt, txt[-300:])
    check("add_part: growth signals clear once the parts are added", not growth())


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

    # Part names and tiers can't drift apart: SKILL.md's table, the README's table, the hero ring, the verifier and the
    # scaffold all say the same thing.
    readme = (REPO / "README.md").read_text()
    def table(text: str, heading: str) -> list[tuple[str, str]]:
        block = text.split(heading, 1)[1].split("\n## ", 1)[0].split("\n### ", 1)[0]
        return re.findall(r"^\| \*\*([^*]+)\*\*[^|]*\| (Core|Add-on)\b[^|]*\|", block, re.M)
    skill_rows, readme_rows = table((SKILL / "SKILL.md").read_text(), "## What gets built"), table(readme, "## What it builds")
    hero_tiers = re.findall(r'class="node (core|addon)"', hero)
    sys.path.insert(0, str(SKILL / "scripts"))
    import scaffold as S
    import verify_harness as V
    core = [n for n, t in skill_rows if t == "Core"]
    addons = [n for n, t in skill_rows if t == "Add-on"]
    check("part names match across SKILL.md, README and the hero", len(skill_rows) == 7 and skill_rows == readme_rows
          and labels == [n for n, _ in skill_rows], "skill=%s readme=%s hero=%s" % (skill_rows, readme_rows, labels))
    check("tiers match across SKILL.md, README, the hero, the scaffold and the verifier",
          core == S.CORE == V.CORE and addons == list(S.ADDONS)
          and hero_tiers == ["core" if t == "Core" else "addon" for _, t in skill_rows],
          "core=%s addons=%s scaffold=%s/%s verify=%s hero=%s" % (core, addons, S.CORE, list(S.ADDONS), V.CORE, hero_tiers))

    # The other diagrams can't fall behind the Ontology part either: each names its piece in a label or its <desc>.
    for name, terms in (("checks", ["write gate", "ontology", "discernment"]),
                        ("loop", ["learning", "a person confirms", "point of view"]),
                        ("evals", ["ontology", "adversarial", "meta-harness"])):
        text = re.sub(r"<style>.*?</style>", " ", (vis / f"{name}.svg").read_text(), flags=re.S)
        text = re.sub(r"<[^>]+>", " ", text).lower()
        gone = [t for t in terms if t not in text]
        check(f"{name}.svg shows what Automation and Ontology add ({', '.join(terms)})", not gone, "missing: %s" % gone)

    plugin = json.loads((REPO / ".claude-plugin" / "marketplace.json").read_text())
    paths = [s for p in plugin["plugins"] for s in p.get("skills", [])]
    check("marketplace skill paths exist", all((REPO / s).exists() for s in paths), str(paths))


def main() -> int:
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        for cfg in sorted((REPO / "evals" / "fixtures").glob("*.json")):
            fixture_suite(cfg, tmp)
        tiers_suite(tmp)
        repo_hygiene(tmp)
    width = max(len(n) for n, _, _ in RESULTS)
    for name, ok, detail in RESULTS:
        print(f"{'PASS' if ok else 'FAIL'}  {name.ljust(width)}" + (f"   {detail.strip()[:200]}" if not ok and detail else ""))
    fails = sum(1 for _, ok, _ in RESULTS if not ok)
    print(f"\n{len(RESULTS) - fails}/{len(RESULTS)} passed")
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
