---
name: isdd
description: Entry point for SDD. Use when the user wants to plan, spec or build a feature; continue it; check status; go back a phase; set up; see memory; sync the board; or pick what's next.
user-invocable: false
---

# SDD router

The user never names commands or skills. Read their request, pick one row, invoke it, and never ask them to
rerun anything differently.

| User intent | Invoke |
|---|---|
| New feature, change, idea, ticket, PRD, "let's build X" | `spec-driven-development` (start; `requirements-agent` interviews if vague) |
| "Continue", "resume", "next step", "keep going" | `isdd-continue` (no active feature: confirm, then start) |
| "Where are we", "status", "what's blocked" | `isdd-status` (read-only) |
| "What should I work on", "what's stalled", multiple features | `isdd-pickup` |
| "Go back to requirements/design", "redo the design" | `isdd-rewind` (confirm target phase first) |
| First time, "set this up", "how does this work" | `isdd-init` |
| "Show memory", "what do we know about this project" | `isdd-memory` |
| "Sync the board", "plan board out of date" | `isdd-board-sync` (confirm before prune) |
| "Check this design/plan is right" | `plan-reviewer` |

Rules:
- While a workflow is active, prefer continuing it over starting a new one.
- Two rows fit: ask one short question, then act.
- Rewind and board prune change state: confirm in one line first.
- Use plain language in replies; do not tell the user slash commands or skill names.
