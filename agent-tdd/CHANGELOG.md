<!-- TDD-SKIP -->
## [Unreleased]

### Added
- `hooks/skill_creator_nudge.py` (PostToolUse Write/Edit): after a session edits a `skills/<name>/SKILL.md` or `agents/<name>.md`, it tells the session to run the skill-creator skill on that file before finishing the slice. Once per session per file; fails open. Each Claude Projects thread now runs skill-creator without being asked.

## [0.10.1] - 2026-12-03

### Fixed
- `merge-wave` resolves a branch name to `refs/heads/<name>` first, so a branch sharing a tag's name is judged as the branch. `brief` fails with a `brief failed:` message (exit 2) on duplicate slice numbers instead of a traceback. `replan` rejects a done slice that still carries `**Blocked:**` (remove the marker), so `brief` can no longer silently drop a wave `replan --write` scheduled.

## [0.10.0] - 2026-12-03

### Added
- `merge-wave` requeues a branch with no commits (`empty`) and exits 2 before merging anything when a branch does not exist; `brief` skips `**Blocked:**` slices and their dependents; a contract slice's brief lists its Shared Files as editable; `replan --write` clears the stamps of blocked and skipped slices.
- `parallel_plan.py analyze <tasks.md> [--width N] [--json]`: critical path, average and maximum wave width, `slack_waves` (waves beyond the dependency minimum), every slice held back with its reason (`width`, `alone`, `conflict`) and the files forcing serial order. `parallel-delivery.md` preflight step 5 shows it to the user before workers spawn.

- `parallel_plan.py brief <tasks.md> --base SHA (--slice N | --wave N) --out-dir DIR [--summaries FILE.json] [--red-test N=PATH]`: writes one worker brief per slice (owned files, base commit, `tdd_check` lines, report markers, the slice as tasks.md states it, only that slice's file summaries, the test-author's Red test) and prints JSON with each slice's `model`, brief `file` and a one-line spawn `prompt`, so the lead no longer composes N long prompts by hand. A `high-risk` slice is never given `haiku`.
- `parallel_plan.py merge-wave <tasks.md> <pre_wave_sha> --branch N=BRANCH ...`: for each slice in slice order, checks the branch against the slice's Files plus Test Files from tasks.md (a contract slice may also touch its Shared Files), then `git merge --no-ff`. Prints `merged` / `requeue` JSON (`outside-owned`, `conflict` with a clean `git merge --abort`); exit 1 when anything is re-queued, 2 when HEAD is not the pre-wave sha, the tree is dirty or a slice is unknown.
- `parallel_plan.py replan <tasks.md> --done N... [--width N] [--isolate-high-risk] [--json] [--write]`: reassesses the remaining slices between waves. Done slices leave the dependency and file-conflict graph, a `**Blocked:**` slice and its dependents are set aside, and the rest is re-levelled (ready now, remaining waves, Wave changes, remaining critical path); `--write` restamps only the remaining slices. `parallel-delivery.md` §5 "Reassess between waves" (also covers serial runs: offer waves when two or more slices become ready).
- tasks.md optional `**Model Tier:** haiku | sonnet | opus` (`tasks-schema.json` `model_tier`).
### Changed
- Task slicing with `Parallel: on` runs `parallel_plan.py analyze` after the three Ralph loops and re-slices (inside the same 3 rounds) when `slack_waves > 0` or `conflict_paths` is non-empty: shared edits move into a `contract` slice, large slices split along design.md's `Parallelism Seams` (`references/design-spec-mode.md`, one line in `agents/agent-TDD.md`).
- `parallel-delivery.md`: workers are spawned from `brief` output, a wave is merged with `merge-wave`, and each worker is reviewed and committed as its report arrives instead of after the whole wave has reported.
- `parallel_plan.py waves`: `high-risk` slices now share a wave with independent slices (contract and validation slices still run alone); `--isolate-high-risk` restores the old one-per-wave behaviour. The lead spawns `test-author` for a wave's high-risk slices alongside that wave's standard workers, then starts each high-risk worker as its Red test returns.
- `parallel_plan.py waves`: ready slices are taken longest-dependency-chain first, so a width cap delays slices with the least work behind them; wave members are still listed in slice order.

## [0.9.2] - 2026-11-22

### Fixed
- `wait_loop_guard`: a heredoc counts as fed to a shell only when the shell is in the same list element as the `<<` (its pipeline, or the `{ }`/`( )` group it redirects), not after `;`, `&&`, `||` or `&`, so `git commit -F - <<'MSG' && bash run.sh` keeps its message as data. A shell behind wrapper option values (`sudo -u root bash`, `timeout -s KILL 60 bash`), after a keyword (`if true; then bash <<EOF`), inside a group (`{ bash; } <<EOF`) or after `2>&1 |` is now recognised, so a wait loop in its body is denied. Command-position parsing is shared by the loop scan and the heredoc check (`_walk`), so the two no longer drift. A heredoc inside `$(...)` also counts as fed to a shell when the enclosing command is one (`bash -c "$(cat <<EOF ...)"`), `|& sh` counts like `| sh`, and a `<<WORD` inside quoted text keeps its body scanned instead of crashing the check (which let the whole command through).

## [0.9.1] - 2026-11-22

### Fixed
- `wait_loop_guard`: a pgrep/pkill call counts as being in a wait loop only between its own `while`/`until` and `done`. On macOS, a one-shot call before or after a loop, or a `while` inside a quoted string, is no longer denied. Calls behind `NAME=value`, `timeout N`, `sudo -n` / `-u user`, `env`, `nice -n N` and similar wrappers, and inside nested `$(...)`, are now caught. Heredoc bodies (commit messages and other data) are no longer scanned as commands, except a heredoc fed to a shell (`bash <<EOF`, `cat <<EOF | sh`), whose body is its commands; a shell name inside quoted text such as a PR title does not count. A `for`/`select` loop nested in a `while` loop no longer ends the `while` loop's scope early, `<<<` here-strings are not treated as heredocs, and an empty heredoc no longer swallows later commands.

## [0.9.0] - 2026-11-22

