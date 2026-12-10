# Discernment checks (evaluator)

The `gate` skill's evaluator runs these on every deliverable when the Ontology part is on: is it lasting substance, or a pleasing shortcut? Give the evaluator this file and the output of `python3 scripts/ontology/cli.py discernment` (the metrics) as evidence. Generic: no project values live here; the project's own exceptions go in `docs/decisions.md` or as a waiver in `.harness/ontology.json`. Where an existing check already covers something, the row points to it instead of repeating it. Why these checks and not others: the skill's `references/ontology.md`, "Discernment layer".

**How to answer:** each check is a question with Pass or Fail. A Fail cites the evidence (file and line, screen and element, or record ID) and goes into the findings table at the severity given. A Pass names what was checked. "Not checked" says why. Never invent a counter-case or a weakness to have something to report.

## Neti neti: strip what it is not

| Id | Question (Pass when yes) | Fail evidence | Severity | Already checked by |
|---|---|---|---|---|
| NN1 | Remove each section, element or ornament in turn: does every one carry something the reader needs to decide or act? | The element, and what is lost without it (nothing) | warn; fail if it hides or crowds the main action | gate rubric "Taste" (cite it, don't re-judge) |
| NN2 | Does every load-bearing claim (a figure, a "users want…", a superlative, a recommendation) cite its source by ID or link? | The claim, quoted | fail for a load-bearing claim | R-CORE-001, R-CORE-003; gate rubric "Traceability" |
| NN3 | For the main recommendation: is the strongest counter-evidence or failure condition named, and answered? | The recommendation, and the counter-case that was skipped (from the records) | warn | none: this row is the check |
| NN4 | Is each load-bearing claim's means of knowledge clear (observed, the authority's own word, inferred, compared, reported, or absence), and is testimony or comparison not presented as observation? | The claim and its cited evidence's means (`cli.py discernment` output) | warn; fail when a high-confidence claim rests on a plan or brief | R-CORE-008, R-CORE-011 |

## Shreyas or preyas: the lasting path or the pleasing one

| Id | Question (Pass when yes) | Fail evidence | Severity | Already checked by |
|---|---|---|---|---|
| SP1 | Does each fix or recommendation remove the cause, or, if it is a workaround, name the durable fix (an ID or a dated follow-up)? | The patch, and the cause it leaves in place | warn; fail when the patch ships to the client as the solution | R-CORE-010 |
| SP2 | Does it keep the whole intact: tokens and components in `system/`, committed decisions, other journeys and screens it touches? | What it breaks, with the decision, token or screen it breaks | fail when it breaks a committed decision; else warn | gate rubric "Rails", "Committed decisions"; R-CORE-005 |
| SP3 | Where a stakeholder ask contradicts a validated insight or a rule, does the work say so and show the trade-off, instead of complying silently? | The ask (feedback ID), the insight or rule it contradicts | fail | gate rubric "Feedback fit" and "Research fit" (this row adds the contradiction check between them) |
| SP4 | Is every new pattern, trend or tool chosen over a proven one backed by evidence for this audience, not novelty? | The novel choice and the proven alternative it replaced | warn | R-CORE-009 (a recommendation resting only on unproven claims) |

Metric to report (not a finding by itself): the feedback acceptance share from `cli.py discernment` (`feedback_acceptance.accepted_share`). Above 0.9 with almost no declined, add to the verdict: "Check SP3: nearly every ask was accepted."

## Lenses: which criteria apply to which kind of work

The five creation criteria hold for anything made. Each lens lists where the criterion is already checked, so a run uses the existing rubric row or sensor and does not score it twice. `python3 scripts/ontology/cli.py discernment --lens <id>` prints the same list from the graph, and `--validate` fails if any link points at a check that doesn't exist.

| Lens | Applies to | Criteria → where checked |
|---|---|---|
| `product-ui` | Screens, apps, websites, prototypes | Usability → Heuristics, Accessibility, States · Clarity → Honest confidence, Traceability, NN2 · Structural integrity → SP2, Rails, Component boundaries, Committed decisions · Longevity → SP1, SP4 · Truth to medium → NN1, Taste |
| `visual-brand` | Logos, banners, graphics, deck visuals | Clarity · Longevity · Truth to medium (same rows as above) |
| `strategy-writing` | Strategy, blueprints, research write-ups, decks, copy | Clarity · Structural integrity · Longevity (same rows as above) |

## Output

Add the NN and SP rows to the findings table like any other check (`Check` = the Id and its short name, e.g. "NN2 Claim test"). In the verdict, add one line: `Discernment: <n> of 8 pass; failing: <ids>`.
