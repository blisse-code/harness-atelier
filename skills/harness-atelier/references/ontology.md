# Ontology: the seventh part

Read this before adding the part to a harness, or when a gate surprises someone.

## What it is

The records stay the truth: Markdown tables people edit by hand. The ontology part reads them into a small typed graph (claims, evidence, decisions, constraints, actions, data fields, rationales) and uses that graph three ways:

1. **Gates.** A `PreToolUse` hook checks the rows or prototype fields a write adds against shapes and rules, and blocks a rule break before it lands. A `PostToolUse` hook re-reads the file into the graph with provenance (who, which session, when), fact-checks it against the rest of the graph, and logs the decision to an append-only ledger.
2. **Context.** A `UserPromptSubmit` hook finds the records that match a prompt (full-text search plus a 1–2 hop walk along the graph's relations) and adds them, capped at 1,500 characters and labelled as data, so Claude sees the evidence, constraints and prior decisions behind what it's about to touch.
3. **A learning loop.** Problems a person resolves become learnings that prevent, foresee or fix the same problem next time, and generic ones can travel to every project started from a master.

Use it for regulated or traceability-heavy work: anywhere an auditor, a compliance team or a client's legal review may ask "where did this claim come from, who decided this, and why is this field shown like that?". Leave it off for light work; the harness is complete without it. The interview asks (`references/interview.md`, round 3); the config field is `"ontology": true`.

## Tiers, and why Tier A

| Tier | Stack | Gives | Costs |
|---|---|---|---|
| **A (built)** | Python standard library: JSON-LD files read as plain JSON, a SHACL-subset validator, a rule engine we own, SQLite with FTS5 | Deterministic, auditable checks; hundreds to thousands of records; runs on any designer's laptop | No OWL reasoning beyond what we implement; no SPARQL; no vector search |
| B | pySHACL, RDFLib, a triple store | Full SHACL, SPARQL, OWL reasoning | An install step per machine |
| C | A graph database or hosted knowledge graph | Scale, multi-project queries | A server, an account, and project text leaving the machine |

Tier A, because:

- **Standard library only is a hard constraint.** Generated harnesses run on designers' laptops with no package installs, and Python 3.9 must work (older Macs). Every extra install is a step this audience fails at (`references/lessons.md`).
- **The scale is small.** A project has hundreds of records, not millions of triples.
- **Determinism is the point.** A rule engine we own is easier to make deterministic, explain in a block message, and audit than a general reasoner.
- **No embeddings.** Retrieval is text plus graph walk. Embeddings need a model download or sending project text to an API, which a regulated client may not allow. Nothing leaves the machine.

The path to Tier B stays clean: every term maps to a standard IRI through `@context` (SKOS for terms and synonyms, PROV-O for provenance, ODRL for prohibitions and duties, Schema.org, FOAF), and shapes use SHACL property names (`sh:targetClass`, `sh:path`, `sh:minCount`, `sh:maxCount`, `sh:in`, `sh:pattern`, `sh:datatype`, `sh:class`), so a project that installs pySHACL can run them unchanged.

## Layout in a generated harness

```
ontologies/core/            classes and relations, shapes, policies (R-CORE-001..007) with default modes
ontologies/packs/_template/ starter pack: sensitivity levels, generic personal-data fields, restrictions and their rules
scripts/ontology/           kg (SQLite store), ingest (records -> graph), shapes, policy, fields, gate, context,
                            reasoning, learnings, packs, audit, sdk, cli
.claude/hooks/ontology_pre.py, ontology_post.py, ontology_context.py
.harness/ontology.json      the switch: enabled, pack, per-rule mode
.harness/sources.json       sources outside the repo that evidence may cite (source:<id>)
.harness/ledger.jsonl       append-only audit ledger (committed)
.harness/.cache/ontology.sqlite   the store (gitignored, rebuilt from the records)
records/evidence.md         E- rows (research track)
learnings/                  drafts.jsonl, active.jsonl, generic-export.jsonl, README.md (the format)
docs/ontology.md            for the team: rules, block messages, debugging, packs, SDK
evals/tests/test_ontology.py   unit and adversarial tests, stand-in records, no model
```

`scripts/scaffold.py` copies `assets/ontology/` when the config enables the part, adds `pov` to the insights' Confidence words and an `evidence` record to `.harness/schema.json`, and appends three hook entries to the generated `.claude/settings.json` after the harness's own:

```json
"UserPromptSubmit": [{"hooks": [{"type": "command", "command": "test ! -f \"$CLAUDE_PROJECT_DIR/.claude/hooks/ontology_context.py\" || python3 \"$CLAUDE_PROJECT_DIR/.claude/hooks/ontology_context.py\"", "timeout": 30}]}],
"PreToolUse":  [ …the confidentiality guard…, {"matcher": "Write|Edit|MultiEdit", "hooks": [{… ontology_pre.py …}]}],
"PostToolUse": [{"matcher": "Write|Edit|MultiEdit", "hooks": [{… ontology_post.py …}]}]
```

The `test ! -f … ||` guard keeps sessions working if someone deletes the scripts. If `settings.json` already existed, the scaffold never touches it and its report says `ontology_hooks: not added`: add the three entries by hand. `verify_harness.py` scores the part (files present, hooks registered) and runs its tests.

## Rules

| Rule | Default | Checks | Why this mode |
|---|---|---|---|
| R-CORE-001 | block | A claim with Confidence high, or marked In ux-context yes, cites at least one `E-` row whose Source resolves to a repo file or a registered source; every cited `E-` exists | An unverified claim stated as fact is the failure that matters most in regulated work; it blocks from day one |
| R-CORE-002 | warn | A decision that supersedes another says why | Warn until false alarms are measured on real records |
| R-CORE-003 | warn | A recommendation in a deliverable cites an insight (`I-n`); a cited point of view is labelled as one | Same |
| R-CORE-004 | block | A sensitive field newly in a prototype is classified in the pack | Sensitive data is modelled, not banned (below) |
| R-CORE-005 | warn | A change doesn't contradict an active claim or cite a superseded decision | Same as 002 |
| R-CORE-006 | alert | A point of view is owned by a person on the team, with a rationale and a revisit date | Intuition is allowed, owned and visible (below) |
| R-CORE-007 | warn | A new decision says why (Basis) | Same as 002 |
| SHAPE | block | Rows match the shapes (ID patterns, allowed words, dates) | A malformed row blinds every reader |

Every block is one JSON payload: `violation_type, rule_id, subject (file#row), expected_shape_or_policy, found, remediation_hint`. The pre gate blocks with exit 2 and the payload on stderr; the post gate returns `{"decision": "block", "reason": …}` so Claude fixes it next turn. Warnings come back as `additionalContext` and the write goes ahead. Both gates fail **open** on their own crash (logged to `.harness/.cache/ontology-errors.log`; a bug must never stop a session) and fail **closed** on a rule break. `"enabled": false` in `.harness/ontology.json` turns everything off in one edit; each rule can be set to `block`, `warn`, `alert` or `off`.

**Sensitive data is modelled, not banned.** Prototypes may show personal and regulated fields (name, national ID, email, phone, date of birth, payment). Each field is an entity with relationships: `DataField —hasSensitivity→ SensitivityLevel` (from the pack's SKOS taxonomy), `—hasRestriction→ Restriction` (mask on display, no autofill from cache, consent required, retention limit), each restriction `—requiresDisplay→ DisplayRule`, `—triggersError→ ErrorRule`, `—requiresInstruction→ BuildInstruction`, plus `—governedBy→ Regulation` and `—appearsIn→` the prototype file and field. A deterministic evaluator turns these into a field-requirements checklist per screen (`cli.py fields --screen <page>`): QA checks the prototype against it and the hand-off spec draws its build instructions from it. The gate blocks only a sensitive field that appears in a prototype **without** its classification, and names the missing tags.

## Points of view

Design work sometimes moves on a hunch, and a harness that only allows evidenced claims pushes people to dress hunches up as evidence. So a point of view is a first-class claim: Confidence `pov`, and in the Evidence cell `[PoV: <owner>; why: <one line>; revisit: YYYY-MM-DD]`. The gate lets it through with an alert and logs it as owned by that person. It blocks when the owner is missing or isn't on the team (Claude and agents can't own a view), when there's no rationale, or when Claude writes it for someone who isn't running the session and wasn't named in the prompt (the session's person is `HARNESS_USER`, else `git config harness.user`; the prompt comes from the context hook). Cited in a deliverable it must be labelled as ours (R-CORE-003). Past its revisit date it shows as overdue in `cli.py pov`; linking evidence (`cli.py link-claim-evidence`) turns it into an evidenced claim while the ledger keeps the original.

