# Calibration: what a pass and a fail look like

The evaluator reads this before judging. For each criterion in `docs/gate-rubric.md` there is one short example that passes and one that fails. When you report a finding, cite the closest example (`closest: G-DES-07 fail`) so a person can see the bar you used. If the work sits between the two, say which it is nearer and why.

These examples are generic on purpose. Replace them with real ones from this project as they come up: a finding the lead agreed with is the best calibration there is. Keep one pass and one fail per row, and never put a client name in this file.

## Every deliverable

| ID | Pass | Fail |
|---|---|---|
| G-ALL-01 | Scope asks "why do people drop off at sign-up?" and the deliverable studies the sign-up steps only. | Same scope, but half the report is about the pricing page, which `context/scope.md` lists as out of scope. |
| G-ALL-02 | FB-4 asked for a clearer error on the card field; the new version changes that error and the feedback row is marked done. | FB-4 is still open and the card error is unchanged in the version sent for review. |
| G-ALL-03 | D3 (Committed) says "no account needed to browse"; the flow lets people browse first and asks for an account at checkout. | The new flow opens with a sign-in wall, against D3, with no new decision superseding it. |
| G-ALL-04 | Done was agreed as "all five states for the upload screen"; all five are present. | Done was "all five states"; only the happy path and an empty state are shown. |

## Research deliverables

| ID | Pass | Fail |
|---|---|---|
| G-RES-01 | I-7 "people check the total twice" cites `work/research/interview-03.md#total` and E-12. | I-7 has no Evidence cell, or cites a file that does not exist. |
| G-RES-02 | The brief asks how first-time users set up a payment method; every finding is about that setup. | Findings drift into how long-time users export statements, which the brief never asked. |
| G-RES-03 | I-7 drives a design choice and appears in `context/ux-context.md` as "show the total once, near the action". | I-7 is marked high confidence and load-bearing, but ux-context has no line for it. |
| G-RES-04 | "Three of five participants hesitated at the total (E-12, E-13, E-14)." | "Users are confused by the total" from one participant's comment. |

## Design deliverables

| ID | Pass | Fail |
|---|---|---|
| G-DES-01 | `work/design/model.md` and the IA map exist and the screens follow them. | Twelve screens and no model or IA file; the structure was decided by the screens. |
| G-DES-02 | ux-context says "show the total once"; the checkout shows it once, near the pay button. | The checkout repeats the total in three places, against that constraint. |
| G-DES-03 | Every colour and spacing value maps to a token in `system/tokens.md`. | The primary button uses `#3B5BDB`, which is not in the tokens. |
| G-DES-04 | The Banner component shows a system message, as its entry allows. | The Banner is used as a marketing hero, which its "Must never become" line forbids. |
| G-DES-05 | After "Save", the button shows progress and the page confirms the save. | "Save" gives no feedback, so people press it twice. |
| G-DES-06 | Body text is 7.1:1 against its background; buttons are 44 by 44 px; focus is visible. | Grey hint text is 2.8:1 on white; the close icon is 16 by 16 px with no larger hit area. |
| G-DES-07 | The upload screen shows empty, uploading, error (with a retry) and done. | Only the done state exists; what happens when the upload fails is not designed. |
| G-DES-08 | The layout and tone come from this product's own constraint (people use it one-handed on a site visit). | Swap the logo and it could be any app: stock hero, three feature cards, a gradient. |
