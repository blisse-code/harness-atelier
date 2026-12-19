# Automation: orchestration loop and meta-harness

Read this before adding the Automation part (called Loops before 2.0). It is an add-on: suggest it for a team of 3 or more or a project longer than about 8 weeks, and add it to an existing harness with `scripts/add_part.py automation`, which copies these scripts to `scripts/automation/`. It records what was learned building both loops on a live studio project (Dec 2026), checked against outside sources.

## Three words, used precisely

| Term | What it is | Who owns the execution loop |
|---|---|---|
| **Harness** | Everything around the model: rules (CLAUDE.md), skills, hooks, records, deterministic checks. Anthropic uses the word this way ("the Claude Agent SDK is a general-purpose agent harness"; "Effective harnesses for long-running agents"). | Claude Code, inside one session |
| **Orchestration loop** | An outer script that starts fresh headless workers (`claude -p`), runs its own checks after each attempt, and retries with only the failure evidence. The "Ralph" pattern (Geoffrey Huntley, 2025) is the bare form. | The script |
| **Meta-harness** | An outer loop that improves the **harness itself**: a proposer reads earlier harness versions with their scores and traces, proposes a change, and the change is kept only if it scores better on an evaluation set (Lee, Khattab, Finn et al., "Meta-Harness: End-to-End Optimization of Model Harnesses", 2026). | The script, scored by the eval set |

Don't call a configured repo a meta-harness, and don't call a retry loop one either. Someone who has read the paper will correct the claim, and the team loses trust in the rest.

## Orchestration loop: the design that held up

1. **Queue = every open task.** Nothing is picked by hand. Each task is routed:
   - **person's work** (chases, client asks, decisions: a regex on the task's first verb, plus per-task overrides) → a request the owner sees at session start. The loop only waits.
   - **everything else** → a worker.
2. **Fresh worker per attempt**, in its own git worktree and branch, sandboxed, no connectors, told never to commit, push, merge or sync.
3. **The script verifies, never the worker:** the records check, the prototype QA when prototype files changed, and a **judge**: a separate fresh Claude with no tools that reads the task's Done-when and the diff. Self-grading is the failure this exists to prevent.
4. **Retry with evidence only:** the next fresh worker gets the task plus the failing checks' output, nothing else.
5. **Pass → PR plus a request** to the owner to review and merge. A person merging is the final check, and the next run marks the task Done.
6. **Fail after N tries → escalate** as a request, and keep the branch.
7. **One runner for the team** (config names the login). Everyone else gets state, requests and PRs through the normal sync, so two machines never work the same task.
8. **A trigger outside any session, run only when due**: a launchd/cron check on weekday evenings (`meta.py night`) runs the loops when someone asked (`meta.py request <why>`), when a review on the plan is 2 working days away (weekends, holidays and offsites skipped), or once a week otherwise. `meta.py night --now` runs them at once. Running every night spent the seat's usage limits for nothing on quiet days.

## Meta-harness: the design that held up

1. **Score main** on the behaviour evals, cached per runs-per-case and reused while main changes only records, prototypes or the loop's own code. Keying the cache on the commit alone re-scored main after every sync, which doubled the cost of a run.
2. **Proposer** (a fresh Claude) reads a brief: the scores, the evidence for each failing case, and every earlier candidate with its diff, verdict and whether it was kept. It makes ONE change to the harness and doesn't repeat rejected ideas.
3. **The eval set is off limits.** A candidate that touches it (or the loop's own code and tests) is rejected unscored.
4. **Keep rule:** a gain of at least 2 passing runs, and no case that main passed in most runs failing in most runs. At least 3 runs per case.
5. **Kept → PR** for the lead. Every candidate, kept or not, joins the history.
6. **Slip mining:** each night the lead's corrections (feedback memories, friction notes, the failure register) are drafted as new eval cases into a draft file. The lead approves them into the scored set; the proposer can never write there.

## Pitfalls met on the live project (each cost a night)

| Pitfall | What happened | Fix |
|---|---|---|
| **Saturated eval set** | Main passed 30 of 30. Every case was a regression test for a fixed slip, so no change could score higher and the loop could only reject. | Slip mining plus lead approval. The first three mined cases found a real failure: 0 of 2. |
| **Noise read as regression** | One case went 2/2 → 0/2 on the same commit, and a candidate was rejected for "regressing" it. | 3+ runs, majority rule, minimum gain of 2 runs. |
| **Usage limits read as failure** | Seat limits hit mid-run: every case became a run error, and a worker that did nothing counted as a failed attempt. | Detect limit messages: the run is **deferred** (task stays queued, nothing recorded as rejected) and retried the next night. |
| **Clock-driven warnings** | Tasks turned overdue at midnight mid-run, so the records check saw "new" warnings the worker didn't cause. | Re-measure the records baseline on main at every attempt. |
| **Baseline on the wrong tree** | A baseline taken in the worker's tree measures the worker's own change. | Always baseline on a clean checkout of main. |
| **Plain checks hidden by a baseline** | "Fails on main too" excused a check that prints no failure lines, so it passed on attempt 1. | Apply "no worse than main" only to checks that list countable failures; others must pass. |
| **Sync racing edits** | A background sync reset the working copy while files were being edited, and the edits were lost. | Never run sync alongside edits. The loops work in worktrees only. |
| **Re-scoring main after every sync** | The baseline was keyed on the commit, and syncs move main several times a day, so every run scored main again and the usage limit hit before the candidate was scored. | Reuse the baseline unless harness files (rules, skills, hooks, docs, evals, memory, harness scripts) changed. |
| **Hook-written files in candidates** | Session hooks wrote metrics and team files in the worktree, so "candidates" with no harness change were scored. | Leave metrics and team files out of what a worker or proposer commits. |
| **Tool side effects in diffs** | The tool rewrote an escaped character in settings, so every candidate diff included it. | Store that character literally at the source. |

## Cost

Headless runs use whatever the CLI is signed in with. On a team or pro seat, with no API key set, they cost nothing extra, but they spend the seat's usage limits. Measured on the live project: scoring main on 18 cases × 3 runs cost about $15 API-equivalent; a full meta-harness run (main, candidate, proposer, judges) is about 110 Opus sessions. Long interactive sessions on the same seat cost more than that, because every turn re-reads the whole conversation. So run the loops only when due (above), reuse the baseline, and keep interactive sessions to one task each. The per-run USD cap (`--max-budget-usd`) is an API-equivalent number; on a seat it works as a usage cap.

## Reference implementation

`assets/loops/` holds the two scripts and their tests as built on the live project: `meta.py` (orchestration loop: `run`, `tick`, `status`, `install`) and `improve.py` (meta-harness: `improve`, `draft-cases`, `approve`). Adapt four things to the generated harness:
- the task table path and its column names (`ID`, `Task`, `Owner`, `Status`, `Done when`);
- the records check command;
- the requests file the session-start hook shows;
- the behaviour-eval runner and its `ID p/n STATUS` output lines.

`harness.py` beside them holds the four small helpers they borrow from the project's records script (identity, dates, working days); swap in the project's own if it has one.

Run both test files after adapting. They use a stand-in worker, so they cost nothing.
