"""Self-improvement loop: keep only real gains, never a regression or an edit to the eval set; learn from history.
No model runs. Run: python3 scripts/harness/test_improve.py"""

import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import improve as I

BASE = {"B1": [2, 2, "PASS"], "B2": [0, 2, "FAIL"], "B3": [1, 2, "FAIL"]}


class Decide(unittest.TestCase):
    def test_gain_kept(self):
        self.assertTrue(I.decide(BASE, {"B1": [2, 2, "PASS"], "B2": [2, 2, "PASS"], "B3": [1, 2, "FAIL"]})[0])

    def test_regression_rejected_even_with_gain(self):
        ok, why = I.decide(BASE, {"B1": [0, 2, "FAIL"], "B2": [2, 2, "PASS"], "B3": [2, 2, "PASS"]})
        self.assertEqual((ok, why), (False, "regressed: B1"))

    def test_one_unlucky_run_is_noise_not_regression(self):
        base = {"B1": [3, 3, "PASS"], "B2": [0, 3, "FAIL"]}
        self.assertTrue(I.decide(base, {"B1": [2, 3, "FAIL"], "B2": [3, 3, "PASS"]})[0])
        self.assertFalse(I.decide(base, {"B1": [3, 3, "PASS"], "B2": [1, 3, "FAIL"]})[0])  # +1 is within noise

    def test_removal_that_holds_every_case_is_kept(self):
        ok, why = I.decide(BASE, dict(BASE), removal=True)
        self.assertTrue(ok)
        self.assertIn("pruned", why)

    def test_removal_with_a_regression_or_a_loss_is_rejected(self):
        self.assertFalse(I.decide(BASE, dict(BASE, B1=[0, 2, "FAIL"]), removal=True)[0])
        lost = {k: [max(p - 1, 0), n, s] for k, (p, n, s) in BASE.items()}
        self.assertFalse(I.decide(BASE, lost, removal=True)[0])

    def test_noise_rule_unchanged_for_additions(self):
        self.assertFalse(I.decide(BASE, dict(BASE), removal=False)[0])  # no gain, not a removal: still rejected

    def test_no_gain_and_run_errors_rejected(self):
        self.assertFalse(I.decide(BASE, dict(BASE))[0])
        self.assertFalse(I.decide(BASE, dict(BASE, B2=[0, 0, "RUN ERROR"]))[0])


class Limits(unittest.TestCase):
    def test_usage_limit_is_recognised(self):
        self.assertTrue(I.limited("You've hit your 5-hour limit · resets 4am"))
        self.assertTrue(I.limited("out of usage credits"))
        self.assertFalse(I.limited("B2 0/2 FAIL"))


class Baseline(unittest.TestCase):
    def test_sync_commits_keep_the_baseline_harness_edits_do_not(self):
        sh = lambda f: (lambda cmd, cwd: (0, f))
        old, I.sh = I.sh, sh("tasks.md\n.harness/team/x.json\nartifact/prototypes/p/a.css\nscripts/harness/improve.py\n")
        try:
            self.assertFalse(I.harness_changed("a", "b"))
            I.sh = sh("tasks.md\nCLAUDE.md\n")
            self.assertTrue(I.harness_changed("a", "b"))
            self.assertTrue(I.harness_changed(None, "b"))
        finally:
            I.sh = old


class Approve(unittest.TestCase):
    def test_moves_only_named_cases(self):
        d = tempfile.mkdtemp()
        I.DRAFT, I.APPROVED = os.path.join(d, "draft.json"), os.path.join(d, "cases.json")
        I.save(I.DRAFT, {"cases": [{"id": "L1"}, {"id": "L2"}]})
        I.approve(["L2"])
        self.assertEqual((I.load(I.DRAFT, {})["cases"], I.load(I.APPROVED, {})["cases"]), ([{"id": "L1"}], [{"id": "L2"}]))


class Loop(unittest.TestCase):
    def setUp(self):
        I.HIST = tempfile.mkdtemp()

    def tearDown(self):
        root = I.ROOT
        for b in subprocess.run(["git", "branch", "--list", "--format=%(refname:short)", "improve/improve-*"], cwd=root, capture_output=True, text=True).stdout.split():
            wt = os.path.join(root, ".harness", ".cache", "meta", b.split("/", 1)[1])
            subprocess.run(["git", "worktree", "remove", "--force", wt], cwd=root, capture_output=True)
            subprocess.run(["git", "branch", "-D", "-q", b], cwd=root)

    def run_with(self, edit_path):
        briefs = []

        def propose(wt):
            briefs.append(open(os.path.join(wt, ".harness/improve/brief.md")).read())
            p = os.path.join(wt, edit_path)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "a").write("\nprobe change\n")
            return "probe"

        scorer = lambda tree, runs, ids=(): ((BASE if tree.endswith("_main") else
                                              {"B1": [2, 2, "PASS"], "B2": [2, 2, "PASS"], "B3": [1, 2, "FAIL"]}), "B2 0/2 FAIL")
        return I.improve(1, 2, pr=False, scorer=scorer, propose=propose), briefs

    def test_kept_and_history_feeds_next_proposer(self):
        r, _ = self.run_with("CLAUDE.md")
        self.assertTrue(r[0]["kept"])
        r2, briefs = self.run_with("CLAUDE.md")
        self.assertIn(r[0]["id"], briefs[0])  # the next proposer sees the earlier candidate

    def test_removal_only_candidate_is_kept_as_pruned(self):
        def propose(wt):
            p = os.path.join(wt, "README.md")  # in the source repo and in every generated harness
            lines = open(p).read().splitlines(keepends=True)
            open(p, "w").writelines(lines[:-1])
            return "drop the last line"
        r = I.improve(1, 2, pr=False, scorer=lambda tree, runs, ids=(): (BASE, ""), propose=propose)
        self.assertEqual((r[0]["kept"], r[0]["verdict"][:6]), (True, "pruned"))

    def test_editing_the_eval_set_is_rejected_unscored(self):
        r, _ = self.run_with("evals/behaviour/cases.json")
        self.assertEqual((r[0]["kept"], r[0]["scores"]), (False, {}))
        self.assertIn("eval set", r[0]["verdict"])


if __name__ == "__main__":
    unittest.main()
