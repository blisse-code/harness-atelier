"""Harness self-improvement loop (the Meta-Harness pattern: Lee, Khattab, Finn et al., 2026).

  python3 scripts/harness/improve.py [--candidates 1] [--runs 2] [--no-pr]

An outer loop improves the harness itself, not the project work:
  1. Score main on the behaviour evals (evals/behaviour/run.py), cached per main commit.
  2. A fresh proposer Claude, in its own worktree, reads the scores, the failing cases' evidence and every earlier
     candidate (its diff, scores and whether it was kept: .harness/improve/history/), then makes ONE harness change
     (CLAUDE.md, docs/PROCESS.md, skills, hooks, settings, memory, harness scripts). The eval set is off limits.
  3. The candidate is scored on the same evals. Kept only if it passes more runs than main AND no case that passed
     every run on main gets worse. Kept -> PR for a person to merge. Every candidate, kept or not, joins the history
     the next proposer reads, so the loop learns from its failures.
"""
import argparse
import json
import os
import re
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from meta import ROOT, SANDBOX, STAGE, is_runner, limited, load, main_tree, save, sh  # noqa: E402

HIST = os.path.join(ROOT, ".harness", "improve")
LINE = re.compile(r"^([A-Z]+\d+[a-z]?)\s+(\d+)/(\d+)\s+(PASS|FAIL|INCOMPLETE|RUN ERROR)")
# What steers Claude here; a main commit touching none of it (sync commits of records, prototypes) keeps the baseline.
HARNESS = ("CLAUDE.md", ".claude/", "docs/", "evals/", "local/evals/", "local/memory/", "local/rules.md", "scripts/harness/")
FORBIDDEN = ("evals/", "local/evals/", "scripts/harness/test_", "scripts/harness/improve.py", "scripts/harness/meta.py")
PROPOSER = ("You improve this project's agent harness: the instructions, skills, hooks and checks that steer Claude here. "
            "Read .harness/improve/brief.md first: it has the behaviour eval scores on main, the evidence for every "
            "failing case, and every earlier candidate with its diff, scores and whether it was kept. Make ONE focused "
            "change most likely to make failing cases pass without breaking passing ones; don't repeat a rejected idea. "
            "Prefer turning a prose rule into a check or a sharper skill step. Removing a rule, step or file that no longer "
            "earns its place is also a valid change: a removal that holds every case is kept. Never edit evals/, local/evals/ or tests. "
            "Do not commit, push or sync. Finish with one line: what you changed and which case it targets.")


def score(tree, runs, ids=()):
    """Run the behaviour evals against `tree` (run.py clones the tree it lives in). -> ({case: [passed, runs]}, log)"""
    code, log = sh(["python3", "evals/behaviour/run.py", *ids, "--runs", str(runs)], tree, timeout=4 * 3600)
    out = {}
    for l in log.splitlines():
        m = LINE.match(l)
        if m:
            out[m.group(1)] = [int(m.group(2)), int(m.group(3)), m.group(4)]
    return out, log


MIN_GAIN = 2  # passing runs; one run either way is within the noise seen on main (B3: 2/2 then 0/2, same commit)


def decide(base, cand, removal=False):
    """Keep only a clear gain with no regression. A regression is a case main passed in most runs that the candidate
    fails in most runs, so one unlucky run doesn't reject a good change. Run errors are inconclusive.
    A removal (the candidate only deletes lines) needs no gain: holding every case is enough, because a smaller
    harness that does as well is better. It is logged as pruned."""
    if not cand or any(v[2] == "RUN ERROR" for v in cand.values()) or set(cand) != set(base):
        return False, "inconclusive: missing cases or run errors"
    regress = [k for k, (p, n, _) in base.items() if 2 * p > n and 2 * cand[k][0] < cand[k][1]]
    if regress:
        return False, "regressed: " + ", ".join(regress)
    gain = sum(v[0] for v in cand.values()) - sum(v[0] for v in base.values())
    if removal:
        return (gain >= 0), ("pruned: removal held every case (%+d)" % gain if gain >= 0 else "removal lost %d passing runs" % -gain)
    return (gain >= MIN_GAIN), ("+%d passing runs" % gain if gain >= MIN_GAIN else "no clear gain (%+d)" % gain)