### Added
- `hooks/wait_loop_guard.py` (PreToolUse Bash, timeout 5): denies a `pgrep -f` / `pkill -f` whose pattern matches its own shell's command line: any such wait loop (`while`/`until`), and on Linux (or with `-a` on macOS) any such call. On Linux the waiting shell always self-matches; on macOS, which skips ancestors, concurrent loops on the same pattern match each other, so `while pgrep -f "git commit"; do sleep 15; done` never exits. An agent-TDD run sat idle about 12 hours with four piled-up loops, twice. Looks inside `$(...)` and backticks; fails open.
- `scripts/agent_stall.py --agent-id <id> | --transcript <path> [--idle-minutes 20]`: compares a subagent transcript's last timestamp with now and lists its still-running background Bash commands, flagging self-matching waits. Exits 0 active, 3 stalled, 4 idle, 2 not found.

### Changed
- agent-TDD and test-author run commits and test runs in the foreground with a long timeout (or poll an exit-code file), never wait with `pgrep -f`, and never end a turn waiting on background work.
- Report Contract: when resumed after a hand-back, agent-TDD and test-author return later reports as their final plain-text response (a hand-back tool accepts one report per result). INTEROP.md gains "Resumed reports and stalled agents": request plain-text reports on resume, rebuild state from the worktree, git log and test logs when a hand-back was refused, and check running subagents for stalls.

## [0.8.3] - 2026-11-20

### Fixed
- Review gates understand list scopes: a review reporting `<!--REVIEW-SCOPE: slice=2,3-->` (or several scope markers) clears the gate of every named slice, instead of being treated as unscoped (which could clear the wrong gate or none). New `markers.parse_review_scopes`, mirroring agent-isdd's; `parse_review_scope` is unchanged.

## [0.8.2] - 2026-11-20

### Changed
- Shared memory root: the scaffolded `.gitignore` gains `.nelly.lock` and `.*.tmp`, and an existing `.gitignore` gets only those new lines appended once (lines you removed stay removed; non-UTF-8 files tolerated). Mirrored `path_resolution.py` block, shared with agent-isdd and agent-nelly.

## [0.8.1] - 2026-11-20

### Fixed
- `hooks/review_gate.py`: the Bash path clears review gates only for a `review_headless.sh` run with no `--agent` or `--agent code-reviewer` whose output carries `<!--CODE-REVIEWER-REPORT-->`, so a finding-verifier re-check or a failed run no longer clears a gate.

## [0.8.0] - 2026-11-19

### Added
- **Red-first guard (R9):** `hooks/red_first_guard.py` (PreToolUse Write|Edit|MultiEdit|NotebookEdit, timeout 5) denies production edits in a worktree with an open slice until a confirmed `red`, a confirmed `coverage` (refactor/contract slices only) or a logged `bypass` appears after that slice's `start`. Tests, docs (`hooks/path_kinds.py` classifier; plugin product markdown counts as prod) and paths outside the repo are exempt; other worktrees are never blocked; stale (>4h) or `done` slices stop guarding; fails open; the deny text prints runnable `red`/`coverage`/`bypass`/`done` commands with the slice's ids.
- **Evidence phases** in `scripts/tdd_check.py`: `start` (kind and R8 gap counts), `coverage --mutant` (R7: confirmed only when the test passes and a mutant run against a `mktemp -d` copy actually ran and failed), `bypass --reason`, `done`. Contract: `references/evidence-log.md`. `green` needs a red logged after the open `start` (no stale Reds); without a `start` the old rule applies.
- **Coverage-only outcome (R7):** a test that passes on its first run is mutant-proved and reported as `<!--AGENT-TDD-OUTCOME: coverage-only-->` (still reviewed at `green_pause`) instead of contriving a Red; refactor/contract slices report `<!--AGENT-TDD-OUTCOME: refactor-->` (coverage, then green).
- **Gap discovery (R8)** before Red: risk by risk, assertions not names, inspected kept apart from run; recorded on `start`; skipped when a test-strategy report was passed in.
- **UI E2E gate (R11):** `scripts/e2e_harness.py` detects UI paths and the repo's E2E harness (Playwright, Cypress, WebdriverIO, Nightwatch, TestCafe, Detox, Maestro, pytest-playwright, Selenium, Capybara); a UI slice with no harness reports `<!--AGENT-TDD-BLOCKED: reason="..."-->` with no phase marker (no review gate), adds no tooling, and the caller skips it and its dependents. Slice Spec `ui` and tasks `**UI:**`/`**Blocked:**` fields.
- `references/slice-discipline.md` holds the per-slice procedures; agent-TDD and test-author follow it.

### Changed
- SubagentStop reports `coverage=`, `bypass=`, `outcome=` and `kind=`; blocked slices are listed at session start and stop (last 72h, at most 5).
- "Design Spec Mode" moved from `INTEROP.md` to `references/design-spec-mode.md` (INTEROP keeps an index).

### Known limits
- File writes through Bash bypass the red-first guard; nested repos and submodules are separate worktrees with their own slices.

## [0.7.0] - 2026-11-19

- **Feature**: parallel slice delivery (`/agent-tdd:tdd-parallel`, `Parallel: on`). A `contract` slice lands shared interfaces first; `parallel_plan.py` checks disjoint ownership and writes dependency waves; each slice runs in its own worktree via Slice Spec `sliceId` / `ownedFiles` / `baseCommit`; per-slice review gates are scoped by `<!--SLICE-ID: N-->` and code-reviewer echoes `<!--REVIEW-SCOPE: slice=N-->`; TDD evidence is shared across worktrees (keyed by slice id and base) and plugin state is locked; `verify-branch` rejects branches that touch files outside `ownedFiles`; an integration phase merges each wave, reverts newest-first on a red suite and re-queues. An unscoped review clears all open gates only when none carries a slice id, otherwise only a sole open gate; open gates older than 24h are left out of that count but keep blocking their own agent until a scoped review or a bypass label; only reviewed gates are pruned. `tasks-schema.json` `number` accepts alphanumeric slice ids (`0a`, `2F1`). `Parallel: off` is unchanged serial behaviour. `tasks-format.md` adds `Kind: validation`. `test-strategist` and `test-budget` descriptions trimmed to offset the new command's always-loaded text.

## [0.6.0] - 2026-11-12

