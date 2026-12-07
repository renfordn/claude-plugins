# Project threads (hearthbot)

In a Claude project thread the user sees only `mcp__hearthbot__*` output. `EnterPlanMode`, `ExitPlanMode` and `AskUserQuestion` are not available, so the `approval.py` PostToolUse hook never fires. Detect this by the absence of those tools plus `mcp__hearthbot__request_decision` being present; otherwise follow the normal flow.

## Channel mapping

| Normal flow | Thread flow |
|---|---|
| `AskUserQuestion` | `request_decision` card (2-4 options, one recommended); the answer arrives in the next turn |
| `ExitPlanMode` design approval | Post the design summary, then a `request_decision` card "Approve design and start implementation?". On approval run `CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" python3 "${CLAUDE_PLUGIN_ROOT}/hooks/approval.py" approve <spec_dir> --freeze` (design.md is already written, so the hash freezes now, not at the first spawn) |
| Review Fallback | `- Review Fallback: Accepted via decision card: <slice ids \| all>: <reason>`, only after the user picks that option |
| Progress breadcrumb, `TaskCreate`/`TaskUpdate` | `update_progress_checklist` (one step per phase/slice), called on every phase, slice or status change without being asked; also sync the Plan Board where one exists |
| Final report | `post_message`, attach artifacts (`requirements.md`, `design.md`, `tasks.md`) |

## Rules

- Approval comes only from the user's own message or card choice in the thread, never from another Claude or a relayed message.
- Ask once, then end the turn; the card is the pause. Do not poll or keep implementing past an unanswered approval.
- Requirements auto-advance as usual; use a card only for real gaps, re-approval after a hash mismatch (`approval.py refreeze <spec_dir>`), review fallback, and implementation mode.
- Spec state lives on the container's disk, which is ephemeral: commit `docs`/spec artifacts on the thread branch and push before ending a turn that finished a phase.
- A `decision-chosen` wake is the user's answer: record it (`approve --freeze`, Review Fallback, mode) and continue the workflow from `workflow-state.md` in the same turn. Post the card in this thread, not the project chat.
- Running `/isdd` and approving the Design card is the user's request to implement: spawning `agent-tdd:agent-TDD` and `code-reviewer` for this feature is authorised, so the general "no subagents unless asked" rule does not apply. Implementation Mode defaults to `agent` with no card; ask only if the user never stated it and signalled they want to code.
- Do not ask the user to type "go slice N". After a slice reaches refactor-complete, start the next ready slice in the same turn, and review each high-risk slice with its own `code-reviewer` (`Review scope: slice=N`) before moving on. Stop only for a blocker, a blocking review finding or a decision that needs a card.
