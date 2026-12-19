# Changelog

## 2.0.1

The Automation loop now sets a Git author for its internal candidate commit, so it works in clean CI runners and on machines without a configured Git identity. No generated harness files or records need migration.

## 2.0.0

A major release: a harness now **starts small and grows**. Nothing a harness can have is forced on every project.

- **Tiers.** Every harness gets the **Core**: Rails, Memory, Moves, Checks and Learning. Two **add-ons** join when the work calls for them: **Automation** (suggested for a team of 3 or more or a project longer than about 8 weeks) and **Ontology** (regulated or evidence-heavy work). The interview picks the starting tier (config `"automation"` and `"ontology"`); the scaffold copies the Automation reference scripts to `scripts/automation/` when it is on.
- **Growth signals.** A generated harness's `scripts/harness_check.py` reports them, apart from its findings: the team reaches 3 people, the project runs past 8 weeks or 20 open tasks (Automation); the brief or scope mentions regulated work, or the insights pass 20 claims (Ontology). The session-start note repeats them.
- **One command to add a part later:** `python3 scripts/add_part.py automation|ontology` in the harness (it finds the skill's `scripts/add_part.py`). It copies the part's files without overwriting any, wires the ontology hooks after the harness's own (once, however often it runs), adds the evidence record and the `pov` confidence to the schema, switches the part on in the config and adds its line to `CLAUDE.md` under a new "Add-on parts" section. It never edits an existing record.
- **`verify_harness.py`** scores maturity on the Core parts, reports the tier ("Core + Ontology") and the growth signals; an add-on that is on but not working caps maturity at prototype.
- **Renamed parts.** Loop is now **Learning**; Loops is now **Automation**. File names are unchanged (`docs/evolution.md`, `assets/loops/`), so harnesses built on 1.x keep working; `references/loops.md` points to the new `references/automation.md`.
- **Ontology, named by its layers:** semantic layer, knowledge graph, GraphRAG, on one set of definitions and rules. The ontology diagram shows the three layers.
- **Fix:** the meta-harness's candidate IDs include microseconds, so two runs in one second no longer collide on a branch name (the reference tests could fail on a fast machine).
- **Visuals:** the hero ring shows Core on a solid arc and the add-ons on a dashed one; a new growth diagram shows Core, a signal, `add_part.py` and the added part. The workflow, checks, evals and learning diagrams show what the tiers, Automation and Ontology add (folded in from the unreleased 1.0.1): the starting tier at Interview, Core plus add-ons at Map and Generate, the ontology pack at Tailor, the ontology checks and discernment metrics at Verify; the ontology write gates before the sensors and the discernment checks (neti neti, shreyas over preyas) with the evaluator; an Ontology evals row and the meta-harness keeping only a better change; the confirmed-learning chain and owned points of view. Alt text, README and `docs/how-it-works.md` match. The generated dashboard shows nothing add-on specific, so its screenshot is unchanged.
- 125 deterministic evals (was 104): part names and tiers match across SKILL.md, the README, the hero, the scaffold and the verifier; the checks, loop and evals diagrams name their Ontology and Automation pieces; a Core harness raises growth signals, `add_part.py` grows it to Core + Automation + Ontology without touching records, and its tests pass afterwards on this Python, the default `python3` and 3.9.

## 1.0.0

A major release. Loops (0.3.0) and Ontology (0.4.0) changed what a harness is made of, and this release makes that the stated shape: **seven parts** (Rails, Memory, Moves, Checks, Loop, Loops, Ontology), and with the Ontology part on, **every write is checked** against how its evidence is known, not only whether it cites some. A harness built on 0.x keeps working; switching the Ontology part on now brings four more rules and a graph with more in it.

- **Visuals:** the hero ring shows the seven parts in SKILL.md's order; new animated diagrams for Loops (the orchestration loop and the meta-harness, two lanes in one rhythm, run when due) and Ontology (a write through the pre-gate and post-gate, the graph's claim–evidence, decision–rationale and owned point-of-view links, and the learning loop). Same palette, type, CSS-only slow loops and reduced-motion freeze. README and `docs/how-it-works.md` describe seven parts. A new eval fails if a part in SKILL.md's table is missing from the hero's labels, its description or its README alt text.
- **Graph v2:** everything in one graph: change requests, gate runs as findings, team availability (a new Team availability table in `context/timeline.md`, which the working-day maths now reads), the team, learnings, points of view on decision rows, ledger events and the pack taxonomy; record IDs cited in any cell become edges. Concept tagging (`scripts/ontology/concepts.py`, `about` edges; `cli.py concepts`, `about`, `context`). The context hook injects only for a specific concept or two distinctive words over a threshold, scaled for small graphs, and skips harness notifications and relayed helper reports; a labelled prompt set guards it (pilot: precision 0.40 to 1.00, recall 0.67 to 1.00).
- **Discernment layer:** every evidence row carries a means of knowledge and a weight from its Type (`ontologies/core/discernment.jsonld`); rules R-CORE-008 (high confidence on weak means), 009 (a recommendation resting only on unproven claims; blocks when every cited claim is missing or rejected), 010 (a workaround without its durable fix) and 011 (an absence claimed without its search scope), all warn by default; `scripts/ontology/discernment.py` with metrics, `--validate` and lenses; eight evaluator checks in `evals/rubrics/discernment.md` that the gate skill, the evaluator, intake and synthesise now use. `references/ontology.md` records each construct taken or left out, and why.
- **Waivers and recommendation columns:** `.harness/ontology.json` takes `waived: [{rule, subject, by, why}]` (ignored without a person and a reason) and `recommendation_columns` (default `Recommendation`; add e.g. `To-be fix`).
- 104 deterministic evals (was 95); a generated harness with the Ontology part runs 71 ontology tests (was 42).

