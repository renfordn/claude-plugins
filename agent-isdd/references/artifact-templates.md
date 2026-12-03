# Artifact Templates

Use these templates as the default structure for per-feature artifacts. These are plugin-
generated state, not source — they live under the project's central SDD memory directory
(`${CLAUDE_PLUGIN_DATA}/sdd-memory/<project-slug>/`, resolved via `hooks/sdd_memory.py`), never inside the
repo itself.

For a filled example, see `references/example-feature/`.

Feature root:

```text
<sdd-memory-dir>/spec/<YYYY-MM-DD-feature-slug>/
```

## `intent/intent.md`

```md
# Intent: <feature title>

## Project Intent

<From `agent-nelly:agent-nelly` stored Intent, or "not yet captured">

## Feature Goal

<One line: derived from project Intent, describes what this feature achieves for the user>

## Success Signals

- <Observable signal 1: how you'll know this succeeded>
- <Observable signal 2: measurable outcome>

## Anti-Patterns

- <What would indicate failure or misalignment>

## Intent Anchor

- ID: <SHA256 hash of this file's content — used for drift detection>
- Generated: <YYYY-MM-DDTHH:MM:SSZ>

```

Used by `workflow-manager` at start to seed feature `Goal` field and track alignment throughout Requirements → Design → Implementation. All downstream specs reference this anchor; Intent drift is detected by hash mismatch.

## `workflow-state.md`

```md
# Workflow State: <feature title>

## Feature

- Title: <feature title>
- Slug: <YYYY-MM-DD-feature-slug>
- Goal: <one line — the user's actual objective for this feature, seeded from `agent-nelly:agent-nelly`'s stored Intent at start if available, otherwise from the user; not the same as the problem statement>
- Intent Hash: <anchor ID from intent.md, used for drift detection>
- Intent Alignment Status: <aligned | drift | unreviewed>

## Current State

- Current Phase: <Requirements | Design | Tasks | Implementation | Complete>
- Track: <Fast | Standard>
- Risk: <low | elevated | high>
- Risk Reason: <one line; Risk only rises, never by diff size>
- Previous Phase: <None | Requirements | Design | Tasks | Implementation>
- Workflow Status: <In Progress | Blocked | Awaiting Confirmation | Awaiting Implementation Request | Complete>
- Pause Reason: <None | blocker | confirmation required | waiting for implementation request>
- Next Action: <next concrete workflow step>

## Hook Status

- Last Hook Run: <before-continue | before-requirements | after-requirements | before-design | after-design | after-tasks | None>
- Last Hook Outcome: <Passed | Paused | Repaired State | Handed Off | Completed | None>
- Last Hook Decision: <continue | pause | handoff | complete | None>
- Hook Notes: <short reason or summary>

## Ownership

- Current Owner: <User | Spec Driven Development>
- Implementation Requested: <Yes | No>
- Implementation Mode: <agent | user>
- Approval Hash: <hash recorded at ExitPlanMode approval>
- Review Fallback: <None | reason a high-risk slice shipped without a reviewer run>

## Last Updated

- Date: <YYYY-MM-DD>
```

## Workflow Manager Interpretation Notes

Use `workflow-state.md` as a compact machine-readable summary for the workflow.

