<!-- TDD-SKIP -->
## [Unreleased]

## [0.9.0] - 2026-12-22

### Removed
- Deleted the four hook modules that 0.8.0 unregistered and their tests: `nelly_stop_capture`, `nelly_session_end`, `nelly_hotspot_tracker`, `nelly_proactive_surface`. `nelly_auto_extract` and `nelly_commit_extract` stay because `scripts/nelly_populate_from_git.py` imports them. Some comments and INTEROP prose still describe the retired hooks.

## [0.8.0] - 2026-12-22

### Removed
- Unregistered the automatic capture hooks that duplicate Claude Code's native auto-memory and ran on every tool call or session end: `nelly_auto_extract`, `nelly_commit_extract`, `nelly_stop_capture`, `nelly_session_end`, `nelly_proactive_surface`, `nelly_hotspot_tracker`. Memory is now written only on request through the `agent-nelly` agent. Store-integrity guards, the index updater and the SessionStart brief stay. The hook modules remain on disk for now because scripts and tests import them; deleting them is follow-up work.

## [0.7.1] - 2026-12-10

### Changed
- `hooks/hooks.json`: SessionStart hook scoped to `startup|resume|clear|compact`; obsolete `MultiEdit` dropped from the Write/Edit matchers.

### Fixed
- `nelly_auto_extract.py` now also runs on `PostToolUseFailure` (Bash). A command that exits non-zero fires that event instead of `PostToolUse`, so failing test runs, the main signal it scans for, never reached the hook. It reads the output from `error` and skips interrupts.

## [0.7.0] - 2026-11-20

