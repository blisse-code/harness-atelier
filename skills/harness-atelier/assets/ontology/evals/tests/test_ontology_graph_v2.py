"""Ontology graph v2: one graph with everything in it (learnings, points of view on decisions, team availability, gate
findings, task-feedback links, change requests, ledger events, the team), concept tagging (`about` edges to pack
concepts), and the context hook's relevance rule, scored on a labelled prompt set.

Run from the harness root:  python3 -m unittest discover -s evals/tests -v
"""
import json
import os
import sys
import time
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ontology import Harness  # noqa: E402

import common  # noqa: E402
import concepts  # noqa: E402
import context  # noqa: E402
import ingest  # noqa: E402
import kg as kgmod  # noqa: E402

CONCEPTS = [
    {"@id": "dom:Price", "inScheme": "scheme:domain", "label": "Price", "altLabel": ["price", "pricing", "cost", "fee"]},
    {"@id": "dom:Discount", "inScheme": "scheme:domain", "broader": "dom:Price", "label": "Discount",
     "altLabel": ["discount", "promo code", "promo", "coupon"]},
    {"@id": "dom:Basket", "inScheme": "scheme:domain", "label": "Basket", "altLabel": ["basket", "cart", "order"]},
    {"@id": "dom:BasketLimit", "inScheme": "scheme:domain", "broader": "dom:Basket", "label": "Basket limit",
     "altLabel": ["basket limit", "maximum items", "items per order", "items per basket"], "hiddenLabel": ["how many items"]},
    {"@id": "dom:Refund", "inScheme": "scheme:domain", "label": "Refund", "altLabel": ["refund", "money back"]},
]
EXTRA = {
    "records/insights.md": "| I-4 | Buyers expect up to 10 items per order before the basket warns them. | E-1 | medium | no |\n"
                           "| I-5 | People look for the promo code field before they pay. | E-1 | medium | no |\n",
    "docs/decisions.md": "| D4 | 2027-01-14 | Keep the extras step after payment [PoV: Ana; why: buyers skip optional steps; revisit: 2027-02-01] "
                         "| Priya Shah | Buyers finish faster | Committed |\n"
                         "| D5 | 2027-01-15 | Refunds go back to the original card | Priya Shah | Fewer support calls | Committed |\n",
    "records/tasks.md": "| T2 | Add the promo code field (I-5) | Ana Ruiz | design | todo | 2099-01-01 | F1 |\n",
}
FILES2 = {
    "records/changes.md": "# Changes\n\n| ID | Date | Requested by | Change | Scope impact | Decision | Decided by |\n|---|---|---|---|---|---|---|\n"
                          "| C1 | 2027-01-16 | Client | Add a gift message step | adds a screen | accepted (T2) | Priya Shah |\n",
    "records/gate-log.md": "# Gate log\n\n| Date | Deliverable | Sensors | Evaluator | Fails | Warns | Verdict |\n|---|---|---|---|---|---|---|\n"
                           "| 2027-01-17 | Checkout prototype | clean | 1 warn (D3) | 0 | 1 | Ready for review |\n",
    "context/timeline.md": "# Timeline\n\n| Stage | Start | End | Owner | Status |\n|---|---|---|---|---|\n| Design | 2027-01-04 | 2027-02-26 | Ana | in progress |\n\n"
                           "## Team availability\n\n| Date | What | Who |\n|---|---|---|\n"
                           "| 2027-01-20 to 2027-01-21 | Ana - annual leave | Ana |\n| 2027-01-25 | Public holiday | team |\n",
    "learnings/active.jsonl": json.dumps({"id": "L-1", "status": "active", "scope": "project",
                                         "problem": {"statement": "The refund screen showed the wrong card.", "signal": "refund card mismatch"},
                                         "resolution": {"fix": "Read the card from the original payment.", "resolver": "Ana"},
                                         "reasoning": {"why": "The refund rule is D5."}, "approved_by": "Priya Shah",
                                         "derivedFrom": ["docs/decisions.md#D5"]}) + "\n",
    common.LEDGER: json.dumps({"at": "2027-01-17T10:00:00Z", "gate": "pre", "decision": "block", "rule_ids": ["R-CORE-001"],
                               "violations": [{"subject": "records/insights.md#I-1"}], "file": "records/insights.md"}) + "\n",
}

