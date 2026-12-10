#!/usr/bin/env python3
"""Add a part to this harness when it outgrows its tier.

    python3 scripts/add_part.py automation|ontology [--dry-run]

The part's files ship with the harness-atelier skill, so this finds the skill and runs its add_part.py on
this folder. It never overwrites a file and never edits an existing record. If the skill isn't found, set
HARNESS_ATELIER to the skill's folder (the one holding SKILL.md) and run it again.
"""
from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def find_skill() -> Path | None:
    home = Path.home()
    candidates = [os.environ.get("HARNESS_ATELIER", ""), str(ROOT / ".claude" / "skills" / "harness-atelier"),
                  str(home / ".claude" / "skills" / "harness-atelier")]
    candidates += sorted(str(p) for p in (home / ".claude" / "plugins").glob("**/skills/harness-atelier"))
    for c in candidates:
        if c and (Path(c) / "scripts" / "add_part.py").exists():
            return Path(c)
    return None


def main() -> int:
    skill = find_skill()
    if skill is None:
        print("Couldn't find the harness-atelier skill. Install it, or set HARNESS_ATELIER to its folder, "
              "then run this again.", file=sys.stderr)
        return 2
    return subprocess.call([sys.executable, str(skill / "scripts" / "add_part.py"), str(ROOT)] + sys.argv[1:])


if __name__ == "__main__":
    sys.exit(main())
