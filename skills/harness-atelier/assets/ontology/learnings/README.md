# Learnings

Every problem a person resolves can become a learning: Problem → resolvedBy → Resolution → yields → Learning. Claude drafts it; only a person confirms it.

| File | Holds | Written by |
|---|---|---|
| `drafts.jsonl` | Proposed learnings waiting for the resolver's answers | the post-write gate, `cli.py learnings seed` |
| `active.jsonl` | Confirmed learnings, whose bindings are on | `cli.py learnings approve L-n --by <name>` (the resolver or a lead) |
| `generic-export.jsonl` | Active learnings with scope `generic`, stripped of people, names, figures and confidential terms | `cli.py learnings export-generic` |

## When a draft appears

- A row in `records/feedback.md` moves to resolved with its Resolution filled in.
- A row in the failure register (`docs/evolution.md`) moves to fixed with its fix named.
- `cli.py learnings seed` drafts one per fixed row already in the register.

The gate then asks the resolver four multiple-choice questions: why the fix won, whether it could happen on other projects, whether a check can stop it, whether the fix is safe to apply automatically. Record the answers with `cli.py learnings answer L-n --by <name> --why "…" --scope generic|project [--prevention '{…}'] [--foresight '{…}'] [--autoresolve '{…}']`. Reasoning nobody gave stays empty and is flagged, never filled in.

## One line per learning (JSON)

```json
{"id": "L-1", "status": "draft | active | rejected | seed-active",
 "problem": {"statement": "…", "signal": "how it showed up"},
 "resolution": {"fix": "…", "resolver": "<name>"},
 "reasoning": {"why": "…", "options_considered": [], "constraints": [], "considerations": [], "decided_by": "", "sources": [], "transcript_ref": {}, "missing": false},
 "scope": "project | generic",
 "prevention": {"file_glob": "work/prototypes/*/*.html", "pattern": "<regex>", "message": "…"},
 "foresight": {"file_glob": "…", "pattern": "<regex>", "message": "…"},
 "autoresolve": {"mode": "none | suggest | safe", "file_glob": "…", "find": "<regex>", "replace": "…", "approved_by": "<name>"},
 "derivedFrom": ["records/feedback.md#F3"]}
```

- **prevention:** the pre-write gate blocks a write that adds the pattern (rule id `L-n`).
- **foresight:** the gate warns ("Seen before: … fixed by … because …") and `scripts/harness_check.py` lists files where the pattern matches now.
- **autoresolve:** applied after a write only when a person marked it `safe`; always logged. Otherwise it is offered as a suggestion.

## Inheritance from a master

In a master harness, collect the generic exports of finished projects into `learnings/generic-export.jsonl`. A project copied from the master loads that file as `active.jsonl` (status `seed-active`) the first time the ontology runs, so its prevention, foresight and autoresolve bindings are on from day one. A master never activates its own export.
