#!/usr/bin/env python3
"""PostToolUse (Write|Edit|MultiEdit) ontology gate: ingests the changed record file into the graph with PROV
metadata, checks dangling evidence and contradictions, appends the decision to .harness/ledger.jsonl, and on a
violation returns {"decision": "block", "reason": <payload>} (scripts/ontology/gate.py). Off when
.harness/ontology.json has "enabled": false. Fails open on its own errors."""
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
    import gate
    code, out, err = gate.run_post(data, root)
except Exception:
    try:
        sys.path.insert(0, os.path.join(root, "scripts", "ontology"))
        import gate
        gate.log_error(root, "ontology-post")
    except Exception:
        pass
    sys.exit(0)
if out:
    print(out)
if err:
    sys.stderr.write(err + "\n")
sys.exit(code)
