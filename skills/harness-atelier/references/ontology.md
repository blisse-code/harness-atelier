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
ontologies/core/            classes and relations, shapes, policies (R-CORE-001..012) with default modes, discernment.jsonld (means of knowledge, criteria, lenses)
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
| R-CORE-008 | warn | A high-confidence claim rests on observation or the authority's own word (weight 0.8 or more), or on n of 3 or more weaker sources; a brief or plan is never evidence | Measured on a live project: 3 hits, 2 of them a mislabelled source type that one record fix cleared |
| R-CORE-009 | warn; block when every cited claim is missing or rejected | A recommendation cites at least one Proven_Real claim (exists, not rejected, medium or high, evidence weight 0.5 or more) | The block case can never be legitimate; the rest is judgement |
| R-CORE-010 | warn | A task, decision or recommendation that calls itself a workaround, quick fix or "for now" names its durable fix (an ID or a dated follow-up) | 0 false alarms over the live project's interim markers |
| R-CORE-011 | warn | A claim that something is absent says what was searched (n=… or the set looked at) | 0 false alarms over 11 absence claims |
| R-CORE-012 | warn | A recommendation in a deliverable cites the outcome it serves (`O-n` from `records/outcomes.md`) | New in 1.1; warn until false alarms are measured on real records |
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

## Graph v2: one graph, tagged by concept

The first version read only the records. On a live project that left the context hook guessing: it matched shared words and injected old decisions about the harness itself into prompts that had nothing to do with them. Version 2 puts everything into one graph and ranks by meaning first.

