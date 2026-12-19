#!/usr/bin/env python3
"""Drift report: how far this harness has moved from what was generated, and what it learned.

  python3 scripts/drift_report.py [--json]

Reads .harness/origin.json (written by the scaffold: harness-atelier version, date, and a hash of every harness
file it wrote) and records/pushback.md. Lists harness files changed, removed or added since then, and push-back
rows not yet accepted or declined. Read only. A harness made before 1.1 has no origin.json: the report says so and
still lists the push-back rows if the record exists.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records as R  # noqa: E402

HARNESS = ("CLAUDE.md", "AGENTS.md", ".claude/", "docs/", "scripts/", "evals/", ".harness/schema.json")


def sha(p: Path) -> str:
    return hashlib.sha1(p.read_bytes()).hexdigest()[:12]


def report() -> dict:
    origin_p = R.ROOT / ".harness" / "origin.json"
    origin = json.loads(origin_p.read_text(encoding="utf-8")) if origin_p.exists() else {}
    files = origin.get("files", {})
    changed = sorted(f for f, h in files.items() if (R.ROOT / f).exists() and sha(R.ROOT / f) != h)
    removed = sorted(f for f in files if not (R.ROOT / f).exists())
    now = {str(p.relative_to(R.ROOT)) for p in R.ROOT.rglob("*") if p.is_file() and "__pycache__" not in p.parts
           and ".cache" not in p.parts}
    added = sorted(f for f in now - set(files) if f.startswith(HARNESS) and origin) if origin else []
    _, rows = R.read_table(R.ROOT / "records" / "pushback.md")
    open_rows = [r for r in rows if r.get("Status", "").strip().lower() not in ("accepted", "declined")]
    return {"version": origin.get("version", "unknown (made before 1.1)"), "generated": origin.get("generated", ""),
            "changed": changed, "removed": removed, "added": added, "pushback_open": open_rows,
            "pushback_total": len(rows)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    r = report()
    if ap.parse_args().json:
        print(json.dumps(r, indent=2))
        return 0
    print(f"# Drift report\n\nMade with harness-atelier {r['version']}" + (f" on {r['generated']}" if r["generated"] else "") + ".\n")
    for k, label in (("changed", "Harness files changed here"), ("removed", "Removed"), ("added", "Added")):
        print(f"## {label} ({len(r[k])})\n" + ("\n".join(f"- `{f}`" for f in r[k]) or "None.") + "\n")
    print(f"## Push back not yet decided ({len(r['pushback_open'])} of {r['pushback_total']})")
    print("\n".join(f"- {x.get('ID')}: {x.get('Learning')} ({x.get('Status') or 'no status'})" for x in r["pushback_open"]) or "None.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
