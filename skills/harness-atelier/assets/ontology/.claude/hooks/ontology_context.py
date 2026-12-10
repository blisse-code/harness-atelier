#!/usr/bin/env python3
"""UserPromptSubmit: adds the project records that match the prompt (FTS + graph walk, scripts/ontology/context.py)
as additionalContext, labelled as data. Also remembers the prompt and transcript path so the gates can tell who
named whom (points of view) and read Claude's stated reasons. Harness notifications and relayed helper reports arrive
as prompts but aren't a person asking: they get nothing. Off with .harness/ontology.json; fails open."""
import json
import os
import sys

root = os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or os.getcwd())
try:
    data = json.load(sys.stdin)
    root = os.path.abspath(os.environ.get("CLAUDE_PROJECT_DIR") or data.get("cwd") or root)
    if os.environ.get("ONTOLOGY_HOOK_TEST_CRASH"):
        raise RuntimeError("test crash")
    sys.path.insert(0, os.path.join(root, "scripts", "ontology"))
    import common
    if common.config(root)["enabled"]:
        import context
        import gate
        prompt = data.get("prompt") or ""
        common.save_prompt(root, data.get("session_id", ""), prompt, gate.now(), data.get("transcript_path", ""))
        out = "" if context.automated(prompt) else context.build(root, prompt)
        if out:
            print(json.dumps({"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": out}}))
except Exception:
    try:
        sys.path.insert(0, os.path.join(root, "scripts", "ontology"))
        import gate
        gate.log_error(root, "ontology-context")
    except Exception:
        pass
sys.exit(0)
