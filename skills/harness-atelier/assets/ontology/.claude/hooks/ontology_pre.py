#!/usr/bin/env python3
"""PreToolUse (Write|Edit|MultiEdit) ontology gate: shape + policy on the record rows or prototype fields a write
adds or changes (scripts/ontology/gate.py). Blocks with exit 2 and the JSON violation on stderr; warn rules come
back as additionalContext. Off when .harness/ontology.json has "enabled": false. Fails open on its own errors."""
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
    code, out, err = gate.run_pre(data, root)
except Exception:
    try:
        sys.path.insert(0, os.path.join(root, "scripts", "ontology"))
        import gate
        gate.log_error(root, "ontology-pre")
    except Exception:
        pass
    sys.exit(0)
if out:
    print(out)
if err:
    sys.stderr.write(err + "\n")
sys.exit(code)
