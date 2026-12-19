#!/usr/bin/env python3
"""Export what AI work on this project used and what it delivered, per month, for a leadership view.

  python3 scripts/export_value.py [--out .harness/exports] [--transcripts DIR] [--no-usage]

Writes value.json and value.csv. Every number comes from a record or a local file; nothing is estimated.
- Delivery: gate runs and fails (records/gate-log.md), shipments (records/ships.md), sessions with a handover
  (records/handovers.md), outcome readings by verdict and those still due (records/outcomes.md).
- Usage: Claude Code tokens from this machine's session transcripts for this folder (~/.claude/projects/<folder>),
  counted once per message. Other machines and other tools are not seen; the export says so.
- Cost: only what a person recorded in harness.config.json "ai_spend": {"2027-01": 120.0, "currency": "USD"}.
  Months with no recorded spend stay blank. Never derived from tokens.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import records as R  # noqa: E402

FIELDS = ["month", "sessions", "gate_runs", "gate_fails", "ships", "outcomes_moved", "outcomes_flat", "outcomes_worse",
          "outcomes_unreadable", "outcomes_due", "input_tokens", "output_tokens", "cache_read_tokens", "spend", "currency"]
MONTH = re.compile(r"(?<!\d)(\d{4}-\d{2})-\d{2}(?!\d)")  # also inside ISO timestamps (2027-01-11T10:00)


def month_of(s: str) -> str:
    m = MONTH.search(s or "")
    return m.group(1) if m else ""


def transcripts_dir() -> Path:
    return Path.home() / ".claude" / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(R.ROOT.resolve()))


def usage(folder: Path) -> dict:
    out, seen = defaultdict(lambda: defaultdict(int)), set()
    for f in sorted(folder.glob("*.jsonl")) if folder.exists() else []:
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            if '"usage"' not in line:
                continue
            try:
                d = json.loads(line)
            except ValueError:
                continue
            msg = d.get("message") or {}
            u, mid = msg.get("usage"), msg.get("id") or d.get("uuid")
            if not isinstance(u, dict) or mid in seen:
                continue
            seen.add(mid)
            m = month_of(d.get("timestamp", ""))
            out[m]["input_tokens"] += int(u.get("input_tokens") or 0) + int(u.get("cache_creation_input_tokens") or 0)
            out[m]["output_tokens"] += int(u.get("output_tokens") or 0)
            out[m]["cache_read_tokens"] += int(u.get("cache_read_input_tokens") or 0)
    return out


def build(transcripts: Path | None) -> dict:
    rows = defaultdict(lambda: defaultdict(int))
    _, gates = R.read_table(R.ROOT / "records" / "gate-log.md")
    for g in gates:
        m = month_of(g.get("Date", ""))
        rows[m]["gate_runs"] += 1
        rows[m]["gate_fails"] += 1 if g.get("Verdict", "").strip().lower() == "not ready" else 0
    for s in R.read_table(R.ROOT / "records" / "ships.md")[1]:
        rows[month_of(s.get("Date", ""))]["ships"] += 1
    hp = R.ROOT / "records" / "handovers.md"
    for h in re.findall(r"(?m)^###\s.*?(\d{4}-\d{2}-\d{2})", hp.read_text(encoding="utf-8")) if hp.exists() else []:
        rows[month_of(h)]["sessions"] += 1
    today = dt.date.today().isoformat()
    for o in R.read_table(R.ROOT / "records" / "outcomes.md")[1]:
        v, when = o.get("Verdict", "").strip().lower(), o.get("Read on", "")
        if v in ("moved", "flat", "worse", "unreadable"):
            rows[month_of(when) or month_of(today)]["outcomes_" + v] += 1
        elif MONTH.search(when) and when[:10] <= today:
            rows[month_of(today)]["outcomes_due"] += 1
    used = usage(transcripts) if transcripts else {}
    for m, u in used.items():
        for k, n in u.items():
            rows[m][k] += n
    cfg_p = R.ROOT / "harness.config.json"
    spend = (json.loads(cfg_p.read_text(encoding="utf-8")).get("ai_spend") or {}) if cfg_p.exists() else {}
    months = sorted(m for m in rows if m)
    table = []
    for m in months:
        r = {k: rows[m].get(k, 0) for k in FIELDS if k not in ("month", "spend", "currency")}
        r.update(month=m, spend=spend.get(m, ""), currency=spend.get("currency", "") if m in spend else "")
        table.append(r)
    return {"project": R.ROOT.name, "generated": today, "months": table,
            "usage_source": (str(transcripts) if transcripts and transcripts.exists() else "none found on this machine")
            if transcripts else "skipped (--no-usage)",
            "limits": ["Usage counts Claude Code sessions on this machine only.",
                       "Spend is blank unless a person recorded it in harness.config.json ai_spend.",
                       "An outcome reading shows whether a signal moved, not that the work caused it."]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=".harness/exports")
    ap.add_argument("--transcripts", help="folder of session transcripts (default: this folder's in ~/.claude/projects)")
    ap.add_argument("--no-usage", action="store_true")
    a = ap.parse_args()
    data = build(None if a.no_usage else Path(a.transcripts) if a.transcripts else transcripts_dir())
    out = R.ROOT / a.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "value.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    with (out / "value.csv").open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(data["months"])
    print(f"Wrote {out / 'value.json'} and value.csv: {len(data['months'])} month(s); usage from {data['usage_source']}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
