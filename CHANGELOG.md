# Changelog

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