- **Feature**: `test-strategist` agent. Read-only test researcher spawned before tests are planned (by the caller ahead of agent-TDD/test-author, or directly for "do I need a test for this?" / "why is the suite slow?"). Maps what existing unit/integration/e2e tests already pin in the affected area, then per planned behavior says covered / extend / modify / new-at-cheapest-level, lists consolidation candidates (naming the surviving test), proves the claims its plan relies on by mutating a throwaway `mktemp -d` copy and checking the named test fails (survivors become "modify: strengthen the assertion"), gives a Red check per planned test, and measures area runtime to rank speed and parallelism fixes. Returns a `<!--TEST-STRATEGY-REPORT-->` plan; never edits project files. Pinned to `opus` per the planning tier in `shared/AGENT-MODEL-TIERS.md`.

## [0.5.1] - 2026-11-04

### Changed
- Model tiers: `agent-TDD` and `test-author` run on `sonnet`. Slice Spec Model Tier defaults to `sonnet` (was `inherit`), `haiku` only for trivial changes, and callers (`/tdd`, isdd handoff, escalation re-spawn) now pass it as the `Agent` call's `model`, so the tier and MODEL-ESCALATE actually take effect.

## [0.5.0] - 2026-11-03

- **Feature**: test-cost-aware slicing. Design Spec task slicing adds a *test cost pass*: each slice picks the cheapest catching **Test Level** (`unit`, `extend` an existing parametrized test, `integration`, `e2e` once per flow), merges input-only-variant tests, drops tests a higher level already pins, schedules deletion of tests made stale, avoids sleeps/network/per-test heavy setup, and marks independent slices with a **Parallel Group**. Validation Targets run only the slice's tests; the full suite runs once at coherence. `tasks-schema.json` gains optional `test_level` and `parallel_group`; `test-budget` checks speed (real waits, fixture scope, parallel blockers); `slice-spec` asks for criteria at the cheapest level.

## [0.4.2] - 2026-10-05

### Fixed
- Slice state (`agent-tdd-state/`: `tdd-progress.json`, `review-gate.json`) now lives under the shared memory root, resolved from any configured sibling plugin identity, so slices and phases see each other across identities and machines.

## [0.4.1] - 2026-10-02

- **Fix**: the `test-budget` script is now `skills/test-budget/scripts/audit_tests.py` (was `test_audit.py`), so bare `pytest` no longer collects it as a test and errors.
- **Docs**: both agent descriptions now open with "Use this agent when…" with one `<example>`; `design-spec-direct` names `code-reviewer:code-reviewer`; `agent-TDD.md` rewords "the narrowest command".
- **Feature**: `test-budget` now runs on the Design Spec path too: `INTEROP.md` gains a caller-side "Test-Budget Pre-flight" section, and `design-spec-direct`'s caller loop runs it before the first slice.

## [0.4.0] - 2026-10-01

- **Feature**: `test-budget` skill, with `skills/test-budget/scripts/audit_tests.py`. Before planning a slice's tests it audits the target test file for bloat, stale tests, near-duplicate tests to consolidate, and candidates to promote to regression/e2e. `slice-spec` now points to it.

## [0.3.4] - 2026-09-30

- **Docs**: doc-consistency sweep (12 fixes): README describes `/tdd` and the real CI matrix; the walkthrough uses the real Research Gap Flag field and `research/cache.md`; escalation docs now match how agent-isdd's hooks surface PLAN-FLAG and MODEL-ESCALATE markers; Ralph Loops limit stated as at most 3 re-slicing rounds.
- **Docs**: `agent-TDD.md` operating principle 2 now matches Design Spec slicing (oversized at more than 3 files, ideally one).

## [0.3.3] - 2026-09-29

- **Docs**: citations in `skills/design-spec-direct/SKILL.md` and `INTEROP.md` now point at headings
  that exist (Slice workflow, Design Spec workflow steps, workflow-manager's Rewind Contract).
  `INTEROP.md` also says agent-isdd has two scoped exceptions to its one-directional handoff, the
  Test-Author Gate and Model Escalation, not one. No behavior change.

## [0.3.2] - 2026-09-28

- **Fix**: `agents/agent-TDD.md` and `agents/test-author.md` now tell the implementer to check
  whether a slice's target file already exists before writing to it, and to prefer Edit over
  Write whenever a shared file (e.g. a test/fixture another slice may have populated) can't be
  guaranteed new. Closes a real data-loss gap: a resumed agent-TDD instance overwrote an earlier
  slice's test file via Write with no prior Read, silently destroying its tests.

## [0.3.1] - 2026-09-25

- **Fix**: `tdd_state.project_slug()` resolves the slug from the git toplevel of cwd, matching
  agent-isdd, so repo subdirectories share the repo's tdd state. Worktrees keep their own slug.

## [0.3.0] - 2026-09-25

- **Feature**: `/tdd <behavior>` command — Slice Spec from the conversation, agent-TDD, independent
  review at the Green pause, resume, report.
- **Feature**: `scripts/tdd_check.py` records Red (must fail) and Green (must pass after a confirmed
  Red) in `<git dir>/agent-tdd/evidence.jsonl` and prints `TDD-EVIDENCE` tokens; the SubagentStop
  hook checks a report's tokens against the log and warns when Red→Green wasn't observed.
- **Change**: `agents/agent-TDD.md` cut from ~1,080 to ~280 lines (about 12k → 3.5k tokens per spawn),
  keeping 0.2.20's Red-Phase Rescope, prep-slice sweep and `Kind` field in condensed form.
  Dropped the review-level auto-detection, coherence-gate procedure and review-coverage
  bookkeeping the agent couldn't act on (it has no Agent tool; code-reviewer owns review levels).
  The report contract (markers and fields the hooks parse) is unchanged, and the previously
  undocumented MODEL-ESCALATE marker is now in the agent's instructions.
- **Removal**: five test files (~2,000 lines) that only asserted on logic written inside the tests
  themselves; replaced by tests of the real script, hook and agent contract.

- **Removal**: dead parts — the root `SKILL.md` (outside `skills/`, never loaded), the internal
  `task-slicer` skill (README already said it was retired), `hooks/direct_mode_state.py` (no
  importer), the unread `last-stop.json` write, and the unmeasured "30-60% savings" claim.
- **Change**: SessionStart is silent unless slices await review, so projects that don't use TDD
  get no injected context.

- **Docs**: escalation path and INTEROP no longer reference plugin-harness (removed).

- **Removal**: `hooks/ux_render.py` and its SubagentStop entry. It never fired (it exited when
  `state_path` was absent, which real SubagentStop payloads never carry) and targeted the
  retired agent-ux/agent-cache plugins.

## [0.2.20] - 2026-09-25

- **Feature**: catch prerequisite bugs and refactors before feature slices, not during them.
  Task slicing now runs an affected-area sweep and turns each defect or needed refactor into its
  own `fix`/`refactor` slice. Slices are ordered by what the code needs (fix, then refactor,
  then feature), not by the order the design describes them. `tasks.md` has a new `Kind` field
  (also in `tasks-schema.json`). Red has a new rescope check: if writing the test shows the slice
  needs an out-of-scope fix first, agent-TDD stops at Red and writes a mini re-spec. It then
  re-slices itself (contained), raises a `rescope (design):` Plan Validity Flag (design-level),
  or returns a Rescope Request (Slice Spec Mode). See `agents/agent-TDD.md`'s "Red-Phase Rescope"
  and `references/escalation-paths.md` §3.5.

## [0.2.19] - 2026-09-25

- **Docs**: `references/escalation-paths.md` now says agent-isdd detects the model-escalation
  marker when agent-TDD stops, not in its before-continue hook.

- **Feature**: review gate (`hooks/review_gate.py`). A `SendMessage` resuming an `agent-TDD`
  paused at `green_pause` is now denied until a review is recorded: a code-reviewer agent report,
  a `review_headless.sh` report, or an explicit `self-reviewed` / `review skipped` /
  `reviewed by:` label in the resume message. Tested end to end in a live session. See
  INTEROP.md's mandatory review pause. New test: `tests/test_review_gate.py`.
- **Fix**: `tdd_subagent_stop.py` read agent-TDD's report from `transcript_path`, which on current
  Claude Code is the parent session's transcript, so it never found the report. It now reads
  `last_assistant_message`, then `agent_transcript_path`, then `transcript_path`.

## [0.2.18] - 2026-09-25

- **Fix**: `agent-TDD` was told to invoke `/code-reviewer` on its own test, implementation, and
  refactor intent, which it can't do (no `Skill`/`Agent` tool) and which would be self-review if
  it could. It now puts a **Review Request** (level, scope including the test file, refactor
  intent) in its Green-pause and coherence-gate handoffs, and applies the findings the caller
  resumes it with. `INTEROP.md`'s mandatory review pause and `design-spec-direct` now point
  callers at code-reviewer's independent review; direct mode goes straight to the headless
  reviewer since spawning is already known broken there.

## [0.2.17] - 2026-09-24

- **Feature**: `agent-TDD` reports a new optional **File Summaries** field (Slice Spec and Design
  Spec modes) — `{path, summary, git_hash}` items for any file read during slicing/implementation
  that the spec's pre-fetched summaries didn't already cover, so the caller can persist them to a
  memory subagent's file/folder summary cache (e.g. agent-nelly's new `file summaries` field)
  alongside the existing Handoff Facts. See `agents/agent-TDD.md`'s section of that name and
  `INTEROP.md`'s "Handoff Facts" section.

