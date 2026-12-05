"""stop_check: block the stop when a slice finished and the next one is ready, so the session
advances slice to slice without the user saying "go slice N"."""
import json
import os
import subprocess

import pytest

import hook_test_utils as h

TASKS = """# Tasks

## Slice 1: a

**Depends On:** (none)

## Slice 2: b

**Depends On:** Slice 1

## Slice 3: c

**Depends On:** Slice 2
"""


def _stop(home, repo, **extra):
    payload = dict({"cwd": repo, "hook_event_name": "Stop"}, **extra)
    r = subprocess.run(["python3", os.path.join(h.HOOKS_DIR, "stop_check.py")],
                       input=json.dumps(payload), capture_output=True, text=True,
                       env=h._hook_env({"HOME": home}), timeout=10)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout) if r.stdout.strip() else {}


@pytest.fixture
def env():
    with h.temp_git_repo() as repo, h.temp_home() as home:
        fd = h.feature_spec_dir(home, repo)
        yield home, repo, fd


def _seed(fd, slices, status="In Progress", tasks=TASKS, all_complete=False):
    h.seed_state_file(fd, title="F", current_phase="Implementation", workflow_status=status)
    h.seed_feature_artifact(fd, "tasks/tasks.md", tasks)
    h.seed_feature_artifact(fd, "impl-progress.json", json.dumps(
        {"slices": slices, "allComplete": all_complete, "events": []}))


def test_done_slice_with_ready_next_blocks_naming_it(env):
    home, repo, fd = env
    _seed(fd, {"1": "refactor_complete"})
    out = _stop(home, repo)
    assert out.get("decision") == "block"
    assert "Slice 2" in out["reason"] and "Slice 3" not in out["reason"]


def test_blocks_once_per_change_and_rearms(env):
    home, repo, fd = env
    _seed(fd, {"1": "refactor_complete"})
    assert _stop(home, repo).get("decision") == "block"
    assert _stop(home, repo).get("decision") != "block"
    _seed(fd, {"1": "refactor_complete", "2": "refactor_complete"})
    out = _stop(home, repo)
    assert out.get("decision") == "block" and "Slice 3" in out["reason"]


@pytest.mark.parametrize("slices,kw", [
    ({}, {}),                                                        # nothing started yet
    ({"1": "refactor_complete", "2": "green_pause"}, {}),            # mid-review
    ({"1": "refactor_complete"}, {"status": "Blocked"}),             # paused for the user
    ({"1": "refactor_complete"}, {"all_complete": True}),
    ({"1": "refactor_complete", "2": "refactor_complete", "3": "refactor_complete"}, {}),
    ({"1": "refactor_complete"}, {"tasks": TASKS.replace("**Depends On:** Slice 1",
                                                          "**Depends On:** Slice 1\n**Blocked:** x")}),
])
def test_no_block(env, slices, kw):
    home, repo, fd = env
    _seed(fd, slices, **kw)
    assert _stop(home, repo).get("decision") != "block"


def test_stop_hook_active_never_blocks(env):
    home, repo, fd = env
    _seed(fd, {"1": "refactor_complete"})
    assert _stop(home, repo, stop_hook_active=True).get("decision") != "block"


def test_alphanumeric_ids_and_dependencies(env):
    home, repo, fd = env
    tasks = ("# Tasks\n\n## Slice 1: a\n\n**Depends On:** (none)\n\n## Slice 2F1: b\n\n"
             "**Depends On:** Slice 1\n\n## Slice 3: c\n\n**Depends On:** Slice 2F1\n")
    _seed(fd, {"1": "refactor_complete"}, tasks=tasks)
    out = _stop(home, repo)
    assert "Slice 2F1" in out["reason"] and "Slice 3" not in out["reason"]


def test_wave_stamped_parallel_plan_never_blocks(env):
    home, repo, fd = env
    _seed(fd, {"1": "refactor_complete"}, tasks=TASKS.replace("## Slice 2: b\n", "## Slice 2: b\n\n**Wave:** 1\n"))
    assert _stop(home, repo).get("decision") != "block"


def test_depends_on_range_fails_open(env):
    home, repo, fd = env
    _seed(fd, {"1": "refactor_complete"}, tasks=TASKS.replace("**Depends On:** Slice 2", "**Depends On:** Slice 1-3"))
    assert _stop(home, repo).get("decision") != "block"
