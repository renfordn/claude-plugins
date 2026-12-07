"""Hook trigger evals: every plugin's hooks/hooks.json registers real events, fires the right
scripts for the right tool, and each registered command runs clean on a benign payload.

Three layers, all offline:
  1. Registry: event names are current Claude Code events, each entry is a command hook with a
     timeout, and the script it points at exists.
  2. Trigger matrix: a (plugin, event, tool/source) -> expected scripts table, evaluated with
     Claude Code's matcher rules (letters/digits/_/| = exact list, otherwise regex, empty = all).
     Catches a matcher that stops firing, or starts firing on the wrong tool.
  3. Smoke: every registered command is run with a minimal payload for its event in an empty
     temp cwd and must exit 0 (fail-open) with empty output or valid JSON-or-text.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUGINS = ["agent-isdd", "agent-nelly", "agent-tdd", "code-reviewer", "focus-ux"]

# Events documented at https://code.claude.com/docs/en/hooks (checked 2026-12-07).
KNOWN_EVENTS = {
    "SessionStart", "Setup", "UserPromptSubmit", "UserPromptExpansion", "PreSkillShellCommand",
    "PreToolUse", "PermissionRequest", "PermissionDenied", "PostToolUse", "PostToolUseFailure",
    "PostToolBatch", "Notification", "MessageDisplay", "SubagentStart", "SubagentStop",
    "TaskCreated", "TaskCompleted", "Stop", "StopFailure", "TeammateIdle", "InstructionsLoaded",
    "ConfigChange", "CwdChanged", "DirectoryAdded", "FileChanged", "WorktreeCreate",
    "WorktreeRemove", "PreCompact", "PostCompact", "PreModelSwitch", "PostModelSwitch",
    "Elicitation", "ElicitationResult", "SessionEnd",
}
# Tools that no longer exist; a matcher naming one is dead.
REMOVED_TOOLS = {"MultiEdit", "Task", "TodoWrite", "KillShell", "BashOutput", "SlashCommand"}
# Events whose matcher filters on something other than a tool name.
SOURCE_EVENTS = {"SessionStart", "SessionEnd", "PreCompact", "PostCompact"}


def _load(plugin):
    with open(os.path.join(REPO, plugin, "hooks", "hooks.json"), encoding="utf-8") as fh:
        return json.load(fh)["hooks"]


def _entries():
    for plugin in PLUGINS:
        for event, entries in _load(plugin).items():
            for entry in entries:
                yield plugin, event, entry


def matches(matcher, value):
    """Claude Code matcher semantics: empty/* = all; [A-Za-z0-9_|]+ = exact alternatives; else regex."""
    if not matcher or matcher == "*":
        return True
    if re.fullmatch(r"[A-Za-z0-9_|]+", matcher):
        return value in matcher.split("|")
    return re.search(matcher, value) is not None


def scripts_fired(plugin, event, value=""):
    out = []
    for entry in _load(plugin).get(event, []):
        if matches(entry.get("matcher", ""), value):
            for h in entry["hooks"]:
                out.append(_script(h["command"]))
    return out


def _script(command):
    return re.search(r"hooks/([\w.]+)", command).group(1)


def _all_commands():
    for plugin, event, entry in _entries():
        for h in entry["hooks"]:
            yield pytest.param(plugin, event, entry.get("matcher", ""), h,
                               id=f"{plugin}-{event}-{_script(h['command'])}")


# ---------------------------------------------------------------------------
# 1. Registry
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("plugin,event,matcher,hook", list(_all_commands()))
def test_registered_hook_is_well_formed(plugin, event, matcher, hook):
    assert event in KNOWN_EVENTS, f"{event} is not a current Claude Code hook event"
    assert hook["type"] == "command"
    assert isinstance(hook.get("timeout"), int) and 0 < hook["timeout"] <= 30, \
        "every hook needs an explicit short timeout (default is 600s)"
    script = _script(hook["command"])
    assert os.path.isfile(os.path.join(REPO, plugin, "hooks", script)), script
    if event not in SOURCE_EVENTS:
        assert not (set(re.split(r"[|]", matcher)) & REMOVED_TOOLS), f"dead matcher {matcher}"


def test_session_start_matchers_use_documented_sources():
    for plugin, event, entry in _entries():
        if event == "SessionStart":
            sources = set(entry.get("matcher", "").split("|"))
            assert sources <= {"startup", "resume", "clear", "compact", "fork", ""}


# ---------------------------------------------------------------------------
# 2. Trigger matrix
# ---------------------------------------------------------------------------

FIRES = [
    # (plugin, event, tool or source, scripts that must fire)
    ("agent-isdd", "PreToolUse", "Agent", ["design_spec_gate.py", "slice_spec_gate.py", "before_continue.py"]),
    ("agent-isdd", "PreToolUse", "Write", ["memory_slug_guard.py", "memory_permission.py", "pre_write_dispatch.py"]),
    ("agent-isdd", "PreToolUse", "NotebookEdit", ["pre_write_dispatch.py"]),
    ("agent-isdd", "PreToolUse", "Bash", ["commit_audit_gate.py"]),
    ("agent-isdd", "PostToolUse", "Bash", ["post_write_check.py"]),
    ("agent-isdd", "PostToolUse", "Edit", ["post_write_check.py"]),
    ("agent-isdd", "PostToolUse", "ExitPlanMode", ["approval.py"]),
    ("agent-isdd", "SessionStart", "compact", ["session_start.py"]),
    ("agent-isdd", "PreCompact", "manual", ["precompact_snapshot.py"]),
    ("agent-isdd", "UserPromptSubmit", "", ["resume_context.py"]),
    ("agent-isdd", "Stop", "", ["stop_check.py"]),
    ("agent-isdd", "SubagentStop", "agent-isdd:plan-reviewer-tier1", ["subagent_dispatch.py"]),
    ("agent-tdd", "PreToolUse", "SendMessage", ["review_gate.py"]),
    ("agent-tdd", "PreToolUse", "Bash", ["wait_loop_guard.py"]),
    ("agent-tdd", "PreToolUse", "Edit", ["red_first_guard.py"]),
    ("agent-tdd", "PostToolUse", "Bash", ["review_gate.py"]),
    ("agent-tdd", "SubagentStop", "agent-tdd:agent-TDD", ["tdd_subagent_stop.py", "review_gate.py"]),
    ("agent-tdd", "SessionStart", "startup", ["tdd_session_start.py"]),
    ("agent-nelly", "PreToolUse", "Write", ["nelly_schema_guard.py", "nelly_slug_guard.py", "nelly_summary_guard.py",
                                            "nelly_digest_guard.py", "nelly_memory_permission.py",
                                            "nelly_proactive_surface.py"]),
    ("agent-nelly", "PreToolUse", "Bash", ["nelly_delete_guard.py"]),
    ("agent-nelly", "PostToolUse", "Bash", ["nelly_auto_extract.py", "nelly_commit_extract.py"]),
    ("agent-nelly", "PostToolUseFailure", "Bash", ["nelly_auto_extract.py"]),
    ("agent-nelly", "PostToolUse", "Read", ["nelly_hotspot_tracker.py"]),
    ("agent-nelly", "PostToolUse", "Write", ["nelly_index_update.py", "nelly_hotspot_tracker.py"]),
    ("agent-nelly", "SessionEnd", "other", ["nelly_session_end.py"]),
    ("agent-nelly", "Stop", "", ["nelly_stop_capture.py"]),
    ("code-reviewer", "PreToolUse", "Bash", ["pre_push_offer.py"]),
    ("code-reviewer", "SubagentStop", "code-reviewer:code-reviewer", ["pre_push_offer.py"]),
    ("focus-ux", "SessionStart", "resume", ["render_path_hint.py"]),
    ("focus-ux", "UserPromptSubmit", "", ["checkpoint_optin.py"]),
    ("focus-ux", "Stop", "", ["checkpoint_push.py"]),
]

SILENT = [
    # Must NOT fire: a matcher that widened would add latency/denials to unrelated tools.
    ("agent-isdd", "PreToolUse", "Read"),
    ("agent-isdd", "PreToolUse", "Grep"),
    ("agent-isdd", "PostToolUse", "Read"),
    ("agent-tdd", "PreToolUse", "Read"),
    ("agent-tdd", "PostToolUse", "Edit"),
    ("agent-tdd", "SessionStart", "fork"),
    ("agent-nelly", "PreToolUse", "Read"),
    ("agent-nelly", "PostToolUse", "Grep"),
    ("agent-nelly", "PostToolUseFailure", "Write"),
    ("agent-nelly", "PostToolUseFailure", "Read"),
    ("code-reviewer", "PreToolUse", "Write"),
    ("code-reviewer", "PreToolUse", "Edit"),
    ("focus-ux", "SessionStart", "fork"),
]


@pytest.mark.parametrize("plugin,event,value,expected", FIRES,
                         ids=[f"{p}-{e}-{v or 'any'}" for p, e, v, _ in FIRES])
def test_hook_fires_for(plugin, event, value, expected):
    assert sorted(scripts_fired(plugin, event, value)) == sorted(expected)


@pytest.mark.parametrize("plugin,event,value", SILENT,
                         ids=[f"{p}-{e}-{v}" for p, e, v in SILENT])
def test_hook_does_not_fire_for(plugin, event, value):
    assert scripts_fired(plugin, event, value) == []


def test_matcher_semantics_helper():
    assert matches("Write|Edit", "Edit") and not matches("Write|Edit", "Bash")
    assert matches("", "anything") and matches("*", "anything")
    assert not matches("Write|Edit", "MultiEdit")  # exact list, not substring
    assert matches("^mcp__.*", "mcp__x")  # regex path


# ---------------------------------------------------------------------------
# 3. Smoke: each registered command runs clean on a benign payload
# ---------------------------------------------------------------------------

def _payload(event, matcher, cwd):
    tool = (matcher.split("|")[0] if matcher and event not in SOURCE_EVENTS and event != "SessionStart" else "Bash")
    base = {"session_id": "smoke", "cwd": cwd, "transcript_path": os.path.join(cwd, "t.jsonl"),
            "hook_event_name": event, "permission_mode": "default"}
    if event in ("PreToolUse", "PostToolUse", "PostToolUseFailure"):
        inputs = {
            "Bash": {"command": "ls"},
            "Write": {"file_path": os.path.join(cwd, "f.txt"), "content": "x"},
            "Edit": {"file_path": os.path.join(cwd, "f.txt"), "old_string": "a", "new_string": "b"},
            "NotebookEdit": {"notebook_path": os.path.join(cwd, "n.ipynb"), "new_source": "x"},
            "Read": {"file_path": os.path.join(cwd, "f.txt")},
            "Agent": {"subagent_type": "general-purpose", "prompt": "hi", "description": "d"},
            "SendMessage": {"to": "x", "message": "hi"},
            "ExitPlanMode": {"plan": "p"},
        }
        base.update(tool_name=tool, tool_input=inputs.get(tool, {}), tool_use_id="toolu_smoke")
        if event == "PostToolUse":
            base["tool_response"] = {"stdout": "", "stderr": "", "interrupted": False}
        if event == "PostToolUseFailure":
            base.update(error="Exit code 1\nboom", is_interrupt=False)
    elif event in ("SubagentStop", "SubagentStart"):
        base.update(agent_id="agent-smoke", agent_type="general-purpose", last_assistant_message="done",
                    stop_hook_active=False)
    elif event == "Stop":
        base.update(stop_hook_active=False, last_assistant_message="done")
    elif event == "UserPromptSubmit":
        base["prompt"] = "hello"
    elif event == "SessionStart":
        base["source"] = "startup"
    elif event == "SessionEnd":
        base["reason"] = "other"
    elif event == "PreCompact":
        base["trigger"] = "manual"
    return base


@pytest.mark.parametrize("plugin,event,matcher,hook", list(_all_commands()))
def test_registered_command_runs_clean_on_benign_payload(plugin, event, matcher, hook, tmp_path):
    cwd = tmp_path / "proj"
    cwd.mkdir()
    home = tmp_path / "home"
    home.mkdir()
    root = os.path.join(REPO, plugin)
    env = dict(os.environ,
               HOME=str(home),
               CLAUDE_PLUGIN_ROOT=root,
               CLAUDE_PLUGIN_DATA=str(tmp_path / "data" / plugin),
               NELLY_SESSION_STATE_DIR=str(tmp_path / "state"))
    env.pop("CLAUDE_PLUGIN_OPTION_SHARED_MEMORY_ROOT", None)
    os.makedirs(env["CLAUDE_PLUGIN_DATA"])
    os.makedirs(env["NELLY_SESSION_STATE_DIR"])
    command = hook["command"].replace("${CLAUDE_PLUGIN_ROOT}", root).replace("python3", sys.executable, 1)
    proc = subprocess.run(command, shell=True, cwd=cwd, env=env, text=True, capture_output=True,
                          input=json.dumps(_payload(event, matcher, str(cwd))), timeout=hook["timeout"] * 2)
    assert proc.returncode == 0, f"exit {proc.returncode}: {proc.stderr[:300]}"
    out = proc.stdout.strip()
    if out.startswith("{"):
        json.loads(out)  # structured output must be valid JSON
