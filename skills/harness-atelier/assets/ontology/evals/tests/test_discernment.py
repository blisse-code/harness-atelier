"""Discernment layer: means-of-knowledge weighting of evidence, rules R-CORE-008 to 011 with structured payloads,
waivers, configurable recommendation columns, the lens graph integrity check, the pre-write gate, and the evaluator
checks in the gate skill. Synthetic records, no model, no network.

Run from the harness root:  python3 -m unittest discover -s evals/tests -v
"""
import json
import os
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from test_ontology import ROOT, Harness  # noqa: E402

import common  # noqa: E402
import discernment  # noqa: E402
import policy  # noqa: E402

KEYS = {"violation_type", "rule_id", "subject", "expected_shape_or_policy", "found", "remediation_hint"}
INS_HEAD = "# Insights\n\n| ID | Insight | Evidence | Confidence | In ux-context |\n|---|---|---|---|---|\n"
EV_HEAD = "# Evidence\n\n| ID | Evidence | Source | Type | Captured | Notes |\n|---|---|---|---|---|---|\n"
EVIDENCE = [
    "| E-1 | Checkout capture | work/research/obs.md | Observation: audit capture | 2027-01-05 | |",
    "| E-2 | Blog statistic | work/research/obs.md | Secondary source: article | 2027-01-05 | |",
    "| E-3 | Study plan | work/research/plan.md | Research brief | 2027-01-05 | |",
    "| E-4 | Regulator rule | work/research/obs.md | Primary source: regulator | 2027-01-05 | |",
    "| E-5 | Rival flow | work/research/obs.md | Comparison: benchmark | 2027-01-05 | |",
]
INSIGHTS = [
    "| I-1 | Buyers stop at the ID step. | E-1 (n=4) | high | yes |",
    "| I-2 | Buyers may like dark mode. | E-2 (n=1) | low | no |",
    "| I-3 | Buyers like a summary screen. | E-5 (n=2) | medium | no |",
]
DOC = "work/design/review.md"


class Base(Harness):
    def setUp(self):
        Harness.setUp(self)
        self.write("work/research/obs.md", "# Captures\n")
        self.write("work/research/plan.md", "# Plan\n")
        self.write(common.EVIDENCE, EV_HEAD + "\n".join(EVIDENCE) + "\n")
        self.write(common.INSIGHTS, INS_HEAD + "\n".join(INSIGHTS) + "\n")
        self.onto = common.ontology(self.root)
        self.scheme = discernment.load(self.root)

    def check(self, rel, new, old=""):
        ctx = policy.Context.from_files(self.root, {rel: new} if rel in common.RECORD_FILES else None)
        return policy.split(self.root, self.onto, policy.check_write(self.root, self.onto, rel, old, new, ctx))

    def only(self, vs, rule):
        return [v for v in vs if v["rule_id"] == rule]