## [0.2.16] - 2026-09-24

- **Chore**: `hooks/path_resolution.py` synced with `shared/` (shared memory root helpers). agent-tdd's own state (`agent-tdd-state/`: per-slice progress, stop markers) is short-lived session state, so it deliberately stays in `${CLAUDE_PLUGIN_DATA}`.

## [0.2.15] - 2026-09-24

- **Fix (behaviour change)**: no more guessed data-dir fallback. `hooks/path_resolution.py`'s `get_plugin_data_dir()` now raises `PluginDataDirUnavailable` when `CLAUDE_PLUGIN_DATA` is unset instead of guessing `~/.claude/plugins/data/<plugin>/` (which can point at the wrong install identity). Scripts run from skills/commands/agents now pass `CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}"` and use `${CLAUDE_PLUGIN_ROOT}` paths; tests get a temp `CLAUDE_PLUGIN_DATA` via `conftest.py`.
- **Chore**: moved `first_class.declared_absent` out of `.claude-plugin/plugin.json` into `.claude-plugin/first-class.json` — `claude plugin validate --strict` rejects unknown manifest fields.

## [0.2.14] - 2026-09-24

- **Docs**: `SKILL.md`'s Cross-References section cited a deleted `agents/ralph-loops.md` (removed
  when the modular five-subagent pipeline was retired and folded into `agents/agent-TDD.md`) and
  a `design.md` that never existed in this repo (the original SDD design doc, which lives under
  `~/.claude/sdd-memory/`); corrected to the live sources.
- **Docs**: `skills/task-slicer/SKILL.md` had the same wrong `code-reviewer/SKILL.md` path and
  dangling `design.md §ISDD Workflow Integration` reference; corrected.
- **Docs**: `references/escalation-paths.md` showed a fictitious `<!--AGENT-TDD-RESEARCH-GAP:...-->`
  marker for the Research Gap Flag — `agent-TDD.md` never defines or emits one for this case (it's
  a prose field in the handoff report, confirmed against
  `references/examples/research-gap-flag-slice.md`'s canonical worked example); replaced the
  example with the real field-based format.

## [0.2.13] - 2026-09-22

- **Docs**: added a `## Quickstart` section, replacing a stale "will be added once published to a
  marketplace" placeholder (the `renfordn-plugins` marketplace already exists and is documented in
  `docs/install-and-verify.md`); explains it's spawned via `agent-tdd:agent-TDD` from an
  orchestrator (no standalone command) and how to verify the install.
- **Chore**: `.claude-plugin/plugin.json` now declares `commands` absent via
  `first_class.declared_absent` — this plugin has no slash command of its own, per its own README.

## [0.2.12] - 2026-09-22

- **Fix**: `tests/test_skill_review_strategy.py` and `tests/test_task_slicer_standard_review.py` hardcoded an absolute `/Users/jay.nelson/...` path to read `SKILL.md`/`task-slicer/SKILL.md`, so both failed with `FileNotFoundError` on any other machine — confirmed breaking on GitHub Actions' CI runner. Made both paths relative to `Path(__file__)`. Test-only, no source/behavior change.

## [0.2.11] - 2026-09-21