Release 5 of the Jane-guided upgrade (ported from Jane's repo-atlas): memory entries about code carry source evidence, go stale when the code changes, get captured at the end of a turn, and are never lost to concurrent writes. Contract: INTEROP.md "Source evidence, staleness, capture and safe writes".

### Added
- **Source evidence (R16).** Entries may carry `sources` (`[{path, hash}]`, repo-root-relative paths and git blob hashes), `symbols`, `revision`, `verified`, `basis` (observed | inferred | unknown) and `unknowns`. `scripts/nelly_evidence.py record` computes them, writes the entry, its MEMORY.md line (`files:yes paths:` for file-relevance) and index record under one lock, and refuses uncommitted paths (queue those with `hooks/nelly_pending.py add`). `hooks/nelly_schema_guard.py` (PreToolUse Write/Edit) denies incomplete evidence, absolute or `..` paths, `name` != file stem, missing `confidence`, and any hand edit of stale fields; it only flags violations an edit introduces on older entries.
- **Staleness (R17).** At SessionStart `hooks/nelly_freshness.py` compares recorded hashes with the current files (1.5 s budget, oldest verified first, rotation cursor, one index write per scan) and marks changed or missing sources `stale: true` / `stale_since` / `stale_paths`; nothing is deleted and research digests are skipped. SessionStart lists stale entries, oldest first, each with a runnable refresh command; `nelly_evidence.py stale --cwd DIR` lists them all. `refresh --paths` re-hashes only the paths given and advances `revision`/`verified` only when every source matches HEAD; `--drop-paths` removes sources that no longer exist; a stale entry refreshes only after its fact is rewritten or with `--confirm-unchanged`, so a now-false fact is never silently marked fresh. Proactive surfacing marks stale entries "(stale: recheck <paths>)".
- **Capture at Stop (R18).** `hooks/nelly_stop_capture.py` asks at most once per path and twice per session for one brief recording pass when the final answer states a clear source-linked finding (behaviour verb plus a real path or indexed symbol, no hedge, question or edit summary) that memory does not already cover, or asks for a refresh when the covering entry is stale. Skipped in plan mode, with `NELLY_CAPTURE=off`, or when the user said not to save memory. Findings on uncommitted files go to a machine-local pending queue (`hooks/nelly_pending.py add|list|resolve`, cap 50, exit codes 0/2/3/4/5) that SessionStart surfaces once the code is committed.
- **Safe concurrent writes (R19).** `scripts/nelly_store.py`: advisory lock on `<memory dir>/.nelly.lock` (reentrant per thread, short timeout), compare-and-swap entry writes that keep a conflicting write as a sidecar in `conflicts/` instead of overwriting, locked atomic index/MEMORY.md/log/hotspot updates. Every hook and script writer goes through it; worktree cache merges keep the older copy in `conflicts/`; SessionStart reports the conflict count; `references/nelly-consolidation.md` explains how to resolve sidecars. The weekly archive never overwrites an existing archive file.
- `hooks/nelly_delete_guard.py` (PreToolUse Bash) denies hard deletes (`rm`, `unlink`, `rmdir`, `shred`, `git rm`, `find -delete`/`-exec rm`) of the memory store or a folder above it, through a quote-aware shell parser; `.tmp`/`.lock` files and archive moves are allowed. `NELLY_GATE=off` disables the guards.
- `scripts/nelly_frontmatter.py`: one frontmatter editor (key extent, quoting, flow lists) used by freshness and evidence.

### Changed
- Prune (`references/nelly-staleness.md`, nelly-maintenance) reads the deterministic stale flags for entries with `sources` instead of an LLM "heavily changed" judgment; the age rule and legacy `files` check stay for older entries.
- agent-nelly records code facts through `nelly_evidence.py record` (file-relevance for facts about specific files, project for project-wide facts) and reports `basis`/`unknowns` and stale marks in briefs.
- Agents declare model and effort: agent-nelly and nelly-maintenance opus/medium, nelly-planning-agent sonnet/low, nelly-research-agent haiku/low; descriptions trimmed (3298 to about 2100 characters). Every hook has a timeout (SessionStart 10 s, others 5 s).
- Printed commands are absolute, carry the `CLAUDE_PLUGIN_DATA` prefix and are shell-quoted, so they run from the model's Bash.
- The shared memory root's `.gitignore` gains `.nelly.lock` and `.*.tmp` (appended to existing files once; lines you removed stay removed).

## [0.6.7] - 2026-11-04

### Changed
- `nelly-planning-agent` runs on `sonnet` (was `haiku`), matching the repo tier policy.

## [0.6.6] - 2026-10-17

### Changed
- `agents/agent-nelly.md` is 50% smaller (71,642 to 35,759 bytes, about 9k fewer tokens per spawn). Eight situational sections moved verbatim into `references/nelly-*.md` (research digest, file/folder summary cache, handoff surfacing, aside-spinoff, batch recording, error lessons, promotion write-back, consolidated memories). Every heading stays in the agent file with a one-line `${CLAUDE_PLUGIN_ROOT}/references/<file>.md` stub that names its trigger, so cross-references still resolve. No behavior change.
- Added one inline sentence under the error-lesson stub: inferred lessons are never auto-`explicit`; only `confirm error lesson` promotes an entry to `explicit`.

### Added
- `scripts/test_ref_pointers.py` checks every stub points at an existing reference, each reference opens with a "Read by" line and stays within 400 lines, and the agent file stays under 35,800 bytes.

## [0.6.5] - 2026-10-05

### Fixed
- The shared memory root now resolves from any configured agent-nelly/agent-isdd/agent-tdd identity in `~/.claude/settings.json` when the running identity's own option is unset (e.g. `@synced` copies), so memory no longer splits into a local store.

## [0.6.4] - 2026-10-02

- **Docs**: all 4 agent descriptions now open with "Use this agent when…" and carry one short `<example>`; the decorative `# Title` heading was dropped so each body opens with its role statement; "the sibling agent X" / "the active agent-nelly project root" wording replaced with unambiguous names. No behavior change.

## [0.6.3] - 2026-09-30

- **Docs**: doc-consistency sweep (about 24 fixes): hook samples and `NELLY_GATE` wording say no decision, never allow; INTEROP lists all four hook events; data-dir names corrected to `agent-nelly-inline`/`agent-nelly-synced`; unimplemented audit/rotation and stale fixture claims removed or hedged. No behavior change.
- **Docs**: rewrote `PLUGIN_HOOKS_PATTERN.md` to describe only what ships (validator, allow/deny hooks, gates); removed the unbuilt audit-trail, history-rotation and all-plugin-adoption design and the fictional agent-isdd/agent-tdd examples. Hedged the illustrative claude-pa paths in `references/example-consumer-pa-jay.md`.

## [0.6.2] - 2026-09-30

- **Fix**: with `NELLY_GATE=off`, `nelly_slug_guard`, `nelly_summary_guard` and `nelly_memory_permission` now
  return no decision (silent no-op) instead of an explicit `allow`, matching `nelly_digest_guard` and
  INTEROP.md. Before, the off switch auto-approved every Write/Edit those hooks matched.

## [0.6.1] - 2026-09-29

- **Docs**: doc-consistency sweep fixes, with no behavior change. INTEROP.md no longer says hooks
  delegate to the agent, credits `doc-consistency-auditor` to agent-isdd, and drops a pointer to a
  design doc that doesn't exist. `commands/nelly-memory.md` says the two agents are the only LLM
  owners of entries (hooks and scripts also write). Docstrings in `nelly_auto_extract.py`,
  `nelly_proactive_surface.py` and `nelly_memory.py` now describe auto-promotion of inferred
  entries, say where `resolve_repo_relative` is used, and drop stale phase wording.
- **Test**: `scripts/test_research_digest_docs.py` now looks for the research-digest entry under
  `[Unreleased]` or the 0.6.0 section that shipped it, instead of the current version's section,
  which failed on the first bump after 0.6.0.

## [0.6.0] - 2026-09-25

- **Feature**: research digest cache. New request fields `research digest` (write a subagent's
  multi-file findings: `{topic, summary, paths}`) and `research digest lookup` (every digest
  covering a path, `fresh` or `stale` with the `changed` sources). New
  `scripts/research_digest.py` (`write`/`lookup`) stores one markdown file per digest under
  `entries/research-digest/`, keyed by topic + path set, with git-blob hashes computed in Python,
  a 2,000-character body cap (deterministic line-boundary truncation), at most 30 sources, and
  atomic writes (`nelly_memory.atomic_write`). Lookups use `nelly-index.json` when it matches the
  files on disk and otherwise scan the directory. New `hooks/nelly_digest_guard.py` (PreToolUse)
  denies a hand-written digest body over 2,000 characters. `nelly_memory.py --digest-entries-path`
  added.

- **Fix**: the file/folder summary cache never returned hits for entries written as
  `type: file_summary`/`folder_summary`; `scripts/build_index.py` now indexes them as
  `file-summary`/`folder-summary` (no rewrite of files on disk).

- **Change**: `scripts/build_index.py` indexes `entries/research-digest/` (records gain
  `topic`/`sources`/`updated`) and skips iCloud conflict copies (`<name> 2.md`) in both the full
  rescan and single-entry upserts (`build_index.is_conflict_copy`). `scripts/nelly_cleanup.py`'s
  worktree merge folds `entries/research-digest/` per file by newest mtime, like the summary
  cache, and leaves lock/temp/`.DS_Store` churn behind.

## [0.5.1] - 2026-09-25

- **Fix**: `shared_slug.get_project_slug()` (used by `nelly_memory.project_slug()`,
  `nelly_slug_guard.py`, and `nelly_cleanup.py`) resolves the slug from the git toplevel of cwd,
  so repo subdirectories no longer get split `<repo>-<subdir>` stores. Worktrees keep their own
  `-claude-worktrees-<name>` slug, which cleanup still merges as before.
  Existing `<repo>-<subdir>` stores are not migrated automatically; merge them into the repo's
  store by hand (they are no longer read, and the slug guard now refuses writes to them).

## [0.5.0] - 2026-09-25

- **Docs**: INTEROP documents how agent-isdd hands over code-reviewer follow-ups (as `file-relevance`
  entries, so editing those files surfaces them).

- **Docs**: INTEROP and entry template no longer reference plugin-harness (removed).

- **Feature**: session-start context now asks Claude to prefix any reply line that uses or writes
  Nelly memory with 🧠, so memory use is visible.

- **Change**: `file-summary`/`folder-summary` entries now live in their own subdirectory,
  `entries/<SUMMARY_SUBDIR>/` (`nelly_memory.SUMMARY_SUBDIR`, currently `file-folder-summary`),
  instead of directly under `entries/` alongside every other entry type. `entries/` was
  otherwise a flat mix of "things Nelly was told" (facts, lessons, preferences) and "one cached
  row per file in the repo" once the File & Folder Summary Cache (0.4.18) saw real use, making
  the flat listing hard to read at a glance. `entry_path()`/`ensure_entries_dir()` take an
  optional `entry_type` to resolve the new location (every other type, including the
  `entry_type=None` default every existing caller already uses, is unaffected); a new CLI flag
  `nelly_memory.py --summary-entries-path` mirrors `--entries-path` for the nested directory.
  `scripts/build_index.py` now also scans one level into `entries/<SUMMARY_SUBDIR>/` (and
  `upsert_project_entry()` computes its index record's `file_path` via `os.path.relpath()`
  instead of assuming a flat `entries/<name>.md` join, so it isn't hardcoded to one nesting
  depth), and `scripts/nelly_cleanup.py`'s worktree-store merge folds the subdirectory across by
  newest-mtime-wins per cached path rather than the generic per-entry clash-rename (a summary is
  a path-keyed cache, not a fact — two "current" summaries for the same path would be wrong).
  Pre-existing flat `entries/<name>.md` file-summary/folder-summary entries from before this
  change are still indexed and looked up correctly (no migration needed) — only the write
  location for new/overwritten entries changed.

## [0.4.18] - 2026-09-24

- **Feature**: File & Folder Summary Cache — two new entry types, `file-summary` (one per file,
  `metadata.files: [<path>]` + `metadata.git_hash` for staleness) and `folder-summary` (one per
  directory, `metadata.folder`), each with a `description` capped at 240 characters
  (`nelly_memory.SUMMARY_CHAR_LIMIT`, structurally enforced by the new `nelly_summary_guard.py`
  `PreToolUse` hook). New `agent-nelly` request fields `file summaries`/`folder summaries` (write,
  overwrite-in-place per path) and `file summary lookup` (read-only cache-hit/partial-hit/miss
  check for a list of paths). `scripts/build_index.py`'s `nelly-index.json` now also indexes
  `files`/`folder`/`git_hash`, and gains `lookup_by_path()` (+ `--lookup-path` CLI flag) so a
  lookup never has to open an `entries/*.md` file — the whole point is a smaller, cheap place to
  check before searching the repo for a targeted change. See `INTEROP.md`'s new "File & Folder
  Summary Cache" section and `agents/agent-nelly.md`'s section of the same name.

## [0.4.17] - 2026-09-24

- **Feature**: the weekly cleanup removes stale git worktrees. A `<repo>/.claude/worktrees/<name>` worktree of any repo named in memory is removed with plain `git worktree remove` (never `--force`; its branch is kept) when it has no uncommitted or untracked changes, every commit is on a remote, and its last commit and index are 14+ days old. Locked worktrees and repos not on this machine are skipped. Removals are logged in the repo's `CONSOLIDATION-LOG.md` and listed in the report.
- **Fix**: the weekly consolidation's near-duplicate check compared slugs character by character, so auto-extracted entries with long shared prefixes (`auto-tests-test-mongo-adapter-py-…`) produced ~960 false pairs per run. It now compares distinctive words (slug + description, minus stopwords and words common across the store), only within the same `type`, and skips session handoffs: 0.6 overlap with at least 3 shared words. On the real store, 960 pairs became 1.

## [0.4.16] - 2026-09-24

- **Feature**: weekly bloat cleanup (`scripts/nelly_cleanup.py`, run first by `nelly_weekly_consolidate.py`). Old `session-handoff-*` entries (beyond the newest 5 per project, 14+ days old) roll up into an append-only `SESSION-HISTORY.md`. A closed worktree's store (worktree path gone and store idle 14 days) merges into its parent repo's store; nested worktree paths map to the matching repo subdir, and clashing entries are kept as `<name>--<worktree>.md`. Both actions are logged in `CONSOLIDATION-LOG.md`, and the report now includes the memory root.
- **Docs**: `agents/agent-nelly.md` gains a "Consolidated memories" section (using `SESSION-HISTORY.md`, handling worktree clash copies, recording agent-isdd completed-feature summaries as a `feature-<slug>` entry plus separate lesson entries so global promotion runs). `references/nelly-consolidation.md` starts from the weekly report and the clash copies. README section added.

## [0.4.15] - 2026-09-24

- **Feature**: optional `shared_memory_root` plugin option (`userConfig`, exported to hooks as `CLAUDE_PLUGIN_OPTION_SHARED_MEMORY_ROOT`). When set, `hooks/nelly_memory.py`'s `BASE` becomes `<root>/agent-nelly-memory/` instead of `${CLAUDE_PLUGIN_DATA}/agent-nelly-memory/`. Every plugin identity and machine pointed at the same root then shares one store. Unset keeps the old behaviour. A relative value raises `PluginDataDirUnavailable`.
- **Change**: `hotspots.json` always stays machine-local (`nelly_memory.local_state_dir()`, under `${CLAUDE_PLUGIN_DATA}`). With a shared root, SessionStart scaffolds the root's `.gitignore`/`.gitattributes` (union merge for `MEMORY.md`/`GLOBAL-MEMORY.md`/`*.jsonl`) and rebuilds `nelly-index.json` from `entries/` rather than syncing it.
- **Change**: `nelly_memory_permission.py` auto-approves under the active root. `nelly_slug_guard.py` guards the shared root and, while a shared root is active, denies writes into the stale `${CLAUDE_PLUGIN_DATA}` store.
- **Change**: agent/command content that runs hook scripts now also passes `CLAUDE_PLUGIN_OPTION_SHARED_MEMORY_ROOT="${user_config.shared_memory_root}"`.
- **Docs**: README section and `docs/shared-memory-root.md` (setup, git-backed sync, migration via `scripts/merge_plugin_data.py`).

## [0.4.14] - 2026-09-24

- **Fix (behaviour change)**: no more guessed data-dir fallback. `hooks/path_resolution.py`'s `get_plugin_data_dir()` now raises `PluginDataDirUnavailable` when `CLAUDE_PLUGIN_DATA` is unset instead of guessing `~/.claude/plugins/data/<plugin>/` (which can point at the wrong install identity). Scripts run from skills/commands/agents now pass `CLAUDE_PLUGIN_DATA="${CLAUDE_PLUGIN_DATA}"` and use `${CLAUDE_PLUGIN_ROOT}` paths; tests get a temp `CLAUDE_PLUGIN_DATA` via `conftest.py`.
- **Chore**: moved `first_class.declared_absent` out of `.claude-plugin/plugin.json` into `.claude-plugin/first-class.json` — `claude plugin validate --strict` rejects unknown manifest fields.
- **Fix**: `hooks/plugin_data_whitelist.py`'s namespace check looked for a `plugin-data/<name>/` path segment that never exists; it now requires the real path to sit inside `${CLAUDE_PLUGIN_DATA}` (raises if unset).
- **Fix**: `scripts/nelly_populate_from_git.py` defaulted to a hardcoded `~/Codebase`; it now defaults to `$CLAUDE_PROJECT_DIR` / cwd (`$NELLY_REPO_BASE` still overrides).
- **Docs/Tests**: removed user-machine-specific absolute paths from tests, `shared_slug.py`, `MANUAL-VALIDATION.md` and `PLUGIN_HOOKS_PATTERN.md` (examples now use `${CLAUDE_PLUGIN_DATA}`).

## [0.4.13] - 2026-09-24

- **Docs**: `agents/agent-nelly.md` claimed agent-nelly + nelly-maintenance are the *only*
  things that ever read/write under the memory root — false, `hooks/nelly_auto_extract.py`,
  `hooks/nelly_commit_extract.py`, and `hooks/nelly_session_end.py` are documented, deliberate
  hook-based exceptions (plain scripts, no LLM involved); corrected to acknowledge them.
- **Docs**: `references/nelly-entry.template.md`'s `metadata.type` enum was missing the
  hook-generated `technique` type (and its real field set: `seen_count`, `family`,
  `passing_count`, `commit`, `files_changed`, `paths`); added. Also completed the `error_type`
  vocabulary — was missing `interop_parse_failure`, the 5th value in
  `OrchestrationError.VALID_ERROR_TYPES` (plugin-harness).
- **Docs**: `INTEROP.md` named a `memory-orchestrator` soft-dependency that doesn't exist under
  that name anywhere in the repo — traced to the pre-plugin-split `spec-driven-development`
  plugin; now points at `agent-isdd`'s `spec-driven-development` skill.
- **Fix**: `hooks/nelly_memory_permission.py`'s docstring claimed it creates audit trail entries
  for every allow/deny decision via `create_audit_logger` — that import was never called
  anywhere in the file. Removed the false claim and the dead import.
- **Docs**: corrected stale `~/.claude/agent-nelly-memory/` path illustrations across agent/
  command docs, hook docstrings, and one real user-facing runtime message
  (`scripts/nelly_weekly_consolidate.py`) to the real `${CLAUDE_PLUGIN_DATA}`-based resolution.

## [0.4.12] - 2026-09-22

- **Docs**: added a `## Quickstart` section, replacing a stale "will be added once published to a
  marketplace" placeholder (the `renfordn-plugins` marketplace already exists and is documented in
  `docs/install-and-verify.md`).
