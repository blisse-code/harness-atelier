# How it works

The short version is in the README. This page explains the thinking behind each part, so you can tailor a harness rather than just fill in a template. The full principles, with sources, are in [`skills/harness-atelier/references/principles.md`](../skills/harness-atelier/references/principles.md).

## Why a harness, not a better prompt

A prompt is one message. A harness is the environment every message lands in: what the AI reads first, what it is allowed to change, where it writes, how its output is checked, and how the setup improves after a mistake. The same model can do markedly better or worse work depending on that environment. A design team's work is ideal for a harness: the same pipeline (brief, research, design, review, delivery) repeats with the same kinds of input and output, and it mixes fixed steps with judgement.

## The seven parts, in two tiers

Every project gets the **Core**: Rails, Memory, Moves, Checks and Learning. The **add-ons**, Automation and Ontology, cost upkeep and usage, so they join only when the work calls for them: at the start, when the interview says so, or later, when the harness's check reports a growth signal and `scripts/add_part.py` adds the part without touching the records. A harness that forces everything on a small project gets abandoned; one that can grow keeps up with a project that does.

**Rails** keep output inside what's allowed. A design system the AI can read (mirrored from Figma or code, never invented), user constraints written as rules ("users abandon setup when asked for details they don't have to hand"), and a confidentiality guard. Each component records what it must never become, and each pattern records its deliberate exceptions, so the AI doesn't "tidy up" a choice someone made on purpose.

**Memory** holds the truth between sessions and people. `CLAUDE.md` is kept short: a map of where things are, not a manual. Decisions are logged with who made them and why. Each session ends with a handover, and the next one starts by reading it back. If you find yourself re-explaining something to the AI, that is a bug in the memory, and the fix is a line in a file.

**Moves** is the workflow: your real stages, a skill for each recurring step, and hooks that put policy outside the model. At session start the hooks mirror the state back; before each write they guard confidentiality; at the end they refresh the dashboard and ask for a handover.

**Checks** come in two layers. Sensors are deterministic and cheap: a script that greps and reads tables. The gate is judgement: a separate evaluator agent works through a rubric built fresh each time from your scope, research constraints, rails and open feedback. The cheap layer runs first, so judgement is never spent on something a grep could catch. With Ontology on, its write gates run earlier still, on every write, and the evaluator adds the discernment checks (strip what's unproven; prefer the lasting fix to the pleasing one). The evaluator is a different agent from the maker on purpose: makers grade their own work kindly.

**Learning** turns every miss into a permanent fix. A comment that recurs becomes a rule. A one-off UI that recurs becomes a component. A problem a grep could catch becomes a sensor. Each part of the harness is also a bet about what the AI can't do alone, so when the model changes, remove one part at a time and keep only those that still carry weight.

**Automation** (add-on) runs the work and improves the harness without a session open. The orchestration loop routes every open task (a person's work to a request, the rest to a fresh worker), checks the result with a script and a separate judge, retries with only the failure evidence, and opens a pull request a person merges. The meta-harness makes one harness change per run and keeps it only if the behaviour evals pass more often with no regression. Both run only when due, because each run costs real usage.

**Ontology** (add-on) is for regulated or evidence-heavy work. It has three layers on one set of definitions and rules: a semantic layer (a shared vocabulary that tags every record with the concepts it names), a knowledge graph (the records as nodes, provenance on every link) and GraphRAG (text and concept hits expanded through the graph into the prompt context). Every write passes two gates: before it lands, shape and policy (an unevidenced high-confidence claim or an unclassified sensitive field is blocked, with a fix hint); after, its provenance goes into the graph and an append-only ledger. Evidence carries its means of knowledge, so a confident claim must rest on observation or the authority's own word, or on several weaker sources. A resolved problem becomes a learning a person confirms, which then prevents, foresees or auto-resolves the next one.

## Guides and sensors, per stage

Each stage in the map gets a **guide**, which steers before the work (a skill, a rule, a rail), and a **sensor**, which notices after (a check, a rubric line, a record). Guides alone never find out whether they worked. Sensors alone keep catching the same mistake. The map makes both visible before any file exists.

## The harness checks itself

Sensors and the gate check the work. Evals check the harness: script tests, behaviour cases run 3 times in a throwaway copy, the gate against planted problems, flow structure and, with Ontology on, adversarial writes the gates must block. The meta-harness keeps a harness change only if these evals score better with no regression. Every logged miss and every new rule gets a case; a failure becomes a task and closes only at 3 of 3. See `evals/README.md` in any generated harness.

## Motion in this repo

The README diagrams are animated SVGs generated by `docs/visuals/build_visuals.py`. The rules:

- **One idea per animation**: a cycle (the seven parts, Core on a solid arc and add-ons on a dashed one), a fork (the growth path: a signal, then a part added), a progression (the phases, with the tier and the add-ons lighting under each), a filter (the check ladder, write gates first), rows of runs (the evals, and the meta-harness keeping only a better change), a loop (miss to fix, then a confirmed learning), two lanes in one rhythm (the loops), a write passing two gates over three layers (the ontology).
- **Slow loops** of 9 to 14 seconds, so the page never feels busy.
- **CSS only**, so `prefers-reduced-motion: reduce` stops all of it. With motion off, each diagram shows its complete final state. Motion adds emphasis, never content.
- **Light and dark** palettes that follow your GitHub theme.

The generated dashboard follows the same rules. Sections fade in, numbers count up and stage bars fill. Nothing moves when the viewer has asked for reduced motion, and no information depends on motion.
