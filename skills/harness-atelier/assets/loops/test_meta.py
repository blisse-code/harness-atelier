"""Meta-harness loop: a failing check sends a fresh worker the evidence; it passes on retry.
Uses a fake `claude` so no tokens are spent. Run: python3 scripts/harness/test_meta.py"""

import glob
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import meta as M

FAKE = """#!/bin/bash
if [[ "$2" == *"previous attempt"* ]]; then echo good > meta-probe.txt; else echo bad > meta-probe.txt; fi
echo '{"result":"wrote meta-probe.txt"}'
"""


class Loop(unittest.TestCase):
    def tearDown(self):
        for w in glob.glob(os.path.join(M.ROOT, ".harness/.cache/meta/meta_probe-*")):
            subprocess.run(["git", "worktree", "remove", "--force", w], cwd=M.ROOT)
        for b in subprocess.run(["git", "branch", "--list", "--format=%(refname:short)", "meta/probe-*"], cwd=M.ROOT, capture_output=True, text=True).stdout.split():
            subprocess.run(["git", "branch", "-D", "-q", b], cwd=M.ROOT)
        for f in glob.glob(os.path.join(M.ROOT, ".harness/meta-runs/meta_probe-*.json")):
            os.remove(f)

    def run_loop(self, tries):
        d = tempfile.mkdtemp()
        p = os.path.join(d, "claude")
        open(p, "w").write(FAKE)
        os.chmod(p, os.stat(p).st_mode | stat.S_IEXEC)
        os.environ["PATH"] = d + os.pathsep + os.environ["PATH"]
        code = M.main(["run", "probe", "--verify", "cmd:grep -q good meta-probe.txt", "--tries", str(tries), "--no-pr"])
        log = json.load(open(glob.glob(os.path.join(M.ROOT, ".harness/meta-runs/meta_probe-*.json"))[0]))
        return code, log

    def test_retry_with_evidence_passes(self):
        code, log = self.run_loop(3)
        self.assertEqual((code, log["status"], len(log["attempts"])), (0, "passed", 2))

    def test_gives_up_and_exits_1(self):
        code, log = self.run_loop(1)
        self.assertEqual((code, log["status"]), (1, "failed"))

    def test_tick_routes_every_open_task(self):
        d = tempfile.mkdtemp()
        M.STATE, M.REQUESTS, M.ROUTES = (os.path.join(d, n) for n in ("state.json", "requests.json", "routes.json"))
        rows = [{"ID": "T-1", "Task": "Chase the client for the price list", "Status": "Not started", "Owner": "X", "Done when": "a"},
                {"ID": "T-2", "Task": "Fix the banner", "Status": "Not started", "Owner": "X", "Done when": "b"},
                {"ID": "T-3", "Task": "Fix the footer", "Status": "Not started", "Owner": "X", "Done when": "c"},
                {"ID": "T-4", "Task": "Old", "Status": "Done", "Owner": "X", "Done when": "d"}]
        orig = M.tasks
        M.tasks = lambda: rows
        runs = []
        fake = lambda task, checks, **kw: runs.append(kw["label"]) or {"status": "passed" if kw["label"] == "T-2" else "failed",
                                                                         "pr": "https://x/pull/1", "branch": "b", "attempts": [1]}
        try:
            r = M.tick(max_workers=5, runner=fake)
            st = json.load(open(M.STATE))
            self.assertEqual(r["filed"], ["T-1"])                       # person's work -> request
            self.assertEqual(runs, ["T-2", "T-3"])                      # everything else -> worker
            self.assertEqual((st["T-2"]["status"], st["T-3"]["status"]), ("pr_open", "escalated"))
            self.assertEqual(len(json.load(open(M.REQUESTS))["requests"]), 3)  # T-1, the escalated T-3, and T-2 to review and merge
            self.assertNotIn("T-4", runs)
            M.tick(max_workers=5, runner=fake)                          # second tick: nothing re-run, no duplicates
            self.assertEqual(len(runs), 2)
            self.assertEqual(len(json.load(open(M.REQUESTS))["requests"]), 3)
        finally:
            M.tasks = orig

    def test_usage_limit_defers_instead_of_escalating(self):
        d = tempfile.mkdtemp()
        M.STATE, M.REQUESTS, M.ROUTES = (os.path.join(d, n) for n in ("state.json", "requests.json", "routes.json"))
        orig = M.tasks
        M.tasks = lambda: [{"ID": "T-5", "Task": "Fix the header", "Status": "Not started", "Owner": "X", "Done when": "a"}]
        try:
            M.tick(runner=lambda task, checks, **kw: {"status": "deferred", "branch": "b", "attempts": []})
            self.assertEqual(json.load(open(M.STATE))["T-5"], {})          # still queued for the next run
            self.assertFalse(os.path.exists(M.REQUESTS))                    # nobody is bothered
        finally:
            M.tasks = orig

    def test_bad_check_name(self):
        with self.assertRaises(SystemExit):
            M.verifier("qa")  # qa needs a prototype name


class Due(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.old = (M.LAST, M.WANTED, M.calendar)
        M.LAST, M.WANTED = os.path.join(d, "last.json"), os.path.join(d, "wanted")
        # review Wed 9 Dec; Mon 7 Dec is a holiday, so 2 working days before is Fri 4 Dec
        M.calendar = lambda: (["2026-12-09"], [("2026-12-07", "2026-12-07", "go team", "Holiday")])

    def tearDown(self):
        M.LAST, M.WANTED, M.calendar = self.old

    def test_review_week_request_and_quiet_days(self):
        M.save(M.LAST, {"date": "2026-12-01"})
        self.assertEqual(M.due("2026-12-04"), "review on 2026-12-09")
        self.assertEqual(M.due("2026-12-03"), "")  # not due: a run this week, no review in 2 working days
        self.assertEqual(M.due("2026-12-08"), "weekly")
        open(M.WANTED, "w").write("go-lead mock check")
        self.assertTrue(M.due("2026-12-04").startswith("requested"))


if __name__ == "__main__":
    unittest.main()