- **Chore**: removed two stray one-time status docs (`CONTINUATION_GUIDE.md`,
  `SLICE_IMPLEMENTATION_STATUS.md`) and a leftover SDD `tasks.md`, none reflecting current state.
- **Chore**: `.claude-plugin/plugin.json` now declares `skills` absent via
  `first_class.declared_absent` — this plugin's interface is commands + subagents, no skill was
  ever planned.

## [0.4.11] - 2026-09-20

- **Chore**: add `model:` frontmatter to all four agent definitions (inherit for agent-nelly and nelly-maintenance; haiku for nelly-planning-agent and nelly-research-agent).
- **Docs**: promote Unreleased CHANGELOG entries to versioned [0.4.10] entry.

## [0.4.10] - 2026-09-20

- **Critical: fix a packaging bug breaking every fresh install (0.4.6).** `hooks/nelly_memory.py`
  imported `path_resolution` from a monorepo-relative `shared/` directory — only resolves
  inside the dev checkout, never in a marketplace-installed package, which bundles only this
  plugin's own subdirectory. This is a second, independent packaging bug from the same-named
  off-by-one fixed in 0.4.4 — that one was a wrong relative path inside the repo; this one is
  the dependency not existing at all once installed outside it. Every hook depending on
  `nelly_memory.py` raised `ModuleNotFoundError` on a real fresh install of any version since
  the `${CLAUDE_PLUGIN_DATA}` migration. Fixed by giving this plugin its own local copy of
  `path_resolution.py` in `hooks/`, verified by copying `hooks/` alone to an isolated tmp
  directory with no monorepo present and confirming it still imports.

