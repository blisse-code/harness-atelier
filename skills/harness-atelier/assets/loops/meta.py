"""Meta-harness: the outer loop owns the work queue, retries and verification; Claude Code is the worker.

  python3 scripts/harness/meta.py tick [--max 2] [--dry-run]   # what the scheduler runs (see install)
  python3 scripts/harness/meta.py run "<task>" --verify <check> [--verify ...] [--tries 3] [--done-when "..."]
  python3 scripts/harness/meta.py install --at 21:00             # macOS launchd: weekday check, runs only when due
  python3 scripts/harness/meta.py request <why>                  # ask for a run at tonight's check
  python3 scripts/harness/meta.py night [--now]                  # run the loops if due (or now)
  python3 scripts/harness/meta.py status                         # every open task and where it sits in the loop

tick walks every open tasks.md row and routes it:
  human  (chases, client asks, decisions: the work is a person's) -> files a request in .harness/requests.json,
         which every session start shows the owner until the row is Done; the loop only waits.
  worker (everything else) -> fresh headless `claude -p` per attempt in its own worktree branch; after each attempt
         this script runs the checks: records (no new warnings vs main), qa/journeys when the prototype changed,
         and a judge (a separate fresh Claude with no tools that reads the Done when and the diff). Failures go to
         the next fresh attempt; all pass -> PR; a person merging the PR is the final check, and the next tick marks
         the row Done. Still failing after --tries -> escalated to the owner as a request.
Overrides per task: .harness/meta-routes.json {"T-211": {"kind": "worker", "verify": ["journeys:<proto>"]}}
State and run logs: .harness/meta-runs/
"""
import argparse
import json
import os
import re
import subprocess
import sys
from datetime import date, datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness  # noqa: E402

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
RUNS = os.path.join(ROOT, ".harness", "meta-runs")
STATE = os.path.join(RUNS, "state.json")
ROUTES = os.path.join(ROOT, ".harness", "meta-routes.json")
REQUESTS = os.path.join(ROOT, ".harness", "requests.json")
def _cfg():
    try:
        return (json.load(open(os.path.join(ROOT, ".harness", "project.json"))) or {}).get("meta") or {}
    except (OSError, ValueError):
        return {}


def _proto():
    d = os.path.join(ROOT, "artifact", "prototypes")
    names = sorted(n for n in os.listdir(d) if os.path.isdir(os.path.join(d, n))) if os.path.isdir(d) else []
    return _cfg().get("proto") or (names[0] if names else "")


PROTO = _proto()


def is_runner():
    """One machine runs the loops for the whole team (project.json meta.runner), so two Macs never work the same task.
    Everyone else gets the code, the state, the requests and the PRs through the normal sync."""
    runner = _cfg().get("runner")
    if not runner:
        return True
    me = harness.identity(allow_network=False)["login"]
    if me != runner:
        print("not the loop runner (%s runs it, this machine is %s): skipping" % (runner, me))
    return me == runner
VERIFIERS = {  # name -> command, run from the worktree root; exit 0 = pass
    "records": ["python3", "scripts/harness/harness.py", "check", "--strict"],
    "tests": ["python3", "scripts/harness/test_token_estimate.py"],
    "qa": ["node", "scripts/qa/check-prototype.mjs", "--proto"],
    "journeys": ["node", "scripts/qa/journeys.mjs", "--proto"],
}
# Session hooks write usage metrics and team state in any tree a worker runs in; those are not the worker's change.
STAGE = [".", ":!scripts/qa/node_modules", ":!.harness/metrics", ":!.harness/team"]
SANDBOX = json.dumps({"sandbox": {"enabled": True, "autoAllowBashIfSandboxed": True, "allowUnsandboxedCommands": False}})
WORKER_RULES = ("You are the worker in an automated retry loop. Make the change in this working tree only. "
                "Do not commit, push, merge, sync, email or write to Google Sheets; the loop commits and a person merges. "
                "Do not weaken or edit the checks to make them pass. Finish with one line on what you changed.")