def brief(base, base_log, history):
    fails = [k for k, (p, n, _) in base.items() if p < n]
    parts = ["# Harness improvement brief\n", "## Scores on main\n",
             "\n".join("- %s: %d/%d %s" % (k, *v) for k, v in sorted(base.items())),
             "\n## Evidence for failing cases (eval output)\n```\n%s\n```" % "\n".join(
                 l for l in base_log.splitlines() if any(l.startswith(f) for f in fails) or l.startswith("     ")),
             "\n## Earlier candidates (newest last)"]
    for h in history[-20:]:
        parts.append("\n### %s: %s\n- proposer said: %s\n- result: %s\n- diff:\n```diff\n%s\n```"
                     % (h["id"], "KEPT" if h["kept"] else "rejected", h.get("said", ""), h["verdict"], h.get("diff", "")[:3000]))
    return "\n".join(parts) + "\n"


def harness_changed(old, new):
    if not old:
        return True
    code, out = sh(["git", "diff", "--name-only", old, new], ROOT)
    loop = ("scripts/harness/improve.py", "scripts/harness/meta.py", "scripts/harness/test_")  # the loop, not the harness
    return bool(code) or any(f.startswith(HARNESS) and not f.startswith(loop) for f in out.split())


def removal_only(wt):
    """True when the candidate deletes lines and adds none (git numstat: added 0, deleted > 0 in every file)."""
    rows = [l.split("\t") for l in sh(["git", "diff", "--numstat", "origin/main...HEAD"], wt)[1].splitlines() if l.strip()]
    return bool(rows) and all(r[0] == "0" for r in rows) and any(r[1] not in ("0", "-") for r in rows)


def touched(wt):
    return sh(["git", "diff", "--name-only", "origin/main...HEAD"], wt)[1].split()


def improve(candidates=1, runs=3, pr=True, scorer=score, propose=None):
    os.makedirs(HIST, exist_ok=True)
    hist_path = os.path.join(HIST, "history.json")
    history = load(hist_path, [])
    sh(["git", "fetch", "-q", "origin", "main"], ROOT)
    head = sh(["git", "rev-parse", "origin/main"], ROOT)[1].strip()
    cache = load(os.path.join(HIST, "baseline.json"), {})
    if cache.get("commit") != head and cache.get("runs") == runs and not harness_changed(cache.get("commit"), head):
        cache["commit"] = head  # main moved only by records/prototype syncs: same harness, same scores
        save(os.path.join(HIST, "baseline.json"), cache)
    if cache.get("commit") != head or cache.get("runs") != runs:
        scores, log = scorer(main_tree(), runs)
        if limited(log):
            print("usage limit reached while scoring main; deferred")
            return []
        cache = {"commit": head, "runs": runs, "scores": scores, "log": log[-20000:], "at": datetime.now().isoformat()}
        save(os.path.join(HIST, "baseline.json"), cache)
    base = cache["scores"]
    results = []
    for k in range(candidates):
        cid = "improve-%s-%d" % (datetime.now().strftime("%Y%m%d-%H%M%S"), k + 1)
        n = 1
        while not sh(["git", "rev-parse", "-q", "--verify", "refs/heads/improve/" + cid], ROOT)[0]:  # same second: bump
            n += 1
            cid = "improve-%s-%d-%d" % (datetime.now().strftime("%Y%m%d-%H%M%S"), k + 1, n)
        wt = os.path.join(ROOT, ".harness", ".cache", "meta", cid)
        code, out = sh(["git", "worktree", "add", "-q", "-b", "improve/" + cid, wt, "origin/main"], ROOT)
        if code:
            raise SystemExit("worktree failed: " + out)
        os.makedirs(os.path.join(wt, ".harness", "improve"), exist_ok=True)
        open(os.path.join(wt, ".harness", "improve", "brief.md"), "w").write(brief(base, cache.get("log", ""), history))
        said = (propose or proposer)(wt)
        os.remove(os.path.join(wt, ".harness", "improve", "brief.md"))
        sh(["git", "add", "-A", "--", *STAGE], wt)
        sh(["git", "commit", "-q", "-m", "harness candidate %s" % cid], wt)
        files = touched(wt)
        diff = sh(["git", "diff", "origin/main...HEAD"], wt)[1]
        bad = [f for f in files if f.startswith(FORBIDDEN)]
        if not files or bad:
            kept, verdict, cand = False, ("touched the eval set: " + ", ".join(bad)) if bad else "no change made", {}
        else:
            cand, clog = scorer(wt, runs)
            if limited(clog) or limited(said):
                print("%s: usage limit reached; deferred, not judged" % cid)
                sh(["git", "worktree", "remove", "--force", wt], ROOT)
                sh(["git", "branch", "-D", "-q", "improve/" + cid], ROOT)
                break  # the next night tries again; nothing is recorded as rejected
            kept, verdict = decide(base, cand, removal_only(wt))
        entry = {"id": cid, "kept": kept, "verdict": verdict, "said": said, "files": files, "diff": diff[-6000:],
                 "base": base, "scores": cand, "base_commit": head}
        if kept and pr:
            sh(["git", "push", "-q", "-u", "origin", "improve/" + cid], wt)
            code, url = sh(["gh", "pr", "create", "--head", "improve/" + cid, "--title", "Harness improvement: " + said[:70],
                            "--body", "Self-improvement loop: %s on the behaviour evals (%d runs per case), no regression on "
                            "cases main passed. A person reviews and merges.\n\nProposer: %s" % (verdict, runs, said)], wt)
            entry["pr"] = url.strip().splitlines()[-1] if url.strip() else ""
        history.append(entry)
        save(hist_path, history)
        results.append(entry)
        print("%s: %s (%s)%s" % (cid, "KEPT" if kept else "rejected", verdict, " " + entry.get("pr", "") if entry.get("pr") else ""))
        if not kept:
            sh(["git", "worktree", "remove", "--force", wt], ROOT)
    return results