- **Finished isolating tests that wrote into the real `~/.claude/...` memory store (0.4.5).**
  Follow-up to 0.4.4's partial fix. `hooks/test_nelly_memory.py` had 9 more tests (mostly
  `write_index_line`/`global_dir`/`ensure_dir` callers) missing the `isolated_base` fixture;
  `hooks/test_nelly_memory_permission.py` and `hooks/test_nelly_proactive_surface.py` had no
  isolation at all — `nelly_memory_permission.py`'s hook logic itself calls `global_dir()` as
  a side effect, so every test in that file created the real `global/` dir regardless of which
  test ran. All three files now isolate consistently via `CLAUDE_PLUGIN_DATA` +
  `nelly_memory.BASE` (both matter: `BASE` is computed once at import time, so a later env var
  change alone doesn't reach code that already imported it in-process).
- **Fixed a production-breaking import bug (0.4.4).** `hooks/nelly_memory.py` — the module
  every agent-nelly hook imports — had an off-by-one in its shared-directory path
  (`'..', 'shared'` instead of `'..', '..', 'shared'`), so `import nelly_memory` raised
  `ModuleNotFoundError: path_resolution` unconditionally, breaking every hook in this plugin at
  import time. Also isolated ~9 tests in `hooks/test_nelly_memory.py` that were writing directly
  into the real `~/.claude/...` memory store (contradicting the file's own documented isolation
  invariant), and fixed a stale pre-migration path in `hooks/test_nelly_index_update.py`.
- `references/nelly-entry.template.md` / `INTEROP.md` — new optional, all-or-nothing
  `metadata.error_type` / `source_plugin` / `target_plugin` fields on `error-prevention` entries,
  plus a `Workaround action:` body line, for a consumer that needs a structured (exact-match, not
  topical) workaround lookup from a hook that can't call `nelly-orchestrator` itself (no
  `Agent`-tool access inside a hook). Documents the enqueue/resolve/pick-up pattern such a
  consumer uses — see `plugin-orchestrator`'s `orchestrator/nelly_pending.py` and
  `hooks/resolve_nelly_request.py` for the first (and reference) implementation. No change to
  Agent Nelly's own hooks or `nelly-orchestrator` behavior — this is a schema/doc addition only.
