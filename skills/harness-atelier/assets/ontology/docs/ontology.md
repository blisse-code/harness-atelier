# Ontology

The records stay the truth: `records/insights.md`, `records/evidence.md`, `docs/decisions.md`, `records/feedback.md`, `records/tasks.md`, `context/scope.md` and `context/ux-context.md`. The ontology reads them into a small graph, checks each write against rules before and after it lands, and gives Claude the related facts when a prompt needs them. Standard library only, Python 3.9+. Nothing to install.

## Parts

| Part | Where | What it does |
|---|---|---|
| Core | `ontologies/core/` | Classes and relations (JSON-LD with SKOS, PROV-O, ODRL and Schema.org terms), SHACL-subset shapes, rules R-CORE-001 to 011 with their default mode; `discernment.jsonld`, the means-of-knowledge scheme, criteria and lenses |
| Pack | `ontologies/packs/<pack>/` | Domain terms and synonyms, sensitivity levels, restrictions with display, error and build rules, the prototype fields classified so far |
| Store | `.harness/.cache/ontology.sqlite` (gitignored) | Nodes, edges with provenance (who, session, time, confidence, evidence IDs), a full-text index. Rebuilt from the records at any time |
| Gates | `.claude/hooks/ontology_pre.py`, `ontology_post.py` | Pre: shape and rules on the rows or fields a write adds; blocks with exit 2. Post: re-reads the file into the graph, fact-checks it, applies approved fixes, drafts learnings |
| Context | `.claude/hooks/ontology_context.py` | On each prompt: text hits plus a 1–2 hop graph walk, capped at 1,500 characters, labelled as data |
| SDK and CLI | `scripts/ontology/sdk.py`, `cli.py` | Typed queries, evaluators and write-back actions with pre- and postconditions |
| Ledger | `.harness/ledger.jsonl` (committed, append-only) | Every gate decision, SDK action and learning event, with its reasoning |
| Learnings | `learnings/drafts.jsonl`, `learnings/active.jsonl` | Problems people resolved, turned into checks, warnings and fixes (`learnings/README.md`) |

## The switch

`.harness/ontology.json`: `"enabled": false` turns all three hooks off in one edit. `rules` sets each rule to `block`, `warn`, `alert` or `off`. Defaults live in `ontologies/core/policies.jsonld`.

| Rule | Mode | Checks |
|---|---|---|
| R-CORE-001 | block | A high-confidence insight, or one marked In ux-context yes, cites an `E-` row whose Source resolves; every cited `E-` exists |
| R-CORE-002 | warn | A decision that supersedes another says why |
| R-CORE-003 | warn | A recommendation in a deliverable cites an insight; a cited point of view is labelled as one |
| R-CORE-004 | block | A new sensitive field in a prototype is classified in the pack |
| R-CORE-005 | warn | A change doesn't contradict an active claim or cite a superseded decision |
| R-CORE-006 | alert | A point of view has a person as owner, a rationale and a revisit date |
| R-CORE-007 | warn | A new decision has a Basis (says why) |
| R-CORE-012 | warn | A recommendation in a deliverable cites the outcome it serves (`O-n` from `records/outcomes.md`) |
| SHAPE | block | Rows match the shapes (IDs, allowed values, dates) |
| L-n | block / warn | An active learning's prevention (block) or foresight (warn) pattern |

## How records connect

- **Evidence:** add a row to `records/evidence.md` (`E-` ID, Source = a repo path or `source:<id>` registered in `.harness/sources.json`), then cite it in the insight's Evidence cell: `E-3, E-7`. `cli.py add-evidence` does both checks for you.
- **Decisions:** cite by ID anywhere (`D4`). To replace one, write `supersedes D4` in the new decision and set the old row's Status to `Superseded by D9`; say why in the new row's Basis.
- **Contradictions:** write `contradicts I-5` in an insight. R-CORE-005 warns until one of the two is reworded or removed.
- **Sensitive fields:** a prototype input the pack recognises (email, phone, date of birth, national ID, card number in the starter pack) must be classified before it is written: `cli.py classify-field work/prototypes/<name>/index.html <input id>`. `cli.py fields --screen <page>` prints the requirements checklist QA checks the screen against.

## Reading a block message

Every block or warning is one JSON object per line:

```json
{"violation_type": "policy", "rule_id": "R-CORE-001", "subject": "records/insights.md#I-7",
 "expected_shape_or_policy": "…", "found": "Evidence cell 'interviews' cites no E- ID", "remediation_hint": "Cite the evidence by ID …"}
```

`subject` is the file and row; `found` is what's wrong; `remediation_hint` is the fix. A block stops the write (fix it and write again). Warnings and alerts arrive as additional context and the write goes ahead.

## Debugging a gate

- Errors inside a hook never block: they go to `.harness/.cache/ontology-errors.log` and the write passes.
- Replay a write: pipe the hook JSON into the hook, e.g. `echo '{"tool_name":"Edit","tool_input":{…}}' | python3 .claude/hooks/ontology_pre.py`.
- See what the gate sees: `python3 scripts/ontology/cli.py check --json`.
- A stale graph rebuilds itself (files are re-read when their modification time changes); force it with `cli.py ingest`.

## Points of view

Design work sometimes moves on a hunch. A point of view is allowed, owned by a person, and visible:

- Mark it in the insight row: Confidence `pov`, and in the Evidence cell `[PoV: <owner>; why: <one line>; revisit: YYYY-MM-DD]`. `cli.py add-pov "<insight>" --owner <name> --why "<one line>"` writes it (revisit defaults to 14 working days).
- The gate allows it with an alert (R-CORE-006) and logs it as owned by that person. It blocks when the owner is missing or isn't on the team in `harness.config.json` (Claude can't own a view), when there's no rationale, or when Claude writes it for someone who isn't running the session and wasn't named in the prompt. The person running the session is `HARNESS_USER`, else `git config harness.user`.
- Cited in a deliverable, it must be labelled ("Our point of view (Ana, to revisit 2027-01-15): …"); R-CORE-003 warns otherwise.
- `cli.py pov` lists them with their state (open, overdue, backed). `cli.py link-claim-evidence I-n E-n` turns one into an evidenced claim; the ledger keeps the original.

## Reasoning capture

Each gate finding, action, point of view and learning carries a reasoning block: `why`, `options_considered`, `constraints`, `considerations`, `decided_by`, `sources`, `transcript_ref`. It comes from the person's own words (a resolution, a note, answers to multiple-choice questions), or from Claude's visible text in the same turn (only sentences that state a reason). Otherwise it stays empty and is flagged "reasoning missing". Claude's hidden thinking is never read or stored. Pass `--why` with an SDK action to record the reason.

## The ledger and audits

`.harness/ledger.jsonl` is append-only. Each entry carries `prev`, the hash of the line before it; `cli.py ledger --verify` (and `scripts/harness_check.py`) warns if an earlier line changed or disappeared: restore it from git, never edit it. On a merge conflict keep both sides.

```
python3 scripts/ontology/cli.py ledger --export md --since 2027-01-01 --out audit.md
python3 scripts/ontology/cli.py ledger --export csv
```

## Packs

```
python3 scripts/ontology/cli.py new-pack retail       # copies _template and validates it
python3 scripts/ontology/cli.py validate-pack retail  # one error per line
```

Then set `"pack": "retail"` in `.harness/ontology.json`. A field concept carries `label`, `altLabel` (matched in a field's visible label), `hiddenLabel` (matched in its id or name), `autocomplete` tokens, `hasSensitivity`, `hasRestriction` and `governedBy`. Each restriction points to its display, error and build rule.

## Adding a rule

1. Add it to `ontologies/core/policies.jsonld` (or the pack's `policies.jsonld`) with `@id`, `mode`, `expected` and `hint`.
2. Write the check in `scripts/ontology/policy.py` returning `payload(rule_id, subject, expected, found, hint)`, and call it from `check_write`.
3. Add a test in `evals/tests/` that a bad write is blocked or warned with the exact payload and the fixed write passes.
4. Run `cli.py check` on the real records and count the false alarms before choosing `block`.

## One graph, tagged by concept

The graph holds more than the records: change requests (`records/changes.md`), gate runs (`records/gate-log.md`, as findings that check a deliverable), team availability (the Team availability table in `context/timeline.md`), the team (`harness.config.json`), learnings, ledger events and the pack's taxonomy. A record ID cited in any cell (`T12`, `F3`, `C1`, `D4`, `I-7`) becomes an edge; a task's Source cell `addresses` the feedback it answers. A point of view can sit on a decision row too: `[PoV: owner; why: …; revisit: YYYY-MM-DD]` in its Decision or Basis cell. Every node is tagged `about` the pack concepts its text names (label, altLabel, hiddenLabel, with plurals and the pack's `abbreviations`), so three phrasings of one question reach the same records.

The context hook injects only when a prompt names a specific concept or at least two distinctive words (rare in the graph; a teammate's name counts), and the best match clears a threshold. Talk about the harness itself, chat, harness notifications and reports relayed from other sessions get nothing. `cli.py context "<prompt>"` shows what it would inject and why; `cli.py concepts <text>` and `cli.py about <concept>` show the tagging.

## Discernment: how a thing is known

Each evidence row's Type says how it is known, and that sets its weight: `Observation: …` 1.0, `Primary source: …` (the authority on the fact: statute, regulator, the client's own document, an interview about the person's own experience) 0.8, dropping to 0.5 when the speaker is talking about others (a stakeholder on what users do: write `about:others` in Notes), `Inference: …` 0.7, `Comparison: …` and `Secondary source: …` 0.5, `Absence: …` 0.4, `Presumption: …` 0.3, a plan or brief 0 (not evidence). R-CORE-008 to 011 read it; `evals/rubrics/discernment.md` holds the eight evaluator checks the gate adds (NN1-NN4: strip what carries nothing, cite every load-bearing claim, name the counter-case, show each claim's means; SP1-SP4: cause not symptom, the whole kept intact, no silent compliance with an ask that contradicts the evidence, no novelty over a proven pattern).

```
python3 scripts/ontology/cli.py discernment              # high claims meeting the bar, evidence by means, stale evidence, proven recommendations, feedback acceptance
python3 scripts/ontology/cli.py discernment --validate   # every principle, criterion and lens points at a rule or check that exists
python3 scripts/ontology/cli.py discernment --lens product-ui
```

## Waivers and recommendation columns

The owner can accept a finding instead of fixing it: add `{"rule": "R-CORE-008", "subject": "I-12", "by": "<login>", "why": "<reason>"}` to `waived` in `.harness/ontology.json`. A waiver without `by` and `why` is ignored, and it covers that subject only. Recommendations are read from table columns named in `recommendation_columns` (default `Recommendation`); add a to-be table's column, e.g. `To-be fix`, so R-CORE-003 and 009 judge it too.

## SDK and CLI

Queries: `claims-for`, `evidence-chain`, `constraints-on`, `decisions-about`, `search`, `fields`, `coverage`, `pov`. Actions (refuse with the structured payload and exit 2 when a precondition fails; verify after writing; re-ingest; log): `add-evidence`, `link-claim-evidence`, `classify-field`, `add-pov`. Adopting this part mid-project: `cli.py migrate-evidence` proposes `E-` rows from the file paths already in insights' Evidence cells and lists what doesn't resolve; `--apply` writes them.