- `Current Phase` is the primary continuation pointer, and is what the top-level breadcrumb (see `references/ux-conventions.md`) reads directly — no separate progress field exists or should be invented.
- **`Tasks` (added 2026-09-24, clarifying long-standing but undocumented behavior)**: originally
  meant a distinct phase where `agent-isdd` itself authored an agent-friendly task breakdown from
  `design.md` — superseded once `agent-tdd` took over task slicing internally during the Design
  Spec handoff (see `INTEROP.md`'s "→ agent-tdd" section). `agent-isdd` never sets `Current Phase:
  Tasks` on the initial Design-approved handoff path (that goes straight to `Implementation`, per
  `workflow-manager/SKILL.md`'s `handoff` Action Rule). It's set only as a **rollback-landing
  state**, reached either directly via `/isdd-rewind Tasks` or via a human (or `code-reviewer`)
  relaying a mid-implementation finding that the task-level plan — not the design — was wrong
  (`SDD-ROLLBACK-REQUEST: target=Tasks`, see `INTEROP.md`'s "← agent-tdd / code-reviewer
  (rollback request)" section) — both funnel through the same Rewind Contract. On `continue` with
  `Current Phase: Tasks`, `spec-driven-development` re-invokes its Implementation Handoff step
  directly — rebuilding the Design Spec from the still-approved `requirements.md`/`design.md` and
  re-spawning `agent-tdd` — rather than re-entering Requirements or Design authoring.
- `Track` is set once at Start (see `skills/spec-driven-development/references/fast-track.md`) and absent/unset means `Standard` — no migration needed for features started before this field existed. `Track: Fast` means `requirements-agent` used its Fast Track entry mode and the Implementation Handoff will send a single Slice Spec with review skipped, never a Design Spec; no `tasks.md` is produced. It can flip from `Fast` to `Standard` mid-flight (the Fast Track escape hatch) but never the other way around.
- `Goal` is seeded once via `agent-nelly:agent-nelly` (if available) when the feature starts and rarely rewritten; `agent-nelly:agent-nelly` uses it for the goal-alignment check in every brief it returns.
- `Workflow Status` determines whether the next action is to continue, pause, hand off, or complete.
- `Pause Reason` must align with any unresolved blocker or confirmation checkpoint in the phase artifacts.
- `Next Action` should describe the smallest next workflow step, not a broad goal.
- `Last Hook Run` and `Last Hook Outcome` show which lifecycle checkpoint most recently controlled progression.
- `Last Hook Decision` should align with the current workflow status and next action.

## `requirements/requirements.md`

```md
# Requirements: <feature title>

## Status

- Phase: Requirements
- State: Draft | Blocked | Approved
- Last Updated: <YYYY-MM-DD>

## Source Inputs

- Origin: <idea | ticket | PRD | bug report | migration | pasted code>
- References:
  - <link or identifier>

## Problem Statement

<Concise prose describing the current problem.>

## User Outcome

- <Outcome 1>
- <Outcome 2>

## Constraints

- [ ] <Constraint 1>
- [ ] <Constraint 2>

## Non-Goals

- [ ] <Non-goal 1>
- [ ] <Non-goal 2>

## Dependencies

- [ ] <Dependency 1>
- [ ] <Dependency 2>

## Edge Cases

- [ ] <Edge case 1>
- [ ] <Edge case 2>

## Success Criteria

- [ ] <Observable success criterion 1>
- [ ] <Observable success criterion 2>

## Non-Functional Constraints

- Throughput: <concrete value/range, or `N/A: <one-line reason>`>
- Data Volume: <concrete value/range, or `N/A: <one-line reason>`>
- Concurrency: <concrete value/range, or `N/A: <one-line reason>`>
- Latency Budget: <concrete value/range, or `N/A: <one-line reason>`>

## EARS Requirements

- `Ubiquitous`: When <trigger>, the <system> shall <response>.
- `Event-driven`: When <event>, the <system> shall <response>.
- `State-driven`: While <state>, the <system> shall <response>.
- `Optional-feature`: Where <feature is present>, the <system> shall <response>.
- `Unwanted-behavior`: If <undesired condition>, then the <system> shall <response>.

## Open Gaps

- [ ] <Missing detail or ambiguity>

## Approval Checkpoint

- [ ] Problem statement is clear
- [ ] User outcome is clear
- [ ] Constraints are clear
- [ ] Non-goals are clear
- [ ] Dependencies are clear
- [ ] Edge cases are clear
- [ ] Success criteria are clear
- [ ] Non-Functional Constraints are populated (value or explicit N/A)
- [ ] EARS requirements are present
- [ ] No unresolved ambiguity remains

## Phase Completion

- [ ] All required requirement sections are populated
- [ ] Open Gaps contains no blocking unresolved item
- [ ] State can be marked `Approved`
```

Each `Approval Checkpoint` / `Phase Completion` line above is also the exact
item set the calling skill mirrors into the harness's `TaskCreate` checklist
on entry to this phase — the markdown checklist is the single source of
truth; the task list is only a rendering of it. This is driven directly by
the calling skill (see `references/ux-conventions.md`).

## `design/design.md`

```md
# Design: <feature title>

## Status

- Phase: Design
- State: Draft | Blocked | Approved
- Last Updated: <YYYY-MM-DD>

## Design Summary

<Short prose summary of the selected design.>

## Research Basis

- Wide-pass candidates: <files/modules `research-consolidator` flagged as touched-area candidates>
- Deep-pass findings: <load-bearing files `research-consolidator` actually read, and what each one constrains>
- Memory brief used: <one-line reference to the `agent-nelly:agent-nelly` brief this design was seeded with, if available>

## Scope Mapping To Requirements

- Requirement: <requirement or criterion>
  - Design Response: <how the design satisfies it>

## Architecture Or Code Touchpoints

- <Module or boundary 1>: <change summary>
- <Module or boundary 2>: <change summary>

## Parallelism Seams

- Independent units: <modules or files that can be built and tested separately, one line each>
- Land first (contract): <shared types, interfaces or fixtures every unit builds against>
- Shared files: <registries, manifests, hooks.json, `__init__.py` that several units would edit, and how to avoid a shared edit>
- Or: "single module, serial" when the work cannot be split

## Data Contracts And Interfaces

- Interface: <name>
  - Inputs: <...>
  - Outputs: <...>
  - Invariants: <...>

## States, Flows, And Edge-Case Handling

- Primary flow:
  - <step>
- Edge case:
  - <handling>

## Validation Strategy

- Unit:
  - <target>
- Integration:
  - <target>
- Manual:
  - <target>

## Risks And Tradeoffs

- Risk: <risk>
  - Mitigation: <mitigation>

## Improvement Opportunities & Blast Radius

### Blast Radius

<Prose: touched area(s), who/what is affected, ripple effects of this design.>

### Security Findings (blocking)

- [ ] Finding: <text> / Pause Reason: <text> / Resolution: <pending | resolved and how>

### Prerequisite Fixes & Refactors (sequenced before feature work)

Defects and structural changes on the feature's own code path, from `research-consolidator`'s
Assumption audit. Task slicing turns each into a `fix`/`refactor` slice ordered ahead of the
feature slices that depend on it.

- [ ] fix | refactor: <file:line — what, and why the feature needs it> / Needed by: <design section>

### Refactor & Reduction Opportunities (non-blocking)

- [ ] <opportunity>

### Best-Practice Notes (non-blocking)

- [ ] <note>

## Open Questions

- [ ] <question>

## Phase Decision

- [ ] Design supports current requirements
- [ ] Design is testable
- [ ] Design avoids unresolved contradictions
- [ ] No unresolved Security Finding remains
- [ ] Ready to move to Tasks (`Track: Standard`) or ready for direct Slice Spec handoff
      (`Track: Fast` — no `tasks.md` is produced on this track; see `design-author/SKILL.md`'s
      Design Gate)

## Phase Completion

- [ ] Requirement coverage is explicit
- [ ] Architecture or code touchpoints are named
- [ ] Interfaces or contracts are described
- [ ] Validation strategy is credible
- [ ] State can be marked `Approved`
```

## `tasks/tasks.md`

> **Superseded 2026-09-24:** `agent-isdd` never writes `tasks.md`. Per the Phase 2+3 revised
> architecture (see `agent-isdd/INTEROP.md`'s "→ agent-tdd" section and `agent-tdd/INTEROP.md`'s
> "Design Spec Mode" section), `agent-tdd` produces `tasks.md` entirely on its own during the
> Design Spec handoff, using a slice-based schema (`## Slice N: <behavior>` with Risk Tier,
> Depends On, Files, Test Intent, Validation Target, Ordered Steps, no `## Phase Status` block and
> no `## Phase N:` sections) — not the Phase-based structure below. The authoritative format lives
> in `agent-tdd/agents/agent-TDD.md`'s "tasks.md Format (Design Spec Mode Output)" section and is
> schema'd in `agent-tdd/references/tasks-schema.json`. The template below is kept only as
> historical reference for the old (pre-Phase-2+3) structure; the `references/example-feature/`
> artifacts have already been reshaped to the current slice-based schema, so nothing else in this
> repo still models the structure below as current.