class Pramana(Base):
    def test_weighting_orders_evidence(self):
        rows = [dict(id="E-%d" % i, type=t) for i, t in enumerate(
            ["Research brief", "Comparison: benchmark", "Secondary source: article", "Observation: audit capture",
             "Primary source: client spec", "Presumption: hypothesis"])]
        order = [p for _, p, _ in discernment.rank_evidence(rows, "", self.scheme)]
        self.assertEqual(order[0], "pramana:pratyaksha")
        self.assertEqual(order[1], "pramana:shabda-primary")
        self.assertEqual(order[-1], "pramana:none")
        self.assertLess(order.index("pramana:upamana"), order.index("pramana:arthapatti"))

    def test_explicit_tag_and_unknown(self):
        self.assertEqual(discernment.pramana_of({"type": "Research file", "notes": "pramana:anumana"}, "", self.scheme)[0], "pramana:anumana")
        self.assertEqual(discernment.pramana_of({"type": "Research file"}, "", self.scheme)[1], self.scheme["unknown_weight"])

    def test_testimony_counts_as_primary_only_from_the_owner_of_the_fact(self):
        own = discernment.pramana_of({"type": "Primary source: interview", "notes": "about:own"}, "", self.scheme)
        other = discernment.pramana_of({"type": "Primary source: interview", "notes": "about:others"}, "", self.scheme)
        stake = discernment.pramana_of({"type": "Primary source: stakeholder interview"}, "", self.scheme)
        tagged = discernment.pramana_of({"type": "Workshop", "notes": "pramana:shabda-primary; about:others"}, "", self.scheme)
        self.assertEqual(own, ("pramana:shabda-primary", 0.8))
        self.assertEqual([x[1] for x in (other, stake, tagged)], [0.5, 0.5, 0.5])
        legacy = dict(self.scheme, pramanas=[{k: v for k, v in p.items() if k != "ownership"} for p in self.scheme["pramanas"]])
        self.assertEqual(discernment.pramana_of({"type": "Primary source: stakeholder interview"}, "", legacy)[1], 0.8)  # 1.0 scheme

    def test_high_claim_on_a_stakeholder_about_users_warns(self):
        self.write(common.EVIDENCE, EV_HEAD + "| E-9 | Lead says users skip the tour | work/research/obs.md | Primary source: stakeholder interview | 2027-01-05 | about:others |\n")
        ctx = policy.Context.from_files(self.root)
        claim = {"props": {"id": "I-9", "insight": "Users skip the tour.", "evidence": "E-9", "confidence": "high"},
                 "source_uri": "records/insights.md#I-9", "type": "Claim"}
        v = discernment.r008(self.root, self.onto, claim, ctx, self.scheme)
        self.assertEqual(len(v), 1)
        self.assertIn("shabda-secondary", v[0]["found"])

    def test_brief_never_reads_as_observation(self):
        self.assertEqual(discernment.pramana_of({"type": "Research brief: observation plan"}, "", self.scheme)[0], "pramana:none")