- **Fix**: `hooks/ux_render.py`'s `render_phase_transition` had a SyntaxError (invalid f-string) that made every SubagentStop hook invocation exit 1 with a traceback — no test imported this module, so it shipped broken. Fixed and added direct test coverage (`tests/test_ux_render.py`) plus a compile-all-hooks guard in `test_agent_tdd_hooks_json.py`.
- **Fix**: `INTEROP.md` was missing the `## → code-reviewer` handoff-target header, so `plugin-orchestrator`'s `CapabilityMap` resolved `agent-tdd`'s `handoff_targets` to an empty list against the real repo and its routing-table validation warned that `routing_table.json`'s real `(agent-tdd, red_green_refactor_complete) -> code-reviewer` route had no matching declared target.
- **Fix**: `references/escalation-paths.md` told `agent-isdd` to "Invoke `get_spawn_context` MCP tool" as if that bare string were the tool's directly-callable name; Claude Code exposes a plugin-bundled MCP server's tools harness-prefixed, so this now names the `spawn-context` server and points at `ToolSearch` to find the real name.

## [0.2.10] - 2026-09-21

- **Test**: rename test_hooks_json.py → test_agent_tdd_hooks_json.py to resolve pytest basename collision with agent-isdd.

## [0.2.9] - 2026-09-20

- **Docs**: promote unpromoted Unreleased CHANGELOG section to versioned [0.2.8] entry.

## [0.2.8] - 2026-09-20

- **Release**: bump version for public release pass (commands fix, best-practice alignment).

## [0.2.7] - 2026-09-20

- **Release**: bump version for plugin collection public release (Phase 9).

## [0.2.6] - 2026-09-20

- **CI**: added to python-tests CI matrix; Phase 8 CI expansion.

## [0.2.5] - 2026-09-20

- **Fix**: remove stale `injected_test_field` test artifact from Design Spec Input Format table in INTEROP.md; fix malformed `nelly_brief_cache` row (was missing description column).

## [0.2.4] - 2026-09-20

- **Pre-commit hook**: wire interop drift validator to `.githooks/pre-commit` + CI `interop-drift` job.

## [0.2.3] - 2026-09-20

- **Consistency pass**: wire `ux_render` hook cache stubs to real HTTP calls (localhost:7771); `render_phase_transition` now emits structured agent-ux delegation instruction in systemMessage; convert Design Spec Input Format bullet list in INTEROP.md to proper markdown table so schema extractor finds the correct fields.

## [0.2.2] - 2026-09-20

### Features

- **Model Tier Selection** (`slice-spec.schema.json`): New `modelTier` field
  (`inherit`/`haiku`/`sonnet`/`opus`) lets callers suggest a model tier per slice, defaulting to
  `inherit` for full backward compatibility.
- **Model Escalation Protocol** (`escalation-paths.md`): Documents the `MODEL-ESCALATE` marker
  for mid-slice escalation when a lower model tier proves insufficient, with corrected canonical
  field names (`from_model`/`to_model`, with `attempted_at_haiku`/`suggest_tier` retained as
  backward-compatible aliases).

## [0.2.0] - 2026-09-18

**Feature: Comprehensive Tiered Review Integration for ISDD**

### Features

- **Per-Slice Code Review Integration** (`agent-TDD.md`): Full Red-Green-Refactor review checkpoints with Quick (red), Standard/Deep (green based on risk tier), and conditional review holds before refactor
- **Coherence Review Gate** (`agent-TDD.md`): Post-all-slices validation with Deep (≤50% high-risk) or Ultra (>50% high-risk) level selection, comprehensive cross-slice interaction checking
- **Auto-Detection Logic** (`agent-TDD.md`): Context-driven review level selection with 5-priority hierarchy (explicit → phase → scope → prior → fallback) plus 6 real-world scenario examples
- **Ralph Loops Traceability Enhancement** (`agent-TDD.md` Loop 3): Review-level findings validation, design-phase coverage, per-slice coverage, coherence coverage, file-to-review-level mapping, risk coverage validation
- **ISDD Phase Context Documentation** (`SKILL.md`): Phase-to-level mapping table for Requirements/Design/Tasks/Per-Slice/Coherence phases with auto-detection priority order and concrete examples

### Testing

- 22 per-slice review invocation tests (Red/Green/Refactor, risk tier mapping, error handling)
- 27 coherence gate tests (level determination, scope collection, finding categorization, gate decisions, ledger storage)
- 27 auto-detection logic tests (all 5 priorities, 6 real-world scenarios)
- 29 ralph loops traceability tests (coverage validation, finding consistency, file mapping, risk coverage)
- 37 end-to-end integration tests (full workflow requirements → design → tasks → per-slice → coherence → ralph loops)

### Documentation

- Updated SKILL.md with ISDD Phase Context section and auto-detection rules
- Enhanced INTEROP.md with Strategic Review Placement by Phase table and ralph loops integration details
- Comprehensive cross-references to code-reviewer, agent-isdd, and design.md

### Improvements

- Backward compatible: Standard review remains default level when not specified
- Graceful degradation for unavailable review levels (Ultra → Deep → Standard cascade)
- Findings validation across all phases with conflict detection and escalation

## [0.1.19] - 2026-09-18

**Feature: Tiered Reviewing Strategy for Agent-TDD**

### Features

- **`SKILL.md`** (new): "Review-Level Strategy" section documenting per-slice review checkpoints (Quick/Standard/Deep), coherence gate logic (Deep/Ultra based on high-risk composition), and auto-detection priority rules (phase context, risk tier, file scope, fallback).
- **`agents/task-slicer/SKILL.md`** (new): Standard review invocation on tasks.md output, validating task clarity, Depends-On correctness, and sequencing before implementation begins.

### Improvements

- **Per-slice reviews** integrated into Red-Green-Refactor: Quick (red) → Standard/Deep (green, risk-tier-dependent) → Quick (refactor checkpoint)
- **Coherence review gate**: After all slices complete, invoke Deep (standard composition) or Ultra (>50% high-risk slices) review to validate cross-slice interactions, regressions, and module boundaries
- **Auto-detection logic**: Review level inferred from ISDD phase + risk context, supporting context-driven tier selection without explicit caller specification

### Integration

- Ralph loops Traceability validation enhanced to ingest review-level findings from all phases
- Backward compatible: existing agent-tdd workflows work unchanged (Standard level is default)

## [0.1.18] - 2026-09-17

**Feature: Direct Mode (harness `Agent`-spawn failure fallback)**

### Fixes & Improvements