```md
# Tasks: <feature title>

## Phase Status

- Current Phase: Tasks
- State: Draft | Blocked | Ready For Implementation | In Progress | Complete
- Last Updated: <YYYY-MM-DD>

## Execution Rules

- Preserve approved requirements and design intent.
- Keep slices to one behavior change and/or one file or module touched if possible.
- Tests first where implementation follows.
- Refactor only after green.
- Pause on ambiguity, conflicting constraints, weak testability, high-risk migration, or oversized tasks.
- Tag each task's Risk Tier (`standard` or `high-risk`) per design.md's Risks And Tradeoffs section.

## Phase 1: <phase name>

### Objective

<Single behavior-focused objective.>

### Risk Tier

- `standard` | `high-risk` — set `high-risk` only when design.md's Risks And Tradeoffs section
  names a risk touching this task's files/module, or this task is itself a high-risk migration.
  Default `standard`. Drives whether `spec-driven-development`'s Implementation Handoff spawns
  `agent-tdd:test-author` before `agent-tdd:agent-TDD` (see `INTEROP.md` at the repo root).

### Prerequisites

- <dependency or prior decision>

### Depends On

- <task-id, ...> — bare task ids only, no embedded prose; empty list `[]` when this task has no
  task-level dependency. References other task ids in this same `tasks.md`. A genuinely
  narrative dependency (a product/architecture decision, not another task) stays in
  `Prerequisites` instead — the two fields are not merged.

### Ordered Steps

1. <smallest safe task>
2. <next task>
3. <validation step>

### Test Intent

- Add or update:
  - <test target>
- Expected failing behavior:
  - <red condition>

### Validation Target

- Command:
  - `<exact command if known>`
- Evidence:
  - <expected pass condition>

### Unlocks

- Enables:
  - <next phase or task>

### Blockers Or Escalation

- [ ] <blocker or confirmation point>

## Phase 2: <phase name>

Repeat the same structure for each phase.

## Task Readiness Checklist

- [ ] At least one concrete implementation phase exists
- [ ] Each phase has explicit objective, Risk Tier, steps, test intent, and validation target
- [ ] Slices are safe for TDD
- [ ] No unresolved blocker requires confirmation before implementation
- [ ] State can be marked `Ready For Implementation`
```

