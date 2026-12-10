# agent-isdd

An intent spec-driven development workflow for Claude Code and Claude Desktop. It owns the
**Planning** side: EARS-based **Requirements** and research-backed **Design**. Task slicing
and implementation are owned by separate sibling plugins:

- **[agent-tdd](https://github.com/renfordn/agent-tdd)** — task slicing (validate research,
  slice into TDD-sized phases, assign Risk Tiers), then strict Red-Green-Refactor TDD execution.
- **[code-reviewer](https://github.com/renfordn/code-reviewer)** — the mandatory review gate
  for implementation, invoked by whichever caller drives it. (agent-isdd's own `design-author`
  also requests one Deep design review before Tasks.)
- **[agent-nelly](https://github.com/renfordn/agent-nelly)** — goal-aware memory, briefs,
  cross-feature file-level caching, and cross-project promotion.

`agent-isdd` never drives task slicing, never drives the TDD loop, never invokes the
implementation review gate, and never owns a memory subsystem beyond its own per-feature `spec/`
artifacts. It produces a **Design Spec** at the Design → Implementation boundary and stops
(see "Handoff contract" for the scoped exceptions).

## Quickstart

```bash
claude plugin marketplace add renfordn/claude-plugins
claude plugin install agent-isdd@renfordn-plugins
```

Then, in a Claude Code session in your project:

Just describe what you want, e.g. "let's build X", "continue", or "where are we?". No commands to learn.

This starts (or continues) an EARS-requirements → design workflow, interviewing you where the
input is ambiguous. Asking for status shows the current phase without starting anything. See
[docs/install-and-verify.md](../docs/install-and-verify.md) in this repo for the full
multi-plugin install/verify guide, including installing `agent-tdd`/`code-reviewer` so a Design
Spec has somewhere to hand off to.

## Why this plugin exists

`agent-isdd` is the successor to the `sdd` plugin, which originally bundled requirements,
design, tasks, TDD implementation, code review, and memory into a single, oversized plugin.
Implementation, review, and memory were extracted first (`agent-tdd`, `code-reviewer`,
`agent-nelly`); this plugin is the last piece — the planning-only remainder of `sdd`, trimmed of
everything the siblings now own. See `CHANGELOG.md` for the full port/trim/drop breakdown.

## Workflow

Phase-gated, always in order: `Requirements` → `Design` → `Implementation` (task slicing +
Red-Green-Refactor, owned by agent-tdd). Each phase has a hard completion checklist (EARS format,
no unresolved ambiguity, explicit interfaces/touchpoints, research validated) before handoff.
State lives in `${CLAUDE_PLUGIN_DATA}/sdd-memory/<project-slug>/spec/<feature-slug>/` (see Storage section below).

**Intent:** Explicit, durable artifact (markdown). Captured at start, hash-validated on resume.
Drives Requirements, grounds Design, referenced by task slices.

**Research:** Unified pass during Design via `research-consolidator` (one pass, dual output for
Design + Tasks). Cached in `research/cache.md`. Agent-tdd reuses cache, skips re-research unless
invalid. Cross-feature file caching via agent-nelly can skip re-reading files on related features.

## How you use it

agent-isdd ships no slash commands. One hidden router skill (`isdd`) reads plain-language requests and
routes them to hidden skills: `spec-driven-development` (start a feature), `isdd-continue`, `isdd-status`,
`isdd-rewind`, `isdd-init`, `isdd-board-sync` (verify the Plan Board against local state, resync stale
records in one batch, prune orphaned and superseded cards after confirmation), `isdd-memory` (redirects to
`agent-nelly`) and `isdd-pickup`. Rewind and board sync ask you to confirm before changing anything.

The one thing agent-isdd draws itself is the slice map pane, opened by itself where the current repo has an active feature or on request:

- `/slices` — the slice map pane (Claude desktop and VS Code draw a graphic map, the terminal a text one): progress ring, wave-by-wave map, a "You are here" card, and the previous and next slice for the active feature. A hooks module in `hooks/slice-map/`; `slice_map_color_mode` forces day or night.

## Risk levels

`workflow-state.md` records `Risk: low | elevated | high` with a `Risk Reason`. Risk sets depth: **low**
takes the compact path (`Track: Fast` allowed, review skipped), **elevated** the full path, **high** the
full path plus a review of every slice before the feature can be marked Complete. Risk is judged by what
the change touches, never by diff size, and can only rise. See
`skills/spec-driven-development/references/risk-depth.md`.

## Implementation Mode

At the handoff you choose who implements. **Agent** (default): agent-tdd runs the slices; the Standard
track sends `Parallel: on`, so the tdd-parallel lead fans independent slices out in waves and runs
`test-author` for high-risk ones. **User-led**: you write the production code and the `isdd-coach` skill
coaches (tests, reviews, next step); user mode still has agent-tdd slice the work, but never implement it.
Claude's production edits are blocked by a guard, and switching mode is always your call.

## Approval

Plan approval is recorded and the requirements + design hash is frozen at the first agent-TDD spawn. If
the scope changes afterwards you are asked to re-approve. Only after you answer an `AskUserQuestion`, the
approval CLI records it: `python3 "${CLAUDE_PLUGIN_ROOT}/hooks/approval.py" approve <spec_dir>` (when plan
mode is unavailable) or `... refreeze <spec_dir>` (after re-approving changed scope).

## Confirmed actions

`isdd-rewind` and `isdd-board-sync` change state, so the router asks you to confirm first. The
design-author, requirements-agent and isdd-coach skills are reached through the workflow, not invoked directly.

## Plan Board (optional)

A living Artifact page that shows every feature's phase, status and next step, and stays current as
workflows move. Turn it on for a project by recording the page URL in `PLAN-BOARD.md` in that
project's SDD memory directory. The workflow then writes each feature's record at every phase or status
change, and `SessionStart` lists any feature whose record is out of date. One page can cover
several projects. Each record carries a script-built brief (goal, requirements and design state, risks,
slice progress, decisions, open items) refreshed on every write to a feature's state files; the page
toggles Open / Recently closed (older closed features sit in Archive) and shows the selected
feature's brief. `- Sync: off` in `PLAN-BOARD.md` turns it off for one project, and an optional
`- Brief Board:` line links the focus-ux Brief Board. Setup and details:
`skills/workflow-manager/references/plan-board.md`.

## Storage

Agent-isdd stores per-feature spec artifacts (requirements, design, tasks) in the Claude Code plugin data directory:

```
${CLAUDE_PLUGIN_DATA}/sdd-memory/
└── <project-slug>/
    └── spec/
        └── <feature-slug>/
            ├── workflow-state.md       # Phase, status, blockers
            ├── workflow-state.json     # Machine-readable state
            ├── requirements/           # Approved requirements
            ├── design/                 # Design + research basis
            ├── tasks/                  # TDD-sized task slices
            └── recap/                  # Summary, risks, handoff
    └── completed/
        └── <feature-slug>.md          # Condensed summary of a finished feature
```

### Cleanup of finished work

`scripts/sdd_cleanup.py` runs weekly (as part of the `nelly-weekly-consolidate` scheduled
task) to stop `sdd-memory/` from bloating:

- **Completed features:** a feature that is `Workflow Status: Complete` and has had no artifact
  changes for 14 days is condensed into `<project-slug>/completed/<feature>.md` (goal, success
  signals, decisions, open follow-ups, commits, final state). Its requirements, design, tasks,
  recap, intent and workflow state are then deleted. Hook bookkeeping files
  (`workflow-state.json`, telemetry, `subagent-reports.md`) don't count as changes.
- **Handing summaries to agent-nelly:** each summary starts with `nelly_recorded: no`. The next
  SessionStart in that project lists it so the session can pass it to agent-nelly, which records
  a `feature-<slug>` entry plus separate lesson entries and runs its global-promotion judgment
  on those. The session then flips the flag to `yes`.
- **Closed worktrees:** a worktree's store (`<repo-slug>-claude-worktrees-<name>`) that has been
  idle for 14 days is merged into its parent repo's store, and the worktree store is removed.

Every action is logged in the project's `CLEANUP-LOG.md`, and each run writes a report to
`sdd-memory/cleanup-reports/`. Run it with `--dry-run` to preview.

Where `${CLAUDE_PLUGIN_DATA}` resolves to `~/.claude/plugins/data/agent-isdd/` when running in Claude Code
under a single plugin identity. Claude Code can load the same plugin under more than one identity in
the same install — e.g. a monorepo checkout as `agent-isdd@inline` alongside a marketplace install as
`agent-isdd@<marketplace>` — and each identity gets its own `${CLAUDE_PLUGIN_DATA}` (e.g.
`.../data/agent-isdd-inline/` vs. `.../data/agent-isdd/`). See `hooks/path_resolution.py`'s docstring
for the full writeup.

### Sharing SDD state across machines and installs

Set the optional **`shared_memory_root`** plugin option (via `/config`) to a directory every machine
can see, ideally a git repo you pull and push, and agent-isdd keeps `sdd-memory/` there instead of in
`${CLAUDE_PLUGIN_DATA}`. Use the same value for agent-nelly. `last-stop.json` and `snapshots/` stay
local. See [`docs/shared-memory-root.md`](../docs/shared-memory-root.md)
for setup and for migrating existing state with `scripts/merge_plugin_data.py`.

### Running `hooks/*.py` by hand

`${CLAUDE_PLUGIN_DATA}` is only injected into subprocesses Claude Code itself spawns for a
registered hook — a plain shell or Bash tool call never gets it. Scripts that need it now stop
with a clear `CLAUDE_PLUGIN_DATA is not set` error instead of guessing a path (a guessed,
non-suffixed path could silently point at a different install identity's state than the real
hooks and gates see). From a skill, command, or agent, pass it explicitly — Claude Code fills in
the placeholder when it loads that content:

```bash
CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}" CLAUDE_PLUGIN_OPTION_SHARED_MEMORY_ROOT="${user_config.shared_memory_root}" python3 "${CLAUDE_PLUGIN_ROOT}/hooks/sdd_memory.py" --path
```

If you need to inspect or repair this project's actual SDD state, do it through a real hook
invocation (e.g. the `isdd-status` skill, which reads state the same way `hooks/session_start.py` does)
or a skill that only ever calls into these hooks the way `hooks.json` does — never a bare
interactive call to a script under `hooks/`.

## Handoff contract

At the end of Design, once Design is approved and implementation is requested, `agent-isdd`
builds a **Design Spec** from `requirements.md`, `design.md`, `research/cache.md`, and
pre-fetched file summaries, then spawns `agent-tdd` for research validation, task slicing,
and implementation. This is a one-directional handoff — `agent-isdd` does not resume or drive
`agent-tdd` past the initial spawn, except for the Test-Author Gate and Model Escalation. See
`INTEROP.md` for the exact Design Spec contract, and `agent-tdd/agents/agent-TDD.md` for what
agent-tdd does with it (research validation, slicing, Ralph Loops).
