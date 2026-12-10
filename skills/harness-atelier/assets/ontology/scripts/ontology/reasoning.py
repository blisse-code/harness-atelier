"""Reasoning capture. A reasoning block records why something was decided or done, from what a person wrote
(a dashboard comment, a decision note, answers to multiple-choice questions) or from Claude's visible text in
the same turn (read from the transcript). Claude's hidden thinking is never read or claimed. When neither
exists the block is empty and flagged "reasoning missing" for a person to fill in; it is never guessed."""
import json
import os
import re

WHY_RE = re.compile(r"(?i)\b(because|so that|since|to avoid|to keep|to stop|the reason|which means|otherwise|in order to|"
                    r"so the|so it|so they|instead of|rather than|why)\b")
SENT_RE = re.compile(r"(?<=[.!?])\s+")


def block(why="", options=None, constraints=None, considerations=None, decided_by="", sources=None,
          transcript_ref=None, origin=""):
    why = (why or "").strip()
    return {"why": why, "options_considered": list(options or []), "constraints": list(constraints or []),
            "considerations": list(considerations or []), "decided_by": decided_by or "", "sources": list(sources or []),
            "transcript_ref": transcript_ref or {}, "origin": origin if why else "", "missing": not why}


def from_text(text, decided_by, origin, sources=None, transcript_ref=None):
    """A person's own words (comment, note): kept whole, they are the reason."""
    return block(why=(text or "").strip(), decided_by=decided_by, sources=sources, transcript_ref=transcript_ref, origin=origin)


def _tail_lines(path, max_bytes=400000):
    try:
        with open(path, "rb") as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - max_bytes))
            data = f.read().decode("utf-8", "replace")
    except OSError:
        return []
    lines = data.split("\n")
    return lines[1:] if size > max_bytes else lines


def _content(msg):
    c = (msg or {}).get("content")
    if isinstance(c, str):
        return [("text", c)]
    out = []
    for b in c or []:
        if isinstance(b, dict):
            out.append((b.get("type"), b.get("text") or ""))
    return out


def turn(transcript_path):
    """(turn_index, assistant visible text since the last real user prompt). Thinking blocks are skipped."""
    entries = []
    for l in _tail_lines(transcript_path):
        try:
            entries.append(json.loads(l))
        except ValueError:
            continue
    user_turns, start = 0, 0
    for i, e in enumerate(entries):
        if e.get("type") == "user" and any(t == "text" for t, _ in _content(e.get("message"))):
            user_turns += 1
            start = i + 1
    texts = [txt for e in entries[start:] if e.get("type") == "assistant" for t, txt in _content(e.get("message")) if t == "text"]
    return user_turns, "\n".join(texts)


def from_transcript(transcript_path, session_id, decided_by="claude", sources=None):
    """Claude's stated reasons in the current turn: the sentences of its visible text that say why."""
    if not transcript_path or not os.path.exists(transcript_path):
        return block(decided_by=decided_by, sources=sources, transcript_ref={"session_id": session_id})
    idx, text = turn(transcript_path)
    why = [s.strip() for s in SENT_RE.split(re.sub(r"\s+", " ", text)) if WHY_RE.search(s)]
    return block(why=" ".join(why[:3])[:600], decided_by=decided_by, sources=sources, origin="assistant_text",
                 transcript_ref={"session_id": session_id, "turn": idx, "transcript": os.path.basename(transcript_path)})
