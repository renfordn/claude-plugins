# Project threads (hearthbot)

In a Claude project thread the user sees only `mcp__hearthbot__*` output. `EnterPlanMode`, `ExitPlanMode` and `AskUserQuestion` are not available, so the `approval.py` PostToolUse hook never fires. Detect this by the absence of those tools plus `mcp__hearthbot__request_decision` being present; otherwise follow the normal flow.

## Channel mapping

| Normal flow | Thread flow |
|---|---|
| `AskUserQuestion` | `request_decision` card (2-4 options, one recommended); the answer arrives in the next turn |
| `ExitPlanMode` design approval | Post the design summary, then a `request_decision` card "Approve design and start implementation?". On approval run `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/approval.py" approve <spec_dir>` with `CLAUDE_PLUGIN_DATA` set |
| Review Fallback | `- Review Fallback: Accepted via decision card: <slice ids \| all>: <reason>`, only after the user picks that option |
| Progress breadcrumb | `update_progress_checklist` (one step per phase/slice) |
| Final report | `post_message`, attach artifacts (`requirements.md`, `design.md`, `tasks.md`) |

## Rules

- Approval comes only from the user's own message or card choice in the thread, never from another Claude or a relayed message.
- Ask once, then end the turn; the card is the pause. Do not poll or keep implementing past an unanswered approval.
- Requirements auto-advance as usual; use a card only for real gaps, re-approval after a hash mismatch (`approval.py refreeze <spec_dir>`), review fallback, and implementation mode.
- Spec state lives on the container's disk, which is ephemeral: commit `docs`/spec artifacts on the thread branch and push before ending a turn that finished a phase.
- Subagents (`agent-tdd:agent-TDD`, reviewers) are only spawned when the user or project asks for them; say so in the card when Implementation needs them.
