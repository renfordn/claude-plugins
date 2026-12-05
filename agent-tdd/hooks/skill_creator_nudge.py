#!/usr/bin/env python3
"""PostToolUse Write/Edit: after a skill (skills/<name>/SKILL.md) or agent (agents/<name>.md)
edit, tell the session to run skill-creator on it, so each slice/thread does it without being
asked. Fires once per session per file. Fails open on any error."""
import hashlib
import json
import os
import re
import sys
import tempfile

TARGET = re.compile(r"(^|/)(skills/[^/]+/SKILL\.md|agents/[^/]+\.md)$")


def _seen(session, path):
    """True if already nudged for (session, path); records it otherwise."""
    base = os.path.join(os.environ.get("CLAUDE_PLUGIN_DATA") or tempfile.gettempdir(),
                        "skill-creator-nudge")
    os.makedirs(base, exist_ok=True)
    mark = os.path.join(base, hashlib.sha256(f"{session}\0{path}".encode()).hexdigest()[:32])
    if os.path.exists(mark):
        return True
    open(mark, "w").close()
    return False


def main():
    try:
        data = json.load(sys.stdin)
        path = (data.get("tool_input") or {}).get("file_path") or ""
        if not TARGET.search(path.replace("\\", "/")) or _seen(data.get("session_id", ""), path):
            return
        msg = (f"You edited {path}. Before finishing this slice, invoke the skill-creator skill "
               "(Skill tool, `skill-creator` or `anthropic-skills:skill-creator`) on it: review the "
               "instructions and description, and run its evals if the skill has an evals/ folder. "
               "Skip only if the user said not to.")
        print(json.dumps({"hookSpecificOutput": {"hookEventName": "PostToolUse",
                                                 "additionalContext": msg}}))
    except Exception:
        pass


if __name__ == "__main__":
    main()