- `hooks/nelly_auto_extract.py` / `hooks/nelly_commit_extract.py` — auto-confirmation of recurring
  inferred entries. Every entry these hooks write now carries `metadata.seen_count` (starting at
  1); a later dedup hit on the same slug increments it in place instead of a silent no-op, and once
  a still-`confidence: inferred` entry's `seen_count` reaches 3, it's flipped to
  `confidence: explicit` automatically — no `/nelly-memory review-inferred` needed for
  high-frequency patterns. Each promotion appends one `Action: promoted` block to
  `CONSOLIDATION-LOG.md`. `scripts/build_index.py`'s index records now carry `seen_count` too.
  Pure Python, no LLM; already-`explicit` entries are never re-promoted or demoted.
- `hooks/nelly_session_start.py` — the `SessionStart` hook's entry surfacing now reads
  `nelly-index.json` directly (via `scripts/build_index.py`'s pre-index) instead of just listing
  entry slugs: a compact, token-bounded brief reports total entry count plus `error-prevention`/
  `technique` type counts, then up to 5 most-relevant entries with truncated descriptions —
  explicit-confidence `error-prevention` entries always sorted first (highest signal), the rest by
  recency. Pure index reads only, no entry-file re-opens, no LLM call. Falls back to the old plain
  slug listing when the index hasn't been built yet.
- `hooks/nelly_commit_extract.py` — a new `PostToolUse` hook (matched on `Bash`) that parses
  `git commit` success output already present in tool stdout (`[branch hash]` header, `N file(s)
  changed` summary, create/delete mode lines) and writes one inferred `technique` entry per
  detected commit, deduped by commit hash and tagged from changed top-level dirs. Pure Python, no
  `git` subprocess calls, no LLM.
- `scripts/nelly_populate_from_git.py` — a new one-shot (safely re-runnable) pre-populator that
  mines existing `git log` history in one or more repos and writes an inferred `technique` entry
  per commit, so a brand-new memory store isn't empty on day one. Reuses
  `nelly_commit_extract.py`'s slug pattern (`git-pattern-<hash[:12]>`), tag derivation, and dedup
  check, so entries it seeds are indistinguishable from ones the live commit hook would have
  written, and re-running it after real commits accumulate skips anything already recorded.
  Accepts `--repo` (repeatable), `--limit` (default 200 commits/repo), and `--dry-run`; with no
  `--repo` given, auto-discovers git repos up to 2 directory levels deep under `$NELLY_REPO_BASE`
  (default `~/Codebase`). Rebuilds `nelly-index.json` via `build_index.build_all()` after writing.
  Pure Python stdlib plus one `git log` subprocess call per repo, no LLM.

## [0.2.3] - 2026-08-16

- `scripts/nelly_weekly_consolidate.py` — a standalone, no-LLM script for unattended weekly memory
  upkeep, registered as a scheduled task (Sunday 09:00) via the `scheduled-tasks` MCP. It scans
  every project's memory store plus the `global/` tier for consolidation candidates
  (near-duplicate slug/description pairs, `error-prevention` entries with `confidence: inferred`
  that sat unconfirmed past 90 days, and entries some other entry's `metadata.supersedes` names
  but that were never actually archived), writes a human-readable report to
  `~/.claude/agent-nelly-memory/consolidation-reports/YYYY-MM-DD.md`, and auto-archives (never
  deletes) the stale-inferred entries — logging each archive as an `Action: archived` block in the
  affected project's `CONSOLIDATION-LOG.md` and rebuilding `nelly-index.json` afterward via
  `build_index.build_all()`. Near-duplicate and superseded-anomaly candidates are report-only —
  merging still requires `nelly-orchestrator`'s judgment via `/nelly-memory consolidate`, which
  this script deliberately does not attempt to replicate. Supports `--dry-run` and `--stale-days`.
- `commands/nelly-memory.md` — added `list-inferred` (read-only listing of every
  `confidence: inferred` `error-prevention` entry) and `review-inferred` (interactive batch
  confirm/discard over that same list) subcommands, closing the loop on inferred lessons that
  previously accumulated silently with no visibility and no way to act on more than one at a
  time. `nelly-orchestrator.md` gained matching `list inferred lessons` and `discard error
  lesson: <name>` actions — the latter archives an unconfirmed inferred entry (archive-not-delete
  guarantee applies) without ever promoting it to `explicit`.
- Pre-index JSON (`nelly-index.json`) alongside each memory store (per-project and the `global/`
  tier), built and kept fresh by `scripts/build_index.py` and a new `PostToolUse` hook,
  `hooks/nelly_index_update.py`. Each record carries `slug`/`type`/`confidence`/`description`
  (first line)/`tags`/`file_path`/`mtime` — no full entry content. `nelly-orchestrator.md`'s
  topical `Relevant entries` matching now reads this index first instead of opening every
  `entries/*.md` file, ranks matches, and opens files only for the top 5 (plus any
  `error-prevention` candidate, to preserve the inferred-confidence exclusion gate, and any
  `file-relevance` candidate when `target files` was passed, since the index carries no
  `metadata.files`); everything else outside the top 5 gets a description-only summary sourced
  straight from the index. This closes the scope gap noted when the 0.2.1 index fields shipped
  without description text.

## [0.2.2] - 2026-08-15

- Proactive suggestion hooks: a new `PreToolUse` hook, `hooks/nelly_proactive_surface.py`, wired
  into `hooks/hooks.json` alongside the existing guardrail hooks. It deterministically matches a
  `Write`/`Edit`/`MultiEdit` target path against `MEMORY.md`'s new `paths:` index field and, on a
  match, emits a one-line `permissionDecisionReason` nudge — no `Agent`-tool call, no
  `nelly-orchestrator` invocation, silent no-op on no match, empty/missing memory store, or
  `NELLY_GATE=off`. An `error-prevention` entry only surfaces when its entry file's real
  `metadata.confidence` is `explicit`, read from the file itself rather than the index's mirrored
  (and potentially stale) `confidence:` field.
- `hooks/nelly_memory.py`'s `write_index_line()`/`parse_index_line_fields()` gained an optional
  `paths` field (semicolon-joined repo-relative paths), additive and backward-compatible with
  old-format index lines.
- Chore: removed duplicated prose across `agents/nelly-planning-agent.md`,
  `agents/nelly-research-agent.md` (now sharing a new `agents/nelly-brief-consumer-base.md`),
  `agents/nelly-orchestrator.md`'s repeated inferred-confidence/graceful-degradation restatements,
  `INTEROP.md`'s response-shape narration, and `commands/nelly-memory.md`'s duplicated
  archive-not-delete guarantee (now canonical in its Cross-cutting rules section).

## [0.2.1] - 2026-08-10

- Token-efficiency pass over `nelly-orchestrator.md`'s always-loaded system prompt and the
  surfacing path: removed three pure-documentation "Test-shape note" blocks (~23 lines with zero
  runtime relevance) into `references/future-validation-notes.md`, and added optional
  `type`/`confidence`/`files` fields to `MEMORY.md` index lines (`hooks/nelly_memory.py`'s new
  `write_index_line()`/`parse_index_line_fields()`) so `handoff surfacing` calls can skip opening
  an entry file that the index already rules ineligible by type, without ever weakening the
  inferred-confidence exclusion gate (left byte-for-byte unchanged) or being used as a substitute
  for it. Old-format index lines keep working via a safe "unknown, open the file" fallback.
  Plain `surface relevant memory` calls still open every entry file — the index carries no
  description text, so this pass does not reduce their cost; that scope decision was made and
  accepted explicitly rather than expanding the index schema.
- `INTEROP.md` now documents the two-hop `nelly-planning-agent`/`nelly-research-agent`
  brief-repaste cost as an accepted, harness-constrained tradeoff (no subagent-to-subagent calls
  in this harness), so consumers can decide whether they need both subagents for a task before
  paying the brief's token cost twice.

## [0.2.0] - 2026-08-10

- Added two new entry types, `file-relevance` and `error-prevention`, extending the entry
  template without changing any existing entry type's behavior.
- File-relevance matching — a `target files` brief input against which `nelly-orchestrator`
  returns a `File relevance:` sub-list, and file-change-aware staleness for these entries,
  additive to the existing 90-day age-based prune.
- Error-prevention recording — explicit-primary capture via a new `error lesson` input, plus a
  narrowly-scoped best-effort automatic detection path that only ever produces `inferred`-
  confidence entries. A structural exclusion invariant keeps `inferred` entries out of every
  surfacing path (briefs, handoff, spinoff) until a human confirms them via the new
  `confirm error lesson` input, which promotes them to normal confidence.
- Supersession write-back for error-prevention entries, reusing the existing archive mechanism
  and logging a new `Action: superseded` value in `CONSOLIDATION-LOG.md`.
- `handoff surfacing` — a narrower brief-request mode for consumer orchestrators to call at
  their own phase/agent-transition points, documented in `INTEROP.md`'s new "Handoff points"
  section.
- Aside-spinoff context bundles — an `aside task description` brief input that returns
  conditional `Spinoff prompt:`/`Spinoff tldr:` output shaped for `spawn_task`-style handoff to
  a separate context.
- Two new subagents, `nelly-planning-agent` and `nelly-research-agent`, both working from a
  caller-supplied memory brief only — neither ever accesses memory files directly.
- `commands/nelly-memory.md` — added `error-lesson` and `confirm-lesson` subcommands.
- Review caught and fixed a recurring ordering-hazard pattern (a restriction declared in a
  later section while an earlier step already performed the action needing gating) in three
  places (Phases 4, 7), and it was proactively avoided in a fourth (Phase 8) — a real finding
  worth naming, in the spirit of the 0.1.4 entry's bug-found-via-review framing.

## [0.1.7] - 2026-08-10

- Added `INTEROP.md` — the first documented consumer contract for a plugin other than
  spec-driven-development: path resolution via `hooks/nelly_memory.py`, `nelly-orchestrator`'s
  brief request/response contract, `hooks.json`'s automatic-on-install wiring (no consumer-side
  hook needed), the `slug` terminology disambiguation (`project_slug()` vs. SDD's "feature
  slug"), and the standalone-independence guarantee, all restated in fully generic language.
- Added `references/example-consumer-pa-jay.md` — an illustrative (not wired-up) worked example
  showing how `claude-pa`'s real `money-check` skill would call `nelly-orchestrator`, using its
  actual MCP tool names and `auth_required` graceful-degradation convention. No file in
  `claude-pa`'s own repo was touched.
- Generalization audit (recorded in this feature's `design.md`): re-checked
  `agents/nelly-orchestrator.md`, `hooks/nelly_memory.py`, `hooks/nelly_memory_permission.py`,
  `hooks/nelly_slug_guard.py`, and `hooks/nelly_session_start.py` — no code-level SDD-specific
  assumption found; the prior feature had already generalized the implementation and
  `test_no_workflow_lifecycle_terms_in_output` already guards it. No production code changed;
  `pytest -q hooks/` confirmed unchanged at 70/70 before and after.
- Added a `MANUAL-VALIDATION.md` section for the one live-session step this feature still
  needs: confirming `nelly-orchestrator`'s brief contract holds for a non-SDD-shaped caller —
  not yet executed.

## [0.1.6] - 2026-08-10

- `MANUAL-VALIDATION.md` — ran Fixture Set G/H/I (batch fact write-back, added in 0.1.5)
  live from an `EnterWorktree` scratch cwd: duplicate-pair merge (3 facts in, 2 entries
  out), no-duplicate batch (2 facts in, 2 independent entries), and partial-failure
  independence (one fact's write genuinely blocked via macOS `chflags uchg`, confirmed the
  other fact still wrote, indexed, and promotion-judged normally, and the batch did not
  abort). All three verified by direct filesystem inspection, not self-reported agent
  output. The first partial-failure attempt used `chmod 444`, which turned out not to
  block the write tool's atomic rename-over-target pattern (only directory permission is
  needed for that) — `nelly-orchestrator` correctly reported the true outcome instead of
  fabricating a failure to match the fixture, which is recorded as a positive finding
  about the validation approach, not a bug.

## [0.1.5] - 2026-08-10

- `nelly-orchestrator` — added a `new facts` (plural) batch input alongside the existing
  singular `new fact`, so a caller with several facts to record (e.g. `sdd`'s agent-TDD
  Handoff Facts For Memory, which can list multiple facts per slice) makes one subagent call
  instead of N. Driven by `sdd` 1.7.0's real integration: its own docs describe writing back a
  list of handoff facts through a contract that only ever accepted one fact per call. Includes
  an in-batch near-duplicate check (grouping items that describe the same underlying fact
  before any write happens, reconciled into one merged entry) and sequential per-entry
  write-then-promote processing so a single entry's failure doesn't abort the rest of the
  batch.

## [0.1.4] - 2026-08-10

- Fixed `nelly-orchestrator`'s "Recording a new fact" and "Import" flows silently failing to
  create the entry file while still reporting success and updating `MEMORY.md`'s index —
  `entries/` had no directory-creation step (unlike the existing `archive/` file-move
  mechanism, which already did an explicit `mkdir`). Found via live end-to-end verification of
  a separate plugin's (`sdd`) integration with agent-nelly, reproduced and confirmed with direct
  filesystem checks rather than trusting the agent's self-reported success. Added
  `ensure_entries_dir()`/`--entries-path` to `hooks/nelly_memory.py`, wired both flows to call
  it via `Bash` before writing the entry file, and both now require a post-write verification
  read before reporting success. New regression test reproduces the exact sequence and asserts
  the entry file exists on disk, not just the index line.

## [0.1.3] - 2026-08-09

- `MANUAL-VALIDATION.md` — completed the full manual-validation runbook, using
  `EnterWorktree` to give the live session a genuinely different real working
  directory (resolving the prior structural blocker where a subagent couldn't
  impersonate a different project cwd past `nelly_slug_guard.py`). All fixtures
  (promotion buckets A/B/C, staleness/prune, consolidation, intent alignment,
  `view` empty/populated, `import` create/skip/overwrite) now pass, verified by
  direct filesystem inspection rather than self-reported agent output.

## [0.1.2] - 2026-08-09

- `MANUAL-VALIDATION.md` — ran the empty-project and delegation-grep fixtures live;
  recorded a structural finding that `nelly_slug_guard.py` correctly blocks a subagent
  from impersonating a different project cwd, confirming the remaining fixtures need a
  session whose real working directory is a scratch project.

## [0.1.1] - 2026-08-09

Initial build: a standalone, general-purpose memory orchestration plugin for Claude Code,
generalizing the spec-driven-development plugin's `memory-orchestrator` capability so any
plugin or skill can use it, independent of SDD.

- `hooks/nelly_memory.py` — path-resolution API (`project_slug`, `memory_dir`, `entry_path`,
  `archive_path`, `list_entries`, `global_dir`) under an independent store,
  `~/.claude/agent-nelly-memory/`.
- `hooks/nelly_memory_permission.py` / `hooks/nelly_slug_guard.py` — structural guardrail
  hooks (auto-approve reads/writes under the memory root, deny wrong-slug writes).
- `hooks/nelly_session_start.py` — SessionStart announcement (memory root, Intent, entries,
  bounded global index).
- `agents/nelly-orchestrator.md` — sole owner of the memory store: goal-aware brief assembly,
  intent-alignment checking, cross-project promotion (LLM judgment), and two new learning
  behaviors — staleness detection with archival, and consolidation of near-duplicate entries
  (both archive-not-delete, never silent).
- `commands/nelly-memory.md` — `/nelly-memory view | import | prune | consolidate`.
- `references/` — entry and log templates.
- 65 passing tests; `MANUAL-VALIDATION.md` — a runbook for the live-session-only fixtures.