class Rules(Base):
    def test_r008_high_on_single_secondary_source_warns(self):
        blocks, warns = self.check(common.INSIGHTS, INS_HEAD + "| I-9 | Half of buyers compare prices. | E-2 (n=1) | high | no |\n")
        v = self.only(warns, "R-CORE-008")
        self.assertEqual(len(v), 1)
        self.assertEqual(set(v[0]), KEYS)
        self.assertEqual(v[0]["subject"], "records/insights.md#I-9")
        self.assertIn("shabda-secondary", v[0]["found"])
        self.assertFalse(self.only(blocks, "R-CORE-008"))

    def test_r008_cites_a_brief(self):
        _, warns = self.check(common.INSIGHTS, INS_HEAD + "| I-9 | Buyers stop at the ID step. | E-3, E-2 (n=1) | high | no |\n")
        self.assertIn("plan or brief", self.only(warns, "R-CORE-008")[0]["found"])

    def test_r008_observed_primary_or_corroborated_passes(self):
        rows = ["| I-9 | Buyers stop at the ID step. | E-1 (n=1) | high | no |",
                "| I-10 | The regulator needs three fields. | E-4 (n=1) | high | no |",
                "| I-11 | Many sources agree. | E-2 (n=3) | high | no |"]
        _, warns = self.check(common.INSIGHTS, INS_HEAD + "\n".join(rows) + "\n")
        self.assertFalse(self.only(warns, "R-CORE-008"))

    def test_r009_hype_only_recommendation_warns(self):
        blocks, warns = self.check(DOC, "# Review\n\n## Recommendations\n- Switch the whole journey to dark mode (I-2).\n")
        v = self.only(warns, "R-CORE-009")
        self.assertEqual(len(v), 1)
        self.assertEqual(set(v[0]), KEYS)
        self.assertEqual(v[0]["subject"], DOC + "#L4")
        self.assertIn("I-2 confidence low", v[0]["found"])
        self.assertFalse(self.only(blocks, "R-CORE-009"))

    def test_r009_missing_claims_block(self):
        blocks, _ = self.check(DOC, "# Review\n\n## Recommendations\n- Remove every form (I-98, I-99).\n")
        self.assertEqual(len(self.only(blocks, "R-CORE-009")), 1)

    def test_r009_proven_recommendation_passes(self):
        blocks, warns = self.check(DOC, "# Review\n\n## Recommendations\n- Ask for the ID last (I-1, I-2).\n")
        self.assertFalse(self.only(blocks + warns, "R-CORE-009"))

    def test_r010_workaround_needs_its_durable_fix(self):
        head = self.read(common.TASKS).rstrip("\n") + "\n"
        bad = "| T7 | Hide the broken filter: quick fix for the demo | Ana Ruiz | design | todo | 2099-01-01 | |"
        good = "| T8 | Hide the broken filter: workaround until T9 rebuilds it | Ana Ruiz | design | todo | 2099-01-01 | |"
        _, warns = self.check(common.TASKS, head + bad + "\n")
        v = self.only(warns, "R-CORE-010")
        self.assertEqual(len(v), 1)
        self.assertEqual(set(v[0]), KEYS)
        _, warns = self.check(common.TASKS, head + good + "\n")
        self.assertFalse(self.only(warns, "R-CORE-010"))
        dated = "| D9 | 2027-01-20 | Keep the old banner for now | Priya Shah | Revisit 2027-02-15 when the new one ships | Committed |"
        _, warns = self.check(common.DECISIONS, self.read(common.DECISIONS).rstrip("\n") + "\n" + dated + "\n")
        self.assertFalse(self.only(warns, "R-CORE-010"))

    def test_r011_absence_needs_its_scope(self):
        _, warns = self.check(common.INSIGHTS, INS_HEAD + "| I-9 | No competitor shows the price first. | E-5 | medium | no |\n")
        self.assertEqual(len(self.only(warns, "R-CORE-011")), 1)
        _, warns = self.check(common.INSIGHTS, INS_HEAD + "| I-9 | No competitor shows the price first. | E-5 (n=4) | medium | no |\n")
        self.assertFalse(self.only(warns, "R-CORE-011"))

    def test_gate_blocks_a_recommendation_on_missing_claims(self):
        self.write(DOC, "# Review\n")
        r = self.hook("pre", "Write", DOC, content="# Review\n\n## Recommendations\n- Remove every form (I-99).\n")
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("R-CORE-009", r.stderr)


class WaiversAndColumns(Base):
    def test_a_waiver_needs_a_person_and_a_reason(self):
        row = INS_HEAD + "| I-9 | Half of buyers compare prices. | E-2 (n=1) | high | no |\n"
        cfg = common.load_json(self.path(common.CONFIG))
        cfg["waived"] = [{"rule": "R-CORE-008", "subject": "I-9", "by": "", "why": ""}]
        self.write(common.CONFIG, json.dumps(cfg))
        self.assertEqual(len(self.only(self.check(common.INSIGHTS, row)[1], "R-CORE-008")), 1)
        cfg["waived"] = [{"rule": "R-CORE-008", "subject": "I-9", "by": "priya-shah", "why": "Low stakes; project ends this week"}]
        self.write(common.CONFIG, json.dumps(cfg))
        self.assertFalse(self.only(self.check(common.INSIGHTS, row)[1], "R-CORE-008"))
        # a waiver is for one subject: I-90 is still judged
        row90 = INS_HEAD + "| I-90 | Half of buyers compare prices. | E-2 (n=1) | high | no |\n"
        self.assertEqual(len(self.only(self.check(common.INSIGHTS, row90)[1], "R-CORE-008")), 1)

    def test_recommendation_columns_are_configurable(self):
        table = "# To-be\n\n| Step | To-be fix |\n|---|---|\n| Summary | Show the total first |\n"
        self.assertFalse(self.only(self.check(DOC, table)[1], "R-CORE-003"))
        cfg = common.load_json(self.path(common.CONFIG))
        cfg["recommendation_columns"] = ["Recommendation", "To-be fix"]
        self.write(common.CONFIG, json.dumps(cfg))
        self.assertEqual(len(self.only(self.check(DOC, table)[1], "R-CORE-003")), 1)
        self.assertFalse(self.only(self.check(DOC, table.replace("first |", "first (I-1) |"))[1], "R-CORE-003"))