- **`skills/design-spec-direct/SKILL.md`** (new): reproduces Design Spec Mode's Research
  Validation/Task Slicing/Ralph Loops/Risk Tier Assignment and Slice Spec Mode's per-slice
  Red/Green/Review/Refactor contract as a `Skill` invocation instead of an `Agent`-tool spawn,
  for use only when a caller has confirmed (per `INTEROP.md`'s new "Direct Mode" section) that
  the `Agent` tool itself is failing at the harness level in the current session. The caller
  owns the per-slice loop (`plan` → per-slice `test-author`/`slice`/review/`refactor` →
  `summary`) instead of trusting an isolated subagent to run it unsupervised — see that skill
  file's "What is genuinely lost" and "One thing this mode actually gains" sections for the
  explicit isolation/checkpoint-recoverability tradeoffs this implies.
- **`hooks/direct_mode_state.py`** (new): `read_direct_mode_state`/`write_direct_mode_state`/
  `set_slice_status`/`all_slices_done`/`first_incomplete_slice_id` — persists Direct Mode's
  per-slice progress to `direct-mode-state.json`, mirroring `tdd_state.py`'s existing read/write
  pattern. Found and fixed during review: the missing-file fallback originally shallow-copied
  the module-level default shape, sharing its nested `slices` list by reference across every
  caller that ever hit that path — one project's `set_slice_status` call would permanently leak
  into another project's "no state yet" read for the rest of the process. Fixed with
  `copy.deepcopy`; covered by a regression test.
- **`INTEROP.md`**: new "Direct Mode (harness `Agent`-spawn failure fallback...)" section
  cross-referencing the new skill; documented as a fallback, not a second supported day-to-day
  path for Design Spec Mode.

109 tests pass (12 new).

## [0.1.16] - 2026-09-16

**Feature: Test-Author Gate for Design Spec Mode high-risk slices**

### Fixes & Improvements

- **`agents/agent-TDD.md`**: "After Readiness Passes" now stops at `slicing_complete` when
  `tasks.md` contains one or more `high-risk` slices, instead of proceeding straight into
  implementation with no way for the caller to have supplied `test-author`'s output. Zero
  high-risk slices: no behavior change. The `slicing_complete` handoff report gains a new
  **High-Risk Slices** field naming them (previously only a count was reported). Replaces an
  abandoned caller-side-marker approach (`AGENT-TDD-TEST-AUTHOR-NEEDED`) added and removed the
  same day it was added, once it became clear the existing `slicing_complete` marker plus
  `tasks.md` already on disk were sufficient signal on their own.
- **`INTEROP.md`**: "Design Spec Mode" section rewritten to describe this gate, matching
  `agent-isdd/INTEROP.md`'s corresponding section exactly (both files edited together in the
  same change).

89 tests pass.

## [0.1.15] - 2026-09-16

**Critical: fix a packaging bug breaking every fresh install**

### Fixes & Improvements

- **`hooks/tdd_state.py`** imported `path_resolution` from a monorepo-relative `shared/`
  directory — only resolves inside the dev checkout, never in a marketplace-installed package,
  which bundles only this plugin's own subdirectory. Every hook depending on `tdd_state.py`
  raised `ModuleNotFoundError` on a real fresh install of any version since the
  `${CLAUDE_PLUGIN_DATA}` migration (0.1.11+). Fixed by giving this plugin its own local copy
  of `path_resolution.py` in `hooks/`, verified by copying `hooks/` alone to an isolated tmp
  directory with no monorepo present and confirming it still imports.

## [0.1.14] - 2026-09-16

**Fix: stale readiness-check references left after the modular design-spec retirement**

### Fixes & Improvements

- **`INTEROP.md`'s "Readiness Check & Escalation" section** still named a `readiness-check`
  agent as the emitter of the Readiness Check verdict and the `AGENT-TDD-PLAN-FLAG` marker — a
  leftover reference to the subagent deleted in 0.1.13's modular-pipeline retirement. Corrected
  to `agent-TDD` itself, matching the inline path that's the only one left.

## [0.1.13] - 2026-09-16

**Remove: dead modular Design Spec pipeline**

### Fixes & Improvements

- **Retired the modular `design-spec` skill** (`skills/design-spec/SKILL.md`,
  `skills/design-spec/ORCHESTRATION.md`) and its five dedicated subagents
  (`agents/research-validator.md`, `agents/task-slicer.md`, `agents/ralph-loops.md`,
  `agents/risk-assign.md`, `agents/readiness-check.md`), plus
  `references/design-spec.schema.json` and their associated tests. This pipeline was
  independently-maintained drift alongside `agent-TDD`'s own inline Design Spec Workflow —
  no known caller ever invoked it (`agent-isdd` always spawns `agent-TDD` directly), and it
  emitted an incompatible escalation-marker vocabulary that `agent-isdd`'s own hooks never
  recognized. See `INTEROP.md`'s "Design Spec Mode" section for the full history.
- Updated `README.md` and `INTEROP.md` to describe the single remaining (inline) Design Spec
  path.
- **`INTEROP.md`'s Design Spec Input Format** now notes `recap.md` should be summarized rather
  than pasted in full for a long-running feature — matches the same guidance added to
  `agent-isdd/INTEROP.md` and `spec-driven-development/SKILL.md`'s handoff-construction steps.

## [0.1.12] - 2026-09-16

**Fix: test-isolation leak in `${CLAUDE_PLUGIN_DATA}` env var tests**

### Fixes & Improvements

- **`tests/test_tdd_state.py`** — the three `ClaudePluginDataEnvVarTests` tests
  `importlib.reload()`'d `tdd_state` inside a `patch.dict(os.environ, ...)` context but never
  reloaded it back afterward, permanently corrupting the module-global `BASE` in `sys.modules`
  for every test file collected later in the same run (`test_tdd_stop.py`,
  `test_tdd_subagent_stop.py`). Each test now reloads `tdd_state` again after its patched-env
  context exits, restoring `BASE` to its real value regardless of test outcome.

## [0.1.11] - 2026-09-16

**Chore: storage directory migration**

### Fixes & Improvements

- **`${CLAUDE_PLUGIN_DATA}` env var support** — `hooks/tdd_state.py`'s `BASE` now resolves via the
  official `${CLAUDE_PLUGIN_DATA}` env var, falling back to `~/.claude/plugins/data/agent-tdd/`
  when unset, instead of a hardcoded `~/.claude/agent-tdd-state/` path

## [0.1.10] - 2026-09-15

**Fix: ecosystem audit compatibility fixes**

### Fixes & Improvements

