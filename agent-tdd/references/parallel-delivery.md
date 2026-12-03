# Parallel delivery: lead protocol

Run from the main thread (the lead) on a feature branch. Default width 4. Workers are
`agent-tdd:agent-TDD` instances in isolated worktrees; the lead alone commits, reviews, merges.
Call every plugin script as `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/<name>.py"`.

Harness facts: a worktree-isolated agent runs in `.claude/worktrees/agent-<id>` on branch
`worktree-agent-<id>`; its completion notification returns `worktreePath` and `worktreeBranch`.
Record both per slice.

## 0. Design Spec entry

Run preflight step 1 first (feature branch, clean tree). If the input is a Design Spec rather
than a tasks.md, spawn `agent-tdd:agent-TDD` (`model: "sonnet"`, main checkout, no isolation)
with the Design Spec plus `Parallel: on`. Tell it to write tasks.md outside the repo (the SDD
spec dir or a scratch dir) so the tree stays clean; if it is inside the repo, commit it before
the clean-tree check. It returns a `slicing_complete` report with the tasks.md path and the wave
table. Then continue preflight from step 2 on that tasks.md. High-risk slices need a `test-author` Red
test before their worker starts; the lead gets it per wave (section 3, step 2), not here.

## 1. Preflight

1. Confirm a feature branch (not main) and a clean tree. Otherwise stop and tell the user.
2. Read `worktree.baseRef` from settings. It must be `"head"` so worktrees fork from the current
   HEAD, not the default branch. If missing, `AskUserQuestion` before setting it in
   `.claude/settings.local.json`. If declined: **serial fallback** (run slices one at a time with
   `/agent-tdd:tdd`, no worktrees).
3. `git worktree list`: if stale `.claude/worktrees/agent-*` entries exist, offer cleanup via
   `AskUserQuestion`. Never auto-remove.
4. `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/parallel_plan.py" check <tasks.md>`; fix or stop on any
   error. Then `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/parallel_plan.py" waves <tasks.md> --width 4 --json`.
5. `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/parallel_plan.py" analyze <tasks.md> --width 4` and show
   the user its critical path, average width and "held back" lines in one short paragraph.
   `slack_waves > 0` means the plan is narrower than its dependencies require: a file is forcing
   serial order or a slice is oversized. Offer to re-slice (move the shared edit into a `contract`
   slice, split the file) before spending tokens on workers; proceed if the user declines.

## 2. Contract slice(s)

Slices of kind `contract` run alone in their own wave (as do `validation` slices). Merge them
before any later wave so workers fork from a HEAD that contains the contract.

`high-risk` slices share a wave with independent slices; pass `--isolate-high-risk` to
`waves`/`analyze` to give them their own wave again. Ready slices are taken longest-dependency-chain
first, so a width cap or a file conflict delays the slices with the least work behind them.

## 3. Per wave

1. Record `pre_wave_sha` = current HEAD. Base commit for every worker = `pre_wave_sha`.
2. Write the worker briefs instead of composing prompts by hand. If a summaries file exists (the
   Design Spec's `research_cache.file_summaries` as `{path: description}` JSON, written outside the
   repo), pass it so each brief carries only its own slice's files:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/parallel_plan.py" brief <tasks.md> --base <pre_wave_sha> --wave N --out-dir <scratch dir> [--summaries <file.json>]`
   It writes `slice-<id>.md` per slice (owned files, base, tdd_check lines, markers, the slice as
   tasks.md states it) and prints JSON: per slice `model`, `file` and a one-line `prompt`.
   Then, in ONE message, issue `agent-tdd:test-author` for each high-risk slice of this wave (they
   need only the slice's Task description, Test Intent and Data Contracts; the wave's base already
   holds the merged contract) together with one worker Agent call per `standard` slice. When a
   test-author returns, re-run `brief --slice <id> --red-test <id>=<test path>` and spawn that
   high-risk slice's worker; the other workers keep running meanwhile. Each worker is one Agent
   call per slice with the printed `prompt` and `model` (the slice's `**Model Tier:**`, default
   `sonnet`), `subagent_type` `agent-tdd:agent-TDD` and `isolation: "worktree"`. The brief file
   already carries the worker's rules: owned files only, the base commit and its
   `merge-base --is-ancestor` check, the `tdd_check` red/green lines with `--slice-id`/`--base`,
   "do not commit", and `<!--SLICE-ID: N-->` plus BASE, WORKTREE, BRANCH in the report.
   Concurrent worktree creation can race ("failed to read .../worktrees/<x>/commondir"); if a
   spawn fails that way, retry that one spawn once.
   A worker reporting `<!--AGENT-TDD-BLOCKED-->` (no phase marker) is not reviewed or merged: the lead writes `**Blocked:** <reason>` into tasks.md for it (`replan` then sets it and every slice depending on it aside, and `brief` will not brief them), continues the independent slices, and asks the user about it at the end. The lead also asks about any `bypass` label a worker's report surfaces (`references/slice-discipline.md` §3).
