"""The four helpers the loops take from the project's records script. Replace with the project's own when it has them."""
import re
import subprocess
from datetime import datetime

AWAY_STAGES = {"holiday", "public holiday", "on leave", "leave", "out of office", "ooo", "offsite", "off-site"}
MONTHS = {m: i for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def identity(allow_network=False):
    """Who this machine is: the git login the team config names as the loop runner."""
    out = subprocess.run(["git", "config", "harness.user"], capture_output=True, text=True).stdout.strip()
    return {"login": out or subprocess.run(["git", "config", "user.name"], capture_output=True, text=True).stdout.strip()}


def iso_date(v):
    """'9-Dec-2026', '09/12/2026' or '2026-12-09' -> '2026-12-09'; '' if not a date."""
    v = (v or "").strip()
    m = re.match(r"(\d{1,2})[-/ ]([A-Za-z]{3})[A-Za-z]*[-/ ](\d{4})$", v)
    if m and m.group(2).lower() in MONTHS:
        return "%s-%02d-%02d" % (m.group(3), MONTHS[m.group(2).lower()], int(m.group(1)))
    m = re.match(r"(\d{1,2})/(\d{1,2})/(\d{4})$", v)
    if m:
        return "%s-%02d-%02d" % (m.group(3), int(m.group(2)), int(m.group(1)))
    return v if re.match(r"\d{4}-\d{2}-\d{2}$", v) else ""


def non_working(day, owner, away):
    """Why `day` isn't a working day for the team: a weekend or an away row (lo, hi, who, what) covering everyone."""
    if datetime.strptime(day, "%Y-%m-%d").weekday() >= 5:
        return "weekend"
    for lo, hi, who, what in away:
        if lo <= day <= hi and who.strip() in ("", "team", "all", "go team", "whole team", "everyone"):
            return what
    return ""
