# Evidence

One row per captured data point a claim can rest on, with a Source that resolves: a file in this repo (e.g. `work/research/interviews/p3.md`) or a source registered in `.harness/sources.json` (`source:<id>`). An insight in `records/insights.md` cites its evidence by `E-` ID in its Evidence cell. A high-confidence insight, or one marked In ux-context yes, must cite at least one `E-` row whose Source resolves (rule R-CORE-001, enforced by `.claude/hooks/ontology_pre.py`). Type: the kind of source, worded so its means of knowledge shows (rule R-CORE-008, `ontologies/core/discernment.jsonld`): `Observation: …` (usability session, analytics, audit capture), `Primary source: …` (statute, regulator, the client's own document, an interview), `Inference: …`, `Comparison: …` (benchmark), `Secondary source: …` (article, third-party statistic), `Absence: …` (with the search scope), `Presumption: …`. A research brief or plan is not evidence. Captured: YYYY-MM-DD.

| ID | Evidence | Source | Type | Captured | Notes |
|---|---|---|---|---|---|