3. Each worker stops at `green_pause` with its changes uncommitted. Handle each worker the moment
   its notification arrives (spawn its reviewer, relay findings, commit), not after the whole wave
   has reported: a slow worker must not hold up the review of a finished one. For each, the lead:
   - checks the working tree, not commits: `git -C <worktreePath> diff --stat <base>` and
     `git -C <worktreePath> status --porcelain` (untracked files count). Empty on both means the
     gate stays closed; investigate;
   - spawns `code-reviewer:code-reviewer` in the background with this brief:
     `Review cwd: <worktreePath>`, `Review scope: slice=N`, and a line telling it the changes are
     uncommitted, so review `git diff <base>` plus untracked files (`git status --porcelain`).
     The reviewer must echo `<!--REVIEW-SCOPE: slice=N-->`;
   - resumes the worker with `SendMessage` carrying the findings; repeat until `refactor_complete`;
   - only after `refactor_complete`, commits in that worktree (`git -C <worktreePath> add -A`, then commit).

### Validation slice

A `validation` slice has no owned files and no worktree. It runs alone, after its dependencies,
in the main checkout once the previous wave is merged and green. Run its validation command via
`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdd_check.py" integration --wave N --cmd "<validation command>"`.
There is no Red/Green, no commit, no merge, and no verify-branch.

## 4. Verify and merge (slice order)

1. Once every worker of the wave is committed, from the repo root (HEAD still at `pre_wave_sha`):
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/parallel_plan.py" merge-wave <tasks.md> <pre_wave_sha> --branch <id>=<branch> <id>=<branch> ...`
   For each slice in slice order it runs the owned-files check (the slice's Files plus Test Files
   from tasks.md; a contract slice may also touch its Shared Files), then `git merge --no-ff`.
   It prints `{"merged": [...], "requeue": [...]}` and exits 1 when anything is re-queued. A branch
   that touches other files (`outside-owned`) is not merged; one that conflicts
   (`conflict`) is `git merge --abort`ed cleanly; a branch with no commits (`empty`, the worker was not committed) is not merged either. A branch that does not exist stops the command before anything is merged (exit 2). Re-queue each listed slice alone (dependents move to a later
   wave). Exit 2 means a precondition failed (HEAD moved, dirty tree, unknown slice): fix it, nothing was merged.
2. The older manual form is still valid for one slice: `parallel_plan.py verify-branch <pre_wave_sha> <branch> --owned <file> ...`
   (each file its own argv; zsh does not word-split `$FILES`) then `git merge --no-ff <branch>`.
3. After the wave, from the repo root:
   `python3 "${CLAUDE_PLUGIN_ROOT}/scripts/tdd_check.py" integration --wave N --cmd "<full suite>"`.
4. If red: `git revert -m 1 <merge>` for the wave's merges, newest first, re-running the suite
   until green. Re-queue each reverted slice alone; its dependents move to a later wave; the
   re-run gets a fresh Red and a fresh review. Never reset or force. If every merge of the wave
   is reverted and the suite is still red (pre-existing or flaky failure), stop and report to
   the user; do not re-queue.
5. Cleanup: `git worktree remove <worktreePath>` and delete merged `worktree-agent-*` branches
   for merged slices only.

## 5. Reassess between waves

The wave table is a forecast. After each wave's integration suite is green (and after any wave that
re-queued, reverted or blocked a slice), reassess what is left before starting the next wave:

`python3 "${CLAUDE_PLUGIN_ROOT}/scripts/parallel_plan.py" replan <tasks.md> --done <merged ids...> --width 4`

Done slices leave the dependency and file-conflict graph, a `**Blocked:**` slice and its dependents
are set aside, and the rest is levelled again. It prints `ready now`, the remaining waves, each
slice whose Wave moved and the remaining critical path. Then:

- A worker that reported it had to touch a file outside its owned Files: add the file to that
  slice's Files or Shared Files in tasks.md, then re-run, so the new conflict shows up before the
  workers fork rather than at merge time.
- `ready now` holds more slices than the stamps said, or a slice moved earlier: run it with
  `--write` to restamp the remaining slices and use that wave.
- `slack_waves > 0` or `files forcing serial order` on what is left: offer a re-slice of the
  remaining slices (the Parallelism check in design-spec-mode.md); proceed if the user declines.
- Only one slice is ready each time: the rest of the run is serial; say so once and stop reassessing.

The same command serves a serial run (`/agent-tdd:tdd` one slice at a time, or the serial fallback):
after each merged slice, `replan --done ...`; if `ready now` lists two or more slices and
Preflight passes, offer to switch the remainder to waves.

## 6. Finish

After the last wave, run a Deep coherence review (code-reviewer) over the union of changed files,
focused on cross-slice conflicts, duplicated logic, and module boundaries. Then return an
`all_slices_complete` summary: slices, waves, every `TDD-EVIDENCE` line (including integration),
re-queued/reverted slices, review outcomes, follow-ups.