class GraphAndMetrics(Base):
    def test_lens_graph_resolves(self):
        self.assertEqual(discernment.validate(self.root), [])
        self.assertEqual(len(discernment.lens(self.root, "product-ui")["criteria"]), 5)
        self.assertEqual(self.cli("discernment", "--validate").returncode, 0)

    def test_broken_reference_is_caught(self):
        s = common.load_json(self.path(discernment.SCHEME))
        s["criteria"][0]["coveredBy"].append("gate-rubric#No such check")
        s["principles"][0]["operationalisedBy"] = []
        self.write(discernment.SCHEME, json.dumps(s))
        errs = discernment.validate(self.root)
        self.assertTrue(any("No such check" in e for e in errs))
        self.assertTrue(any("no operationalisedBy" in e for e in errs))

    def test_rubric_ids_resolve_alongside_names(self):
        # 1.1 rubrics put an ID before the name; a criterion can be cited either way, and a made-up ID is still caught.
        rub = os.path.join("docs", "gate-rubric.md")
        if not os.path.exists(self.path(rub)):
            self.skipTest("no gate rubric in this harness")
        s = common.load_json(self.path(discernment.SCHEME))
        s["criteria"][0]["coveredBy"].append("gate-rubric#G-ALL-01")
        self.write(discernment.SCHEME, json.dumps(s))
        self.assertEqual(discernment.validate(self.root), [])
        s["criteria"][0]["coveredBy"].append("gate-rubric#G-ALL-99")
        self.write(discernment.SCHEME, json.dumps(s))
        self.assertTrue(any("G-ALL-99" in e for e in discernment.validate(self.root)))

    def test_metrics(self):
        fb = self.read(common.FEEDBACK).rstrip("\n") + "\n" + "\n".join(
            "| F%d | 2027-01-12 | Client | x | y | %s | |" % (i, s) for i, s in enumerate(["resolved"] * 8 + ["planned", "declined"], 2)) + "\n"
        self.write(common.FEEDBACK, fb)
        m = json.loads(self.cli("discernment").stdout)
        self.assertEqual((m["feedback_acceptance"]["decided"], m["feedback_acceptance"]["accepted_share"]), (10, 0.9))
        self.assertEqual((m["high_claims"], m["high_claims_meeting_bar"]), (1, 1))
        self.assertEqual(m["evidence_by_pramana"]["pramana:none"], 1)


class EvaluatorBrief(unittest.TestCase):
    def test_gate_and_evaluator_carry_the_checks(self):
        gate_skill = os.path.join(ROOT, ".claude", "skills", "gate", "SKILL.md")
        if not os.path.exists(gate_skill):
            self.skipTest("no gate skill in this harness")
        with open(gate_skill, encoding="utf-8") as f:
            self.assertIn("evals/rubrics/discernment.md", f.read())
        with open(os.path.join(ROOT, ".claude", "agents", "evaluator.md"), encoding="utf-8") as f:
            self.assertIn("Discernment: <n> of 8 pass", f.read())
        with open(os.path.join(ROOT, "evals", "rubrics", "discernment.md"), encoding="utf-8") as f:
            text = f.read()
        for cid in ("NN1", "NN2", "NN3", "NN4", "SP1", "SP2", "SP3", "SP4"):
            self.assertIn("| %s |" % cid, text)


if __name__ == "__main__":
    unittest.main()
