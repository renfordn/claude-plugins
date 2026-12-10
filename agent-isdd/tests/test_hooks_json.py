"""Structural tests for hooks/hooks.json -- confirms new hook registrations exist and the
file stays valid JSON, without needing to actually fire each hook (see the corresponding
test_<hook_name>.py files for behavioral coverage).
"""
import json
import os
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HOOKS_JSON = os.path.join(REPO_ROOT, "hooks", "hooks.json")


def _load():
    with open(HOOKS_JSON, "r", encoding="utf-8") as fh:
        return json.load(fh)


def _commands_for(config, event, matcher_substr=None):
    commands = []
    for entry in config.get("hooks", {}).get(event, []):
        if matcher_substr and matcher_substr not in entry.get("matcher", ""):
            continue
        for h in entry.get("hooks", []):
            commands.append(h.get("command", ""))
    return commands


class HooksJsonStructureTests(unittest.TestCase):
    def test_is_valid_json(self):
        _load()  # raises on malformed JSON

    def test_post_write_check_registered_on_post_tool_use(self):
        """state_consistency_check.py + phase_task_sync.py were merged into
        post_write_check.py (Fix #5) to halve subprocess spawns per write."""
        config = _load()
        commands = _commands_for(config, "PostToolUse", "Edit|Write|MultiEdit|NotebookEdit")
        self.assertTrue(any("post_write_check.py" in c for c in commands))
        # Old scripts must no longer be wired directly — they are now internal
        # implementation details called from post_write_check.py.
        self.assertFalse(any("state_consistency_check.py" in c for c in commands))
        self.assertFalse(any("phase_task_sync.py" in c for c in commands))

    def test_nelly_spawn_failure_not_registered(self):
        """Removed 2026-09-16: hooks/nelly_spawn_failure.py was built to catch a
        subagent_type-not-found spawn failure, first on PostToolUse, then (after that was
        found wrong) on PostToolUseFailure. Live-tested and confirmed by Claude Code's own
        docs: subagent_type resolution happens during model-output parsing, before the
        PreToolUse/PostToolUse/PostToolUseFailure lifecycle begins at all -- routing failures
        never reach any tool-use hook. The hook was permanently unreachable for its one
        purpose regardless of which event it was bound to; removed rather than kept as
        documented-but-dead code (see workflow-manager/SKILL.md's Availability Check section
        for where this self-healing now actually lives: the orchestrating skill itself, which
        does see the routing failure directly)."""
        config = _load()
        for event in ("PostToolUse", "PostToolUseFailure"):
            commands = _commands_for(config, event, "Agent")
            self.assertFalse(any("nelly_spawn_failure.py" in c for c in commands))

    def test_design_spec_gate_registered_before_before_continue(self):
        """design_spec_gate.py (2026-09-16) must be registered on PreToolUse/Agent, ordered
        before before_continue.py so a deny can short-circuit ahead of state-coordination
        work (see design.md's Architecture Or Code Touchpoints, touchpoint 5)."""
        config = _load()
        commands = _commands_for(config, "PreToolUse", "Agent")
        self.assertTrue(any("design_spec_gate.py" in c for c in commands))
        gate_idx = next(i for i, c in enumerate(commands) if "design_spec_gate.py" in c)
        continue_idx = next(i for i, c in enumerate(commands) if "before_continue.py" in c)
        self.assertLess(gate_idx, continue_idx)

    def test_slice_spec_gate_reenabled_for_fast_track(self):
        """Phase 2+3 (Design Spec handoff) eliminated *unconditional* per-slice Slice Spec
        validation -- a real Design Spec prompt has no field-labeled Task description/Test
        Intent text, so this gate was removed from hooks.json entirely rather than left to
        misfire on every Design Spec handoff. Re-enabled 2026-09-17 for Track: Fast, which
        reintroduces a genuine single-slice Slice Spec handoff (see slice_spec_gate.py's own
        module docstring) -- the hook itself reads workflow-state.json's Track and no-ops for
        Track: Standard, so it's now safe to register unconditionally on PreToolUse/Agent."""
        config = _load()
        commands = _commands_for(config, "PreToolUse", "Agent")
        self.assertTrue(any("slice_spec_gate.py" in c for c in commands),
                        "slice_spec_gate.py should be registered on PreToolUse/Agent")
        gate_idx = next(i for i, c in enumerate(commands) if "slice_spec_gate.py" in c)
        continue_idx = next(i for i, c in enumerate(commands) if "before_continue.py" in c)
        self.assertLess(gate_idx, continue_idx,
                         "slice_spec_gate.py must run before before_continue.py so a deny "
                         "can short-circuit ahead of state-coordination work, same reasoning "
                         "as design_spec_gate.py's own ordering.")


class Release2HooksRegisteredTests(unittest.TestCase):
    def test_single_pre_write_dispatch_registered(self):
        config = _load()
        entries = [e for e in config["hooks"]["PreToolUse"]
                   if any("pre_write_dispatch.py" in h["command"] for h in e["hooks"])]
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["matcher"], "Write|Edit|MultiEdit|NotebookEdit")
        hooks = [h for h in entries[0]["hooks"] if "pre_write_dispatch.py" in h["command"]]
        self.assertEqual(hooks[0].get("timeout"), 5)

    def test_guards_not_registered_separately(self):
        config = _load()
        for event in ("PreToolUse",):
            commands = _commands_for(config, event)
            for name in ("state_guard.py", "complete_guard.py", "user_led_guard.py"):
                self.assertFalse(any(name in c for c in commands), name)

    def test_approval_on_exit_plan_mode(self):
        self.assertTrue(any("approval.py" in c for c in _commands_for(_load(), "PostToolUse", "ExitPlanMode")))

    def test_resume_context_user_prompt_submit_timeout_5(self):
        entries = _load()["hooks"]["UserPromptSubmit"]
        hooks = [h for e in entries for h in e["hooks"] if "resume_context.py" in h["command"]]
        self.assertEqual(len(hooks), 1)
        self.assertEqual(hooks[0].get("timeout"), 5)


    def test_slice_map_module_is_listed_beside_the_command_hooks(self):
        """The slice-map pane is a hooks module: it sits in the same hooks.json as the command
        hooks, and the file it names must exist (a missing module would silently not load)."""
        config = _load()
        self.assertIn("./slice-map/register.tsx", config.get("modules", []))
        for rel in config["modules"]:
            self.assertTrue(os.path.isfile(os.path.join(os.path.dirname(HOOKS_JSON), rel)), rel)
        self.assertIn("SessionStart", config["hooks"])  # command hooks are unaffected


if __name__ == "__main__":
    unittest.main()