## `recap/recap.md`

```md
# Recap: <feature title>

## Recap

<Short rolling summary of where the feature stands.>

## Current Phase

- <Requirements | Design | Implementation>

## Workflow Status

- Auto-Advance: <Yes | No>
- Pause Reason: <None | blocker | confirmation required | waiting for implementation request>

## Completed Phases

- [ ] Requirements
- [ ] Design
- [ ] Implementation (includes task slicing + Red-Green-Refactor, owned by agent-tdd)

## Open Items

- [ ] Question: <text>
- [ ] Debt: <text>
- [ ] Risk: <text>
- [ ] Security: <text>
- [ ] Improvement: <text>

## Decisions Made

- <decision>

## Assumptions

- <assumption>

## Goal Alignment Notes

- <any `agent-nelly:agent-nelly` goal-alignment flag raised during this feature, and how it was resolved>
- **[Phase 1.1]** Intent drift detected: <hash comparison: old hash vs. new hash; why it changed; how it was addressed>
- Alignment Status: aligned | drift | unreviewed

## Rollback History

- <one line per resolved rollback_pending entry: target, reason, source, when it was addressed>
- <e.g. "2026-09-18: target=Design, reason='interface wrong', source=agent-tdd — resolved by revising design.md's data contract">

## Escalation History

- <one line per resolved escalation_pending entry: from_model -> to_model, reason, outcome
  (succeeded | failed | ambiguous), when it was resolved — mirrors Rollback History above, but
  populated from workflow-state.json's escalation_history (see subagent_report.py's
  _classify_escalation_outcome)>
- <e.g. "2026-09-19: haiku -> sonnet, reason='context limit', outcome=succeeded, resolved 01:00">
- "none yet" when no escalation has occurred for this feature.

## Next Task

- <next concrete action>

## What Completed Work Enabled

- <completed task or phase>: <what it unlocked>
```