# Labelled prompts: (prompt, None = inject nothing, or substrings of which one must appear in what is injected).
# The negatives are talk about the harness itself or chat: they share words with the records but ask nothing about them.
EVAL = [
    ("hi there", None),
    ("thanks, that's great", None),
    ("please sync and push", None),
    ("how does the context hook decide what to inject?", None),
    ("run harness check and tell me what's failing", None),
    ("Does the harness record every decision as knowledge for the dashboard?", None),
    ("can you explain what you just did in that session?", None),
    ("<task-notification>helper finished: what is the basket limit?</task-notification>", None),
    ("how many items can a buyer put in one order?", ["10 items"]),
    ("max items per basket?", ["10 items"]),
    ("what's the basket limit?", ["10 items"]),
    ("can people use a promo code before they pay?", ["promo"]),
    ("where do refunds go?", ["original card"]),
    ("is Ana on annual leave this month?", ["annual leave"]),
]


def score(build):
    """(precision, recall, misses) at the prompt level: a positive must inject and contain its marker."""
    tp = fp = fn = 0
    miss = []
    for p, exp in EVAL:
        out = "" if context.automated(p) else build(p)
        ok = bool(out) and exp is not None and any(m.lower() in out.lower() for m in exp)
        if exp is None and out:
            fp += 1
            miss.append(p)
        elif exp is not None and not ok:
            fn += 1
            fp += bool(out)
            miss.append(p)
        elif ok:
            tp += 1
    return (tp / float(tp + fp) if tp + fp else 1.0), (tp / float(tp + fn) if tp + fn else 1.0), miss


class V2(Harness):
    def setUp(self):
        Harness.setUp(self)
        tax_rel = common.TAXONOMY % "_template"
        tax = json.loads(self.read(tax_rel))
        tax["concepts"] = tax.get("concepts", []) + CONCEPTS
        self.write(tax_rel, json.dumps(tax))
        for rel, rows in EXTRA.items():
            self.write(rel, self.read(rel).rstrip("\n") + "\n" + rows)
        for rel, text in FILES2.items():
            self.write(rel, text)
        self.k = kgmod.KG(self.path(common.STORE))
        ingest.ingest_all(self.root, self.k)

    def tearDown(self):
        self.k.close()
        Harness.tearDown(self)


class OneGraph(V2):
    def test_everything_is_in_the_graph(self):
        c = self.k.counts()
        for t in ("Learning", "Problem", "Resolution", "Absence", "Stakeholder", "Finding", "ChangeRequest", "GateEvent", "Concept",
                  "PointOfView"):
            self.assertGreater(c["by_type"].get(t, 0), 0, t)
        for p in ("resolvedBy", "yields", "unavailableOn", "checks", "ownedBy", "addresses", "about", "concerns", "approvedBy"):
            self.assertGreater(c["by_predicate"].get(p, 0), 0, p)
        self.assertTrue(self.k.edges(subject="action:T2", predicate="addresses", obj="feedback:F1"))
        self.assertTrue(self.k.edges(subject="changerequest:C1", predicate="links", obj="action:T2"))
        self.assertTrue(self.k.edges(subject="learning:L-1", predicate="derivedFrom", obj="decision:D5"))
        self.assertTrue(self.k.edges(predicate="about", obj="claim:I-1"))  # the ledger's block is an event about I-1

    def test_availability_drives_the_date_maths(self):
        import sdk
        self.assertEqual(sdk.unavailable(self.root, "Ana"), ["2027-01-20", "2027-01-21", "2027-01-25"])
        self.assertEqual(sdk.unavailable(self.root, "Priya"), ["2027-01-25"])
        # one person's leave doesn't stop the team's calendar; a team holiday does (Fri 22 -> Tue 26, skipping Mon 25)
        self.assertEqual(sdk.add_workdays(self.root, "2027-01-19", 1), "2027-01-20")
        self.assertEqual(sdk.add_workdays(self.root, "2027-01-22", 1), "2027-01-26")

    def test_learnings_and_decision_pov_read_from_the_graph(self):
        import sdk
        self.assertEqual([x["id"] for x in sdk.learnings(self.root, "active")], ["L-1"])
        pov = [c for c in sdk.pov_calls(self.root, "2027-01-20") if c["id"] == "pov:D4"]
        self.assertEqual([(c["owner"], c["owner_login"], c["revisit_by"], c["state"]) for c in pov], [("Ana", "ana-ruiz", "2027-02-01", "open")])
        self.assertEqual([c["state"] for c in sdk.pov_calls(self.root, "2027-02-02") if c["id"] == "pov:D4"], ["overdue"])
        self.assertTrue(self.k.edges(subject="pov:D4", predicate="authoredBy", obj="person:ana-ruiz"))

    def test_ingest_is_incremental_and_prunes(self):
        os.utime(self.path(common.TIMELINE), (time.time() + 5, time.time() + 5))
        self.assertEqual(sorted(ingest.refresh(self.root, self.k, ingest.graph_files(self.root))), [common.TIMELINE])
        self.assertEqual(ingest.refresh(self.root, self.k, ingest.graph_files(self.root)), {})
        self.k.replace_file("records/old.md", [{"id": "x:1", "type": "Claim", "label": "x", "text": "x", "props": {}}], [])
        ingest.refresh(self.root, self.k, ingest.graph_files(self.root), prune=True)
        self.assertIsNone(self.k.node("x:1"))


