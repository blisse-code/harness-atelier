<p align="center">
  <img src="docs/visuals/hero.svg" alt="Harness Atelier: a ring of seven parts with a marker travelling around it. Rails, Memory, Moves, Checks and Learning are the Core, on a solid arc; Automation and Ontology are add-ons, on a dashed arc." width="100%">
</p>

<p align="center">
  <a href="https://github.com/blisse-code/harness-atelier/actions/workflows/evals.yml"><img src="https://github.com/blisse-code/harness-atelier/actions/workflows/evals.yml/badge.svg" alt="evals"></a>
  <img src="https://img.shields.io/badge/license-MIT-blue" alt="MIT licence">
  <img src="https://img.shields.io/badge/python-3.9%2B%20stdlib%20only-informational" alt="Python 3.9+, standard library only">
</p>

> **Now part of [Kosha](https://github.com/blisse-code/kosha)**, a collection of agent skills for running real design projects with AI. This repo stays the home of `harness-atelier`, and Kosha ships a pinned copy of it. Install just this skill with `npx kosha-skills add harness-atelier`, or the whole collection with `npx kosha-skills add --all`.

**Harness Atelier is a Claude skill that builds the harness around the AI for a designer or design team.** It interviews you about one real project, shows you a one-page map of the harness for sign-off, then generates and tests a working system: a short instruction map, workflow skills, an independent reviewer agent, hooks, structured records, deterministic checks, a confidentiality guard and a status dashboard. Every project starts with the Core parts; the add-ons join when the work calls for them. It works for agencies and studios, solo freelancers and in-house product teams.

If any of these sound familiar, this is for you:

- *"It was great yesterday and forgot everything today."*
- *"It keeps inventing spacing values."*
- *"The client's feedback got lost between the meeting and the Figma file."*

Those aren't model problems. They're harness problems: nothing tells the AI what to read first, where the truth lives, what it must stay inside, or how its work gets checked before a person sees it.

---

## Install

**Claude Code (plugin marketplace)**

```text
/plugin marketplace add blisse-code/harness-atelier
/plugin install harness-atelier@harness-atelier
```

**Claude app (web or desktop)**

Download `harness-atelier.skill` from the [latest release](https://github.com/blisse-code/harness-atelier/releases/latest) and add it as a skill in Claude's settings. Building a harness runs Python scripts, so it needs a Claude environment with code execution.

**Manual**

Copy `skills/harness-atelier/` into `~/.claude/skills/` (personal) or `.claude/skills/` in a project.

Requirements: Python 3.9 or newer (the python3 on older Macs is fine). No packages to install: every script uses the standard library.

## Use it

Say what you need in your own words. For example:

> I lead a small design team at an agency. Set up Claude so every project follows our process: brief, research, design, client sign-off.

> I'm a freelance product designer. Claude keeps losing context between sessions. Build me a proper harness.

> Use our old project folder as a read-only reference and build a harness for our in-house design team.

The skill takes several turns. It asks one question at a time and recommends an answer each time. Before it writes any files, it stops to show you the map.

## How it works

<p align="center">
  <img src="docs/visuals/workflow.svg" alt="Seven phases: Look, Interview, Map, Generate, Tailor, Verify, Hand over. Map is the cheapest moment to correct the structure. Boxes light with five phases: Interview picks the starting tier (regulated work? a team of 3 or more?); Map and Generate show and build the Core parts plus any add-on; Tailor sets the ontology pack; Verify runs the ontology checks and discernment metrics." width="100%">
</p>

| Phase | What happens | Why |
|---|---|---|
| **0 · Look** | Takes stock of what you already have: instruction files, skills, your design system, any reference repos (read-only). | Merging with what exists beats building something parallel to it. |
| **1 · Interview** | Walks through one real project start to finish, then one that went badly. Picks the starting tier: Core, plus Automation for a team of 3 or more or a long project, and Ontology for regulated or evidence-heavy work. | People describe their ideal process in the abstract. The harness has to fit the real one. |
| **2 · Map** | One page showing each stage with its owner, its output, what steers it and what checks it, plus the fix for every past failure. | Structure before files. This is the cheapest point to correct it. |
| **3 · Generate** | `scaffold.py` writes the full system. It never overwrites a file and refuses to write into protected folders. | Your existing work stays safe. |
| **4 · Tailor** | Fills in your stage methods, logs each rule with who decided it, and turns each known failure into a real check. With Ontology on, sets the project pack: its taxonomy and sensitive fields. | "Be more careful" is not a fix. |
| **5 · Verify** | `verify_harness.py` runs the sensors, plants a fake confidential term to prove the guard blocks it, checks the hooks and builds the dashboard; with Ontology on, it runs the ontology checks and discernment metrics. Then a dry run on a realistic brief. | The skill only says it works after it has run it. |
| **6 · Hand over** | What was built, how to start, open questions grouped by who can answer them, and a time-boxed first week. | You leave with a plan, not a pile of files. |

## What it builds

| Part | Tier | Job | In the generated harness |
|---|---|---|---|
| **Rails** | Core | What output must stay inside | `system/` (tokens, components with "must never become" rules, patterns), `context/ux-context.md`, a write-time confidentiality guard |
| **Memory** | Core | Where the truth lives between sessions and people | `CLAUDE.md` (a short map, not a manual), `context/`, `docs/decisions.md`, `records/handovers.md` |
| **Moves** | Core | The workflow | Your stages, 8 workflow skills (`intake`, `gate`, `feedback-to-changes`, `system-update`, `synthesise`, `next-steps`, `handoff`, `handover`), an `evaluator` agent, plus a `reconciler` agent for teams who work in parallel |
| **Checks** | Core | Catch problems before a person reviews | `scripts/harness_check.py` (deterministic sensors), then the `gate` skill run by a separate evaluator |
| **Learning** | Core | Turn every miss into a permanent fix | `docs/evolution.md` (failure register, weekly and monthly rituals), the decisions log, a past-work index |
| **Automation** | Add-on | Run the work and improve the harness without a session open | an orchestration loop and a meta-harness, both run only when due (reference scripts in `scripts/automation/`, adapted to the project); for a team of 3 or more or a long project |
| **Ontology** | Add-on | Semantic layer, knowledge graph, GraphRAG: make every claim, decision and sensitive field traceable | a shared vocabulary that tags the records, a knowledge graph built from them with provenance on every link, and GraphRAG that brings the related evidence and decisions into each prompt; write-time gates, points of view, a ledger and learnings (`scripts/ontology/`, three hooks); for regulated or evidence-heavy work |

<details>
<summary>Generated folder tree</summary>

```
<your-harness>/
├── CLAUDE.md · AGENTS.md · README.md · harness.config.json
├── docs/        process · decisions · evolution · gate-rubric · onboarding
├── context/     brief · scope · timeline · ux-context
├── system/      tokens · components · patterns · system-log        (design work)
├── records/     tasks · feedback · changes · approvals · ships · gate-log · insights · past-work · handovers
├── work/        research/ · design/ · prototypes/
├── dashboard/   index.html (opens from disk, no server)
├── scripts/     records · harness_check · build_dashboard · install_git_hooks · add_part
├── .harness/    schema.json · confidential.txt · confidential.local.txt (gitignored)
└── .claude/     settings.json (hooks) · hooks/ · skills/ · agents/
```
</details>

### Start at Core, grow when it's due

<p align="center">
  <img src="docs/visuals/growth.svg" alt="Growth path: a Core box (Rails, Memory, Moves, Checks, Learning) leads to two lanes. A team of 3 or more, 8 or more weeks or 20 open tasks is a signal for add_part.py automation, which adds the Automation part; a regulated brief or 20 or more insights is a signal for add_part.py ontology, which adds the Ontology part. Adding a part never touches the records." width="100%">
</p>

Nothing a harness can have is forced on every project. The interview picks the starting tier, and the harness's own check (`scripts/harness_check.py`) reports a growth signal when the project outgrows it: the team reaches 3 people, the project runs past 8 weeks or 20 open tasks, the brief or scope mentions regulated work, or the insights pass 20 claims. Then one command adds the part:

```bash
python3 scripts/add_part.py automation   # or: ontology
```

It copies the part's files without overwriting any, wires its hooks after the existing ones, switches it on in `harness.config.json` and adds its line to `CLAUDE.md`. Existing records are never edited. Run the harness's tests and `verify_harness.py` afterwards; the verifier reports the tier (for example "Core + Ontology").

*Renamed in 2.0:* the Learning part was called Loop, and the Automation part Loops. File names didn't change.

### Checks: cheapest gate first

<p align="center">
  <img src="docs/visuals/checks.svg" alt="Work moves through four gates. With Ontology on, write gates come first: the pre gate (shape and policy) blocks an unverified claim and an unclassified sensitive field, the post gate records provenance in the ledger. Then deterministic sensors catch red items, a separate evaluator catches amber items and runs the discernment checks (neti neti, shreyas over preyas), and only green items reach people, who decide last." width="100%">
</p>

With the Ontology part on, write gates run before anything else: the pre gate blocks an unverified claim or an unclassified sensitive field before it lands, and the post gate records where each fact came from in an append-only ledger. The sensors then catch anything a script can find before an AI reviewer spends judgement on it:

- leaked confidential terms;
- unfilled placeholders;
- renamed record columns;
- duplicate IDs;
- feedback that no task picks up;
- a delivery logged without final sign-off;
- an insight with no source;
- colour and spacing values that aren't in your system.

The evaluator is a different agent from the one that made the work, because makers grade their own work kindly. With Ontology on it also runs the discernment checks: *neti neti* strips what is unproven, and *shreyas* over *preyas* asks for the lasting fix, not the pleasing one. Every finding names its check, cites its evidence and carries a severity: **fail** blocks review, **warn** does not. Only the owner can waive a fail, and the waiver is logged.

### The harness checks itself

<p align="center">
  <img src="docs/visuals/evals.svg" alt="Five rows (Scripts, Behaviour, Gate, Flows, Ontology), each with three run dots turning green; one behaviour run fails first, becomes a task, is fixed and re-run. A rule counts as holding only at 3 of 3. The Ontology row passes when adversarial writes are blocked. Below, the meta-harness keeps a harness change only if these evals score better than main, with no regression." width="100%">
</p>

The gate checks the work; every generated harness also ships **evals that check the harness itself** (`evals/` and an `evals` skill):

- **Scripts:** the sensors, the write guard, the records and the dashboard build give the right result (free, seconds).
- **Behaviour:** Claude follows the harness's rules in a throwaway copy with no connectors (intake writes open questions instead of guessing, work goes through the gate, feedback is proposed rather than applied, handovers happen, scope and confidentiality hold). Each case runs 3 times; a rule only counts as holding at 3 of 3.
- **Gate and flows:** the gate catches planted problems and invents none on a clean copy; flow diagrams have no unlinked boxes or dead ends.
- **Ontology (when on):** adversarial writes, such as an unevidenced claim or an unclassified sensitive field, must be blocked.

The meta-harness (Automation) scores every harness change it proposes on these evals and keeps it only if they score better with no regression.

The `evals` skill keeps the cases fitted to the project: every logged miss and every rule the owner adds gets a case, and the owner approves each one. Nothing fixes itself: a failure becomes a task with an owner and closes only when the check passes again. The generated dashboard shows the pipeline and this check loop as an animated "How this harness works" section with live numbers.

### Learning: every miss becomes a fix

<p align="center">
  <img src="docs/visuals/loop.svg" alt="A miss becomes a fix, not a reminder: repeated comments become rules, repeated one-off UI becomes components, greppable problems become sensors, and a rule that stops holding becomes an eval case. With Ontology on, a problem a person resolves becomes a draft learning with its reasoning; once a person confirms it, it prevents and foresees repeats and auto-resolves them only when marked safe, and generic learnings travel to new harnesses. A point of view is allowed when a person owns it, with an alert." width="100%">
</p>

Every miss becomes a fix in a file, not a reminder. With the Ontology part on, the loop also learns from what people resolve: a resolved problem becomes a draft learning with its reasoning, and only after a person confirms it does it prevent, foresee or (when marked safe) auto-resolve the next one. Generic learnings travel from a master to every new harness. A hunch is allowed too, as a point of view a named person owns; it passes with an alert and a revisit date.

### Automation: work runs when it's due

<p align="center">
  <img src="docs/visuals/loops.svg" alt="The Automation add-on: two lanes in one rhythm. Orchestration loop: task queue, route (a person's work becomes a request, the rest goes to a fresh worker), script checks, a separate judge, and a pull request a person merges; a failed check retries with only the failure evidence. Meta-harness: score main, a proposer makes one change, keep it only if the evals improve with no regression, and a pull request a person merges. Both run only when due: on request, two working days before a review, or weekly." width="100%">
</p>

The **orchestration loop** works through the open tasks: a person's work becomes a request to them, the rest goes to a fresh worker, a script and a separate judge check the result, and a failure is retried with only its evidence. The **meta-harness** improves the harness itself: one change per run, kept only if the behaviour evals pass more often with nothing getting worse; the eval set is off limits to it. Neither merges its own work. Both run only when due, because every run costs real usage. It's an add-on: suggested for a team of 3 or more or a long project. Details: [`references/automation.md`](skills/harness-atelier/references/automation.md).

### Ontology: semantic layer, knowledge graph, GraphRAG

<p align="center">
  <img src="docs/visuals/ontology.svg" alt="A write passes a pre-gate (shape and policy) that blocks a high-confidence claim with no evidence and a sensitive field with no classification, each with a fix hint; a clean write passes the post-gate, which records provenance in the knowledge graph and the ledger. In the graph a Claim is supportedBy Evidence tagged with its means of knowledge, a Decision is explainedBy a Rationale, and a point of view is owned by a named person. Below, three layers on one set of definitions and rules: a semantic layer (shared vocabulary, concept tagging), a knowledge graph (records as nodes, a source on every link) and GraphRAG (text and concept hits expanded through the graph into the prompt context)." width="100%">
</p>

An add-on for regulated or evidence-heavy work, in three layers on one set of definitions and rules: a **semantic layer** (a shared vocabulary that tags every record with the concepts it names), a **knowledge graph** (the records as nodes, with provenance on every link) and **GraphRAG** (text and concept hits expanded through the graph into the prompt context). It reads the records into the graph, checks every write before it lands (an unevidenced claim, an unclassified sensitive field, a recommendation resting only on unproven claims), records where each fact came from, and brings the matching evidence and decisions into each prompt, labelled as data. Evidence carries its means of knowledge (observed, the authority's own word, inference, comparison, reported), so a high-confidence claim has to rest on the strong kinds. Details: [`references/ontology.md`](skills/harness-atelier/references/ontology.md).

### A glance at the dashboard

The generated dashboard is one HTML file that opens from disk. It reads only what's already in your records. Motion is subtle (sections fade in, numbers count up, stage bars fill) and switches off completely when the viewer has reduced motion turned on.

<p align="center">
  <img src="docs/visuals/dashboard.png" alt="Generated dashboard showing open tasks, the pipeline with stage progress, sensor findings and the last handover." width="100%">
</p>

## Fitted to how you work

| Context | What it emphasises |
|---|---|
| **Agency / studio** | Rails per client (never one design system for the whole studio), the client approval gate, who owns the edges of scope, feedback that arrives out of order, several people in one repo |
| **Solo / freelance** | The independent evaluator (you're your own reviewer), handovers to your future self, one master harness copied per client, other clients' names kept on your machine only, about an hour a week of upkeep |
| **In-house product** | A design system shared with engineering (code can be the source of truth), decisions that outlive projects, engineering handoff specs, evidence after launch |

## Promises the skill keeps

- **Reference folders stay read-only.** It reads them and never writes to them; the scaffold refuses `--protect` paths.
- **It never overwrites your files.** Overlaps are shown to you, and you choose what stays.
- **It never guesses.** Anything you didn't answer becomes a visible `[[ASK: …]]` marker.
- **It never creates or asks for secrets, passwords or rates.**
- **It only claims what it ran.** The handover says what was tested and what wasn't.

## Testing

```bash
python3 evals/run_evals.py      # 125 deterministic checks across 4 fixture harnesses, plus a Core harness grown with add_part.py
python3 tools/package_skill.py  # builds dist/harness-atelier.skill
```

The evals generate a harness from each fixture (agency, solo master, in-house research, minimal). They plant problems in each one and confirm the right sensor fires, and confirm each generated harness's own evals pass and catch a planted break (a disabled write guard). They also check the scaffold's safety promises and that the README visuals are rebuilt from source. CI runs them on Python 3.9 and 3.13. The behavioural rubric, which needs a model and a person, is in [`docs/EVALS.md`](docs/EVALS.md).

## What it doesn't do

- It can't run hooks before you accept Claude Code's trust prompt for the folder. That's a deliberate security boundary.
- It doesn't connect your tools for you. Skills stop and say so when Figma, Drive or Notion isn't connected, rather than faking the step.
- A freshly built harness is a *prototype*. Seeded files and open questions only fill in through real use. The weekly 20-minute check is what keeps it honest.
- Its design checks cover tokens, structure and evidence. Taste, coherence and whether the work is right for the user still need people. The skill sends fewer problems their way; it doesn't replace them.

## How this repo is organised

```
.claude-plugin/marketplace.json   install as a Claude Code plugin
skills/harness-atelier/           the skill: SKILL.md, scripts/, assets/harness-template/, references/
docs/how-it-works.md              the thinking behind each part
docs/EVALS.md                     behavioural rubric and fixture notes
docs/visuals/                     animated SVGs and their generator (build_visuals.py)
evals/                            fixtures and the deterministic eval runner
tools/package_skill.py            builds the .skill file attached to each release
```

The README diagrams are build products. To change one, edit `docs/visuals/build_visuals.py`, run it, and commit both. The motion is CSS only, loops slowly, and freezes into a complete, readable picture when reduced motion is on. Diagrams and the generated dashboard are set in [Atkinson Hyperlegible](https://fonts.google.com/specimen/Atkinson+Hyperlegible), a typeface the Braille Institute designed for legibility. Each SVG embeds a small Latin subset because GitHub shows SVGs as images, and images can't load web fonts. The dashboard bundles the font so it works offline.

## Credits

The skill's principles were learned from these sources and rewritten in its own words. No source's files or wording were copied.

- Anthropic: harness design for long-running apps (separate generator and evaluator; explicit design criteria)
- Madhuri Maram: [harness map](https://madhurimaram.com/harness), the MIT-licensed [`diy-harness`](https://github.com/iruhdam1/skills/tree/main/skills/diy-harness) and [prefix-first design](https://github.com/iruhdam1/prefix-first-design) (audit before building, stable briefs, evidence-cited checks). This repo's layout was also informed by `diy-harness`: a skill folder, a human-facing guide, an evals rubric and visuals.
- [design-harness.com](https://design-harness.com/en/) and Kogiso's "What is a Design Harness?" (constraints, context, validation, evaluation)
- Alex Merced (dev.to), LangChain and Vercel Academy on building agent harnesses (tools, context, permissions, verification)
- Claire Vo, *How I AI*: building a narrow harness for one recurring workflow
- Böckeler and Lopopolo on harness engineering (guides vs sensors; a map, not an encyclopedia)
- Lessons from running a real studio harness on live projects

Typeface: Atkinson Hyperlegible by the Braille Institute of America, SIL Open Font License 1.1 (licence files in `docs/visuals/fonts/` and the dashboard's `fonts/`).

## License

MIT. See [LICENSE](LICENSE).