## Reasoning capture

Every gate finding, SDK action, point of view and learning carries a reasoning block (`why`, `options_considered`, `constraints`, `considerations`, `decided_by`, `sources`, `transcript_ref`), stored in the ledger and in the graph as a `Rationale` node linked `explainedBy` / `prov:wasInformedBy`. It comes, in order, from the person's own words (a resolution, a note, `--why`, answers to the learning questions); from Claude's **visible** text in the same turn, read from the session transcript, keeping only sentences that state a reason; otherwise nothing, flagged "reasoning missing" for a person to fill in. Claude's hidden thinking is never read or stored, and reasoning nobody gave is never invented. The audit export (`cli.py ledger --export md|csv`) shows the why next to the what, and `--verify` checks the ledger's hash chain is unbroken.

## The learning loop

Problem → resolvedBy → Resolution → yields → Learning. A draft appears when a feedback row moves to resolved with its Resolution, or a failure-register row in `docs/evolution.md` moves to fixed (and `cli.py learnings seed` drafts the fixed rows already there). The post gate tells Claude to ask the resolver four multiple-choice questions: why the fix won, generic or project-only, can a check stop it, is the fix safe to automate. Only the resolver or a lead makes it active. An active learning has up to three bindings: **prevention** (a pattern on a file glob that the pre gate blocks, rule id `L-n`), **foresight** (a pattern that warns "Seen before: … fixed by … because …", also listed by `harness_check.py`), and **autoresolve** (a find-and-replace applied after a write only when a person marked it safe; otherwise offered as a suggestion; always logged).