class ConceptTagging(V2):
    def test_normalisation(self):
        t = concepts.Tagger(common.ontology(self.root))
        self.assertEqual(t.tag("how many items"), {"dom:BasketLimit", "dom:Basket"})
        self.assertEqual(t.tag("Max items per basket"), {"dom:BasketLimit", "dom:Basket"})
        self.assertEqual(t.tag("promo codes"), {"dom:Discount", "dom:Price"})
        self.assertEqual(t.tag("Refunds"), {"dom:Refund"})
        self.assertEqual(t.tag("the weather"), set())

    def test_three_phrasings_reach_the_same_records(self):
        import sdk
        tops = [[n["id"] for n in sdk.ranked(self.root, q, limit=5)] for q in ("how many items", "max items per basket", "basket limit")]
        self.assertTrue(tops[0])
        self.assertEqual(tops[0][0], "claim:I-4")
        self.assertEqual(tops[0], tops[1])
        self.assertEqual(tops[1], tops[2])
        self.assertIn("claim:I-4", {n["id"] for n in sdk.about(self.root, "basket limit")["nodes"]})

    def test_cli_concepts_about_and_context(self):
        r = self.cli("concepts", "max", "items", "per", "basket")
        self.assertEqual([c["id"] for c in json.loads(r.stdout)], ["dom:Basket", "dom:BasketLimit"])
        self.assertGreater(json.loads(self.cli("about", "dom:Refund").stdout)["count"], 0)
        self.assertEqual(self.cli("about", "zebra").returncode, 2)
        self.assertIn("10 items", self.cli("context", "what's", "the", "basket", "limit?").stdout)


class ContextRelevance(V2):
    def test_labelled_prompts(self):
        p, r, miss = score(lambda q: context.build(self.root, q, self.k))
        self.assertEqual((p, r, miss), (1.0, 1.0, []))

    def test_notifications_and_relayed_reports_get_nothing(self):
        for p in ("<system-reminder>basket limit</system-reminder>", "Another Claude session sent a message: basket limit is 10",
                  "[SYSTEM NOTIFICATION] basket limit"):
            self.assertTrue(context.automated(p), p)
            self.assertEqual(self.context_hook(p).stdout, "")
        self.assertFalse(context.automated("what's the basket limit?"))

    def test_an_active_learning_is_brought_back(self):
        out = context.build(self.root, "the refund card mismatch is back", self.k)
        self.assertIn("Seen before (L-1)", out)

    def test_hook_timing(self):
        self.context_hook("warm the store")
        t = time.time()
        r = self.context_hook("what's the basket limit?")
        self.assertIn("10 items", r.stdout)
        self.assertLess((time.time() - t) * 1000, 5000)  # well under a second on a laptop; the bound only catches a hang


if __name__ == "__main__":
    unittest.main()