def proposer(wt, prompt=PROPOSER):
    code, log = sh(["claude", "-p", prompt, "--strict-mcp-config", "--tools", "Read,Edit,Write,Glob,Grep,Bash",
                    "--permission-mode", "dontAsk", "--allowedTools", "Read", "Edit", "Write", "Glob", "Grep", "Bash",
                    "--output-format", "json", "--no-session-persistence", "--max-budget-usd", "8", "--settings", SANDBOX], wt)
    try:
        return json.loads(log[log.index("{"):]).get("result", "").strip()[-500:]
    except ValueError:
        return log[-500:]


DRAFT = os.path.join(ROOT, "local", "evals", "cases.draft.json")
APPROVED = os.path.join(ROOT, "local", "evals", "cases.json")
MINER = ("Turn real slips into draft behaviour-eval cases, so the harness has something harder to improve on. "
         "Read the corrections the lead has made: local/memory/feedback-*.md, the 'Harness friction' lines in "
         "local/close-out-log.md (Grep, don't read the whole log) and the project failure register. Compare with the existing "
         "cases in evals/behaviour/cases.json, local/evals/cases.json and local/evals/cases.draft.json. For up to 3 slips "
         "that no case covers, append a case to the \"cases\" list in local/evals/cases.draft.json in the same format "
         "(id L<n> continuing the numbering, kind, slip, rule, optional setup, prompt, checks and/or judge). Prefer file "
         "checks over a judge. Edit ONLY local/evals/cases.draft.json. Finish with one line per case added.")


def draft_cases():
    """Mine slips into draft cases (lead approves them; the improvement proposer can never touch the eval set)."""
    wt = os.path.join(ROOT, ".harness", ".cache", "meta", "mine-" + datetime.now().strftime("%Y%m%d-%H%M%S"))
    sh(["git", "worktree", "add", "-q", "--detach", wt, "HEAD"], ROOT)
    if os.path.exists(DRAFT):  # the newest draft, committed or not
        open(os.path.join(wt, "local", "evals", "cases.draft.json"), "w").write(open(DRAFT).read())
    said = proposer(wt, MINER)
    files = [l[3:] for l in sh(["git", "status", "--porcelain"], wt)[1].splitlines()]
    if files == ["local/evals/cases.draft.json"]:
        json.load(open(os.path.join(wt, files[0])))  # must stay valid JSON
        open(DRAFT, "w").write(open(os.path.join(wt, files[0])).read())
        print("drafted:", said)
    else:
        print("discarded: the miner touched %s" % (files or "nothing"))
    sh(["git", "worktree", "remove", "--force", wt], ROOT)


def approve(ids):
    """The lead's approval moves draft cases into the scored set."""
    draft, done = load(DRAFT, {"cases": []}), load(APPROVED, {"cases": []})
    move = [c for c in draft["cases"] if c["id"] in ids]
    done["cases"] += move
    draft["cases"] = [c for c in draft["cases"] if c["id"] not in ids]
    save(APPROVED, done)
    save(DRAFT, draft)
    print("approved: %s" % ", ".join(c["id"] for c in move))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("cmd", nargs="?", default="improve", choices=["improve", "draft-cases", "approve"])
    p.add_argument("ids", nargs="*", help="case IDs to approve")
    p.add_argument("--candidates", type=int, default=1)
    p.add_argument("--runs", type=int, default=3, help="eval runs per case (more = less noise, more usage)")
    p.add_argument("--no-pr", action="store_true")
    a = p.parse_args(argv)
    if a.cmd != "approve" and not is_runner():
        return 0
    if a.cmd == "draft-cases":
        draft_cases()
    elif a.cmd == "approve":
        approve(a.ids)
    else:
        improve(a.candidates, a.runs, not a.no_pr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
