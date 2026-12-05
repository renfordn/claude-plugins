"""skill_creator_nudge: PostToolUse hook telling the session to run skill-creator after a skill/agent edit."""
import json
import os
import subprocess
import sys

import pytest

HOOK = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "hooks", "skill_creator_nudge.py")


def run(path, session="s1", tool="Edit", raw=None):
    stdin = raw if raw is not None else json.dumps(
        {"session_id": session, "tool_name": tool, "tool_input": {"file_path": path}})
    r = subprocess.run([sys.executable, HOOK], input=stdin, capture_output=True, text=True, timeout=10)
    assert r.returncode == 0
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""


@pytest.mark.parametrize("path", ["/r/agent-tdd/skills/slice-spec/SKILL.md",
                                  "/r/code-reviewer/agents/code-reviewer.md"])
def test_skill_or_agent_edit_nudges(path):
    ctx = run(path)
    assert "skill-creator" in ctx and path in ctx


@pytest.mark.parametrize("path", ["/r/agent-tdd/hooks/x.py", "/r/README.md",
                                  "/r/agent-tdd/skills/slice-spec/references/a.md"])
def test_other_paths_silent(path):
    assert run(path) == ""


def test_once_per_session_and_path():
    p = "/r/a/skills/s/SKILL.md"
    assert run(p) and run(p) == ""
    assert run(p, session="s2")


def test_bad_input_fails_open():
    assert run(None, raw="not json") == ""
