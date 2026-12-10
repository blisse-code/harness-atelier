#!/usr/bin/env python3
"""Add an add-on part to a harness that already exists.

    python3 add_part.py <harness folder> automation|ontology [--dry-run]

A generated harness calls this through its own scripts/add_part.py. Same promises as the scaffold:
  * It never overwrites a file and never edits an existing record (a part's new, empty record is added).
  * It refuses to write inside the skill's own folder.
  * Re-running is safe: every step checks before it writes.
What it does:
  1. copies the part's files that aren't there yet (track-specific files follow the harness's tracks);
  2. Ontology: registers its three hooks in .claude/settings.json after the harness's own, and adds the
     evidence record and the `pov` confidence to .harness/schema.json when there is a research track;
  3. switches the part on in harness.config.json;
  4. adds the part's line to CLAUDE.md under "Add-on parts".
Standard library only.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import scaffold as S  # noqa: E402

NEXT = {
    "ontology": ["python3 -m unittest discover -s evals/tests", "python3 scripts/ontology/cli.py check",
                 "make a project pack: python3 scripts/ontology/cli.py new-pack <name> (references/ontology.md)"],
    "automation": ["adapt scripts/automation/meta.py and improve.py to this harness (references/automation.md)",
                   "python3 -m unittest discover -s scripts/automation (needs git with at least one commit)"],
}


def add_line_to_claude_md(text: str, key: str) -> str:
    marker = f"<!-- part: {key} -->"
    if marker in text:
        return text
    line = S.ADDON_LINES[key] + " " + marker
    head = "## Add-on parts\n"
    if head not in text:
        return text.rstrip("\n") + f"\n\n{head}\n{line}\n"
    before, after = text.split(head, 1)
    after = after.lstrip("\n")
    if after.startswith("None yet:"):
        after = (after.split("\n", 1)[1] if "\n" in after else "").lstrip("\n")
    sep = "" if after.startswith("- ") else "\n"  # keep the list together, and the footer sentence apart from it
    return f"{before}{head}\n{line}\n{sep}{after}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("harness")
    ap.add_argument("part", choices=sorted(S.ADDON_SOURCES))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    root, key, dry = Path(a.harness).expanduser().resolve(), a.part, a.dry_run
    if root == S.SKILL_DIR or S.SKILL_DIR in root.parents:
        print(f"Refusing: {root} is inside the skill's own folder.", file=sys.stderr)
        return 2
    cfg_path = root / "harness.config.json"
    if not cfg_path.exists():
        print(f"{root} has no harness.config.json: not a harness built by this skill.", file=sys.stderr)
        return 2
    cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
    report = {"harness": str(root), "part": key, "written": [], "kept_existing": [], "changed": [], "dry_run": dry}

    for src, rel in S.part_sources(key):
        if not S.include(rel, cfg):
            continue
        dst = root / rel
        if dst.exists():
            report["kept_existing"].append(rel)
            continue
        report["written"].append(rel)
        if not dry:
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src, dst)
            if dst.suffix in {".py", ".sh"}:
                dst.chmod(0o755)

    def update(rel: str, new_text: str) -> None:
        p = root / rel
        if p.exists() and p.read_text(encoding="utf-8") == new_text:
            return
        report["changed"].append(rel)
        if not dry:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(new_text, encoding="utf-8")

    if key == "ontology":
        sp = root / ".claude" / "settings.json"
        if sp.exists():
            update(".claude/settings.json", S.add_ontology_hooks(sp.read_text(encoding="utf-8")))
        schema_path = root / ".harness" / "schema.json"
        if schema_path.exists():
            schema = json.loads(schema_path.read_text(encoding="utf-8"))
            want = S.build_schema(cfg.get("tracks") or [], True)["records"]
            recs = schema.setdefault("records", {})
            for name, spec in want.items():
                if name not in recs:
                    recs[name] = spec
            ins = recs.get("insights")
            if ins and "pov" not in ins.get("statuses", []):
                ins.setdefault("statuses", []).append("pov")
            update(".harness/schema.json", json.dumps(schema, indent=2) + "\n")

    if not cfg.get(key):
        cfg[key] = True
        update("harness.config.json", json.dumps(cfg, indent=2) + "\n")
    cm = root / "CLAUDE.md"
    if cm.exists():
        update("CLAUDE.md", add_line_to_claude_md(cm.read_text(encoding="utf-8"), key))

    report["next"] = NEXT[key]
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