- **INTEROP.md drift** — documented that "Design Spec Mode" has two independent, non-interchangeable implementations: the inline pipeline in agent-TDD.md (what agent-isdd actually spawns) and the modular `skills/design-spec.md` pipeline, previously undocumented

## [0.1.9] - 2026-08-23

**Enhancement: Readiness-check marker emission & UX integration**

### Fixes & Improvements

- **readiness-check marker emission** — When verdict = `paused`, readiness-check now emits `<!--AGENT-TDD-PLAN-FLAG:reason="..."-->` marker before verdict JSON; captured by SubagentStop hook for escalation to agent-isdd
- **ux_render.py hook** — New UX rendering hook for phase transitions; detects TDD stage changes (Plan → Red → Green → Review → Refactor → Validate) and renders breadcrumb/phase_transition events
- **Test suite** — Added `test_readiness_check_marker.py` with 9 tests covering marker format, escalation flows, and blocker scenarios
- **Documentation** — Updated INTEROP.md to document marker format and escalation paths; updated readiness-check.md with marker emission behavior

## [0.1.8] - 2026-08-22

**Major: Design Spec handoff from agent-isdd (Phase 2+3 integration)**

### New Capability: Design Spec Orchestration

- **New agents** for Design Spec handoff workflow:
  - `research-validator` — validates research completeness; escalates if gaps or contradictions
  - `task-slicer` — generates TDD-sized, dependency-ordered tasks.md from EARS behaviors
  - `ralph-loops` — three autonomous validation loops (size, dependencies, traceability) with hard iteration limits (3/loop)
  - `risk-assign` — assigns Risk Tiers based on design risks, migrations, multi-module complexity, testability, Ralph findings
  - `readiness-check` — 10-item deterministic checklist gate before Red-Green-Refactor

- **New skill**: `design-spec` — orchestrates full Design Spec → tasks.md → Red-Green-Refactor flow
  - Accepts Design Spec from agent-isdd (requirements.md, design.md, research_cache, recap.md)
  - Parses upfront, caches for resume (skip re-parsing on re-entry)
  - Early escalation on research gaps (save 13-20K tokens)
  - Ralph Loops max iteration limits (3/loop, 9 total) prevent runaway
  - Structured outputs (JSON/markdown) for programmatic handoff

- **New schema**: `design-spec.schema.json` — strict JSON schema for Design Spec validation

- **Token efficiency (North Star achieved)**:
  - Initial run: 18-28K tokens (23.5K actual)
  - Resume via cache: 10-15K tokens (30-40% savings)
  - Early escalations save 4-20K additional tokens
  - **Total: 30-70% reduction vs. old per-agent approach**

### State Management & Caching

- `workflow-state.json` caching strategy:
  - `design_spec_cache` — parsed design touchpoints, behaviors, risks, file_summaries (reuse on resume)
  - `task_slicer_output` — generated tasks.md (skip re-slicing on resume)
  - `ralph_loops_results` — validation status + iterations/loop (proof of validation)
  - `risk_assignments` — Risk Tier per phase (deterministic)
  - `readiness_verdict` — ready | paused (handoff decision)

- Intent Hash validation — cache invalidated if Intent drifts

### Escalation Paths (back to agent-isdd)

Four documented escalation markers for when Design Spec flow pauses:
- `AGENT-TDD-RESEARCH-VALIDATION-FAILED` — research gaps, needs targeted re-research
- `AGENT-TDD-DESIGN-CONTRADICTION` — design contradicts research, needs clarification
- `AGENT-TDD-SLICING-REQUIRES-DECISION` — high-risk slice cannot be split, needs user decision
- `AGENT-TDD-PLAN-VALIDITY-FLAGGED` — Ralph Loops hit max iterations, likely circular dependency

### Testing

- New integration tests (`test_design_spec_orchestration.py`):
  - 7 tests covering orchestration flow, early escalations, cache correctness, token budget adherence
  - All passing; token efficiency validated (23.5K within 18-28K budget)

### Documentation

- `ORCHESTRATION.md` — token-efficient orchestration design, caching strategy, resume flow
- Updated `SKILL.md` with 7-step flow, token budget breakdown
- Updated `INTEROP.md` with Design Spec contract (from agent-isdd) and agent-tdd responsibilities
- README updated with Design Spec capability, token efficiency gains

### Breaking Changes

- None (backward compatible with Slice Spec callers)

### Migration

- Existing Slice Spec callers (if any) still work via `slice-spec` skill
- New callers use Design Spec directly (recommended for agent-isdd integration)

## [0.1.7] - 2026-08-16

- Fixed `hooks/hooks.json`: converted from the array-of-`{event, command}` shape to the record
  format (event name keys, each mapping to matcher entries with a nested `hooks` array) that the
  Claude Code CLI plugin loader actually expects. The old shape made the plugin fail to load with
  `expected: record, received array`. Commands now also use `${CLAUDE_PLUGIN_ROOT}` so they resolve
  regardless of invocation cwd, matching sibling plugins' convention.

## [0.1.6] - 2026-08-16

- Added a **Plan Validity Flag** (optional handoff-report field, marked with a literal
  `<!--AGENT-TDD-PLAN-FLAG:reason="..."-->` line) to `agent-TDD.md`, distinct from the existing
  Research Gap Flag — signals that Red/Green/review work revealed the *task itself* conflicts
  with something more fundamental, not just a missing technical fact. Stays fully caller-agnostic:
  `agent-TDD` states the conflict, never a target phase or any caller-specific vocabulary.
  `INTEROP.md` documents `agent-isdd`'s own translation of this flag into its rewind mechanism as
  a worked example, closing the gap where `agent-isdd` previously expected this plugin to emit an
  SDD-specific `<!--SDD-ROLLBACK-REQUEST:...-->` marker it never actually did.
- New `INTEROP.md` section: an optional recipe for an orchestrator that resumes/monitors a full
  `agent-TDD` slice loop to render TDD-stage progress via `agent-ux:ux-agent`, using its own
  plugin identity as `caller` and a `phase_state` of the form `TDD:<stage>` — `agent-TDD` itself
  can never be a literal `caller` (no `Agent` tool). No plugin in this ecosystem does this today;
  the recipe exists for a future orchestrator that wants to.