**Master inheritance.** `cli.py learnings export-generic` writes the active, `scope: generic` learnings to `learnings/generic-export.jsonl`, stripped of team names, the owner, the harness name, figures and every term in `.harness/confidential.txt` and `.harness/confidential.local.txt`, then checked again against those lists. Collect these in the master's `learnings/generic-export.jsonl`. A project copied from the master loads that file as `learnings/active.jsonl` (status `seed-active`) the first time the ontology runs, so prevention, foresight and autoresolve are on from day one. A master never activates its own export.

## Adopting it mid-project

1. Set `"ontology": true` in `harness.config.json` and copy `assets/ontology/` into the harness by hand (the scaffold never overwrites, so it won't add hooks to an existing `settings.json`); add the three hook entries above.
2. `python3 scripts/ontology/cli.py migrate-evidence` proposes `E-` rows from the file paths already in insights' Evidence cells and lists the citations that don't resolve; a person fixes those, then `--apply`.
3. `python3 scripts/ontology/cli.py check` runs every rule over every record, deliverable and prototype file. Count the false alarms per rule before you leave anything on `block`.

## Pitfalls found in the pilot

The part ran live on a regulated client project before it was packaged here. What it taught:

- **R-CORE-003 false alarms on internal "Recommended action" columns.** The first recommendation detector matched any column starting "Recommend". Internal to-do tables ("Finding | Recommended action") raised dozens of warnings in one check run, which teaches people to ignore the rule. It now matches only a column named exactly "Recommendation(s)", bullets under a Recommendation(s) heading, and lines starting "Recommendation:". A test pins it (`test_recommended_action_column_is_not_a_recommendation`).
- **Decision-citation formats.** The pilot's decisions were dated sections, and records cited them as "DECISIONS 2026-11-23", "DECISIONS.md, 23 Nov" and other variants; each new format silently stopped R-CORE-005 seeing a superseded decision. Here decisions are table rows with IDs and are cited by ID (`D4`), with superseding written as `supersedes D4` on the new row or `Superseded by D9` on the old one. If a team cites decisions another way, extend `ingest.py`'s patterns and add a test for that format before trusting R-CORE-005.
- **Hook test isolation.** A test that set `os.environ["CLAUDE_PROJECT_DIR"]` to its temp copy leaked into every test module that ran after it, so later hook tests ran against the wrong folder and passed or failed for the wrong reason. The tests here never set `os.environ`: each passes its own copy's path and builds the hook's environment per call. Keep it that way in any test you add.
- **Hooks crash open, rules fail closed.** Keep both. A gate that can stop a session on its own bug gets switched off within a day.
- **Evidence that resolved once can stop resolving.** A file deleted after its `E-` row was written makes every high claim citing it fail at the next write to that claim. That is intended; the hint says which file.
- **Shortcut: working days skip weekends only.** Revisit dates don't know about holidays or leave. Upgrade `sdk.add_workdays` if the team keeps a calendar in the repo.

## Decisions behind it (recorded when the part was planned)

1. Released as part of the skill, not pushed into anyone's master harness; one live project piloted it first, behind the per-repo switch, so it could be turned off in one edit.
2. Retrieval is text plus graph only. No embeddings; no project text leaves the machine.
3. Mixed strictness: R-CORE-001 blocks from day one; the rest warn and log until false alarms are measured.
4. Sensitive data is modelled, not banned: fields carry sensitivity and restriction tags, QA derives its checklist from them, and the gate blocks only an unclassified sensitive field (R-CORE-004).
5. Evidence gets its own record (`records/evidence.md`, `E-` IDs), with a migration helper for projects that cited files directly.