- **What's in it:** the records, plus change requests, gate runs (as findings that check a deliverable), team availability (an `Absence` per row and `unavailableOn` edges per person and day, which the working-day maths reads), the team (`Stakeholder` nodes), learnings (`Problem → Resolution → Learning`, explained by a `Rationale`), every ledger entry (a `GateEvent` about its subject) and the pack taxonomy (`Concept` nodes). A record ID cited in any cell becomes an edge; a task's Source `addresses` the feedback it answers; a point of view can sit on a decision row and `concerns` it.
- **Concept tagging** (`scripts/ontology/concepts.py`): every node gets `about` edges to the pack concepts its text names, from each concept's label, altLabels and hiddenLabels, with light normalisation (case, plurals, hyphens, the pack's `abbreviations`); two-letter acronyms match only in capitals, and a field's hiddenLabels (code keys) never tag prose. Broader concepts come along. `cli.py concepts <text>`, `cli.py about <concept>`.
- **The relevance rule** (`context.py`): inject only when the prompt names a specific concept (one that tags under about 20% of nodes) or at least two distinctive words (rare in the graph, weighted by inverse document frequency; a teammate's name counts), and the best hit clears a score threshold. Harness words ("decision", "hook", "dashboard", "session") weigh little and never count as distinctive. Closed and superseded items weigh less; a learning counts only once active. Harness notifications, task results and reports relayed from other sessions get nothing. A small new graph gets a looser bar (up to 25% of nodes) that tightens to 8% from about 100 nodes. `cli.py context "<prompt>"` shows the analysis.
- **Measured:** on the pilot's labelled set of 18 prompts, precision went from 0.40 to 1.00 and recall from 0.67 to 1.00. The template ships its own labelled set (`evals/tests/test_ontology_graph_v2.py`, 14 prompts: harness talk and chat that must get nothing, and phrasings that must reach the right record); keep adding the misfires people notice.
- **Incremental:** a file is re-read only when its mtime changes; a changed taxonomy re-tags everything; a store from an older schema is dropped and rebuilt (`kg.VERSION`).

## Discernment layer

Rules R-CORE-001 to 007 check that claims have evidence. They can't tell strong evidence from weak, a real fix from a patch, or a recommendation that rests on a hunch. The discernment layer adds that, using ideas from Indian philosophy where they turn into a check, and leaving out the rest. Every construct had to pass one gate: **include** only a deterministic rule, a graph constraint, a measurable metric, or an evaluator question with a Pass/Fail answer; **exclude** what is poetic or metaphysical with no operational use, what an existing rule already covers (named), or what adds tokens without improving a decision. `cli.py discernment --validate` enforces the gate: a principle with no rule, check or metric behind it fails validation.

**Sources, checked against the texts rather than recalled:** Katha Upanishad 1.2.1–2 (*shreyas*, the lasting good, against *preyas*, the pleasing; the wise one "separates them", *vivinakti*, the root of *viveka*); Chandogya Upanishad 6.1.4 (a thing renamed is still the same clay); Brihadaranyaka Upanishad 2.3.6 (*neti neti*, "not this, not this"; reading it as strip-and-test is this harness's analogy, closer to Popper than to the text); the *pramana* schools as summarised by Eli Franco, "Knowledge in Indian Philosophy" (*Encyclopedia of Philosophy*, 2005): perception, inference, testimony, comparison, presumption, non-apprehension, with each school accepting a different set. The weights are this harness's choice, ordered by how directly a means can be checked from the repo; no school ranks them by number.

| # | Idea | Construct | Decision | Why |
|---|---|---|---|---|
| 1 | Shreyas and preyas | A short-term item (workaround, quick fix, "for now") must name its durable fix: an ID or a dated follow-up (R-CORE-010) | Include | Deterministic, and no false alarms on the pilot's interim markers |
| 2 | Shreyas and preyas | Evaluator checks SP1 (cause, not symptom), SP3 (no silent compliance with an ask that contradicts the evidence), SP4 (no novelty over a proven pattern without evidence) | Include | Pass/Fail questions with evidence |
| 3 | Shreyas and preyas | Metric: share of decided feedback that was accepted | Include | Makes a near-100% acceptance visible as a signal to look at, not a verdict |
| 4 | Shreyas and preyas | A 1–5 "lasting good" score on every output | Exclude | An unanchored score adds tokens and drift; SP1–SP4 ask concrete questions instead |
| 5 | Viveka (real and apparent) | Solution types Proven_Real and Pseudo_Hype; a recommendation citing only missing or rejected claims blocks, one citing only points of view, low or weakly evidenced claims warns (R-CORE-009) | Include | Deterministic; the block case can never be legitimate |
| 6 | Viveka | Metric: recommendations resting on a Proven_Real claim, out of all that cite claims | Include | Measurable |
| 7 | "Lead me from the unreal to the real" | A banner or prompt line | Exclude | A prayer in its own text; no check follows from it |
| 8 | Neti neti | NN1 strip test (each element carries something needed), NN3 counter-case for the main recommendation | Include | Evaluator questions with evidence |
| 9 | Neti neti | NN2 claim test | Include as a pointer | R-CORE-001 and 003 cover most of it; the row gathers them so the evaluator asks once |
| 10 | Neti neti | Auto-deleting "decorative" content | Exclude | The gate checks; it doesn't edit |
| 11 | Pramana | Every evidence row has one means of knowledge and a weight, read from its Type (`Observation:`, `Primary source:`, `Inference:`, `Comparison:`, `Secondary source:`, `Absence:`, `Presumption:`; a brief or plan is not evidence), or an explicit `pramana:<id>` tag | Include | A concrete node attribute that orders evidence |
| 12 | Pramana | A high-confidence claim needs weight 0.8 or more, or n of 3 or more weaker sources; a brief is never evidence; testimony is primary only when the speaker owns the fact, so a stakeholder about users weighs 0.5 (R-CORE-008, 1.1) | Include | Deterministic; on the pilot one record fix (a client document mislabelled as desk research) cleared 2 of 3 hits and the third was a true positive |
| 13 | Non-apprehension | An absence claim states its search scope (R-CORE-011) | Include | Deterministic, no false alarms over 11 absence claims |
| 14 | Presumption | Weight 0.3: a hypothesis to test, never a finding | Include | Keeps "this would explain it" out of confident claims |
| 15 | Testimony as infallible scripture | Treat some sources as self-valid | Exclude | Metaphysical; every source here is fallible. Only the primary/secondary split of testimony is kept |
| 16 | The schools | A switch to count means "as" one school | Exclude | No decision gets better |
| 17 | Rta (the order of the whole) | SP2: the whole stays intact (tokens, components, agreed decisions, other journeys) | Include as a pointer | Overlaps the gate's Rails and Committed decisions rows and R-CORE-005, which it cites |
| 18 | Loka-sangraha (Bhagavad Gita 3.20, not an Upanishad) | A separate "other teams' welfare" rule | Exclude | Scope's out-of-scope owners and handoffs, and SP2, already cover it |
| 19 | Rta | A "cosmic order" node | Exclude | No check would read it |
| 20 | Creation criteria | Usability, clarity, structural integrity, longevity, truth to medium, each `coveredBy` existing gate-rubric rows, sensors or NN/SP checks; three lenses (`product-ui`, `visual-brand`, `strategy-writing`) | Include | A graph constraint `--validate` checks: every link must point at a check that exists |
| 21 | Principles | Each principle `operationalisedBy` at least one rule, check or metric | Include | Enforces this table's gate |
| 22 | Staleness | Metric: evidence older than 90 days | Include as a metric; a rule was excluded | A rule would warn on every older audit with nothing to do until a re-capture is planned |

**All new rules start on warn.** Only R-CORE-009's all-missing-or-rejected case blocks. Measure false alarms on real records with `cli.py check` before raising any of them.

**Also from the pilot:** recommendations lived in a to-be table the detector couldn't see, so `recommendation_columns` is configurable; the owner accepted one true positive at the end of a project, so findings can be waived with a person and a reason (`waived` in `.harness/ontology.json`), never silently.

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