HUMAN = re.compile(r"^\s*(chase|ask|get|raise|confirm|agree|decide|send|share|present|walk|review|sign|at the)\b", re.I)
OPEN = {"Not started", "In progress"}
FAIL_LINE = re.compile(r"^warning:|\bFAIL\b|\b(High|Critical)\b")


def sh(cmd, cwd, timeout=3600):
    try:
        r = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return 124, "timed out after %ds" % timeout
    return r.returncode, (r.stdout + r.stderr)


def load(path, default):
    try:
        return json.load(open(path))
    except (OSError, ValueError):
        return default


def save(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        json.dump(data, f, indent=1)


# ------------------------------------------------------------------ checks

def verifier(spec):
    name, _, arg = spec.partition(":")
    if name == "cmd":
        return ["bash", "-c", arg]
    if name not in VERIFIERS or (name in ("qa", "journeys")) != bool(arg):
        raise SystemExit("unknown check %r; use records, tests, qa:<proto>, journeys:<proto>, cmd:<shell> or judge" % spec)
    return VERIFIERS[name] + ([arg] if arg else [])


def signature(log):
    return {l.strip() for l in log.splitlines() if FAIL_LINE.search(l)}


def main_tree():
    """A clean checkout of origin/main, so a baseline is measured on main, never on the worker's changes."""
    path = os.path.join(ROOT, ".harness", ".cache", "meta", "_main")
    if os.path.isdir(path):
        sh(["git", "checkout", "-q", "--detach", "origin/main"], path)
    else:
        sh(["git", "worktree", "add", "-q", "--detach", path, "origin/main"], ROOT)
        nm = os.path.join(ROOT, "scripts", "qa", "node_modules")
        if os.path.isdir(nm):
            os.symlink(nm, os.path.join(path, "scripts", "qa", "node_modules"))
    return path


def baseline(specs):
    """Checks that already fail on main: they then only have to not get worse (no new failure lines)."""
    out, path = {}, None
    for s in specs:
        if s != "judge":
            path = path or main_tree()
            code, log = sh(verifier(s), path)
            if code:
                out[s] = signature(log)
    return out


def verify(specs, wt, base, must_pass=(), judge_ctx=None):
    out = []
    for s in specs:
        if s == "judge":
            ok, log = judge(wt, **judge_ctx)
        else:
            code, log = sh(verifier(s), wt)
            ok = code == 0
            if not ok and base.get(s) and s not in must_pass:  # only checks that list failures can be judged "no worse"
                new = signature(log) - base[s]
                ok, log = not new, ("new failures:\n" + "\n".join(sorted(new))) if new else log
        out.append({"check": s, "ok": ok, "tail": log[-3000:]})
    return out


LIMIT = re.compile(r"hit your .{0,20}limit|usage limit|out of usage credits", re.I)


def limited(text):
    """The seat's usage limit, not the work: such a run proves nothing and is retried another night."""
    return bool(LIMIT.search(text or ""))


def judge(wt, task, done_when):
    """Independent reviewer: a separate fresh Claude with no tools, never the worker grading itself."""
    _, diff = sh(["git", "diff", "origin/main...HEAD", "--", ".", ":!.harness/metrics"], wt)
    prompt = ("You are reviewing an automated change. Task: %s\nDone when: %s\n\nThe diff:\n%s\n\n"
              "Does the diff fully meet the Done when, without breaking anything visible in the diff? "
              "Answer PASS or FAIL on the first line, then one sentence why." % (task, done_when or "(none given: judge the task)", diff[:40000] or "(empty diff)"))
    code, out = sh(["claude", "-p", prompt, "--strict-mcp-config", "--tools", "", "--output-format", "json",
                    "--no-session-persistence", "--max-budget-usd", "1"], os.path.dirname(wt), timeout=900)
    try:
        out = json.loads(out[out.index("{"):]).get("result", "")
    except ValueError:
        pass
    return out.strip().upper().startswith("PASS"), out.strip()[:1500]


# ------------------------------------------------------------------ one task through the loop

def worker(prompt, wt, budget):
    code, log = sh(["claude", "-p", prompt, "--append-system-prompt", WORKER_RULES, "--strict-mcp-config",
                    "--tools", "Read,Edit,Write,Glob,Grep,Bash,Skill", "--permission-mode", "dontAsk",
                    "--allowedTools", "Read", "Edit", "Write", "Glob", "Grep", "Skill", "Bash",
                    "--output-format", "json", "--no-session-persistence", "--max-budget-usd", str(budget),
                    "--settings", SANDBOX], wt)
    try:
        return code, json.loads(log[log.index("{"):]).get("result", "")[-1500:]
    except ValueError:
        return code, log[-1500:]


def retry_prompt(task, failures):
    return ("%s\n\nA previous attempt in this working tree did not pass these checks. Fix the cause, not the check:\n\n%s"
            % (task, "\n\n".join("## %s\n%s" % (f["check"], f["tail"]) for f in failures)))


def changed(wt):
    return sh(["git", "diff", "--name-only", "origin/main...HEAD"], wt)[1].split()


def run_task(task, checks, tries=3, budget=5.0, pr=True, done_when="", must_pass=(), label=None):
    for s in checks:
        if s != "judge":
            verifier(s)  # fail fast on a bad check name
    slug = re.sub(r"[^a-z0-9]+", "-", (label or task).lower())[:40].strip("-")
    branch = "meta/%s-%s" % (slug, datetime.now().strftime("%Y%m%d-%H%M"))
    wt = os.path.join(ROOT, ".harness", ".cache", "meta", branch.replace("/", "_"))
    sh(["git", "fetch", "-q", "origin", "main"], ROOT)
    code, log = sh(["git", "worktree", "add", "-q", "-b", branch, wt, "origin/main"], ROOT)
    if code:
        raise SystemExit("worktree failed: " + log)
    nm = os.path.join(ROOT, "scripts", "qa", "node_modules")
    if os.path.isdir(nm):  # git ignores node_modules, so the worktree has none
        os.symlink(nm, os.path.join(wt, "scripts", "qa", "node_modules"))

    run = {"task": task, "label": label, "branch": branch, "checks": list(checks), "attempts": [], "status": "failed"}
    base = baseline(checks)
    run["baseline_failing"] = sorted(base)
    prompt = task + ("\n\nDone when: " + done_when if done_when else "")
    for n in range(1, tries + 1):
        wcode, summary = worker(prompt, wt, budget)
        if limited(summary):
            run["status"] = "deferred"
            print("attempt %d: usage limit reached; deferred to the next run" % n)
            break
        sh(["git", "add", "-A", "--", *STAGE], wt)
        sh(["git", "commit", "-q", "-m", "meta attempt %d: %s" % (n, (label or task)[:60])], wt)
        specs = list(checks)
        if any(p.startswith("artifact/prototypes/") for p in changed(wt)):  # prototype touched: gate it
            extra = [c for c in ("qa:" + PROTO,) if c not in specs]
            specs += extra
            if extra and "qa_base" not in run:
                run["qa_base"] = True
                base.update(baseline(extra))
        if "records" in specs:  # re-measured each attempt: tasks turn overdue by the clock, not by the worker
            base.pop("records", None)
            base.update(baseline(["records"]))
        results = verify(specs, wt, base, must_pass, {"task": task, "done_when": done_when})
        if any(limited(r["tail"]) for r in results):
            run["status"] = "deferred"
            print("attempt %d: usage limit reached while checking; deferred to the next run" % n)
            break
        failed = [r for r in results if not r["ok"]]
        run["attempts"].append({"n": n, "worker_exit": wcode, "worker_said": summary,
                                "checks": [{"check": r["check"], "ok": r["ok"]} for r in results]})
        print("attempt %d: %s" % (n, ", ".join("%s %s" % (r["check"], "PASS" if r["ok"] else "FAIL") for r in results)))
        if not failed:
            run["status"] = "passed"
            break
        prompt = retry_prompt(task + ("\n\nDone when: " + done_when if done_when else ""), failed)
        run["last_failures"] = [{"check": f["check"], "tail": f["tail"][-800:]} for f in failed]

    if run["status"] == "passed" and pr:
        sh(["git", "push", "-q", "-u", "origin", branch], wt)
        code, url = sh(["gh", "pr", "create", "--head", branch, "--title", "Meta: " + (label + " " if label else "") + task[:70],
                        "--body", "Automated by the meta-harness: %d attempt(s); checks passed: %s.\nDone when: %s\n"
                        "A person reviews and merges; the next tick marks the task Done."
                        % (len(run["attempts"]), ", ".join(c["check"] for c in run["attempts"][-1]["checks"]), done_when or "-")], wt)
        run["pr"] = url.strip().splitlines()[-1] if url.strip() else ""
    save(os.path.join(RUNS, branch.replace("/", "_") + ".json"), run)
    print("%s after %d attempt(s); branch %s%s" % (run["status"].upper(), len(run["attempts"]), branch,
                                                  "; " + run["pr"] if run.get("pr") else ""))
    return run


# ------------------------------------------------------------------ the queue: every open task

def tasks():
    rows, head = [], None
    for line in open(os.path.join(ROOT, "tasks.md"), encoding="utf-8"):
        if not line.startswith("|"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if cells[0] == "ID":
            head = cells
        elif head and re.match(r"^[A-Z]+-\d+", cells[0]) and len(cells) == len(head):
            rows.append(dict(zip(head, cells)))
    return rows


def route(t, routes):
    r = routes.get(t["ID"], {})
    kind = r.get("kind") or ("human" if HUMAN.search(t["Task"]) or t["ID"].startswith("WP-") else "worker")
    return kind, r.get("verify") or ["records", "judge"], r.get("must_pass", [])


def login_for(owner):
    for r in load(os.path.join(ROOT, ".harness", "project.json"), {}).get("roster", []):
        if r.get("name") == owner:
            return r.get("github")
    return None


def request(t, text, why):
    """The human gate: the owner's sessions show it until the tasks.md row is Done (harness.py register)."""
    d = load(REQUESTS, {"requests": []})
    if any(r.get("task") == t["ID"] and r.get("from") == "meta-harness" for r in d["requests"]):
        return False
    d["requests"].append({"to": login_for(t["Owner"]) or t["Owner"], "from": "meta-harness",
                          "added": date.today().isoformat(), "task": t["ID"], "text": text, "why": why})
    save(REQUESTS, d)
    return True


def set_done(task_id, note):
    p = os.path.join(ROOT, "tasks.md")
    lines = open(p, encoding="utf-8").read().split("\n")
    for i, l in enumerate(lines):
        if l.startswith("| %s " % task_id):
            c = l.split("|")
            c[6], c[9] = " Done ", " %s " % date.today().isoformat()
            c[10] = c[10].rstrip() + " " + note + " "
            lines[i] = "|".join(c)
    open(p, "w", encoding="utf-8").write("\n".join(lines))


def tick(max_workers=2, dry=False, runner=run_task):
    state, routes = load(STATE, {}), load(ROUTES, {})
    done, started, filed = [], 0, []
    for t in tasks():
        s = state.get(t["ID"], {})
        if s.get("pr") and s.get("status") == "pr_open":  # close the loop on merged work
            code, out = sh(["gh", "pr", "view", s["pr"], "--json", "state", "-q", ".state"], ROOT)
            if out.strip() == "MERGED" and t["Status"] != "Done":
                if not dry:
                    set_done(t["ID"], "Meta-harness: %s merged (%s)." % (s["pr"], date.today().isoformat()))
                s["status"] = "done"
                done.append(t["ID"])
            elif out.strip() == "CLOSED":
                s["status"] = "rejected"
        if t["Status"] not in OPEN or s.get("status") in ("pr_open", "escalated", "waiting_human", "done", "rejected"):
            state[t["ID"]] = s
            continue
        kind, checks, must = route(t, routes)
        if kind == "human":
            if not dry and request(t, "%s (%s). Done when: %s" % (t["Task"], t["ID"], t.get("Done when", "")),
                                   "The meta-harness routes this to you because the work is a person's call or contact."):
                filed.append(t["ID"])
            s = {"status": "waiting_human", "kind": "human", "at": date.today().isoformat()}
        elif started < max_workers:
            started += 1
            if dry:
                print("would run worker for %s with %s" % (t["ID"], checks))
                continue
            run = runner(t["Task"], checks, done_when=t.get("Done when", ""), must_pass=must, label=t["ID"])
            if run["status"] == "passed" and run.get("pr"):
                s = {"status": "pr_open", "kind": "worker", "pr": run["pr"], "branch": run["branch"], "at": date.today().isoformat()}
                request(t, "The meta-harness finished %s (%s) and every check passed. Review and merge %s; the next run then marks it Done."
                        % (t["Task"], t["ID"], run["pr"]), "A person merging is the final check on automated work.")
            elif run["status"] == "deferred":
                s = {}  # stays queued: the usage limit stopped it, not the checks
            else:
                request(t, "The meta-harness could not finish %s (%s) after %d attempts; branch %s keeps the work. Last failures: %s"
                        % (t["Task"], t["ID"], len(run["attempts"]), run["branch"],
                           "; ".join(f["check"] for f in run.get("last_failures", []))),
                        "Escalated: the checks still failed after the retry limit.")
                s = {"status": "escalated", "kind": "worker", "branch": run["branch"], "at": date.today().isoformat()}
        state[t["ID"]] = s
    if not dry:
        save(STATE, state)
    print("tick: %d started, %d marked Done, %d routed to people" % (started, len(done), len(filed)))
    return {"done": done, "started": started, "filed": filed}


def status():
    state, routes = load(STATE, {}), load(ROUTES, {})
    rows = [(t["ID"], t["Status"], route(t, routes)[0], state.get(t["ID"], {}).get("status", "queued"))
            for t in tasks() if t["Status"] in OPEN]
    for r in rows:
        print("%-7s %-12s %-6s %s" % r)
    print("%d open tasks, all routed: %d to workers, %d to people" % (len(rows), sum(r[2] == "worker" for r in rows),
                                                                    sum(r[2] == "human" for r in rows)))


# Usage, not code, is the constraint: one improve run is ~110 Opus sessions (eval scoring of main and the candidate),
# so the loops run when they are useful, not every night (lead, 2 Dec).
REVIEW = re.compile(r"\b(internal|client|lead) review\b", re.I)
LAST = os.path.join(RUNS, "last-run.json")
WANTED = os.path.join(RUNS, "run-wanted")


def calendar():
    """(upcoming review dates, away rows) from the synced Workplan; empty when it hasn't been synced."""
    rows = load(os.path.join(ROOT, ".harness", ".cache", "workplan.json"), {}).get("values", [])
    if not rows:
        return [], []
    col = {h: i for i, h in enumerate(rows[0])}
    get = lambda r, h: r[col[h]] if h in col and col[h] < len(r) else ""
    reviews, away = [], []
    for r in rows[1:]:
        lo, hi = harness.iso_date(get(r, "Start Date")), harness.iso_date(get(r, "End Date"))
        if get(r, "Stage").lower().strip() in harness.AWAY_STAGES and lo:
            away.append((lo, hi or lo, get(r, "Assignee (PoC)").lower(), get(r, "Activity")))
        elif REVIEW.search(get(r, "Activity")) and lo and get(r, "Status").lower() != "completed":
            reviews.append(lo)
    return reviews, away


def working_days_before(day, n, away):
    d = datetime.strptime(day, "%Y-%m-%d").date()
    while n:
        d = date.fromordinal(d.toordinal() - 1)
        n -= not harness.non_working(d.isoformat(), "", away)
    return d.isoformat()


def due(today=None):
    """Why the loops should run today, or "": someone asked, a review is 2 working days away, or a week has passed."""
    today = today or date.today().isoformat()
    if os.path.exists(WANTED):
        return "requested: " + open(WANTED).read().strip()
    reviews, away = calendar()
    for r in sorted(reviews):
        if working_days_before(r, 2, away) == today:
            return "review on %s" % r
    last = load(LAST, {}).get("date", "")
    if not last or date.fromisoformat(today).toordinal() - date.fromisoformat(last).toordinal() >= 7:
        return "weekly"
    return ""


def night(if_due=True):
    why = due() if if_due else "run by hand"
    if not why:
        print("%s: not due (no request, no review in 2 working days, last run %s)" % (date.today(), load(LAST, {}).get("date")))
        return 0
    print("%s: running (%s)" % (datetime.now().isoformat(timespec="minutes"), why))
    for cmd in (["python3", "scripts/harness/meta.py", "tick"], ["python3", "scripts/harness/improve.py", "--candidates", "1"],
                ["python3", "scripts/harness/improve.py", "draft-cases"]):
        subprocess.run(cmd, cwd=ROOT)
    save(LAST, {"date": date.today().isoformat(), "why": why})
    if os.path.exists(WANTED):
        os.remove(WANTED)
    subprocess.run(["./scripts/sync.sh"], cwd=ROOT)
    return 0


def install(at):
    hh, mm = (int(x) for x in at.split(":"))
    label = "com.harness.meta-tick." + re.sub(r"[^a-z0-9]+", "-", os.path.basename(ROOT).lower())
    plist = os.path.expanduser("~/Library/LaunchAgents/%s.plist" % label)
    log = os.path.join(RUNS, "tick.log")
    body = ("<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<!DOCTYPE plist PUBLIC \"-//Apple//DTD PLIST 1.0//EN\" "
            "\"http://www.apple.com/DTDs/PropertyList-1.0.dtd\">\n<plist version=\"1.0\"><dict>\n"
            "<key>Label</key><string>%s</string>\n<key>WorkingDirectory</key><string>%s</string>\n"
            "<key>ProgramArguments</key><array><string>/bin/zsh</string><string>-lc</string>"
            "<string>python3 scripts/harness/meta.py night</string></array>\n"
            "<key>StartCalendarInterval</key><array>%s</array>\n"
            "<key>StandardOutPath</key><string>%s</string><key>StandardErrorPath</key><string>%s</string>\n</dict></plist>\n"
            % (label, ROOT, "".join("<dict><key>Weekday</key><integer>%d</integer><key>Hour</key><integer>%d</integer>"
                                    "<key>Minute</key><integer>%d</integer></dict>" % (d, hh, mm) for d in range(1, 6)), log, log))
    os.makedirs(os.path.dirname(plist), exist_ok=True)
    os.makedirs(RUNS, exist_ok=True)
    open(plist, "w").write(body)
    sh(["launchctl", "unload", plist], ROOT)
    code, out = sh(["launchctl", "load", plist], ROOT)
    print("installed %s (checks weekdays %s; runs only when due): %s" % (plist, at, "ok" if code == 0 else out))
    return code


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("run")
    r.add_argument("task")
    r.add_argument("--verify", action="append", required=True)
    r.add_argument("--tries", type=int, default=3)
    r.add_argument("--budget", type=float, default=5, help="USD cap per attempt")
    r.add_argument("--done-when", default="")
    r.add_argument("--no-pr", action="store_true")
    t = sub.add_parser("tick")
    t.add_argument("--max", type=int, default=2, help="worker tasks per tick")
    t.add_argument("--dry-run", action="store_true")
    sub.add_parser("status")
    n = sub.add_parser("night", help="run the loops if due (request, review in 2 working days, weekly)")
    n.add_argument("--now", action="store_true", help="run now even if not due")
    q = sub.add_parser("request", help="ask for a run at tonight's check")
    q.add_argument("why", nargs="*")
    i = sub.add_parser("install")
    i.add_argument("--at", default="20:00")
    a = p.parse_args(argv)
    if a.cmd == "run":
        return 0 if run_task(a.task, a.verify, a.tries, a.budget, not a.no_pr, a.done_when)["status"] == "passed" else 1
    if a.cmd == "tick":
        if a.dry_run or is_runner():
            tick(a.max, a.dry_run)
        return 0
    if a.cmd == "night":
        return night(not a.now) if is_runner() else 0
    if a.cmd == "request":
        os.makedirs(RUNS, exist_ok=True)
        open(WANTED, "w").write("%s %s" % (harness.identity(allow_network=False)["login"], " ".join(a.why)))
        print("queued for tonight's check")
        return 0
    if a.cmd == "status":
        status()
        return 0
    return install(a.at)


if __name__ == "__main__":
    sys.exit(main())