## 0.4.0

- New optional seventh part, **Ontology**, for regulated or traceability-heavy work (config `"ontology": true`; the interview asks). It reads the records into a small typed graph (standard library, SQLite with FTS5, JSON-LD core with SKOS, PROV-O and ODRL terms, SHACL-subset shapes) and adds three hooks: a pre-write gate and a post-write fact-check (rules R-CORE-001 to 007; an unevidenced high-confidence claim and an unclassified sensitive field in a prototype block), and a prompt hook that brings the matching evidence, constraints and decisions into context, labelled as data.
- Sensitive data is modelled, not banned: fields carry sensitivity and restriction tags from a pack, and a per-screen requirements checklist (display, error, build rules) feeds QA and hand-off. Starter pack with generic personal-data fields; `cli.py new-pack` makes a project's own.
- Owned points of view (a person's hunch, logged with a rationale and a revisit date, never owned by Claude), reasoning capture from people's words or Claude's visible text (never hidden thinking), an append-only hash-chained ledger with audit export, and learnings that prevent, foresee or fix a resolved problem; generic ones export from a project and load in every harness copied from a master.
- New `records/evidence.md` (`E-` IDs) and a migration helper for insights that cited files directly; `harness_check.py` warns on a broken ledger and on learned foresight signals; `verify_harness.py` scores the part.
- Design, tiers, rules and the pitfalls found in a live pilot in `references/ontology.md`. 95 deterministic evals (was 83), plus 42 ontology tests in each generated harness that enables the part.

## 0.3.0

- New sixth part, **Loops**: an orchestration loop (`meta.py`: every open task routed to a person's request or a fresh headless worker, checked by the script and a separate judge, retried on evidence, PR a person merges) and a meta-harness (`improve.py`: one harness change per run, kept only if behaviour evals score better with no regression; the eval set is off limits; slips mined into draft cases the lead approves). Reference scripts and tests in `assets/loops/`, design and live pitfalls in `references/loops.md`.
- Terms named precisely in the handover: harness, orchestration loop, meta-harness (Lee, Khattab, Finn et al., 2026).
- Loops run only when due (a request, 2 working days before a review, or weekly), and the eval baseline is reused while only records change, after a live project hit seat usage limits running them nightly.

## 0.2.0

- Generated harnesses check themselves: an `evals/` kit (script tests, a behaviour runner with 8 cases run in a sandboxed throwaway copy, a rubric with a row per known failure, a run log) and an `evals` skill that runs them, triages failures and keeps cases fitted to the project.
- Scaffold adds `evals` to the moves table and a row per interview failure to `evals/EVALS.md`; `verify_harness.py` runs the script evals; the interview asks which mistakes would hurt most and who fixes eval findings.
- Template fixes found by those evals: intake writes the brief with `[[ASK]]` markers instead of waiting for answers; handover triggers on a stated decision or "I'm stopping"; owner-stated rules are recorded the same turn.
- Generated dashboard: animated "How this harness works" section (pipeline and check loop, live numbers, Replay, reduced-motion safe).
- Repo: new animated diagram `evals.svg`; the learning loop gains "a rule stops holding → an eval case"; 83 deterministic evals (was 64).

## 0.1.0

First public release.

- Skill: interview (anchored on a real project and a failed one), harness map before files, generation, tailoring, verification, handover.
- Generated harness: CLAUDE.md map, 8 workflow skills, evaluator and reconciler agents, SessionStart / PreToolUse / Stop hooks, structured records with one schema, deterministic sensors (confidentiality, schema drift, duplicate IDs, unplanned feedback, blocked and overdue work, ship without sign-off, insight evidence, stale handover, work in a master, unfilled seeds, open questions, off-system colour and spacing), committed and machine-local confidentiality lists, master and project roles, a status dashboard with reduced-motion-safe motion.
- Scaffold never overwrites and refuses protected paths; verifier plant-tests the write guard and scores each part.
- Typography: Atkinson Hyperlegible (OFL) in the diagrams (embedded subset) and the generated dashboard (bundled, offline).
- Repo: Claude Code marketplace manifest, animated SVG diagrams from a generator, 64 deterministic evals in CI, release workflow that attaches the .skill file when a release is published.