- `hooks/tdd_subagent_stop.py` now detects the new Plan Validity Flag marker the same way it
  already detects Research Gap Flag: a new `has_plan_validity_flag` field in `tdd-progress.json`
  and a `plan_flag=yes|no` segment in the hook's `systemMessage`. Checks the marker line first
  (matching how the caller-side `agent-isdd` hook detects it), falling back to the prose section
  text so progress tracking stays accurate for a caller with no marker-based rollback path of its
  own.
- Added `references/slice-spec.schema.json`, a machine-checkable JSON Schema mirroring the Slice
  Spec contract documented in `INTEROP.md` (six fields, two required, two enums), plus
  `tests/test_slice_spec_schema.py` checking the schema stays in sync with that contract.
  Cross-linked from `INTEROP.md`.
- Added a `slice-spec` skill (`skills/slice-spec/SKILL.md`) that walks through gathering,
  validating, and formatting a Slice Spec before spawning `agent-TDD` or `test-author`.
- Added two more worked-example transcripts under `references/examples/`:
  `review-skip-slice.md` (Review handoff mode explicitly set to `skip`, no pause between Green and
  Refactor) and `research-gap-flag-slice.md` (the real code diverges from the Slice Spec's Data
  Contracts And Interfaces, so `agent-TDD` raises a Research Gap Flag instead of guessing).
  Cross-linked from `INTEROP.md`.
- Added `scripts/bump_version.py`, which moves `CHANGELOG.md`'s `[Unreleased]` entries under a new
  version heading and updates `.claude-plugin/plugin.json`'s version to match in one step, plus
  `tests/test_bump_version.py` covering it.
- Added `CLAUDE.md` documenting the "CUPS" release shorthand (bump → commit → push → stale-cache
  removal) for Claude Code sessions working in this repo.

## [0.1.5] - 2026-08-15

- Added `hooks/` (`tdd_session_start.py`, `tdd_subagent_stop.py`, `tdd_stop.py`, `tdd_state.py`,
  `hooks.json`) to track per-slice TDD progress across `SessionStart`/`SubagentStop`/`Stop`
  events without relying on NLP over the transcript. `agent-TDD.md`'s handoff report now emits a
  machine-readable `<!--AGENT-TDD-PHASE:...-->` marker (`green_pause` or `refactor_complete`) so
  the `SubagentStop` hook can update `tdd-progress.json` reliably.
- Added `tests/test_hooks_json.py`, `tests/test_tdd_session_start.py`, `tests/test_tdd_state.py`,
  `tests/test_tdd_stop.py`, `tests/test_tdd_subagent_stop.py` covering the new hooks.

## [0.1.4] - 2026-08-13

- Reduced duplicated prose across `agents/agent-TDD.md` and `agents/test-author.md`: collapsed
  five restatements of "no `Agent` tool" to a single mention per file (canonical explanation
  stays in `INTEROP.md`), trimmed the review-pause section to a caller-mechanics-free pointer,
  collapsed the Handoff Facts and Pre-Slice Brief explanations to short back-references, folded
  `test-author.md`'s "Why you're invoked at all" section into its Preconditions paragraph, and
  tightened the Loop Prevention guardrail bullet to a one-line pointer.

## [0.1.3] - 2026-08-12

- Added explicit token-efficiency guidance to `INTEROP.md`'s Slice Spec contract: pass exact
  excerpts (not whole files) for Data Contracts And Interfaces, scope them to the slice at hand,
  skip restating the Slice Spec when resuming an `agent-TDD` instance after the review pause, omit
  optional fields rather than inventing content, and keep `test-author`'s spawn prompt to its
  strict field subset. Tightened the matching field descriptions in `agent-TDD.md` and
  `test-author.md` to say the same thing.

## [0.1.2] - 2026-08-12

- Wired the existing `tests/` suite into CI via `.github/workflows/tests.yml`: runs on every
  push and pull request to `main`, across a Python 3.9-3.12 matrix, invoking
  `python3 -m unittest discover -s tests -p "test_*.py" -v`. No git-identity step (neither test
  file performs git/subprocess operations). Added a status badge to `README.md`.

## [0.1.1] - 2026-08-11

- Added a stdlib-only Python `unittest` suite under `tests/`: a version-sync check
  (`test_version_sync.py`) verifying `plugin.json`'s `version` matches `CHANGELOG.md`'s latest
  released heading, and a doc-consistency check (`test_doc_consistency.py`) verifying
  `agent-TDD.md` and `test-author.md` stay consistent with the Slice Spec contract documented in
  `INTEROP.md`. Run via `python3 -m unittest discover -s tests -p "test_*.py" -v`; no CI wiring,
  no new dependency.
- Added two worked-example transcripts under `references/examples/`
  (`standard-tier-slice.md`, `high-risk-tier-slice.md`) demonstrating the Slice Spec contract end
  to end, including the two-part `test-author` → `agent-TDD` high-risk invocation. Cross-linked
  from `INTEROP.md`.

## [0.1.0] - 2026-08-11

- Extracted from `spec-driven-development`'s internal `agent-TDD` + `test-author` agents into a
  standalone plugin, mirroring how `agent-nelly` was pulled out of SDD for memory. `code-reviewer`
  was deliberately left behind — it's useful standalone beyond just gating TDD slices, and is
  planned as its own separate plugin rather than bundled here (see README's "Why not
  code-reviewer too" section).
- Replaced SDD's file-format coupling (`<sdd-memory-dir>/spec/<date-slug>/tasks.md`,
  `design.md`, `REVIEW-STATE.md`) with a generic **Slice Spec** the caller passes inline in the
  spawn prompt (task description, acceptance criteria, Risk Tier, optional Data Contracts And
  Interfaces, optional Pre-Slice Brief). No orchestrator-specific concepts remain in either
  agent's own instructions.
- Generalized the mandatory review gate: `agent-TDD` no longer names `code-reviewer` specifically
  and instead always pauses after Green for **caller-driven review** — any reviewer the caller
  has available (an agent, a lint pass, a human) — unless the caller's Slice Spec explicitly sets
  Review handoff mode to skip it. This preserves the safety property (no unreviewed refactor)
  without hard-coding a dependency on any specific reviewer plugin.
- SDD's own internal copies of `agent-TDD`/`test-author` are unchanged for now — this plugin
  ships standalone alongside them rather than replacing them, so the current SDD release carries
  zero risk while this plugin is validated. See the parent conversation's migration decision:
  full cutover is deferred.
